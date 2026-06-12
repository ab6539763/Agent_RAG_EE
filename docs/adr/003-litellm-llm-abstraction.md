# ADR-003: LiteLLM 作为 LLM 统一适配层

## 状态

已接受

## 背景

平台需同时支持 OpenAI、Anthropic、本地 vLLM 等多种 LLM 提供商，且未来可能扩展。需要统一的调用接口和错误处理。

## 决策

通过 **LiteLLM** 实现 `LLMProvider` 接口:

- 统一 `acompletion()` / `aembedding()` API
- 模型路由通过 `model` 字符串前缀区分（`openai/gpt-4o`, `anthropic/claude-3-5-sonnet`, `openai/vllm-model`）
- 在 `LLMProvider` 外层包装 `RetryPolicy`（指数退避，最多 3 次）和 `CircuitBreaker`（连续 5 次失败熔断 60s）

## 理由

1. LiteLLM 支持 100+ 提供商，统一了 streaming、function calling、embedding 接口
2. 内置 token 计数和 cost tracking
3. 避免为每个提供商维护独立 adapter

## 替代方案

| 方案 | 不选原因 |
|------|----------|
| 自研适配器 | 每个提供商的 streaming/tool calling 差异大，维护成本高 |
| 直接调用 OpenAI SDK | 无法统一管理多提供商 |

## 后果

- LiteLLM 作为关键依赖，需锁定版本并监控其兼容性
- 本地 vLLM 通过 OpenAI 兼容 API 接入（`api_base` 配置）
- 熔断状态通过 Redis 共享（多实例部署时）
