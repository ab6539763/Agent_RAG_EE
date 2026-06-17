# Day 19 — RAG 入库（Phase 4）

> **阶段**：Phase 4 — Memory & RAG  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-18.md](./day-18.md)  
> **下一天**：[day-20.md](./day-20.md)

---

## 学习目标

学完本日后，你应能够：

1. 解释 RAG 入库流水线：**解析 → 分块 → 向量化 → 写入 pgvector**  
2. 阅读并实现 `src/rag/parser.py` 的 `TextDocumentParser`  
3. 阅读并实现 `src/rag/chunker.py` 的 `RecursiveTextChunker`  
4. 理解 `src/rag/pipeline_impl.py` 中 `DefaultRAGPipeline.ingest()` 的状态机  
5. 通过 `pytest tests/rag/test_parser.py tests/rag/test_chunker.py`  
6. 用 `POST /v1/rag/documents` 上传文档并观察 `indexed` 状态  

---

## 课前准备

- 已完成 Day 16–18（记忆系统、Redis、pgvector）  
- Postgres + Redis 容器 healthy（`deploy/docker-compose.yml`）  
- 虚拟环境已激活，`pip install -e ".[dev]"`  
- 了解 `src/rag/models.py` 中 `Document`、`TextChunk`、`DocumentStatus`  

---

## 上午课件（3.5 小时）

### 第 1 节：RAG 入库全景（1h）

#### 1.1 为什么需要「入库」

RAG（Retrieval-Augmented Generation）分两段：

| 阶段 | 时机 | 核心动作 |
|------|------|----------|
| **Ingest（入库）** | 文档上传时 | 解析、分块、Embedding、持久化 |
| **Search（检索）** | 用户提问时 | 混合检索 + 重排，返回相关片段 |

入库质量决定检索上限：分块太大丢细节，太小丢上下文。

#### 1.2 入库流水线

```mermaid
flowchart LR
    Upload[UploadFile] --> Parser[TextDocumentParser]
    Parser --> Chunker[RecursiveTextChunker]
    Chunker --> Embed[LLMProvider.aembed]
    Embed --> DB[(DocumentChunkModel + pgvector)]
    DB --> Status[DocumentStatus.INDEXED]
```

涉及文件：

| 文件 | 职责 |
|------|------|
| `src/rag/parser.py` | 字节 → UTF-8 文本 |
| `src/rag/chunker.py` | 文本 → `TextChunk` 列表 |
| `src/rag/pipeline_impl.py` | 编排入库、写库、状态更新 |
| `src/infrastructure/db/models.py` | `DocumentModel`、`DocumentChunkModel` |
| `src/service/rag_service_impl.py` | Service 层调用 `pipeline.ingest()` |
| `src/api/routes/rag.py` | `POST /rag/documents` HTTP 入口 |

#### 1.3 文档生命周期

`DocumentStatus`（`src/rag/models.py`）：

- `PROCESSING` — 正在解析/分块/向量化  
- `INDEXED` — 成功，`chunk_count` 与 `indexed_at` 已写入  
- `FAILED` — 异常，`error` 字段记录原因  

---

### 第 2 节：解析与分块（1.25h）

#### 2.1 `TextDocumentParser`

```python
# src/rag/parser.py
class TextDocumentParser(DocumentParser):
    _SUPPORTED = {
        "text/plain", "text/markdown",
        "text/csv", "application/json",
    }

    async def parse(self, content: bytes, content_type: str) -> str:
        if content_type not in self._SUPPORTED and not content_type.startswith("text/"):
            raise ValueError(f"Unsupported content type: {content_type}")
        return content.decode("utf-8", errors="replace")
```

要点：

- 实现 `DocumentParser` 协议（`src/rag/retriever.py`）  
- 当前仅支持纯文本类 MIME；PDF 等需扩展新 Parser  
- `errors="replace"` 避免非法 UTF-8 导致整批失败  

#### 2.2 `RecursiveTextChunker`

配置项（`src/core/config.py`）：

| 配置 | 默认值 | 含义 |
|------|--------|------|
| `rag_chunk_size` | 512 | 单块最大字符数 |
| `rag_chunk_overlap` | 64 | 块间重叠，保留上下文 |

分块策略：

1. 滑动窗口：`start` → `start + chunk_size`  
2. 优先在 `\n\n`（段落）或 `. `（句子）处断开  
3. 每块生成 `TextChunk`，含 `chunk_index`、`token_count`（按空格分词估算）  
4. `document_id` 由 pipeline 在写库时统一设置  

#### 2.3 元数据传递

```python
chunks = self._chunker.chunk(
    text,
    metadata={"tenant_id": tenant_id, "source": filename, **metadata},
)
```

`tenant_id` 贯穿检索隔离，**不可省略**。

---

### 第 3 节：`pipeline_impl.ingest` 详解（1.25h）

#### 3.1 核心步骤

`DefaultRAGPipeline.ingest()`（`src/rag/pipeline_impl.py`）：

1. 创建 `DocumentModel`，状态 `PROCESSING`  
2. `parser.parse()` → `chunker.chunk()`  
3. `llm.aembed(EmbeddingRequest(texts=...))` 批量向量化  
4. 循环写入 `DocumentChunkModel`（含 `embedding` 列）  
5. 更新文档为 `INDEXED`；异常则 `FAILED`  

#### 3.2 批量 Embedding

```python
texts = [c.content for c in chunks]
embed_resp = await self._llm.aembed(EmbeddingRequest(texts=texts))
for chunk, embedding in zip(chunks, embed_resp.embeddings, strict=True):
    session.add(DocumentChunkModel(..., embedding=embedding, ...))
```

`strict=True` 保证 chunk 与向量一一对应，避免静默错位。

