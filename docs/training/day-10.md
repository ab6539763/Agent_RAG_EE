# Day 10 — 重试、熔断与 Phase 2 测试

> **阶段**：Phase 2 — Core + 基础设施 + LLM（收官）  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-09.md](./day-09.md)  
> **下一天**：[day-11.md](./day-11.md)

---

## 学习目标

学完本日后，你应能够：

1. 解释指数退避重试算法及 `ExponentialRetryPolicy` 中 `coro_factory` 模式  
2. 描述熔断器三态（CLOSED / OPEN / HALF_OPEN）状态机及 Redis 存储结构  
3. 精读 `src/llm/retry.py` 与 `src/llm/circuit_breaker.py` 并与 ADR-003 对照  
4. 运行并通过 `pytest tests/llm/` 全部用例，理解 `pytest-asyncio` 与 `redis_client` fixture  
5. 模拟熔断打开场景，读懂 API 响应 `503` + `LLM_CIRCUIT_OPEN`  
6. 完成 Phase 2 周验收清单，总结第二周成果并预习 Phase 3 LangGraph  

---

## 课前准备

- Day 08 Redis 可用，Day 09 `LiteLLMProvider` 已阅读  
- 熟悉 `CircuitBreakerOpenError`、`LLMRateLimitError`（Day 07）  
- 分支：`cursor/phase2-core-infrastructure-llm-7af5`  
- 阅读 [ADR-003](../adr/003-litellm-llm-abstraction.md) 熔断段落  

---

## 上午课件（3.5 小时）

### 第 1 节：指数退避重试（1.5h）

#### 1.1 为什么 LLM 需要重试

| 错误类型 | 可重试？ | 原因 |
|----------|----------|------|
| `LLMRateLimitError` (429) | 是 | 限流常是暂时的 |
| `LLMTimeoutError` (504) | 是 | 网络抖动 |
| `ConnectionError` | 是 | 瞬时连接失败 |
| 普通 `LLMError`（4xx 参数错误） | 否 | 重试无意义 |

#### 1.2 指数退避公式

```text
delay = min(base_delay * 2^(attempt-1), max_delay)

attempt 1 失败 → 等待 1s
attempt 2 失败 → 等待 2s
attempt 3 失败 → 等待 4s（上限 max_delay=30s）
```

对应 `Settings`：

```bash
LLM_RETRY_MAX_ATTEMPTS=3
LLM_RETRY_BASE_DELAY=1.0
```

#### 1.3 `src/llm/retry.py` 走读

```python
_RETRYABLE_EXCEPTIONS = (LLMRateLimitError, LLMTimeoutError, ConnectionError, TimeoutError)

class ExponentialRetryPolicy(RetryPolicy):
    async def execute(self, operation: str, coro_factory: Callable[[], Awaitable[T]]) -> T:
        for attempt in range(1, self._max_attempts + 1):
            try:
                return await coro_factory()
            except _RETRYABLE_EXCEPTIONS as exc:
                ...
                delay = min(self._base_delay * (2 ** (attempt - 1)), self._max_delay)
                await asyncio.sleep(delay)
        raise LLMError(f"Operation '{operation}' failed after {self._max_attempts} attempts", ...)
```

**关键点**：

- 每次重试调用 `coro_factory()` 创建**新**协程  
- 非可重试异常直接 `raise`，不吞掉  
- 结构化日志：`logger.warning("llm.retry", operation=..., attempt=..., delay=...)`  

#### 1.4 与 LiteLLMProvider 的集成

```python
return await self._retry.execute(f"acomplete:{model}", _call)
```

`operation` 字符串用于日志与链路追踪关联。

---

### 第 2 节：Redis 熔断器（1.25h）

#### 2.1 熔断器模式

防止下游 LLM 持续故障时拖垮整个平台：

```text
CLOSED（正常）─连续 N 次失败─▶ OPEN（拒绝请求）
                                    │
                          超时后（60s）
                                    ▼
                              HALF_OPEN（试探）
                           成功 → CLOSED
                           失败 → OPEN
```

#### 2.2 ADR-003 参数

| 参数 | 默认值 | Settings 字段 |
|------|--------|---------------|
| 失败阈值 | 5 次 | `llm_circuit_breaker_threshold` |
| 熔断时长 | 60 秒 | `llm_circuit_breaker_timeout` |

#### 2.3 `src/llm/circuit_breaker.py` 走读

Redis Hash 存储：

```text
Key: circuit_breaker:{provider}
Fields:
  state: closed | open | half_open
  failure_count: "3"
  last_failure_at: "1718611200"
```

