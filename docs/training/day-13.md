# Day 13 — ReAct Agent 实现

> **阶段**：Phase 3 — 大模型 Agent 与工具  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-12.md](./day-12.md)  
> **下一天**：[day-14.md](./day-14.md)  
> **建议分支**：`cursor/phase3-agents-tools-7af5`

---

## 学习目标

学完本日后，你应能够：

1. 逐步拆解 ReAct 循环：think（agent 节点）→ act（tools 节点）→ observe（ToolMessage 回填）  
2. 精读 `src/agents/patterns/react.py` 与 `src/agents/nodes.py` 的实现细节  
3. 理解 `max_iterations` 如何在 `react_agent_node` 中防止死循环  
4. 用 mock LLM 跑通 `tests/agents/test_react.py` 中的工具调用场景  
5. 说明 `ToolExecutionResult` 如何记录审计信息  

---

## 课前准备

- 已完成 Day 11–12：Function Calling、StateGraph、AgentState  
- 测试依赖已安装：`pytest tests/agents/ -q` 可运行  
- 阅读 `tests/agents/conftest.py` 了解 `agent_factory` 与 `mock_llm` fixture  

---

## 上午课件（3.5 小时）

### 第 1 节：ReAct 模式深入（1.25h）

#### 1.1 Think → Act → Observe 循环

```mermaid
sequenceDiagram
    participant U as User
    participant A as agent node
    participant L as LLM
    participant T as tools node
    participant R as Tool Registry

    U->>A: HumanMessage
    A->>L: CompletionRequest + tools
    L-->>A: AIMessage (tool_calls)
    A->>T: route "tools"
    T->>R: execute(calculator, args)
    R-->>T: ToolResult
    T-->>A: ToolMessage
    A->>L: messages + tool result
    L-->>A: AIMessage (final answer)
    A->>U: END
```

#### 1.2 为什么分两个节点

| 节点 | 职责 | 原因 |
|------|------|------|
| `agent` | 调用 LLM，可能产生 tool_calls | 纯推理步 |
| `tools` | 执行工具，生成 ToolMessage | 副作用隔离，便于审计与测试 |

#### 1.3 系统 Prompt

`ReActGraph` 默认系统提示（`src/agents/patterns/react.py`）：

```python
_REACT_SYSTEM_PROMPT = """You are a helpful AI assistant with access to tools.
Use tools when needed to answer the user's question accurately.
Think step by step, call tools when necessary, and provide a clear final answer."""
```

可通过 `AgentRunConfig.system_prompt` 覆盖。

---

### 第 2 节：`react_agent_node` 源码精读（1.25h）

#### 2.1 迭代计数与上限

```python
iteration = state.get("iteration", 0) + 1
if iteration > max_iterations:
    raise AgentMaxIterationsError(...)
```

- 每次进入 agent 节点 `iteration` +1  
- 超过 `max_iterations`（默认 15）抛异常，防止 LLM 无限调用工具  

#### 2.2 工具定义获取

```python
tool_defs = runtime.tool_registry.get_tool_definitions(
    tool_names=runtime.run_config.tools,
    permissions=runtime.user_permissions,
)
```

- `tools=None` 表示启用所有有权限的工具  
- 权限过滤在 registry 层完成（Day 15 详讲）  

#### 2.3 LLM 调用

```python
response = await runtime.llm.acomplete(
    CompletionRequest(
        messages=domain_messages,
        model=runtime.run_config.model,
        tools=tool_defs or None,
        tool_choice="auto" if tool_defs else "none",
    ),
)
```

返回更新：`messages`（新 AIMessage）、`iteration`、`metadata.last_usage`。

---

### 第 3 节：`react_tools_node` 与路由（1h）

#### 3.1 工具执行流程

1. 取最后一条 `AIMessage` 的 `tool_calls`  
2. 构建 `ToolContext`（tenant、user、session、run_id）  
3. 逐个 `tool_registry.execute(name, args, ctx)`  
4. 用 `prompt_guard.wrap_tool_output()` 包装输出（防注入）  
5. 追加 `ToolExecutionResult` 与 `ToolMessage`  

#### 3.2 `react_should_continue` 路由

```python
if isinstance(last, AIMessage) and last.tool_calls:
    return "tools"
return "end"
```

无 tool_calls 时图结束，`_build_result` 从 messages 提取最终答案。

#### 3.3 初始状态构建

`ReActGraph.get_initial_state()` 组装：

- SystemMessage（系统 prompt）  
- HumanMessage（经 prompt_guard 包装的用户输入）  
- `iteration=0`、`tool_results=[]`、`current_thought=None`  

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录 `$ROOT`

### Step 1：通读 ReAct 实现（30 分钟）

```bash
cd $ROOT
source .venv/bin/activate
wc -l src/agents/patterns/react.py src/agents/nodes.py
```

