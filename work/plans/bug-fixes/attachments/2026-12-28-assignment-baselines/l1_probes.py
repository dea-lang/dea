# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz

"""Source probes for the shared assignment investigation."""

from common_probes import source

FOREIGN_SUPPORT = r'''/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */
#include "dea_rt.h"

static dea_int cells[2] = {1, 2};

/**
 * Return foreign storage that stays allocated throughout the probe.
 *
 * @return Borrowed base of the two integer cells.
 */
void *fixture_foreign(void) {
    return cells;
}

/**
 * Read the foreign storage independently of its tracking registration.
 *
 * @param index Valid cell index, either zero or one.
 * @return Current value of the selected cell.
 */
dea_int fixture_value(dea_int index) {
    return cells[index];
}
'''

PROBES = {
    'aliased_slice_argument': {
        'main.l0': source(r'''

func change(a: string[], borrowed: string) { a[0] = "ne" + "w"; rt_print(borrowed); rt_println(); }
func main() -> int { let a: string[2] = ["ol" + "d", "two"]; let v: string[] = a; change(v,v[0]); rt_print(a[0]); rt_println(); return 0; }

'''),
    },
    'array_param': {
        'main.l0': source(r'''

func change(a: string[2]) { a[0] = "ne" + "w"; }
func main() -> int { let a: string[2] = ["ol" + "d", "two"]; change(a); rt_print(a[0]); rt_println(); return 0; }

'''),
    },
    'array_param_view': {
        'main.l0': source(r'''

func change(a: string[2]) { let v: string[] = a; v[0] = "ne" + "w"; }
func main() -> int { let a: string[2] = ["ol" + "d", "two"]; change(a); rt_print(a[0]); rt_println(); return 0; }

'''),
    },
    'array_view_explicit_effect': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func next(n: int*) -> int { *n = *n + 1; return 0; }
func change(v: int[]) { v[0] = 9; }
func main() -> int {
    let boxes: Box[2] = [Box([1,2]), Box([3,4])]; let n = new int(0);
    slice(boxes[next(n)].items)[0] = 9;
    show(boxes[0].items[0]); show(boxes[1].items[0]); show(*n); drop n; return 0;
}
'''),
    },
    'array_view_explicit_plain': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func next(n: int*) -> int { *n = *n + 1; return 0; }
func change(v: int[]) { v[0] = 9; }
func main() -> int {
    let boxes: Box[2] = [Box([1,2]), Box([3,4])]; let n = new int(0);
    slice(boxes[0].items)[0] = 9;
    show(boxes[0].items[0]); show(boxes[1].items[0]); show(*n); drop n; return 0;
}
'''),
    },
    'array_view_implicit_effect': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func next(n: int*) -> int { *n = *n + 1; return 0; }
