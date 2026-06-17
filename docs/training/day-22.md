# Day 22 — Agent REST API（Phase 5）

> **阶段**：Phase 5 — API / SSE / Deploy  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-21.md](./day-21.md)  
> **下一天**：[day-23.md](./day-23.md)

---

## 学习目标

学完本日后，你应能够：

1. 阅读 `src/api/routes/agents.py` 全部端点与权限检查  
2. 掌握 `src/api/schemas/agent.py` 中请求/响应模型与校验规则  
3. 区分 **同步 JSON 响应**（`stream=false`）与 **SSE 流**（`stream=true`，Day 23 深入）  
4. 使用 curl / httpx 调用 `POST /v1/agents/run` 与任务相关 API  
5. 通过 `pytest tests/api/test_agents.py`  
6. 在 Swagger `/docs` 中调试 Agent 接口  

---

## 课前准备

- 已完成 Day 21（Service 层与 deps）  
- API 可启动：`uvicorn src.main:app --reload`  
- 熟悉 HTTP 状态码：200、202、401、422  

---

## 上午课件（3.5 小时）

### 第 1 节：Agent API 全景（1h）

#### 1.1 路由挂载

`src/api/main.py` 将 `agents.router` 注册到 `/v1` 前缀下，完整路径示例：

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/v1/agents/run` | 执行 Agent（默认 SSE） |
| `POST` | `/v1/agents/tasks` | 提交异步任务（202） |
| `GET` | `/v1/agents/tasks/{task_id}` | 查询任务状态 |
| `POST` | `/v1/agents/tasks/{task_id}/approve` | 人工审批 |
| `POST` | `/v1/agents/tasks/{task_id}/cancel` | 取消任务 |
| `POST` | `/v1/agents/tasks/{task_id}/resume` | 恢复暂停任务 |

#### 1.2 横切关注点

每个 handler 典型模式：

```python
permissions.require_permission(user, "agent:run")
```

- `CurrentUserDep` — 鉴权用户与 `tenant_id`  
- `PermissionCheckerDep` — RBAC  
- `AgentServiceDep` / `TaskServiceDep` — 业务委托  

#### 1.3 请求生命周期

```mermaid
sequenceDiagram
    participant C as Client
    participant R as routes/agents.py
    participant D as deps.py
    participant S as AgentService

    C->>R: POST /v1/agents/run
    R->>D: get_current_user
    D-->>R: AuthenticatedUser
    R->>D: require_permission agent:run
    R->>S: run() or stream()
    S-->>R: AgentRunResult / events
    R-->>C: JSON or SSE
```

---

### 第 2 节：Schema 设计（1.25h）

#### 2.1 `AgentRunRequest`

```python
# src/api/schemas/agent.py
class AgentRunRequest(BaseModel):
    message: str = Field(min_length=1, max_length=32000)
    session_id: str | None = None
    agent_type: str = Field(default="react", pattern="^(react|planner_executor|multi_agent)$")
    model: str | None = None
    tools: list[str] | None = None
    system_prompt: str | None = Field(default=None, max_length=8000)
    stream: bool = Field(default=True, description="Enable SSE streaming")
    metadata: dict[str, Any] = Field(default_factory=dict)
```

要点：

- `agent_type` 用正则约束，防注入非法图类型  
- `stream` 默认 `True` — API 默认流式体验  
- `tools=None` 表示启用全部允许的工具  

#### 2.2 `AgentRunResponse`（非流式）

```python
class AgentRunResponse(BaseModel):
    run_id: UUID
    session_id: str
    answer: str
    iterations: int
    token_usage: dict[str, int]
    duration_ms: float
```

#### 2.3 任务 Schema

- `TaskSubmitRequest` — 无 `stream` 字段（后台恒非流式）  
- `TaskResponse` — 含 `TaskStatus`、时间戳、`result` / `error`  
- `TaskApprovalRequest` — `approved: bool` + 可选 `comment`  

---

### 第 3 节：`routes/agents.py` 实现（1.25h）

#### 3.1 `run_agent` 分支

```python
@router.post("/run")
async def run_agent(request, user, agent_service, permissions):
    permissions.require_permission(user, "agent:run")
    if request.stream:
        events = agent_service.stream(request, user.user_id, user.tenant_id)
        return EventSourceResponse(_sse_generator(events))
    result = await agent_service.run(request, user.user_id, user.tenant_id)
    return AgentRunResponse(...)
