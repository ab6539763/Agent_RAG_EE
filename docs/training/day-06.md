# Day 06 — 异步 Python（asyncio）

> **阶段**：Phase 2 — Core + 基础设施 + LLM  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-05.md](./day-05.md)  
> **下一天**：[day-07.md](./day-07.md)

---

## 学习目标

学完本日后，你应能够：

1. 解释协程、事件循环、`async def` / `await` 的基本工作原理  
2. 使用 `asyncio.gather` 并发执行多个 I/O 任务并处理异常  
3. 说明为什么 Agent Platform 全链路采用异步（FastAPI、SQLAlchemy async、LiteLLM、Redis）  
4. 阅读 `src/infrastructure/db/session.py` 中 `async with session()` 的上下文管理  
5. 完成 `labs/day06_asyncio_lab.py` 并发实验并通过自测  
6. 区分「并发」与「并行」，以及 Python GIL 对 I/O 密集型应用的影响  

---

## 课前准备

- Phase 1 验收已完成，笔记中架构图齐全  
- 虚拟环境已激活，`pytest` 基线全绿  
- 可选分支：`cursor/phase2-core-infrastructure-llm-7af5`（若已存在）或继续在 Phase 1 分支上练习  
- 复习：Day 04 中所有接口方法均为 `async def`  

---

## 上午课件（3.5 小时）

### 第 1 节：协程与事件循环（1.5h）

#### 1.1 同步 vs 异步 I/O

| 模型 | 线程阻塞 | 适用场景 | 本项目示例 |
|------|----------|----------|-----------|
| 同步 | 等待 I/O 时线程卡住 | CPU 密集、简单脚本 | 不推荐用于 API |
| 异步 | 等待时让出控制权给事件循环 | 高并发 I/O | LLM、DB、Redis、HTTP |

```python
# 同步：串行，总耗时 ≈ 1s + 1s + 1s = 3s
def fetch_sync():
    time.sleep(1)
    return "data"

# 异步：并发，总耗时 ≈ 1s
async def fetch_async():
    await asyncio.sleep(1)  # 模拟网络 I/O
    return "data"
```

#### 1.2 核心概念

| 概念 | 说明 |
|------|------|
| **协程 (coroutine)** | `async def` 定义的函数；调用返回 coroutine 对象，不会立即执行 |
| **await** | 暂停当前协程，等待另一协程/I/O 完成 |
| **事件循环 (event loop)** | 调度协程执行的引擎；`asyncio.run()` 创建并运行 |
| **Task** | 被 loop 调度的协程包装；`asyncio.create_task()` |

```python
import asyncio

async def main():
    print("start")
    await asyncio.sleep(0.5)
    print("end")

asyncio.run(main())
```

#### 1.3 为什么 LLM 调用必须 async

- 单次 LLM 请求可能耗时 **数秒到数十秒**  
- FastAPI 异步路由下，同步阻塞会占满 worker，无法服务其他请求  
- `litellm.acompletion`、`redis.asyncio`、`asyncpg` 均为原生 async API  
- Agent 图节点 `ainvoke` 路径要求节点函数为 async（ADR-002）

#### 1.4 常见错误

| 错误写法 | 后果 |
|----------|------|
| 在 async 函数里 `time.sleep()` | 阻塞整个事件循环 |
| 忘记 `await` | 得到 coroutine 对象，逻辑不执行 |
| `asyncio.run()` 嵌套调用 | RuntimeError |
| 在 Jupyter 里混用 loop | 需 `await main()` 或 nest_asyncio |

---

### 第 2 节：asyncio.gather 与并发模式（1.25h）

#### 2.1 `asyncio.gather`

并发运行多个 awaitable，等待全部完成：

```python
import asyncio

async def fetch_url(name: str, delay: float) -> str:
    await asyncio.sleep(delay)
    return f"{name} ok"

async def main():
    results = await asyncio.gather(
        fetch_url("api", 1.0),
        fetch_url("db", 0.5),
        fetch_url("redis", 0.3),
    )
    print(results)  # ['api ok', 'db ok', 'redis ok']

asyncio.run(main())
```

