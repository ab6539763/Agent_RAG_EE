# Day 15 — 工具系统

> **阶段**：Phase 3 — 大模型 Agent 与工具（Phase 3 验收日）  
> **学时**：8 小时（课件 3.5h + 实战 4h + 复盘 0.5h）  
> **总纲**：[培训课程_30天_大模型开发小白.md](../培训课程_30天_大模型开发小白.md)  
> **上一天**：[day-14.md](./day-14.md)  
> **下一天**：[day-16.md](./day-16.md)  
> **建议分支**：`cursor/phase3-agents-tools-7af5`

---

## 学习目标

学完本日后，你应能够：

1. 实现符合 `BaseTool` 契约的自定义工具（name / description / parameters_schema / execute）  
2. 理解 `DefaultToolRegistry` 的注册、权限检查、审计日志流程  
3. 精读 `CalculatorTool` 的 AST 安全求值实现  
4. 说明 Tool → `ToolDefinition` → LLM function schema 的完整映射  
5. 通过 Phase 3 验收：三种 Agent 图测试 + calculator 工具调用成功  

---

## 课前准备

- 已完成 Day 11–14：ReAct、Planner、Multi-Agent  
- `pytest tests/tools/ tests/agents/ -q` 可运行  
- 了解 JSON Schema 基础（type / properties / required）  

---

## 上午课件（3.5 小时）

### 第 1 节：工具抽象层（1.25h）

#### 1.1 `BaseTool` 接口（`src/tools/base.py`）

```python
class BaseTool(ABC):
    @property
    def name(self) -> str: ...
    @property
    def description(self) -> str: ...
    @property
    def parameters_schema(self) -> dict[str, Any]: ...
    @property
    def required_permissions(self) -> list[str]: ...
    async def execute(self, args, context: ToolContext) -> ToolResult: ...
    def to_tool_definition(self) -> dict[str, Any]: ...
```

#### 1.2 执行上下文 `ToolContext`

| 字段 | 用途 |
|------|------|
| `tenant_id` | 租户隔离 |
| `user` | `AuthenticatedUser`（含 permissions） |
| `session_id` | 会话关联 |
| `run_id` | 单次 Agent 运行审计 |
| `metadata` | 扩展字段 |

工具设计为 **无状态**：所有上下文通过 `ToolContext` 传入。

#### 1.3 执行结果 `ToolResult`

```python
class ToolResult(BaseModel):
    success: bool = True
    output: str = ""
    error: str | None = None
    metadata: dict[str, Any] = {}
    duration_ms: float = 0.0
```

---

### 第 2 节：工具注册表（1.25h）

#### 2.1 `DefaultToolRegistry`（`src/tools/registry_impl.py`）

| 方法 | 行为 |
|------|------|
| `register(tool)` | 注册；重名抛 `CONFLICT` |
| `unregister(name)` | 移除工具 |
| `list_tools(permissions=...)` | 按权限过滤 |
| `get_tool_definitions(...)` | 生成 `list[ToolDefinition]` |
| `execute(name, args, ctx)` | 权限检查 → 执行 → 审计日志 |

#### 2.2 权限模型

```python
# calculator.py
def required_permissions(self) -> list[str]:
    return ["tools:use"]
```

`execute` 前检查 `permission_checker.has_permission(context.user, perm)`，失败抛 `ToolPermissionError`。

#### 2.3 审计日志

```python
logger.info("tool.executed", tool_name=name, success=..., duration_ms=..., tenant_id=..., run_id=...)
```

结构化日志便于后续接入 ELK / Loki。

---

### 第 3 节：内置工具与 Schema 生成（1h）

#### 3.1 项目内置工具

| 工具 | 路径 | 功能 |
|------|------|------|
| `calculator` | `src/tools/builtin/calculator.py` | 安全算术求值 |
| `echo` | `src/tools/builtin/echo.py` | 回显输入（调试） |
| `current_time` | `src/tools/builtin/datetime_tool.py` | 返回当前时间 |

#### 3.2 Calculator 安全设计

不使用 `eval()`，而用 `ast.parse` + 白名单运算符：

```python
_SAFE_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    # ...
}
```

防止用户通过表达式注入任意代码。

#### 3.3 Schema → LLM 映射链

```text
CalculatorTool.parameters_schema
    → ToolDefinition(name, description, parameters)
    → CompletionRequest.tools
    → LiteLLMProvider._to_litellm_tools()
    → OpenAI functions / tools API
```

---

## 下午实战手册（4 小时）

> 工作目录：项目根目录 `$ROOT`

### Step 1：浏览 tools 目录（20 分钟）

```bash
cd $ROOT
source .venv/bin/activate
find src/tools -name "*.py" | sort
```

| 文件 | 职责 |
|------|------|
| `base.py` | BaseTool、ToolContext、ToolResult |
| `registry.py` | ToolRegistry 抽象接口 |
| `registry_impl.py` | DefaultToolRegistry 实现 |
| `builtin/calculator.py` | 计算器 |
| `builtin/echo.py` | 回显 |
| `builtin/datetime_tool.py` | 时间 |
| `dynamic.py` | 动态工具（扩展阅读） |

### Step 2：精读 CalculatorTool（30 分钟）

```bash
python -c "
from src.tools.builtin.calculator import CalculatorTool
t = CalculatorTool()
print('name:', t.name)
print('schema:', t.parameters_schema)
print('definition:', t.to_tool_definition())
"
```

