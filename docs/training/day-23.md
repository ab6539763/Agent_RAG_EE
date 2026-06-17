# Day 23 — SSE 与 ARQ（Phase 5）

> **阶段**：Phase 5 — API / SSE / Deploy  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-22.md](./day-22.md)  
> **下一天**：[day-24.md](./day-24.md)

---

## 学习目标

学完本日后，你应能够：

1. 解释 **SSE（Server-Sent Events）** 协议格式与 Agent 流式响应  
2. 阅读 `src/api/schemas/sse.py` 与 `routes/agents.py` 中 `_sse_generator`  
3. 理解 `src/service/task_service_impl.py` 的任务提交与 handler 注册  
4. 启动 `src/worker_main.py` ARQ worker 并观察任务状态变化  
5. 区分 **同步流式**（HTTP 长连接）与 **异步任务**（队列 + 轮询）  
6. 通过 `pytest tests/api/test_agents.py` 中 SSE 与 task 相关用例  

---

## 课前准备

- 已完成 Day 22（Agent REST API）  
- Redis healthy（ARQ 使用 `ARQ_REDIS_URL`，默认 `redis://localhost:6379/1`）  
- 已安装 `sse-starlette`（`pyproject.toml` 依赖）  

---

## 上午课件（3.5 小时）

### 第 1 节：SSE 流式响应（1.25h）

#### 1.1 为什么用 SSE 而非 WebSocket

| 特性 | SSE | WebSocket |
|------|-----|-----------|
| 方向 | 服务端 → 客户端单向 | 双向 |
| 协议 | 普通 HTTP | 升级握手 |
| 重连 | 原生 `Last-Event-ID` | 需自实现 |
| 场景 | LLM token 流、日志 tail | 协作编辑、游戏 |

Agent token 流天然适合 SSE。

#### 1.2 SSE 报文格式

```text
event: token
data: {"event_type":"token","data":{"content":"你"}}
id: 3

event: run_completed
data: {"event_type":"run_completed","data":{"usage":{...}}}
id: 12
```

- `event` — 事件类型名（对应 `AgentEventType`）  
- `data` — JSON 字符串  
- `id` — 客户端断线重连时携带  

#### 1.3 代码路径

```mermaid
flowchart LR
    Graph[graph.astream] --> SVC[AgentService.stream]
    SVC --> Gen[_sse_generator]
    Gen --> SSE[SSEEvent.from_agent_event]
    SSE --> ESR[EventSourceResponse]
```

`AgentService.stream`（`src/service/agent_service_impl.py`）：

- `async for event in graph.astream(...)`  
- 处理 `TOKEN`、`RUN_COMPLETED`、`ERROR`  
- `finally` 持久化对话与 metrics  

`SSEEvent`（`src/api/schemas/sse.py`）：

```python
@classmethod
def from_agent_event(cls, agent_event: AgentEvent, *, event_id: str | None = None) -> SSEEvent:
    return cls(
        event=agent_event.event_type.value,
        data=agent_event.model_dump_json(),
        id=event_id,
    )
```

---

### 第 2 节：ARQ 异步任务（1.25h）

#### 2.1 何时用异步任务

| 模式 | 适用 |
|------|------|
| SSE 流式 | 用户在线等待、逐 token 展示 |
| ARQ 任务 | 长耗时、需审批、可断线后轮询 |

#### 2.2 `DefaultTaskService`

```python
# src/service/task_service_impl.py
AGENT_TASK_TYPE = "agent_run"

async def submit(self, request, user_id, tenant_id) -> TaskResponse:
    task_id = await self._task_queue.enqueue(TaskDefinition(
        task_type=AGENT_TASK_TYPE,
        payload={..., "user_id": user_id},
        tenant_id=tenant_id,
        created_by=user_id,
    ))
```

Handler：

```python
async def _handle_agent_task(self, record: TaskRecord) -> dict[str, object]:
    run_request = AgentRunRequest(..., stream=False, ...)
    result = await self._agent_service.run(run_request, user_id, tenant_id)
    return {"run_id": str(result.run_id), "answer": result.answer, ...}
```

**关键**：后台任务恒 `stream=False`，避免 worker 持有 HTTP 连接。

#### 2.3 任务状态机

`TaskStatus`（`src/infrastructure/queue`）典型流转：

`pending` → `running` → `completed` / `failed`  
另支持 `waiting_approval`、`cancelled` 等（审批流）。

#### 2.4 Handler 注册时机

`src/service/container.py`：

```python
def register_task_handlers(self) -> None:
    if isinstance(self.task_service, DefaultTaskService):
        self.task_service.register_handlers()
```

`create_services()` 末尾调用，保证 API 与 Worker 使用相同 handler 逻辑。

---

### 第 3 节：Worker 启动（1h）

#### 3.1 `worker_main.py`

```python
# src/worker_main.py
async def main() -> None:
    settings = get_settings()
    infra = await create_infrastructure(settings)
    await infra.startup()
    create_services(infra)  # 注册 handlers
    worker_settings = create_worker_settings(settings, infra.task_queue)
    await run_worker(worker_settings)

if __name__ == "__main__":
    asyncio.run(main())
```

