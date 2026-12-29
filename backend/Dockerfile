# Build from the repository root: docker build -f backend/Dockerfile .
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/platformforge
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY templates templates
COPY deploy deploy
RUN useradd --uid 10001 --create-home app && mkdir .data && chown app .data
USER 10001
WORKDIR /opt/platformforge/backend
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
