# Day 16 — 记忆系统设计

> **阶段**：Phase 4 — 记忆与 RAG  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-15.md](./day-15.md)  
> **下一天**：[day-17.md](./day-17.md)  
> **建议分支**：`cursor/phase4-memory-rag-7af5`

---

## 学习目标

学完本日后，你应能够：

1. 解释 ADR-004「双层记忆 + 压缩摘要」策略的设计动机与权衡  
2. 区分短期记忆（Redis）与长期记忆（pgvector）的职责边界  
3. 列出 memory 模块 5+ 核心类及职责（models / store / manager / compressor）  
4. 理解 `ConversationContext` 的组装顺序：summary → recent_turns → retrieved_memories  
5. 画出「用户多轮对话」数据流图，标注数据落在 Redis 还是 Postgres  

---

## 课前准备

- 已完成 Phase 3；Docker 中 Postgres + Redis 可启动  
- 阅读 [ADR-004: 双层记忆 + 压缩摘要策略](../adr/004-memory-strategy.md)  
- 熟悉 `Message`、`ConversationTurn`（`src/llm/models.py`、`src/memory/models.py`）  

---

## 上午课件（3.5 小时）

### 第 1 节：为什么需要记忆系统（1.25h）

#### 1.1 纯上下文窗口的局限

| 方案 | 优点 | 缺点 |
|------|------|------|
| 全量塞入 prompt | 对话连贯 | token 成本高；超窗口截断 |
| 纯向量检索 | 可跨会话召回 | 丢失顺序；可能漏掉近期细节 |
| 双层 + 压缩 | 兼顾连贯与成本 | 实现复杂；embedding 有延迟 |

#### 1.2 ADR-004 决策摘要

**短期记忆（Redis）**

- 存最近 N 轮完整对话（默认 N=20，见 `Settings.agent_short_term_memory_turns`）  
- Key 模式：`memory:stm:{tenant_id}:{session_id}:turns`（实现见 `redis_store.py`）  
- 数据结构：Redis List，`LPUSH` 新轮次  
- TTL：默认 24h（86400 秒）  

**长期记忆（pgvector）**

- 每轮结束后异步提取关键信息并向量化  
- 表：`memory_chunks(id, tenant_id, session_id, content, embedding, metadata, created_at)`  
- 检索：余弦相似度 top-k  

**压缩摘要**

- 短期轮次超过阈值（compressor 判断）触发 LLM 摘要  
- 摘要存入长期记忆；短期保留最近 5 轮 + 摘要引用  

#### 1.3 上下文组装公式

```text
load_context() = system_prompt + summary + recent_turns + retrieved_memories
```

实现见 `DefaultMemoryManager.load_context()`（`src/memory/manager_impl.py`）。

---

### 第 2 节：领域模型（1.25h）

#### 2.1 `src/memory/models.py`

| 模型 | 字段要点 | 用途 |
|------|----------|------|
| `ConversationTurn` | turn_id, user_message, assistant_message, tool_results | 单轮对话 |
| `MemoryChunk` | content, embedding, score | 长期向量条目 |
| `MemorySummary` | summary, covers_turns | 压缩摘要 |

#### 2.2 存储接口 `src/memory/store.py`

```python
class ShortTermMemory(ABC):
    async def add_turn(turn) -> None
    async def get_recent_turns(session_id, tenant_id, limit=...) -> list[ConversationTurn]
    async def trim(session_id, tenant_id, keep) -> int
    async def clear(...) -> None

class LongTermMemory(ABC):
    async def store(chunk) -> UUID
    async def search(query_embedding, tenant_id, ...) -> list[MemoryChunk]
    async def store_summary(summary) -> None
    async def get_summary(session_id, tenant_id) -> MemorySummary | None
    async def delete_session(...) -> int
```

接口与实现分离，便于单测 mock。

#### 2.3 编排层 `MemoryManager`

```python
class ConversationContext(BaseModel):
    session_id: str
    tenant_id: str
    summary: str | None
    recent_turns: list[ConversationTurn]
    retrieved_memories: list[MemoryChunk]
    messages: list[Message]  # 组装后可直接喂给 LLM
```

---

### 第 3 节：压缩与数据库模型（1h）

#### 3.1 压缩器接口

`src/memory/compressor.py` 定义 `MemoryCompressor`：

- `should_compress(turn_count)` — 是否触发压缩  
- `compress(turns)` — LLM 生成摘要  

实现：`src/memory/compressor_impl.py`（`LLMMemoryCompressor`）。

#### 3.2 数据库表（`src/infrastructure/db/models.py`）

```python
class MemoryChunkModel:
    __tablename__ = "memory_chunks"
    embedding: Mapped[list[float]] = mapped_column(Vector(1536), ...)
```

- 向量维度 **1536** 需与 embedding 模型一致  
- `MemorySummaryModel` 存摘要，按 tenant + session 唯一最新  

#### 3.3 故障与一致性

| 故障 | 影响 |
|------|------|
| Redis 不可用 | 短期记忆丢失；长期仍在 |
| Postgres 不可用 | 无法检索长期记忆；短期仍可用 |
| Embedding 失败 | 长期写入跳过；短期不受影响 |

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录 `$ROOT`

