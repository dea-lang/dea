# ADR-0071: Integer Conversion Intrinsics

- Decision date: 2026-12-27
- Last edited: 2026-12-27
- Status: Accepted

## Context

An explicit integer conversion can panic. Callers that need to validate an input, propagate failure or clamp to a limit
would otherwise have to reconstruct the conversion rules. Comparisons against a rounded floating-point version of an
integer maximum can admit an out-of-range value.

## Decision

Provide three compiler intrinsics in the virtual prelude. Each accepts a numeric value and an integer type, including
visible transparent aliases. Evaluate the value once at its own precision. The type argument has no runtime effect.

- `dea::fits(x, T)` returns whether the conversion succeeds.
- `dea::try_cast(x, T)` returns a present `T?` on success and `null` on failure.
- `dea::saturate(x, T)` returns the converted value on success. Below or above range, including infinities, it returns
  the corresponding endpoint of `T`. For NaN it returns zero.

An integer succeeds if its original value is in range. A real must be finite and its truncation toward zero must be in
range. These rules apply in all check modes. The intrinsics do not panic on conversion failure. Failures while
evaluating the operand still propagate.

## Rationale

One rule makes `fits(x, T)` agree with the presence of `try_cast(x, T)` and the success of a checked runtime cast.
Truncation allows fractional inputs such as `-0.75` to produce unsigned zero. Saturating directly to the destination
avoids losing high bits or changing sign through an intermediate integer.

## Consequences

The intrinsics follow ordinary prelude shadowing and remain accessible through `dea::`. A real cast to a nullable
integer remains invalid. Use `try_cast` to recover from conversion failure or wrap an already checked integer for a
nullable result. The intrinsic calls are outside the constant initializer subset.

## Related Plans

- [l1/work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md][conversions]

## Current Docs

- [l1/docs/reference/design-decisions.md][design]
- [l1/docs/reference/grammar.md][grammar]
- [l1/docs/reference/c-backend-design.md][backend]

[backend]: ../reference/c-backend-design.md
[conversions]: ../../work/plans/features/closed/2026-12-27-checked-integer-conversions-and-intrinsics-noref.md
[design]: ../reference/design-decisions.md
[grammar]: ../reference/grammar.md
