#!/usr/bin/env bash
# Deploy agent-platform to a local kind cluster and run smoke + load tests.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CLUSTER_NAME="${CLUSTER_NAME:-agent-platform}"
IMAGE_NAME="${IMAGE_NAME:-agent-platform:latest}"
NAMESPACE="agent-platform"
API_KEY="${API_KEY:-k8s-loadtest-api-key}"

log() { echo "[k8s-test] $*"; }

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1" >&2; exit 1; }
}

docker_cmd() {
  if docker info >/dev/null 2>&1; then
    docker "$@"
  else
    sudo docker "$@"
  fi
}

kind_cmd() {
  if kind get clusters >/dev/null 2>&1; then
    kind "$@"
  else
    sudo kind "$@"
  fi
}

need_cmd docker
need_cmd kubectl
need_cmd kind

if ! docker info >/dev/null 2>&1 && ! sudo docker info >/dev/null 2>&1; then
  log "Docker daemon not running; attempting to start..."
  sudo dockerd --iptables=false --ip-masq=false --storage-driver=vfs >/tmp/dockerd.log 2>&1 &
  sleep 8
  docker_cmd info >/dev/null
fi

if ! kind_cmd get clusters 2>/dev/null | grep -qx "$CLUSTER_NAME"; then
  log "Creating kind cluster: $CLUSTER_NAME"
  if ! kind_cmd create cluster --name "$CLUSTER_NAME" --wait 120s 2>/tmp/kind-create.log; then
    log "kind cluster creation failed (see /tmp/kind-create.log). Falling back to docker host-network simulation."
    exec "$ROOT/deploy/scripts/docker-stack-test.sh"
  fi
fi

log "Building image: $IMAGE_NAME"
docker_cmd build -t "$IMAGE_NAME" -f "$ROOT/deploy/Dockerfile" "$ROOT"

log "Loading image into kind"
kind_cmd load docker-image "$IMAGE_NAME" --name "$CLUSTER_NAME"

log "Applying Kubernetes manifests"
kubectl apply -f "$ROOT/deploy/k8s/deployment.yaml"

log "Waiting for postgres/redis"
kubectl -n "$NAMESPACE" rollout status deployment/postgres --timeout=180s
kubectl -n "$NAMESPACE" rollout status deployment/redis --timeout=120s

log "Waiting for API deployment"
kubectl -n "$NAMESPACE" rollout status deployment/agent-platform-api --timeout=300s
kubectl -n "$NAMESPACE" rollout status deployment/agent-platform-worker --timeout=180s

log "Starting port-forward on localhost:18080"
kubectl -n "$NAMESPACE" port-forward svc/agent-platform-api 18080:80 >/tmp/agent-platform-pf.log 2>&1 &
PF_PID=$!
trap 'kill $PF_PID 2>/dev/null || true' EXIT

for i in $(seq 1 30); do
  if curl -sf "http://127.0.0.1:18080/health" >/dev/null; then
    break
  fi
  sleep 2
done

BASE_URL="http://127.0.0.1:18080"
log "Smoke test: /health"
curl -sf "$BASE_URL/health" | tee /tmp/health.json
echo

log "Smoke test: /ready"
curl -sf "$BASE_URL/ready" | tee /tmp/ready.json
echo

log "Smoke test: /v1/tools (authenticated)"
curl -sf -H "X-API-Key: $API_KEY" "$BASE_URL/v1/tools" | tee /tmp/tools.json
echo

log "Running load test"
python3 "$ROOT/deploy/scripts/load_test.py" \
  --base-url "$BASE_URL" \
  --api-key "$API_KEY" \
  --concurrency 50 \
  --requests 2000 \
  --output /tmp/loadtest-report.json

log "Deployment and load test completed"
cat /tmp/loadtest-report.json