func change(v: int[]) { v[0] = 9; }
func main() -> int {
    let boxes: Box[2] = [Box([1,2]), Box([3,4])]; let n = new int(0);
    change(boxes[next(n)].items);
    show(boxes[0].items[0]); show(boxes[1].items[0]); show(*n); drop n; return 0;
}
'''),
    },
    'array_view_implicit_plain': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func next(n: int*) -> int { *n = *n + 1; return 0; }
func change(v: int[]) { v[0] = 9; }
func main() -> int {
    let boxes: Box[2] = [Box([1,2]), Box([3,4])]; let n = new int(0);
    change(boxes[0].items);
    show(boxes[0].items[0]); show(boxes[1].items[0]); show(*n); drop n; return 0;
}
'''),
    },
    'bounds_before_absence': {
        'main.l0': source(r'''

func index() -> int { show(1); return 3; }
func value() -> int? { show(2); return null; }
func assign(v: int[]) -> int? { v[index()] = value()?; return 0; }
func main() -> int { let a: int[2] = [1,2]; assign(a); return 0; }

'''),
    },
    'const_call': {
        'main.l0': source(r'''
const values: int[2] = [1,2];
func change(a: int[]) { a[0] = 9; }
func main() -> int { change(values); show(values[0]); return 0; }

'''),
    },
    'const_copy': {
        'main.l0': source(r'''
const values: int[2] = [1,2];
func change(a: int[]) { a[0] = 9; }
func main() -> int { let copy = values; let view = slice(copy); view[0] = 9; show(values[0]); show(copy[0]); return 0; }

'''),
    },
    'const_explicit': {
        'main.l0': source(r'''
const values: int[2] = [1,2];
func change(a: int[]) { a[0] = 9; }
func main() -> int { let view = slice(values); view[0] = 9; show(values[0]); return 0; }

'''),
    },
    'const_implicit': {
        'main.l0': source(r'''
const values: int[2] = [1,2];
func change(a: int[]) { a[0] = 9; }
func main() -> int { let view: int[] = values; view[0] = 9; show(values[0]); return 0; }

'''),
    },
    'const_store': {
        'main.l0': source(r'''
const values: int[2] = [1,2];
func change(a: int[]) { a[0] = 9; }
func main() -> int { values[0] = 9; show(values[0]); return 0; }

'''),
    },
    'foreign_live_index_exact': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1);  return 0; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 0, 2);
    v[effect(p)] = 9;
    show(fixture_value(0)); rt_unregister_foreign(p as void*); return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_live_index_interior': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1);  return 0; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 1, 1);
    v[effect(p)] = 9;
    show(fixture_value(1)); rt_unregister_foreign(p as void*); return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_live_rhs_exact': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1);  return 9; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 0, 2);
    v[0] = effect(p);
    show(fixture_value(0)); rt_unregister_foreign(p as void*); return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_live_rhs_interior': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1);  return 9; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 1, 1);
    v[0] = effect(p);
    show(fixture_value(1)); rt_unregister_foreign(p as void*); return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_missing_index_exact': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1); rt_unregister_foreign(p as void*); return 0; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 0, 2);
    v[effect(p)] = 9;
    show(fixture_value(0));  return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_missing_index_interior': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1); rt_unregister_foreign(p as void*); return 0; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 1, 1);
    v[effect(p)] = 9;
    show(fixture_value(1));  return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_missing_rhs_exact': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1); rt_unregister_foreign(p as void*); return 9; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 0, 2);
    v[0] = effect(p);
    show(fixture_value(0));  return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_missing_rhs_interior': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1); rt_unregister_foreign(p as void*); return 9; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 1, 1);
    v[0] = effect(p);
    show(fixture_value(1));  return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_renewed_index_exact': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1); rt_unregister_foreign(p as void*); rt_register_foreign(p as void*, sizeof(int[2]), false); return 0; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 0, 2);
    v[effect(p)] = 9;
    show(fixture_value(0)); rt_unregister_foreign(p as void*); return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_renewed_index_interior': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1); rt_unregister_foreign(p as void*); rt_register_foreign(p as void*, sizeof(int[2]), false); return 0; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 1, 1);
    v[effect(p)] = 9;
    show(fixture_value(1)); rt_unregister_foreign(p as void*); return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_renewed_rhs_exact': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1); rt_unregister_foreign(p as void*); rt_register_foreign(p as void*, sizeof(int[2]), false); return 9; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 0, 2);
    v[0] = effect(p);
    show(fixture_value(0)); rt_unregister_foreign(p as void*); return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'foreign_renewed_rhs_interior': {
        'main.l0': source(r'''
unsafe extern func fixture_foreign() -> void*;
extern func fixture_value(index: int) -> int;
unsafe func effect(p: int[2]*) -> int { show(1); rt_unregister_foreign(p as void*); rt_register_foreign(p as void*, sizeof(int[2]), false); return 9; }
unsafe func main() -> int {
    let p = fixture_foreign() as int[2]*; rt_register_foreign(p as void*, sizeof(int[2]), false);
    let v = slice(*p, 1, 1);
    v[0] = effect(p);
    show(fixture_value(1)); rt_unregister_foreign(p as void*); return 0;
}
''', imports=('sys.memory',)),
        'support.c': FOREIGN_SUPPORT,
    },
    'heap_array_read_index': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func retire(p: Box*) -> int { show(1); drop p; return 0; }
func value(p: Box*) -> int { show(2); drop p; return 9; }
func main() -> int { let p = new Box([1,2]); show(p.items[retire(p)]); show(3); return 0; }

