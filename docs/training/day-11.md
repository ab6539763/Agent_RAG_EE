# Day 11 — 大模型应用入门

> **阶段**：Phase 3 — 大模型 Agent 与工具  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-10.md](./day-10.md)  
> **下一天**：[day-12.md](./day-12.md)

---

## 学习目标

学完本日后，你应能够：

1. 用通俗语言解释 Transformer、Token、上下文窗口三者的关系  
2. 区分 System / User / Assistant / Tool 四种消息角色及其在对话中的作用  
3. 理解 Temperature、max_tokens 等采样参数对输出的影响  
4. 说明 Function Calling（Tool Use）的完整调用链：定义 → 请求 → 执行 → 回填  
5. 建立 Agent / Tool / Graph / Node / State 五词术语表，为 Day 12–15 打基础  

---

## 课前准备

- 已完成 Day 01–10：虚拟环境、Docker、LiteLLM 适配层、重试与熔断  
- 仓库根目录可运行 `pytest tests/llm/ -q`  
- 建议准备 OpenAI API Key（可选；本日大部分练习可用 mock）  
- 阅读预习：[ADR-002 LangGraph Agent 编排](../adr/002-langgraph-agent-orchestration.md)  

---

## 上午课件（3.5 小时）

### 第 1 节：大模型工作原理（1.25h）

#### 1.1 Transformer 通俗理解

大语言模型（LLM）本质是 **「下一个词预测器」**：给定前文，输出概率最高的后续 token 序列。

| 概念 | 含义 | 项目中的体现 |
|------|------|-------------|
| Token | 文本的最小切分单位（可能是字、词或子词） | `TokenUsage.input_tokens` / `output_tokens` |
| 上下文窗口 | 模型一次能「看见」的最大 token 数 | 影响记忆压缩策略（Day 16） |
| 自回归 | 逐 token 生成，每步把新 token 拼回输入 | `LLMProvider.astream()` 流式输出 |

**不必深入矩阵运算**，只需记住：模型不「理解」世界，而是根据统计规律续写文本。

#### 1.2 消息角色与对话结构

本项目在 `src/llm/models.py` 中定义了领域消息模型：

```python
class MessageRole(StrEnum):
    SYSTEM = "system"       # 系统指令：人设、规则、工具说明
    USER = "user"           # 用户输入
    ASSISTANT = "assistant" # 模型回复（可含 tool_calls）
    TOOL = "tool"           # 工具执行结果回填
```

典型多轮对话结构：

```text
[System]  你是助手，可使用 calculator 工具……
[User]    请计算 (2+3)*4
[Assistant] tool_calls: [{name: "calculator", args: {expression: "(2+3)*4"}}]
[Tool]    20
[Assistant] 计算结果是 20。
```

#### 1.3 Prompt 工程基础

| 技巧 | 说明 | 示例 |
|------|------|------|
| 角色设定 | System prompt 定义行为边界 | ReAct 默认 prompt 见 `src/agents/patterns/react.py` |
| 少样本（Few-shot） | 在 prompt 中给 1–3 个示例 | Planner 的 JSON 步骤示例 |
| 思维链（CoT） | 要求「逐步思考」 | ReAct 的 think-act-observe |
| 输出格式约束 | 要求 JSON / 固定字段 | Multi-Agent supervisor 的 JSON 决策 |

---

### 第 2 节：Token 与成本意识（1h）

#### 2.1 Token 计数

- 英文约 1 token ≈ 4 字符；中文约 1–2 字 ≈ 1 token（因分词器而异）  
- 每次 `acomplete` 返回 `TokenUsage`（见 `src/llm/models.py`）  
- Agent 多轮循环会 **累加** token，需设置 `max_iterations` 防止失控  

#### 2.2 采样参数

`CompletionRequest` 支持的关键参数：

| 参数 | 范围 | 效果 |
|------|------|------|
| `temperature` | 0.0–2.0 | 越低越确定；Planner 用 0.3，Supervisor 用 0.2 |
| `max_tokens` | 正整数 | 限制单次输出长度 |
| `stop` | 字符串列表 | 遇到停止符提前结束 |
| `tool_choice` | auto / none / required | 是否强制调用工具 |

#### 2.3 成本与延迟权衡

```mermaid
flowchart LR
    A[用户问题] --> B{需要工具?}
    B -->|是| C[LLM + Tool 多轮]
    B -->|否| D[单轮 LLM]
    C --> E[Token 成本更高]
    D --> F[延迟更低]
```

---

### 第 3 节：Function Calling 与 Agent 心智模型（1.25h）

#### 3.1 Function Calling 流程

1. **注册工具**：`BaseTool.to_tool_definition()` → `ToolDefinition`  
2. **传给 LLM**：`CompletionRequest(tools=[...], tool_choice="auto")`  
3. **模型决策**：Assistant 消息携带 `tool_calls`  
4. **执行工具**：`ToolRegistry.execute(name, args, ctx)`  
5. **回填上下文**：`ToolMessage` 写回 messages，再次调用 LLM  

#### 3.2 ReAct 论文要点

**ReAct** = Reasoning + Acting：

- **Thought**：模型内部推理（有时显式输出）  
- **Action**：调用工具  
- **Observation**：工具返回结果  

项目实现在 `src/agents/patterns/react.py` + `src/agents/nodes.py`。

#### 3.3 术语表（本日必背）

