#  SPDX-License-Identifier: MIT OR Apache-2.0
#  Copyright (c) 2025-2026 gwz

from dataclasses import dataclass, field
from enum import Enum
from collections import ChainMap
from collections.abc import Iterator, MutableMapping
from contextlib import contextmanager

from l0_compilation import CompilationUnit
from l0_context import CompilationContext
from l0_diagnostics import Diagnostic
from l0_locals import FunctionEnv
from l0_signatures import StructInfo, EnumInfo
from l0_symbols import SymbolKey, ModuleEnv
from l0_types import Type, FuncType, BuiltinType, StructType, EnumType, NullableType, PointerType


class VarRefResolution(Enum):
    """Enumeration of variable reference resolution targets."""
    LOCAL = "local"
    MODULE = "module"


@dataclass
class CleanupExpressionContext:
    """Expression metadata for one partially registered inline cleanup."""

    expr_types: dict[int, Type] = field(default_factory=dict)
    var_ref_resolution: dict[int, VarRefResolution] = field(default_factory=dict)
    intrinsic_targets: dict[int, Type] = field(default_factory=dict)
    known_bools: dict[int, bool | None] = field(default_factory=dict)
    checked: bool = False


@dataclass
class AnalysisResult:
    """Full front-end analysis result for an entry module.

    Attributes:
        cu: The compilation unit containing all modules.
        context: Cross-cutting compiler options and configuration.
        module_envs: Module-level symbol environments keyed by module name.
        func_types: Function signatures keyed by (module_name, decl_name).
        failed_functions: Declarations with missing types or unavailable by-value layouts.
        unavailable_layouts: Incomplete or cyclic layouts and their inline dependents.
        struct_infos: Struct definitions keyed by (module_name, decl_name).
        enum_infos: Enum definitions keyed by (module_name, decl_name).
        func_envs: Function scope information keyed by (module_name, decl_name).
        let_types: Types of top-level 'let' declarations keyed by (module_name, decl_name).
        local_annotation_types: Resolved local declaration types used for wrapper emission.
        redundant_wildcards: Identities of match wildcards covered by explicit variants.
        expr_types: Resolved types of expressions keyed by id(expr_node).
        var_ref_resolution: Resolution targets for VarRef nodes keyed by id(expr_node).
        intrinsic_targets: Target types for intrinsic operations keyed by id(expr_node).
        inline_cleanup_contexts: Expression metadata keyed by with identity and registered item count.
        known_bools: Boolean gates proven by flow analysis, including unknown results.
        diagnostics: List of all diagnostics accumulated during analysis.
    """
    cu: CompilationUnit | None = None
    context: CompilationContext = field(default_factory=CompilationContext.default)

    module_envs: dict[str, ModuleEnv] = field(default_factory=dict)

    # Keys are (module_name, decl_name)
    func_types: dict[SymbolKey, FuncType] = field(default_factory=dict)
    failed_functions: set[SymbolKey] = field(default_factory=set)
    unavailable_layouts: set[SymbolKey] = field(default_factory=set)
    struct_infos: dict[SymbolKey, StructInfo] = field(default_factory=dict)
    enum_infos: dict[SymbolKey, EnumInfo] = field(default_factory=dict)
    func_envs: dict[SymbolKey, FunctionEnv] = field(default_factory=dict)
    let_types: dict[SymbolKey, Type] = field(default_factory=dict)

    local_annotation_types: set[Type] = field(default_factory=set)

    redundant_wildcards: set[int] = field(default_factory=set)

    # Expression types keyed by id(expr_node)
    expr_types: MutableMapping[int, Type] = field(default_factory=dict)

    # VarRef resolution keyed by id(expr_node): VarRefResolution.LOCAL or VarRefResolution.MODULE
    var_ref_resolution: MutableMapping[int, VarRefResolution] = field(default_factory=dict)

    # Intrinsic function/type targets keyed by intrinsic id(expr_node)
    intrinsic_targets: MutableMapping[int, Type] = field(default_factory=dict)
    known_bools: MutableMapping[int, bool | None] = field(default_factory=dict)

    inline_cleanup_contexts: dict[tuple[int, int], CleanupExpressionContext] = field(default_factory=dict)
    _expression_base: tuple[MutableMapping, MutableMapping, MutableMapping, MutableMapping] | None = field(
        default=None, init=False, repr=False
    )

    diagnostics: list[Diagnostic] = field(default_factory=list)

    @contextmanager
    def cleanup_expression_context(self, context: CleanupExpressionContext | None) -> Iterator[None]:
        """Select cleanup expression metadata without changing the enclosing context.

        Args:
            context: Prefix metadata, or None for ordinary expression metadata.

        Yields:
            Control with the selected metadata active.
        """
        saved = self.expr_types, self.var_ref_resolution, self.intrinsic_targets, self.known_bools
        outermost = self._expression_base is None
        if outermost:
            self._expression_base = saved
        base = self._expression_base
        assert base is not None
        if context is None:
            self.expr_types, self.var_ref_resolution, self.intrinsic_targets, self.known_bools = base
        else:
            self.expr_types = ChainMap(context.expr_types, base[0])
            self.var_ref_resolution = ChainMap(context.var_ref_resolution, base[1])
            self.intrinsic_targets = ChainMap(context.intrinsic_targets, base[2])
            # A gate belongs to this prefix even when its value is unknown.
            self.known_bools = context.known_bools
        try:
            yield
        finally:
            self.expr_types, self.var_ref_resolution, self.intrinsic_targets, self.known_bools = saved
            if outermost:
                self._expression_base = None

    def has_errors(self) -> bool:
        """Check if any 'error' diagnostics were reported.

        Returns:
            True if at least one error exists, False otherwise.
        """
        return any(d.kind == "error" for d in self.diagnostics)

    def has_warnings(self) -> bool:
        """Check if any 'warning' diagnostics were reported.

        Returns:
            True if at least one warning exists, False otherwise.
        """
        return any(d.kind == "warning" for d in self.diagnostics)

    def is_arc_type(self, ty: Type) -> bool:
        """Check if a type requires Automatic Reference Counting (ARC).

        Currently, only the 'string' builtin type requires ARC.

        Args:
            ty: The type to check.

        Returns:
            True if the type is managed by ARC, False otherwise.
        """
        return isinstance(ty, BuiltinType) and ty.name == "string"

    def has_arc_data(self, typ: Type) -> bool:
        """Check if a type transitively contains ARC-managed data.

        This is used to determine if a value of this type requires retain/release
        orchestration during assignment or when going out of scope.

        Args:
            typ: The type to check.

        Returns:
            True if the type or any of its components are managed by ARC,
            False otherwise.
        """
        if self.is_arc_type(typ):
            return True

        if isinstance(typ, StructType):
            info = self.struct_infos.get((typ.module, typ.name))
            if info is None:
                return False
            return any(self.has_arc_data(f.type) for f in info.fields)

        if isinstance(typ, EnumType):
            enum_info = self.enum_infos.get((typ.module, typ.name))
            if enum_info is None:
                return False
            return any(
                any(self.has_arc_data(ft) for ft in vi.field_types)
                for vi in enum_info.variants.values()
            )

        if isinstance(typ, NullableType):
            if isinstance(typ.inner, PointerType):
                return False
            return self.has_arc_data(typ.inner)

        return False
