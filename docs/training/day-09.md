# Day 09 — LiteLLM 与多模型路由

> **阶段**：Phase 2 — Core + 基础设施 + LLM  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-08.md](./day-08.md)  
> **下一天**：[day-10.md](./day-10.md)

---

## 学习目标

学完本日后，你应能够：

1. 解释 LiteLLM 作为统一适配层的价值（ADR-003）及 `model` 路由字符串格式  
2. 精读 `src/llm/litellm_provider.py` 的 `acomplete`、`astream`、`aembed` 实现路径  
3. 配置 `OPENAI_API_KEY` 与 `LLM_DEFAULT_MODEL`，完成一次真实或 Mock 补全调用  
4. 理解领域模型 `CompletionRequest` / `CompletionResponse` 与 LiteLLM 格式的转换函数  
5. 说明无 API Key 时的报错路径与测试中的 Mock 策略  
6. 描述 `LiteLLMProvider` 如何组合 `ExponentialRetryPolicy` 与 `RedisCircuitBreaker`  

---

## 课前准备

- Day 08 Postgres/Redis 实验通过  
- 阅读 [ADR-003 LiteLLM](../adr/003-litellm-llm-abstraction.md)  
- 可选：注册 OpenAI API Key（无 Key 也可完成阅读与 Mock 实验）  
- `.env` 配置项：

```bash
LLM_DEFAULT_MODEL=openai/gpt-4o-mini
LLM_EMBEDDING_MODEL=openai/text-embedding-3-small
# OPENAI_API_KEY=sk-...
```

---

## 上午课件（3.5 小时）

### 第 1 节：大模型 API 与 LiteLLM 入门（1.5h）

#### 1.1 Chat Completions 核心概念

| 概念 | 说明 |
|------|------|
| Messages | `system` / `user` / `assistant` / `tool` 角色数组 |
| Temperature | 0–2，越高越随机 |
| max_tokens | 输出上限 |
| stream | `true` 时 SSE 流式返回 |
| tools | Function Calling 定义列表 |

#### 1.2 为什么用 LiteLLM

来自 ADR-003：

- 统一 `acompletion` / `aembedding` 接口  
- 100+ 提供商，前缀路由：`openai/gpt-4o-mini`、`anthropic/claude-3-5-sonnet`  
- 内置 token 计数；本地 vLLM 通过 `api_base` + OpenAI 兼容 API  

#### 1.3 模型路由字符串

```text
openai/gpt-4o-mini
│      │
│      └── 模型名（传给 OpenAI API）
└── 提供商标识（LiteLLM 路由）
```

| 配置项 | 默认值 | 环境变量 |
|--------|--------|----------|
| 对话模型 | `openai/gpt-4o-mini` | `LLM_DEFAULT_MODEL` |
| 向量模型 | `openai/text-embedding-3-small` | `LLM_EMBEDDING_MODEL` |
| vLLM 基址 | `None` | `VLLM_API_BASE` |

#### 1.4 Token 与成本意识

- `CompletionResponse.usage` 含 `input_tokens`、`output_tokens`  
- Agent 多轮 + 工具调用会快速累积 token——记忆压缩（ADR-004）的原因  

---

### 第 2 节：`LiteLLMProvider` 源码走读（1.25h）

#### 2.1 类结构与依赖注入

```python
class LiteLLMProvider(LLMProvider):
    def __init__(
        self,
        settings: Settings,
        retry_policy: ExponentialRetryPolicy,
        circuit_breaker: RedisCircuitBreaker,
    ) -> None:
```

三层防护：

```text
请求 → CircuitBreaker.assert_closed → RetryPolicy.execute → litellm.acompletion
         ↑ 失败 record_failure              ↑ 可重试异常退避
```

#### 2.2 `acomplete` 流程

```python
async def acomplete(self, request: CompletionRequest) -> CompletionResponse:
    model = request.model or self.default_model
    await self._circuit_breaker.assert_closed(model)

    async def _call() -> CompletionResponse:
        response = await litellm.acompletion(
            model=model,
            messages=_to_litellm_messages(request.messages),
            ...
        )
        await self._circuit_breaker.record_success(model)
        return _parse_completion_response(response, model)

    return await self._retry.execute(f"acomplete:{model}", _call)
```

异常映射：

| LiteLLM 异常 | 平台异常 |
|--------------|----------|
| `RateLimitError` | `LLMRateLimitError` |
| `Timeout` | `LLMTimeoutError` |
| 其他 | `LLMError` + `record_failure` |

#### 2.3 `astream` 流式

```python
response = await litellm.acompletion(..., stream=True)
async for chunk in response:
    yield _parse_stream_chunk(chunk)
```

