FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

RUN groupadd --system tracking && useradd --system --gid tracking tracking
COPY pyproject.toml ./
COPY src/ ./src/
RUN python -m pip install --no-cache-dir .
COPY logging.json ./

USER tracking
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/ready', timeout=2).close()"]
CMD ["python", "-m", "uvicorn", "tracking_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--log-config", "logging.json"]
