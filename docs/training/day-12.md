# Day 12 — LangGraph 基础

> **阶段**：Phase 3 — 大模型 Agent 与工具  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-11.md](./day-11.md)  
> **下一天**：[day-13.md](./day-13.md)  
> **建议分支**：`cursor/phase3-agents-tools-7af5`

---

## 学习目标

学完本日后，你应能够：

1. 解释 LangGraph 有向图编排模型：节点、边、条件路由、编译  
2. 读懂 `StateGraph` + `TypedDict` 状态定义与 `add_messages` reducer  
3. 列出 `AgentState` 全部字段并说明各自用途  
4. 理解 `AgentGraph` 抽象接口与 `BaseAgentGraph` 共享执行逻辑  
5. 画出 ReAct 三步循环图（agent → tools → agent → END）  

---

## 课前准备

- 已完成 Day 11：Prompt、Function Calling、术语表  
- 虚拟环境已激活，`langgraph` 已安装（`pip show langgraph`）  
- 可选：LangGraph 官方 Quickstart 1 小时（https://langchain-ai.github.io/langgraph/）  

---

## 上午课件（3.5 小时）

### 第 1 节：LangGraph 核心概念（1.25h）

#### 1.1 为什么用图而不是 while 循环

手写 Agent 循环常见问题：

| 问题 | 图编排的解法 |
|------|-------------|
| 分支逻辑混乱 | `add_conditional_edges` 显式路由 |
| 状态字段散落 | 统一 `TypedDict` State |
| 难以测试单步 | 每个 node 可独立单测 |
| 难以扩展新模式 | 换图即可（ReAct / Planner / Multi-Agent） |

见 [ADR-002](../adr/002-langgraph-agent-orchestration.md)。

#### 1.2 StateGraph 最小示例

```python
from typing import TypedDict
from langgraph.graph import StateGraph, END

class MyState(TypedDict):
    count: int

def increment(state: MyState) -> dict:
    return {"count": state["count"] + 1}

graph = StateGraph(MyState)
graph.add_node("inc", increment)
graph.set_entry_point("inc")
graph.add_edge("inc", END)
compiled = graph.compile()
result = compiled.invoke({"count": 0})  # {"count": 1}
```

关键 API：

| API | 作用 |
|-----|------|
| `StateGraph(StateSchema)` | 创建图，绑定状态类型 |
| `add_node(name, fn)` | 注册异步/同步节点函数 |
| `set_entry_point(name)` | 入口节点 |
| `add_edge(from, to)` | 固定边 |
| `add_conditional_edges(from, router, mapping)` | 条件路由 |
| `compile()` | 编译为可执行图 |

#### 1.3 状态 Reducer：`add_messages`

多轮对话中 `messages` 列表需要 **追加** 而非覆盖。项目使用：

```python
from typing import Annotated
from langgraph.graph.message import add_messages

messages: Annotated[list[AnyMessage], add_messages]
```

节点返回 `{"messages": [new_msg]}` 时，LangGraph 自动 merge 到已有列表。

---

### 第 2 节：项目 Agent 状态设计（1.25h）

#### 2.1 `src/agents/state.py` 结构

```text
AgentState（基类）
├── ReActState          # + current_thought
├── PlannerExecutorState # + plan, current_step_index, plan_raw
└── MultiAgentState     # + active_agent, agent_outputs, supervisor_decision
```

#### 2.2 `AgentState` 字段详解

| 字段 | 类型 | 用途 |
|------|------|------|
| `run_id` | str | 单次运行唯一标识 |
| `session_id` | str | 会话 ID，关联记忆 |
| `tenant_id` | str | 租户隔离 |
| `messages` | list[AnyMessage] | 对话历史（带 reducer） |
| `iteration` | int | 当前循环次数 |
| `max_iterations` | int | 最大循环（防死循环） |
| `tool_results` | list[ToolExecutionResult] | 工具执行审计 |
| `final_answer` | str \| None | 最终答案（部分模式显式设置） |
| `error` | str \| None | 错误信息 |
| `metadata` | dict | 扩展元数据（如 last_usage） |

#### 2.3 运行配置与结果

- `AgentRunConfig`：每次运行的输入配置（agent_type、tools、system_prompt 等）  
- `AgentRunResult`：运行结束输出（answer、messages、tool_results、token_usage）  

---

### 第 3 节：图接口与运行时注入（1h）

#### 3.1 `AgentGraph` 接口（`src/agents/graph.py`）

```python
class AgentGraph(ABC):
    async def arun(config, user_message) -> AgentRunResult
    async def astream(config, user_message) -> AsyncIterator[AgentEvent]
    async def resume(run_id, ...) -> AsyncIterator[AgentEvent]
    def get_initial_state(config, user_message) -> AgentState
```

三种 Agent 类型枚举：`REACT` / `PLANNER_EXECUTOR` / `MULTI_AGENT`。

#### 3.2 `GraphRuntime` 依赖注入

节点函数不直接 import 全局单例，而是通过 `RunnableConfig` 获取 runtime：

```python
def _get_runtime(config: RunnableConfig) -> GraphRuntime:
    return config["configurable"]["runtime"]
```

`GraphRuntime` 封装：`llm`、`tool_registry`、`run_config`、`user_permissions`、`prompt_guard`。

#### 3.3 ReAct 图拓扑预习

```mermaid
flowchart LR
    START --> agent[agent node]
    agent -->|tool_calls| tools[tools node]
    agent -->|no tool_calls| END
    tools --> agent
```

实现见 `src/agents/patterns/react.py` 的 `_build_graph()`。

