# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2025-2026 gwz

from dataclasses import dataclass
from l0_ast import Expr, IntLiteral, NullLiteral, UnaryOp, ParenExpr, CastExpr
from l0_types import Type, BuiltinType, PointerType, NullableType, NullType, is_numeric_widening


@dataclass
class TypeCompatibility:
    """Assignment, cast, and scalar type-compatibility rules."""

    def _pointer_recovery(self, target: Type, source: Type) -> bool:
        """Recognize recovery at the outer pointer, including its nullable niche.

        Args:
            target: Resolved destination type.
            source: Resolved operand type.

        Returns:
            Whether an explicit cast recovers a typed pointer from raw storage.
        """
        while isinstance(target, NullableType):
            target = target.inner
        if isinstance(source, NullableType):
            source = source.inner
        return (isinstance(target, PointerType) and not self._is_void(target.inner)
                and isinstance(source, PointerType) and self._is_void(source.inner))

    def _can_assign(self, target: Type, source: Type, *, allow_promotion=False) -> bool:
        """Check if 'source' type can be assigned to 'target' type."""
        # Exact match
        if self._types_equal(target, source):
            return True

        # Null assignment
        if isinstance(source, NullType):
            if isinstance(target, NullableType):
                return True

        if is_numeric_widening(target, source):
            return True

        if allow_promotion and self._pointer_recovery(target, source):
            return True

        # Checked narrowing for built-in types (int -> byte) in casts
        if allow_promotion and isinstance(source, BuiltinType) and isinstance(target, BuiltinType):
            # Allow int -> byte in checked contexts (casts)
            if source.name == "int" and target.name == "byte":
                return True

        # Allow widening non-nullable to nullable promotion (T -> T?)
        if isinstance(target, NullableType):
            if self._can_assign(target.inner, source):
                return True

        # Nullable to non-nullable demotion (T? -> T) only if allowed (e.g., in casts)
        if allow_promotion and not isinstance(target, NullableType) and isinstance(source, NullableType):
            if self._can_assign(target, source.inner):
                return True

        # Preserve existing pointer-niche compatibility for nullable pointers.
        if (isinstance(target, NullableType) and isinstance(target.inner, PointerType)
                and isinstance(source, NullableType) and isinstance(source.inner, PointerType)):
            return self._can_assign(target.inner, source.inner)

        # Exact matches were handled above. A writable alias cannot convert stored values.
        if isinstance(source, PointerType) and isinstance(target, PointerType):
            return self._is_void(target.inner)

        return False

    def _is_nullable_or_ptr(self, t: Type) -> bool:
        """Check if type is nullable or a pointer."""
        return isinstance(t, (NullableType, PointerType))

    def _is_int_assignable(self, typ: Type | None) -> bool:
        """Check if type is 'int' or 'byte'."""
        return isinstance(typ, BuiltinType) and (typ.name == "int" or typ.name == "byte")

    def _const_int_value(self, expr: Expr) -> int | None:
        """Extract an integer literal value through parentheses and unary negation."""
        if isinstance(expr, IntLiteral):
            return expr.value
        if isinstance(expr, ParenExpr):
            return self._const_int_value(expr.inner)
        if isinstance(expr, UnaryOp) and expr.op == "-":
            inner = self._const_int_value(expr.operand)
            if inner is not None:
                return -inner
        return None

    def _is_const_null_for_explicit_cast(self, expr: Expr) -> bool:
        """Check whether a cast operand is provably null at compile time."""
        if isinstance(expr, NullLiteral):
            return True
        if isinstance(expr, ParenExpr):
            return self._is_const_null_for_explicit_cast(expr.inner)
        if isinstance(expr, CastExpr):
            return self._is_const_null_for_explicit_cast(expr.expr)
        return False

    def _is_bool(self, typ: Type | None) -> bool:
        """Check if type is 'bool'."""
        return isinstance(typ, BuiltinType) and typ.name == "bool"

    def _is_string(self, typ: NullType | Type) -> bool:
        """Check if type is 'string'."""
        return isinstance(typ, BuiltinType) and typ.name == "string"

    def _is_void(self, typ: Type) -> bool:
        """Check if type is 'void'."""
        return isinstance(typ, BuiltinType) and typ.name == "void"

    def _types_equal(self, a: Type, b: Type) -> bool:
        """Check if two types are exactly the same."""
        return a == b
