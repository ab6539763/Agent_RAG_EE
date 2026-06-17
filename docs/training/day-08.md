# Day 08 — PostgreSQL 与 Redis 基础设施

> **阶段**：Phase 2 — Core + 基础设施 + LLM  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-07.md](./day-07.md)  
> **下一天**：[day-09.md](./day-09.md)

---

## 学习目标

学完本日后，你应能够：

1. 解释 SQLAlchemy 2.0 async 引擎、连接池与 `async with session()` 事务边界  
2. 阅读 `src/infrastructure/database.py` 与 `src/infrastructure/db/session.py` 的端口-适配器关系  
3. 理解 `RedisClient` Protocol 及 `RedisClientImpl` 对 `redis.asyncio` 的封装  
4. 使用 Docker Compose 启动 Postgres（pgvector）与 Redis，并验证连通性  
5. 理解 Redis 在短期记忆、熔断状态、ARQ 队列中的角色（ADR-004、ADR-003、ADR-006）  
6. 跑通或模拟 `/ready` 健康检查逻辑（DB + Redis 均 healthy）  

---

## 课前准备

- Day 07 已完成，`Settings` 与环境变量笔记齐全  
- Docker 可用，`deploy/docker-compose.yml` 已读过  
- 分支：`cursor/phase2-core-infrastructure-llm-7af5`  
- 确认 `.env` 中 `DATABASE_URL` 与 `REDIS_URL` 与 compose 端口一致  

---

## 上午课件（3.5 小时）

### 第 1 节：PostgreSQL 与 asyncpg（1.5h）

#### 1.1 连接 URL 格式

```text
postgresql+asyncpg://postgres:postgres@localhost:5432/agent_platform
         ^^^^^^^^
         异步驱动前缀（区别于同步 psycopg2）
```

| 组件 | 本项目选型 | 用途 |
|------|-----------|------|
| PostgreSQL | 15+ | 业务表、任务状态、LangGraph checkpoint |
| pgvector 扩展 | 内置于 compose 镜像 | 向量存储（RAG、长期记忆） |
| asyncpg | SQLAlchemy 底层驱动 | 原生 async，高性能 |
| SQLAlchemy 2.0 | ORM + Core | `AsyncSession`、`create_async_engine` |

#### 1.2 `DatabaseSessionFactory` Protocol

`src/infrastructure/database.py`：

```python
@runtime_checkable
class DatabaseSessionFactory(Protocol):
    def session(self) -> AbstractAsyncContextManager[AsyncSession]: ...
    async def dispose(self) -> None: ...
```

还定义了 `BaseRepository`、`PaginationParams`、`PaginatedResult`——为 Phase 4+ 数据访问打基础。

#### 1.3 `AsyncDatabaseSessionFactory` 实现

`src/infrastructure/db/session.py`：

```python
self._engine = create_async_engine(
    settings.database_url,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    echo=settings.debug,
)
```

| 参数 | 含义 |
|------|------|
| `pool_size` | 连接池常驻连接数（默认 20） |
| `max_overflow` | 峰值额外连接（默认 10） |
| `echo` | debug 时打印 SQL |

**事务语义**：

```python
async with factory.session() as session:
    # 成功 → commit
    # 异常 → rollback → re-raise
```

#### 1.4 Repository 模式预览

```text
Service → Repository → AsyncSession → PostgreSQL
```

Domain 层不直接依赖 SQLAlchemy；Repository 实现在 `infrastructure/db/`。

---

### 第 2 节：Redis 客户端（1.25h）

#### 2.1 Redis 在本项目的三大用途

| 用途 | 数据结构 | Key 示例 | ADR |
|------|----------|----------|-----|
| 短期记忆 | List | `session:{tenant}:{session_id}:turns` | ADR-004 |
| 熔断状态 | Hash | `circuit_breaker:{model}` | ADR-003 |
| 任务队列 | ARQ 内部 | `arq:...` | ADR-006 |

