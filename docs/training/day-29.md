# Day 29 — 压测与生产检查清单

> **阶段**：Phase 6 — 性能与上线准备  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-28.md](./day-28.md)  
> **下一天**：[day-30.md](./day-30.md)

---

## 学习目标

学完本日后，你应能够：

1. 使用 `deploy/scripts/load_test.py` 对 API 进行 HTTP 压测并解读报告  
2. 说出 RPS、成功率、P95/P99 延迟的定义与验收参考值  
3. 在 Console **压测中心** 配置并发与请求数并查看历史  
4. 逐项完成 [开发手册 §10.4 生产检查清单](../开发手册_中文版.md#104-生产检查清单)  
5. 审查 `.env` 与 Git 历史，确保**无生产密钥入库**  

---

## 课前准备

- Day 28 测试全绿（压测前建议服务稳定）  
- API 可访问：`http://127.0.0.1:8000` 或 Docker Compose 栈  
- 生产压测用 Key：与 `ALLOWED_API_KEYS` 一致（脚本默认 `k8s-loadtest-api-key` 需与部署配置对齐）  
- 阅读 `deploy/scripts/load_test.py` 源码（约 170 行）  

---

## 上午课件（3.5 小时）

### 第 1 节：压测指标基础（1h）

#### 1.1 核心指标

| 指标 | 含义 | 健康参考 |
|------|------|----------|
| **RPS** | Requests Per Second，每秒完成请求数 | 越高越好，需结合 CPU |
| **成功率** | `success / total` | 结业要求 **100%**（0 失败） |
| **平均延迟** | 所有请求耗时均值 | 辅助参考 |
| **P95** | 95% 请求低于该延迟（ms） | 关注长尾 |
| **P99** | 99% 请求低于该延迟 | 极端情况 |

#### 1.2 为何要压 `/health` 以外的端点

`load_test.py` 覆盖端点：

```text
GET  /health
GET  /ready
GET  /metrics
GET  /v1/tools          (需 X-API-Key)
GET  /console/
GET  /platform/overview (需 X-API-Key)
POST /v1/rag/search     (需 X-API-Key + JSON body)
```

仅打 `/health` 无法发现：鉴权中间件、RAG 检索、静态文件挂载的瓶颈。

#### 1.3 并发模型

```python
semaphore = asyncio.Semaphore(concurrency)
tasks = [worker(...) for _ in range(concurrency)]
await asyncio.gather(*tasks)
```

- `concurrency`：同时 in-flight 的请求上限  
- `total_requests`：总工作量，均分到各 worker 的 `iterations`  
- `httpx.Limits(max_connections=concurrency * 2)`：连接池与并发匹配  

---

### 第 2 节：`load_test.py` 源码导读（1.25h）

#### 2.1 `EndpointResult` 数据类

```python
@dataclass
class EndpointResult:
    name: str
    total: int = 0
    success: int = 0
    failures: int = 0
    latencies_ms: list[float] = field(default_factory=list)
    errors: dict[str, int] = field(default_factory=dict)
```

`summary()` 计算：

- `success_rate = success / total`  
- `latency_ms`: min, avg, **p95**, **p99**, max  

#### 2.2 `hit_endpoint`

- `httpx.AsyncClient.request(..., timeout=30.0)`  
- `status_code < 400` 为成功  
- 异常记入 `errors` 字典（如 `ReadTimeout`）  

#### 2.3 `run_load_test` 返回结构

```json
{
  "base_url": "http://127.0.0.1:8000",
  "concurrency": 50,
  "duration_seconds": 12.34,
  "total_requests": 14000,
  "total_failures": 0,
  "requests_per_second": 1135.2,
  "endpoints": [ /* 每端点 summary */ ],
  "passed": true
}
```

`passed: total_failures == 0`；CLI 失败时 `sys.exit(1)`。

#### 2.4 CLI 参数

| 参数 | 默认 | 说明 |
|------|------|------|
| `--base-url` | `http://127.0.0.1:18080` | 本地常改为 `8000` |
| `--api-key` | `k8s-loadtest-api-key` | 写入 `X-API-Key` 头 |
| `--concurrency` | `50` | 并发协程数 |
| `--requests` | `2000` | 总请求规模（会 × 端点数） |
| `--output` | `/tmp/loadtest-report.json` | JSON 报告路径 |

---

### 第 3 节：生产检查清单（1.25h）

摘自 [开发手册 §10.4](../开发手册_中文版.md#104-生产检查清单)：

| # | 检查项 | 说明 |
|---|--------|------|
| 1 | `APP_ENV=production` | 关闭开发免登录 |
| 2 | `SECRET_KEY` | ≥32 字符强随机，禁止用示例值 |
| 3 | `ALLOWED_API_KEYS` | 生产专用 Key，轮换策略 |
| 4 | `OPENAI_API_KEY` 等 | 模型供应商密钥走密钥管理 |
| 5 | Postgres / Redis | 托管或持久卷，非临时容器 |
| 6 | `/ready` 探针 | K8s/Ingress 就绪检查 |
| 7 | Prometheus | 抓取 `/metrics` |

#### 3.1 开发 vs 生产差异

| 配置 | development | production |
|------|-------------|------------|
| Console 访问 | 免 `X-API-Key` | 必须带 Key |
| `debug` | 可能为 true | 应为 false |
| 错误详情 | 可能更详细 | 避免泄露堆栈 |

#### 3.2 密钥不进 Git

```bash
git log -p -- .env
git grep -i "sk-" -- ':!.env.example'
```

- 仅 `.env.example` 可提交占位符  
- 误提交需轮换密钥并 `git filter-repo`（高阶）  

#### 3.3 K8s 与 Compose

- Compose：`deploy/docker-compose.yml` 适合本地与集成测试  
- K8s：`deploy/k8s/deployment.yaml`，API 2 副本 + Worker + NodePort  
- 一键栈测：`bash deploy/scripts/docker-stack-test.sh`（含压测钩子）  

---

## 下午实战手册（4 小时）

### Step 1：启动被测服务（20 分钟）

**方式 A — 本地 uvicorn**

```bash
source .venv/bin/activate
docker compose -f deploy/docker-compose.yml up -d postgres redis
uvicorn src.main:app --host 0.0.0.0 --port 8000
```

**方式 B — 全 Docker 栈**

```bash
docker compose -f deploy/docker-compose.yml up --build -d
```

确认：

```bash
curl -s http://127.0.0.1:8000/health | python -m json.tool
```

### Step 2：CLI 压测（标准场景）（45 分钟）

```bash
python3 deploy/scripts/load_test.py \
  --base-url http://127.0.0.1:8000 \
  --api-key dev-local-key \
  --concurrency 50 \
  --requests 2000 \
  --output /tmp/loadtest-day29.json
```

> 将 `--api-key` 改为你 `.env` 中 `ALLOWED_API_KEYS` 的实际值。

记录：

- `requests_per_second`  
- 各端点 `success_rate`  
- 最慢端点的 `latency_ms.p95`  
- `passed` 是否为 `true`  

```bash
python3 -c "import json; print(json.dumps(json.load(open('/tmp/loadtest-day29.json')), indent=2)[:2000])"
```

### Step 3：Console 压测中心（30 分钟）

1. 打开 http://localhost:8000/console/ → **压测中心**  
2. 并发 `50`，请求 `2000`，Base URL 留空（同源）  
3. 点击「开始压测」，观察轮询状态  
4. 对比 CLI 报告与 UI 历史表：RPS、成功率、P95  

理解：`POST /platform/loadtest/run` 内部调用同一套压测逻辑。

### Step 4：高压场景（可选）（30 分钟）

```bash
python3 deploy/scripts/load_test.py \
  --base-url http://127.0.0.1:8000 \
  --api-key dev-local-key \
  --concurrency 100 \
  --requests 5000 \
  --output /tmp/loadtest-high.json
```

参考 [§11.3 验收标准](../开发手册_中文版.md#113-验收标准参考)：

| 场景 | 并发 | 请求数 | 失败率 |
|------|------|--------|--------|
| 标准 | 50 | 10,000 | 0% |
| 高压 | 100 | 25,000 | 0% |

若失败：查 API 日志、连接数、Postgres `max_connections`。

### Step 5：生产检查清单实操（60 分钟）

复制清单到 `notes/day29-production-checklist.md`：

```markdown
# Day 29 生产检查清单

- [ ] APP_ENV=production（仅审查用副本 .env.prod，不提交）
- [ ] SECRET_KEY 已更换为 openssl rand -hex 32 生成值
- [ ] ALLOWED_API_KEYS 已配置生产 Key
- [ ] OPENAI_API_KEY 已配置（或明确使用 BM25 降级策略）
- [ ] Postgres/Redis 持久化方案已记录
- [ ] /ready 探针命令已写入 Runbook
- [ ] Prometheus 可抓取 /metrics
- [ ] Git 无真实密钥
```

逐项验证命令示例：

```bash
# 强随机 SECRET_KEY
openssl rand -hex 32

# 生产模式 ready（需先以 production 配置启动）
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/ready

# 无 Key 应 401 的路径（production 下）
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/v1/tools
```

### Step 6：配置 diff 审查（30 分钟）

```bash
diff -u .env.example .env | head -40
```

确认：

- `.env` 在 `.gitignore` 中  
- 示例文件无真实 `sk-` 前缀密钥  
- `DATABASE_URL` / `REDIS_URL` 生产值与开发分离  

### Step 7：撰写压测小结（25 分钟）

在笔记中填写表格：

| 端点 | 成功率 | P95 (ms) | 备注 |
|------|--------|----------|------|
| health | | | |
| rag_search | | | |
| ... | | | |

```bash
git add notes/day29-production-checklist.md notes/day29-loadtest.md
git commit -m "training: Day29 压测报告与生产检查清单"
```

---

## 当日验收清单

- [ ] `load_test.py` 标准场景 `passed: true`，失败率为 0  
- [ ] 能解释 RPS、P95 及 `EndpointResult.summary()` 计算方式  
- [ ] Console 压测中心跑通并留存截图  
- [ ] 生产检查清单 7 项均已审查并记录  
- [ ] 确认 Git 无泄露密钥  
- [ ] 压测 JSON 报告已存档（`/tmp` 或 `notes/`）  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：大量 `HTTP 401`？**  
A：`--api-key` 与 `ALLOWED_API_KEYS` 不一致；或 `APP_ENV=production` 但未带头。

**Q：`rag_search` 超时？**  
A：无 Embedding Key 时走 BM25 仍应快速返回；查 DB 连接与索引。

**Q：RPS 很低但 CPU 不高？**  
A：可能 `concurrency` 过小或本机单核；或网络 loopback 瓶颈；先保证 `passed`。

**Q：`--base-url` 默认 18080？**  
A：K8s NodePort 示例端口；本地务必显式传 `8000`。

**Q：压测能否对生产环境跑？**  
A：课程禁止对未授权生产环境压测；仅在本地/预发演练。

---

## 作业与复盘（0.5h）

1. 阅读 [开发手册 §11 压测与验收](../开发手册_中文版.md#11-压测与验收)  
2. 列出明天结业答辩 Demo 的 5 个步骤顺序  
3. 预习 `cursor/dev-manual-zh-7af5` 分支与结业 10 项验收  

---

**Day 29 完成标志**：压测报告达标、生产检查清单已审查，具备上线前自查能力。
