# Day 24 — Docker Compose（Phase 5）

> **阶段**：Phase 5 — API / SSE / Deploy  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-23.md](./day-23.md)  
> **下一天**：[day-25.md](./day-25.md)

---

## 学习目标

学完本日后，你应能够：

1. 阅读并解释 `deploy/docker-compose.yml` 四个服务及其依赖关系  
2. 理解 `deploy/Dockerfile` 多阶段构建与运行时入口  
3. 使用 Compose 一键启动 **postgres + redis + api + worker**  
4. 配置容器内 `DATABASE_URL` / `REDIS_URL` 与宿主机开发的差异  
5. 通过容器 healthcheck 判断服务就绪  
6. 用 `docker compose` 排查常见启动失败  

---

## 课前准备

- 已安装 Docker Engine 与 Docker Compose V2  
- 项目根目录存在 `.env`（可从 `.env.example` 复制）  
- 已完成 Day 23（理解 api 与 worker 分工）  

---

## 上午课件（3.5 小时）

### 第 1 节：Compose 拓扑（1.25h）

#### 1.1 服务一览

`deploy/docker-compose.yml` 定义：

| 服务 | 镜像/构建 | 端口 | 职责 |
|------|-----------|------|------|
| `postgres` | `pgvector/pgvector:pg16` | 5432 | 业务库 + 向量 |
| `redis` | `redis:7-alpine` | 6379 | 记忆 + ARQ |
| `api` | `deploy/Dockerfile` | 8000 | FastAPI HTTP |
| `worker` | 同上，不同 command | — | ARQ 消费者 |

#### 1.2 依赖与健康检查

```yaml
api:
  depends_on:
    postgres:
      condition: service_healthy
    redis:
      condition: service_healthy
```

`postgres` healthcheck：`pg_isready -U postgres`  
`api` healthcheck：HTTP `GET http://localhost:8000/health`

**意义**：避免 API 在 DB 未就绪时启动导致迁移/连接风暴。

#### 1.3 网络与 DNS

容器内主机名即服务名：

```yaml
DATABASE_URL: postgresql+asyncpg://postgres:postgres@postgres:5432/agent_platform
REDIS_URL: redis://redis:6379/0
ARQ_REDIS_URL: redis://redis:6379/1
```

宿主机开发时改为 `localhost`；Compose 内必须用服务名 `postgres` / `redis`。

```mermaid
flowchart TB
    subgraph compose [docker-compose network]
        API[api:8000]
        W[worker]
        PG[(postgres:5432)]
        RD[(redis:6379)]
    end
    API --> PG
    API --> RD
    W --> PG
    W --> RD
    Host[宿主机 :8000] --> API
```

---

### 第 2 节：Dockerfile 解读（1.25h）

#### 2.1 构建阶段

```dockerfile
# deploy/Dockerfile
FROM python:3.11-slim AS base
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libpq-dev
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e .

FROM base AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UVICORN_WORKERS=1
COPY deploy/scripts/entrypoint.sh /entrypoint.sh
EXPOSE 8000
CMD ["/entrypoint.sh"]
```

要点：

- `python:3.11-slim` 与项目 `requires-python >= 3.11` 一致  
- `libpq-dev` 供 `asyncpg`/psycopg 编译  
- `pip install -e .` 安装包，非 `requirements.txt`  
- `context: ..` — 构建上下文为仓库根目录  

#### 2.2 入口脚本

`deploy/scripts/entrypoint.sh`：

```sh
WORKERS="${UVICORN_WORKERS:-1}"
exec uvicorn src.main:app \
  --host "${API_HOST:-0.0.0.0}" \
  --port "${API_PORT:-8000}" \
  --workers "${WORKERS}" \
  --timeout-keep-alive 75 \
  --limit-concurrency 1000
```

- API 容器默认走 entrypoint  
- Worker 容器 **覆盖** command：`python -m src.worker_main`  

#### 2.3 同一镜像、不同进程

这是 **十二因子** 实践：一个制品（image），多种进程类型（web / worker）。

---

### 第 3 节：环境变量与卷（1h）

#### 3.1 env_file 与 environment

```yaml
api:
  env_file:
    - ../.env
  environment:
    DATABASE_URL: postgresql+asyncpg://postgres:postgres@postgres:5432/agent_platform
```

`environment` **覆盖** `env_file` 同名变量 — 容器内 DB 地址以 compose 为准。

#### 3.2 持久化卷

```yaml
volumes:
  postgres_data:
```

Postgres 数据在命名卷中， `docker compose down` 不删卷；`down -v` 会清空。

