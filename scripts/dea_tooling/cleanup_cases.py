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
    strict: bool = False
    impossible: int = 0
    check_only: bool = False


def _case(name: str, body: str, error: str = "", helpers: str = "", *, depth: int = 0,
          strict: bool = False, impossible: int = 0) -> CleanupCase:
    """Give each runnable control a unique entry point within its batch."""
    return CleanupCase(name, helpers + f"func {name}() -> int {{\n{body}\n}}\n", error, depth, strict, impossible)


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
        yield _case("binding_array_trial", """    let p = new int(0);
    drop p;
    let n = 0;
    for (let i = 0; i < 1; n = len(slice(*new int[1]([*@p])))) {
        i = 1;
        with (let g = 0 => continue) {}
    }
    return n;""", "TYP-0150")
        yield _case("binding_shape", """    let p = new int(7);
    let rows = new int[2][1]([*p]);
    let outer = new int[2][1]([[*p]]);
    let result = (*rows)[1][0] + (*outer)[1][0];
    drop outer;
    drop rows;
    drop p;
    return result - 7;""")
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
                    depth=1, strict=True)
        yield _case("return_branches", '''    seen = 0;
    if (known_else() != "new result") return 1;
    if (pair(true) != 1 || pair(false) != 2) return 2;
    if (conditional(true) != 4 || conditional(false) != 3) return 3;
    return seen - 4;''', helpers='''func touch(b: bool) -> bool { seen = seen + 1; return b; }
func known_else() -> string {
    if (false && touch(true)) return "dead"; else return "new" + " result";
}
func pair(b: bool) -> int {
    if (touch(b)) return 1; else return 2;
}
func conditional(b: bool) -> int {
    with (let x = 1) { return 3; } cleanup { if (touch(b)) return 4; }
}
''', strict=True)


def _assignment_routes(l1: bool):
    """Cross pending exits with the cleanup that selects the actual successor."""
    bodies = {"normal": "", "break": "break;", "continue": "continue;", "return": "return 20;"}
    updates = {"read": "count = count + *p", "write": "*p = *p + 1", "query": "count = count + sizeof(*p)"}
    styles = ("braced", "direct") if l1 else ("braced",)
    for form, pending, jump, update, style in product(
            ("inline", "block"), bodies, ("break", "continue"), updates, styles):
        name = f"assign_{form}_{pending}_{jump}_{update}_{style}"
        body = f"i = 1; {bodies[pending]}"
        if form == "inline":
            inner = f"with (let g = 0 => {jump}, let h = 0 => (p) = candidate?) {{ {body} }}"
        else:
            inner = f"with (let g = 0) {{ {body} }} cleanup {{ (p) = candidate?; {jump}; }}"
        if style == "braced":
            inner = "{ " + inner + " }"
        helper = f"""func try_{name}(candidate: int*?) -> int? {{
    let p = new int(0);
    drop p;
    let count = 0;
    with (let record = 0 => seen = seen + 1) {{
        for (let i = 0; i < 1; {updates[update]}) {inner}
    }}
    return count;
}}
"""
        expected = {"read": "7", "write": "0", "query": "sizeof(int)"}[update] if jump == "continue" else "0"
        value = 8 if jump == "continue" and update == "write" else 7
        yield _case(name, f"""    seen = 0;
    let q = new int(7);
    let present = try_{name}(q);
    let after = *q;
    drop q;
    let absent = try_{name}(null);
    if (present == null || (present as int) != {expected} || after != {value}) return 1;
    if (absent != null || seen != 2) return 2;
    return 0;""", helpers=helper)


