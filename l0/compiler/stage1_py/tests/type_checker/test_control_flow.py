"""
Tests for control flow edge cases: break/continue validation and loop codegen.
"""

#  SPDX-License-Identifier: MIT OR Apache-2.0
#  Copyright (c) 2026 gwz

import pytest

from conftest import has_error_code
from l0_analysis import CleanupExpressionContext
from l0_check_liveness import ExpressionLiveness
from l0_check_state import CheckerState


# ============================================================================
# Break/continue outside loop detection
# ============================================================================


def test_typechecker_break_outside_loop(analyze_single):
    """Test that break outside loop is rejected."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            break;
            return 0;
        }
        """,
    )

    assert result.has_errors()
    assert has_error_code(result.diagnostics, "TYP-0110")
    assert not has_error_code(result.diagnostics, "TYP-0030")


def test_typechecker_continue_outside_loop(analyze_single):
    """Test that continue outside loop is rejected."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            continue;
            return 0;
        }
        """,
    )

    assert result.has_errors()
    assert has_error_code(result.diagnostics, "TYP-0120")
    assert not has_error_code(result.diagnostics, "TYP-0030")


def test_break_inside_while_loop_ok(analyze_single):
    """Test that break inside while loop is accepted."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            while (true) {
                break;
            }
            return 0;
        }
        """,
    )

    assert not result.has_errors()


def test_continue_inside_while_loop_ok(analyze_single):
    """Test that continue inside while loop is accepted."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            let i: int = 0;
            while (i < 10) {
                i = i + 1;
                continue;
            }
            return i;
        }
        """,
    )

    assert not result.has_errors()


def test_break_inside_for_loop_ok(analyze_single):
    """Test that break inside for loop is accepted."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            for (let i: int = 0; i < 10; i = i + 1) {
                break;
            }
            return 0;
        }
        """,
    )

    assert not result.has_errors()


def test_continue_inside_for_loop_ok(analyze_single):
    """Test that continue inside for loop is accepted."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            for (let i: int = 0; i < 10; i = i + 1) {
                continue;
            }
            return 0;
        }
        """,
    )

    assert not result.has_errors()


def test_for_header_loop_control_requires_outer_loop(analyze_single):
    """Header loop control is outside the loop being initialized."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            for (break; true; continue) {
            }
            return 0;
        }
        """,
    )

    assert has_error_code(result.diagnostics, "TYP-0110")
    assert has_error_code(result.diagnostics, "TYP-0120")


def test_for_header_loop_control_accepts_outer_loop(analyze_single):
    """An enclosing loop makes init/update loop control valid."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            let outer: int = 0;
            while (outer < 2) {
                outer = outer + 1;
                for (continue; false; break) {
                }
            }
            return outer;
        }
        """,
    )

    assert not result.has_errors()


def test_loop_body_revival_is_not_definite_after_zero_iterations(analyze_single):
    """A loop body cannot revive a dropped value on the zero-iteration path."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        func f() -> int {
            let p: Box* = new Box(1);
            drop p;
            while (false) {
                p = new Box(2);
            }
            return p.value;
        }
        """,
    )

    assert has_error_code(result.diagnostics, "TYP-0150")


@pytest.mark.parametrize("loop", ["while ((true))", "for (; true; )", "for (;;)", "while (flag)", "for (; flag; )"])
@pytest.mark.parametrize("jump", ["break", "continue"])
def test_loop_exit_after_cleanup_replaces_break(analyze_single, loop, jump):
    """Only a surviving break or possible false test can expose a dropped slot."""
    result = analyze_single(
        "main",
        f"""
        module main;
        func f(flag: bool) -> int {{
            let p: int*? = null;
            let i = 0;
            {loop} {{
                i = i + 1;
                (p) = new int(7);
                if (i < 2) {{
                    drop p;
                    with (let g = 0 => {jump}) {{ break; }}
                }}
                break;
            }}
            drop p;
            return 0;
        }}
        """,
    )
    if jump == "break" or "flag" in loop:
        assert has_error_code(result.diagnostics, "TYP-0062")
    else:
        assert not result.has_errors()


def test_loop_fixed_point_rejects_second_iteration_use_after_drop(analyze_single):
    """Backedge liveness is applied to uses at the next iteration head."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        func f() -> int {
            let p: Box* = new Box(1);
            let i: int = 0;
            while (i < 2) {
                i = i + p.value;
                drop p;
            }
            return 0;
        }
        """,
    )

    assert has_error_code(result.diagnostics, "TYP-0150")


