FROM python:3.11-slim

# Keep the repo layout (backend/, shared/, config folders) so a relative CONSULTANCY_CONFIG
# resolves against the repo root, as it does locally. CONSULTANCY_CONFIG has no default:
# set it on the host (for example to config.demo or your own config folder).
WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ backend/
COPY shared/ shared/
COPY config.demo/ config.demo/

WORKDIR /app/backend

EXPOSE 8080

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