def _startup_routes():
    """Only two surviving continues can evaluate an unfinished binding in the update."""
    uses = {"read": "later", "sizeof": "sizeof(later)", "slice": "len(slice(*new int[1]([later])))",
            "array": "len(*new int[1]([later]))"}
    jumps = ("continue", "break")
    for form, jump, target, context, use in product(
            ("inline", "block"), jumps, jumps, ("plain", "conditional", "pending"), uses):
        name = f"startup_{form}_{jump}_{target}_{context}_{use}"
        inner = _with(form, "return 3;", jump if form == "inline" else f"if (true) {jump}")
        loop = f"for (; true; {target}) {inner}"
        if context == "conditional":
            loop = f"if (i == 1) {loop}"
        elif context == "pending":
            loop = f"with (let k = 0) {{ return 11; }} cleanup {{ {loop} }}"
        unsafe = jump == target == "continue" and use in ("read", "slice")
        expr = uses[use].replace("later", "@later") if unsafe else uses[use]
        source = f"""module matrix;
let saved: int = init();
let later: int = defer_read();
func defer_read() -> int {{ return 7; }}
func init() -> int {{
    let n = 0;
    for (let i = 0; i < 1; n = {expr}) {{
        i = 1;
        {loop}
        break;
    }}
    return n;
}}
"""
        yield CleanupCase(name, source, "TYP-0055" if unsafe else "", check_only=True)


def _projected_store():
    """Observe selection, RHS and outer cleanup in order on all propagation paths."""
    return _case("projected_store", '''    let q = new string("old" + " value");
    with (let g = 0 => drop q) {
        seen = 0;
        if (project(null, "lost") != null || seen != 13 || *q != "old value") return 1;
        seen = 0;
        if (project(q, null) != null || seen != 123 || *q != "old value") return 2;
        seen = 0;
        if (project(q, "new" + " value") == null || seen != 123 || *q != "new value") return 3;
    }
    return 0;''', helpers='''func select_slot(p: string*?) -> string*? { seen = seen * 10 + 1; return p; }
func supply(v: string?) -> string? { seen = seen * 10 + 2; return v; }
func project(p: string*?, v: string?) -> int? {
    with (let g = 0 => seen = seen * 10 + 3) {
        with (let h = 0 => *(select_slot(p)?) = supply(v)?) {}
    }
    return 0;
}
''')


def _case_updates():
    """Swap the feasible jump and check the same edge with three different consumers."""
    for jump, dead in (("break", "continue"), ("continue", "break")):
        live = jump == "continue"
        dispatch = f"case (x) {{ 256 => {{ {dead}; }} _ => {{ {jump}; }} }}"
        for use, update, error in (("slice", "@shared[0] = view", "TYP-0818"),
                                   ("read", "n = *@p", "TYP-0150"),
                                   ("startup", "n = @later", "TYP-0055")):
            if not live:
                update = update.replace("@", "")
            prefix = {"slice": "func check(shared: int[][]) { let a: int[1] = [1]; let view: int[] = a;",
                      "read": "func check() { let n = 0; let p = new int(0); drop p;",
                      "startup": "let saved: int = init(); let later: int = defer_read();\n"
                                 "func defer_read() -> int { return 7; }\nfunc init() -> int { let n = 0;"}[use]
            result = "return n;" if use == "startup" else "return;"
            source = f"""module matrix;
{prefix}
    for (let i = 0; i < 1; {update}) {{
        i = 1;
        with (let x: byte = 0) {{ {result} }} cleanup {{ {dispatch} }}
    }}
    {result}
}}
"""
            yield CleanupCase(f"dispatch_{jump}_{use}", source, error if live else "", check_only=True)