def test_loop_fixed_point_rechecks_condition_liveness(analyze_single):
    """The settled loop head applies liveness to condition variable uses."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        func f() -> int {
            let p: Box* = new Box(1);
            while (p.value > 0) {
                drop p;
            }
            return 0;
        }
        """,
    )

    assert sum("TYP-0150" in diag.message for diag in result.diagnostics) == 1


def test_loop_replay_emits_semantic_condition_diagnostics_once(analyze_single):
    """Condition semantics and intrinsic metadata are not replayed at convergence."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        func f() -> int {
            let p: Box* = new Box(1);
            while (sizeof(int)) {
                drop p;
            }
            let q: Box* = new Box(2);
            for (let i: int = 0; sizeof(void); i = i + 1) {
                drop q;
            }
            return 0;
        }
        """,
    )

    messages = [diag.message for diag in result.diagnostics]
    assert sum("TYP-0080" in message for message in messages) == 1
    assert sum("TYP-0090" in message for message in messages) == 1
    assert sum("TYP-0240" in message for message in messages) == 1


def test_assignment_rhs_cannot_read_dropped_target(analyze_single):
    """Revival happens after evaluating the assignment RHS."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        func f() -> int {
            let p: Box* = new Box(1);
            drop p;
            p = p;
            return 0;
        }
        """,
    )

    assert has_error_code(result.diagnostics, "TYP-0150")


def test_unreachable_assignment_after_break_cannot_revive_loop_liveness(analyze_single):
    """Unreachable statements after break cannot affect post-loop liveness."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        func f() -> int {
            let p: Box* = new Box(1);
            while (true) {
                drop p;
                break;
                p = new Box(2);
            }
            return p.value;
        }
        """,
    )

    assert has_error_code(result.diagnostics, "TYP-0030")
    assert has_error_code(result.diagnostics, "TYP-0150")


def test_unreachable_assignment_after_continue_cannot_revive_loop_liveness(analyze_single):
    """Unreachable statements after continue cannot affect backedge liveness."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        func f() -> int {
            let p: Box* = new Box(1);
            let i: int = 0;
            while (i < 2) {
                i = i + 1;
                drop p;
                continue;
                p = new Box(2);
            }
            return p.value;
        }
        """,
    )

    assert has_error_code(result.diagnostics, "TYP-0030")
    assert has_error_code(result.diagnostics, "TYP-0150")


def test_returning_loop_exit_does_not_poison_post_loop_liveness(analyze_single):
    """A returned path does not reach statements after the loop."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        func f(flag: bool) -> int {
            let p: Box* = new Box(1);
            while (flag) {
                drop p;
                return 0;
            }
            return p.value;
        }
        """,
    )

    assert not has_error_code(result.diagnostics, "TYP-0150")
    assert not has_error_code(result.diagnostics, "TYP-0062")


def test_for_header_break_does_not_apply_unexecuted_body_liveness(analyze_single):
    """A for-header break exits before the for body can mutate liveness."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        func f() -> int {
            let p: Box* = new Box(1);
            while (true) {
                for (break; false;) {
                    drop p;
                }
            }
            return p.value;
        }
        """,
    )

    assert not has_error_code(result.diagnostics, "TYP-0150")
    assert not has_error_code(result.diagnostics, "TYP-0062")


def test_alternative_branches_isolate_and_meet_liveness(analyze_single):
    """Sibling mutations are isolated and only reachable fallthrough states meet."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        enum Choice { A; B; }

        func match_sibling(choice: Choice) -> int {
            let p: Box* = new Box(1);
            drop p;
            match (choice) {
                A => { p = new Box(2); }
                B => { return p.value; }
            }
            return 0;
        }

        func match_partial_revival(choice: Choice) -> int {
            let p: Box* = new Box(1);
            drop p;
            match (choice) {
                A => { p = new Box(2); }
                B => { null; }
            }
            return p.value;
        }

        func match_partial_drop(choice: Choice) -> int {
            let p: Box* = new Box(1);
            match (choice) {
                A => { drop p; }
                B => { let seen: int = p.value; }
            }
            return p.value;
        }

        func case_partial_revival(tag: int) -> int {
            let p: Box* = new Box(1);
            drop p;
            case (tag) {
                0 => { p = new Box(2); }
                _ => { null; }
            }
            return p.value;
        }
        """,
    )

    assert sum("TYP-0150" in diag.message for diag in result.diagnostics) == 4


