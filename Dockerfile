# Day 16: deploy
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    RUNTIME_DIR=/app/runtime
WORKDIR /app

# Dependencies first, so code changes don't reinstall them.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Model provider package, e.g. langchain-google-genai. Empty means offline mode only.
ARG LLM_PACKAGE=""
RUN if [ -n "$LLM_PACKAGE" ]; then pip install "$LLM_PACKAGE"; fi

# Only what the app needs at run time.
COPY app app
COPY config config
COPY data data
COPY web web
COPY scripts scripts

# Run as an ordinary user. Only the runtime folder (memory and mock records) is writable.
RUN useradd --system --uid 10001 appuser && mkdir runtime && chown appuser runtime
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]

# One worker: approval locks and chat memory assume a single process.
CMD ["python", "-m", "uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
