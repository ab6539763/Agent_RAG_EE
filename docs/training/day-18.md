# Day 18 — pgvector 长期记忆

> **阶段**：Phase 4 — 记忆与 RAG  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-17.md](./day-17.md)  
> **下一天**：[day-19.md](./day-19.md)  
> **建议分支**：`cursor/phase4-memory-rag-7af5`

---

## 学习目标

学完本日后，你应能够：

1. 解释 Embedding 向量、余弦相似度与 pgvector `cosine_distance` 的关系  
2. 逐步读懂 `PgVectorLongTermMemory` 的 `store` / `search` / `store_summary` 实现  
3. 理解 `MemoryChunkModel` 表结构与 1536 维向量约束  
4. 说明 embedding 模型与存储维度必须一致的原因  
5. 通过 `tests/memory/test_manager.py` 验证长期记忆存取与检索流程  

---

## 课前准备

- 已完成 Day 16–17：记忆架构、Redis 短期记忆  
- Postgres + pgvector 扩展已启用：`docker compose -f deploy/docker-compose.yml up -d postgres`  
- 阅读 `src/infrastructure/db/models.py` 中 `MemoryChunkModel`  

---

## 上午课件（3.5 小时）

### 第 1 节：向量与语义检索（1.25h）

#### 1.1 Embedding 是什么

将文本映射到高维浮点向量，语义相近的文本向量距离更近。

```text
"猫坐在垫子上"  → [0.12, -0.34, ..., 0.08]   # 1536 维
"小猫趴在毯子上" → [0.11, -0.33, ..., 0.09]   # 距离较近
"股票行情分析"  → [...]                        # 距离较远
```

项目通过 `LLMProvider.aembed()`（`src/llm/litellm_provider.py`）生成向量。

#### 1.2 相似度度量

| 度量 | 说明 | pgvector |
|------|------|----------|
| 余弦相似度 | 向量夹角；范围约 [-1, 1] | `1 - cosine_distance` |
| 欧氏距离 | 直线距离 | `<->` 运算符 |
| 内积 | 方向与幅度 | `<#>` |

本项目 `search` 使用：

```python
distance = MemoryChunkModel.embedding.cosine_distance(query_embedding)
score = 1.0 - float(dist)
```

`min_score` 默认 **0.7** 过滤低相关结果。

#### 1.3 索引概念（预习）

- **IVFFlat**：分区索引，构建快，适合中等规模  
- **HNSW**：图索引，查询快，内存占用高  
- 表结构见迁移；本日重点在应用层 API  

---

### 第 2 节：`PgVectorLongTermMemory` 源码（1.25h）

#### 2.1 依赖注入

```python
class PgVectorLongTermMemory(LongTermMemory):
    def __init__(self, db_factory: AsyncDatabaseSessionFactory) -> None:
        self._db_factory = db_factory
```

通过 `AsyncDatabaseSessionFactory.session()` 获取异步 SQLAlchemy 会话。

#### 2.2 `store` — 写入 chunk

```python
async def store(self, chunk: MemoryChunk) -> UUID:
    chunk_id = chunk.id or uuid4()
    async with self._db_factory.session() as session:
        model = MemoryChunkModel(
            id=chunk_id,
            session_id=chunk.session_id,
            tenant_id=chunk.tenant_id,
            content=chunk.content,
            embedding=chunk.embedding or [],
            metadata_=chunk.metadata,
        )
        session.add(model)
    return chunk_id
```

- `embedding` 不能为空列表（DB `nullable=False`）  
- 实际写入前由 `DefaultMemoryManager._store_long_term_chunk` 调用 `aembed`  

#### 2.3 `search` — 语义检索

```python
stmt = (
    select(MemoryChunkModel, distance.label("distance"))
    .where(MemoryChunkModel.tenant_id == tenant_id)
    .order_by(distance)
    .limit(top_k)
)
if session_id is not None:
    stmt = stmt.where(MemoryChunkModel.session_id == session_id)
```

- 必须按 `tenant_id` 隔离  
- 可选 `session_id` 缩小检索范围  
- 返回 `MemoryChunk` 并附带 `score`  

#### 2.4 摘要存取

- `store_summary`：先 delete 同 session 旧摘要，再 insert 新记录（upsert 语义）  
- `get_summary`：按 `created_at desc` 取最新一条  

#### 2.5 `delete_session`

删除某会话全部 `memory_chunks` 与 `memory_summaries`，返回删除 chunk 数量。

---

### 第 3 节：与 MemoryManager 协作（1h）

#### 3.1 异步写入长期记忆

`DefaultMemoryManager.save_turn()`：

```python
await self._short_term.add_turn(turn)
await self._store_long_term_chunk(turn)
```

`_store_long_term_chunk` 典型逻辑：

1. 拼接 user + assistant 文本  
2. `llm.aembed(EmbeddingRequest(texts=[content]))`  
3. 构建 `MemoryChunk` 调用 `long_term.store`  

#### 3.2 检索注入上下文

`load_context(query="...")` 时：