def test_returning_alternatives_do_not_poison_liveness_meet(analyze_single):
    """Returning alternatives are excluded and complete revival is accepted."""
    result = analyze_single(
        "main",
        """
        module main;
        struct Box { value: int; }
        enum Choice { A; B; }

        func returning_arm(choice: Choice) -> int {
            let p: Box* = new Box(1);
            drop p;
            match (choice) {
                A => { return 0; }
                B => { p = new Box(2); }
            }
            return p.value;
        }

        func every_arm_revives(choice: Choice) -> int {
            let p: Box* = new Box(1);
            drop p;
            match (choice) {
                A => { p = new Box(2); }
                B => { p = new Box(3); }
            }
            return p.value;
        }

        func sibling_drop_isolated(choice: Choice) -> int {
            let p: Box* = new Box(1);
            match (choice) {
                A => { drop p; return 0; }
                B => { return p.value; }
            }
        }

        func unreachable_wildcard_is_dead(choice: Choice) -> int {
            let p: Box* = new Box(1);
            drop p;
            match (choice) {
                _ => { let dead: int = p.value; }
                A => { p = new Box(2); }
                B => { p = new Box(3); }
            }
            return p.value;
        }

        func unreachable_wildcard_cannot_break(choice: Choice) -> int {
            let p: Box* = new Box(1);
            while (true) {
                match (choice) {
                    _ => { drop p; break; }
                    A => { return 0; }
                    B => { return 1; }
                }
            }
            return p.value;
        }

        func exhaustive_case_stops(tag: int) -> int {
            let p: Box* = new Box(1);
            while (true) {
                case (tag) {
                    0 => { continue; }
                    _ => { drop p; break; }
                }
                return p.value;
            }
            return 0;
        }
        """,
    )

    assert not has_error_code(result.diagnostics, "TYP-0150")
    assert not has_error_code(result.diagnostics, "TYP-0062")


def test_loops_do_not_satisfy_required_return_policy(analyze_single):
    """Conservative return analysis does not treat loop bodies as proof."""
    result = analyze_single(
        "main",
        """
        module main;
        func infinite_while() -> int {
            while (true) {
                return 1;
            }
        }
        func infinite_for() -> int {
            for (;;) {
                return 2;
            }
        }
        func conditional(flag: bool) -> int {
            while (flag) {
                return 3;
            }
        }
        """,
    )

    assert sum("TYP-0010" in d.message for d in result.diagnostics) == 3


def test_with_header_and_cleanup_returns_satisfy_function_flow(analyze_single):
    """All established with-return forms participate in definite return."""
    result = analyze_single(
        "main",
        """
        module main;
        func header() -> int {
            with (return 1 => null) {
            }
        }
        func inline_cleanup() -> int {
            with (let marker: int = 0 => return 2) {
            }
        }
        func cleanup_block() -> int {
            with (let marker: int = 0) {
            } cleanup {
                return 3;
            }
        }
        func main() -> int { return 0; }
        """,
    )

    assert not has_error_code(result.diagnostics, "TYP-0010")


def test_with_registered_cleanup_loop_control_overrides_header_return(analyze_single):
    """Registered break/continue cleanup overrides a pending with-header return."""
    result = analyze_single(
        "main",
        """
        module main;
        func break_cleanup_overrides_header_return() -> int {
            while (true) {
                with (let marker: int = 0 => break, return 1 => null) {
                }
                return 2;
            }
            return 3;
        }
        func continue_cleanup_overrides_header_return() -> int {
            let i: int = 0;
            while (i < 1) {
                i = i + 1;
                with (let marker: int = 0 => continue, return 1 => null) {
                }
                return 2;
            }
            return 3;
        }
        func main() -> int { return 0; }
        """,
    )

    assert not result.has_errors()
    assert sum("TYP-0030" in d.message for d in result.diagnostics) == 2
    assert not has_error_code(result.diagnostics, "TYP-0031")
    assert not has_error_code(result.diagnostics, "TYP-0010")


def test_unreachable_warning_after_unconditional_continue(analyze_single):
    """Unconditional continue should mark the following statement unreachable."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            while (true) {
                continue;
                let x: int = 0;
            }
            return 0;
        }
        """,
    )

    assert not result.has_errors()
    assert has_error_code(result.diagnostics, "TYP-0030")


def test_for_loop_variable_scope_does_not_leak_to_siblings(analyze_single):
    """Oracle pin: loop variables are loop-scoped; sibling reuse is not shadowing."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            let total = 0;
            for (let i: int = 0; i < 3; i = i + 1) {
                total = total + i;
            }
            while (0 < 1) {
                for (let i: int = 0; i < 3; i = i + 1) {
                    total = total + i;
                }
                break;
            }
            return total;
        }
        """,
    )

    assert not result.has_errors()
    assert not any("TYP-0021" in d.message for d in result.diagnostics)


