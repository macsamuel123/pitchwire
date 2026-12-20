FROM python:3.11-slim

# Keep the repo layout (backend/, shared/, config folders) so paths resolve as they do locally.
WORKDIR /app

# ffmpeg and a font build the narrated title-card videos (M29).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ backend/
COPY shared/ shared/
COPY config.demo/ config.demo/

# Which consultancy this image serves. The demo by default; to deploy your own config, keep it
# in a git-ignored folder next to config.demo (for example config.acme/) and build with
#   fly deploy --build-arg CONFIG_DIR=config.acme
# Your config is baked into the image you build; it is never committed to the repo.
ARG CONFIG_DIR=config.demo
COPY ${CONFIG_DIR}/ /app/active-config/
ENV CONSULTANCY_CONFIG=/app/active-config

WORKDIR /app/backend

EXPOSE 8080

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
