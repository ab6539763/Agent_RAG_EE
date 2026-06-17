# Day 20 — 混合检索（Phase 4）

> **阶段**：Phase 4 — Memory & RAG  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-19.md](./day-19.md)  
> **下一天**：[day-21.md](./day-21.md)

---

## 学习目标

学完本日后，你应能够：

1. 解释**向量检索**与 **BM25 关键词检索**的互补关系  
2. 阅读 `src/rag/retrievers/hybrid.py` 中 `DefaultHybridRetriever` 的融合逻辑  
3. 理解 **RRF（Reciprocal Rank Fusion）** 及 `src/rag/fusion.py` 实现  
4. 掌握 **BM25 fallback**：Embedding 失败时降级为纯 BM25  
5. 运行并通过 `tests/rag/` 下全部测试  
6. 用 `POST /v1/rag/search` 验证检索结果  

---

## 课前准备

- 已完成 Day 19（文档已入库）  
- 熟悉 `SearchQuery`、`ScoredChunk`（`src/rag/models.py`）  
- Postgres 中至少有一条 `indexed` 文档（或依赖测试 mock）  

---

## 上午课件（3.5 小时）

### 第 1 节：检索策略对比（1h）

#### 1.1 向量 vs BM25

| 维度 | 向量检索（pgvector） | BM25（全文/倒排） |
|------|---------------------|-------------------|
| 匹配方式 | 语义相似 | 词频 + 逆文档频率 |
| 擅长 | 同义改写、跨语言近似 | 专有名词、精确词匹配 |
| 弱点 | 罕见实体、数字 | 语义漂移 |
| 实现 | `VectorRetriever` | `BM25Retriever` |

#### 1.2 为什么要混合

单一通道在以下场景易失败：

- 用户问「ERROR 1045」— BM25 更准  
- 用户问「怎么提升系统可靠性」— 向量更准  

混合检索取两路 Top-K，再融合排序。

#### 1.3 检索在 Pipeline 中的位置

```mermaid
flowchart LR
    Query[SearchQuery] --> Hybrid[DefaultHybridRetriever]
    Hybrid --> Vector[VectorRetriever]
    Hybrid --> BM25[BM25Retriever]
    Vector --> RRF[reciprocal_rank_fusion]
    BM25 --> RRF
    RRF --> Rerank[Reranker]
    Rerank --> Result[SearchResult]
```

`DefaultRAGPipeline.search()`（`src/rag/pipeline_impl.py`）编排：Hybrid → Rerank → 截断 `top_k`。

---

### 第 2 节：RRF 融合算法（1.25h）

#### 2.1 公式

对每个候选 chunk，在多个排序列表中的排名 `rank`（从 0 起）：

\[
\text{RRF}(d) = \sum \frac{1}{k + \text{rank}(d) + 1}
\]

本项目 `RRF_K = 60`（`src/rag/fusion.py`）。

#### 2.2 代码要点

```python
# src/rag/fusion.py
for rank, item in enumerate(ranked):
    chunk_id = item.chunk.id
    scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank + 1)
```

- 用 `chunk.id` 去重合并  
- 保留 `vector_score`、`bm25_score` 原值，写入 `rrf_score`  
- 按 `rrf_score` 降序取 `top_k`  

#### 2.3 配置项

| 配置 | 默认 | 用途 |
|------|------|------|
| `rag_vector_top_k` | 20 | 向量路召回数 |
| `rag_bm25_top_k` | 20 | BM25 路召回数 |
| `rag_rerank_top_k` | 5 | 送入 Reranker 的数量 |

---

### 第 3 节：Hybrid 与 BM25 Fallback（1.25h）

#### 3.1 `DefaultHybridRetriever.search`

核心逻辑（`src/rag/retrievers/hybrid.py`）：

1. **尝试** `llm.aembed` 得到 query embedding → `vector.search`  
2. **捕获** `CircuitBreakerOpenError`、`LLMError` → 记录 warning，向量结果为空  
3. **始终** 执行 `bm25.search`  
4. 若 `vector_results` 非空 → `reciprocal_rank_fusion`  
5. 否则 → **BM25-only fallback**：`bm25_results[:top_k]`  
6. 按 `min_score` 过滤（`rrf_score` 或 `bm25_score`）  

#### 3.2 降级场景

| 场景 | 行为 |
|------|------|
| 无 API Key | Embedding 失败 → BM25 |
| 熔断器打开 | 同上 |
| Provider 超时 | 同上 |
| 向量路正常 | RRF 融合 |

这是**可用性设计**：检索不因 Embedding 单点故障而整体不可用。

#### 3.3 测试契约

`tests/rag/test_hybrid.py`：