| 术语 | 定义 | 项目路径 |
|------|------|----------|
| Agent | 能感知、决策、行动的自主程序 | `src/agents/` |
| Tool | 可被 Agent 调用的外部能力 | `src/tools/` |
| Graph | 有向图编排 Agent 执行流 | LangGraph `StateGraph` |
| Node | 图中的单个处理步骤 | `react_agent_node` 等 |
| State | 在节点间传递的共享数据结构 | `src/agents/state.py` |

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录（以下 `$ROOT`）

### Step 1：复习 LLM 领域模型（20 分钟）

```bash
cd $ROOT
source .venv/bin/activate
```

打开并标注 `src/llm/models.py` 中五个类：

1. `Message` — 单条对话消息  
2. `ToolCall` — 模型请求的工具调用  
3. `ToolDefinition` — 传给 LLM 的工具 schema  
4. `CompletionRequest` — 完整补全请求  
5. `TokenUsage` — token 消耗统计  

### Step 2：阅读 LiteLLM 适配层（30 分钟）

```bash
less src/llm/litellm_provider.py
```

关注 `acomplete()` 如何把领域模型转为 LiteLLM 调用：

- `_to_litellm_messages()` — 消息格式转换  
- `_to_litellm_tools()` — 工具 schema 转换  
- 熔断检查 `circuit_breaker.assert_closed()`  

### Step 3：手写计算器 Agent 提示词（30 分钟）

在 `notes/day11-prompt.md` 中 **不用写代码**，手写一份 System Prompt，要求：

- 角色：数学助手  
- 规则：复杂表达式必须调用 `calculator` 工具  
- 输出：先说明思路，再给最终答案  

对照项目中的 `_REACT_SYSTEM_PROMPT`（`src/agents/patterns/react.py`）比较差异。

### Step 4：构造 CompletionRequest 练习（40 分钟）

创建练习脚本 `notes/day11_completion.py`（仅本地练习，不提交）：

```python
from src.llm.models import (
    CompletionRequest,
    Message,
    MessageRole,
    ToolDefinition,
)

tools = [
    ToolDefinition(
        name="calculator",
        description="Evaluate math expressions",
        parameters={
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "e.g. 2+2"},
            },
            "required": ["expression"],
        },
    ),
]

request = CompletionRequest(
    messages=[
        Message(role=MessageRole.SYSTEM, content="You are a math assistant."),
        Message(role=MessageRole.USER, content="What is (2+3)*4?"),
    ],
    tools=tools,
    tool_choice="auto",
    temperature=0.2,
)

print(request.model_dump_json(indent=2))
```

运行：

```bash
python notes/day11_completion.py
```

### Step 5：理解 Tool → Schema 映射（30 分钟）

阅读 `src/tools/builtin/calculator.py`：

```bash
grep -n "parameters_schema\|to_tool_definition" src/tools/base.py src/tools/builtin/calculator.py
```

画出映射链：

```text
CalculatorTool.parameters_schema
    → BaseTool.to_tool_definition()
    → ToolDefinition
    → CompletionRequest.tools
    → LiteLLM → OpenAI function calling format
```

### Step 6：运行 LLM 层单测（30 分钟）

```bash
pytest tests/llm/test_litellm_provider.py -v --tb=short
```

阅读测试中 mock 的 `tool_calls` 响应，理解「模型返回工具调用」的数据结构。

### Step 7：阅读 ADR-002（30 分钟）

```bash
cat docs/adr/002-langgraph-agent-orchestration.md
```

在笔记中回答：

- 为什么选 LangGraph 而不是手写 while 循环？  
- `AgentGraph` 接口有哪些方法？（见 `src/agents/graph.py`）

### Step 8：术语表与架构预习（30 分钟）

在 `notes/day11-glossary.md` 中填写五词术语表，并画一张简图：

```mermaid
flowchart TB
    User[User Message] --> Agent[Agent Node]
    Agent -->|tool_calls| Tools[Tool Registry]
    Tools -->|ToolMessage| Agent
    Agent -->|final answer| User
```

```bash
git add notes/day11-*.md
git commit -m "training: Day11 大模型入门笔记与术语表"
```

---

## 当日验收清单

- [ ] 能解释 System / User / Assistant / Tool 四种角色  
- [ ] 能说出 `temperature` 与 `tool_choice` 的作用  
- [ ] 手写计算器 Agent 提示词已完成  
- [ ] 理解 Function Calling 五步流程  
- [ ] 五词术语表（Agent / Tool / Graph / Node / State）已填写  
- [ ] `pytest tests/llm/test_litellm_provider.py` 通过  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：没有 OpenAI Key 能完成今天吗？**  
A：能。阅读代码、构造 `CompletionRequest`、跑 mock 单测均不需要真 Key。

**Q：Token 数和 API 账单对不上？**  
A：不同模型分词器不同；以 provider 返回的 `usage` 为准，本地估算仅作参考。

**Q：Function Calling 和 ReAct 是一回事吗？**  
A：不完全是。Function Calling 是 LLM API 能力；ReAct 是用该能力实现的 Agent 模式（思考→行动→观察循环）。

**Q：为什么项目不直接用 LangChain 的 ChatOpenAI？**  
A：见 ADR-003：LiteLLM 统一多后端，领域层用 `LLMProvider` 接口解耦。

---

## 作业与复盘（0.5h）

1. 阅读 `src/llm/provider.py` 中 `LLMProvider` 抽象接口  
2. 在笔记中回答：若把 `tool_choice` 设为 `"required"`，模型行为会如何变化？  
3. 预习明天：LangGraph 的 `StateGraph`、`add_node`、`add_edge` 是什么  

---

**Day 11 完成标志**：建立 Prompt / Token / Function Calling 心智模型，术语表就绪，为 LangGraph 实战做好准备。
