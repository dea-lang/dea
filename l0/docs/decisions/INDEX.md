# L0 ADR Index

| ADR                                                                  | Title                                                  | Status   |
| -------------------------------------------------------------------- | ------------------------------------------------------ | -------- |
| [0001](0001-foundational-language-contract.md)                       | Foundational L0 Language Contract                      | Accepted |
| [0002](0002-pointer-model-no-address-of.md)                          | Pointer Model and No Address-of                        | Accepted |
| [0003](0003-integer-model.md)                                        | Integer Model                                          | Accepted |
| [0004](0004-enum-tagged-union-model.md)                              | Enum and Tagged-Union Model                            | Accepted |
| [0005](0005-extern-func-ffi-boundary.md)                             | `extern func` and the FFI Boundary                     | Accepted |
| [0006](0006-module-system-and-imports.md)                            | Module System and Import Semantics                     | Accepted |
| [0007](0007-nullability-and-casts.md)                                | Nullability and Casts                                  | Accepted |
| [0008](0008-arc-ownership-model.md)                                  | ARC Ownership Model                                    | Accepted |
| [0009](0009-string-value-semantics.md)                               | ARC String Value Contract                              | Accepted |
| [0010](0010-with-statement-cleanup.md)                               | `with` Statement and Deterministic Cleanup             | Accepted |
| [0011](0011-c-emission-strategy.md)                                  | C Emission Strategy                                    | Accepted |
| [0012](0012-name-disambiguation.md)                                  | Name Disambiguation via Qualified References           | Accepted |
| [0013](0013-comparison-operator-scope.md)                            | Comparison Operator Scope                              | Accepted |
| [0014](0014-bootstrap-self-hosting-strategy.md)                      | Bootstrap and Self-Hosting Strategy                    | Accepted |
| [0015](0015-stdlib-module-boundaries.md)                             | Stdlib Module Boundaries                               | Accepted |
| [0016](0016-string-value-operators.md)                               | String Value Operators                                 | Accepted |
| [0017](0017-release-identity-integrity-and-immutable-publication.md) | Release Identity, Integrity, and Immutable Publication | Accepted |
| [0018](0018-safe-standard-stream-byte-io.md)                         | Safe Standard-Stream Byte I/O                          | Accepted |
| [0019](0019-stage2-ast-and-parser-ownership.md)                      | Stage 2 AST and Parser Ownership                       | Accepted |
| [0020](0020-stage2-driver-and-host-process-boundary.md)              | Stage 2 Driver and Host-Process Boundary               | Accepted |
| [0021](0021-supported-host-and-release-tiers.md)                     | Supported Host, Toolchain, and Release Tiers           | Accepted |
| [0022](0022-time-model-and-runtime-boundary.md)                      | Time Model and Runtime Boundary                        | Accepted |
| [0023](0023-toolchain-installation-and-distribution-layout.md)       | Toolchain Installation and Distribution Layout         | Accepted |
| [0024](0024-filesystem-metadata-and-file-read-abi.md)                | Filesystem Metadata and File-Read ABI                  | Accepted |
| [0025](0025-runtime-trace-source-provenance.md)                      | Runtime Trace Source Provenance                        | Accepted |
| [0026](0026-stage2-semantic-result-and-pass-ordering.md)             | Stage 2 Semantic Result and Pass Ordering              | Accepted |
| [0027](0027-public-c-runtime-header.md)                              | Public C Runtime Header                                | Accepted |
| [0028](0028-module-scope-intrinsic-names.md)                         | Module-Scope Reservation of Intrinsic Names            | Accepted |
| [0029](0029-duplicate-binding-recovery.md)                           | Duplicate Binding Recovery                             | Accepted |
| [0030](0030-semantic-error-recovery.md)                              | Semantic Error Recovery by Dependency                  | Accepted |
| [0031](0031-inline-layout-cycles.md)                                 | Inline Layout Cycle Diagnostics                        | Accepted |