#### 2.2 `RedisClient` Protocol

`src/infrastructure/redis_client.py` 定义异步操作：

| 方法 | Redis 命令 | 场景 |
|------|-----------|------|
| `get` / `set` | GET / SET | 简单 KV |
| `lpush` / `lrange` / `ltrim` | LPUSH / LRANGE / LTRIM | 对话轮次列表 |
| `hset` / `hgetall` | HSET / HGETALL | 熔断器状态 Hash |
| `ping` | PING | 健康检查 |

#### 2.3 `RedisClientImpl`

`src/infrastructure/redis/impl.py`：

```python
@classmethod
async def from_settings(cls, settings: Settings) -> RedisClientImpl:
    client = aioredis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )
    return cls(client)
```

- `decode_responses=True`：返回 `str` 而非 `bytes`  
- 与 `Settings.redis_url` 注入一致  

#### 2.4 分布式锁（预览）

同文件中的 `DistributedLock` ABC——长任务互斥、防重复入库（Phase 4+）。

---

### 第 3 节：健康检查与 bootstrap（0.75h）

#### 3.1 `/health` vs `/ready`

| 端点 | 检查内容 | K8s 探针 |
|------|----------|----------|
| `/health` | 进程存活 | liveness |
| `/ready` | DB + Redis 连通 | readiness |

#### 3.2 并发探针（Day 06 知识）

```python
db_ok, redis_ok = await asyncio.gather(
    check_database(),
    check_redis(),
)
```

#### 3.3 `src/infrastructure/bootstrap.py`

负责组装：

```text
Settings → AsyncDatabaseSessionFactory
         → RedisClientImpl
         → (Phase 2) LiteLLMProvider 依赖
```

应用关闭时 `await factory.dispose()`、`await redis.close()` 释放连接池。

---

## 下午实战手册（4 小时）

### Step 1：启动依赖服务（20 分钟）

```bash
cd $ROOT
docker compose -f deploy/docker-compose.yml up -d postgres redis
docker compose -f deploy/docker-compose.yml ps
```

等待 `healthy`：

```bash
docker compose -f deploy/docker-compose.yml logs postgres | tail -5
```

### Step 2：验证 Postgres 与 pgvector（25 分钟）

```bash
docker compose -f deploy/docker-compose.yml exec postgres \
  psql -U postgres -d agent_platform -c "SELECT 1 AS ok;"

docker compose -f deploy/docker-compose.yml exec postgres \
  psql -U postgres -d agent_platform -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

确认 `.env`：

```bash
grep DATABASE_URL .env
# 应与 compose 映射端口一致，默认 localhost:5432
```

### Step 3：验证 Redis（15 分钟）

```bash
docker compose -f deploy/docker-compose.yml exec redis redis-cli PING
docker compose -f deploy/docker-compose.yml exec redis redis-cli SET training:day08 "ok"
docker compose -f deploy/docker-compose.yml exec redis redis-cli GET training:day08
```

### Step 4：DB Session 实验脚本（45 分钟）

创建 `labs/day08_db_session.py`：

```python
"""Day 08: 异步 DB Session 实验"""
import asyncio
from sqlalchemy import text

from src.core.config import get_settings
from src.infrastructure.db.session import AsyncDatabaseSessionFactory


async def main() -> None:
    settings = get_settings()
    factory = AsyncDatabaseSessionFactory(settings)
    try:
        async with factory.session() as session:
            result = await session.execute(text("SELECT version()"))
            version = result.scalar_one()
            print("PostgreSQL:", version[:60], "...")
    finally:
        await factory.dispose()

if __name__ == "__main__":
    asyncio.run(main())
```

```bash
source .venv/bin/activate
python labs/day08_db_session.py
```

### Step 5：Redis 客户端实验（40 分钟）

创建 `labs/day08_redis_client.py`：

```python
"""Day 08: RedisClientImpl 实验"""
import asyncio

