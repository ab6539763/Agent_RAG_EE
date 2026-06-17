# Day 25 — Kubernetes（Phase 5）

> **阶段**：Phase 5 — API / SSE / Deploy  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-24.md](./day-24.md)  
> **下一天**：[day-26.md](./day-26.md)

---

## 学习目标

学完本日后，你应能够：

1. 阅读 `deploy/k8s/deployment.yaml` 中 Namespace、ConfigMap、Secret、Deployment、Service  
2. 将 Day 24 的 Docker 镜像部署到本地 Kubernetes（minikube / kind / Docker Desktop）  
3. 理解 **initContainer** 等待 postgres/redis 就绪的模式  
4. 配置 **liveness / readiness / startup** 探针与 Compose healthcheck 的对应关系  
5. 运行 `pytest tests/api/` 作为集成测试基线  
6. 通过 NodePort `30080` 或 port-forward 访问集群内 API  

---

## 课前准备

- 已完成 Day 24（Docker 镜像可构建）  
- 本地 K8s 集群可用（任选其一）：
  - Docker Desktop Kubernetes  
  - `minikube start`  
  - `kind create cluster`  
- 已安装 `kubectl`  
- 镜像 `agent-platform:latest` 已构建（或可被集群拉取）  

---

## 上午课件（3.5 小时）

### 第 1 节：K8s 资源地图（1.25h）

#### 1.1 单文件多资源

`deploy/k8s/deployment.yaml` 用 `---` 分隔多个资源：

| 顺序 | Kind | 名称 | 作用 |
|------|------|------|------|
| 1 | Namespace | `agent-platform` | 逻辑隔离 |
| 2 | ConfigMap | `agent-platform-config` | 非敏感配置 |
| 3 | Secret | `agent-platform-secrets` | DB/Redis/Key |
| 4 | Service + Deployment | `postgres` | 数据库 |
| 5 | Service + Deployment | `redis` | 缓存/队列 |
| 6 | Deployment | `agent-platform-api` | API 2 副本 |
| 7 | Service | `agent-platform-api` | ClusterIP :80→8000 |
| 8 | Deployment | `agent-platform-worker` | Worker 1 副本 |
| 9 | Service | `agent-platform-api-nodeport` | NodePort 30080 |

#### 1.2 与 Compose 对照

| Compose | Kubernetes |
|---------|------------|
| `services.api` | `Deployment agent-platform-api` |
| `services.worker` | `Deployment agent-platform-worker` |
| `environment` | `ConfigMap` + `Secret` |
| `depends_on: healthy` | `initContainer` + `readinessProbe` |
| `ports: 8000:8000` | `Service NodePort 30080` |

#### 1.3 命名空间

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: agent-platform
```

后续资源均 `namespace: agent-platform`，避免与集群其他应用冲突。

---

### 第 2 节：配置与密钥（1h）

#### 2.1 ConfigMap

```yaml
data:
  APP_ENV: staging
  API_HOST: "0.0.0.0"
  API_PORT: "8000"
  PROMETHEUS_ENABLED: "true"
  UVICORN_WORKERS: "2"
  LOG_LEVEL: "INFO"
```

非敏感、可进 Git 的配置放 ConfigMap。

#### 2.2 Secret

```yaml
stringData:
  SECRET_KEY: "k8s-test-secret-key-must-be-32-chars-min"
  DATABASE_URL: postgresql+asyncpg://postgres:postgres@postgres:5432/agent_platform
  REDIS_URL: redis://redis:6379/0
  ARQ_REDIS_URL: redis://redis:6379/1
  ALLOWED_API_KEYS: '["k8s-loadtest-api-key"]'
```

生产应使用 External Secrets / Sealed Secrets，**勿**将真实密钥提交 Git。

#### 2.3 envFrom 注入

```yaml
containers:
  - name: api
    envFrom:
      - configMapRef:
          name: agent-platform-config
      - secretRef:
          name: agent-platform-secrets
```

与 Compose 的 `env_file` + `environment` 组合等效。

---

### 第 3 节：工作负载与探针（1.25h）

#### 3.1 API Deployment

```yaml
spec:
  replicas: 2
  template:
    spec:
      initContainers:
        - name: wait-for-deps
          image: busybox:1.36
          command: ["sh", "-c", "until nc -z postgres 5432; ..."]
      containers:
        - name: api
          image: agent-platform:latest
          imagePullPolicy: IfNotPresent
