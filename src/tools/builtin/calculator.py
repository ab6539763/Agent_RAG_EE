"""Built-in calculator tool with safe math evaluation."""

from __future__ import annotations

import ast
import operator
from typing import Any

from src.tools.base import BaseTool, ToolContext, ToolResult

_SAFE_OPERATORS: dict[type, Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
}


def _safe_eval(expression: str) -> float:
    """Evaluate a math expression using AST (no arbitrary code execution)."""
    node = ast.parse(expression, mode="eval")
    return float(_eval_node(node.body))


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type not in _SAFE_OPERATORS:
            raise ValueError(f"Unsupported operator: {op_type}")
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        return float(_SAFE_OPERATORS[op_type](left, right))
    if isinstance(node, ast.UnaryOp):
        op_type = type(node.op)
        if op_type not in _SAFE_OPERATORS:
            raise ValueError(f"Unsupported unary operator: {op_type}")
        return float(_SAFE_OPERATORS[op_type](_eval_node(node.operand)))
    msg = f"Unsupported expression node: {type(node)}"
    raise ValueError(msg)


class CalculatorTool(BaseTool):
    """Evaluate basic arithmetic expressions safely."""

    @property
    def name(self) -> str:
        return "calculator"

    @property
    def description(self) -> str:
        return "Evaluate a mathematical expression. Supports +, -, *, /, //, %, ** and parentheses."

    @property
    def parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Math expression to evaluate, e.g. '(2 + 3) * 4'",
                },
            },
            "required": ["expression"],
        }

    @property
    def required_permissions(self) -> list[str]:
        return ["tools:use"]

    async def execute(self, args: dict[str, Any], context: ToolContext) -> ToolResult:
        """Evaluate the expression and return the result."""
        del context
        expression = str(args.get("expression", "")).strip()
        if not expression:
            return ToolResult(success=False, error="expression is required")
        try:
            result = _safe_eval(expression)
            return ToolResult(success=True, output=str(result))
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))