def test_for_loop_genuine_nested_shadow_warns(analyze_single):
    """A genuinely nested loop variable shadows the outer one exactly once."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            let total = 0;
            for (let i: int = 0; i < 3; i = i + 1) {
                for (let i: int = 0; i < 2; i = i + 1) {
                    total = total + i;
                }
            }
            return total;
        }
        """,
    )

    assert not result.has_errors()
    assert sum("TYP-0021" in d.message for d in result.diagnostics) == 1


def test_no_unreachable_warning_after_conditional_continue(analyze_single):
    """Conditional continue should not mark following statements unreachable."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            let x: int = 0;
            for (x = 0; x < 5; x = x + 1) {
                if (x != 0) continue;
                if (x != 0) break;
                x = x + 1;
            }
            return x;
        }
        """,
    )

    assert not has_error_code(result.diagnostics, "TYP-0030")


def test_break_in_with_inline_cleanup_outside_loop(analyze_single):
    """Invalid inline cleanup break should not poison later reachability."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            with (let x: int = 0 => break) {
            }
            return 0;
        }
        """,
    )

    assert result.has_errors()
    assert has_error_code(result.diagnostics, "TYP-0110")
    assert not has_error_code(result.diagnostics, "TYP-0030")


def test_continue_in_with_inline_cleanup_outside_loop(analyze_single):
    """Invalid inline cleanup continue should not poison later reachability."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            with (let x: int = 0 => continue) {
            }
            return 0;
        }
        """,
    )

    assert result.has_errors()
    assert has_error_code(result.diagnostics, "TYP-0120")
    assert not has_error_code(result.diagnostics, "TYP-0030")


# ============================================================================
# Nested loop break/continue
# ============================================================================


def test_codegen_nested_loop_break(codegen_single):
    """Test that break in nested loop generates correct C code."""
    c_code, diags = codegen_single(
        "main",
        """
        module main;
        func f() -> int {
            let result: int = 0;
            while (true) {
                while (true) {
                    result = 1;
                    break;
                }
                result = 2;
                break;
            }
            return result;
        }
        """,
    )

    if c_code is None:
        assert False, f"Analysis failed: {[d.message for d in diags]}"

    # Should have multiple break goto statements
    assert c_code.count("goto __lbrk_") >= 2


def test_break_in_nested_if_inside_loop(analyze_single):
    """Test break inside if inside loop is valid."""
    result = analyze_single(
        "main",
        """
        module main;
        func f(x: int) -> int {
            while (true) {
                if (x > 0) {
                    break;
                }
            }
            return x;
        }
        """,
    )

    assert not result.has_errors()


# ============================================================================
# For loop edge cases
# ============================================================================


def test_codegen_for_loop_empty_clauses(codegen_single):
    """Test for loop with all empty clauses generates correct C."""
    c_code, diags = codegen_single(
        "main",
        """
        module main;
        func f() -> int {
            for (;;) {
                break;
            }
            return 0;
        }
        """,
    )

    if c_code is None:
        assert False, f"Analysis failed: {[d.message for d in diags]}"

    # Should generate while(1) or for(;;) pattern
    assert "while" in c_code or "for" in c_code


def test_for_loop_only_condition(analyze_single):
    """Test for loop with only condition."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            let i: int = 0;
            for (; i < 10;) {
                i = i + 1;
            }
            return i;
        }
        """,
    )

    assert not result.has_errors()


def test_codegen_for_loop_continue_runs_update(codegen_single, compile_and_run, tmp_path):
    """Continue in for loop should jump to update and terminate."""
    c_code, diags = codegen_single(
        "main",
        """
        module main;
        import std.io;
        func main() {
            let x = 0;
            for (x = 0; x < 5; x = x + 1) {
                if (x != 0) continue;
                if (x != 0) break;
                printl_i(x);
            }
            printl_s("done");
            printl_i(x);
        }
        """,
    )

    if c_code is None:
        assert False, f"Analysis failed: {[d.message for d in diags]}"

    success, stdout, stderr = compile_and_run(c_code, tmp_path)
    assert success, f"Program should exit 0: stderr={stderr}"
    assert stdout == "0\ndone\n5\n"


def test_codegen_break_continue_lower_to_goto(codegen_single):
    """Break/continue should be lowered to goto labels (no C break/continue)."""
    c_code, diags = codegen_single(
        "main",
        """
        module main;
        func f() -> int {
            let x: int = 0;
            for (x = 0; x < 10; x = x + 1) {
                if (x == 1) { continue; }
                if (x == 2) { break; }
            }
            return x;
        }
        """,
    )

    if c_code is None:
        assert False, f"Analysis failed: {[d.message for d in diags]}"

    assert "goto __lbrk_" in c_code
    assert "goto __lcont_" in c_code
    assert "break;" not in c_code
    assert "continue;" not in c_code


