# KanTanJi server: mobile app API and/or KanjiBase data server (see server.py).
# Build context is the repository root (see docker-compose.yml) so the shared
# data/ and kanjibase/ directories end up in the image.

# --- KanjiBase web UI -------------------------------------------------------
FROM node:22-alpine AS web
WORKDIR /web
COPY kanjibase/web/package.json kanjibase/web/package-lock.json* ./
# Kept between builds; see frontend/Dockerfile.
RUN --mount=type=cache,id=npm,target=/root/.npm npm ci --prefer-offline --no-audit --no-fund
COPY kanjibase/web/ ./
RUN npm run build

# --- server -----------------------------------------------------------------
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    KANTANJI_DATA_DIR=/app/data \
    KANJIBASE_DATA_DIR=/app/kanjibase-data \
    KANJIBASE_STORAGE_DIR=/app/storage \
    KANTANJI_CLASS_FILES_DIR=/app/class-files \
    KANJIBASE_WEB_DIST_DIR=/app/web

# Pango & fonts for WeasyPrint (KanjiBase PDFs); Noto CJK renders Japanese on paper.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY backend/kanjibase ./kanjibase
COPY backend/common ./common
COPY backend/server.py backend/alembic.ini backend/entrypoint.sh ./
COPY backend/alembic ./alembic
# Mobile seed data (decks, plants) and KanjiBase reference data (dictionaries,
# stroke order — all bundled, nothing is downloaded at build time).
COPY data ./data
COPY kanjibase/data ./kanjibase-data
COPY --from=web /web/dist ./web

# Strip CRLF in case a Windows checkout converted it (see .gitattributes).
RUN sed -i 's/\r$//' ./entrypoint.sh \
    && chmod +x ./entrypoint.sh \
    && useradd --create-home --uid 1000 kantanji \
    && mkdir -p /app/storage /app/class-files \
    && chown -R kantanji:kantanji /app
USER kantanji

EXPOSE 8000

ENTRYPOINT ["./entrypoint.sh"]
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
