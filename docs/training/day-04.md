# Day 04 — 领域接口定义

> **阶段**：Phase 1 — 架构与接口定义  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-03.md](./day-03.md)  
> **下一天**：[day-05.md](./day-05.md)

---

## 学习目标

学完本日后，你应能够：

1. 区分 `typing.Protocol` 与 `abc.ABC` 的适用场景，并说明本项目的选择  
2. 精读 `src/llm/provider.py` 中 `LLMProvider`、`RetryPolicy`、`CircuitBreaker` 的方法契约  
3. 精读 `src/tools/registry.py` 中 `ToolRegistry` 的注册、权限过滤与执行流程  
4. 精读 `src/memory/store.py` 中 `ShortTermMemory` 与 `LongTermMemory` 的职责边界  
5. 完成一份「接口清单表」：方法签名 + 异常 + 对应 ADR  
6. 理解 Pydantic 模型（如 `CompletionRequest`、`ConversationTurn`）如何作为跨层数据契约  

---

## 课前准备

- 已完成 [Day 03](./day-03.md) 架构与 ADR 笔记  
- 熟悉 Python 类型注解：`str | None`、`AsyncIterator`、`Callable`  
- 阅读 PEP 544（Protocol）摘要（可选）：https://peps.python.org/pep-0544/  
- 分支：`cursor/phase1-architecture-interfaces-7af5`  

---

## 上午课件（3.5 小时）

### 第 1 节：Protocol 与 ABC 基础（1.5h）

#### 1.1 为什么接口先行

Phase 1 的哲学：**先定合同，再写实现**。  
多个开发者可并行：一人写 `LiteLLMProvider`，另一人写 Mock Provider 供 Agent 单测，只要都满足 `LLMProvider` 接口。

| 方式 | 特点 | 本项目用法 |
|------|------|-----------|
| `Protocol` | 结构化子类型，无需显式继承 | `RedisClient`、`DatabaseSessionFactory`、`LoggerFactory` |
| `abc.ABC` | 显式继承 + `@abstractmethod` | `LLMProvider`、`ToolRegistry`、`BaseTool`、`ShortTermMemory` |
| Pydantic `BaseModel` | 数据校验与序列化 | `CompletionRequest`、`ToolResult`、`ConversationTurn` |

#### 1.2 Protocol 示例

`src/infrastructure/redis_client.py` 中的 `RedisClient`：

```python
@runtime_checkable
class RedisClient(Protocol):
    async def get(self, key: str) -> str | None: ...
    async def set(self, key: str, value: str, *, ex: int | None = None) -> bool: ...
    async def hset(self, name: str, mapping: dict[str, str]) -> int: ...
```

- `@runtime_checkable`：允许 `isinstance(obj, RedisClient)` 运行时检查  
- 实现类 `RedisClientImpl` **不必**写 `class RedisClientImpl(RedisClient)`，只要方法签名匹配即可（鸭子类型 + 静态检查）

#### 1.3 ABC 示例

`src/llm/provider.py` 中的 `LLMProvider`：

```python
class LLMProvider(ABC):
    @abstractmethod
    async def acomplete(self, request: CompletionRequest) -> CompletionResponse: ...

    @abstractmethod
    async def astream(self, request: CompletionRequest) -> AsyncIterator[StreamChunk]: ...

    @property
    @abstractmethod
    def default_model(self) -> str: ...
```

- 强制子类实现全部抽象方法，遗漏会在实例化时报错  
- 适合「核心领域端口」，团队约定必须显式 `class X(LLMProvider)`

#### 1.4 异常作为接口的一部分

接口方法的 docstring 中声明 `Raises`，与 `src/core/exceptions.py` 对应：

| 异常类 | ErrorCode | HTTP status | 触发场景 |
|--------|-----------|-------------|----------|
| `LLMRateLimitError` | `LLM_RATE_LIMITED` | 429 | 提供商限流 |
| `LLMTimeoutError` | `LLM_TIMEOUT` | 504 | 请求超时 |
| `CircuitBreakerOpenError` | `LLM_CIRCUIT_OPEN` | 503 | 熔断打开 |
| `ToolNotFoundError` | `TOOL_NOT_FOUND` | 404 | 工具未注册 |
| `ToolPermissionError` | `TOOL_PERMISSION_DENIED` | 403 | 权限不足 |

---

### 第 2 节：LLM 与工具接口（1.25h）

#### 2.1 `src/llm/provider.py` 走读

| 接口 | 职责 | 关键方法 |
|------|------|----------|
| `RetryPolicy` | 指数退避重试 | `execute(operation, coro_factory)` |
| `CircuitBreaker` | 防止级联故障 | `is_open`, `record_success`, `record_failure`, `get_state` |
| `LLMProvider` | 统一 LLM 调用 | `acomplete`, `astream`, `aembed` |

