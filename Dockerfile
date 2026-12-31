FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp/bii \
    TZ=Asia/Jakarta BII_DATA_DIR=/data BII_PRIVATE_DIR=/config BII_FONT_DIR=/config/fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer fonts-liberation fonts-liberation2 fonts-crosextra-carlito \
    fontconfig ca-certificates tzdata \
    && groupadd --gid 10001 bii && useradd -M --uid 10001 --gid bii bii \
    && install -d -o bii -g bii /data \
    && printf '%s\n' '<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd"><fontconfig><dir>/config/fonts</dir></fontconfig>' > /etc/fonts/conf.d/99-bii.conf \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY *.py *.js *.html ui.css NomorSurat.gs bii.example.json ./
COPY bii/ ./bii/
RUN python -c "import server,shutil;from pathlib import Path;assert shutil.which('soffice') and Path('bii/migrations/versions/v003.py').is_file()"
USER 10001:10001
EXPOSE 8080
CMD ["python","-m","uvicorn","server:api","--host","0.0.0.0","--port","8080","--workers","1","--no-access-log","--no-proxy-headers","--ws","none"]
