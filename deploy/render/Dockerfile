FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/tsconfig*.json frontend/vite.config.ts frontend/index.html ./
COPY frontend/src src
COPY frontend/public public
# Public ID; must match GOOGLE_CLIENT_ID in backend/app/core/config.py, which verifies the sign-in.
RUN VITE_API_URL=/backend VITE_GOOGLE_CLIENT_ID=955427255350-j8d7eg83h21uf67jmrdja42bgg17jofj.apps.googleusercontent.com npm run build

FROM python:3.12-slim
WORKDIR /srv
ENV ENVIRONMENT=production DEBUG=false MINIO_ENDPOINT=http://127.0.0.1:1 MINIO_REQUIRED=false LOCAL_STORAGE_DIR=/tmp/melodix OPENBLAS_NUM_THREADS=1
COPY backend/requirements.txt ./
# The free preview runs the seeded lessons without the large transcription models.
RUN grep -Ev '^(basic-pitch|demucs|pytest|yt-dlp)' requirements.txt > preview.txt && pip install --no-cache-dir -r preview.txt
COPY backend/app app
COPY backend/alembic alembic
COPY backend/alembic.ini backend/main.py deploy/render/preview.py deploy/render/start.sh ./
COPY --from=ui /ui/dist dist
USER 10001
CMD ["sh", "start.sh"]