'''),
    },
    'heap_array_read_rhs': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func retire(p: Box*) -> int { show(1); drop p; return 0; }
func value(p: Box*) -> int { show(2); drop p; return 9; }
func main() -> int { let p = new Box([1,2]); show(p.items[0] + value(p)); show(3); return 0; }

'''),
    },
    'heap_array_write_index': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func retire(p: Box*) -> int { show(1); drop p; return 0; }
func value(p: Box*) -> int { show(2); drop p; return 9; }
func main() -> int { let p = new Box([1,2]); p.items[retire(p)] = 9; show(3); return 0; }

'''),
    },
    'heap_array_write_rhs': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func retire(p: Box*) -> int { show(1); drop p; return 0; }
func value(p: Box*) -> int { show(2); drop p; return 9; }
func main() -> int { let p = new Box([1,2]); p.items[0] = value(p); show(3); return 0; }

'''),
    },
    'index_order_present': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func base(p: Box*) -> Box* { show(1); return p; }
func index() -> int { show(2); return 0; }
func value(yes: bool) -> int? { show(3); if (yes) { return 9; } return null; }
func assign(p: Box*, yes: bool) -> int? { base(p).items[index()] = value(yes)?; return 0; }
func main() -> int { let p = new Box([1,2]); assign(p,true); show(p.items[0]); assign(p,false); show(p.items[0]); drop p; return 0; }
'''),
    },
    'index_snapshot': {
        'main.l0': source(r'''

func rhs(v: int[][], i: int*) -> int { v[0] = v[1]; *i = 1; return 9; }
func main() -> int { let a: int[2] = [1,2]; let b: int[2] = [3,4]; let rows: int[][2] = [a,b]; let views = slice(rows); let i = new int(0); views[0][*i] = rhs(views,i); show(a[0]); show(a[1]); show(b[0]); show(*i); drop i; return 0; }
'''),
    },
    'qualified_const': {
        'main.l0': source(r'''
func main() -> int { let answer = 0; other::answer = 9; show(other::answer); return 0; }

''', imports=('other',)),
        'other.l0': r'''
/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */

module other; const answer: int = 1;
''',
    },
    'qualified_const_control': {
        'main.l0': source(r'''
func main() -> int { other::answer = 9; return 0; }

''', imports=('other',)),
        'other.l0': r'''
/*
 * SPDX-License-Identifier: MIT OR Apache-2.0
 * Copyright (c) 2026 gwz
 */

module other; const answer: int = 1;
''',
    },
    'returned_array': {
        'main.l0': source(r'''
func make() -> int[2] { return [1,2]; }
func main() -> int { make()[0] = 9; show(make()[0]); return 0; }
'''),
    },
    'slice_param_ownership': {
        'main.l0': source(r'''

func change(a: string[]) { a[0] = "ne" + "w"; }
func main() -> int { let a: string[2] = ["ol" + "d", "two"]; change(a); rt_print(a[0]); rt_println(); return 0; }

'''),
    },
    'view_escape_effect': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func get(p: Box*) -> Box* { return p; }
func main() -> int { let p = new Box([1,2]); let out: int[] = p.items; { out = slice(get(p).items); } show(out[0]); drop p; return 0; }
'''),
    },
    'view_escape_local_control': {
        'main.l0': source(r'''

func main() -> int { let a: int[2] = [1,2]; let out: int[] = a; { let b: int[2] = [3,4]; out = slice(b); } show(out[0]); return 0; }
'''),
    },
    'view_escape_plain': {
        'main.l0': source(r'''

struct Box { items: int[2]; }
func get(p: Box*) -> Box* { return p; }
func main() -> int { let p = new Box([1,2]); let out: int[] = p.items; { out = slice(p.items); } show(out[0]); drop p; return 0; }
'''),
    },
    'writable_function_declaration': {
        'main.l0': source(r'''
func first(x: int) -> int { return x; }
func second(x: int) -> int { return x+1; }
func main() -> int { first = second; return 0; }
'''),
    },
    'writable_function_variable': {
        'main.l0': source(r'''
func first(x: int) -> int { return x; }
func second(x: int) -> int { return x+1; }
func main() -> int { let f = first; f = second; show(f(1)); return 0; }
'''),
    },
}
