#  SPDX-License-Identifier: MIT OR Apache-2.0
#  Copyright (c) 2025-2026 gwz

"""Top-level signature resolution for the L0 compiler.

This module provides the SignatureResolver class which resolves types for
function parameters, return values, struct fields, enum payloads, and type aliases.
"""

from dataclasses import dataclass

from l0_ast import Node, TypeRef, FuncDecl, FieldDecl, StructDecl, EnumVariant, EnumDecl, TypeAliasDecl, LetDecl, \
    IntLiteral, BoolLiteral, ByteLiteral, StringLiteral, NullLiteral, CallExpr, VarRef, Expr
from l0_compilation import CompilationUnit
from l0_diagnostics import Diagnostic, diag_from_node
from l0_symbols import SymbolKey, ModuleEnv, SymbolKind, Symbol
from l0_types import (
    L0_PRIMITIVE_TYPES,
    Type,
    StructType,
    EnumType,
    NullableType,
    FuncType,
    get_builtin_type,
)
from l0_resolve import resolve_symbol, resolve_type_ref, TypeResolveErrorKind


@dataclass
class StructFieldInfo:
    """Information about a single struct field.

    Attributes:
        name: The name of the field.
        type: The resolved Type of the field.
    """
    name: str
    type: Type


@dataclass
class StructInfo:
    """Resolved type information for a struct.

    Attributes:
        struct_type: The base StructType.
        fields: List of StructFieldInfo objects for all fields.
    """
    struct_type: StructType
    fields: list[StructFieldInfo]


@dataclass
class EnumVariantInfo:
    """Information about a single enum variant.

    Attributes:
        name: The name of the variant.
        field_types: List of resolved types for the variant's payload fields.
    """
    name: str
    field_types: list[Type]


@dataclass
class EnumInfo:
    """Resolved type information for an enum.

    Attributes:
        enum_type: The base EnumType.
        variants: Mapping from variant names to their variant info.
    """
    enum_type: EnumType
    variants: dict[str, EnumVariantInfo]


