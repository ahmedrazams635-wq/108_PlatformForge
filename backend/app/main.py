import logging
import uuid

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app import metrics
from app.api import catalog, operations
from app.core.config import get_settings
from app.core.db import get_engine
from app.core.errors import AppError
from app.core.logging import configure_logging, request_id

log = logging.getLogger("platformforge.api")


def error_response(status: int, code: str, message: str, details=None) -> JSONResponse:
    body = {"code": code, "message": message, "request_id": request_id.get()}
    if details is not None:
        body["details"] = details
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse({"error": body}, status_code=status, headers=headers)


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(title="PlatformForge API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def observe(request: Request, call_next):
        request_id.set(uuid.uuid4().hex)
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error")
            response = error_response(500, "internal_error", "an internal error occurred")
        metrics.HTTP.labels(request.method, str(response.status_code)).inc()
        response.headers["X-Request-ID"] = request_id.get()
        response.headers["X-Content-Type-Options"] = "nosniff"
        log.info("%s %s %s", request.method, request.url.path, response.status_code)
        return response

    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError):
        return error_response(exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()
        ]
        return error_response(422, "validation_error", "request validation failed", details)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        return error_response(exc.status_code, "http_error", str(exc.detail))

    @app.get("/healthz", tags=["health"])
    def healthz():
        return {"status": "ok"}

    @app.get("/readyz", tags=["health"])
    def readyz():
        try:
            with get_engine().connect() as connection:
                connection.execute(text("select 1"))
        except SQLAlchemyError:
            return error_response(503, "not_ready", "database is unreachable")
        return {"status": "ready"}

    @app.get("/metrics", include_in_schema=False)
    def scrape():
        return Response(metrics.render(), media_type="text/plain; version=0.0.4")

    app.include_router(catalog.router, prefix="/api/v1")
    app.include_router(operations.router, prefix="/api/v1")
    return app


app = create_app()
