# Agent Platform — 整体架构设计

> 版本: 0.1.0 (Phase 1)  
> 状态: 设计评审中

## 1. 系统概述

Agent Platform 是一个企业级 AI Agent 编排平台，面向多租户、高并发、长任务场景。平台将 Agent 推理、工具调用、记忆管理、RAG 检索和异步任务队列统一封装，通过 REST/SSE API 对外提供服务。

### 1.1 核心能力矩阵

| 能力域 | 职责 | 关键技术 |
|--------|------|----------|
| Agent 编排 | Planner-Executor、ReAct、多 Agent 协作 | LangGraph StateGraph |
| 工具系统 | 可插拔注册、权限控制、Function Calling | Tool Registry + Pydantic Schema |
| 记忆系统 | 短期会话 + 长期向量 + 压缩摘要 | Redis + pgvector |
| RAG 管道 | 解析、分块、向量化、混合检索、重排 | BM25 + pgvector + Cross-Encoder |
| 任务队列 | 异步长任务、断点恢复、人工审批 | ARQ + PostgreSQL 状态机 |
| 可观测性 | 日志、链路、指标 | structlog + OTel + Prometheus |

### 1.2 设计原则

1. **分层单向依赖**: `api → service → domain → infrastructure`，domain 层不依赖 api/infrastructure 具体实现
2. **端口-适配器 (Hexagonal)**: domain 定义 Protocol/ABC，infrastructure 提供适配器
3. **全链路异步**: 所有 I/O（DB、Redis、HTTP、LLM）使用 `async/await`
4. **可测试性**: 所有外部依赖通过接口注入，LLM 调用在测试中全部 Mock
5. **故障隔离**: LLM 调用重试 + 熔断，任务队列支持断点恢复

---

## 2. 分层架构

```
┌─────────────────────────────────────────────────────────────────┐
│                         API Layer                               │
│  FastAPI Routes │ Middleware │ DI │ SSE Streaming │ Auth        │
├─────────────────────────────────────────────────────────────────┤
│                       Service Layer                             │
│  AgentService │ RAGService │ MemoryService │ TaskService        │
├─────────────────────────────────────────────────────────────────┤
│                       Domain Layer                              │
│  agents/ │ tools/ │ memory/ │ rag/ │ llm/  (Protocols + Models) │
├─────────────────────────────────────────────────────────────────┤
│                    Infrastructure Layer                         │
│  PostgreSQL │ Redis │ ARQ │ LiteLLM Adapter │ OTel Exporter     │
├─────────────────────────────────────────────────────────────────┤
│                         Core Layer                              │
│  config │ exceptions │ security │ logging │ observability       │
└─────────────────────────────────────────────────────────────────┘
```

### 2.1 依赖规则

```
api          → service, core
service      → domain (agents, tools, memory, rag, llm), core
domain       → core (仅类型/异常/配置接口)
infrastructure → domain, core
```

**禁止**:
- domain 层 import infrastructure 或 api
- infrastructure 层 import api 或 service
- 任何层直接实例化外部客户端（必须通过 DI 注入）

### 2.2 目录映射

```
agent-platform/
├── src/
│   ├── api/              # HTTP 入口、中间件、请求/响应 Schema
│   ├── service/          # 业务编排（Phase 5 实现）
│   ├── agents/           # LangGraph 图、节点、状态定义
│   ├── tools/            # 工具注册中心与内置工具
│   ├── memory/           # 记忆抽象与实现
│   ├── rag/              # 检索管道
│   ├── llm/              # 模型适配层
│   ├── core/             # 横切关注点
│   └── infrastructure/   # 外部系统适配器
├── tests/
├── deploy/
└── docs/
```

---

## 3. 核心数据流

### 3.1 Agent 执行流（SSE 流式）

```mermaid
sequenceDiagram
    participant Client
    participant API
    participant AgentService
    participant LangGraph
    participant LLM
    participant Tools
    participant Memory

    Client->>API: POST /v1/agents/run (SSE)
    API->>AgentService: run_agent(request)
    AgentService->>Memory: load_context(session_id)
    Memory-->>AgentService: context

    loop LangGraph Nodes
        AgentService->>LangGraph: astream(state)
        LangGraph->>LLM: acomplete(messages)
        LLM-->>LangGraph: response / tool_calls
        alt tool_calls
            LangGraph->>Tools: execute(tool_name, args)
            Tools-->>LangGraph: result
        end
        LangGraph-->>API: SSE event (step/tool/answer)
        API-->>Client: data: {...}
    end

    AgentService->>Memory: save_turn(session_id, turn)
    API-->>Client: event: done
```

### 3.2 RAG 检索流

```mermaid
flowchart LR
    A[Document Upload] --> B[Parser]
    B --> C[Chunker]
    C --> D[Embedder]
    D --> E[(pgvector)]
    F[User Query] --> G[Query Embedder]
    G --> H[Hybrid Retriever]
    E --> H
    H --> I[BM25 Index]
    H --> J[Reranker]
    J --> K[Context Assembly]
    K --> L[Agent / LLM]
```

