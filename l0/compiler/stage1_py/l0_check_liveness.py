# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2025-2026 gwz

from dataclasses import dataclass
from l0_analysis import VarRefResolution
from l0_ast import Stmt, LetStmt, AssignStmt, ExprStmt, IfStmt, WhileStmt, ForStmt, ReturnStmt, CaseStmt, MatchStmt
from l0_ast import Expr, VarRef, BoolLiteral, UnaryOp, BinaryOp, CallExpr, IndexExpr, FieldAccessExpr, ParenExpr, CastExpr, TryExpr, NewExpr
from l0_check_state import CheckerState


@dataclass
class ExpressionLiveness:
    """Expression-only liveness and try-operator inspection."""

    state: CheckerState

    def _known_bool(self, expr: Expr) -> bool | None:
        """Record a flow-proven gate for lowering without skipping its evaluation.

        Args:
            expr: Boolean operand controlling a later expression.

        Returns:
            Known result, or None when either result remains possible.
        """
        proofs = self.state.analysis.known_bools
        key = id(expr)
        if key not in proofs:
            proofs[key] = self._compute_known_bool(expr)
        return proofs[key]

    def _compute_known_bool(self, expr: Expr) -> bool | None:
        """Determine a Boolean gate without assuming a value for dynamic operands.

        Args:
            expr: Operand controlling whether a later expression can run.

        Returns:
            The known result, or None if either result remains possible.
        """
        if isinstance(expr, BoolLiteral):
            return expr.value
        if isinstance(expr, ParenExpr):
            return self._known_bool(expr.inner)
        if isinstance(expr, CastExpr):
            target = expr.target_type
            if target.name == "bool" and not target.pointer_depth and not target.is_nullable:
                return self._known_bool(expr.expr)
        if isinstance(expr, UnaryOp) and expr.op == "!":
            inner = self._known_bool(expr.operand)
            return None if inner is None else not inner
        if isinstance(expr, BinaryOp) and expr.op in ("&&", "||", "==", "!="):
            left = self._known_bool(expr.left)
            if expr.op in ("&&", "||"):
                # Either false operand forces AND, either true operand forces OR.
                decisive = expr.op == "||"
                if left == decisive:
                    return decisive
                right = self._known_bool(expr.right)
                return right if left is not None or right == decisive else None
            if left is not None:
                right = self._known_bool(expr.right)
                if right is not None:
                    return (left == right) if expr.op == "==" else (left != right)
        return None

    def _expr_contains_try(self, expr: Expr, reachable_only: bool) -> bool:
        """Find postfix `?` in evaluated expressions or syntactically guarded branches.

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
            if reachable_only and expr.op in ("&&", "||"):
                gate = self._known_bool(expr.left)
                return gate is None or gate == (expr.op == "&&")
            return True
        if isinstance(expr, CallExpr):
            # Neither runtime evaluation nor a C failure branch exists for sizeof.
            if expr.bare_callee_name() == "sizeof":
                return False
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
        """Inspect the statement's own expressions, leaving child statements to their flow checks.

        Args:
            stmt: Statement to inspect.
            reachable_only: Use runtime reachability for exit replay. Header
                declarations must also be valid in emitted untaken branches.

        Returns:
            True when a matching propagation operator exists.
        """
        if isinstance(stmt, (LetStmt, ReturnStmt)):
            return stmt.value is not None and self._expr_contains_try(stmt.value, reachable_only)
        if isinstance(stmt, AssignStmt):
            return (self._expr_contains_try(stmt.target, reachable_only)
                    or self._expr_contains_try(stmt.value, reachable_only))
        if isinstance(stmt, (ExprStmt, CaseStmt, MatchStmt)):
            return self._expr_contains_try(stmt.expr, reachable_only)
        if isinstance(stmt, (IfStmt, WhileStmt, ForStmt)):
            return stmt.cond is not None and self._expr_contains_try(stmt.cond, reachable_only)
        return False

    def _check_local_read(self, expr: VarRef) -> None:
        """Check a resolved value read on the current incoming path."""
        if self.state._lookup_alive(expr.name) is False:
            self.state._error(expr, f"[TYP-0150] use of dropped variable '{expr.name}'")

    def _check_expr_liveness(self, expr: Expr) -> None:
        """Replay only local-variable use checks for an already typed expression."""
        if isinstance(expr, VarRef):
            if self.state.analysis.var_ref_resolution.get(id(expr)) is VarRefResolution.LOCAL:
                self._check_local_read(expr)
            return
        if isinstance(expr, UnaryOp):
            self._check_expr_liveness(expr.operand)
        elif isinstance(expr, BinaryOp):
            self._check_expr_liveness(expr.left)
            self._check_expr_liveness(expr.right)
        elif isinstance(expr, CallExpr):
            if expr.bare_callee_name() == "sizeof":
                return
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
