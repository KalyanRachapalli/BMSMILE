FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MOBILITY_DB_PATH=/var/lib/bmsmiles/mobility.db

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system mobility \
    && useradd --system --gid mobility --uid 10001 mobility \
    && install -d -o mobility -g mobility /var/lib/bmsmiles
COPY . .
USER mobility
VOLUME ["/var/lib/bmsmiles"]
EXPOSE 8501
CMD ["python", "-m", "streamlit", "run", "app.py", "--server.address", "0.0.0.0", "--server.port", "8501"]