```python
retrieved = await self.search_relevant(query, tenant_id, session_id=session_id)
```

检索结果经 `_assemble_messages` 以 system/user 片段形式注入。

#### 3.3 维度一致性

```python
# models.py
embedding: Mapped[list[float]] = mapped_column(Vector(1536), nullable=False)
```

| 模型 | 典型维度 |
|------|----------|
| text-embedding-3-small | 1536 |
| text-embedding-ada-002 | 1536 |

若换模型维度，必须 **迁移表结构** 并 **重建向量**。

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录 `$ROOT`

### Step 1：确认 pgvector 扩展（20 分钟）

```bash
cd $ROOT
source .venv/bin/activate
docker compose -f deploy/docker-compose.yml up -d postgres
docker compose -f deploy/docker-compose.yml exec postgres \
  psql -U postgres -d agent_platform -c "SELECT extname FROM pg_extension WHERE extname='vector';"
```

### Step 2：通读 pgvector_store.py（40 分钟）

```bash
cat src/memory/pgvector_store.py
```

在 `notes/day18-pgvector-walkthrough.md` 为五个公开方法写摘要：

- `store`  
- `search`  
- `store_summary`  
- `get_summary`  
- `delete_session`  

### Step 3：对照 ORM 模型（30 分钟）

```bash
grep -B 2 -A 25 "class MemoryChunkModel" src/infrastructure/db/models.py
grep -B 2 -A 20 "class MemorySummaryModel" src/infrastructure/db/models.py
```

列出 DB 列与 `MemoryChunk` Pydantic 字段映射表。

### Step 4：阅读 manager 中的 embedding 调用（30 分钟）

```bash
grep -n "aembed\|_store_long_term_chunk\|search_relevant" src/memory/manager_impl.py
less src/memory/manager_impl.py
```

在笔记中写出 `_store_long_term_chunk` 的伪代码（5 步以内）。

### Step 5：运行 memory manager 测试（40 分钟）

```bash
pytest tests/memory/test_manager.py -v --tb=short
```

阅读测试如何 mock `aembed` 与 `db_factory`，理解无真 Key 时的测试策略。

### Step 6：SQL 验证表存在（20 分钟）

```bash
docker compose -f deploy/docker-compose.yml exec postgres \
  psql -U postgres -d agent_platform -c "\d memory_chunks"
```

确认 `embedding` 列类型为 `vector(1536)`。

### Step 7：手工 cosine 相似度理解（30 分钟）

在 `notes/day18-cosine.md` 中计算简化例子（2 维向量）：

```python
# 练习：不运行也可手算
import math
a = [1.0, 0.0]
b = [1.0, 0.0]
c = [0.0, 1.0]
def cosine_sim(x, y):
    dot = sum(i*j for i,j in zip(x,y))
    na = math.sqrt(sum(i*i for i in x))
    nb = math.sqrt(sum(i*i for i in y))
    return dot / (na * nb)
# sim(a,b)=1.0, sim(a,c)=0.0
```

说明为何 `score = 1.0 - cosine_distance`。

### Step 8：长期记忆场景笔记与提交（30 分钟）

在 `notes/day18-ltm-scenario.md` 描述场景：

> 用户周一说「我过敏青霉素」，周三问「我能吃什么止痛药？」  
> 系统如何从 `memory_chunks` 检索到过敏信息并注入 prompt？

```bash
git add notes/day18-*.md
git commit -m "training: Day18 pgvector 长期记忆实战笔记"
```

---

## 当日验收清单

- [ ] 能解释 embedding 维度与模型一致性要求  
- [ ] 能说明 `search` 中 `score = 1.0 - distance` 的含义  
- [ ] 能指出 `memory_chunks` 表主要字段  
- [ ] 理解 `store_summary` 的 upsert 逻辑（先删后插）  
- [ ] `pytest tests/memory/test_manager.py -v` 通过（或记录环境问题）  
- [ ] 能在 psql 中 `\d memory_chunks` 看到 vector(1536)  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：embedding 为空列表 store 会怎样？**  
A：可能违反 DB 约束或产生无意义检索；`manager_impl` 应在嵌入成功后才 store。

**Q：`min_score=0.7` 太高检索不到？**  
A：可降低阈值或检查 query 与存储文本是否同一语言/同一嵌入模型。

**Q：长期记忆和 RAG 向量表能合并吗？**  
A：不建议。记忆是会话级、动态更新；RAG 是文档库、版本管理不同（见 ADR-005）。

**Q：如何实现跨 session 检索？**  
A：`search(..., session_id=None)` 只按 `tenant_id` 过滤，可跨会话召回。

---

## 作业与复盘（0.5h）

1. 阅读 `src/llm/models.py` 中 `EmbeddingRequest` / `EmbeddingResponse`  
2. 对比 Day 17 Redis 与 Day 18 pgvector 各自适合什么数据  
3. 预习明天：RAG 文档入库流程（Day 19）  

---

**Day 18 完成标志**：理解 pgvector 长期记忆的存取与检索，能解释 embedding 维度约束与 cosine 评分。
