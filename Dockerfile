FROM node:24-bookworm-slim AS web
WORKDIR /app
COPY package.json package-lock.json ./
COPY frontend/package.json frontend/
RUN npm ci
COPY frontend/ frontend/
RUN npm run build

FROM python:3.15-slim-bookworm
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
RUN useradd -m -u 10001 store && mkdir backend/data && chown store:store backend/data
COPY backend/ backend/
COPY --from=web /app/frontend/dist frontend/dist
USER store
EXPOSE 3030
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3030/api/ready',timeout=4)"]
CMD ["python", "-m", "uvicorn", "backend.container:app", "--host", "0.0.0.0", "--port", "3030"]