#### 3.3 错误处理哲学

- 入库失败**不抛异常给调用方**，返回 `status=FAILED` 的 `Document`  
- 便于 API 返回 201 + 失败详情，而非 500  
- 生产环境应配合日志与告警监控 `FAILED` 比例  

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录（`$ROOT`）

### Step 1：阅读接口与模型（20 分钟）

```bash
cd $ROOT
cat src/rag/pipeline.py          # RAGPipeline 抽象
cat src/rag/models.py            # Document, TextChunk, DocumentStatus
cat src/infrastructure/db/models.py | grep -A 20 DocumentChunk
```

在笔记中画出：`ingest` 调用了哪些依赖（db_factory、llm、parser、chunker）。

### Step 2：运行 RAG 单元测试（30 分钟）

```bash
pytest tests/rag/test_parser.py tests/rag/test_chunker.py -v
```

预期：全部通过。若 `test_chunk_text` 失败，检查 `.env` 或 `Settings` fixture 中的 `rag_chunk_size`。

### Step 3：交互式验证 Parser（20 分钟）

```bash
python3 - <<'PY'
import asyncio
from src.rag.parser import TextDocumentParser

async def main():
    p = TextDocumentParser()
    text = await p.parse(b"# Title\n\nHello RAG", "text/markdown")
    print(repr(text))
    try:
        await p.parse(b"%PDF", "application/pdf")
    except ValueError as e:
        print("expected error:", e)

asyncio.run(main())
PY
```

### Step 4：交互式验证 Chunker（25 分钟）

```bash
python3 - <<'PY'
from src.core.config import get_settings
from src.rag.chunker import RecursiveTextChunker

settings = get_settings()
chunker = RecursiveTextChunker(settings)
long_text = "段落一。\n\n" + ("关键词出现在这里。" * 80)
chunks = chunker.chunk(long_text, metadata={"tenant_id": "default", "source": "demo.md"})
print(f"chunks={len(chunks)}, first_len={len(chunks[0].content)}")
PY
```

记录：块数量、首块长度、是否含 `tenant_id`。

### Step 5：启动 API 并上传文档（45 分钟）

```bash
docker compose -f deploy/docker-compose.yml up -d postgres redis
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

另开终端：

```bash
echo "# Agent Platform\n\nRAG ingestion stores chunks in pgvector." > /tmp/rag-demo.md

curl -s -X POST http://localhost:8000/v1/rag/documents \
  -H "X-API-Key: dev-local-key" \
  -F "file=@/tmp/rag-demo.md;type=text/markdown" \
  | python -m json.tool
```

检查响应：`status` 应为 `indexed`，`chunk_count > 0`。

### Step 6：数据库验收（30 分钟）

```bash
docker compose -f deploy/docker-compose.yml exec postgres \
  psql -U postgres -d agent_platform -c \
  "SELECT id, filename, status, chunk_count FROM documents ORDER BY created_at DESC LIMIT 3;"

docker compose -f deploy/docker-compose.yml exec postgres \
  psql -U postgres -d agent_platform -c \
  "SELECT document_id, chunk_index, left(content, 40) FROM document_chunks LIMIT 5;"
```

### Step 7：追踪 Service 调用链（30 分钟）

按顺序阅读（各写一句职责）：

1. `src/api/routes/rag.py` — `upload_document`  
2. `src/service/rag_service_impl.py` — `upload_document` → `pipeline.ingest`  
3. `src/rag/pipeline_impl.py` — `ingest` 完整实现  

### Step 8：Git 提交（20 分钟）

```bash
git checkout -b cursor/training-day19-7af5
mkdir -p notes
echo "# Day19 RAG 入库笔记" > notes/day19.md
# 在笔记中记录：chunk_size/overlap 对块数量的影响
git add notes/day19.md
git commit -m "training: Day19 RAG ingest 学习笔记"
```

---

## 当日验收清单

- [ ] 能口述入库四步：解析、分块、向量化、写库  
- [ ] `pytest tests/rag/test_parser.py tests/rag/test_chunker.py` 全绿  
- [ ] 成功上传 `.md` 文件，`status=indexed`  
- [ ] Postgres 中 `documents` 与 `document_chunks` 有对应记录  
- [ ] 理解 `DocumentStatus` 三种终态（processing/indexed/failed）  
- [ ] 笔记中有入库流水线图  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：上传后 `status=failed`，`error` 写 "Document produced no chunks"？**  
A：文件内容为空或仅空白。检查上传文件大小与 `chunker.chunk()` 对空文本返回 `[]` 的逻辑。

**Q：Embedding 失败但无 OpenAI Key？**  
A：入库需要真实或 mock 的 `LLMProvider`。开发环境配置 `OPENAI_API_KEY`，或使用测试中的 mock pipeline。

**Q：`rag_chunk_size` 改大后检索变差？**  
A：块过大时单块语义混杂，向量表示变「模糊」。建议 256–1024 之间压测调优。

**Q：能否同步入库大 PDF？**  
A：当前 parser 不支持 PDF。大文件应走异步任务（Day 23 ARQ），本日先掌握文本入库主路径。

---

## 作业与复盘（0.5h）

1. 阅读 `src/rag/retriever.py` 中 `DocumentParser`、`TextChunker` 协议定义  
2. 在笔记中回答：为什么 `ingest` 用两次 `async with self._db_factory.session()` 而不是一次长事务？  
3. 预习明天：向量检索与 BM25 各自擅长什么场景？  
4. 可选：为 `TextDocumentParser` 增加 `text/html` 支持（strip 标签可用简单正则）

---

**Day 19 完成标志**：文本文档可入库、块写入 pgvector、单元测试全绿、能追踪 API → Service → Pipeline 全链路。
