# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Deterministic cleanup programs shared by the level-owned compiler gates."""

from dataclasses import dataclass
from itertools import product


@dataclass(frozen=True)
class CleanupCase:
    """One named function and its independent result or marked diagnostic."""

    name: str
    source: str
    error: str = ""
    depth: int = 0


def _case(name: str, body: str, error: str = "", helpers: str = "", depth: int = 0) -> CleanupCase:
    """Give each runnable control a unique entry point within its batch."""
    return CleanupCase(name, helpers + f"func {name}() -> int {{\n{body}\n}}\n", error, depth)


def _with(form: str, body: str, cleanup: str) -> str:
    """Wrap a body in a cleanup that runs on every exit."""
    if form == "inline":
        return f"with (let g = 0 => {cleanup}) {{ {body} }}"
    return f"with (let g = 0) {{ {body} }} cleanup {{ {cleanup}; }}"


def _loops(direct: bool):
    """Route a cleanup continue through an inner step to an outer step or exit."""
    bodies = ["braced", "direct"] if direct else ["braced"]
    for style, form, jump in product(bodies, ("inline", "block"), ("break", "continue")):
        name = f"route_{style}_{form}_{jump}"
        inner = _with(form, "seen = seen * 10 + 2;", "continue")
        if style == "braced":
            inner = "{ " + inner + " }"
        expected = "12" if jump == "break" else "120 + sizeof(int)"
        yield _case(name, f"""    let p = new int(0);
    drop p;
    seen = 1;
    for (let i = 0; i < 1; seen = seen * 10 + sizeof(*p)) {{
        i = 1;
        if (i == 1) for (; true; {jump}) {inner}
        break;
    }}
    return seen - ({expected});""")
    for jump, value in product(("break", "continue"), ("sizeof(*p)", "*p", "true")):
        label = {"sizeof(*p)": "query", "*p": "read", "true": "type"}[value]
        error = ""
        if value == "true":
            error, value = "TYP-0311", "@true"
        elif jump == "continue" and value == "*p":
            error, value = "TYP-0150", "*@p"
        expected = "sizeof(int)" if jump == "continue" else "0"
        assignment = f"seen = {value}"
        if direct and label == "type":
            assignment = "@seen = true"
        yield _case(f"update_{jump}_{label}", f"""    let p = new int(1);
    drop p;
    seen = 0;
    for (let i = 0; i < 1; {assignment}) {{
        i = 1;
        with (let g = 0 => {jump}) {{ continue; }}
    }}
    return seen - {expected};""", error)


def _bindings(arrays: bool):
    """Distinguish availability of storage from liveness of a value."""
    for state, use in product(("skipped", "dropped", "revived"), ("query", "store", "read")):
        name = f"binding_{state}_{use}"
        error = ""
        action = {"query": "seen = sizeof(*p)", "store": "p = new int(9)", "read": "seen = *p"}[use]
        expected = "sizeof(int)" if use == "query" else "5"
        if state == "skipped":
            if use != "query":
                error = "TYP-0156"
                action = action.replace("p", "@p")
            helper = f"""func try_{name}(v: int*?) -> int? {{
    with (let g = 0 => {action}, let p = v? => null) {{}}
    return 0;
}}
"""
            yield _case(name, f"""    seen = 0;
    if (try_{name}(null) != null) return 1;
    return seen - {expected};""", error, helper)
            continue
        revive = "p = new int(5);" if state == "revived" else ""
        if state == "dropped" and use == "read":
            action, error = "seen = *@p", "TYP-0150"
        if use == "store":
            if revive:
                # Perform the second store with the same pointer without losing ownership.
                action = "p = p"
            expected = "5" if revive else "9"
        after = "seen = *p; drop p;" if use == "store" else ("drop p;" if revive else "")
        yield _case(name, f"""    let p = new int(0);
    drop p;
    {revive}
    with (let g = 0 => {action}) {{}}
    {after}
    return seen - {expected};""", error)
    yield _case("binding_sibling", """    let p = new int(0);
    drop p;
    return sizeof(*p) + *@p;""", "TYP-0150")
    yield _case("binding_block_slot", """    seen = 0;
    if (skipped_block(null) != null) return 1;
    return seen - 1;""", helpers="""func skipped_block(gate: int?) -> int? {
    with (let n = gate?, let slot: int? = 1) {} cleanup { if (slot == null) seen = 1; }
    return 0;
}
""")
    yield _case("binding_before_store", """    return 0;""", "TYP-0150", """func pending_store(v: int*?) -> int? {
    let p = new int(0);
    drop p;
    with (let g = 0 => seen = *@p) { p = v?; }
    drop p;
    return 0;
}
""")
    yield _case("binding_after_store", """    let p = new int(7);
    if ((completed_store(p) as int) != 7) return 1;
    return 0;""", helpers="""func completed_store(v: int*?) -> int? {
    let p = new int(0);
    drop p;
    p = v?;
    with (let g = 0 => seen = *p) {}
    drop p;
    return seen;
}
""")
    if arrays:
        yield _case("binding_array", """    let p = new int[3]();
    drop p;
    return len(*p) + sizeof(len(*p)) - 3 - sizeof(int);""")
        for label, ty, operand in (("string", "string", "*@p"), ("slice", "int[2]", "slice(*@p)")):
            yield _case("binding_" + label, f"""    let p = new {ty}();
    drop p;
    return len({operand});""", "TYP-0150")
        for intrinsic in ("len", "sizeof"):
            yield _case("binding_shadow_" + intrinsic, f"""    let p = new int(0);
    let {intrinsic} = identity;
    drop p;
    return {intrinsic}(*@p);""", "TYP-0150")


