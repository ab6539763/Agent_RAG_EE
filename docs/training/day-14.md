# Day 14 — Planner-Executor 与 Multi-Agent

> **阶段**：Phase 3 — 大模型 Agent 与工具  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-13.md](./day-13.md)  
> **下一天**：[day-15.md](./day-15.md)  
> **建议分支**：`cursor/phase3-agents-tools-7af5`

---

## 学习目标

学完本日后，你应能够：

1. 解释 Planner-Executor 模式：先规划 JSON 步骤，再逐步执行，最后综合  
2. 精读 `src/agents/patterns/planner_executor.py` 四个节点与条件边  
3. 理解 Multi-Agent Supervisor 模式：路由 → 专家 → 聚合  
4. 精读 `src/agents/patterns/multi_agent.py` 的 supervisor / researcher / writer 分工  
5. 使用 `DefaultAgentGraphFactory` 按 `AgentType` 切换三种图并对比行为  

---

## 课前准备

- 已完成 Day 13：ReAct 循环、节点、mock 测试  
- 熟悉 `PlanStep`、`PlannerExecutorState`、`MultiAgentState`（`src/agents/state.py`）  
- 计算器工具可用（`src/tools/builtin/calculator.py`）  

---

## 上午课件（3.5 小时）

### 第 1 节：Planner-Executor 模式（1.5h）

#### 1.1 何时用 Planner vs ReAct

| 场景 | 推荐模式 | 原因 |
|------|----------|------|
| 简单问答、单步工具 | ReAct | 延迟低，实现简单 |
| 多步骤任务、需可见计划 | Planner-Executor | 计划可审计、可重试单步 |
| 创意写作、多角色协作 | Multi-Agent | 角色专业化 |

#### 1.2 图拓扑

```mermaid
flowchart LR
    START --> planner
    planner --> executor
    executor -->|more steps| executor
    executor -->|all done| synthesizer
    synthesizer --> END
```

#### 1.3 核心节点

| 节点 | 文件位置 | 职责 |
|------|----------|------|
| `planner_node` | `planner_executor.py` | LLM 生成 JSON 步骤数组 |
| `executor_node` | 同上 | 执行当前 `PlanStep`（调工具或记描述） |
| `executor_should_continue` | 同上 | `current_step_index < len(plan)` ? |
| `synthesizer_node` | 同上 | 汇总步骤结果，生成最终答案 |

#### 1.4 计划解析 `_parse_plan`

- 用正则提取 JSON 数组 `\[[\s\S]*\]`  
- 解析失败时降级为单步计划  
- 每步映射为 `PlanStep(step_id, description, tool_name, tool_args, status)`  

Planner 系统提示要求输出示例：

```json
[{"step_id": 1, "description": "Calculate 2+2", "tool_name": "calculator", "tool_args": {"expression": "2+2"}}]
```

---

### 第 2 节：Multi-Agent Supervisor 模式（1.25h）

#### 2.1 角色划分

| 角色 | 节点 | 系统 Prompt 要点 |
|------|------|-----------------|
| Supervisor | `supervisor_node` | 路由到 researcher / writer / done |
| Researcher | `researcher_node` | 分析、调研 |
| Writer | `writer_node` | 结构化输出 |
| Aggregator | `aggregator_node` | 合并 `agent_outputs` |

#### 2.2 Supervisor 决策格式

```json
{"agent": "researcher", "instruction": "分析用户需求……"}
{"agent": "done", "instruction": ""}
```

`_parse_supervisor_decision` 解析 JSON；失败时默认 researcher。

#### 2.3 循环与上限

```mermaid
flowchart TB
    supervisor -->|researcher| researcher
    supervisor -->|writer| writer
    supervisor -->|done| aggregate
    researcher -->|iteration < max| supervisor
    writer -->|iteration < max| supervisor
    researcher -->|max reached| aggregate
    writer -->|max reached| aggregate
    aggregate --> END
```

`max_iterations` 在 Multi-Agent 中被限制为 `min(config.max_iterations, 5)`。

---

### 第 3 节：工厂模式与图选型（0.75h）

#### 3.1 `DefaultAgentGraphFactory`

```python
# src/agents/factory.py
self.register_graph(AgentType.REACT, ReActGraph(...))
self.register_graph(AgentType.PLANNER_EXECUTOR, PlannerExecutorGraph(...))
self.register_graph(AgentType.MULTI_AGENT, MultiAgentGraph(...))
```

- 图在工厂初始化时 **编译并缓存**  
- `get_graph(agent_type)` 返回单例  

#### 3.2 `AgentType` 枚举

```python
class AgentType(StrEnum):
    REACT = "react"
    PLANNER_EXECUTOR = "planner_executor"
    MULTI_AGENT = "multi_agent"
```

#### 3.3 共享基础设施

三种图均继承 `BaseAgentGraph`，共享：