### 3.3 异步长任务流（Human-in-the-loop）

```mermaid
stateDiagram-v2
    [*] --> PENDING: enqueue
    PENDING --> RUNNING: worker pickup
    RUNNING --> WAITING_APPROVAL: hit approval gate
    WAITING_APPROVAL --> RUNNING: approved
    WAITING_APPROVAL --> CANCELLED: rejected
    RUNNING --> COMPLETED: success
    RUNNING --> FAILED: error
    RUNNING --> PAUSED: checkpoint
    PAUSED --> RUNNING: resume
    FAILED --> RUNNING: retry
```

---

## 4. 模块设计

### 4.1 Core 层

| 模块 | 职责 |
|------|------|
| `config` | pydantic-settings 统一配置，从环境变量加载 |
| `exceptions` | 分层异常体系 + 错误码 |
| `security` | API Key / JWT 鉴权、Prompt 注入检测、敏感信息脱敏 |
| `logging` | structlog 结构化日志工厂 |
| `observability` | OpenTelemetry Tracer/Meter 抽象 |

### 4.2 LLM 适配层

统一 `LLMProvider` 接口，底层通过 LiteLLM 路由到 OpenAI / Anthropic / vLLM。

```
LLMProvider
├── acomplete()        # 非流式补全
├── astream()            # 流式补全
├── aembed()             # 文本向量化
└── acomplete_with_tools()  # Function Calling
```

配套 `RetryPolicy`（指数退避）和 `CircuitBreaker`（熔断器）。

### 4.3 Agent 编排（LangGraph）

三种编排模式共享 `AgentState` 基类：

| 模式 | 图结构 | 适用场景 |
|------|--------|----------|
| ReAct | think → act → observe → (loop) | 单 Agent 工具推理 |
| Planner-Executor | plan → execute_steps → synthesize | 复杂多步任务分解 |
| Multi-Agent | supervisor → delegate → aggregate | 多角色协作 |

所有图实现 `AgentGraph` 接口，输出 `AgentEvent` 流供 SSE 推送。

### 4.4 工具系统

```
ToolRegistry
├── register(tool)           # 动态注册
├── unregister(name)         # 注销
├── get(name)                # 按名获取
├── list_tools(agent_id)     # 权限过滤列表
└── execute(name, args, ctx) # 执行 + 审计日志

BaseTool
├── name / description
├── parameters_schema (JSON Schema)
├── required_permissions
└── aexecute(args, context) -> ToolResult
```

### 4.5 记忆系统

```
MemoryStore (组合接口)
├── ShortTermMemory (Redis)     # 最近 N 轮对话，TTL 过期
├── LongTermMemory (pgvector)   # 向量语义检索历史
└── MemoryCompressor            # 超长上下文 → 摘要压缩

MemoryManager
├── load_context(session_id) -> ConversationContext
├── save_turn(session_id, turn)
├── search_relevant(query, session_id) -> list[MemoryChunk]
└── compress_if_needed(session_id)
```

### 4.6 RAG 管道

```
RAGPipeline
├── ingest(document) -> DocumentID
├── search(query, filters) -> list[ScoredChunk]
└── delete(document_id)

内部组件:
  DocumentParser → TextChunker → EmbeddingService → VectorStore
  HybridRetriever = VectorRetriever ⊕ BM25Retriever → Reranker
```

### 4.7 Infrastructure 层

| 组件 | 接口 | 实现 |
|------|------|------|
| 数据库 | `DatabaseSessionFactory` | SQLAlchemy 2.0 async + asyncpg |
| 缓存 | `RedisClient` | redis.asyncio |
| 队列 | `TaskQueue` | ARQ |
| 向量存储 | `VectorStore` | pgvector (SQLAlchemy) |

### 4.8 API 层