| 参数 | 说明 |
|------|------|
| `return_exceptions=True` | 异常作为结果返回，不中断其他任务 |
| 顺序 | 结果列表顺序与传入顺序一致 |

#### 2.2 项目中的并发场景

| 场景 | 模式 | 相关代码 |
|------|------|----------|
| `/ready` 探针 | 同时 ping DB + Redis | `asyncio.gather(db_ping(), redis_ping())` |
| RAG 混合检索 | 向量 + BM25 并行 | Phase 4 `HybridRetriever` |
| 多工具调用 | 无依赖时可 gather | Agent 节点（谨慎：有依赖则串行） |

#### 2.3 `asyncio.Semaphore` 限流

防止同时发起过多 LLM 请求：

```python
sem = asyncio.Semaphore(5)

async def limited_call():
    async with sem:
        return await call_llm()
```

#### 2.4 与线程池的边界

- **asyncio**：单线程协作式多任务，适合 I/O  
- **`asyncio.to_thread()`**：把 CPU 密集或阻塞库丢进线程池  
- 本项目 RAG 解析大 PDF 可能用 `to_thread` 避免阻塞 loop  

---

### 第 3 节：FastAPI 与 SQLAlchemy async 预览（0.75h）

#### 3.1 FastAPI 异步路由

```python
@router.get("/health")
async def health():
    return {"status": "ok"}

@router.get("/ready")
async def ready(db=Depends(get_db), redis=Depends(get_redis)):
    await db.ping()
    await redis.ping()
    return {"status": "ready"}
```

路由函数为 `async def` 时，FastAPI 在事件循环中直接 await。

#### 3.2 `src/infrastructure/db/session.py` 走读

```python
class AsyncDatabaseSessionFactory:
    def __init__(self, settings: Settings) -> None:
        self._engine = create_async_engine(settings.database_url, ...)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self._session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
```

**使用方式**：

```python
async with db_factory.session() as session:
    result = await session.execute(select(...))
```

- `create_async_engine` + `asyncpg` 驱动  
- 上下文管理器保证 commit/rollback  

#### 3.3 `DatabaseSessionFactory` Protocol

定义在 `src/infrastructure/database.py`，实现类在 `db/session.py`——端口-适配器模式的典型例子。

---

## 下午实战手册（4 小时）

### Step 1：创建实验目录（5 分钟）

```bash
cd $ROOT
mkdir -p labs
```

### Step 2：基础协程练习（25 分钟）

创建 `labs/day06_asyncio_basics.py`：

```python
"""Day 06: asyncio 基础练习"""
import asyncio
import time

async def say_after(delay: float, msg: str) -> str:
    await asyncio.sleep(delay)
    return msg

async def main() -> None:
    start = time.perf_counter()
    # TODO: 用 await 串行调用两次 say_after(0.5, ...)，观察耗时
    # TODO: 改用 asyncio.gather 并发，对比耗时
    elapsed = time.perf_counter() - start
    print(f"elapsed: {elapsed:.2f}s")

if __name__ == "__main__":
    asyncio.run(main())
```

**期望**：串行 ≈ 1.0s，gather ≈ 0.5s。

运行：

```bash
python labs/day06_asyncio_basics.py
```

### Step 3：asyncio.gather 实验（40 分钟）

创建 `labs/day06_asyncio_lab.py`：

```python
"""Day 06: asyncio.gather 并发实验"""
import asyncio
import random

async def fake_http_get(url: str) -> dict:
    delay = random.uniform(0.2, 1.0)
    await asyncio.sleep(delay)
    if url == "http://fail.example":
        raise ConnectionError(f"failed: {url}")
    return {"url": url, "delay": round(delay, 2)}

async def fetch_all(urls: list[str]) -> list:
    return await asyncio.gather(*[fake_http_get(u) for u in urls])

async def fetch_all_safe(urls: list[str]) -> list:
    return await asyncio.gather(
        *[fake_http_get(u) for u in urls],
        return_exceptions=True,
    )

async def main() -> None:
    urls = [
        "http://api.example/health",
        "http://db.example/ping",
        "http://redis.example/ping",
    ]
    results = await fetch_all(urls)
    print("success:", results)

    mixed = ["http://ok.example", "http://fail.example"]
    safe = await fetch_all_safe(mixed)
    for r in safe:
        print(type(r).__name__, r)

if __name__ == "__main__":
    asyncio.run(main())
```

