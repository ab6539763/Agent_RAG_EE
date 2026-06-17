# Day 17 — Redis 短期记忆

> **阶段**：Phase 4 — 记忆与 RAG  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-16.md](./day-16.md)  
> **下一天**：[day-18.md](./day-18.md)  
> **建议分支**：`cursor/phase4-memory-rag-7af5`

---

## 学习目标

学完本日后，你应能够：

1. 解释 `RedisShortTermMemory` 的 Key 设计、List 操作与 TTL 策略  
2. 逐步读懂 `add_turn` / `get_recent_turns` / `trim` / `clear` 的实现  
3. 理解 `ConversationTurn` 的 JSON 序列化与 `model_validate_json` 反序列化  
4. 用 `redis-cli` 观察 `memory:stm:*` 键  
5. 跑通 `tests/memory/test_redis_store.py`，验证 3 轮写入再读出  

---

## 课前准备

- 已完成 Day 16：ADR-004、memory 模块结构  
- Redis 容器运行中：`docker compose -f deploy/docker-compose.yml ps redis`  
- 阅读 `src/infrastructure/redis/impl.py` 了解 `RedisClientImpl` 封装  

---

## 上午课件（3.5 小时）

### 第 1 节：Redis 作为短期记忆（1.25h）

#### 1.1 为什么选 Redis List

| 需求 | Redis 特性 |
|------|-----------|
| 按时间顺序存轮次 | List：`LPUSH` 新数据在头部 |
| 只保留最近 N 条 | `LTRIM` |
| 会话隔离 | Key 含 tenant_id + session_id |
| 自动过期 | `EXPIRE` TTL |

#### 1.2 Key 命名

```python
def _turns_key(tenant_id: str, session_id: str) -> str:
    return f"memory:stm:{tenant_id}:{session_id}:turns"
```

- `stm` = short-term memory  
- 多租户通过 `tenant_id` 隔离  

#### 1.3 数据结构与顺序

```text
LPUSH 后 List 头部是最新 turn
LRANGE 0 N  取的是「从新到旧」
get_recent_turns 最后 reverse → 「从旧到新」给 LLM
```

这对 LLM 上下文顺序至关重要。

---

### 第 2 节：`RedisShortTermMemory` 源码（1.25h）

#### 2.1 类定义（`src/memory/redis_store.py`）

```python
class RedisShortTermMemory(ShortTermMemory):
    def __init__(self, redis: RedisClientImpl, *, ttl: int = 86400) -> None:
        self._redis = redis
        self._ttl = ttl
```

默认 TTL **86400 秒（24 小时）**。

#### 2.2 `add_turn`

```python
async def add_turn(self, turn: ConversationTurn) -> None:
    key = _turns_key(turn.tenant_id, turn.session_id)
    payload = turn.model_dump_json()
    await self._redis.lpush(key, payload)
    await self._redis.expire(key, self._ttl)
```

每写入刷新 TTL，活跃会话不会意外过期。

#### 2.3 `get_recent_turns`

```python
raw_items = await self._redis.lrange(key, 0, stop)
turns = [ConversationTurn.model_validate_json(item) for item in raw_items]
turns.reverse()
return turns
```

- `limit` 限制返回条数  
- 返回 **oldest-first**，符合对话阅读习惯  

#### 2.4 `trim` 与 `clear`

```python
async def trim(self, session_id, tenant_id, keep: int) -> int:
    total = await self.get_turn_count(...)
    if total <= keep:
        return 0
    await self._redis.ltrim(key, 0, keep - 1)
    return total - keep
```

压缩后保留最近 5 轮即调用 `trim(..., keep=5)`。

---

### 第 3 节：与 Agent 集成（1h）

#### 3.1 加载历史 messages

`DefaultMemoryManager.load_context()` 调用：

```python
recent_turns = await self._short_term.get_recent_turns(
    session_id, tenant_id, limit=self._settings.agent_short_term_memory_turns,
)
```

再经 `_assemble_messages` 转为 `list[Message]`。

#### 3.2 保存一轮对话

Agent 运行结束后 `save_turn`：

```python
await self._short_term.add_turn(turn)
```

`ConversationTurn` 含 `user_message`、`assistant_message`、`tool_results`、`token_usage`。

#### 3.3 第二轮对话带上文

同一 `session_id` 第二次 `load_context` 时，`get_recent_turns` 返回上一轮数据，实现多轮连贯。

```mermaid
sequenceDiagram
    participant U as User
    participant M as MemoryManager
    participant R as Redis
    participant A as Agent

    U->>A: 第一轮问题
    A->>M: save_turn(turn1)
    M->>R: LPUSH turn1
    U->>A: 第二轮问题
    A->>M: load_context(session)
    M->>R: LRANGE turns
    R-->>M: [turn1]
    M-->>A: messages 含历史
```

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录 `$ROOT`

### Step 1：启动 Redis 并连通（15 分钟）

```bash
cd $ROOT
source .venv/bin/activate
docker compose -f deploy/docker-compose.yml up -d redis
docker compose -f deploy/docker-compose.yml exec redis redis-cli PING
```

### Step 2：通读 redis_store.py（30 分钟）

```bash
wc -l src/memory/redis_store.py
cat src/memory/redis_store.py
```