- 流式路径**不**经过 `RetryPolicy`（重试语义复杂）  
- 仍检查熔断器 `assert_closed`  

#### 2.4 消息与工具转换

| 函数 | 作用 |
|------|------|
| `_to_litellm_messages` | `Message` → OpenAI dict |
| `_to_litellm_tools` | `ToolDefinition` → function schema |
| `_parse_completion_response` | LiteLLM response → `CompletionResponse` |
| `_parse_stream_chunk` | chunk → `StreamChunk` |

#### 2.5 API Key 配置

```python
def _configure_api_keys(self, settings: Settings) -> None:
    if settings.openai_api_key:
        os.environ["OPENAI_API_KEY"] = settings.openai_api_key
```

LiteLLM 读取环境变量；`Settings` 从 `.env` 加载后注入。

---

### 第 3 节：领域模型与测试策略（0.75h）

#### 3.1 `src/llm/models.py` 关键类型

```python
# 简化示意
class MessageRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"

class CompletionRequest(BaseModel):
    messages: list[Message]
    model: str | None = None
    tools: list[ToolDefinition] | None = None
    temperature: float = 0.7
```

#### 3.2 无 Key 时的行为

- `litellm.acompletion` 抛错 → 包装为 `LLMError`  
- 测试使用 `unittest.mock.patch` 或 `pytest` fixture，不调用真实 API  

#### 3.3 `tests/llm/test_litellm_provider.py`

```bash
pytest tests/llm/test_litellm_provider.py -v --tb=short
```

测试重点：消息转换、异常映射、Mock `litellm.acompletion`。

---

## 下午实战手册（4 小时）

### Step 1：配置环境变量（15 分钟）

```bash
cd $ROOT
cp .env.example .env   # 若尚未复制
```

编辑 `.env`：

```bash
LLM_DEFAULT_MODEL=openai/gpt-4o-mini
LLM_EMBEDDING_MODEL=openai/text-embedding-3-small
OPENAI_API_KEY=sk-your-key-here   # 有 Key 则填写
```

验证 Settings 加载：

```bash
python -c "
from src.core.config import get_settings
s = get_settings()
print('model:', s.llm_default_model)
print('has_key:', bool(s.openai_api_key))
"
```

### Step 2：阅读 litellm_provider.py 全文（45 分钟）

```bash
wc -l src/llm/litellm_provider.py
less src/llm/litellm_provider.py
```

在 `notes/day09-litellm-walkthrough.md` 为 `acomplete`、`astream`、`aembed` 各画 **5 步** 流程图。

### Step 3：最小 LiteLLM 直连实验（30 分钟）

创建 `labs/day09_litellm_raw.py`（绕过项目封装，理解底层）：

```python
"""Day 09: LiteLLM 直连实验"""
import asyncio
import os

import litellm

async def main() -> None:
    model = os.getenv("LLM_DEFAULT_MODEL", "openai/gpt-4o-mini")
    if not os.getenv("OPENAI_API_KEY"):
        print("SKIP: 未设置 OPENAI_API_KEY，跳过真实调用")
        return
    response = await litellm.acompletion(
        model=model,
        messages=[{"role": "user", "content": "用一句话介绍 Agent Platform"}],
        max_tokens=100,
    )
    print(response.choices[0].message.content)

if __name__ == "__main__":
    asyncio.run(main())
```

```bash
# 加载 .env 后运行
export $(grep -v '^#' .env | xargs) 2>/dev/null || true
python labs/day09_litellm_raw.py
```

### Step 4：通过 LiteLLMProvider 调用（50 分钟）

创建 `labs/day09_provider_call.py`：

```python
"""Day 09: LiteLLMProvider 封装调用"""
import asyncio

from src.core.config import get_settings
from src.infrastructure.redis.impl import RedisClientImpl
from src.llm.circuit_breaker import RedisCircuitBreaker
from src.llm.litellm_provider import LiteLLMProvider
from src.llm.models import CompletionRequest, Message, MessageRole
from src.llm.retry import ExponentialRetryPolicy


async def main() -> None:
    settings = get_settings()
    if not settings.openai_api_key:
        print("SKIP: 无 OPENAI_API_KEY，请阅读源码路径或使用 pytest")
        return

    redis = await RedisClientImpl.from_settings(settings)
    try:
        provider = LiteLLMProvider(
            settings,
            ExponentialRetryPolicy(
                max_attempts=settings.llm_retry_max_attempts,
                base_delay=settings.llm_retry_base_delay,
            ),
            RedisCircuitBreaker(
                redis,
                threshold=settings.llm_circuit_breaker_threshold,
                timeout_seconds=settings.llm_circuit_breaker_timeout,
            ),
        )
        request = CompletionRequest(
            messages=[
                Message(role=MessageRole.SYSTEM, content="你是简洁助手。"),
                Message(role=MessageRole.USER, content="async/await 一句话解释"),
            ],
            max_tokens=80,
        )
        response = await provider.acomplete(request)
        print("model:", response.model)
        print("reply:", response.message.content)
        print("usage:", response.usage)
    finally:
        await redis.close()

if __name__ == "__main__":
    asyncio.run(main())
```

