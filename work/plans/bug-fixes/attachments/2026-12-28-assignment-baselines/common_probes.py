# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Source probes for the shared assignment investigation."""

def source(body: str, imports: tuple[str, ...] = ()) -> str:
    """Build a probe module with flushed integer observations.

    Args:
        body: Module declarations following the observation helper.
        imports: Additional module imports.

    Returns:
        A complete source module independent of a successor compiler tree.
    """
    prologue = "/*\n * SPDX-License-Identifier: MIT OR Apache-2.0\n * Copyright (c) 2026 gwz\n */\n\nmodule main;\nimport sys.rt;\n"
    extra = "".join("import " + name + ";\n" for name in imports)
    helper = "func show(x: int) { rt_print_int(x); rt_println(); rt_flush_stdout(); }\n"
    return prologue + extra + helper + body.lstrip("\n")


PROBES = {
    'aliased_argument': {
        'main.l0': source(r'''

func change(p: string*, borrowed: string) { *p = "ne" + "w"; rt_print(borrowed); rt_println(); }
func main() -> int { let p = new string("ol" + "d"); change(p,*p); rt_print(*p); rt_println(); drop p; return 0; }

'''),
    },
    'aliased_argument_first': {
        'main.l0': source(r'''

func change(borrowed: string, p: string*) { *p = "ne" + "w"; rt_print(borrowed); rt_println(); }
func main() -> int { let p = new string("ol" + "d"); change(*p,p); rt_print(*p); rt_println(); drop p; return 0; }

'''),
    },
    'arc_current_occupant': {
        'main.l0': source(r'''

func replace(p: string*) -> string { *p = "mi" + "ddle"; return "fi" + "nal"; }
func main() -> int { let p = new string("ol" + "d"); *p = replace(p); rt_print(*p); rt_println(); *p = *p; drop p; return 0; }

'''),
    },
    'cleanup_revival_bare': {
        'main.l0': source(r'''

func maybe() -> int*? { return null; }
func test() -> int? {
    let p = new int(7);
    with (let guard = 0 => show(*p)) { drop p; p = maybe()?; }
    drop p; return 0;
}
func main() -> int { test(); return 0; }

'''),
    },
    'cleanup_revival_paren': {
        'main.l0': source(r'''

func maybe() -> int*? { return null; }
func test() -> int? {
    let p = new int(7);
    with (let guard = 0 => show(*p)) { drop p; (p) = maybe()?; }
    drop p; return 0;
}
func main() -> int { test(); return 0; }

'''),
    },
    'drop_target_rhs': {
        'main.l0': source(r'''

struct Box { value: int; }
func get(p: Box*) -> Box* { show(1); return p; }
func rhs(p: Box*) -> int { show(2); drop p; return 9; }
func main() -> int { let p = new Box(7); get(p).value = rhs(p); show(3); return 0; }

'''),
    },
    'drop_target_rhs_present': {
        'main.l0': source(r'''
struct Box { value: int; }
func get(p: Box*) -> Box* { show(1); return p; }
func rhs(p: Box*) -> int? { show(2); drop p; return 9; }
func assign(p: Box*) -> int? { get(p).value = rhs(p)?; show(3); return 0; }
func main() -> int { let p = new Box(7); assign(p); return 0; }
'''),
    },
    'invalid_target_absent': {
        'main.l0': source(r'''

struct Box { value: int; }
func get(p: Box*) -> Box* { show(1); return p; }
func rhs() -> int? { show(2); return null; }
func test(p: Box*) -> int? { get(p).value = rhs()?; show(3); return 0; }
func main() -> int { let p = new Box(7); let alias = p; drop p; test(alias); return 0; }

'''),
    },
    'invalid_target_present': {
        'main.l0': source(r'''

struct Box { value: int; }
func get(p: Box*) -> Box* { show(1); return p; }
func rhs() -> int? { show(2); return 9; }
func test(p: Box*) -> int? { get(p).value = rhs()?; show(3); return 0; }
func main() -> int { let p = new Box(7); let alias = p; drop p; test(alias); return 0; }

'''),
    },
    'param_bare': {
        'main.l0': source(r'''

struct Box { text: string; }
struct Outer { inner: Box; }
func change(s: string) { s = "ne" + "w"; }
func main() -> int { let s = "ol" + "d"; change(s); rt_print(s); rt_println(); return 0; }

'''),
    },
    'param_field': {
        'main.l0': source(r'''

struct Box { text: string; }
struct Outer { inner: Box; }
func change(s: Box) { s.text = "ne" + "w"; }
func main() -> int { let s = Box("ol" + "d"); change(s); rt_print(s.text); rt_println(); return 0; }

'''),
    },
    'param_nested': {
        'main.l0': source(r'''

struct Box { text: string; }
struct Outer { inner: Box; }
func change(s: Outer) { s.inner.text = "ne" + "w"; }
func main() -> int { let s = Outer(Box("ol" + "d")); change(s); rt_print(s.inner.text); rt_println(); return 0; }

'''),
    },
    'param_paren': {
        'main.l0': source(r'''

struct Box { text: string; }
struct Outer { inner: Box; }
func change(s: string) { (s) = "ne" + "w"; }
func main() -> int { let s = "ol" + "d"; change(s); rt_print(s); rt_println(); return 0; }

'''),
    },
    'param_readonly': {
        'main.l0': source(r'''

struct Box { text: string; }
struct Outer { inner: Box; }
func change(s: Box) {  }
func main() -> int { let s = Box("ol" + "d"); change(s); rt_print(s.text); rt_println(); return 0; }

'''),
    },
    'paren_revival_success': {
        'main.l0': source(r'''
func main() -> int { let p = new int(7); drop p; (p) = new int(8); show(*p); drop p; return 0; }
'''),
    },
    'pattern_assign': {
        'main.l0': source(r'''

enum E { Value(text: string); }
func main() -> int { let e = Value("ol" + "d"); match(e) { Value(s) => { s = "ne" + "w"; rt_print(s); rt_println(); } } return 0; }

'''),
    },
    'pattern_source': {
        'main.l0': source(r'''

enum E { Value(text: string); }
func main() -> int { let e = Value("ol" + "d"); match(e) { Value(s) => { e = Value("ne" + "w"); rt_print(s); rt_println(); } } return 0; }

'''),
    },
    'qualified_dropped_control': {
        'main.l0': source(r'''
func main() -> int { let p = new int(7); drop p; show(*p); return 0; }

''', imports=('other',)),
        'other.l0': r'''
/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */

module other; let p: int*? = null;
''',
    },
    'qualified_revive': {
        'main.l0': source(r'''
func main() -> int { let p = new int(7); drop p; other::p = new int(8); show(*p); other::clear(); return 0; }

''', imports=('other',)),
        'other.l0': r'''
/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */

module other; let p: int*? = null; func clear() { let q = p; p = null; drop q; }
''',
    },
    'redirect_absent': {
        'main.l0': source(r'''

struct Cell { value: int; }
struct Holder { child: Cell*; }
func get(h: Holder*, n: int*) -> Cell* { *n = *n + 1; return h.child; }
func redirect(h: Holder*, b: Cell*) -> int { h.child = b; return 42; }
func maybe(h: Holder*, b: Cell*, yes: bool) -> int? { let x = redirect(h,b); if (yes) { return x; } return null; }
func assign(h: Holder*, b: Cell*, n: int*, getter: bool) -> int? {
    if (getter) { get(h,n).value = maybe(h, b, false)?; } else { h.child.value = maybe(h, b, false)?; }
    return 0;
}
func trial(getter: bool) {
    let a = new Cell(1); let b = new Cell(2); let h = new Holder(a); let n = new int(0);
    assign(h,b,n,getter); show(a.value); show(b.value); show(*n);
    drop h; drop b; drop a; drop n;
}
func main() -> int { trial(false); trial(true); return 0; }

'''),
    },
    'redirect_plain': {
        'main.l0': source(r'''

struct Cell { value: int; }
struct Holder { child: Cell*; }
func get(h: Holder*, n: int*) -> Cell* { *n = *n + 1; return h.child; }
func redirect(h: Holder*, b: Cell*) -> int { h.child = b; return 42; }
func maybe(h: Holder*, b: Cell*, yes: bool) -> int? { let x = redirect(h,b); if (yes) { return x; } return null; }
func assign(h: Holder*, b: Cell*, n: int*, getter: bool) -> int? {
    if (getter) { get(h,n).value = redirect(h, b); } else { h.child.value = redirect(h, b); }
    return 0;
}
func trial(getter: bool) {
    let a = new Cell(1); let b = new Cell(2); let h = new Holder(a); let n = new int(0);
    assign(h,b,n,getter); show(a.value); show(b.value); show(*n);
    drop h; drop b; drop a; drop n;
}
func main() -> int { trial(false); trial(true); return 0; }

'''),
    },
    'redirect_present': {
        'main.l0': source(r'''

struct Cell { value: int; }
struct Holder { child: Cell*; }
func get(h: Holder*, n: int*) -> Cell* { *n = *n + 1; return h.child; }
func redirect(h: Holder*, b: Cell*) -> int { h.child = b; return 42; }
func maybe(h: Holder*, b: Cell*, yes: bool) -> int? { let x = redirect(h,b); if (yes) { return x; } return null; }
func assign(h: Holder*, b: Cell*, n: int*, getter: bool) -> int? {
    if (getter) { get(h,n).value = maybe(h, b, true)?; } else { h.child.value = maybe(h, b, true)?; }
    return 0;
}
func trial(getter: bool) {
    let a = new Cell(1); let b = new Cell(2); let h = new Holder(a); let n = new int(0);
    assign(h,b,n,getter); show(a.value); show(b.value); show(*n);
    drop h; drop b; drop a; drop n;
}
func main() -> int { trial(false); trial(true); return 0; }

'''),
    },
    'writable_call': {
        'main.l0': source(r'''
struct Box { value: int; }
func number() -> int { return 1; }
func make() -> Box { return Box(1); }
func main() -> int { number() = 3; return 0; }
'''),
    },
    'writable_literal': {
        'main.l0': source(r'''
struct Box { value: int; }
func number() -> int { return 1; }
func make() -> Box { return Box(1); }
func main() -> int { 1 = 2; return 0; }
'''),
    },
    'writable_temporary_field': {
        'main.l0': source(r'''
struct Box { value: int; }
func number() -> int { return 1; }
func make() -> Box { return Box(1); }
func main() -> int { make().value = 4; return 0; }
'''),
    },
    'writable_valid_field': {
        'main.l0': source(r'''
struct Box { value: int; }
func number() -> int { return 1; }
func make() -> Box { return Box(1); }
func main() -> int { let b = Box(1); (b).value = 4; show(b.value); return 0; }
'''),
    },
}
