# Day 26 — Platform 后端（Phase 6）

> **阶段**：Phase 6 — Platform Console  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-25.md](./day-25.md)  
> **下一天**：[day-27.md](./day-27.md)

---

## 学习目标

学完本日后，你应能够：

1. 阅读 `src/platform/service.py` 中 `PlatformConsoleService` 的核心方法  
2. 掌握 `src/api/routes/platform.py` 全部 Console API 端点与权限 `platform:access`  
3. 调用 `/v1/platform/overview` 获取健康与功能列表  
4. 通过 Platform API 触发后台 **pytest** 与 **压测** 任务  
5. 理解 `AppContainer` 如何挂载 `platform_service`  
6. 通过 `pytest tests/api/test_platform.py tests/platform/test_service.py`  

---

## 课前准备

- 已完成 Phase 5（API 可运行、测试基线熟悉）  
- 了解 `PlatformHealthChecker`（`src/core/health.py`）  
- 权限系统含 `platform:access`（开发用户默认拥有）  

---

## 上午课件（3.5 小时）

### 第 1 节：Platform 层定位（1h）

#### 1.1 为什么单独建 Platform 包

| 包 | 受众 | 职责 |
|----|------|------|
| `src/service/` | 业务 API 消费者 | Agent、RAG、Task |
| `src/platform/` | 开发者/运维 Console | 概览、测跑、压测、指标摘要 |

Platform **不是**核心业务路径，但提升可观测性与开发效率。

#### 1.2 功能列表

`get_overview()` 返回 `allowed_features`：

```python
allowed_features=[
    "agent_playground",
    "api_explorer",
    "test_runner",
    "load_test",
    "task_manager",
    "rag_manager",
    "metrics",
]
```

与 Day 27 Console 前端页面对应。

#### 1.3 装配位置

```python
# src/api/container.py
platform_service = PlatformConsoleService(
    settings=resolved,
    health_checker=infra.health_checker,
)
return AppContainer(infra=infra, services=services, platform_service=platform_service)
```

路由通过 `_platform_service(container)` 取出实例，**不**经过 `ServiceContainer`。

```mermaid
flowchart TB
    Console[浏览器 Console] --> PR[routes/platform.py]
    PR --> PCS[PlatformConsoleService]
    PCS --> HC[PlatformHealthChecker]
    PCS --> Pytest[subprocess pytest]
    PCS --> Load[deploy/scripts/load_test.py]
```

---

### 第 2 节：`PlatformConsoleService` 详解（1.25h）

#### 2.1 概览与配置

**`get_overview()`** — 聚合：

- `version` — `src.__version__`  
- `app_env` — development/staging/production  
- `health_status` / `ready_status` — liveness / readiness  
- `components` — DB、Redis、LLM 等分项  

**`get_settings_summary()`** — 脱敏配置：

```python
database_url_masked=_mask_url(self._settings.database_url)
allowed_api_keys_count=len(self._settings.allowed_api_keys)
```

密钥不明文返回。

#### 2.2 API Explorer 数据

**`list_openapi_endpoints(openapi_schema)`** — 解析 FastAPI OpenAPI JSON，生成：

```python
OpenAPIEndpointSummary(method, path, summary, tags)
```

供 Console「API 浏览器」展示，无需手写路由表。

#### 2.3 后台任务：测试与压测

**`run_tests(request: TestRunRequest)`**：

```python
cmd = ["python3", "-m", "pytest", *request.paths, "-q", "--tb=short"]
asyncio.create_task(self._execute_tests(run_id, request))
```

- 立即返回 `TestRunResult(status=RUNNING)`  
- 子进程跑 pytest，解析输出填 `passed/failed/coverage`  
- 结果存内存 `_test_runs`（进程重启丢失 — 开发态可接受）  

**`run_load_test(request: LoadTestRequest)`**：

- 调用 `deploy/scripts/load_test.py`  
- 输出 JSON 到 `tmp/loadtest-{run_id}.json`  

#### 2.4 指标摘要

**`get_metrics_summary(metrics_text)`** — 解析 Prometheus text format，提取 `agent_platform_*` 计数器供仪表盘高亮。

---

### 第 3 节：`routes/platform.py` API（1.25h）

#### 3.1 端点一览

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/v1/platform/overview` | 仪表盘概览 |
| `GET` | `/v1/platform/settings` | 脱敏配置 |
| `GET` | `/v1/platform/endpoints` | OpenAPI 端点列表 |
| `POST` | `/v1/platform/tests/run` | 启动 pytest |
| `GET` | `/v1/platform/tests` | 最近测试运行 |
| `GET` | `/v1/platform/tests/{run_id}` | 单次测试详情 |
| `POST` | `/v1/platform/loadtest/run` | 启动压测 |
| `GET` | `/v1/platform/loadtest` | 压测列表 |
| `GET` | `/v1/platform/loadtest/{run_id}` | 压测详情 |
| `GET` | `/v1/platform/metrics/summary` | 指标摘要 |
| `GET` | `/v1/platform/tasks/recent` | 任务列表占位 |
| `GET` | `/v1/platform/console` | 跳转 `/console/` |

#### 3.2 权限

```python
permissions.require_permission(user, "platform:access")
```

与 `agent:run`、`rag:read` 分离 — 最小权限原则。

#### 3.3 获取 OpenAPI Schema

```python
@router.get("/endpoints")
async def list_endpoints(request: Request, container, user, permissions):
    schema = request.app.openapi()
    return _platform_service(container).list_openapi_endpoints(schema)
