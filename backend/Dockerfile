FROM python:3.12-slim

# Pas de fichiers .pyc, journaux immédiats
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HOME=/app/cache/huggingface

# Tesseract : lecture des PDF scannés et des photos, sur le serveur (français + anglais)
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations

# L'API ne tourne pas en root ; uploads/ et cache/ sont des volumes (voir docker-compose.prod.yml)
RUN useradd --create-home --uid 1000 dicto && mkdir -p uploads cache && chown -R dicto:dicto /app
USER dicto

EXPOSE 8000
# --proxy-headers : la vraie adresse IP du visiteur vient de Caddy (journal des appareils, anti-force brute).
# L'API n'est joignable que par Caddy (réseau Docker interne), d'où forwarded-allow-ips="*".
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