```

- **2 副本**：无状态水平扩展（SSE 需注意粘性会话或 Day 29 压测结论）  
- **initContainer**：等 postgres/redis DNS 可连通  

#### 3.2 探针

| 探针 | 路径 | 用途 |
|------|------|------|
| `startupProbe` | `/ready` | 慢启动保护 |
| `livenessProbe` | `/health` | 死锁/僵死重启 |
| `readinessProbe` | `/ready` | 流量切入 |

对应 `src/api/routes` 健康检查端点。

#### 3.3 Worker Deployment

```yaml
command: ["python", "-m", "src.worker_main"]
```

无 HTTP 探针 — worker 健康靠进程存活与日志监控。

#### 3.4 对外访问

```yaml
# NodePort
nodePort: 30080
```

minikube：`minikube service agent-platform-api-nodeport -n agent-platform --url`

---

## 下午实战手册（4 小时）

### Step 1：构建并加载镜像（30 分钟）

```bash
cd $ROOT
docker build -f deploy/Dockerfile -t agent-platform:latest .
```

**minikube**：

```bash
minikube image load agent-platform:latest
```

**kind**：

```bash
kind load docker-image agent-platform:latest
```

### Step 2：应用清单（20 分钟）

```bash
kubectl apply -f deploy/k8s/deployment.yaml
kubectl get all -n agent-platform
```

等待 Pod `Running`：

```bash
kubectl wait --for=condition=ready pod \
  -l app=agent-platform-api \
  -n agent-platform \
  --timeout=300s
```

### Step 3：查看事件与日志（30 分钟）

```bash
kubectl describe pod -n agent-platform -l app=agent-platform-api | tail -30
kubectl logs -n agent-platform -l app=agent-platform-api --tail=50
kubectl logs -n agent-platform -l app=agent-platform-worker --tail=50
```

若 `ImagePullBackOff`：检查镜像是否已 load 到节点。

### Step 4：集群内访问 API（25 分钟）

**Port forward**（通用）：

```bash
kubectl port-forward -n agent-platform svc/agent-platform-api 8080:80
```

另开终端：

```bash
curl -s http://localhost:8080/health | python -m json.tool
```

**NodePort**：

```bash
curl -s http://localhost:30080/health
# 或 minikube ip + NodePort
```

### Step 5：集成测试 — API 套件（45 分钟）

在**宿主机**跑测试（针对 port-forward 地址需自定义 client，默认测本地 app）：

```bash
# 基线：使用 tests 内置 TestClient（mock infra）
pytest tests/api/ -v --tb=short
```

重点文件：

| 测试 | 验证 |
|------|------|
| `tests/api/test_health.py` | `/health` `/ready` |
| `tests/api/test_agents.py` | Agent + SSE + Task |
| `tests/api/test_rag.py` | RAG 检索 |
| `tests/api/test_tools.py` | 工具列表 |
| `tests/api/test_platform.py` | Platform 路由 |

记录通过数；对照 [README.md](./README.md) 结业目标。

### Step 6：K8s 内端到端冒烟（30 分钟）

```bash
curl -s -X POST http://localhost:8080/v1/agents/run \
  -H "X-API-Key: k8s-loadtest-api-key" \
  -H "Content-Type: application/json" \
  -d '{"message": "k8s smoke test", "stream": false}' | python -m json.tool
```

API Key 与 Secret 中 `ALLOWED_API_KEYS` 一致。

### Step 7：滚动更新演练（25 分钟）

```bash
# 改 replicas 或触发滚动
kubectl set image deployment/agent-platform-api \
  api=agent-platform:latest -n agent-platform
kubectl rollout status deployment/agent-platform-api -n agent-platform
```

### Step 8：清理与 Git（15 分钟）

```bash
kubectl delete -f deploy/k8s/deployment.yaml
# 或保留集群仅 scale down

git checkout -b cursor/training-day25-7af5
echo "# Day25 Kubernetes 笔记" > notes/day25.md
git add notes/day25.md
git commit -m "training: Day25 kubernetes 学习笔记"
```

---

## 当日验收清单

- [ ] 能说出 deployment.yaml 中 9 类资源的作用  
- [ ] Pod `agent-platform-api` 与 `worker` 均为 Running  
- [ ] 通过 port-forward 或 NodePort 访问 `/health`  
- [ ] `pytest tests/api/ -v` 全绿（集成测试基线）  
- [ ] 能解释 startup vs liveness vs readiness  
- [ ] 能解释 initContainer 等待依赖的原因  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：`CrashLoopBackOff`？**  
A：`kubectl logs` 查应用；常见为 Secret 中 `DATABASE_URL` 错误或服务名 DNS 不通。

**Q：本地镜像拉取失败？**  
A：设置 `imagePullPolicy: IfNotPresent` 并 `minikube/kind load` 镜像。

**Q：2 副本 SSE 乱序？**  
A：长连接应 sticky session 或单副本；生产用 Ingress + session affinity。

**Q：postgres 数据丢失？**  
A：当前清单无 PVC，Pod 重建数据清空；生产需 StatefulSet + 持久卷。

**Q：与 `cursor/phase5-api-sse-deploy-7af5` 分支关系？**  
A：Day 25 完成应对照该分支验收 K8s + API 全量。

---

## 作业与复盘（0.5h）

1. 画表：Compose service → K8s Deployment 映射  
2. 阅读 `deploy/k8s/deployment.yaml` 中 `resources.requests/limits`  
3. 预习明天：`src/platform/service.py` Console 后端能力  
4. 可选：将 postgres 改为 Helm chart 官方 postgres（对比运维复杂度）  

---

**Day 25 完成标志**：K8s 清单可部署、探针正常、API 集成测试全绿，具备 Phase 5 部署验收能力。
