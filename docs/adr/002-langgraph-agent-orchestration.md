# ADR-002: 使用 LangGraph 进行 Agent 编排

## 状态

已接受

## 背景

需要支持 ReAct、Planner-Executor、多 Agent 协作等编排模式。LangChain 的 `AgentExecutor` 已废弃，需要更灵活的图编排方案。

## 决策

使用 **LangGraph** (`StateGraph`) 作为 Agent 编排引擎:

- 每种编排模式实现为独立的 `StateGraph` 子图
- 共享 `AgentState` TypedDict 基类
- 通过 `astream()` / `astream_events()` 输出中间步骤供 SSE 推送
- 图编译后缓存，按 `agent_type` 单例管理

## 理由

1. LangGraph 是 LangChain 团队推荐的 Agent 编排方案，原生支持循环、条件分支、检查点
2. `StateGraph` 状态可序列化，支持断点恢复（配合 PostgreSQL checkpointer）
3. 与 LangChain 工具/Message 生态兼容，但不依赖废弃的 AgentExecutor

## 替代方案

| 方案 | 不选原因 |
|------|----------|
| 自研状态机 | 开发成本高，断点恢复需自建 |
| AutoGen | 多 Agent 对话为主，不适合工具调用为主的场景 |
| CrewAI | 抽象过重，定制灵活性不足 |

## 后果

- 依赖 `langgraph` 包，需关注版本升级
- 节点函数必须是 async（通过 `ainvoke` 路径）
- Human-in-the-loop 通过 `interrupt()` + checkpointer 实现
