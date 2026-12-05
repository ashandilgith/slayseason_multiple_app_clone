FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY pixel/ pixel/
COPY --from=web /web/dist frontend/dist
WORKDIR /app/backend
ENV SLAY_DB=/tmp/slay.db
CMD ["sh", "-c", "uvicorn slay.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