```

复用 FastAPI 自动生成文档，单一事实来源。

---

## 下午实战手册（4 小时）

### Step 1：启动 API（10 分钟）

```bash
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

### Step 2：Overview 与 Settings（25 分钟）

```bash
curl -s http://localhost:8000/v1/platform/overview \
  -H "X-API-Key: dev-local-key" | python -m json.tool

curl -s http://localhost:8000/v1/platform/settings \
  -H "X-API-Key: dev-local-key" | python -m json.tool
```

记录：`health_status`、`components` 数量、`allowed_features`。

### Step 3：API Explorer（20 分钟）

```bash
curl -s http://localhost:8000/v1/platform/endpoints \
  -H "X-API-Key: dev-local-key" | python -m json.tool | head -60
```

在输出中找到一个 `agents` 标签的端点与一个 `platform` 标签的端点。

### Step 4：触发测试运行（45 分钟）

```bash
RUN=$(curl -s -X POST http://localhost:8000/v1/platform/tests/run \
  -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" \
  -d '{"paths": ["tests/api/test_health.py"], "coverage": false}')
echo "$RUN" | python -m json.tool
RUN_ID=$(echo "$RUN" | python -c "import sys,json; print(json.load(sys.stdin)['id'])")

# 轮询直到 completed
for i in 1 2 3 4 5 6 7 8 9 10; do
  curl -s "http://localhost:8000/v1/platform/tests/$RUN_ID" \
    -H "X-API-Key: dev-local-key" | python -m json.tool | grep -E '"status"|"passed"'
  sleep 3
done
```

### Step 5：Metrics 摘要（20 分钟）

```bash
curl -s http://localhost:8000/v1/platform/metrics/summary \
  -H "X-API-Key: dev-local-key" | python -m json.tool
```

对照直接访问：

```bash
curl -s http://localhost:8000/metrics | head -20
```

### Step 6：Load test（可选，30 分钟）

```bash
curl -s -X POST http://localhost:8000/v1/platform/loadtest/run \
  -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" \
  -d '{"concurrency": 2, "requests": 10}' | python -m json.tool
```

### Step 7：运行 Platform 测试（30 分钟）

```bash
pytest tests/api/test_platform.py tests/platform/test_service.py -v
```

阅读 `tests/platform/test_service.py` 如何 mock `health_checker`。

### Step 8：Console 跳转与源码走读（40 分钟）

```bash
curl -sI http://localhost:8000/v1/platform/console | grep -i location
```

阅读顺序：

1. `src/platform/models.py` — `PlatformOverview`、`TestRunRequest`  
2. `src/platform/service.py` — `_execute_tests`、`_parse_pytest_summary`  
3. `src/api/routes/platform.py` — 路由与权限  

### Step 9：Git 提交（20 分钟）

```bash
git checkout -b cursor/training-day26-7af5
echo "# Day26 Platform 后端笔记" > notes/day26.md
git add notes/day26.md
git commit -m "training: Day26 platform backend 学习笔记"
```

---

## 当日验收清单

- [ ] 能列出 Platform API 主要端点（至少 8 个）  
- [ ] `/v1/platform/overview` 返回健康与 features  
- [ ] `/v1/platform/settings` 中数据库 URL 已脱敏  
- [ ] 成功触发一次 `tests/run` 并拿到 `completed` 结果  
- [ ] 理解 `PlatformConsoleService` 与 `ServiceContainer` 的区别  
- [ ] `pytest tests/api/test_platform.py tests/platform/test_service.py` 通过  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：`tests/run` 一直 `running`？**  
A：pytest 路径错误或大套件耗时长；检查 `request.paths` 与 API 进程 `cwd`（应为项目根）。

**Q：压测失败？**  
A：确认 `deploy/scripts/load_test.py` 存在且 API 可从本机访问；查看 `tmp/loadtest-*.json`。

**Q：无 `platform:access` 权限？**  
A：检查 `DEV_USER_PERMISSIONS` 或 JWT claims；生产需显式授权。

**Q：测试历史重启后消失？**  
A：`_test_runs` 为内存存储；生产可接 Redis/DB（扩展作业）。

**Q：与 `PLATFORM_CONSOLE_ENABLED` 关系？**  
A：K8s Secret 可关闭 Console；路由仍注册时需中间件或 feature flag 二次拦截。

---

## 作业与复盘（0.5h）

1. 阅读 `src/platform/models.py` 全部模型  
2. 回答：为什么 `run_tests` 用 `asyncio.create_task` 而非 `await` 子进程？  
3. 预习 Day 27：Console 静态前端如何调用这些 API？  
4. 对照分支 `cursor/platform-console-7af5`  
5. 可选：为 `list_test_runs` 增加分页参数设计（只写方案不写代码）  

---

**Day 26 完成标志**：熟悉 Platform 后端 API、能远程触发 pytest、理解 Console 与核心业务的分层，Phase 6 后端入门完成。
