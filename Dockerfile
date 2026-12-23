FROM node:22-bookworm-slim AS builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 reviewer && mkdir /app/state && chown reviewer:reviewer /app/state
COPY atomguard/ atomguard/
COPY examples/atoms-call.json examples/atoms-call.json
COPY --from=builder /app/atomguard/static/ atomguard/static/
USER reviewer
EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=4s CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/health',timeout=2)"
CMD ["python","-m","uvicorn","atomguard.app:app","--host","0.0.0.0","--port","8000","--no-access-log"]
