# RoadWatch - pothole detection + accountability web app, in one container.
#   docker build -t roadwatch .
#   docker run -p 8000:8000 -v "$PWD/data:/app/data" -v "$PWD/models:/app/models" roadwatch
# then open http://localhost:8000  (create staff logins: docker exec -it <id> python -m api.seed --demo)

# ---- 1. build the React web app ----
FROM node:20.17-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# ---- 2. Python app ----
FROM python:3.11.10-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# CPU-only PyTorch (much smaller than the CUDA build); exact versions as in development
RUN pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
COPY requirements-lock.txt ./
RUN pip install -r requirements-lock.txt
COPY . .
COPY --from=web /web/dist ./web/dist
# download the pretrained pothole model at build time so the container works offline
RUN python -c "from src.detector import ensure_model; ensure_model()"
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
