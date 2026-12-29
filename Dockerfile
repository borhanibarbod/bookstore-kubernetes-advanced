FROM node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/build.mjs ./
COPY frontend/src ./src
COPY frontend/public ./public
RUN npm run build

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY app/app.py app/wsgi.py app/telemetry.py ./
COPY app/static/openapi.json ./static/openapi.json
COPY --from=ui /ui/dist ./static/ui
COPY --chmod=755 app/start.sh ./start.sh
USER 10001:10001
EXPOSE 5000
ENTRYPOINT ["/app/start.sh"]
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--threads", "2", "--graceful-timeout", "25", "--worker-tmp-dir", "/tmp", "--no-control-socket", "--access-logfile", "-", "wsgi:app"]