def _prefixes():
    """Observe the binding selected after failure and after a completed return."""
    for kind, present, shadow in product(("tag", "niche"), (False, True), (False, True)):
        name = f"prefix_{kind}_{int(present)}_{int(shadow)}"
        ty = "int" if kind == "tag" else "int*"
        declaration = "let value: int? = null" if shadow else "let other: int? = null"
        helper = f"""func try_{name}(v: {ty}?) -> {ty}? {{
    let value = 3;
    with (let record = 0 => seen = seen * 10 + value) {{
        with (let first = 0 => value = 7, let second = 0 => seen = 1,
              return v? => {declaration}) {{}}
    }}
}}
"""
        arg = "null"
        setup = finish = ""
        if present:
            arg = "8"
            if kind == "niche":
                setup, arg, finish = "let p = new int(8);", "p", "drop p;"
        expected = 13 if shadow and present else 17
        yield _case(name, f"""    seen = 0;
    {setup}
    let result = try_{name}({arg});
    {finish}
    if (result {'==' if present else '!='} null) return 1;
    return seen - {expected};""", helpers=helper)


def _replacements(known_conditions: bool):
    """Cover both outcomes of a conditional replacement and unconditional transfers."""
    for form, pending, condition in product(("inline", "block"), ("return", "break", "continue"),
                                            ("always", "absent", "present")):
        name = f"replace_{form}_{pending}_{condition}"
        transfer = 'return "old" + " value";' if pending == "return" else pending + ";"
        # Inline simple statements express a conditional transfer through propagation.
        action = 'return "new" + " value"' if condition == "always" else "seen = gate?"
        wrapped = _with(form, transfer, action)
        helper = f"""func try_{name}(gate: int?) -> string? {{
    for (let i = 0; i < 1; seen = seen + 1) {{
        i = 1;
        {wrapped}
    }}
    return "loop";
}}
"""
        expected = "old value" if pending == "return" else "loop"
        if condition == "always":
            expected = "new value"
        check = "result != null" if condition == "absent" else f'result == null || (result as string) != "{expected}"'
        count = (6 if pending == "continue" else 5) if condition == "present" else 0
        yield _case(name, f"""    seen = 0;
    let result = try_{name}({'5' if condition == 'present' else 'null'});
    if ({check}) return 1;
    return seen - {count};""", helpers=helper)
    yield _case("replace_dynamic", """    if (dynamic_exit(true) != 2) return 1;
    return dynamic_exit(false) - 1;""", helpers="""func dynamic_exit(b: bool) -> int {
    with (let g = 0) { return 1; } cleanup { if (b) return 2; }
}
""")
    if known_conditions:
        yield _case("replace_known", """    with (let g = 0) { return mark(0); } cleanup { if (true) return mark(1); }""",
                    depth=1)


def _depths():
    """Use a decreasing counter to check the exact order of all pending operands."""
    for depth, form in product((3, 6, 9, 12), ("inline", "block")):
        body = "return mark(0);"
        for index in range(depth, 0, -1):
            body = _with(form, body, f"return mark({index})").replace("let g =", f"let g{index} =", 1)
        yield _case(f"depth_{form}_{depth}", "    " + body, depth=depth)


def cleanup_cases(*, l1: bool) -> list[CleanupCase]:
    """Build the common matrix with only the selected level's language extensions.

    Args:
        l1: Include direct loop bodies, array lengths and resolved callables.

    Returns:
        Stable, uniquely named cases in execution order.
    """
    return [*_loops(l1), *_bindings(l1), *_prefixes(), *_replacements(l1), *_depths()]


def program(cases: list[CleanupCase]) -> str:
    """Batch positive functions with distinct failing exit codes or isolate one error.

    Args:
        cases: Selected controls or one source with an @ diagnostic site.

    Returns:
        Complete source, retaining any diagnostic marker until the file is written.
    """
    parts = ["""module matrix;
let seen = 0;
let remaining = 0;
let failed = false;
func identity(i: int) -> int { return i; }
func mark(i: int) -> int {
    if (i == 0) { if (remaining >= 0) failed = true; remaining = -remaining; }
    else { if (i != remaining) failed = true; remaining = remaining - 1; }
    return i;
}
"""]
    parts.extend(case.source for case in cases)
    parts.append("func main() -> int {")
    for index, case in enumerate(cases, 1):
        if case.depth:
            parts.append(f"    remaining = -{case.depth};")
            check = f"{case.name}() != 1 || failed || remaining != 0"
        else:
            check = f"{case.name}() != 0"
        parts.append(f"    if ({check}) return {index};")
    parts.append("    return 0;\n}\n")
    return "\n".join(parts)