手动验证执行（异步）：

```bash
python -c "
import asyncio
from src.tools.builtin.calculator import CalculatorTool
from src.tools.base import ToolContext
from src.core.security import AuthenticatedUser

async def main():
    tool = CalculatorTool()
    user = AuthenticatedUser(user_id='u1', tenant_id='t1', permissions=['tools:use'], auth_method='internal')
    ctx = ToolContext(tenant_id='t1', user=user, session_id='s1', run_id='r1')
    r = await tool.execute({'expression': '(2+3)*4'}, ctx)
    print(r)

asyncio.run(main())
"
```

### Step 3：阅读 Registry 单测（30 分钟）

```bash
pytest tests/tools/test_registry.py -v --tb=short
```

关注测试用例：

- 注册与重复注册  
- 权限过滤 `list_tools`  
- `execute` 成功与 `ToolNotFoundError`  

### Step 4：跟踪 ReAct 中的工具调用链（30 分钟）

在 `notes/day15-tool-chain.md` 中从 `react_tools_node` 画调用链：

```text
react_tools_node
  → ToolRegistry.execute("calculator", args, ctx)
    → DefaultToolRegistry.execute
      → permission check
      → CalculatorTool.execute
      → ToolResult
  → ToolMessage(content=wrapped_output)
```

### Step 5：练习 — 添加 uppercase 工具（60 分钟）

在 `notes/day15_uppercase_tool.py` 中实现练习工具（**课程练习，可不合并主分支**）：

```python
"""练习：uppercase 工具"""
from typing import Any
from src.tools.base import BaseTool, ToolContext, ToolResult

class UppercaseTool(BaseTool):
    @property
    def name(self) -> str:
        return "uppercase"

    @property
    def description(self) -> str:
        return "Convert input text to uppercase."

    @property
    def parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to convert"},
            },
            "required": ["text"],
        }

    async def execute(self, args: dict[str, Any], context: ToolContext) -> ToolResult:
        text = str(args.get("text", ""))
        if not text:
            return ToolResult(success=False, error="text is required")
        return ToolResult(success=True, output=text.upper())
```

编写对应单测思路（可写在笔记中）：mock registry 注册后 `execute({"text": "hello"})` 应返回 `"HELLO"`。

### Step 6：Phase 3 验收测试（40 分钟）

```bash
# 三种 Agent 图
pytest tests/agents/ -q --tb=no

# 工具注册表
pytest tests/tools/ -q --tb=no

# 确认 calculator 在 ReAct 工具调用测试中通过
pytest tests/agents/test_react.py::test_react_with_tool_call -v
```

记录通过数量，目标：**agents + tools 相关测试全绿**。

### Step 7：查看 API 工具路由（20 分钟）

```bash
grep -n "tool" src/api/routes/tools.py | head -20
cat src/api/routes/tools.py
```

了解 HTTP 层如何暴露 `list_tools`（若有）。

### Step 8：Phase 3 总结笔记（30 分钟）

在 `notes/day15-phase3-summary.md` 中回答：

1. Tool → LLM function schema 映射有几步？  
2. 为什么 calculator 不用 `eval()`？  
3. ReAct / Planner / Multi-Agent 分别在哪用到 `tool_registry.execute`？  

```bash
git add notes/day15-*.md
git commit -m "training: Day15 工具系统与 Phase3 验收笔记"
```

---

## 当日验收清单

- [ ] 能说出 `BaseTool` 四个必实现属性/方法  
- [ ] 理解 `DefaultToolRegistry.execute` 的权限检查顺序  
- [ ] `CalculatorTool` AST 安全求值原理已记录  
- [ ] `pytest tests/agents/ tests/tools/ -q` 通过  
- [ ] `test_react_with_tool_call` 中 calculator 调用成功  
- [ ] 练习 uppercase 工具代码已写（笔记或本地文件）  
- [ ] 完成当天 Git commit  

### Phase 3 周验收（今日一并检查）

- [ ] 三种 Agent 图测试通过  
- [ ] 至少一次成功调用 `calculator` 工具  
- [ ] 理解 Tool → LLM function schema 映射  

---

## 常见问题

**Q：工具参数校验谁负责？**  
A：当前由 LLM 按 schema 生成参数；工具 `execute` 内做基本校验（如空 expression）。可扩展 JSON Schema 校验器。

**Q：同名工具注册两次？**  
A：`register` 抛 `AgentPlatformError`，`code=CONFLICT`，HTTP 409。

**Q：`tools:use` 权限从哪来？**  
A：`BaseAgentGraph._make_runtime` 默认给 `["tools:use", "agent:run"]`；生产环境从 JWT / API Key 映射。

**Q：动态工具 `dynamic.py` 做什么？**  
A：允许运行时注册 HTTP 回调类工具；Day 15 了解即可，后续扩展阅读。

---

## 作业与复盘（0.5h）

1. 阅读 `src/infrastructure/bootstrap.py` 中工具如何被注册到容器  
2. 为 uppercase 工具补全 pytest 用例（可选提交到 `tests/tools/`）  
3. 预习明天：ADR-004 双层记忆策略  

---

**Day 15 完成标志**：工具系统贯通，Phase 3 验收通过，准备进入 Phase 4 记忆模块。