```python
async def test_hybrid_falls_back_to_bm25_when_embedding_fails():
    llm.aembed = AsyncMock(side_effect=CircuitBreakerOpenError(...))
    result = await retriever.search(SearchQuery(query="hello", tenant_id="tenant-1", top_k=3))
    assert result == [bm25_chunk]
    vector.search.assert_not_called()
```

---

## 下午实战手册（4 小时）

### Step 1：运行 RAG 全量测试（30 分钟）

```bash
cd $ROOT
pytest tests/rag/ -v --tb=short
```

覆盖文件：

| 测试文件 | 验证点 |
|----------|--------|
| `test_chunker.py` | 分块 |
| `test_parser.py` | 解析 |
| `test_fusion.py` | RRF 融合 |
| `test_hybrid.py` | BM25 fallback |
| `test_reranker.py` | 重排 |

记录通过数；Phase 4 结业目标：**tests/rag/ 全绿**。

### Step 2：阅读 Hybrid 实现（30 分钟）

```bash
less src/rag/retrievers/hybrid.py
less src/rag/fusion.py
grep -r "VectorRetriever\|BM25Retriever" src/rag/ --include="*.py"
```

在笔记中标注：`try/except` 块捕获了哪些异常、fallback 分支在哪一行。

### Step 3：RRF 手算练习（25 分钟）

假设两路各 2 条结果，chunk A 在向量路 rank=0、BM25 路 rank=1：

```
RRF(A) = 1/(60+0+1) + 1/(60+1+1) = 1/61 + 1/62 ≈ 0.0325
```

用 `tests/rag/test_fusion.py` 中的用例对照你的计算。

### Step 4：准备检索数据（30 分钟）

若 Day 19 已入库文档，跳过；否则：

```bash
echo "BM25 matches exact token: circuit-breaker-demo" > /tmp/search-demo.txt
curl -s -X POST http://localhost:8000/v1/rag/documents \
  -H "X-API-Key: dev-local-key" \
  -F "file=@/tmp/search-demo.txt;type=text/plain"
```

### Step 5：API 检索验证（40 分钟）

```bash
curl -s -X POST http://localhost:8000/v1/rag/search \
  -H "X-API-Key: dev-local-key" \
  -H "Content-Type: application/json" \
  -d '{"query": "circuit breaker", "top_k": 5}' \
  | python -m json.tool
```

检查：`chunks`、`total_candidates`、`duration_ms` 字段。

### Step 6：模拟 Embedding 降级（可选，45 分钟）

临时将 `.env` 中 `OPENAI_API_KEY` 置空或无效，重启 API 后再次 search：

- 应仍能返回结果（BM25 路）  
- 日志中出现 `rag.vector_retrieval_degraded`  

恢复 Key 后验证 RRF 融合恢复。

### Step 7：阅读 pipeline.search（20 分钟）

```bash
sed -n '135,150p' src/rag/pipeline_impl.py
```

理解：`retriever.search` → `reranker.rerank` → 截断 `query.top_k`。

### Step 8：Phase 4 里程碑提交（20 分钟）

```bash
git checkout -b cursor/training-day20-7af5
echo "# Day20 混合检索笔记" > notes/day20.md
pytest tests/rag/ -q
git add notes/day20.md
git commit -m "training: Day20 hybrid retrieval 学习笔记"
```

---

## 当日验收清单

- [ ] 能解释向量检索与 BM25 的差异  
- [ ] 能说明 RRF 公式及 `RRF_K=60` 的作用  
- [ ] 能说明 BM25 fallback 触发条件  
- [ ] `pytest tests/rag/ -v` 全部通过  
- [ ] `POST /v1/rag/search` 返回合理结构  
- [ ] 笔记含 Hybrid 流程图  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：融合后排名与单路不一致？**  
A：RRF 按排名融合而非原始分数，两路分数尺度不同是预期行为。

**Q：BM25 有结果但向量路为空，最终为空列表？**  
A：检查 `min_score` 过滤条件；`bm25_score` 低于阈值会被剔除。

**Q：`test_hybrid` 通过但集成检索无结果？**  
A：单元测试用 mock；集成需真实数据与 tenant_id 一致。

**Q：Reranker 在哪？**  
A：`src/rag/reranker.py`（或 infrastructure 装配处）；Hybrid 输出先进 Reranker 再返回 API。

---

## 作业与复盘（0.5h）

1. 阅读 `tests/rag/test_fusion.py`，理解多列表融合边界情况  
2. 回答：为什么 fallback 时 `vector.search.assert_not_called()`？（Embedding 失败则不会走向量检索）  
3. 对照分支 `cursor/phase4-memory-rag-7af5` 检查 Phase 4 完整 diff  
4. 预习明天：Service 层如何隔离 API 与 Pipeline？  

---

**Day 20 完成标志**：`tests/rag/` 全绿、理解 Hybrid + RRF + Fallback，Phase 4 RAG 闭环完成。
