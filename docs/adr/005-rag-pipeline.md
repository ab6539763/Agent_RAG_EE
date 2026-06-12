# ADR-005: 混合检索 RAG 管道

## 状态

已接受

## 背景

Agent 需要基于企业文档回答问题。纯向量检索在精确匹配（如产品型号、法规编号）场景表现差，纯 BM25 缺乏语义理解。

## 决策

采用 **混合检索 + 重排序** 管道:

### 入库流程
```
Document → Parser(unstructured) → Chunker(512 tokens, 64 overlap) → Embedder → pgvector
                                                                    → BM25 Index (PostgreSQL tsvector)
```

### 检索流程
```
Query → Embedder → Vector Search (top_k=20)
                 → BM25 Search (top_k=20)
                 → Reciprocal Rank Fusion (RRF)
                 → Cross-Encoder Reranker (top_k=5)
                 → Context Assembly
```

### 分块策略
- 默认: 512 tokens, 64 token overlap
- 按段落/标题边界切分（递归字符分割）
- 保留 metadata: `source`, `page`, `heading`, `tenant_id`

## 理由

1. 混合检索在 BEIR 等 benchmark 上显著优于单一检索
2. pgvector + tsvector 共用 PostgreSQL，减少运维组件
3. Cross-Encoder 重排提升 top-5 精度

## 替代方案

| 方案 | 不选原因 |
|------|----------|
| 纯向量检索 | 精确匹配差 |
| Milvus + Elasticsearch | 运维复杂度高，初期数据量不需要 |
| GraphRAG | 复杂度高，作为后续增强 |

## 后果

- 文档入库时需同时构建向量索引和 BM25 索引
- Cross-Encoder 模型需额外 GPU 资源（可用 CPU 小模型替代）
- 大文档入库为异步任务（ARQ）