按顺序阅读：

1. `src/agents/patterns/react.py` — 图定义与初始状态  
2. `src/agents/nodes.py` — `react_agent_node`、`react_tools_node`、`react_should_continue`  

### Step 2：跟踪一次完整工具调用（40 分钟）

在 `notes/day13-trace.md` 中，对照 `tests/agents/test_react.py::test_react_with_tool_call` 手写状态变化：

| 步骤 | 节点 | messages 变化 | iteration |
|------|------|--------------|-----------|
| 0 | 初始 | system + user | 0 |
| 1 | agent | + AIMessage(tool_calls) | 1 |
| 2 | tools | + ToolMessage("4") | 1 |
| 3 | agent | + AIMessage("2+2 equals 4") | 2 |
| END | — | — | — |

### Step 3：阅读测试 fixture（30 分钟）

```bash
cat tests/agents/conftest.py
```

理解：

- `mock_llm` 如何被注入 `DefaultAgentGraphFactory`  
- `run_config` 的 `session_id`、`max_iterations` 默认值  

### Step 4：运行 ReAct 单测（30 分钟）

```bash
pytest tests/agents/test_react.py -v --tb=short
```

预期三个测试全绿：

- `test_react_arun_simple` — 简单问答  
- `test_react_with_tool_call` — 计算器工具调用  
- `test_react_astream` — 流式事件  

### Step 5：分析 tool_call mock 结构（30 分钟）

阅读 `test_react_with_tool_call` 中 `side_effect` 两次 `CompletionResponse`：

```python
# 第一次：模型请求工具
ToolCall(id="call_1", name="calculator", arguments={"expression": "2+2"})
# 第二次：模型根据工具结果回答
content="2+2 equals 4."
```

在 Python REPL 验证 `ToolCall` 模型：

```bash
python -c "
from src.llm.models import ToolCall
tc = ToolCall(id='x', name='calculator', arguments={'expression': '2+2'})
print(tc.model_dump())
"
```

### Step 6：验证 max_iterations 保护（30 分钟）

```bash
grep -n "AgentMaxIterationsError\|max_iterations" src/agents/nodes.py src/core/exceptions.py
```

阅读 `AgentMaxIterationsError` 定义，在笔记中说明：若 mock LLM 每次都返回 tool_calls，会在第几次迭代失败？

### Step 7：体验 astream 事件（30 分钟）

```bash
pytest tests/agents/test_react.py::test_react_astream -v -s
```

阅读 `src/agents/events.py`，列出 `AgentEvent` 类型：`run_started`、`step`、`token`、`tool_result`、`run_completed`。

### Step 8：笔记与提交（30 分钟）

在 `notes/day13-react-build.md` 中用伪代码写出「从零构建 ReAct 图」六步：

```text
1. 定义 ReActState(TypedDict)
2. 实现 agent 节点（调 LLM）
3. 实现 tools 节点（执行工具）
4. 实现 should_continue 路由
5. StateGraph 连线并 compile
6. get_initial_state 构建首屏 messages
```

```bash
git add notes/day13-*.md
git commit -m "training: Day13 ReAct Agent 源码跟踪笔记"
```

---

## 当日验收清单

- [ ] 能口述 Think → Act → Observe 三步  
- [ ] 能指出 `react_agent_node` 中 iteration 递增位置  
- [ ] 理解 `ToolMessage` 如何回填到 messages  
- [ ] `pytest tests/agents/test_react.py -v` 全部通过  
- [ ] 能解释 `max_iterations` 防死循环机制  
- [ ] `notes/day13-trace.md` 含完整状态变化表  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：为什么第一次 LLM 返回的 content 是空字符串？**  
A：模型把「意图」放在 `tool_calls` 里而非文本 content，属正常行为。

**Q：`tool_results` 和 `messages` 里的 ToolMessage 重复吗？**  
A：前者是领域审计模型（含 duration_ms）；后者是 LLM 上下文格式，职责不同。

**Q：测试里没有真调 OpenAI 吗？**  
A：没有。`mock_llm.acomplete` 返回预设 `CompletionResponse`，工具执行走真实 `CalculatorTool`。

**Q：如何限制 Agent 只能用 calculator？**  
A：`AgentRunConfig(tools=["calculator"])`。

---

## 作业与复盘（0.5h）

1. 阅读 `src/agents/messages.py` 中 `to_langchain_message` / `from_langchain_messages`  
2. 思考：若工具执行失败，`react_tools_node` 会如何表现？（阅读 `ToolResult.success` 分支）  
3. 预习明天：Planner-Executor 与 Multi-Agent 的图拓扑差异  

---

**Day 13 完成标志**：ReAct 在测试环境跑通一轮工具调用，理解 `max_iterations` 与节点分工。
