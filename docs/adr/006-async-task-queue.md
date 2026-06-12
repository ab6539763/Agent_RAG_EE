# ADR-006: ARQ 作为异步任务队列

## 状态

已接受

## 背景

Agent 长任务（大文档入库、复杂多步推理）不能阻塞 HTTP 请求。需要支持断点恢复和人工审批。

## 决策

使用 **ARQ** (Async Redis Queue):

- 纯 asyncio 实现，与 FastAPI 技术栈一致
- 基于 Redis，复用已有 Redis 实例
- Worker 独立进程，通过 `arq worker` 启动

### 任务状态机
```
PENDING → RUNNING → COMPLETED
                   → FAILED → (retry) → RUNNING
                   → WAITING_APPROVAL → RUNNING (approved)
                                     → CANCELLED (rejected)
                   → PAUSED → RUNNING (resumed)
```

### 断点恢复
- 任务状态持久化到 PostgreSQL `agent_tasks` 表
- LangGraph checkpointer 存储图执行状态
- 恢复时从最后 checkpoint 继续执行

### 人工审批
- 图中设置 `interrupt_before=["approval_gate"]` 节点
- 任务状态变为 `WAITING_APPROVAL`
- 通过 `POST /v1/agents/tasks/{id}/approve` 触发恢复

## 理由

1. ARQ 原生 async，无需 sync-to-async 桥接
2. 比 Celery 轻量，配置简单
3. 支持 job timeout、retry、unique jobs

## 替代方案

| 方案 | 不选原因 |
|------|----------|
| Celery | 基于 sync，与 async 栈不协调；配置重量级 |
| Temporal | 功能强大但引入额外基础设施 |
| BackgroundTasks | 无持久化、无重试、进程重启丢失 |

## 后果

- 监控工具不如 Celery Flower 成熟（可用 ARQ Dashboard 或自建）
- 若未来需要复杂工作流编排，可迁移到 Temporal
- Worker 需独立部署和扩缩