def test_for_loop_only_init(analyze_single):
    """Test for loop with only init."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            for (let i: int = 0;;) {
                break;
            }
            return 0;
        }
        """,
    )

    assert not result.has_errors()


def test_for_loop_only_update(analyze_single):
    """Test for loop with only update."""
    result = analyze_single(
        "main",
        """
        module main;
        func f() -> int {
            let i: int = 0;
            for (;; i = i + 1) {
                if (i >= 10) {
                    break;
                }
            }
            return i;
        }
        """,
    )

    assert not result.has_errors()


def test_assignment_storage(analyze_single):
    """Distinguish embedded storage from temporaries and independent pointees."""
    result = analyze_single("main", """
        module main;
        struct Box { n: int; }
        enum Color { Red; }
        func make() -> Box { return Box(1); }
        func ptr(p: Box*) -> Box* { return p; }
        func f(p: Box*) {
            let b = Box(1);
            ((b).n) = 2;
            ptr(p).n = 3;
            (*ptr(p)).n = 4;
            1 = true;
            (1 + 2) = 3;
            (b.n as int) = 3;
            make() = b;
            make().n = 4;
            Box(1).n = 5;
            Red = Red;
        }
    """)
    assert sum("[TYP-0317]" in d.message for d in result.diagnostics) == 7, result.diagnostics
    assert not has_error_code(result.diagnostics, "TYP-0311")


def test_whole_assignment_liveness(analyze_single, temp_project):
    """Only a successful store to the resolved whole local revives it."""
    (temp_project / "other.l0").write_text("module other; let p: int*? = null;", encoding="utf-8")
    result = analyze_single("main", """
        module main;
        import other;
        func f() {
            let p = new int(0);
            drop p;
            ((p)) = new int(1);
            drop p;
            other::p = new int(2);
            let invalid = *p;
            (p) = p;
        }
    """)
    assert sum("[TYP-0150]" in d.message for d in result.diagnostics) == 2, result.diagnostics
    assert sum("[TYP-0025]" in d.message for d in result.diagnostics) == 1, result.diagnostics
    assert not has_error_code(result.diagnostics, "TYP-0062")


def test_assignment_absence_reaches_cleanup_before_revival(analyze_single):
    """Cleanup observes the pre-store state on absence and the replacement on success."""
    result = analyze_single("main", """
        module main;
        func maybe() -> int*? { return null; }
        func use(n: int) {}
        func f() -> int? {
            let p = new int(0);
            with (let g = 0 => use(*p)) {
                drop p;
                (p) = maybe()?;
            }
            drop p;
            return 0;
        }
    """)
    assert sum("[TYP-0150]" in d.message for d in result.diagnostics) == 1, result.diagnostics
    assert not has_error_code(result.diagnostics, "TYP-0062")


def test_assignment_cleanup_edges(analyze_single):
    """Nested cleanups and overriding breaks propagate the right state to each destination."""
    result = analyze_single("main", """
        module main;
        func maybe() -> int*? { return null; }
        func use(n: int) {}
        func target() -> int? {
            let q = new int(0);
            with (let outer = 0) {
                with (let inner = 1 => use(1)) {
                    drop q;
                    *(maybe()?) = 1;
                    q = new int(1);
                }
            } cleanup { use(*q); }
            drop q;
            return 0;
        }
        func override() -> int? {
            let q = new int(0);
            while (true) {
                with (let g = 0 => break) {
                    drop q;
                    (q) = maybe()?;
                }
            }
            return *q;
        }
        func early_cleanup_return() -> int? {
            let q = new int(0);
            with (let start = 1 => use(*q), let guard = 0 => return null) {
                drop q;
                q = maybe()?;
            }
        }
        func header() -> int? {
            let q = new int(0);
            drop q;
            with (let g = 0 => use(1), (q) = maybe()? => use(*q)) { use(2); }
            drop q;
            return 0;
        }
    """)
    assert [d.line for d in result.diagnostics if "TYP-0150" in d.message] == [13, 25]
    assert not has_error_code(result.diagnostics, "TYP-0062")