def _dispatch():
    """Exercise filtered comparisons, an unmatched input and owned replacement paths."""
    yield _case("dispatch", '''    seen = 0;
    if (dispatch_value(0) != "new value" || dispatch_value(1) != "old value") return 1;
    if (dispatch_value(2) != "old value") return 2;
    return seen - 4;''', impossible=2, helpers='''const OUTSIDE: int = 256;
func selector(value: byte) -> byte { seen = seen + 1; return value; }
func dispatch_value(x: byte) -> string {
    with (let g = 0) { return "old" + " value"; } cleanup {
        case (selector(x)) {
            OUTSIDE => { return "dead"; }
            0 => { return "new" + " value"; }
            1 => { seen = seen + 1; }
            257 => { return "dead"; }
        }
    }
}
''')
    yield _case("prefix_boolean_query", """    seen = 0;
    if (prefix_query(null) != null || seen != sizeof(int)) return 1;
    seen = 0;
    if (prefix_query(true) == null || seen != sizeof(int) + 1) return 2;
    return 0;""", helpers="""const NEVER: bool = false;
func touch_prefix() -> bool { seen = seen + 1; return true; }
func prefix_query(gate: bool?) -> int? {
    with (let a = 0 => seen = seen + sizeof(len(*new int[1]([sizeof(NEVER && gate?)]))),
          let b = 0 => NEVER && touch_prefix(),
          gate? => let NEVER = true) {}
    return 0;
}
""")
    yield _case("dispatch_match", '''    if (match_exit(Hit("new" + " value")) != "new value") return 1;
    if (match_exit(Miss()) != "miss") return 2;
    return 0;''', helpers='''enum Choice { Hit(value: string); Miss; }
func match_exit(choice: Choice) -> string {
    with (let g = 0) { return "old" + " value"; } cleanup {
        match (choice) { Hit(s) => { return s; } Miss => { return "miss"; } _ => {} }
    }
}
''', strict=True)
    yield _case("dispatch_loop", """    let p = new int(0);
    drop p;
    for (let i = 0; i < 1; seen = *p) {
        with (let x: byte = 0) { continue; } cleanup {
            case (x) { 256 => { continue; } _ => { break; } }
        }
    }
    return 0;""", impossible=1)


def _depths(l1: bool):
    """Use a decreasing counter to check the exact order of all pending operands."""
    forms = ("inline", "block", "case") if l1 else ("inline", "block")
    for depth, form in product((3, 6, 9, 12), forms):
        body = "return mark(0);"
        for index in range(depth, 0, -1):
            replacement = f"return mark({index})"
            if form == "case":
                body = (f"with (let x{index}: byte = 0) {{ {body} }} cleanup {{ "
                        f"case (x{index}) {{ 256 => {{ return 42; }} _ => {{ {replacement}; }} }} }}")
            else:
                body = _with(form, body, replacement).replace("let g =", f"let g{index} =", 1)
        yield _case(f"depth_{form}_{depth}", "    " + body, depth=depth, impossible=depth if form == "case" else 0)


def _loop_exits():
    """Distinguish a dropped state at the head from a dropped state at the exit."""
    for loop, form, pending, jump, test in product(
            ("while", "for"), ("inline", "block"), ("break", "continue"),
            ("break", "continue"), ("true", "dynamic")):
        name = f"exit_{loop}_{form}_{pending}_{jump}_{test}"
        cond = "true" if test == "true" else "i < 2"
        head = f"while ({cond})" if loop == "while" else f"for (; {cond}; steps = steps + 1)"
        transfer = _with(form, pending + ";", jump)
        reject = test == "dynamic" or jump == "break"
        marker = "@" if reject else ""
        yield _case(name, f"""    let p: int*? = null;
    let i = 0;
    let steps = 0;
    {head} {{
        i = i + 1;
        (p) = new int(7);
        if (i < 2) {{
            drop p;
            {transfer}
        }}
        break;
    }}
    {marker}drop p;
    if (i != 2 || steps != {int(loop == 'for')}) return 1;
    return 0;""", "TYP-0062" if reject else "")
    yield _case("exit_live", """    let p = new int(7);
    for (;;) { with (let g = 0 => break) { continue; } }
    drop p;
    return 0;""")
    yield _case("exit_early_read", """    let p = new int(0);
    let i = 0;
    while (true) {
        i = i + *@p;
        p = new int(1);
        if (i > 0) break;
        drop p;
        with (let g = 0 => continue) { break; }
    }
    return 0;""", "TYP-0150")


