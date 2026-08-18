# Build context is the repository root (see docker-compose.yml) so the shared
# data/ directory can be copied into the image alongside the backend.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    KANTANJI_DATA_DIR=/app/data \
    KANTANJI_STATE_DIR=/app/state

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
# Read-only content that ships with the image: decks and the plant catalogue.
COPY data ./data
# Everything the app writes lives here, which is where the volume is mounted.
RUN mkdir -p /app/state

RUN useradd --create-home --uid 1000 kantanji && chown -R kantanji:kantanji /app
USER kantanji

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