**前置**：Redis 需运行（熔断器依赖）。

```bash
docker compose -f deploy/docker-compose.yml up -d redis
python labs/day09_provider_call.py
```

### Step 5：流式输出实验（35 分钟）

创建 `labs/day09_stream.py`：

```python
"""Day 09: astream 流式实验"""
import asyncio

from src.core.config import get_settings
from src.infrastructure.redis.impl import RedisClientImpl
from src.llm.circuit_breaker import RedisCircuitBreaker
from src.llm.litellm_provider import LiteLLMProvider
from src.llm.models import CompletionRequest, Message, MessageRole
from src.llm.retry import ExponentialRetryPolicy


async def main() -> None:
    settings = get_settings()
    if not settings.openai_api_key:
        print("SKIP: 无 Key")
        return
    redis = await RedisClientImpl.from_settings(settings)
    try:
        provider = LiteLLMProvider(
            settings,
            ExponentialRetryPolicy(max_attempts=2, base_delay=0.5),
            RedisCircuitBreaker(redis, threshold=5, timeout_seconds=60),
        )
        request = CompletionRequest(
            messages=[Message(role=MessageRole.USER, content="数到 5")],
            max_tokens=50,
        )
        async for chunk in provider.astream(request):
            if chunk.content:
                print(chunk.content, end="", flush=True)
        print()
    finally:
        await redis.close()

if __name__ == "__main__":
    asyncio.run(main())
```

### Step 6：运行 LLM 单元测试（25 分钟）

```bash
pytest tests/llm/test_litellm_provider.py -v
```

无 Key 也应全绿（Mock）。阅读一个测试用例，理解 `patch` 用法。

### Step 7：错误路径观察（25 分钟）

故意使用无效 Key：

```bash
OPENAI_API_KEY=sk-invalid python labs/day09_litellm_raw.py
```

在笔记记录：异常类型、是否触发 `record_failure`、日志关键字。

### Step 8：Git 提交（15 分钟）

```bash
git add labs/ notes/day09-litellm-walkthrough.md
git commit -m "training: Day09 LiteLLM 适配层实验"
```

**注意**：勿 commit 真实 API Key；确认 `.env` 在 `.gitignore` 中。

---

## 当日验收清单

- [ ] 能解释 `openai/gpt-4o-mini` 路由字符串含义  
- [ ] 精读笔记含 `acomplete` / `astream` / `aembed` 流程  
- [ ] 有 Key：`labs/day09_provider_call.py` 成功返回回复  
- [ ] 无 Key：`tests/llm/test_litellm_provider.py` 全绿且能读 Mock 测试  
- [ ] 能说明 LiteLLM 异常如何映射到 `LLMRateLimitError` 等  
- [ ] 理解 `_to_litellm_messages` 对 `tool_calls` 的序列化  
- [ ] 完成当天 Git commit（无密钥泄露）  

---

## 常见问题

**Q：调用报错 `AuthenticationError`？**  
A：检查 `OPENAI_API_KEY` 是否写入 `.env` 且 `get_settings()` 能读到；LiteLLM 依赖 `os.environ`。

**Q：为何需要 Redis 才能调 LLM？**  
A：`LiteLLMProvider` 构造需要 `RedisCircuitBreaker`；可换内存 Mock 熔断器做纯 LLM 实验，但生产路径依赖 Redis。

**Q：`gpt-4o` 与 `gpt-4o-mini` 如何选？**  
A：开发调试用 mini 省钱；复杂推理再换大模型，改 `LLM_DEFAULT_MODEL` 即可，无需改代码。

---

## 作业与复盘（0.5h）

1. 阅读 `src/llm/retry.py` 与 `src/llm/circuit_breaker.py` 全文（Day 10 重点）  
2. 对照 ADR-003：连续 5 次失败熔断 60s 对应 `Settings` 哪两个字段？  
3. 思考：多实例部署时熔断状态为何必须存 Redis 而非进程内存？  

---

**Day 09 完成标志**：理解 LiteLLM 统一路由与 `LiteLLMProvider` 封装，能在有 Key 时完成补全/流式调用，无 Key 时能依赖 Mock 测试继续开发。
