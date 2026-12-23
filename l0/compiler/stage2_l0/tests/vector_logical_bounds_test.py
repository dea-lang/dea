#!/usr/bin/env python3
#
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 gwz
#

"""Logical vector and Stage 2 token-vector bounds regressions."""

from __future__ import annotations

from vector_test_support import check_vector_program
from test_runner_common import STAGE2_COMPILER_SUPPORT_SOURCE


VECTOR_BOUNDS_MESSAGE = "Index out of bounds in vector access"


def require_bounds_failure(
    module_name: str,
    body: str,
    *,
    imports: str = "import std.vector;",
    project_roots: tuple[str, ...] = (),
) -> None:
    """Require one source module to fail at the vector logical boundary."""

    options = ["--c-source", STAGE2_COMPILER_SUPPORT_SOURCE]
    for root in project_roots:
        options.extend(["--project-root", root])
    check_vector_program(
        module_name,
        f"""
        module {module_name};

        {imports}

        func main() -> int {{
            {body}
            return 0;
        }}
        """,
        options,
        VECTOR_BOUNDS_MESSAGE,
    )


def test_vector_bounds() -> None:
    """Exercise logical bounds independently of backing-array capacity."""

    cases = {
        "vector_empty_check": """
            let vec = vec_create(sizeof(int), 4);
            vec_check(vec, 0);
        """,
        "string_vector_remove_after_clear": """
            let words = sv_create(1);
            sv_push(words, "first");
            sv_clear(words);
            sv_remove_last(words);
        """,
        "vector_negative_get": """
            let vec = vec_create(sizeof(int), 4);
            vec_push_int(vec, 7);
            vec_get(vec, -1);
        """,
        "vector_at_length_get": """
            let vec = vec_create(sizeof(int), 8);
            vec_push_int(vec, 7);
            vec_get(vec, 1);
        """,
        "vector_cleared_get": """
            let vec = vec_create(sizeof(int), 4);
            vec_push_int(vec, 7);
            vec_clear(vec);
            vec_get(vec, 0);
        """,
        "vector_over_reserved_get": """
            let vec = vec_create(sizeof(int), 1);
            vec_reserve(vec, 64);
            vec_get(vec, 0);
        """,
        "vector_over_reserved_zap": """
            let vec = vec_create(sizeof(int), 1);
            vec_reserve(vec, 64);
            vec_zap(vec, 0);
        """,
    }
    for module_name, body in cases.items():
        require_bounds_failure(module_name, body)


def test_token_vector_bounds() -> None:
    """Exercise Stage 2 token access through the shared vector invariant."""

    imports = """
        import std.vector;
        import tokens;
    """
    cases = {
        "token_vector_empty_get": """
            let tv = tv_create();
            tv_get(tv, 0);
        """,
        "token_vector_at_length_get": """
            let tv = tv_create();
            tv_push(tv, Token(TT_EOF, 0, 1, 1));
            tv_get(tv, 1);
        """,
        "token_vector_cleared_get": """
            let tv = tv_create();
            tv_push(tv, Token(TT_EOF, 0, 1, 1));
            vec_clear(tv.vec);
            tv_get(tv, 0);
        """,
        "token_vector_over_reserved_get": """
            let tv = tv_create();
            vec_reserve(tv.vec, 64);
            tv_get(tv, 0);
        """,
    }
    for module_name, body in cases.items():
        require_bounds_failure(
            module_name,
            body,
            imports=imports,
            project_roots=("compiler/stage2_l0/src",),
        )


def main() -> int:
    test_vector_bounds()
    test_token_vector_bounds()
    print("vector_logical_bounds_test: all tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
