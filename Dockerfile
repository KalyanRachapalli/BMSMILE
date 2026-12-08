FROM node:24-bookworm-slim AS web
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MOBILITY_DB_PATH=/var/lib/bmsmiles/bmsmiles-web.db BMSMILES_UPLOADS_DIR=/var/lib/bmsmiles/uploads
WORKDIR /app
COPY requirements-web.txt .
RUN pip install --no-cache-dir -r requirements-web.txt && groupadd --system mobility && useradd --system --gid mobility --uid 10001 mobility && install -d -o mobility -g mobility /var/lib/bmsmiles /var/lib/bmsmiles/uploads
COPY config.py ./
COPY backend/ backend/
COPY core/ core/
COPY data/schema.sql data/zones.json data/corridors.json data/
COPY --from=web /build/dist frontend/dist
USER mobility
EXPOSE 8501
VOLUME ["/var/lib/bmsmiles"]
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/api/health', timeout=4)"
CMD ["python","-m","uvicorn","backend.main:app","--host","0.0.0.0","--port","8501","--no-access-log"]