在 `notes/day17-redis-walkthrough.md` 为每个方法写一行注释说明。

### Step 3：运行 Redis 记忆单测（30 分钟）

```bash
pytest tests/memory/test_redis_store.py -v --tb=short
```

三个测试：

- `test_add_and_get_turns` — 写入读出顺序  
- `test_trim_turns` — 5 条 trim 到 2 条  
- `test_clear_session` — 清空会话  

### Step 4：手动写入 3 轮对话（45 分钟）

创建练习脚本 `notes/day17_manual_turns.py`：

```python
"""手动验证 Redis 短期记忆 3 轮读写"""
import asyncio
from uuid import uuid4

from src.llm.models import Message, MessageRole
from src.memory.models import ConversationTurn
from src.memory.redis_store import RedisShortTermMemory
# 按项目 bootstrap 或 conftest 获取 redis_client

async def main():
    # 参考 tests/memory/conftest 或 tests/conftest 中的 redis_client fixture
    from tests.conftest import redis_client  # 若存在；否则用 bootstrap
    store = RedisShortTermMemory(redis_client, ttl=3600)
    session_id = "training-day17"
    tenant_id = "t1"

    for i in range(3):
        await store.add_turn(
            ConversationTurn(
                turn_id=uuid4(),
                session_id=session_id,
                tenant_id=tenant_id,
                user_message=Message(role=MessageRole.USER, content=f"问题-{i}"),
                assistant_message=Message(role=MessageRole.ASSISTANT, content=f"回答-{i}"),
            ),
        )

    turns = await store.get_recent_turns(session_id, tenant_id)
    assert len(turns) == 3
    assert turns[0].user_message.content == "问题-0"
    assert turns[2].user_message.content == "问题-2"
    print("OK:", [t.user_message.content for t in turns])

if __name__ == "__main__":
    asyncio.run(main())
```

若 fixture 不便直接 import，可改为：

```bash
pytest tests/memory/test_redis_store.py -v -k "add_and_get"
```

并在笔记中记录预期行为。

### Step 5：redis-cli 观察 Key（30 分钟）

跑完测试后：

```bash
docker compose -f deploy/docker-compose.yml exec redis redis-cli KEYS "memory:stm:*"
```

查看某 key 内容：

```bash
docker compose -f deploy/docker-compose.yml exec redis redis-cli LRANGE "memory:stm:t1:s1:turns" 0 -1
```

（将 `t1:s1` 替换为测试中实际 tenant/session）

记录 TTL：

```bash
docker compose -f deploy/docker-compose.yml exec redis redis-cli TTL "memory:stm:t1:s1:turns"
```

### Step 6：验证 trim 行为（30 分钟）

```bash
pytest tests/memory/test_redis_store.py::test_trim_turns -v
```

在笔记中说明：trim 后保留的是 **最新的** 2 条还是最旧的 2 条？（结合 `LPUSH` + `LTRIM 0 keep-1` 分析）

### Step 7：阅读 ShortTermMemory 接口契约（20 分钟）

```bash
cat src/memory/store.py
```

对比接口方法与 `RedisShortTermMemory` 实现是否一一对应。

### Step 8：集成场景笔记与提交（30 分钟）

在 `notes/day17-integration.md` 回答：

1. 同一 `session_id` 第二轮对话如何带上文？  
2. Redis 故障时短期记忆会怎样？  
3. `get_recent_turns` 为何要做 `reverse()`？  

```bash
git add notes/day17-*.md
git commit -m "training: Day17 Redis 短期记忆实战笔记"
```

---

## 当日验收清单

- [ ] 能解释 Key 格式 `memory:stm:{tenant}:{session}:turns`  
- [ ] 能说明 LPUSH + reverse 如何保证 LLM 看到正确顺序  
- [ ] `pytest tests/memory/test_redis_store.py -v` 全部通过  
- [ ] 能在 redis-cli 中看到 `memory:stm:*` 键  
- [ ] 理解 TTL 在每次 `add_turn` 时刷新  
- [ ] 能描述 trim 在压缩流程中的作用  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：`LRANGE 0 -1` 返回顺序？**  
A：索引 0 是列表头部（最新 LPUSH 的项）；`get_recent_turns` 会 reverse 成时间正序。

**Q：能否用 Redis Stream 代替 List？**  
A：可以，但 List + LPUSH/LTRIM 更简单；当前实现满足需求。

**Q：测试后 Redis 里有脏数据？**  
A：测试 fixture 应清理；手动练习可用 `clear(session_id, tenant_id)` 或 `FLUSHDB`（仅开发环境）。

**Q：ConversationTurn 里 assistant_message 可以为 None 吗？**  
A：模型允许 `None`；组装 messages 时跳过空 assistant。

---

## 作业与复盘（0.5h）

1. 阅读 `src/infrastructure/redis/impl.py` 中 `lpush` / `lrange` / `ltrim` 封装  
2. 查看 `Settings.agent_short_term_memory_turns` 默认值  
3. 预习明天：`PgVectorLongTermMemory` 与 cosine 相似度  

---

**Day 17 完成标志**：Redis 短期记忆读写跑通，能在 redis-cli 验证键与 TTL，理解多轮对话上文加载。