| 端点 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/ready` | GET | 就绪探针（DB/Redis 连通） |
| `/metrics` | GET | Prometheus 指标 |
| `/v1/agents/run` | POST | Agent 执行（SSE 流式） |
| `/v1/agents/tasks` | POST | 提交异步长任务 |
| `/v1/agents/tasks/{id}` | GET | 查询任务状态 |
| `/v1/agents/tasks/{id}/approve` | POST | 人工审批 |
| `/v1/rag/documents` | POST | 文档入库 |
| `/v1/rag/search` | POST | 检索 |
| `/v1/tools` | GET/POST | 工具管理 |

SSE 事件类型:

```json
{"event": "step", "data": {"node": "think", "content": "..."}}
{"event": "tool_call", "data": {"name": "search", "args": {...}}}
{"event": "tool_result", "data": {"name": "search", "result": "..."}}
{"event": "token", "data": {"content": "Hello"}}
{"event": "error", "data": {"code": "LLM_TIMEOUT", "message": "..."}}
{"event": "done", "data": {"run_id": "...", "usage": {...}}}
```

---

## 5. 安全设计

### 5.1 认证鉴权

- **API Key**: `X-API-Key` header，用于服务间调用
- **JWT**: `Authorization: Bearer <token>`，用于用户会话，payload 含 `sub`, `tenant_id`, `permissions`
- 中间件统一校验，注入 `CurrentUser` 到请求上下文

### 5.2 Prompt 注入防护

1. 用户输入与系统 Prompt 严格分隔（XML 标签包裹）
2. 工具返回内容标记为 `untrusted`，LLM system prompt 中声明不信任规则
3. 输入长度限制 + 可疑模式检测（覆盖 system prompt 的指令）

### 5.3 敏感信息脱敏

structlog processor 自动脱敏: API Key、JWT、手机号、邮箱、身份证号等。

---

## 6. 可观测性

### 6.1 日志（structlog）

```json
{
  "event": "agent.run.completed",
  "run_id": "run_abc123",
  "agent_type": "react",
  "duration_ms": 3420,
  "token_usage": {"input": 1200, "output": 450},
  "tenant_id": "tenant_1",
  "level": "info",
  "timestamp": "2026-06-12T10:00:00Z"
}
```

### 6.2 链路追踪（OpenTelemetry）

Span 层级:
```
HTTP Request
  └── agent.run
        ├── memory.load_context
        ├── llm.complete (per turn)
        ├── tool.execute (per call)
        └── memory.save_turn
```

### 6.3 指标（Prometheus）

| 指标 | 类型 | 说明 |
|------|------|------|
| `agent_run_total` | Counter | 按 agent_type/status 计数 |
| `agent_run_duration_seconds` | Histogram | 执行耗时 |
| `llm_request_total` | Counter | 按 provider/model/status |
| `llm_tokens_total` | Counter | input/output tokens |
| `tool_execution_total` | Counter | 按 tool_name/status |
| `rag_search_duration_seconds` | Histogram | 检索耗时 |

---

## 7. 部署架构

### 7.1 开发环境 (Docker Compose)

```
┌──────────┐  ┌──────────┐  ┌──────────┐
│   API    │  │  Worker  │  │ Postgres │
│  :8000   │  │  (ARQ)   │  │ +pgvector│
└────┬─────┘  └────┬─────┘  └────┬─────┘
     │             │             │
     └─────────────┼─────────────┘
                   │
              ┌────┴─────┐
              │  Redis   │
              └──────────┘
```

### 7.2 生产环境 (Kubernetes)

- API Deployment: HPA 按 CPU/QPS 扩缩
- Worker Deployment: 按队列深度扩缩
- PostgreSQL: 托管服务或 StatefulSet
- Redis: 托管服务或 Sentinel 模式
- Ingress + TLS 终止
- liveness: `/health`, readiness: `/ready`

---

## 8. 接口定义索引

Phase 1 在 `src/` 下提供全部核心模块的接口定义（Protocol / ABC / Pydantic Model），不含实现逻辑。详见各模块文件头部的模块说明。

| 包 | 关键接口 |
|----|----------|
| `core.config` | `Settings` |
| `core.exceptions` | `AgentPlatformError` 体系 |
| `core.security` | `Authenticator`, `PromptGuard` |
| `core.observability` | `Tracer`, `Meter` |
| `llm` | `LLMProvider`, `RetryPolicy`, `CircuitBreaker` |
| `agents` | `AgentGraph`, `AgentState`, `AgentEvent` |
| `tools` | `BaseTool`, `ToolRegistry` |
| `memory` | `ShortTermMemory`, `LongTermMemory`, `MemoryManager` |
| `rag` | `RAGPipeline`, `Retriever`, `Reranker` |
| `infrastructure` | `DatabaseSessionFactory`, `RedisClient`, `TaskQueue` |
| `api` | Request/Response Schemas, `SSEEvent` |

---

## 9. 后续阶段规划

| 阶段 | 范围 | 产出 |
|------|------|------|
| **Phase 1** ✅ | 架构文档 + 接口定义 | 本文档 + `src/` 接口文件 |
| Phase 2 | core + infrastructure + llm | 可运行的配置、DB、Redis、LLM 适配 |
| Phase 3 | agents + tools | LangGraph 图 + 工具注册执行 |
| Phase 4 | memory + rag | 记忆管理 + 检索管道 |
| Phase 5 | api + SSE + 测试 + 部署 | 完整可部署系统 |

---

## 10. 待确认事项

1. **任务队列选型**: 当前设计选用 ARQ（纯 async，与 FastAPI 技术栈一致）。若需 Celery 生态（Flower 监控等），可切换。
2. **向量数据库**: 默认 pgvector（减少运维组件）。若数据量 > 千万级，可增设 Milvus 适配器。
3. **多租户隔离**: 当前设计为 `tenant_id` 行级隔离。是否需要 schema 级隔离？
4. **LLM 网关**: LiteLLM 作为统一路由。是否有企业内部 LLM 网关需要对接？