**`coro_factory` 设计模式**：

```python
async def execute(self, operation: str, coro_factory: Callable[[], Awaitable[T]]) -> T:
    ...
```

每次重试调用 `coro_factory()` 获得**新的** awaitable，避免复用已失败的协程对象。Day 10 实现 `ExponentialRetryPolicy` 时会用到。

**`CircuitState` 枚举**：

```python
class CircuitState(StrEnum):
    CLOSED = "closed"      # 正常通行
    OPEN = "open"          # 拒绝请求
    HALF_OPEN = "half_open"  # 超时后试探
```

#### 2.2 `src/llm/models.py` 数据契约（预览）

| 模型 | 字段要点 |
|------|----------|
| `CompletionRequest` | `messages`, `tools`, `temperature`, `max_tokens` |
| `CompletionResponse` | `message`, `usage`, `finish_reason` |
| `StreamChunk` | 流式增量 `content` / `tool_calls` |
| `EmbeddingRequest` | `texts` 列表 |
| `ToolDefinition` | LLM Function Calling 的 `name`, `description`, `parameters` |

#### 2.3 `src/tools/registry.py` 走读

`ToolRegistry` 是 Agent 与工具之间的**注册中心**：

```text
register(tool) → list_tools(permissions) → get_tool_definitions() → execute(name, args, context)
```

| 方法 | 说明 |
|------|------|
| `register` / `unregister` | 动态注册；重名抛 `Conflict` |
| `list_tools` | 按 `tenant_id` 与 `permissions` 过滤 |
| `get_tool_definitions` | 转为 LLM 可用的 `ToolDefinition` 列表 |
| `execute` | 权限校验 + 审计 + 调用 `BaseTool.aexecute` |

**`ToolContext`**（`src/tools/base.py`）携带执行上下文：

```python
class ToolContext(BaseModel):
    tenant_id: str
    user: AuthenticatedUser
    session_id: str
    run_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)
```

工具本身无状态，所有上下文通过 `ToolContext` 注入——便于测试与多租户隔离。

#### 2.4 `BaseTool` 接口

```python
class BaseTool(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def parameters_schema(self) -> dict[str, Any]: ...  # JSON Schema

    @abstractmethod
    async def aexecute(self, args: dict[str, Any], context: ToolContext) -> ToolResult: ...
```

---

### 第 3 节：记忆接口与 SSE 事件设计（0.75h）

#### 3.1 `src/memory/store.py` 走读

| 接口 | 存储 | ADR 对应 |
|------|------|----------|
| `ShortTermMemory` | Redis List，TTL | ADR-004 短期记忆 |
| `LongTermMemory` | pgvector 向量表 | ADR-004 长期记忆 |

**ShortTermMemory 方法**：

- `add_turn` — LPUSH 新轮次  
- `get_recent_turns` — 取最近 N 轮  
- `trim` — 压缩后保留最近 K 轮  

**LongTermMemory 方法**：

- `store` / `search` — 向量写入与语义检索  
- `store_summary` / `get_summary` — LLM 压缩摘要  

#### 3.2 上下文组装（来自 ADR-004）

```text
load_context() = system_prompt + summary + recent_turns + retrieved_memories
```

接口层今天只定义 `ShortTermMemory` / `LongTermMemory`；`MemoryManager` 编排逻辑在 Phase 4 实现。

#### 3.3 SSE 事件类型设计练习

Agent 执行时 API 推送事件（Phase 5）。在纸上设计枚举：

| event | 含义 | data 关键字段 |
|-------|------|---------------|
| `step` | 图节点执行 | `node`, `content` |
| `tool_call` | LLM 发起工具调用 | `name`, `args` |
| `tool_result` | 工具返回 | `name`, `result` |
| `token` | 流式文本 | `content` |
| `error` | 错误 | `code`, `message` |
| `done` | 结束 | `run_id`, `usage` |

与 `docs/architecture.md` §4.8 对照，查漏补缺。

---

## 下午实战手册（4 小时）

### Step 1：打开三个核心接口文件（10 分钟）

```bash
cd $ROOT
code src/llm/provider.py src/tools/registry.py src/memory/store.py
# 或
less src/llm/provider.py
```

确认文件顶部 module docstring 与 `from __future__ import annotations`。

### Step 2：LLMProvider 接口精读笔记（40 分钟）

阅读 `src/llm/provider.py` 全文，填写 `notes/llm-provider-interface.md`：

```markdown
## LLMProvider
| 方法 | 入参 | 返回 | 可能异常 |
|------|------|------|----------|
| acomplete | CompletionRequest | CompletionResponse | LLMError, LLMTimeoutError, ... |
| ... | | | |

## 设计问题
1. 为什么 astream 返回 AsyncIterator 而不是 list？
2. RetryPolicy 为什么用 coro_factory 而不是直接传 coroutine？
```