from src.core.config import get_settings
from src.infrastructure.redis.impl import RedisClientImpl


async def main() -> None:
    settings = get_settings()
    redis = await RedisClientImpl.from_settings(settings)
    try:
        assert await redis.ping() is True
        key = "training:day08:turns"
        await redis.delete(key)
        await redis.lpush(key, '{"role":"user","content":"hello"}')
        turns = await redis.lrange(key, 0, -1)
        print("turns:", turns)
        # 模拟熔断 Hash
        cb_key = "circuit_breaker:openai/gpt-4o-mini"
        await redis.hset(cb_key, {"state": "closed", "failure_count": "0"})
        print("circuit:", await redis.hgetall(cb_key))
    finally:
        await redis.close()

if __name__ == "__main__":
    asyncio.run(main())
```

```bash
python labs/day08_redis_client.py
```

### Step 6：阅读 infrastructure 源码（40 分钟）

```bash
cat src/infrastructure/database.py
cat src/infrastructure/db/session.py
head -70 src/infrastructure/redis/impl.py
ls src/infrastructure/db/
```

在 `notes/day08-infra.md` 回答：

1. `DatabaseSessionFactory` 与 `AsyncDatabaseSessionFactory` 的关系？  
2. 短期记忆为什么用 Redis List 而不是 String？  
3. 连接池 `dispose` 应在何时调用？  

### Step 7：测试 /ready 端点（30 分钟）

若 API 已可启动：

```bash
uvicorn src.main:app --host 0.0.0.0 --port 8000 &
sleep 3
curl -s http://localhost:8000/ready | python -m json.tool
curl -s http://localhost:8000/health | python -m json.tool
```

若返回 503：检查 Docker、`.env` URL、防火墙。

也可运行 infrastructure 相关测试：

```bash
pytest tests/ -q -k "redis or database or ready" --tb=short
```

### Step 8：Git 提交（15 分钟）

```bash
git add labs/ notes/day08-infra.md
git commit -m "training: Day08 PostgreSQL Redis 基础设施实验"
```

---

## 当日验收清单

- [ ] Postgres + Redis 容器均为 healthy  
- [ ] `labs/day08_db_session.py` 能打印 PostgreSQL 版本  
- [ ] `labs/day08_redis_client.py` lpush/lrange 与 hset/hgetall 成功  
- [ ] 能解释 `postgresql+asyncpg://` URL 含义  
- [ ] 能说明 Redis 在短期记忆与熔断中的不同数据结构  
- [ ] 阅读笔记 `day08-infra.md` 三个问题已回答  
- [ ] `/ready` 返回 200 或已记录失败原因  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：`asyncpg` 连接失败 `Connection refused`？**  
A：Docker 未启动或 `DATABASE_URL` 端口与 compose 不一致。检查 `docker compose ps`。

**Q：为何 Redis 和 ARQ 用不同 DB index（`/0` vs `/1`）？**  
A：`Settings.redis_url` 与 `arq_redis_url` 分离，避免键冲突；见 `config.py`。

**Q：pgvector 必须手动 `CREATE EXTENSION` 吗？**  
A：compose 镜像或 migration 通常已启用；实验脚本可 idempotent 执行。

---

## 作业与复盘（0.5h）

1. 阅读 ADR-004 中 Redis key 命名，与 `labs/day08_redis_client.py` 对照  
2. 预习 `src/llm/litellm_provider.py` 构造函数如何注入 `Settings` 与 `RedisCircuitBreaker`  
3. 若无 OpenAI Key，确认 `.env` 中 `# OPENAI_API_KEY` 注释状态（Day 9 需要）  

---

**Day 08 完成标志**：能从 Python 异步连接 Postgres 与 Redis，理解 infrastructure 层端口实现，为 LiteLLM 与熔断存储做好准备。
