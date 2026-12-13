FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SHOPPERBOY_DATA_DIR=/app/data \
    DATABASE_URL=sqlite:////app/data/shopperboy.db
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates gosu tesseract-ocr tesseract-ocr-eng tesseract-ocr-deu && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY migrations ./migrations
COPY tests ./tests
COPY pyproject.toml ./
COPY --from=frontend /app/frontend/dist ./frontend/dist
COPY docker-entrypoint.sh ./
RUN groupadd --system shopperboy && useradd --system --gid shopperboy --home-dir /app --no-create-home shopperboy && chmod +x docker-entrypoint.sh && mkdir -p /app/data && chown shopperboy:shopperboy /app/data
VOLUME ["/app/data"]
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/api/v1/health', timeout=4)"]
ENTRYPOINT ["./docker-entrypoint.sh"]