#### 3.4 Checkpoint 与 interrupt（预习）

- `BaseAgentGraph.save_checkpoint()` 支持人机协同（HITL）暂停恢复  
- 正式 checkpoint 持久化在后续阶段扩展；本日理解概念即可  

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录 `$ROOT`

### Step 1：浏览 agents 目录结构（20 分钟）

```bash
cd $ROOT
source .venv/bin/activate
find src/agents -name "*.py" | sort
```

记录每个文件职责：

| 文件 | 职责 |
|------|------|
| `state.py` | 状态与配置模型 |
| `graph.py` | AgentGraph 接口 |
| `base.py` | BaseAgentGraph 共享 arun/astream |
| `nodes.py` | 共享节点函数 |
| `patterns/react.py` | ReAct 图实现 |
| `patterns/planner_executor.py` | Planner-Executor 图 |
| `patterns/multi_agent.py` | Multi-Agent 图 |
| `factory.py` | 图工厂与缓存 |
| `runtime.py` | 运行时上下文 |
| `events.py` | 流式事件 |
| `messages.py` | 领域消息 ↔ LangChain 消息转换 |

### Step 2：精读 `AgentState`（30 分钟）

```bash
python -c "
from src.agents.state import AgentState, ReActState, PlannerExecutorState, MultiAgentState
import typing
for cls in [AgentState, ReActState, PlannerExecutorState, MultiAgentState]:
    hints = typing.get_type_hints(cls, include_extras=True)
    print(f'=== {cls.__name__} ===')
    for k, v in hints.items():
        print(f'  {k}: {v}')
"
```

将输出粘贴到 `notes/day12-state-fields.md`。

### Step 3：精读 ReAct 图构建（40 分钟）

打开 `src/agents/patterns/react.py`，逐行理解 `_build_graph()`：

```python
graph = StateGraph(ReActState)
graph.add_node("agent", react_agent_node)
graph.add_node("tools", react_tools_node)
graph.set_entry_point("agent")
graph.add_conditional_edges("agent", react_should_continue, {"tools": "tools", "end": END})
graph.add_edge("tools", "agent")
return graph.compile()
```

在笔记中画出与课件一致的 mermaid 图。

### Step 4：阅读条件路由函数（30 分钟）

```bash
sed -n '130,138p' src/agents/nodes.py
```

理解 `react_should_continue`：

- 最后一条消息是 `AIMessage` 且含 `tool_calls` → 路由 `"tools"`  
- 否则 → 路由 `"end"`（END）  

### Step 5：理解 `BaseAgentGraph.arun` 执行流（40 分钟）

阅读 `src/agents/base.py` 中 `arun()` 方法：

```text
1. uuid4() 生成 run_id
2. _make_runtime(config) 构建运行时
3. get_initial_state() 构建初始状态
4. _compiled.ainvoke(initial, config=_graph_config(runtime))
5. _build_result() 组装 AgentRunResult
```

用注释在 `notes/day12-arun-flow.md` 中写 5 步说明。

### Step 6：阅读 Agent 工厂（30 分钟）

```bash
cat src/agents/factory.py
```

验证三种图均已注册：

```bash
python -c "
from src.agents.graph import AgentType
print([t.value for t in AgentType])
"
```

### Step 7：运行 agents 相关测试（30 分钟）

```bash
pytest tests/agents/test_messages.py -v
pytest tests/agents/ -q --tb=no -k "not react" 2>/dev/null || pytest tests/agents/test_messages.py -v
```

### Step 8：手绘 ReAct 循环图并提交（30 分钟）

在 `notes/day12-react-diagram.md` 中：

1. 画 StateGraph 拓扑图  
2. 标注每个节点读写的 state 字段  
3. 说明 `iteration` 在哪递增（提示：`react_agent_node`）  

```bash
git add notes/day12-*.md
git commit -m "training: Day12 LangGraph 状态与 ReAct 图笔记"
```

---

## 当日验收清单

- [ ] 能解释 `StateGraph` / `add_node` / `add_edge` / `compile`  
- [ ] 能列出 `AgentState` 至少 8 个字段及用途  
- [ ] 能画出 ReAct 三步循环图（agent ↔ tools）  
- [ ] 理解 `add_messages` reducer 的作用  
- [ ] 能说出 `GraphRuntime` 通过 `configurable` 注入的原因  
- [ ] `notes/day12-state-fields.md` 已记录四类 State 字段  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：节点函数必须 async 吗？**  
A：I/O 型节点（调 LLM、执行工具）必须 `async`；纯路由函数如 `react_should_continue` 可以是同步。

**Q：`TypedDict` 与 Pydantic BaseModel 为何混用？**  
A：LangGraph 状态推荐 `TypedDict`；配置与结果用 Pydantic 便于校验与序列化。

**Q：`final_answer` 和 messages 里最后一条 assistant 消息有什么区别？**  
A：Planner/Multi-Agent 模式会显式写 `final_answer`；ReAct 通常从 messages 提取。`_build_result` 优先取 `final_answer`。

**Q：图编译后可以修改吗？**  
A：编译后不可变；`DefaultAgentGraphFactory` 在启动时编译并缓存单例。

---

## 作业与复盘（0.5h）

1. 对比 `PlannerExecutorGraph._build_graph()` 与 ReAct 的拓扑差异  
2. 阅读 `src/agents/events.py`，了解 `AgentEvent` 有哪些类型  
3. 预习明天：完整跑通 `test_react_with_tool_call`  

---

**Day 12 完成标志**：读懂 LangGraph 状态与图结构，能指出项目中 `AgentState` 字段与 ReAct 图拓扑。
