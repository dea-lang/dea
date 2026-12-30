#!/usr/bin/env python3
#
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz
#

"""Native regressions for row selection, ownership and contextual dependencies."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import tempfile

from l1c_toplet_test import (
    TopletFailure,
    run_check_error,
    run_gen,
    run_trace_ok,
)


def callback_source(kind: str, reverse: bool, rank: int) -> str:
    """Build a recursive callback through a row descriptor and enclosing arrays.

    Args:
        kind: Struct or enum storage for the callback.
        reverse: Place the nominal declaration before its callable alias.
        rank: Number of fixed array dimensions outside the descriptor.

    Returns:
        A complete module with a callable field or payload exercised at runtime.
    """
    parameter = "Node[1][]" + "[1]" * rank
    nominal = "struct Node { visit: Visit; }" if kind == "struct" else "enum Node { Item(visit: Visit); }"
    alias = f"type Visit = func({parameter}) -> int;"
    declarations = [alias, nominal]
    if reverse:
        declarations.reverse()
    value = "Node(count)" if kind == "struct" else "Item(count)"
    argument = "rows"
    for _ in range(rank):
        argument = f"[{argument}]"
    call = "return n.visit(argument) - 1;" if kind == "struct" else """
        match (n) { Item(visit) => { return visit(argument) - 1; } }
    """
    return f"""
        module main;
        {' '.join(declarations)}
        func count(items: {parameter}) -> int {{ return len(items); }}
        func main() -> int {{
            let n = {value};
            let rows: Node[1][1] = [[n]];
            let argument: {parameter} = {argument};
            {call}
        }}
    """


def test_callback_composition(root: Path) -> None:
    """Check twelve constructor combinations with deterministic C and execution.

    Args:
        root: Private artifact directory.

    Raises:
        TopletFailure: A declaration, layout or callback execution is invalid.
    """
    names = []
    for kind in ("struct", "enum"):
        for reverse in (False, True):
            for rank in range(3):
                name = f"callback_{kind}_{int(reverse)}_{rank}"
                names.append(name)
                source = callback_source(kind, reverse, rank)
                generated = run_gen(name, source, root)
                if generated != run_gen(name, source, root):
                    raise TopletFailure(f"{name} generation changed between visits")
                run_trace_ok(name, 0, source, root)
    if len(set(names)) != 12:
        raise TopletFailure("incomplete callback composition matrix")
    run_trace_ok("const_matrix", 0, """
        module main;
        struct Box { data: int[1][1]; }
        const rows: int[1][1] = [[7]];
        const box: Box = Box([[9]]);
        func main() -> int {
            let copy = rows[0];
            let rows: int[1][1] = [[3]];
            rows[0][0] = 4;
            if (rows[0][0] != 4 || copy[0] != 7 || box.data[0][0] != 9) return 1;
            return 0;
        }
    """, root)
    run_trace_ok("callback_optional_rows", 0, """
        module main;
        type Row = Node?[2];
        type Rows = Row[][1];
        type Visit = func(Rows) -> int;
        struct Node { visit: Visit; next: Node[1]*?; }
        func count(items: Rows) -> int { return len(items[0][0]); }
        func main() -> int {
            let n = Node(count, null);
            let matrix: Node?[1][2] = [[n, null]];
            return n.visit([matrix]) - 2;
        }
    """, root)
    for i, ty in enumerate(("Node", "Node[1]", "Node[1]?", "Node?[1]")):
        for kind in ("struct", "enum"):
            declaration = f"struct Node {{ children: {ty}; }}" if kind == "struct" else (
                f"enum Node {{ Item(children: {ty}); }}"
            )
            run_check_error(f"cycle_{kind}_{i}", "SIG-0040", f"""
                module main;
                {declaration}
                func main() -> int {{ return 0; }}
            """, root)


def prefix_source(managed: bool, indirect: bool, returning: bool) -> str:
    """Build the same cleanup syntax with two selected callable interpretations.

    Args:
        managed: Use a row containing an owned heap string.
        indirect: Resolve the short prefix to an outer local callable.
        returning: Exit directly from the final header operand.

    Returns:
        A complete module exercising both cleanup prefixes.
    """
    ty = "string[1]" if managed else "int"
    value = '["row" + " value"]' if managed else "7"
    target = "target" if indirect else "sink"
    binding = f"let sink: func({ty}...) -> void = target;" if indirect else ""
    exit_operand = "return gate?" if returning else "gate?"
    return f"""
        module main;
        let seen = 0;
        func {target}(xs: {ty}...) {{ seen = len(xs); }}
        func other(x: {ty}, y: {ty}) {{ seen = 5; }}
        func run(gate: int?) -> int? {{
            let a: {ty} = {value};
            {binding}
            with (let g = 1 => sink(a, a), {exit_operand} => let sink = other) {{}}
            return 0;
        }}
        func main() -> int {{
            if (run(null) != null || seen != 2) return 1;
            if (run(1) == null || seen != 5) return 2;
            return 0;
        }}
    """


def test_contextual_packs(root: Path) -> None:
    """Check selected prefixes, two pack widths and excluded runtime uses.

    Args:
        root: Private artifact directory.

    Raises:
        TopletFailure: A selected call lacks its pack or an excluded call emits one.
    """
    names = []
    for managed in (False, True):
        for indirect in (False, True):
            for returning in (False, True):
                name = f"prefix_{int(managed)}_{int(indirect)}_{int(returning)}"
                names.append(name)
                source = prefix_source(managed, indirect, returning)
                generated = run_gen(name, source, root)
                warning = (root / f"{name}.stderr.log").read_text(encoding="utf-8")
                code = "TYP-0021" if indirect else "TYP-0025"
                if f"[{code}]" not in warning:
                    raise TopletFailure(f"{name} missing expected shadowing warning {code}")
                spelling = "__deaA2_A1_c" if managed else "__deaA2_i"
                if generated.count("typedef struct " + spelling + " {") != 1:
                    raise TopletFailure(f"{name} must declare exactly one pack")
                run_trace_ok(name, 0, source, root)
    if len(set(names)) != 8:
        raise TopletFailure("incomplete contextual pack matrix")

    source = """
        module main;
        let seen = 0;
        func sink(xs: int...) { seen = len(xs); }
        func other(first: int, xs: int...) { seen = len(xs); }
        func typed(xs: int...) -> int[1] { seen = 99; return [0]; }
        func run(gate: int?) -> int? {
            with (let g = 1 => sink(1, 2, 3), gate? => let sink = other) {}
            return 0;
        }
        func main() -> int {
            if (run(null) != null || seen != 3) return 1;
            if (run(1) == null || seen != 2) return 2;
            let n = len(typed(1, 2, 3, 4, 5));
            let size = sizeof(typed(1, 2, 3, 4, 5, 6));
            if (false) sink(1, 2, 3, 4, 5, 6, 7);
            return seen - 2;
        }
    """
    generated = run_gen("pack_widths", source, root)
    for width in (2, 3):
        if generated.count(f"typedef struct __deaA{width}_i {{") != 1:
            raise TopletFailure(f"missing unique pack of width {width}")
    for width in (5, 6, 7):
        if f"__deaA{width}_i" in generated:
            raise TopletFailure(f"excluded call requested a pack of width {width}")
    run_trace_ok("pack_widths", 0, source, root)

def test_combined_startup(root: Path) -> None:
    """Compose recursive layouts, two pack sizes, row projection and startup ownership.

    Args:
        root: Private artifact directory.
    """
    run_trace_ok("combined_startup", 0, """
        module main;
        let seen = 0;
        let indices = 0;
        type Visit = func(Node[1][][1]) -> int;
        struct Node { visit: Visit; text: string; }
        func read(rows: Node[1][][1]) -> int { return len(rows[0][0][0].text); }
        func index() -> int { indices = indices + 1; return 0; }
        func sink(xs: Node[1]...) {
            seen = seen * 10 + len(xs);
            let selected = xs[0][index()].text;
        }
        func other(x: Node[1], y: Node[1], z: Node[1]) { seen = seen * 10 + 5; }
        func prefix(gate: int?) -> int? {
            let row: Node[1] = [Node(read, "cleanup" + " value")];
            with (let g = 1 => sink(row, row, row), gate? => let sink = other) {}
            return 0;
        }
        func first(xs: Node[1]...) -> string {
            let early = prefix(null);
            let complete = prefix(1);
            let row = xs[0];
            let matrix: Node[1][1] = [row];
            if (row[0].visit([matrix]) != 11) return "bad callback";
            return xs[0][index()].text;
        }
        let saved: string = first([Node(read, "saved" + " value")], [Node(read, "unused" + " value")]);
        let observed: int = verify();
        func verify() -> int {
            if (seen != 35 || indices != 2 || saved != "saved value") return 1;
            return 0;
        }
        func main() -> int { return observed; }
    """, root)


def test_pack_cleanup_exits(root: Path) -> None:
    """Keep packs and acquired named arguments balanced through skipped transfers.

    Args:
        root: Private artifact directory.
    """
    for location in ("body", "update"):
        for jump, expected, calls in (("break", 1, 1), ("continue", 2, 2), ("return 42", 42, 1)):
            body = "return 99;" if location == "body" else "for (; true; return 99) {}"
            cleanup = f"""
                with (let g = 0) {{ i = i + 1; {body} }}
                cleanup {{ let absent = run(null); {jump}; }}
            """
            loop = f"while (i < 2) {{ {cleanup} }}"
            source = prefix_source(True, False, False)
            source = source[:source.index("func main()")] + f"""
                func exits() -> int {{ let i = 0; {loop} return i; }}
                func main() -> int {{
                    if (exits() != {expected} || seen != 2) return 1;
                    return 0;
                }}
            """
            # Every cleanup call writes the same observed count. Check call multiplicity separately.
            source = source.replace("let seen = 0;", "let seen = 0; let calls = 0;")
            source = source.replace("seen = len(xs);", "seen = len(xs); calls = calls + 1;")
            source = source.replace("|| seen != 2", f"|| seen != 2 || calls != {calls}")
            name = f"pack_exit_{location}_{jump.split()[0]}"
            run_trace_ok(name, 0, source, root)
    run_trace_ok("pack_named_order", 0, """
        module main;
        let order = 0;
        func mark(n: int) -> string { order = order * 10 + n; return "heap" + " value"; }
        func pack(gate: int?, xs: string[1]...) -> int? { order = order * 10 + 2; return gate; }
        func consume(first: string, value: int, last: string) -> int {
            order = order * 10 + 4;
            if (first != last) return 99;
            return value;
        }
        func probe(gate: int?) -> int? {
            let rows: string[1][1] = [["row" + " value"]];
            return consume(last: mark(1), value: pack(gate, rows[0], rows[0])?, first: mark(3));
        }
        func main() -> int {
            if (probe(null) != null || order != 12) return 1;
            order = 0;
            if ((probe(1) as int) != 1 || order != 1234) return 2;
            return 0;
        }
    """, root)


def test_returned_row_cleanup(root: Path) -> None:
    """Keep returned row owners independent of source replacement and cleanup exits.

    Args:
        root: Private artifact directory.

    Raises:
        TopletFailure: A returned element changes or a trace records invalid ownership.
    """
    for source, row in (("array", "rows[1]"), ("slice", "slice(rows)[1]")):
        for outcome, before, after, expected in (
            ("preserve", "", "", "old"),
            ("replacement", "", f"return {row};", "new"),
            ("snapshot", f"let snapshot = {row};", "return snapshot;", "old"),
        ):
            run_trace_ok(f"returned_row_{source}_{outcome}", 0, f"""
                module main;
                let cleanups = 0;
                func finish() -> string[2] {{
                    let rows: string[2][2] = [
                        ["other" + " first", "other" + " second"],
                        ["old" + " first", "old" + " second"]
                    ];
                    with (let guard = 0) {{ return {row}; }}
                    cleanup {{
                        {before}
                        rows[1] = ["new" + " first", "new" + " second"];
                        cleanups = cleanups + 1;
                        {after}
                    }}
                }}
                func main() -> int {{
                    let result = finish();
                    if (result[0] != "{expected} first" || result[1] != "{expected} second") return 1;
                    if (cleanups != 1) return 2;
                    return 0;
                }}
            """, root)


def main() -> int:
    """Run native regressions and retain artifacts after a failure.

    Returns:
        Zero on success, one on failure.
    """
    root = Path(tempfile.mkdtemp(prefix="l1_row_dependencies."))
    keep = os.environ.get("KEEP_ARTIFACTS") == "1"
    try:
        test_callback_composition(root)
        test_contextual_packs(root)
        test_combined_startup(root)
        test_pack_cleanup_exits(root)
        test_returned_row_cleanup(root)
        print("row_dependency_composition_test: PASS")
        return 0
    except TopletFailure as error:
        keep = True
        print(f"row_dependency_composition_test: FAIL: {error}\nartifacts={root}")
        return 1
    finally:
        if not keep:
            shutil.rmtree(root)


if __name__ == "__main__":
    raise SystemExit(main())
