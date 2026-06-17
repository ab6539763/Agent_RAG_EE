# Day 21 — Service 层（Phase 5）

> **阶段**：Phase 5 — API / SSE / Deploy  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-20.md](./day-20.md)  
> **下一天**：[day-22.md](./day-22.md)

---

## 学习目标

学完本日后，你应能够：

1. 说出 **分层架构** 中 Service 层的职责：编排领域逻辑，不处理 HTTP 细节  
2. 阅读 `src/service/agent_service_impl.py` 的 `run` / `stream` / `build_run_config`  
3. 理解 `src/service/container.py` 如何装配 `AgentService`、`RAGService`、`TaskService`  
4. 理解 `src/api/container.py` 的 `AppContainer` 与 `create_app_container()`  
5. 掌握 `src/api/deps.py` 中 FastAPI `Depends` 依赖注入模式  
6. 通过 `pytest tests/service/test_agent_service.py`  

---

## 课前准备

- 已完成 Phase 4（Memory + RAG）  
- 熟悉 `AgentRunConfig`、`AgentRunResult`（`src/agents/state.py`）  
- 了解 FastAPI 路由基础（Day 02）  

---

## 上午课件（3.5 小时）

### 第 1 节：为什么需要 Service 层（1h）

#### 1.1 三层职责

```mermaid
flowchart TB
    API[src/api/routes] --> SVC[src/service]
    SVC --> AG[src/agents]
    SVC --> MEM[src/memory]
    SVC --> RAG[src/rag]
    SVC --> INFRA[src/infrastructure]
```

| 层 | 做什么 | 不做什么 |
|----|--------|----------|
| **API** | HTTP、鉴权、Schema 校验、SSE 封装 | 直接操作数据库 |
| **Service** | 业务编排、租户隔离、指标、Prompt Guard | 解析 Request 头 |
| **Infrastructure** | DB、Redis、队列、LLM 客户端 | 业务规则 |

#### 1.2 本项目的三个 Service

| 接口 | 实现 | 职责 |
|------|------|------|
| `AgentService` | `DefaultAgentService` | Agent 同步/流式执行、记忆持久化 |
| `RAGService` | `DefaultRAGService` | 文档上传、检索、租户隔离 |
| `TaskService` | `DefaultTaskService` | ARQ 异步任务、审批流 |

#### 1.3 依赖方向

```
api → service → (agents | memory | rag | infrastructure)
```

**禁止** `service` import `api`（除 schema 复用外应谨慎）。

---

### 第 2 节：`DefaultAgentService` 详解（1.25h）

#### 2.1 构造函数依赖

```python
# src/service/agent_service_impl.py
class DefaultAgentService(AgentService):
    def __init__(
        self,
        *,
        settings: Settings,
        graph_factory: AgentGraphFactory,
        memory_manager: MemoryManager,
        prompt_guard: DefaultPromptGuard,
        meter: PrometheusMeter,
    ) -> None:
```

每个依赖均可替换（测试 mock、不同环境实现）。

#### 2.2 `build_run_config`

将 API 层 `AgentRunRequest` 转为领域 `AgentRunConfig`：

- `session_id` 缺省自动生成 `sess_{uuid}`  
- `model` 缺省用 `settings.llm_default_model`  
- `max_iterations` 来自配置，非用户随意指定（安全）  

#### 2.3 `run` 非流式路径

1. `_validate_and_wrap_message` — Prompt Guard  
2. `memory_manager.load_context` — 加载短期/长期记忆  
3. `graph.arun(config, message)` — 执行 LangGraph  
4. `_persist_turn` — 写回 `ConversationTurn`  
5. `_record_metrics` — Prometheus 计数与直方图  

#### 2.4 `stream` 流式路径

- `async for event in graph.astream(...)`  
- 累积 `TOKEN` 事件拼 `final_answer`  
- `finally` 中持久化与打点（即使中途 error）  
- 供 Day 23 SSE 路由消费  

---

### 第 3 节：容器与依赖注入（1.25h）

#### 3.1 `ServiceContainer`

```python
# src/service/container.py
@dataclass
class ServiceContainer:
    agent_service: AgentService
    rag_service: RAGService
    task_service: TaskService

def create_services(infra: InfrastructureContainer) -> ServiceContainer:
    agent_service = DefaultAgentService(...)
    rag_service = DefaultRAGService(pipeline=infra.rag_pipeline)
    task_service = DefaultTaskService(task_queue=infra.task_queue, agent_service=agent_service)
    container.register_task_handlers()  # ARQ handler 注册
    return container
```

`TaskService` 依赖 `AgentService`：异步任务最终调用 `agent_service.run(stream=False)`。

#### 3.2 `AppContainer`

```python
# src/api/container.py
@dataclass
class AppContainer:
    infra: InfrastructureContainer
    services: ServiceContainer
    platform_service: PlatformConsoleService

async def create_app_container(settings) -> AppContainer:
    infra = await create_infrastructure(resolved)
    services = create_services(infra)
    platform_service = PlatformConsoleService(...)
    return AppContainer(...)
```