@pytest.mark.parametrize(("expression", "propagates"), [
    ("false && maybe()?", False),
    ("(false as bool) && maybe()?", False),
    ("(true == false) && maybe()?", False),
    ("(false != true) || maybe()?", False),
    ("(true as bool) && maybe()?", True),
    ("(true == gate) && maybe()?", True),
    ("(maybe()? == false) && false", True),
    ("true || maybe()?", False),
    ("(gate && !true) && maybe()?", False),
    ("!(gate || true) && maybe()?", False),
    ("true && maybe()?", True),
    ("false || maybe()?", True),
    ("gate && maybe()?", True),
    ("maybe()? || true", True),
    ("(false && maybe()?) || maybe()?", True),
])
def test_assignment_cleanup_short_circuit(analyze_single, expression, propagates):
    """Only reachable propagation lets cleanup see the dropped pointer."""
    result = analyze_single("main", f"""
        module main;
        func maybe() -> bool? {{ return null; }}
        func f(gate: bool) -> bool? {{
            let p = new int(0);
            let flag = false;
            with (let g = 0) {{
                drop p;
                flag = {expression};
                p = new int(1);
            }} cleanup {{
                drop p;
            }}
            return flag;
        }}
    """)
    if propagates:
        assert has_error_code(result.diagnostics, "TYP-0062"), result.diagnostics
    else:
        assert not result.has_errors(), result.diagnostics


@pytest.mark.parametrize(("exit_stmt", "read"), [
    ("break", "drop p;"),
    ("break", "let value = *p;"),
    ("continue", "let value = *p;"),
])
def test_with_overridden_return_liveness(analyze_single, exit_stmt, read):
    """The cleanup jump carries the state at the return through an inner loop."""
    result = analyze_single("main", f"""
        module main;
        func f(run: bool) -> int {{
            let p = new int(0);
            for (let i = 0; i < 2; i = i + 1) {{
                p = new int(1);
                with (let guard = 1) {{
                    while (run) {{
                        drop p;
                        return 1;
                    }}
                }} cleanup {{
                    {exit_stmt};
                }}
            }}
            {read}
            return 2;
        }}
    """)
    expected = "TYP-0062" if read == "drop p;" else "TYP-0150"
    assert [d.line for d in result.diagnostics if expected in d.message] == [16]


def test_with_return_replay_applies_inner_cleanup(analyze_single):
    """Only return paths run the inner revival before the outer break."""
    result = analyze_single("main", """
        module main;
        func f(run: bool) -> int {
            let p = new int(0);
            while (run) {
                with (let guard = 1 => break) {
                    while (run) {
                        with (let nested = 2) {
                            drop p;
                            return 1;
                        } cleanup {
                            p = new int(2);
                        }
                    }
                }
            }
            drop p;
            return 2;
        }
    """)
    assert not result.has_errors(), result.diagnostics


@pytest.mark.parametrize("binding", ["let g = 0", "let g: int = 0"])
def test_skipped_propagation_still_guards_header_declarations(analyze_single, binding):
    """The C branch needs a visible header local even when it cannot execute."""
    result = analyze_single("main", f"""
        module main;
        func maybe() -> bool? {{ return null; }}
        func f() -> bool? {{
            let p = new int(0);
            let flag = false;
            drop p;
            with (flag = false && maybe()?, {binding}, let optional = maybe()) {{
                p = new int(1);
            }} cleanup {{
                let x = g;
                let y = optional;
                drop p;
            }}
            return flag;
        }}
    """)
    assert [d.line for d in result.diagnostics if "TYP-0156" in d.message] == [11]
    assert not has_error_code(result.diagnostics, "TYP-0062")


@pytest.mark.parametrize("operand, errors", [("sizeof(maybe()?)", 0), ("identity(maybe()?)", 1)])
def test_cleanup_propagation_requires_evaluation(analyze_single, operand, errors):
    """Only evaluated calls can leave before the pointer is revived."""
    result = analyze_single("main", f"""
        module main;
        func maybe() -> int? {{ return null; }}
        func identity(n: int) -> int {{ return n; }}
        func f() -> int? {{
            let p = new int(0);
            with (let guard = 0 => identity(*p)) {{
                drop p;
                let n = {operand};
                p = new int(1);
            }}
            drop p;
            return 0;
        }}
    """)
    assert [d.line for d in result.diagnostics if "TYP-0150" in d.message] == [7] * errors
    assert len(result.diagnostics) == errors


@pytest.mark.parametrize("action, declaration", [
    ("use(later)", "let later = maybe()?"),
    ("later = 71", "let later = maybe()?"),
    ("later = null", "let later: int? = maybe()?"),
    ("drop later", "let later = new int(maybe()?)"),
])
def test_partial_cleanup_cannot_use_skipped_header(analyze_single, action, declaration):
    """A missing header slot must never select the outer local."""
    result = analyze_single("main", f"""
        module main;
        func maybe() -> int? {{ return null; }}
        func use(n: int) {{}}
        func f() -> int? {{
            let later = 37;
            with (let first = 1 => {action}, {declaration} => null) {{}}
            return later;
        }}
    """)
    assert [d.line for d in result.diagnostics if "TYP-0156" in d.message] == [7]
    assert all("TYP-0156" in d.message or "TYP-0021" in d.message for d in result.diagnostics)


