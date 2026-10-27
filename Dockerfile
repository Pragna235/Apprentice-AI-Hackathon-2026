# Dual-Target Production Dockerfile (Vertex AI Agent Runtime + Cloud Run Frontend/Proxy)
FROM python:3.12-slim

RUN pip install --no-cache-dir uv==0.8.13

WORKDIR /code

# Copy lockfiles and configurations
COPY ./pyproject.toml ./README.md ./uv.lock* ./

# Copy backend (ADK agent engine logic), server (proxy + React frontend assets), and extension
COPY ./backend ./backend
COPY ./server ./server
COPY ./extension ./extension

# Sync all dependencies using uv
RUN uv sync --frozen

ARG AGENT_VERSION=0.0.0
ENV AGENT_VERSION=${AGENT_VERSION}
ENV PYTHONPATH=/code:/code/backend:/code/server:$PYTHONPATH

EXPOSE 8080

# On Vertex AI Agent Runtime (GOOGLE_CLOUD_AGENT_ENGINE_ID injected), run ADK fast_api_app;
# On Cloud Run, run server.main:app (React Frontend + Backend Proxy).
CMD ["sh", "-c", "if [ -n \"$GOOGLE_CLOUD_AGENT_ENGINE_ID\" ]; then exec .venv/bin/uvicorn backend.fast_api_app:app --host 0.0.0.0 --port 8080; else exec .venv/bin/uvicorn server.main:app --host 0.0.0.0 --port 8080; fi"]