- `arun` / `astream` / `resume`  
- `_make_runtime` 依赖注入  
- `_build_result` 结果组装  

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录 `$ROOT`

### Step 1：精读 Planner-Executor（40 分钟）

```bash
cd $ROOT
source .venv/bin/activate
less src/agents/patterns/planner_executor.py
```

重点阅读：

- `_PLANNER_PROMPT` / `_SYNTHESIZER_PROMPT`  
- `planner_node` → `executor_node` → `synthesizer_node`  
- `executor_should_continue` 路由逻辑  

在 `notes/day14-planner.md` 记录：executor 如何处理 `tool_name=None` 的步骤？

### Step 2：手写 Planner 计划 JSON（20 分钟）

针对用户问题「计算 (10+5)*3 并解释步骤」，在笔记中手写 planner 应输出的 JSON 数组（至少 2 步）。

### Step 3：精读 Multi-Agent（40 分钟）

```bash
less src/agents/patterns/multi_agent.py
```

跟踪 `supervisor_route`：

```python
if agent == "done": return "aggregate"
if agent == "writer": return "writer"
return "researcher"
```

记录 `agent_outputs` 如何在 researcher/writer 节点中累积。

### Step 4：对比三种 State 扩展字段（30 分钟）

```bash
python -c "
from src.agents.state import ReActState, PlannerExecutorState, MultiAgentState
import typing
for cls in [ReActState, PlannerExecutorState, MultiAgentState]:
    base = set(typing.get_type_hints(__import__('src.agents.state', fromlist=['AgentState']).AgentState))
    own = set(typing.get_type_hints(cls)) - base
    print(cls.__name__, '=>', own)
"
```

### Step 5：用 Factory 切换图类型（40 分钟）

创建练习脚本 `notes/day14_factory_demo.py`：

```python
import asyncio
from src.agents.factory import DefaultAgentGraphFactory
from src.agents.graph import AgentType
from src.agents.state import AgentRunConfig
# 需配合 conftest 中的 mock 方式，或复制测试 fixture

async def main():
  # 参考 tests/agents/conftest.py 构建 mock_llm 与 registry
  pass

if __name__ == "__main__":
    asyncio.run(main())
```

更简单地 — 直接跑 agents 目录测试：

```bash
pytest tests/agents/ -v --tb=short 2>/dev/null | head -40
```

### Step 6：运行 agents 全量测试（30 分钟）

```bash
pytest tests/agents/ -q --tb=no
```

若有失败，定位是哪种 `AgentType` 相关。

### Step 7：模式选型练习（30 分钟）

在 `notes/day14-when-to-use.md` 中为以下场景选择模式并说明理由：

1. 「北京今天天气」— 单工具查询  
2. 「写一份三步市场调研报告」— 多阶段  
3. 「先调研竞品再写推广文案」— 多角色  

### Step 8：对比输出并提交（30 分钟）

在笔记中画三张并列拓扑图（ReAct / Planner / Multi-Agent），标注节点数量与 LLM 调用次数差异。

```bash
git add notes/day14-*.md
git commit -m "training: Day14 Planner 与 Multi-Agent 对比笔记"
```

---

## 当日验收清单

- [ ] 能说明 Planner-Executor 三阶段（plan → execute → synthesize）  
- [ ] 能解释 Multi-Agent 中 supervisor 的 JSON 路由  
- [ ] 能对比 ReAct vs Planner vs Multi-Agent 适用场景  
- [ ] 能指出 `DefaultAgentGraphFactory` 注册了几种图  
- [ ] 理解 `PlanStep.status` 的生命周期（pending → running → completed）  
- [ ] `pytest tests/agents/ -q` 通过  
- [ ] 完成当天 Git commit  

---

## 常见问题

**Q：Planner 输出的 JSON 格式错了怎么办？**  
A：`_parse_plan` 有降级逻辑：提取失败时把整个输出当作单步 description。

**Q：Multi-Agent 的 researcher 和 writer 能调工具吗？**  
A：当前实现中专家节点只调 LLM，不调工具；工具能力在 ReAct / Planner executor 中。

**Q：为什么 synthesizer 要单独再调一次 LLM？**  
A：把各步工具结果综合成用户友好的自然语言答案，而非拼接原始输出。

**Q：三种图能共用同一个 session_id 吗？**  
A：可以，但不同模式的 messages 结构不同；生产环境应按任务类型固定 agent_type。

---

## 作业与复盘（0.5h）

1. 阅读 `src/service/agent_service_impl.py` 看 API 层如何选型 `agent_type`  
2. 思考：Planner 某步工具失败时，`step.status` 和 `result` 会怎样？  
3. 预习明天：`DefaultToolRegistry` 与 `CalculatorTool`  

---

**Day 14 完成标志**：掌握两种进阶编排模式，能用 Factory 按名称获取对应图实例。