def test_skipped_header_binding_hides_dropped_outer_local(analyze_single):
    """A skipped header declaration still hides the dropped outer pointer."""
    result = analyze_single("main", """
        module main;
        func maybe() -> int? { return null; }
        func f() -> int? {
            let p = new int(0);
            drop p;
            with (let first = 0 => drop p, let p = new int(maybe()?) => null) {}
            return 0;
        }
    """)
    assert [d.line for d in result.diagnostics if "TYP-0156" in d.message] == [7]
    assert all("TYP-0156" in d.message or "TYP-0021" in d.message for d in result.diagnostics)


def test_unevaluated_header_and_completed_inline_bindings(analyze_single):
    """An intrinsic cannot skip a later declaration, and a cleanup local can shadow an absent one."""
    result = analyze_single("main", """
        module main;
        func maybe() -> int? { return null; }
        func use(n: int) {}
        func f() -> int? {
            with (let n = sizeof(maybe()?), let later = 1) {} cleanup { use(later); }
            with (let first = 1 => use(later),
                  let next = 2 => let later = first,
                  let later = maybe()? => null) {}
            with (let first = 1 => use(later), return 0 => return 1, let later = 2 => null) {}
        }
    """)
    assert not result.has_errors(), result.diagnostics


@pytest.mark.parametrize("operand, errors", [
    ("sizeof(later)", 0),
    ("sizeof(later + 1)", 0),
    ("sizeof(later) + later", 1),
])
def test_cleanup_type_query_needs_no_header_storage(analyze_single, operand, errors):
    """Only evaluated references need a completed header declaration.

    Args:
        analyze_single: Stage 1 analysis fixture.
        operand: Cleanup expression to check.
        errors: Expected number of skipped-binding diagnostics.
    """
    result = analyze_single("main", f"""
        module main;
        func f(v: int?) -> int? {{
            let seen = 0;
            with (let a = 0 => seen = {operand}, let later = v? => null) {{}}
            with (let first = v?, let later = 1) {{}} cleanup {{
                seen = sizeof(later);
            }}
            return seen;
        }}
    """)
    assert [d.line for d in result.diagnostics if "TYP-0156" in d.message] == [5] * errors
    assert len(result.diagnostics) == errors


@pytest.mark.parametrize("cleanup, update, error", [
    ("break", "seen = *p", None),
    ("return", "seen = *p", None),
    ("null", "seen = *p", "TYP-0150"),
    ("continue", "seen = *p", "TYP-0150"),
    ("break", "seen = true", "TYP-0311"),
    ("continue", "seen = true", "TYP-0311"),
    ("continue", "seen = sizeof(*p)", None),
    ("break", "seen = sizeof(*p)", None),
])
def test_cleanup_controls_update_liveness(analyze_single, cleanup, update, error):
    """A dead update still receives ordinary type checks.

    Args:
        analyze_single: Stage 1 analysis fixture.
        cleanup: Inline cleanup statement that handles the pending continue.
        update: Loop step to check.
        error: Expected diagnostic code, or None for success.
    """
    result = analyze_single("main", f"""
        module main;
        func f() {{
            let seen = 0;
            let p = new int(0);
            drop p;
            for (let i = 0; i < 1; {update}) {{
                with (let guard = 0 => {cleanup}) {{ continue; }}
            }}
        }}
    """)
    if error is None:
        assert not result.has_errors(), result.diagnostics
    else:
        assert [d.line for d in result.diagnostics if error in d.message] == [7]


def test_unreachable_for_update_has_no_cleanup_exit(analyze_single):
    """The return update cannot run after an unconditional break."""
    result = analyze_single("main", """
        module main;
        func f(run: bool) -> int {
            let p = new int(0);
            while (run) {
                with (let guard = 1 => break) {
                    for (let i = 0; i < 1; return 1) {
                        drop p;
                        break;
                    }
                    p = new int(1);
                }
            }
            drop p;
            return 2;
        }
    """)
    assert not result.has_errors(), result.diagnostics


def test_with_only_return_paths_has_no_fallthrough_state(analyze_single):
    """Both returns revive p, so cleanup never sees the state before the if."""
    result = analyze_single("main", """
        module main;
        func f(run: bool, choose: bool) -> int {
            let p = new int(0);
            while (run) {
                with (let guard = 1 => break) {
                    drop p;
                    if (choose) {
                        p = new int(1);
                        return 1;
                    } else {
                        p = new int(2);
                        return 2;
                    }
                }
            }
            drop p;
            return 3;
        }
    """)
    assert not result.has_errors(), result.diagnostics