Worker 与 API **共享** infrastructure 装配，避免双份业务逻辑。

#### 3.2 Redis 分库

| URL | 用途 |
|-----|------|
| `REDIS_URL` … `/0` | 短期记忆、熔断 |
| `ARQ_REDIS_URL` … `/1` | ARQ 队列 |

`deploy/docker-compose.yml` 中 `worker` 服务与 `api` 使用相同环境变量。

#### 3.3 双进程架构

```text
Terminal 1: uvicorn src.main:app        # HTTP + SSE
Terminal 2: python -m src.worker_main   # 消费 ARQ
```

仅 API 不启 worker → 任务永远 `pending`。

---

## 下午实战手册（4 小时）

### Step 1：SSE 事件观察（30 分钟）

```bash
curl -N -X POST http://localhost:8000/v1/agents/run \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-local-key" \
  -d '{"message": "数到三", "stream": true}' 2>/dev/null | head -30
```

在笔记中列出见到的 `event:` 类型（如 `run_started`、`token`、`run_completed`）。

### Step 2：Python SSE 客户端（25 分钟）

```bash
python3 - <<'PY'
import httpx

with httpx.Client(timeout=60.0) as client:
    with client.stream(
        "POST",
        "http://localhost:8000/v1/agents/run",
        headers={"X-API-Key": "dev-local-key"},
        json={"message": "ping", "stream": True},
    ) as resp:
        print("content-type:", resp.headers.get("content-type"))
        for line in resp.iter_lines():
            if line:
                print(line[:120])
            if b"run_completed" in line:
                break
PY
```

### Step 3：启动 Worker（30 分钟）

```bash
docker compose -f deploy/docker-compose.yml up -d redis
python -m src.worker_main
```

另开终端提交任务：

```bash
curl -s -X POST http://localhost:8000/v1/agents/tasks \
  -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" \
  -d '{"message": "ARQ worker 测试"}' | python -m json.tool
```

轮询直到 `status` 为 `completed`：

```bash
# 替换 TASK_ID
watch -n 2 curl -s http://localhost:8000/v1/agents/tasks/TASK_ID \
  -H "X-API-Key: dev-local-key"
```

### Step 4：Docker Compose 一键 worker（25 分钟）

```bash
docker compose -f deploy/docker-compose.yml up -d worker
docker compose -f deploy/docker-compose.yml logs -f worker
```

观察 worker 日志中的任务执行记录。

### Step 5：对比 stream vs task（20 分钟）

| 维度 | SSE `/run` | ARQ `/tasks` |
|------|------------|--------------|
| HTTP 状态 | 200 长连接 | 202 |
| 结果获取 | 事件流 | GET 轮询 |
| 需 worker | 否 | 是 |
| 记忆持久化 | stream finally | run 完成后 |

### Step 6：运行测试（25 分钟）

```bash
pytest tests/api/test_agents.py::test_run_agent_sse -v
pytest tests/api/test_agents.py::test_submit_task -v
```

### Step 7：阅读 queue 基础设施（30 分钟）

```bash
ls src/infrastructure/queue/
cat src/infrastructure/queue/worker.py
```

理解 `create_worker_settings` 如何引用已注册的 handlers。

### Step 8：Git 提交（15 分钟）

```bash
git checkout -b cursor/training-day23-7af5
echo "# Day23 SSE 与 ARQ 笔记" > notes/day23.md
git add notes/day23.md
git commit -m "training: Day23 SSE and ARQ 学习笔记"
```

---

## 当日验收清单

- [ ] 能解释 SSE 三字段：`event` / `data` / `id`  
- [ ] curl 流式调用可见 `text/event-stream`  
- [ ] Worker 启动后任务从 `pending` → `completed`  
- [ ] 理解 `stream=False` 在 `_handle_agent_task` 中的原因  
- [ ] 理解 `ARQ_REDIS_URL` 与 `REDIS_URL` 分库  
- [ ] `pytest tests/api/test_agents.py` SSE/task 用例通过  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：SSE 连接立刻断开？**  
A：检查反向代理是否缓冲（Nginx 需 `X-Accel-Buffering: no`）；uvicorn 本地一般无此问题。

**Q：任务 completed 但 `result` 为空？**  
A：查 worker 日志与 `TaskRecord.result` 序列化；确认 handler 返回 dict。

**Q：Worker 与 API 版本不一致？**  
A：两者应同镜像/同代码部署；handler 名不一致会导致任务无人消费。

**Q：能否对 task 也做 SSE？**  
A：可扩展 WebSocket/SSE 推送任务进度；当前设计为轮询 `GET /tasks/{id}`。

---

## 作业与复盘（0.5h）

1. 阅读 `src/agents/events.py` 中 `AgentEventType` 枚举  
2. 回答：为什么 `_sse_generator` 要自增 `event_counter` 作为 `id`？  
3. 预习明天：`deploy/docker-compose.yml` 如何同时起 api 与 worker？  
4. 可选：用浏览器 `EventSource` API 消费 `/v1/agents/run`（需处理 POST 限制，可用 polyfill）  

---

**Day 23 完成标志**：SSE 流式可观测、ARQ worker 可消费任务、理解双进程部署模型。
