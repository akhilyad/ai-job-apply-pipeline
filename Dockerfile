FROM python:3.12-slim

WORKDIR /app
RUN apt-get update && \
    apt-get install -y --no-install-recommends libatomic1 ca-certificates && \
    rm -rf /var/lib/apt/lists/*

COPY apps/api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && \
    playwright install chromium --with-deps && \
    rm -rf /var/lib/apt/lists/*

COPY apps/api /app
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
