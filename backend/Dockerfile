# Build context is the repository root (see docker-compose.yml) so the shared
# data/ directory can be copied into the image alongside the backend.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    KANTANJI_DATA_DIR=/app/data

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./alembic.ini
COPY backend/entrypoint.sh ./entrypoint.sh
# Seed data: decks and the plant catalogue, imported into an empty database.
COPY data ./data

RUN chmod +x ./entrypoint.sh \
    && useradd --create-home --uid 1000 kantanji \
    && chown -R kantanji:kantanji /app
USER kantanji

EXPOSE 8000

ENTRYPOINT ["./entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
