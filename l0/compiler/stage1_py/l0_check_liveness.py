# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2025-2026 gwz

from dataclasses import dataclass
from l0_analysis import VarRefResolution
from l0_ast import Stmt, LetStmt, AssignStmt, ExprStmt, Expr, VarRef, BoolLiteral, UnaryOp, BinaryOp, CallExpr, IndexExpr, FieldAccessExpr, ParenExpr, CastExpr, TryExpr, NewExpr
from l0_check_state import CheckerState


@dataclass
class ExpressionLiveness:
    """Expression-only liveness and try-operator inspection."""

    state: CheckerState

    def _can_yield_bool(self, expr: Expr, value: bool) -> bool:
        """Check whether a logical operand can enable a short-circuited branch.

        Args:
            expr: Boolean operand to inspect.
            value: Value needed to evaluate the next operand.

        Returns:
            True if the value is possible or unknown.
        """
        if isinstance(expr, BoolLiteral):
            return expr.value == value
        if isinstance(expr, ParenExpr):
            return self._can_yield_bool(expr.inner, value)
        if isinstance(expr, UnaryOp) and expr.op == "!":
            return self._can_yield_bool(expr.operand, not value)
        if isinstance(expr, BinaryOp) and expr.op in ("&&", "||"):
            # True AND and false OR require both operands to have that value.
            if value == (expr.op == "&&"):
                return self._can_yield_bool(expr.left, value) and self._can_yield_bool(expr.right, value)
            return self._can_yield_bool(expr.left, value) or self._can_yield_bool(expr.right, value)
        return True

    def _expr_contains_try(self, expr: Expr, reachable_only: bool) -> bool:
        """Find postfix `?`, optionally excluding unreachable logical operands.

        Args:
            expr: Expression to inspect.
            reachable_only: Whether to consider short-circuit evaluation.

        Returns:
            True when a matching propagation operator exists.
        """
        if isinstance(expr, TryExpr):
            return True
        if isinstance(expr, UnaryOp):
            return self._expr_contains_try(expr.operand, reachable_only)
        if isinstance(expr, BinaryOp):
            if self._expr_contains_try(expr.left, reachable_only):
                return True
            if not self._expr_contains_try(expr.right, reachable_only):
                return False
            return not reachable_only or expr.op not in ("&&", "||") or self._can_yield_bool(expr.left, expr.op == "&&")
        if isinstance(expr, CallExpr):
            if self._expr_contains_try(expr.callee, reachable_only):
                return True
            return any(self._expr_contains_try(arg, reachable_only) for arg in expr.args)
        if isinstance(expr, IndexExpr):
            return self._expr_contains_try(expr.array, reachable_only) or self._expr_contains_try(expr.index, reachable_only)
        if isinstance(expr, FieldAccessExpr):
            return self._expr_contains_try(expr.obj, reachable_only)
        if isinstance(expr, ParenExpr):
            return self._expr_contains_try(expr.inner, reachable_only)
        if isinstance(expr, CastExpr):
            return self._expr_contains_try(expr.expr, reachable_only)
        if isinstance(expr, NewExpr):
            return any(self._expr_contains_try(arg, reachable_only) for arg in expr.args)
        return False

    def _stmt_contains_try(self, stmt: Stmt, *, reachable_only: bool) -> bool:
        """Find propagation in an assignment or a ``with`` header item.

        Args:
            stmt: Statement to inspect.
            reachable_only: Use runtime reachability for exit replay. Header
                declarations must also be valid in emitted untaken branches.

        Returns:
            True when a matching propagation operator exists.
        """
        if isinstance(stmt, LetStmt):
            return self._expr_contains_try(stmt.value, reachable_only)
        if isinstance(stmt, AssignStmt):
            return (self._expr_contains_try(stmt.target, reachable_only)
                    or self._expr_contains_try(stmt.value, reachable_only))
        if isinstance(stmt, ExprStmt):
            return self._expr_contains_try(stmt.expr, reachable_only)
        return False

    def _check_expr_liveness(self, expr: Expr) -> None:
        """Replay only local-variable use checks for an already typed expression."""
        if isinstance(expr, VarRef):
            if self.state.analysis.var_ref_resolution.get(id(expr)) is VarRefResolution.LOCAL:
                alive = self.state._lookup_alive(expr.name)
                if alive is False:
                    self.state._error(expr, f"[TYP-0150] use of dropped variable '{expr.name}'")
            return
        if isinstance(expr, UnaryOp):
            self._check_expr_liveness(expr.operand)
        elif isinstance(expr, BinaryOp):
            self._check_expr_liveness(expr.left)
            self._check_expr_liveness(expr.right)
        elif isinstance(expr, CallExpr):
            self._check_expr_liveness(expr.callee)
            for arg in expr.args:
                self._check_expr_liveness(arg)
        elif isinstance(expr, IndexExpr):
            self._check_expr_liveness(expr.array)
            self._check_expr_liveness(expr.index)
        elif isinstance(expr, FieldAccessExpr):
            self._check_expr_liveness(expr.obj)
        elif isinstance(expr, ParenExpr):
            self._check_expr_liveness(expr.inner)
        elif isinstance(expr, CastExpr):
            self._check_expr_liveness(expr.expr)
        elif isinstance(expr, NewExpr):
            for arg in expr.args:
                self._check_expr_liveness(arg)
        elif isinstance(expr, TryExpr):
            self._check_expr_liveness(expr.expr)