#### 3.3 开发 vs Compose 全栈

| 模式 | 命令 | 适用 |
|------|------|------|
| 仅依赖 | `up -d postgres redis` + 本地 uvicorn | 热重载开发 |
| 全栈 | `up -d` | 验收/演示 |
| 重建 | `build --no-cache api` | Dockerfile 变更后 |

---

## 下午实战手册（4 小时）

### Step 1：仅启动依赖（复习，15 分钟）

```bash
cd $ROOT
docker compose -f deploy/docker-compose.yml up -d postgres redis
docker compose -f deploy/docker-compose.yml ps
```

等待 `healthy`。

### Step 2：构建 API 镜像（30 分钟）

```bash
docker compose -f deploy/docker-compose.yml build api
docker images | grep agent
```

观察构建日志：是否成功 `pip install -e .`。

### Step 3：全栈启动（25 分钟）

```bash
docker compose -f deploy/docker-compose.yml up -d
docker compose -f deploy/docker-compose.yml ps
```

预期 4 个服务：`postgres`、`redis`、`api`、`worker` 均 Up。

### Step 4：健康检查验收（20 分钟）

```bash
curl -s http://localhost:8000/health | python -m json.tool
curl -s http://localhost:8000/ready | python -m json.tool
```

```bash
docker compose -f deploy/docker-compose.yml exec api \
  python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/health').read())"
```

### Step 5：容器内调用 Agent API（30 分钟）

```bash
curl -s -X POST http://localhost:8000/v1/agents/run \
  -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" \
  -d '{"message": "Docker compose test", "stream": false}' | python -m json.tool
```

提交任务并确认 worker 消费：

```bash
curl -s -X POST http://localhost:8000/v1/agents/tasks \
  -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" \
  -d '{"message": "compose worker test"}' | python -m json.tool
```

```bash
docker compose -f deploy/docker-compose.yml logs worker --tail 50
```

### Step 6：进入容器排错（25 分钟）

```bash
docker compose -f deploy/docker-compose.yml exec api sh
# 容器内：
python -c "from src.core.config import get_settings; print(get_settings().database_url)"
env | grep -E 'DATABASE|REDIS|ARQ'
exit
```

### Step 7：重建与清理（25 分钟）

```bash
docker compose -f deploy/docker-compose.yml down
docker compose -f deploy/docker-compose.yml up -d --build
```

练习：修改 `deploy/Dockerfile` 注释一行后 `--build` 验证缓存。

### Step 8：Git 提交（20 分钟）

```bash
git checkout -b cursor/training-day24-7af5
echo "# Day24 Docker Compose 笔记" > notes/day24.md
# 记录：宿主机 vs 容器内 DATABASE_URL 差异
git add notes/day24.md
git commit -m "training: Day24 docker compose 学习笔记"
```

---

## 当日验收清单

- [ ] 能画出 Compose 四服务拓扑图  
- [ ] 能解释 `depends_on: condition: service_healthy`  
- [ ] `docker compose up -d` 后 `/health` 返回 200  
- [ ] Worker 日志有任务处理记录  
- [ ] 能说明 api 与 worker 共用镜像、不同 command  
- [ ] 能使用 `docker compose logs` 排错  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：`api` 一直 restarting？**  
A：`docker compose logs api` 查堆栈；常见原因是 DB 连接串仍指向 `localhost`。

**Q：构建慢？**  
A：确保 `.dockerignore` 排除 `.venv`、`tests`；利用层缓存先 COPY `pyproject.toml`。

**Q：端口 8000 被占用？**  
A：改 `ports: "8001:8000"` 或停掉本地 uvicorn。

**Q：worker 不消费任务？**  
A：确认 `ARQ_REDIS_URL` 与 API 一致；`create_services` 在 worker 进程已执行。

**Q：OpenAI Key 如何传入容器？**  
A：写在 `.env`，`env_file` 自动注入；生产改用 secrets。

---

## 作业与复盘（0.5h）

1. 对比 `deploy/docker-compose.yml` 与 Day 01 仅起 postgres/redis 的差异  
2. 阅读 `deploy/scripts/entrypoint.sh`，说明 `UVICORN_WORKERS` 对 SSE 的影响  
3. 预习明天：`deploy/k8s/deployment.yaml` 与 Compose 的对应关系  
4. 可选：为 `api` 服务添加 `deploy/scripts/wait-for-it.sh` 式 init（本项目用 healthcheck 已足够）  

---

**Day 24 完成标志**：Compose 全栈可运行、理解 Dockerfile 与双进程部署、能独立排错容器启动问题。