def _boolean_routes():
    """Check observable prefix effects before cleanup replaces a return."""
    gates = (("event_bool() && false", False, "1"), ("event_bool() || true", True, "1"),
             ("!(false == true)", True, ""), ("!(false != true)", False, ""))
    for index, op, jump, form in product(range(len(gates)), ("and", "or"), ("break", "continue"), ("inline", "block")):
        name = f"proof_{index}_{op}_{jump}_{form}"
        gate, value, prefix = gates[index]
        propagates = value == (op == "and")
        assign = f"flag = ({gate}) {'&&' if op == 'and' else '||'} absent_bool()?"
        if form == "inline":
            inner = f"with (let g = 0 => {jump}, let z = 1 => {assign}) {{ return 3; }}"
        else:
            inner = f"with (let g = 0) {{ return 3; }} cleanup {{ {assign}; {jump}; }}"
        helper = f"""func try_{name}() -> int? {{
    let flag = false;
    let count = 0;
    with (let h = 0 => event(2)) {{
        for (let i = 0; i < 1; count = count + 1) {{ i = 1; {inner} }}
    }}
    return count;
}}
"""
        wrong = "result != null" if propagates else f"result == null || (result as int) != {int(jump == 'continue')}"
        yield _case(name, f"""    seen = 0;
    let result = try_{name}();
    if ({wrong}) return 1;
    return seen - {prefix}{'8' if propagates else ''}2;""", helpers=helper)


def _query_routes():
    """Check both shape interpretations under each evaluation and reachability rule."""
    for shape, build, use, route, leaf in product(
            ("outer", "row"), ("ctor", "heap"), ("size", "fixed", "view"),
            ("normal", "continue", "break"), ("live", "dropped")):
        name = f"query_{shape}_{build}_{use}_{route}_{leaf}"
        reached = route != "break"
        evaluated = use == "view" and reached
        reject = leaf == "dropped" and evaluated
        item = ("*@p" if reject else "*p") if leaf == "dropped" else "event(1)"
        arg = f"[[{item}]]" if shape == "outer" else f"[{item}]"
        array = f"int[2][1]({arg})"
        helper = ""
        if build == "heap":
            if leaf == "dropped":
                array = "*new " + array
            else:
                helper = f"""func make_{name}() -> int[2][1] {{
    with (let ptr = new {array} => drop ptr) {{ return *ptr; }}
}}
"""
                array = f"make_{name}()"
        query = {"size": f"sizeof({array})", "fixed": f"len({array})", "view": f"len(slice({array}))"}[use]
        statement = f"n = {query}"
        if route == "normal":
            action = _with("block", "", statement)
        else:
            action = f"for (let i = 0; i < 1; {statement}) {{ i = 1; {_with('inline', '', route)} }}"
        expect = ("sizeof(int[2][1])" if use == "size" else "2") if reached else "0"
        yield _case(name, f"""    seen = 0;
    let n = 0;
    let p = new int(7);
    drop p;
    {action}
    if (n != {expect}) return 1;
    return seen - {int(evaluated)};""", "TYP-0150" if reject else "", helper)


