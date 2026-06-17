#!/usr/bin/env bash
# Simulate k8s deployment topology using Docker host-network when kind is unavailable.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
IMAGE_NAME="${IMAGE_NAME:-agent-platform:latest}"
API_KEY="${API_KEY:-k8s-loadtest-api-key}"

log() { echo "[docker-stack] $*"; }

docker_cmd() {
  if docker info >/dev/null 2>&1; then docker "$@"; else sudo docker "$@"; fi
}

if ! docker_cmd info >/dev/null 2>&1; then
  sudo dockerd --iptables=false --ip-masq=false --storage-driver=vfs >/tmp/dockerd.log 2>&1 &
  sleep 8
fi

log "Building image"
docker_cmd build -t "$IMAGE_NAME" -f "$ROOT/deploy/Dockerfile" "$ROOT"

log "Starting postgres + redis"
docker_cmd rm -f ap-postgres ap-redis ap-api-1 ap-api-2 ap-worker 2>/dev/null || true
docker_cmd run -d --name ap-postgres --network host \
  -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=agent_platform \
  pgvector/pgvector:pg16
docker_cmd run -d --name ap-redis --network host redis:7-alpine

for i in $(seq 1 30); do
  docker_cmd exec ap-postgres pg_isready -U postgres >/dev/null 2>&1 && break
  sleep 2
done

common_env=(
  -e APP_ENV=staging
  -e SECRET_KEY=k8s-test-secret-key-must-be-32-chars-min
  -e DATABASE_URL=postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/agent_platform
  -e REDIS_URL=redis://127.0.0.1:6379/0
  -e ARQ_REDIS_URL=redis://127.0.0.1:6379/1
  -e ALLOWED_API_KEYS='["'"$API_KEY"'"]'
  -e UVICORN_WORKERS=2
)

log "Starting API replicas + worker"
docker_cmd run -d --name ap-api-1 --network host "${common_env[@]}" -e API_PORT=8000 "$IMAGE_NAME"
docker_cmd run -d --name ap-api-2 --network host "${common_env[@]}" -e API_PORT=8001 "$IMAGE_NAME"
docker_cmd run -d --name ap-worker --network host "${common_env[@]}" "$IMAGE_NAME" python -m src.worker_main

sleep 15
curl -sf http://127.0.0.1:8000/health >/dev/null
curl -sf http://127.0.0.1:8000/ready >/dev/null

log "Smoke test: platform console"
curl -sf http://127.0.0.1:8000/console/ | head -c 200
echo

log "Smoke test: platform overview"
curl -sf -H "X-API-Key: $API_KEY" http://127.0.0.1:8000/platform/overview | head -c 300
echo

log "Running load test on replica :8000"
python3 "$ROOT/deploy/scripts/load_test.py" \
  --base-url http://127.0.0.1:8000 \
  --api-key "$API_KEY" \
  --concurrency 50 \
  --requests 2000 \
  --output /tmp/loadtest-8000.json

log "Running load test on replica :8001"
python3 "$ROOT/deploy/scripts/load_test.py" \
  --base-url http://127.0.0.1:8001 \
  --api-key "$API_KEY" \
  --concurrency 50 \
  --requests 2000 \
  --output /tmp/loadtest-8001.json

log "Load test reports:"
cat /tmp/loadtest-8000.json
cat /tmp/loadtest-8001.json