class SignatureResolver:
    """Resolves top-level type signatures across all modules.

    The resolver processes:
    - Function signatures (parameters and return types).
    - Struct field types.
    - Enum variant payload types.
    - Type alias targets.
    - Module-level constant (let) types.

    It also performs cycle detection for value-type definitions.

    Attributes:
        cu: The compilation unit being processed.
        module_envs: Mapping of module names to their environments.
        diagnostics: Collected list of resolution diagnostics.
        func_types: Resolved function signatures keyed by (module, name).
        struct_infos: Resolved struct definitions keyed by (module, name).
        enum_infos: Resolved enum definitions keyed by (module, name).
        let_types: Resolved constant types keyed by (module, name).
    """

    def __init__(self, cu: CompilationUnit, module_envs: dict[str, ModuleEnv]):
        """Initialize the signature resolver.

        Args:
            cu: The compilation unit.
            module_envs: Environments produced by name resolution.
        """
        self.cu = cu
        self.module_envs = module_envs

        self.diagnostics: list[Diagnostic] = []

        # Side tables, keyed by (module_name, decl_name)
        self.func_types: dict[SymbolKey, FuncType] = {}
        self.struct_infos: dict[SymbolKey, StructInfo] = {}
        self.enum_infos: dict[SymbolKey, EnumInfo] = {}
        self.let_types: dict[SymbolKey, Type] = {}
        self.failed_functions: set[SymbolKey] = set()
        self.unavailable_layouts: set[SymbolKey] = set()
        self._reported_alias_cycles: set[SymbolKey] = set()

    def resolve(self) -> None:
        """Resolve all top-level signatures in the compilation unit.

        This iterates through all modules and their declarations, populating
        the resolution tables and reporting any errors found.
        """
        for module in self.cu.modules.values():
            env = self.module_envs[module.name]
            self._resolve_module_signatures(env)

        # After resolving all signatures, detect value-type cycles
        self._detect_value_type_cycles()

    # --- internal helpers ---

    def _resolve_module_signatures(self, env: ModuleEnv) -> None:
        """Resolve all declarations within a single module."""
        for decl in env.module.decls:
            sym = env.locals.get(decl.name)
            if sym is None:
                continue
            if sym.node is not decl and not (isinstance(decl, LetDecl) and sym.kind is SymbolKind.LET):
                continue
            if isinstance(decl, StructDecl):
                self._resolve_struct(env, decl)
            elif isinstance(decl, EnumDecl):
                self._resolve_enum(env, decl)
            elif isinstance(decl, FuncDecl):
                self._resolve_func(env, decl)
            elif isinstance(decl, TypeAliasDecl):
                self._resolve_type_alias(env, decl)
            elif isinstance(decl, LetDecl):
                self._resolve_let(env, decl)

    def _emit(self, diag: Diagnostic) -> None:
        """Add a diagnostic to the collection."""
        self.diagnostics.append(diag)

    # --- type resolution core ---

    def _resolve_type_ref(
            self,
            env: ModuleEnv,
            tref: TypeRef,
            alias_stack: set[SymbolKey] | None = None,
    ) -> Type | None:
        """Resolve a TypeRef in the context of a module environment.

        Args:
            env: The current module environment.
            tref: The TypeRef AST node to resolve.
            alias_stack: Stack of aliases being resolved (for cycle detection).

        Returns:
            The resolved Type if successful, otherwise None.
        """
        if tref.name_qualifier is not None:
            full = "::".join(tref.name_qualifier + [tref.name])
            if tref.module_path:
                full = f"{'.'.join(tref.module_path)}::{full}"
            simple = tref.name
            if tref.module_path:
                simple = f"{'.'.join(tref.module_path)}::{tref.name}"
            self._emit(diag_from_node(
                kind="error",
                message=f"[SIG-0018] nested symbol path '{full}': "
                        f"paths must have the form 'module::symbol' (did you mean '{simple}'?)",
                module_name=env.name, filename=env.module.filename, node=tref,
            ))
            return None

        result = resolve_type_ref(
            self.module_envs,
            env.name,
            tref,
            module_path=tref.module_path,
            resolve_alias=lambda sym: self._resolve_type_alias_symbol(env, sym, alias_stack),
        )
        if result.type is None:
            if result.error is TypeResolveErrorKind.AMBIGUOUS_TYPE:
                modules_str = "', '".join(result.ambiguous_modules)
                hints = " or ".join(f"'{m}::{result.name}'" for m in result.ambiguous_modules)
                self._emit(
                    diag_from_node(
                        kind="error",
                        message=(
                            f"[SIG-0019] ambiguous type '{result.name}' (imported from modules "
                            f"'{modules_str}'); use {hints} to disambiguate"
                        ),
                        module_name=env.name,
                        filename=env.module.filename,
                        node=tref,
                    )
                )
                return None
            if result.error is TypeResolveErrorKind.UNKNOWN_TYPE:
                self._emit(
                    diag_from_node(
                        kind="error",
                        message=f"[SIG-0019] unknown type '{result.name}' in module '{env.name}'",
                        module_name=env.name,
                        filename=env.module.filename,
                        node=tref,
                    )
                )
                return None
            if result.error in (TypeResolveErrorKind.UNKNOWN_MODULE, TypeResolveErrorKind.MODULE_NOT_IMPORTED):
                self._emit(
                    diag_from_node(
                        kind="error",
                        message=f"[SIG-0019] unknown type '{result.name}' in module '{env.name}'",
                        module_name=env.name,
                        filename=env.module.filename,
                        node=tref,
                    )
                )
                return None
            if result.error is TypeResolveErrorKind.UNRESOLVED_ALIAS:
                return None
            if result.error is TypeResolveErrorKind.INVALID_NULLABLE_VOID:
                self._emit(
                    diag_from_node(
                        kind="error",
                        message="[SIG-0011] type 'void' cannot be nullable",
                        module_name=env.name,
                        filename=env.module.filename,
                        node=tref,
                    )
                )
                return None
            if result.error in (TypeResolveErrorKind.NOT_A_TYPE, TypeResolveErrorKind.VARIANT_AS_TYPE):
                self._emit(
                    diag_from_node(
                        kind="error",
                        message=(
                            f"[SIG-0010] symbol '{result.name}' in module '{env.name}' "
                            f"is not a type (kind={result.symbol.kind.name})"
                        ),
                        module_name=env.name,
                        filename=env.module.filename,
                        node=tref,
                    )
                )
                return None

        return result.type

    def _resolve_type_alias_symbol(
            self,
            env: ModuleEnv,
            sym: Symbol,
            alias_stack: set[SymbolKey] | None = None,
    ) -> Type | None:
        """Resolve a TYPE_ALIAS symbol to its target Type.

        Caches the result in `sym.type`. Detects recursive alias cycles.

        Args:
            env: Current module environment.
            sym: The type alias symbol to resolve.
            alias_stack: Set of alias identifiers currently being resolved.

        Returns:
            The target Type if successful, otherwise None.
        """
        if sym.type is not None:
            return sym.type

        key = (sym.module.name, sym.name)

        if alias_stack is None:
            alias_stack = set()

        if key in alias_stack:
            if key in self._reported_alias_cycles:
                return None
            self._reported_alias_cycles.add(key)
            self._emit(
                diag_from_node(
                    kind="error",
                    message=(
                        f"[SIG-0020] cyclic type alias involving '{sym.name}' in module "
                        f"'{sym.module.name}'"
                    ),
                    module_name=env.name,
                    filename=sym.module.filename,
                    node=(sym.node if isinstance(sym.node, Node) else None)
                )
            )
            return None

        alias_stack.add(key)

        decl = sym.node
        if not isinstance(decl, TypeAliasDecl):
            # Defensive check - this should not happen if name resolution is correct
            self._emit(
                diag_from_node(
                    kind="error",
                    message=(
                        f"[SIG-9029] internal error: TYPE_ALIAS symbol '{sym.name}' does not "
                        f"reference a TypeAliasDecl"
                    ),
                    module_name=env.name,
                    filename=env.module.filename,
                    node=(decl if isinstance(decl, Node) else None),
                )
            )
            alias_stack.remove(key)
            return None

        target_tref = decl.target
        target_type = self._resolve_type_ref(self.module_envs[sym.module.name], target_tref, alias_stack)

        alias_stack.remove(key)

        if target_type is not None:
            sym.type = target_type
        return target_type

    # --- per decl kind ---

    def _resolve_struct(self, env: ModuleEnv, decl: StructDecl) -> None:
        """Resolve field types for a struct declaration."""
        struct_sym = env.locals.get(decl.name)
        if struct_sym is None:
            return

        struct_ty = StructType(env.name, decl.name)
        struct_sym.type = struct_ty

        fields_info: list[StructFieldInfo] = []

        for field in decl.fields:
            assert isinstance(field, FieldDecl)
            ftype = self._resolve_type_ref(env, field.type)
            if ftype is None:
                self.unavailable_layouts.add((env.name, decl.name))
                continue
            fields_info.append(StructFieldInfo(name=field.name, type=ftype))

        key = (env.name, decl.name)
        self.struct_infos[key] = StructInfo(struct_type=struct_ty, fields=fields_info)

    def _resolve_enum(self, env: ModuleEnv, decl: EnumDecl) -> None:
        """Resolve variant payload types for an enum declaration."""
        enum_sym = env.locals.get(decl.name)
        if enum_sym is None:
            return

        enum_ty = EnumType(env.name, decl.name)
        enum_sym.type = enum_ty

        variant_infos: dict[str, EnumVariantInfo] = {}

        for variant in decl.variants:
            assert isinstance(variant, EnumVariant)
            field_types: list[Type] = []
            for field in variant.fields:
                assert isinstance(field, FieldDecl)
                ftype = self._resolve_type_ref(env, field.type)
                if ftype is None:
                    self.unavailable_layouts.add((env.name, decl.name))
                    continue
                field_types.append(ftype)
            variant_infos[variant.name] = EnumVariantInfo(
                name=variant.name, field_types=field_types
            )

        key = (env.name, decl.name)
        self.enum_infos[key] = EnumInfo(enum_type=enum_ty, variants=variant_infos)

        # Also annotate enum-variant symbols with their (tuple) payload type
        for variant in decl.variants:
            sym = env.locals.get(variant.name)
            if sym is not None and sym.kind == SymbolKind.ENUM_VARIANT:
                info = variant_infos[variant.name]
                # Represent variant as a function-like type: (payload...) -> EnumType
                sym.type = FuncType(tuple(info.field_types), enum_ty)

    def _resolve_func(self, env: ModuleEnv, decl: FuncDecl) -> None:
        """Resolve parameter and return types for a function declaration."""
        func_sym = env.locals.get(decl.name)
        if func_sym is None:
            return

        param_types: list[Type] = []
        ok = True

        for param in decl.params:
            ptype = self._resolve_type_ref(env, param.type)
            if ptype is None:
                ok = False
                continue
            param_types.append(ptype)

        result_type = self._resolve_type_ref(env, decl.return_type)
        if result_type is None:
            ok = False

        if not ok:
            self.failed_functions.add((env.name, decl.name))
            return

        ft = FuncType(tuple(param_types), result_type)
        func_sym.type = ft

        key = (env.name, decl.name)
        self.func_types[key] = ft

    def _resolve_type_alias(self, env: ModuleEnv, decl: TypeAliasDecl) -> None:
        """Resolve the target type for a type alias."""
        alias_sym = env.locals.get(decl.name)
        if alias_sym is None:
            return

        self._resolve_type_alias_symbol(env, alias_sym, alias_stack=None)

    def _resolve_let(self, env: ModuleEnv, decl: LetDecl) -> None:
        """Resolve or infer the type for a module-level 'let' binding."""
        let_sym = env.locals.get(decl.name)
        key = (env.name, decl.name)
        if let_sym is None or key in self.let_types:
            return

        # Resolve type annotation if present
        if decl.type is not None:
            let_type = self._resolve_type_ref(env, decl.type)
            if let_type is None:
                return
        else:
            # Infer type from initializer for simple literals
            let_type = self._infer_literal_type(env, decl.value)
            if let_type is None:
                self._emit(
                    diag_from_node(
                        kind="error",
                        message=f"[SIG-0030] cannot infer type for let '{decl.name}' - type annotation required for non-literal initializers",
                        module_name=env.name,
                        filename=env.module.filename,
                        node=decl
                    )
                )
                return

        let_sym.node = decl
        let_sym.type = let_type
        self.let_types[key] = let_type

    def _infer_literal_type(self, env: ModuleEnv, expr : Expr) -> Type | None:
        """Infer type from simple literal expressions and struct/enum construction."""
        if isinstance(expr, IntLiteral):
            return get_builtin_type("int")
        elif isinstance(expr, BoolLiteral):
            return get_builtin_type("bool")
        elif isinstance(expr, ByteLiteral):
            return get_builtin_type("byte")
        elif isinstance(expr, StringLiteral):
            return get_builtin_type("string")
        elif isinstance(expr, NullLiteral):
            # Cannot infer type from null - need annotation
            return None
        elif isinstance(expr, VarRef):
            sym_result = resolve_symbol(self.module_envs, env.name, expr.name, module_path=expr.module_path)
            sym = sym_result.symbol
            if sym is not None and self._symbol_is_zero_arg_enum_variant(sym):
                return self._enum_type_for_variant_symbol(sym)
            return None
        elif isinstance(expr, CallExpr) and isinstance(expr.callee, VarRef):
            # Struct or enum variant construction: Point(1, 2) or Color.Red
            name = expr.callee.name
            sym_result = resolve_symbol(self.module_envs, env.name, name, module_path=expr.callee.module_path)
            sym = sym_result.symbol
            if sym is None:
                return None

            if sym.kind is SymbolKind.STRUCT:
                return StructType(sym.module.name, sym.name)

            if sym.kind is SymbolKind.TYPE_ALIAS and isinstance(sym.type, StructType):
                return sym.type

            if sym.kind is SymbolKind.ENUM_VARIANT:
                for decl in sym.module.decls:
                    if isinstance(decl, EnumDecl):
                        for variant in decl.variants:
                            if variant.name == name:
                                return EnumType(sym.module.name, decl.name)
                return None

            return None
        else:
            # Non-literal expressions need type annotation
            return None

    def _symbol_is_zero_arg_enum_variant(self, sym: Symbol) -> bool:
        """Return whether a symbol names a zero-argument enum variant."""
        return (
            sym.kind is SymbolKind.ENUM_VARIANT
            and isinstance(sym.node, EnumVariant)
            and len(sym.node.fields) == 0
        )

    def _enum_type_for_variant_symbol(self, sym: Symbol) -> EnumType | None:
        """Return the owning enum type for an enum variant symbol."""
        for decl in sym.module.decls:
            if isinstance(decl, EnumDecl):
                for variant in decl.variants:
                    if variant is sym.node:
                        return EnumType(sym.module.name, decl.name)
        return None

    def _detect_value_type_cycles(self) -> None:
        """Find strongly connected layouts, then invalidate their by-value consumers."""
        # Insertion order is the diagnostic tie-breaker, independent of imports and hash seeds.
        graph: dict[SymbolKey, list[SymbolKey]] = {}
        for module in sorted(self.module_envs):
            env = self.module_envs[module]
            for decl in env.module.decls:
                if not isinstance(decl, (StructDecl, EnumDecl)):
                    continue
                symbol = env.locals.get(decl.name)
                if symbol is None or symbol.node is not decl:
                    continue
                key = (module, decl.name)
                if isinstance(decl, StructDecl):
                    types = [field.type for field in self.struct_infos[key].fields]
                else:
                    types = [ty for variant in self.enum_infos[key].variants.values() for ty in variant.field_types]
                graph[key] = [dep for ty in types if (dep := layout_key(ty)) is not None]

        users = {key: [] for key in graph}
        for key, deps in graph.items():
            for dep in deps:
                if dep in users:
                    users[dep].append(key)
                else:
                    self.unavailable_layouts.add(key)

        # Kosaraju's two passes, with explicit stacks for long chains of legal layouts.
        finished = []
        seen = set()
        for start in graph:
            if start in seen:
                continue
            seen.add(start)
            stack = [(start, iter(users[start]))]
            while stack:
                node, edges = stack[-1]
                child = next(edges, None)
                if child is None:
                    finished.append(node)
                    stack.pop()
                elif child not in seen:
                    seen.add(child)
                    stack.append((child, iter(users[child])))

        components = {}
        cyclic = set()
        for root in reversed(finished):
            if root in components:
                continue
            # Dependencies outside this component were already classified.
            members = [root]
            components[root] = root
            unavailable = False
            for node in members:
                if node in self.unavailable_layouts:
                    unavailable = True
                for dep in graph[node]:
                    if dep not in components and dep in graph:
                        components[dep] = root
                        members.append(dep)
                    elif dep in self.unavailable_layouts:
                        unavailable = True
            if len(members) > 1 or root in graph[root]:
                cyclic.add(root)
                unavailable = True
            if unavailable:
                self.unavailable_layouts.update(members)

        for anchor in graph:
            component = components[anchor]
            if component not in cyclic:
                continue
            cyclic.remove(component)
            path = _cycle_path(anchor, component, components, users)
            description = " -> ".join(f"{module}::{name}" for module, name in path)
            module, name = anchor
            env = self.module_envs[module]
            self._emit(diag_from_node(
                kind="error",
                message=f"[SIG-0040] Value-type cycle detected: {description}. Consider using pointers to break the cycle.",
                module_name=module, filename=env.module.filename, node=env.locals[name].node,
            ))

        for key, signature in self.func_types.items():
            if any(layout_key(ty) in self.unavailable_layouts for ty in (*signature.params, signature.result)):
                self.failed_functions.add(key)