def test_with_header_return_skips_body_exits(analyze_single):
    """A return in the unreachable body cannot reach the outer cleanup."""
    result = analyze_single("main", """
        module main;
        func f(run: bool) -> int {
            let p = new int(0);
            while (run) {
                with (let guard = 1 => break) {
                    while (run) {
                        with (return 1 => null) {
                            drop p;
                            return 2;
                            return 3;
                        }
                    }
                }
            }
            drop p;
            return 3;
        }
    """)
    assert not result.has_errors(), result.diagnostics
    assert [d.message[:10] for d in result.diagnostics] == ["[TYP-0030]"]


@pytest.mark.parametrize(("module", "count"), [
    ("typing_with_propagation", 22),
    ("typing_with_jump_err", 27),
    ("typing_with_jump_ok", 5),
    ("typing_with_replay_err", 15),
    ("typing_with_replay_ok", 6),
    ("typing_with_prefix_err", 19),
    ("typing_with_prefix_ok", 19),
])
def test_with_cleanup_paths(analyze_single, stage1_root, module, count):
    """Only marked errors and shadow warnings should occur on cleanup paths."""
    fixture = stage1_root.parent / "stage2_l0/tests/fixtures/typing" / f"{module}.l0"
    source = fixture.read_text(encoding="utf-8")
    expected = [(i, line.partition("// ")[2]) for i, line in enumerate(source.splitlines(), 1) if "// TYP-" in line]
    result = analyze_single(module, source)
    assert len(result.diagnostics) == len(expected) == count, result.diagnostics
    for diagnostic, (line, code) in zip(sorted(result.diagnostics, key=lambda d: d.line), expected):
        assert diagnostic.line == line and f"[{code}]" in diagnostic.message, diagnostic
        assert diagnostic.kind == ("warning" if code in ("TYP-0021", "TYP-0025") else "error")


@pytest.mark.parametrize("operand, errors", [
    ("sizeof(*p)", []),
    ("sizeof(sizeof(*p))", []),
    ("sizeof(*p) + *p", ["TYP-0150"]),
    ("sizeof(*p + true)", ["TYP-0170"]),
])
def test_query_after_drop(analyze_single, operand, errors):
    """Type-only operands retain type errors and leave sibling value uses intact."""
    result = analyze_single("main", f"""
        module main;
        func probe() -> int {{
            let p = new int(0);
            drop p;
            return {operand};
        }}
    """)
    assert [d.message[1:9] for d in result.diagnostics] == errors


def test_liveness_join_is_order_independent_and_stable(analyze_single):
    """Replay a settled join without changing any input binding state."""
    state = CheckerState(analyze_single("main", "module main; func f() {}"))
    left = [{"p": True, "q": False}]
    right = [{"p": False, "q": True}]
    joined = state._meet_alive_state(left, right)
    assert joined == state._meet_alive_state(right, left) == [{"p": False, "q": False}]
    assert state._meet_alive_state(joined, left, right) == joined
    assert left[0]["p"] and right[0]["q"]


@pytest.mark.parametrize("op", ["&&", "||"])
@pytest.mark.parametrize("terms", [16, 32, 64])
def test_boolean_proof_work(analyze_single, monkeypatch, op, terms):
    """Bound actual visits and repeat an unknown request in each prefix."""
    visits = []
    compute = ExpressionLiveness._compute_known_bool

    def record(self, expr):
        visits.append((self, expr))
        return compute(self, expr)

    monkeypatch.setattr(ExpressionLiveness, "_compute_known_bool", record)
    chain = f" {op} ".join(["a"] * terms)
    result = analyze_single("main", f"""
        module main;
        func f(a: bool) -> bool {{
            let ok = true;
            with (let x = 1 => ok = {chain}) {{}}
            return ok;
        }}
    """)
    assert not result.has_errors()
    assert len(visits) == 2 * terms - 3
    checker, gate = visits[-1]
    assert result.known_bools[id(gate)] is None
    assert checker._known_bool(gate) is None
    assert len(visits) == 2 * terms - 3

    first, second = CleanupExpressionContext(), CleanupExpressionContext()
    for prefix in (first, second, second, first):
        with result.cleanup_expression_context(prefix):
            assert checker._known_bool(gate) is None
            assert prefix.known_bools[id(gate)] is None
    assert len(visits) == 2 * terms - 1