启动时 `app.state.container = await create_app_container()`。

#### 3.3 `deps.py` 模式

```python
# src/api/deps.py
def get_agent_service(container: ContainerDep) -> AgentService:
    return container.agent_service

AgentServiceDep = Annotated[AgentService, Depends(get_agent_service)]
```

路由签名：

```python
async def run_agent(agent_service: AgentServiceDep, user: CurrentUserDep):
    ...
```

**优势**：路由零全局变量；测试可 override `Depends`。

---

## 下午实战手册（4 小时）

### Step 1：画出容器装配图（30 分钟）

阅读并标注依赖箭头：

```bash
cat src/infrastructure/bootstrap.py | head -80
cat src/service/container.py
cat src/api/container.py
```

笔记模板：

```
create_infrastructure → InfrastructureContainer
create_services(infra) → ServiceContainer
create_app_container → AppContainer (infra + services + platform)
```

### Step 2：运行 Service 测试（25 分钟）

```bash
pytest tests/service/test_agent_service.py -v
```

阅读测试如何 mock `graph_factory`、`memory_manager`。

### Step 3：追踪一次 `run` 调用（40 分钟）

在 `DefaultAgentService.run` 关键行加临时日志（或 debugger）：

```python
# 可选：structlog 已有指标，也可用 print 学习
```

启动 API，调用（Day 22 会详讲，今日可用 Python）：

```bash
python3 - <<'PY'
import asyncio
from src.api.container import create_app_container

async def main():
    c = await create_app_container()
    from src.api.schemas.agent import AgentRunRequest
    req = AgentRunRequest(message="hi", stream=False)
    result = await c.agent_service.run(req, "user-1", "default")
    print(result.answer[:100])

asyncio.run(main())
PY
```

### Step 4：验证 RAG Service 薄封装（25 分钟）

```bash
sed -n '14,35p' src/service/rag_service_impl.py
```

回答：`DefaultRAGService` 做了哪些 API 层不该做的事？（`DocumentNotFoundError`、Schema 转换）

### Step 5：理解 `CurrentUserDep`（30 分钟）

```bash
cat src/api/deps.py
```

- 开发模式 `settings.is_development` → 自动 `dev-local` 用户  
- 生产模式必须 `X-API-Key` 或 Bearer JWT  

### Step 6：`TaskService` 注册（30 分钟）

```bash
grep -n "register_handlers\|AGENT_TASK_TYPE" src/service/task_service_impl.py
```

理解：`create_services` 末尾 `register_task_handlers()` 将 `_handle_agent_task` 绑到 ARQ。

### Step 7：对比违规反例（20 分钟）

在笔记中列举 **错误写法**：

```python
# ❌ 路由里直接 new DefaultAgentService
# ❌ service 里 import Request, HTTPException
# ❌ agent 节点里写 SQL
```

### Step 8：Git 提交（20 分钟）

```bash
git checkout -b cursor/training-day21-7af5
echo "# Day21 Service 层笔记" > notes/day21.md
git add notes/day21.md
git commit -m "training: Day21 service layer 学习笔记"
```

---

## 当日验收清单

- [ ] 能画出 API → Service → Infrastructure 依赖图  
- [ ] 能说明 `DefaultAgentService.run` 的 5 个步骤  
- [ ] 能解释 `ServiceContainer` 与 `AppContainer` 区别  
- [ ] 能解释 `AgentServiceDep` 如何注入  
- [ ] `pytest tests/service/test_agent_service.py` 通过  
- [ ] 笔记含「禁止 api 直连 DB」的理由  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：为什么 `agent_service_impl` import 了 `src.api.schemas.agent`？**  
A：复用 `AgentRunRequest` 避免重复 DTO；更严格分层可拆 `src/domain/schemas`，本项目 pragmatic 复用。

**Q：`create_app_container` 很慢？**  
A：会连接 DB/Redis、装配 LLM；生产用 lifespan 只初始化一次。

**Q：测试如何绕过鉴权？**  
A：`tests/api/conftest.py` 中 `client` fixture 使用 development settings + mock services。

**Q：Platform service 为什么在 `api/container` 而不在 `service/container`？**  
A：Console 偏运维/开发体验，与核心业务 Service 并列挂在 `AppContainer`。

---

## 作业与复盘（0.5h）

1. 阅读 `src/service/agent_service.py` 接口定义  
2. 回答：`stream()` 为什么在 `finally` 里 `_persist_turn`？  
3. 预习明天：`src/api/routes/agents.py` 如何把 `stream()` 转成 SSE？  
4. 对照 ADR：分层边界在 [docs/](../) 哪篇文档有记录  

---

**Day 21 完成标志**：理解 Service 编排职责、容器装配链、Depends 注入，Agent Service 测试通过。