def layout_key(ty: Type) -> SymbolKey | None:
    """Identify the nominal layout needed to store a value.

    Args:
        ty: Resolved field, parameter or result type.

    Returns:
        The inline layout key, or None for pointers and primitive values.
    """
    while isinstance(ty, NullableType):
        ty = ty.inner
    if isinstance(ty, (StructType, EnumType)):
        return ty.module, ty.name
    return None


def _cycle_path(anchor: SymbolKey, component: SymbolKey, components: dict[SymbolKey, SymbolKey],
                users: dict[SymbolKey, list[SymbolKey]]) -> list[SymbolKey]:
    """Find a shortest real cycle through the reporting declaration.

    Args:
        anchor: Earliest declaration of the cyclic component.
        component: Component identifier.
        components: Component identifiers for all declarations.
        users: Reverse edges in declaration order.

    Returns:
        A closed sequence of by-value dependencies.
    """
    queue = [anchor]
    successor = {}
    for node in queue:
        for parent in users[node]:
            if components[parent] != component or parent in successor:
                continue
            successor[parent] = node
            if parent == anchor:
                path = [anchor, node]
                while path[-1] != anchor:
                    path.append(successor[path[-1]])
                return path
            queue.append(parent)
    raise AssertionError("cyclic component has no path back to its anchor")