def _branch_routes():
    """Compare cleanup event traces with a table of surviving destinations."""
    bodies = {"return": "return text_event(1);", "continue": "continue;", "break": "break;",
              "store": "s = text_event(1);", "try": "s = opt?;"}
    actions = {"break": "break;", "continue": "continue;", "return": "return text_event(3);",
               "resume": "s = text_event(4);"}
    tails = {"break": "8", "continue": "68", "return": "3"}
    resumed = {"return": "", "break": "8", "continue": "68", "store": "68", "try": "68"}
    for kind, body, action in product(("if", "case", "match", "gate"), bodies, actions):
        name = f"branch_{kind}_{body}_{action}"
        statement = f"if (true || event_bool()) {{ s = text_event(2); {actions[action]} }} else return text_event(9);"
        ty, high = ("byte", 256) if action in ("break", "continue") else ("int", 4294967296)
        dispatch = {
            "if": statement,
            "case": f"case (x) {{ {high} => {{ return text_event(9); }} _ => {{ {statement} }} }}",
            "match": f"match (Got(text_event(5))) {{ Got(v) => {{ {statement} }} Empty => return text_event(9); }}",
            "gate": f"if (event_bool() && false && event_bool()) return text_event(9); else {{ {statement} }}",
        }[kind]
        helper = f"""func try_{name}(opt: string?) -> string? {{
    let s = "a" + "b";
    for (let i = 0; i < 1; s = text_event(6)) {{
        i = 1;
        with (let x: {ty} = 0) {{ {bodies[body]} }} cleanup {{ {dispatch} }}
    }}
    return text_event(8);
}}
"""
        prefix = ("1" if body in ("store", "return") else "") + {"gate": "1", "match": "5"}.get(kind, "") + "2"
        checks = []
        for absent in ([False, True] if body == "try" else [False]):
            argument = "null" if absent else '"init"'
            null = absent and action == "resume"
            tail = tails.get(action, "4" + ("" if absent else resumed[body]))
            checks.append(f"""    seen = 0;
    if ((try_{name}({argument}) == null) != {str(null).lower()} || seen != {prefix}{tail}) return 1;""")
        yield _case(name, "\n".join(checks) + "\n    return 0;", helpers=helper, impossible=int(kind == "case"))


def _named_row_routes():
    """Vary the use and destination of one nested named constructor."""
    for use, jump in product(("fixed", "view"), ("continue", "break")):
        name = f"named_rows_{use}_{jump}"
        row = "EventPair[2][1]([[EventPair(y: event(2), x: event(1))]])"
        arg = f"slice({row})" if use == "view" else row
        yield _case(name, f"""    seen = 0;
    let n = 0;
    for (let i = 0; i < 1; n = len({arg})) {{
        i = 1;
        with (let g = 0 => {jump}) {{ break; }}
    }}
    if (seen != {21 if use == 'view' and jump == 'continue' else 0} || n != {2 if jump == 'continue' else 0}) return 1;
    seen = 0;
    let value = slice({row})[0][0];
    if (seen != 21 || value.x != 1 || value.y != 2) return 2;
    return 0;""")


def cleanup_cases(*, l1: bool) -> list[CleanupCase]:
    """Build the common matrix with only the selected level's language extensions.

    Args:
        l1: Include direct loop bodies, array lengths and resolved callables.

    Returns:
        Stable, uniquely named cases in execution order.
    """
    cases = [*_loops(l1), *_bindings(l1), *_prefixes(), *_replacements(l1), *_depths(l1)]
    cases.extend(_assignment_routes(l1))
    cases.append(_projected_store())
    cases.extend(_loop_exits())
    cases.extend(_boolean_routes())
    if l1:
        cases.extend(_dispatch())
        cases.extend(_startup_routes())
        cases.extend(_case_updates())
        cases.extend(_query_routes())
        cases.extend(_branch_routes())
        cases.extend(_named_row_routes())
    return cases


def program(cases: list[CleanupCase]) -> str:
    """Batch positive functions with distinct failing exit codes or isolate one error.

    Args:
        cases: Selected controls or one source with an @ diagnostic site.

    Returns:
        Complete source, retaining any diagnostic marker until the file is written.
    """
    if cases[0].check_only:
        return cases[0].source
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
    if any(case.name.startswith(("proof_", "query_", "branch_", "named_rows_")) for case in cases):
        parts.append("""func event(i: int) -> int { seen = seen * 10 + i; return i; }
func event_bool() -> bool { event(1); return true; }
func absent_bool() -> bool? { event(8); return null; }
""")
    if any(case.name.startswith("branch_") for case in cases):
        parts.append("""enum EventChoice { Got(s: string); Empty; }
func text_event(i: int) -> string { event(i); return "a" + "b"; }
""")
    if any(case.name.startswith("named_rows_") for case in cases):
        parts.append("struct EventPair { x: int; y: int; }")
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