**参考答**：流式响应无法一次性返回 list；coroutine 只能 await 一次，重试需要新建。

### Step 3：ToolRegistry 接口精读（40 分钟）

同时阅读 `src/tools/base.py`，在 `notes/tool-registry-interface.md` 中：

1. 画出 `execute()` 内部逻辑流程图（权限检查 → 查找工具 → aexecute → ToolResult）  
2. 说明 `get_tool_definitions` 与 OpenAI `tools` 参数的对应关系  

```bash
rg "class ToolRegistry" -A 3 src/tools/
rg "class BaseTool" -A 5 src/tools/base.py
```

### Step 4：Memory 接口精读（40 分钟）

阅读 `src/memory/store.py` 与 `src/memory/models.py`（若存在）：

```bash
ls src/memory/
```

在 `notes/memory-interface.md` 中回答：

- Redis key 命名约定（见 ADR-004：`session:{tenant_id}:{session_id}:turns`）  
- `search` 方法的 `min_score` 默认值是多少？为什么需要阈值？  
- `trim` 与 `compress_if_needed`（MemoryManager，Phase 4）如何配合？  

### Step 5：手写接口清单总表（50 分钟）

合并到 `notes/interface-checklist.md`，至少包含 **15 个** 接口/抽象类：

| 名称 | 文件路径 | 类型 | 核心方法数 | 实现阶段 |
|------|----------|------|-----------|----------|
| LLMProvider | src/llm/provider.py | ABC | 4+ | Phase 2 |
| ToolRegistry | src/tools/registry.py | ABC | 6 | Phase 3 |
| ShortTermMemory | src/memory/store.py | ABC | 5 | Phase 4 |
| ... | | | | |

### Step 6：Protocol vs ABC 分类练习（30 分钟）

扫描 `src/` 下所有 `Protocol` 与 `ABC`：

```bash
rg "class \w+\(Protocol\)" src/ -l
rg "class \w+\(ABC\)" src/ -l
```

在笔记中分类并各举 **1 个** 选 Protocol 或 ABC 的理由。

### Step 7：纸上设计 Mock 实现（40 分钟）

不写完整代码，只写伪代码骨架 `notes/mock-llm-sketch.py`：

```python
"""练习：满足 LLMProvider 的最小 Mock（Phase 2 测试会用到类似写法）"""
from src.llm.provider import LLMProvider
from src.llm.models import CompletionRequest, CompletionResponse, Message, MessageRole

class EchoLLMProvider(LLMProvider):
    @property
    def default_model(self) -> str:
        return "mock/echo"

    @property
    def embedding_model(self) -> str:
        return "mock/embedding"

    async def acomplete(self, request: CompletionRequest) -> CompletionResponse:
        # TODO: 把最后一条 user 消息原样 echo 回去
        ...
```

检查：是否实现了**全部**抽象方法与属性？

### Step 8：Git 提交（10 分钟）

```bash
git add notes/
git commit -m "training: Day04 领域接口定义精读笔记"
```

---

## 当日验收清单

- [ ] 能口述 `Protocol` 与 `ABC` 的区别及本项目选用规律  
- [ ] `notes/llm-provider-interface.md` 含完整方法表  
- [ ] 能解释 `ToolRegistry.execute` 的三类异常  
- [ ] 能解释 `ShortTermMemory` 与 `LongTermMemory` 分工（对照 ADR-004）  
- [ ] `interface-checklist.md` ≥ 15 行  
- [ ] SSE 事件类型表与 architecture.md 一致  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：接口文件里没有实现，pytest 怎么测？**  
A：Phase 1 测试主要验证模型校验、import 结构；具体实现单测从 Phase 2 开始（如 `tests/llm/`）。

**Q：`LLMProvider` 为什么同时有 `acomplete` 和 `astream`？**  
A：非流式用于简单问答与 embedding 路由；流式用于 SSE 逐 token 推送，降低首字延迟。

**Q：`ToolRegistry` 为什么需要 `permissions` 过滤？**  
A：企业场景下不同租户/角色可用工具不同（如仅管理员可用 `delete_document`），在注册中心统一过滤避免 LLM 看到无权工具。

---

## 作业与复盘（0.5h）

1. 浏览 `src/agents/` 下的 `AgentGraph` 接口（预习 LangGraph，Day 13）  
2. 回答：**若新增 `Azure OpenAI` 提供商，应改 domain 层还是 infrastructure 层？**  
3. 预习 [Day 05](./day-05.md) Phase 1 验收：准备展示你的架构一页纸与接口清单  

---

**Day 04 完成标志**：拿到一份完整的「接口合同清单」，阅读 `src/llm/provider.py`、`src/tools/registry.py`、`src/memory/store.py` 不再迷失。
