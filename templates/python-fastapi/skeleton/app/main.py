import logging
import os

from fastapi import FastAPI

logging.basicConfig(level=os.getenv("LOG_LEVEL", "${{ values.log_level }}"))
app = FastAPI(title="${{ values.name }}")


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.get("/readyz")
def readyz() -> dict:
    return {"status": "ready"}


@app.get("/")
def index() -> dict:
    return {"service": "${{ values.name }}", "environment": os.getenv("APP_ENVIRONMENT", "local")}