| 方法 | 行为 |
|------|------|
| `record_failure` | `failure_count++`；达阈值 → `state=open` |
| `record_success` | 重置 `failure_count=0`，`state=closed` |
| `get_state` | OPEN 且超时 → 转 HALF_OPEN |
| `assert_closed` | OPEN 时抛 `CircuitBreakerOpenError` (503) |
| `is_open` | 供监控查询 |

#### 2.4 多实例一致性

> 熔断状态通过 Redis 共享（多实例部署时）—— ADR-003

若用进程内存计数，实例 A 熔断而实例 B 仍放行，失去保护意义。

#### 2.5 API 错误响应

```json
{
  "code": "LLM_CIRCUIT_OPEN",
  "message": "Circuit breaker open for provider: openai/gpt-4o-mini",
  "details": {"provider": "openai/gpt-4o-mini"}
}
```

HTTP **503 Service Unavailable**——客户端应退避，而非立即重试。

---

### 第 3 节：Phase 2 测试策略（0.75h）

#### 3.1 `tests/llm/` 结构

| 文件 | 覆盖模块 |
|------|----------|
| `test_retry.py` | `ExponentialRetryPolicy` |
| `test_circuit_breaker.py` | `RedisCircuitBreaker` |
| `test_litellm_provider.py` | `LiteLLMProvider` + Mock LiteLLM |

#### 3.2 pytest-asyncio

```python
@pytest.mark.asyncio
async def test_retry_on_rate_limit() -> None:
    policy = ExponentialRetryPolicy(max_attempts=3, base_delay=0.01)
    ...
```

- `base_delay=0.01` 加速测试  
- 需要事件循环支持 async 测试函数  

#### 3.3 redis_client fixture

`test_circuit_breaker.py` 依赖真实或内存 Redis：

```python
async def test_circuit_opens_after_threshold(redis_client) -> None:
    breaker = RedisCircuitBreaker(redis_client, threshold=3, timeout_seconds=60)
```

#### 3.4 Phase 2 验收标准

| 检查项 | 命令 |
|--------|------|
| LLM 单测 | `pytest tests/llm/ -v` |
| Core 单测 | `pytest tests/core/ -v` |
| 全量基线 | `pytest tests/ -q` |
| 健康检查 | `curl /ready` → 200 |

---

## 下午实战手册（4 小时）

### Step 1：精读 retry.py（30 分钟）

```bash
cd $ROOT
cat src/llm/retry.py
```

在 `notes/day10-retry-cb.md` 回答：

1. 哪些异常会触发重试？哪些会立即失败？  
2. 第三次重试前 `delay` 是多少（`base_delay=1.0`）？  
3. 为什么用 `coro_factory` 而不是 `await coro`？  

### Step 2：精读 circuit_breaker.py（30 分钟）

```bash
cat src/llm/circuit_breaker.py
```

补充 `notes/day10-retry-cb.md`：画出三态转换图，标 Redis Hash 字段。

### Step 3：运行 retry 测试（25 分钟）

```bash
source .venv/bin/activate
docker compose -f deploy/docker-compose.yml up -d redis
pytest tests/llm/test_retry.py -v
```

阅读并复述三个测试：

- `test_retry_succeeds_first_attempt`  
- `test_retry_on_rate_limit`  
- `test_retry_exhausted`  

### Step 4：运行 circuit breaker 测试（30 分钟）

```bash
pytest tests/llm/test_circuit_breaker.py -v
```

重点理解：

```python
async def test_circuit_opens_after_threshold(redis_client) -> None:
    breaker = RedisCircuitBreaker(redis_client, threshold=3, timeout_seconds=60)
    for _ in range(3):
        await breaker.record_failure("test-model")
    assert await breaker.is_open("test-model") is True
```

### Step 5：手动模拟熔断（35 分钟）

创建 `labs/day10_trip_circuit.py`：

```python
"""Day 10: 手动触发熔断"""
import asyncio

from src.core.config import get_settings
from src.core.exceptions import CircuitBreakerOpenError
from src.infrastructure.redis.impl import RedisClientImpl
from src.llm.circuit_breaker import RedisCircuitBreaker


async def main() -> None:
    settings = get_settings()
    redis = await RedisClientImpl.from_settings(settings)
    model = "training/test-model"
    try:
        breaker = RedisCircuitBreaker(redis, threshold=3, timeout_seconds=60)
        # 清理旧状态
        await redis.delete(f"circuit_breaker:{model}")

        for i in range(3):
            await breaker.record_failure(model)
            print(f"failure {i+1}, state:", await breaker.get_state(model))

        print("is_open:", await breaker.is_open(model))
        try:
            await breaker.assert_closed(model)
        except CircuitBreakerOpenError as exc:
            print("expected:", exc.code.value, exc.status_code)
            print("dict:", exc.to_dict())
    finally:
        await redis.close()

if __name__ == "__main__":
    asyncio.run(main())
```

