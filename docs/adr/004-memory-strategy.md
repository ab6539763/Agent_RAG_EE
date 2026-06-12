# ADR-004: 双层记忆 + 压缩摘要策略

## 状态

已接受

## 背景

Agent 需要记住对话上下文和历史知识。纯上下文窗口方案成本高且有限制，纯向量检索会丢失对话顺序。

## 决策

采用 **双层记忆 + 自动压缩** 策略:

### 短期记忆 (Redis)
- 存储最近 N 轮完整对话（默认 N=20）
- Key: `session:{tenant_id}:{session_id}:turns`
- TTL: 24h（可配置）
- 数据结构: Redis List，LPUSH 新轮次

### 长期记忆 (pgvector)
- 每轮对话结束后异步提取关键信息并向量化存储
- 检索时按 `session_id` + 语义相似度召回
- 表: `memory_chunks(id, tenant_id, session_id, content, embedding, metadata, created_at)`

### 压缩摘要
- 当短期记忆轮次超过阈值（默认 15），触发 LLM 摘要压缩
- 摘要存入长期记忆，短期记忆保留最近 5 轮 + 摘要

### 上下文组装
```
load_context() = system_prompt + summary + recent_turns + retrieved_memories
```

## 理由

1. 短期记忆保证对话连贯性（完整轮次）
2. 长期记忆支持跨会话知识召回
3. 压缩避免超出 LLM 上下文窗口

## 后果

- 每轮对话有额外的 embedding + 存储开销
- 压缩摘要质量依赖 LLM 能力，需监控摘要效果
- Redis 故障时短期记忆丢失，但不影响长期记忆