```

- 流式：`EventSourceResponse` + `_sse_generator`  
- 非流式：await `run`，返回 Pydantic 响应  

#### 3.2 任务端点

`submit_task` 返回 **202 Accepted** — 异步资源已创建，尚未完成。

```python
@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_202_ACCEPTED)
```

其余任务端点均返回 `TaskResponse` 当前快照。

#### 3.3 SSE 辅助函数（预习）

```python
async def _sse_generator(events):
    async for agent_event in events:
        sse = SSEEvent.from_agent_event(agent_event, event_id=str(event_counter))
        yield {"event": sse.event, "data": sse.data, "id": sse.id}
```

`SSEEvent` 定义在 `src/api/schemas/sse.py`。

---

## 下午实战手册（4 小时）

### Step 1：Swagger 浏览（20 分钟）

```bash
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

浏览器打开 http://localhost:8000/docs ，找到 **agents** 标签，展开各端点。

### Step 2：非流式调用（30 分钟）

```bash
curl -s -X POST http://localhost:8000/v1/agents/run \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-local-key" \
  -d '{
    "message": "用一句话介绍 Agent Platform",
    "stream": false,
    "agent_type": "react"
  }' | python -m json.tool
```

验证字段：`answer`、`session_id`、`run_id`、`token_usage`。

### Step 3：流式调用预览（30 分钟）

```bash
curl -N -X POST http://localhost:8000/v1/agents/run \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-local-key" \
  -d '{"message": "Hello", "stream": true}'
```

观察：`Content-Type: text/event-stream`，事件行 `event:` / `data:`。

### Step 4：Schema 校验失败（20 分钟）

```bash
curl -s -X POST http://localhost:8000/v1/agents/run \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-local-key" \
  -d '{"message": "", "stream": false}' | python -m json.tool
```

预期：**422** Unprocessable Entity（`min_length=1`）。

```bash
curl -s -X POST http://localhost:8000/v1/agents/run \
  -H "Content-Type: application/json" \
  -d '{"message": "hi", "stream": false}' -w "\nHTTP %{http_code}\n"
```

预期：**401**（无 Key，非 development 客户端；测试客户端见 conftest）。

### Step 5：提交异步任务（30 分钟）

```bash
TASK=$(curl -s -X POST http://localhost:8000/v1/agents/tasks \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-local-key" \
  -d '{"message": "后台任务测试"}')
echo "$TASK" | python -m json.tool
TASK_ID=$(echo "$TASK" | python -c "import sys,json; print(json.load(sys.stdin)['id'])")

curl -s http://localhost:8000/v1/agents/tasks/$TASK_ID \
  -H "X-API-Key: dev-local-key" | python -m json.tool
```

### Step 6：运行 API 测试（25 分钟）

```bash
pytest tests/api/test_agents.py -v
```

对照：`test_run_agent_non_streaming`、`test_run_agent_sse`、`test_submit_task`。

### Step 7：阅读 Schema 与路由对照表（30 分钟）

自制表格：每个路由 → Request Schema → Response Schema → Service 方法。

### Step 8：Git 提交（15 分钟）

```bash
git checkout -b cursor/training-day22-7af5
echo "# Day22 Agent REST API 笔记" > notes/day22.md
git add notes/day22.md
git commit -m "training: Day22 agent REST API 学习笔记"
```

---

## 当日验收清单

- [ ] 能列出 `/v1/agents` 下 6 个端点  
- [ ] 能解释 `AgentRunRequest` 主要字段与校验  
- [ ] 非流式 `stream=false` 返回 JSON 200  
- [ ] 流式 `stream=true` 返回 `text/event-stream`  
- [ ] 无鉴权返回 401（production_client 测试）  
- [ ] `pytest tests/api/test_agents.py` 通过  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：`stream` 默认 true，客户端如何要 JSON？**  
A：显式传 `"stream": false`。

**Q：422 与 400 区别？**  
A：Pydantic 校验失败走 422；业务 `ValidationError` 可能映射为 400（见全局异常处理器）。

**Q：`agent_type` 传 `invalid`？**  
A：422，正则 `^(react|planner_executor|multi_agent)$` 不匹配。

**Q：任务一直 `pending`？**  
A：需 ARQ worker 运行（Day 23）；仅 API 不消费队列。

---

## 作业与复盘（0.5h）

1. 阅读 `src/api/schemas/sse.py` 中 `SSEEvent.from_agent_event`  
2. 用 httpx 写 5 行脚本调用 `run`（可参考 `tests/api/test_agents.py`）  
3. 预习明天：SSE 事件类型有哪些？worker 如何消费任务？  
4. 在笔记中画 `POST /run` 的 sequence diagram  

---

**Day 22 完成标志**：熟练调用 Agent REST API、理解 Schema 校验、API 测试全绿。