```bash
python labs/day10_trip_circuit.py
```

### Step 6：重试策略实验（30 分钟）

创建 `labs/day10_retry_lab.py`：

```python
"""Day 10: ExponentialRetryPolicy 实验"""
import asyncio

from src.core.exceptions import LLMRateLimitError
from src.llm.retry import ExponentialRetryPolicy


async def main() -> None:
    policy = ExponentialRetryPolicy(max_attempts=4, base_delay=0.2, max_delay=2.0)
    calls = 0

    async def flaky() -> str:
        nonlocal calls
        calls += 1
        print(f"attempt {calls}")
        if calls < 3:
            raise LLMRateLimitError("simulated 429")
        return "success"

    result = await policy.execute("lab.flaky", flaky)
    print("result:", result, "calls:", calls)

if __name__ == "__main__":
    asyncio.run(main())
```

```bash
python labs/day10_retry_lab.py
```

### Step 7：全量 LLM + Core 测试（30 分钟）

```bash
pytest tests/llm/ tests/core/ -v --tb=short
```

可选覆盖率：

```bash
pytest tests/llm/ tests/core/ --cov=src/llm --cov=src/core --cov-report=term-missing
```

记录通过数与失败项（若有）。

### Step 8：Phase 2 周验收（40 分钟）

撰写 `notes/week2-recap.md`：

```markdown
# 第二周复盘（Phase 2）

## 掌握技能
- asyncio / gather
- Settings / structlog / exceptions
- AsyncDatabaseSessionFactory / RedisClientImpl
- LiteLLMProvider / Retry / CircuitBreaker

## 测试结果
- pytest tests/llm/: PASS/FAIL
- pytest tests/ -q: N passed

## Phase 3 预习
- LangGraph StateGraph
- ADR-002
```

对照验收清单逐项打勾。

### Step 9：Git 提交（10 分钟）

```bash
git add labs/ notes/day10-retry-cb.md notes/week2-recap.md
git commit -m "training: Day10 重试熔断与 Phase2 验收"
```

---

## 当日验收清单

### Phase 2 结业检查

- [ ] 能白板画出熔断器三态转换  
- [ ] 能解释指数退避 delay 计算公式  
- [ ] `pytest tests/llm/ -v` 全部通过  
- [ ] `labs/day10_trip_circuit.py` 输出 `LLM_CIRCUIT_OPEN` + 503  
- [ ] `labs/day10_retry_lab.py` 第三次调用成功  
- [ ] 能说明 Redis Hash `circuit_breaker:*` 各字段含义  
- [ ] `pytest tests/ -q` 全量基线仍绿  
- [ ] `notes/week2-recap.md` 已完成  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：重试和熔断有什么区别？**  
A：重试针对**单次请求**的瞬时失败；熔断针对**提供商整体**的持续故障，打开后所有请求快速失败（503），保护系统。

**Q：HALF_OPEN 状态项目前如何使用？**  
A：`get_state` 会在超时后返回 HALF_OPEN；`assert_closed` 仅在 OPEN 时拒绝，HALF_OPEN 允许试探请求。完整半开逻辑可在后续迭代加强。

**Q：`test_circuit_breaker` 需要 Docker Redis 吗？**  
A：取决于 `conftest.py` fixture；多数项目用 fakeredis 或 compose Redis。若失败，先 `docker compose up -d redis`。

**Q：流式 `astream` 为何不走 RetryPolicy？**  
A：流式响应中途失败难以安全重放；客户端应自行决定是否重连。非流式 `acomplete`/`aembed` 使用重试。

---

## 作业与复盘（0.5h）

1. 阅读 [ADR-002 LangGraph](../adr/002-langgraph-agent-orchestration.md)（Phase 3 入口）  
2. 回顾两周笔记：从「架构一页纸」到「LiteLLM 可调用」的变化  
3. 预习 Day 11：Transformer 与 Prompt 基础；准备 OpenAI Playground 或继续 Mock 路径  

---

**Day 10 完成标志**：Phase 2 验收通过——Core 配置日志异常可用、DB/Redis 可连、LiteLLM 适配层带重试熔断且 `tests/llm/` 全绿，准备好进入 LangGraph Agent 开发（Phase 3）。