### Step 4：模拟 /ready 并发探针（35 分钟）

创建 `labs/day06_ready_probe.py`：

```python
"""模拟 /ready：并发检查 DB 与 Redis"""
import asyncio

async def check_postgres() -> bool:
    await asyncio.sleep(0.3)
    return True

async def check_redis() -> bool:
    await asyncio.sleep(0.2)
    return True

async def ready() -> dict:
    db_ok, redis_ok = await asyncio.gather(check_postgres(), check_redis())
    status = "ready" if (db_ok and redis_ok) else "not_ready"
    return {"status": status, "postgres": db_ok, "redis": redis_ok}

async def main():
    print(await ready())

if __name__ == "__main__":
    asyncio.run(main())
```

### Step 5：阅读项目 async 代码（45 分钟）

```bash
# 找出项目中 async def 密度最高的包
rg "async def" src/ --count-matches | sort -t: -k2 -nr | head -10

# 精读 DB session
less src/infrastructure/db/session.py

# 精读 LiteLLM 流式（预习 Day 9）
rg "async for" src/llm/litellm_provider.py -B2 -A2
```

在 `notes/day06-asyncio.md` 记录 3 处项目中的 `async` 用法及原因。

### Step 6：pytest-asyncio 初体验（30 分钟）

```bash
pytest tests/llm/test_retry.py -v -k "retry_succeeds"
```

阅读测试中的 `@pytest.mark.asyncio`：

```python
@pytest.mark.asyncio
async def test_retry_succeeds_first_attempt() -> None:
    policy = ExponentialRetryPolicy(max_attempts=3, base_delay=0.01)
    ...
```

理解：测试函数也是协程，由 pytest-asyncio 驱动事件循环。

### Step 7：Docker Postgres 连通性（25 分钟）

```bash
docker compose -f deploy/docker-compose.yml up -d postgres redis
docker compose -f deploy/docker-compose.yml exec postgres \
  psql -U postgres -d agent_platform -c "SELECT version();"
```

确认数据库可用——Day 8 将用 asyncpg 连接。

### Step 8：Git 提交（15 分钟）

```bash
git add labs/ notes/day06-asyncio.md
git commit -m "training: Day06 asyncio 实验与笔记"
```

---

## 当日验收清单

- [ ] 能解释协程、事件循环、`await` 的作用  
- [ ] `labs/day06_asyncio_lab.py` 运行成功，理解 `return_exceptions=True`  
- [ ] 能说明串行 `await` 与 `gather` 耗时差异  
- [ ] 阅读并注释 `src/infrastructure/db/session.py` 的 commit/rollback 逻辑  
- [ ] 能解释为什么 LLM 调用不能用 `time.sleep` 代替 `asyncio.sleep`  
- [ ] `notes/day06-asyncio.md` 含 3 处项目 async 用法  
- [ ] Postgres 容器可 `psql` 连接  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：`asyncio.run()` 能在 FastAPI 里用吗？**  
A：不能在内层随便用。FastAPI 已管理事件循环；业务代码只写 `async def` 路由/服务函数。

**Q：`gather` 和 `create_task` 有什么区别？**  
A：`create_task` 立即调度但不等待；`gather` 等待一组任务全部完成。 fire-and-forget 用 task，需要结果用 gather。

**Q：异步是否比多线程更快？**  
A：对 I/O 密集型高并发通常更省资源；CPU 密集仍需多进程或专用引擎。

---

## 作业与复盘（0.5h）

1. 阅读 [Python asyncio 文档 — Coroutines](https://docs.python.org/3/library/asyncio-task.html)  
2. 预习 `src/core/config.py` 中 `Settings` 如何被注入各模块（Day 7）  
3. 思考：`ExponentialRetryPolicy` 里 `await asyncio.sleep(delay)` 为何不会阻塞其他请求？  

---

**Day 06 完成标志**：理解异步 I/O 心智模型，能写 `asyncio.gather` 实验，能阅读项目中 `async with session()` 模式。