### Step 1：精读 ADR-004（30 分钟）

```bash
cd $ROOT
cat docs/adr/004-memory-strategy.md
```

在 `notes/day16-adr004.md` 中用自己的话复述四个决策点。

### Step 2：浏览 memory 模块（20 分钟）

```bash
find src/memory -name "*.py" | sort
```

| 文件 | 职责 |
|------|------|
| `models.py` | 领域模型 |
| `store.py` | ShortTermMemory / LongTermMemory 接口 |
| `redis_store.py` | Redis 短期实现 |
| `pgvector_store.py` | pgvector 长期实现 |
| `manager.py` | MemoryManager 接口 |
| `manager_impl.py` | DefaultMemoryManager |
| `compressor.py` | 压缩器接口 |
| `compressor_impl.py` | LLM 压缩实现 |

### Step 3：阅读 MemoryManager 组装逻辑（40 分钟）

```bash
less src/memory/manager_impl.py
```

跟踪 `load_context()`：

1. `_long_term.get_summary()`  
2. `_short_term.get_recent_turns(limit=settings.agent_short_term_memory_turns)`  
3. 若有 `query` → `search_relevant()`  
4. `_assemble_messages(summary, recent_turns, retrieved)`  

在笔记中写出 `_assemble_messages` 的消息顺序。

### Step 4：阅读压缩触发逻辑（30 分钟）

```bash
grep -n "should_compress\|_compress_session" src/memory/manager_impl.py src/memory/compressor_impl.py
```

记录：

- 何时 `save_turn` 触发压缩  
- 压缩后 `trim` 保留几轮（`_keep_after_compress = 5`）  

### Step 5：查看 DB 模型（30 分钟）

```bash
grep -A 20 "class MemoryChunkModel" src/infrastructure/db/models.py
grep -A 15 "class MemorySummaryModel" src/infrastructure/db/models.py
```

确认字段与 `src/memory/models.py` 的对应关系。

### Step 6：画数据流图（40 分钟）

在 `notes/day16-dataflow.md` 中绘制：

```mermaid
flowchart TB
    User[用户发送消息] --> Agent[Agent 运行]
    Agent --> Save[save_turn]
    Save --> Redis[(Redis 短期 turns)]
    Save --> PG[(Postgres memory_chunks)]
    Save -->|count > threshold| Compress[LLM 压缩]
    Compress --> Summary[(memory_summaries)]
    Compress --> Trim[trim Redis 保留 5 轮]
    Load[load_context] --> Redis
    Load --> Summary
    Load --> PG
    Load --> Ctx[ConversationContext.messages]
    Ctx --> Agent
```

### Step 7：运行 memory 相关测试（30 分钟）

```bash
docker compose -f deploy/docker-compose.yml up -d postgres redis
pytest tests/memory/test_manager.py tests/memory/test_compressor.py -v --tb=short
```

### Step 8：五类职责表与提交（30 分钟）

在 `notes/day16-classes.md` 填写：

| 类名 | 职责 | 存储介质 |
|------|------|----------|
| `ConversationTurn` | 单轮对话模型 | — |
| `RedisShortTermMemory` | 近期轮次 CRUD | Redis |
| `PgVectorLongTermMemory` | 向量存取与检索 | Postgres |
| `DefaultMemoryManager` | 编排 load/save | 两者 |
| `LLMMemoryCompressor` | 超长会话摘要 | — |

```bash
git add notes/day16-*.md
git commit -m "training: Day16 记忆系统设计与 ADR-004 笔记"
```

---

## 当日验收清单

- [ ] 能复述 ADR-004 短期 / 长期 / 压缩三层策略  
- [ ] 能画出用户多轮对话数据存在 Redis vs Postgres  
- [ ] 列出 memory 相关 5 个类名及职责  
- [ ] 理解 `load_context` 组装顺序  
- [ ] 知道 embedding 维度 1536 与模型一致性的要求  
- [ ] `pytest tests/memory/test_manager.py` 通过（或记录失败原因）  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：ADR 里 Key 是 `session:{tenant}:{session}:turns`，代码为何不同？**  
A：ADR 为设计描述；实现采用 `memory:stm:{tenant_id}:{session_id}:turns`（`redis_store.py`），以代码为准。

**Q：短期和长期会存重复内容吗？**  
A：`save_turn` 会同时写短期完整轮次与长期 chunk（内容可能重叠）；长期用于语义检索，短期保证顺序。

**Q：没有 OpenAI Key 能测压缩吗？**  
A：`test_compressor` 通常 mock LLM；真摘要需 Key 或本地 embedding 模型。

**Q：记忆和 RAG 的向量表一样吗？**  
A：不同表。`memory_chunks` 是会话记忆；RAG 用 `document_chunks`（Day 19 学习）。

---

## 作业与复盘（0.5h）

1. 阅读 `src/core/config.py` 中与 memory 相关的配置项  
2. 思考：若把 TTL 设为 0 会发生什么？  
3. 预习明天：`RedisShortTermMemory` 逐步读写  

---

**Day 16 完成标志**：理解双层记忆架构，能标注数据落点，为 Redis / pgvector 实现动手做准备。
