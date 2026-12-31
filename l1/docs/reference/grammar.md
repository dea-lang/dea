# Dea/L<sub>1</sub> Grammar

Version: 2026-12-31

The following is the formal grammar for level 1 of the Dea programming language (Dea/L<sub>1</sub>) in EBNF style. This
describes the concrete syntax that lexers and parsers should accept.

## 1. Lexical structure

### 1.1 Identifiers

```ebnf
Ident           ::=     Letter (Letter | Digit | "_")*

Letter          ::=     "A".."Z" | "a".."z" | "_"
Digit           ::=     "0".."9"
BinDigit        ::=     "0" | "1"
OctDigit        ::=     "0".."7"
HexDigit        ::=     "0".."9" | "A".."F" | "a".."f"
```

`Ident` is ASCII-only. `Letter` and `Digit` are limited to the ranges shown above; non-ASCII Unicode characters are not
part of identifiers even though Dea source files are UTF-8. See
[docs/specs/language/source-text-and-language-vocabulary.md](../../../docs/specs/language/source-text-and-language-vocabulary.md).

### 1.2 Literals

```ebnf
IntLiteral          ::=     ( "-" )? Digit+
                      |     ( "-" )? "0b" BinDigit+
                      |     ( "-" )? "0o" OctDigit+
                      |     ( "-" )? "0x" HexDigit+

BoolLiteral         ::=     "true" | "false"

FloatLiteral        ::=     ( "-" )? Digit+ "." Digit+ ( ExponentPart )? ( TypeSuffix )?
                      |     ( "-" )? Digit+ ExponentPart ( FTypeSuffix )?
ExponentPart        ::=     ( "e" | "E" ) ( "+" | "-" )? Digit+
FTypeSuffix         ::=     "f" | "F"

ByteLiteral         ::=     "'" SingleByteChar "'"
SingleByteChar      ::=     '\' EscapedChar
                      |     any character except '\', "'" or newline (* must fit in one byte *)

StringLiteral       ::=     '"' StringChar* '"'
StringChar          ::=     '\' EscapedChar
                      |     any character except '\', '"' or newline (* multi-byte UTF-8 allowed *)

Oct1to3             ::=     OctDigit ( OctDigit ( OctDigit )? )?
Hex4                ::=     HexDigit HexDigit HexDigit HexDigit
Hex8                ::=     Hex4 Hex4
EscapedChar         ::=     '"' | '\' | 'n' | 't' | 'r' | "'" | Oct1to3
                      |     'u' Hex4 | 'U' Hex8 | 'x' HexDigit HexDigit*
```

String literal payload text may contain Unicode characters encoded as UTF-8, subject to the delimiter and escape rules
above. Comments may also contain Unicode text valid under the source encoding. Outside those free-text regions, the
language vocabulary remains ASCII-only.

Within a string, `\xH+`, `\uHHHH`, and `\UHHHHHHHH` denote one Unicode scalar value and contribute its UTF-8 bytes.
Surrogates and values above `U+10FFFF` are invalid. An octal escape denotes one raw byte from `0` through `255` instead
of a Unicode scalar, so raw UTF-8 and equivalent scalar escapes have the same value while octal escapes remain
byte-oriented.

Note: ambiguity between `-` as a unary operator and as part of a negative literal is resolved in context by the lexer.

### 1.3 Keywords

Reserved words (not valid as identifiers):

```text
module export import from func struct enum type extern let const
return match case if else while for break continue in with cleanup
true false null as new drop void bool string
byte tiny short int long ushort uint ulong float double
```

Builtin type names such as `void`, `bool`, `string`, `byte`, `tiny`, `short`, `int`, `long`, `ushort`, `uint`, `ulong`,
`float`, and `double` are reserved. The grammar is prescriptive here and may intentionally lead the current bootstrap
implementation. In addition, `in` remains reserved for a future extension.

### 1.4 Symbols / operators

```text
{ } ( ) [ ] ; , : . ::
-> => 
= == != < <= > >=
+ - * / %
&& || !
& | ^ ~ << >>
?   (* nullable type suffix or postfix null propagation operator *)
```

Note: the current bootstrap implementation uses `&` only as the binary bitwise-AND operator. No forward-looking design
decision has been made yet on whether prefix address-of will become part of the L<sub>1</sub> language surface. Postfix
indexing accepts a builtin integer operand. Fixed arrays and slices check the full index against the length before
converting to an `int` offset or accessing an element. The raw-pointer form `ptr[index]` requires an unsafe context and
a sized non-`void` pointee type. Its offset must fit `int` in every mode. Checked builds validate the pointer. Basic
builds keep exact-base validation and hash-miss overflow and alignment checks. Unchecked builds omit pointer validation.

### 1.5 Special identifier `_`

The single identifier `_` is tokenized as a dedicated `UNDERSCORE` token and used only as the wildcard pattern. It is
not a normal Ident in patterns.

Line comments: `// ...` until end of line. Whitespace: spaces, tabs, newlines, carriage returns are skipped.

## 2. Top-level structure

One file corresponds to one module, path names are dot-separated.

```ebnf
CompilationUnit     ::=     ModuleDecl ExportDecl? ImportDecl* TopLevelDecl*

ModuleDecl          ::=     "module" ModulePath ";"

ExportDecl          ::=     "export" "*" ";"
                      |     "export" ExportList ";"

ImportDecl          ::=     "import" ModulePath ";"
                      |     "import" ModulePath "as" Ident ";"
                      |     "import" IdentList "from" ModulePath ";"

ModulePath          ::=     Ident ("." Ident)*

IdentList           ::=     Ident ("," Ident)*

ExportList          ::=     ExportItem ("," ExportItem)*

ExportItem          ::=     Ident
                      |     "opaque" "{" IdentList "}"
```

`Ident` here is the module name component (no hierarchical packages in L<sub>1</sub> beyond dot-separated modules). This
implies each module path component must be a valid identifier; hyphens and leading digits are not valid.

Semantic notes:

- `export *;` exports every top-level symbol transparently, including names beginning with `_`. `export a, b;` exports
  only the named top-level symbols transparently. `export opaque { T };` exports a struct or enum name while hiding its
  layout; `opaque` must be followed by a non-empty brace-delimited identifier list, and bare `{ ... }` is not an export
  grouping form. If no export manifest is present, all top-level names except `_`-prefixed names are exported
  transparently. Enum variants are not top-level export items: a transparent enum exposes all of its variants, while an
  opaque or unexported enum exposes none.
- Plain `import module.path;` opens the imported module's export set into the current module and permits
  `module.path::name` lookup. `import module.path as alias;` binds only the `alias::name` namespace.
  `import a, b from module.path;` binds only the named exports as unqualified imports.
- Intrinsic availability and the implicit `dea` prelude are semantic behavior, not grammar extensions. See
  `design-decisions.md` for the current prelude/import rules.

## 3. Top-level declarations

```ebnf
TopLevelDecl        ::=     FunctionDecl
                      |     UnsafeFunctionDecl
                      |     StructDecl
                      |     EnumDecl
                      |     TypeAliasDecl
                      |     ExternFuncDecl
                      |     LetDecl
                      |     ConstDecl
```

### 3.1 Functions

```ebnf
FunctionDecl        ::=     "func" Ident "(" ParamList? ")" "->" Type Block
UnsafeFunctionDecl  ::=     "unsafe" ( "func" Ident "(" ParamList? ")" "->" Type Block
                                     | "extern" "func" Ident "(" ParamList? ")" "->" Type ";" )

ParamList           ::=     Param ("," Param)*
Param               ::=     Ident ":" Type ( "..." )?
```

### 3.2 Extern functions

```ebnf
ExternFuncDecl      ::=     "extern" "func" Ident "(" ParamList? ")" "->" Type ";"
```

Extern functions have no body; they declare functions implemented in the runtime.

### 3.3 Structs

```ebnf
StructDecl      ::=     "struct" Ident "{" FieldDecl* "}"

FieldDecl       ::=     Ident ":" Type ";"
```

### 3.4 Enums (sum types)

```ebnf
EnumDecl                ::=     "enum" Ident "{" EnumVariantDecl* "}"

EnumVariantDecl         ::=     Ident VariantFields? ";"

VariantFields           ::=     "(" VariantFieldList? ")"
VariantFieldList        ::=     VariantField ("," VariantField)*

VariantField            ::=     Ident ":" Type
```

Each variant may have zero or more named payload fields.

### 3.5 Type aliases

```ebnf
TypeAliasDecl ::= "type" Ident "=" Type ";"
```

Used for things like `type RawPtr = void*;`.

### 3.6 Top-level bindings

```ebnf
LetDecl             ::=     "let" Ident ( ":" Type )? "=" Expr ";"

ConstDecl           ::=     "const" Ident ":" Type "=" Expr ";"
```

`const` is currently top-level only. Block-local `let` exists; block-local `const` is not part of the current accepted
syntax.

The compile-time initializer subset includes primitive literals, constant aggregate constructors, visible scalar `const`
references, supported scalar operators, and selected scalar casts. 32-bit `int` arithmetic folds only when the result is
representable; overflow, invalid shifts, and divide/modulo by zero are non-evaluable. `&&` and `||` short-circuit during
const evaluation. Cast folding supports all builtin integer types with exact target-range checking, `float` to/from
`double`, and identity casts for `bool` and `string`. Integer/real cross-casts, nullable casts, pointer casts, and
aggregate casts remain runtime-only or unsupported in `const` initializers. The conversion intrinsics are runtime calls.
An eligible integer literal in a real context rounds directly to that precision. Real constants retain the rounding of
each literal, narrowing cast and widening step, including overflow to signed infinity.

Unary `-` and `~` fold at the operand's full integer width. For example, given `const high: long = 2147483648;`, `-high`
folds to `-2147483648` and `~high` to `-2147483649`. Negating a signed type's minimum overflows, even if a later
conversion would widen the result.

## 4. Types

L<sub>1</sub> has simple named types, function pointer types, and source-ordered pointer, nullable, and fixed-size array
suffixes.

```ebnf
Type                ::=     UnsuffixedType TypeSuffix*

UnsuffixedType      ::=     SimpleType
                      |     FuncPointerType
                      |     "(" FuncPointerType ")"     (* useful before nullable suffixes *)
SimpleType          ::=     QualifiedIdent
FuncPointerType     ::=     ( "unsafe" )? "func" "(" TypeList? ")" "->" Type
TypeList            ::=     Type ("," Type)* ( "..." )?
TypeSuffix          ::=     PointerSuffix | ArraySuffix | SliceSuffix | NullableSuffix
PointerSuffix       ::=     "*"
ArraySuffix         ::=     "[" ConstIntExpr "]"
SliceSuffix         ::=     "[" "]"
NullableSuffix      ::=     "?"     (* applies to the preceding type syntactically *)

QualifiedIdent      ::=     Ident
                      |     ModulePath "::" Ident
                      |     ModulePath "::" Ident ( "::" Ident )+   (* parsed, rejected semantically *)
ConstIntExpr        ::=     IntLiteral | QualifiedIdent
```

Note: multi-segment `::` paths (e.g. `color::Color::Red`) are consumed by the parser to avoid confusing leftover-token
errors, but are rejected during semantic analysis with a diagnostic suggesting the correct single-`::` form.

A fixed-size array length must resolve to a positive compile-time `int`. The brackets accept an integer literal or the
name of a visible top-level `const` of type `int`. The name may be qualified, as in `int[dims::WIDTH]`.

For example, given `const N: int = 3;` and `const WIDTH: int = N + 1;`, `int[WIDTH]` has four elements. The addition
belongs in the constant initializer. The parser rejects `int[N + 1]`.

Scalar constant initializers support checked 32-bit `int` arithmetic, bitwise and shift operators over non-negative
32-bit `int` values, short-circuit boolean operators, scalar equality and comparison, and selected scalar casts. A
folded integer binary expression retains the common integer type of its operands. Typed unsigned addition and
subtraction check the full promoted range. Negation and complement use the resulting width. Comparisons cover the full
range of compatible typed integers, including `ulong`.

Examples (all syntactically valid types in L<sub>1</sub>):

- `string`
- `Expr*`
- `Expr**`
- `int[3]`
- `int*[2]`
- `int[2]*`
- `int[2][3]`
- `int[]`
- `int*[]`
- `int?[]`
- `int?`
- `int?*`
- `int??`
- `Expr*?`
- `Expr*??`
- `func(int, bool) -> int`
- `unsafe func(byte*) -> int`
- `(func() -> void)?`
- `func(int, string...) -> int`

Adjacent array suffixes preserve source-order dimensions. For example, `int[2][3]` is two rows of three `int` values.
The type checker enforces semantic rules such as when `?` is allowed.

The empty-bracket suffix `[]` is a slice type `T[]`: a non-owning view over contiguous `T` storage. The initial slice
surface supports `T[]`, `T*[]`, and `T?[]`. Nullable-after-slice (`T[]?`) and pointer-after-slice (`T[]*`) are rejected
in the type checker because they would weaken the non-owning escape restrictions. The same prohibition follows arrays
and aliases, including `T[][N]?` and `T[][N]*`. Callable parameter slices remain legal; callable results containing
slices do not. The inferred-length array suffix `[_]` is reserved for future use and is rejected by the parser; it is
never treated as `T[]`.

Type suffixes apply left-to-right and build an ordered constructor stack. `T?*` is a pointer to an optional `T`; `T*?`
is an optional pointer to `T`; `T??` is an optional optional `T` and is not collapsed by the type system. `void*` is
valid, but `void?` and `void?*` are rejected because `void` is not a value object.

A trailing `...` is accepted only on the final function declaration or function-type parameter. `name: T...` gives
`name` the effective callee-side type `T[]`, while the variadic marker remains part of the function type identity.
Variadic `extern func` declarations are rejected; this syntax defines L1 variadics, not C ABI varargs.

### Mutable pointer conversions

**Copying a value can convert it. Copying an address leaves the stored value unchanged.** Every writable typed alias
must agree on the type of the object it points to. This rule is called *invariance*.

For example, if `bytes` has type `byte*`, then `let n: int = *bytes;` reads a byte and widens the copy. Assigning
`bytes` to an `int*` would let a caller write an entire integer into the byte's storage.

#### Why an optional pointer slot is different

This program intentionally fails to compile. The compiler rejects the declaration of `writable` with `TYP-0310`, even if
the following store is removed.

```text
module slotprobe;

type Ptr = int*;
type Maybe = Ptr?;

func main() -> int {
    let n = new int(7);
    let slot = new Ptr(n);
    let writable: Maybe* = slot;  // Rejected here.
    *writable = null;
    drop slot;
    drop n;
    return 0;
}
```

Both pointers would refer to the same slot. Through `writable`, storing `null` would be legal. Through `slot`, reading
`*slot` would still promise a non-null `int*`. Even fully checked execution could miss this violation. The slot is live,
writable, aligned and large enough for a pointer. Address checks cannot tell whether that pointer may be null.

To make an independent optional copy, replace the declaration and store with these two lines:

```text
    let copy: Maybe = *slot;
    copy = null;
```

Clearing `copy` leaves `*slot` pointing to `n`. If the slot itself must accept null, allocate it with
`let slot = new Maybe(n);` so every alias sees the same optional type.

#### Conversion rules

Assignments and explicit casts between typed pointers require identical pointee types after resolving aliases. Equality
includes nominal type identity and every nested pointer and optional layer. In L1, array lengths and complete function
signatures also participate in equality. The table uses `Ptr` and `Maybe` from the example above.

| From     | To       | Allowed? | Reason                                                 |
| -------- | -------- | -------- | ------------------------------------------------------ |
| `byte`   | `int`    | Yes      | The copied value widens.                               |
| `byte*`  | `int*`   | No       | The stored numeric types differ.                       |
| `int*`   | `int*?`  | Yes      | The copy of the pointer gains an outer optional layer. |
| `Ptr*`   | `int**`  | Yes      | The alias resolves to the same type.                   |
| `Ptr*`   | `Maybe*` | No       | Only the destination slot would accept null.           |
| `int**`  | `void*`  | Yes      | The address passes directly to a raw pointer.          |
| `void*`  | `int**`  | Explicit | Use `as int**` in an unsafe context.                   |
| `int**`  | `void**` | No       | The stored pointer types differ.                       |
| `void**` | `int**`  | No       | The same restriction applies in reverse.               |

L1 also rejects `int[2]*` to `int[3]*` because the stored array lengths differ. A pointer to a `func(int) -> int` slot
cannot become a pointer to a `func(long) -> int` slot because their function signatures differ.

#### The raw pointer boundary

The `void*` exception applies only to the address being converted. A `void**` points to a slot that stores a `void*`, so
the exception does not apply to that slot's contents.

Erasing `T*` to `void*` is implicit. Recovering a typed pointer requires an explicit `as T*` cast, including through
aliases, function results and constructor arguments. An expected type never supplies the cast. Erasing `T*?` to `void*?`
preserves absence. For `raw: void*?`, `raw as T*?` preserves absence and `raw as T*` checks presence before recovery.
With the alias `Maybe = Ptr?` above, `raw as Maybe?` adds a present outer optional even when the pointer inside it is
absent.

L1 requires an unsafe context at the cast. With the original `slot` above, the following block recovers its type.

```dea
let raw: void* = slot;
unsafe {
    let restored = raw as Ptr*;
    **restored = 42;
}
```

The compiler cannot prove that the selected type matches the original storage. For example, recovering the same address
as `Maybe*` would allow writing null into the original non-null slot.

Before dereferencing a recovered pointer, ensure the storage is live, suitably aligned, large enough and valid for the
recovered type. A raw conversion transfers no ownership. See
[l1/docs/reference/ownership.md](ownership.md#raw-and-foreign-memory-boundaries).

### Nested optional construction

Adding optional layers constructs present outer values around the complete source, including its existing absence
states. This applies to already optional pointers, strings and aggregates. For aliases `One = string?`, `Two = One?` and
`Three = Two?`, `value as Three` preserves the `One` payload inside two new present layers. Evaluate the source once,
retain borrowed ARC contents in their natural type and transfer owned temporary contents into the new wrappers.

### Explicit optional unwrap with conversion

An explicit cast from `T?` to a non-optional type removes one optional layer. The compiler checks presence before
extracting the payload and applying the permitted conversion, including explicit pointer recovery. For example,
`byte? as int` unwraps and widens a present byte, while `int*? as void*` unwraps and converts a present pointer to a raw
pointer. An absent operand fails with `unwrap of empty optional` in every runtime mode. The operand is evaluated once.
The same presence check applies to optional function pointers.

A cast from `byte?` to `int?` keeps the optional layer. It widens a present byte and preserves absence. Converting a
`T?` value to a non-optional destination never silently turns absence into a value, including at the raw pointer
boundary. Only conversions allowed for the extracted payload are available after an unwrap. Incompatible pointer types
still follow the mutable pointer rules above. The compiler reports `TYP-0701` for a provably empty pointer or function
pointer unwrap and `TYP-0230` for an invalid payload conversion.

## 5. Blocks and statements

```ebnf
Block           ::=     "{" Stmt* "}"

Stmt            ::=     Block
                  |     "unsafe" Block
                  |     IfStmt
                  |     MatchStmt
                  |     CaseStmt
                  |     WhileStmt
                  |     ForStmt
                  |     WithStmt
                  |     SimpleStmt ";"

SimpleStmt      ::=     LetStmt
                  |     NonDeclStmt

NonDeclStmt     ::=     AssignStmt
                  |     BreakStmt
                  |     ContinueStmt
                  |     ReturnStmt
                  |     DropStmt
                  |     Expr

DropStmt        ::=     "drop" Ident
```

### Unsafe contexts

An `unsafe func` body and the statement `unsafe { ... }` establish an unsafe context. Blocks can nest. Each block has
ordinary lexical scope, control flow and cleanup. Leaving it restores the surrounding context. A block does not change
the enclosing function type and cannot appear as an expression or a module-level initializer.

The checker requires an unsafe context for each of the following operations.

- Recovering a typed pointer from `void*` with `as`, including nullable forms (`TYP-0781`).
- Indexing a raw pointer (`TYP-0214`).
- Calling an `unsafe func` (`TYP-0782`). The resolved callee type controls this rule for local, imported, external and
  indirect calls, including a callback extracted from an optional.

Taking or passing an unsafe function value requires a compatible type. Calling it also requires the context. Ordinary
dereference, field access, array and slice indexing keep their existing rules. The block does not select a runtime
checking mode.

### 5.1 Variable declarations

```ebnf
LetStmt     ::=     "let" Ident ( ":" Type )? "=" Expr
```

### 5.2 Assignments

Assignments are statements only in L<sub>1</sub>; `=` does not appear as an expression operator.

```ebnf
AssignStmt      ::=     LValue "=" Expr 

LValue          ::=     PrimaryExpr ( PostfixOp )*
                        (* Must resolve to an assignable location; checked semantically. *)
```

A writable location is a mutable binding, a field embedded in writable storage, or a dereferenced pointer. Parentheses
preserve the location. A pointer returned by a call can select writable storage through dereference or field access.
Literals, arithmetic results, casts, calls returning values and fields of temporary values cannot be assigned to
(`TYP-0317`).

Only a successful assignment to the whole local binding revives it after `drop`. The RHS still sees the dropped binding.
A store to a qualified module name cannot revive a local with the same spelling. When `?` skips the store, active
cleanups see the state before replacement.

A fixed-array element inherits the writability of its array. Slice and raw pointer indexing select separate backing. A
variable of function type is assignable, while the function declaration itself is not. Assigning to constant storage or
forming a mutable slice of it is an error (`TYP-0360`), including implicit conversions and identity casts. Make a
mutable array copy explicitly to obtain independent storage.

### 5.3 Conditionals and loops

```ebnf
IfStmt          ::=     "if" "(" Expr ")" Stmt ( "else" Stmt )?

WhileStmt       ::=     "while" "(" Expr ")" Stmt

ForStmt         ::=     "for" "(" ( ForInitStmt )? ";" ( Expr )? ";" ( ForUpdateStmt )? ")" Stmt

ForInitStmt     ::=     SimpleStmt

ForUpdateStmt   ::=     NonDeclStmt

BreakStmt       ::=     "break" 

ContinueStmt    ::=     "continue" 
```

The initialization and update clauses execute in the surrounding loop context. A `break` or `continue` in either clause
therefore targets an enclosing loop and is invalid when no enclosing loop exists. Only the body belongs to the new `for`
loop. The update clause excludes `let` declarations but otherwise accepts every non-declaration simple statement. Local
`const` declarations remain invalid with the ordinary local-`const` diagnostic. Definite-return analysis remains
conservative: loop bodies do not prove that a function returns on every path, even for syntactically infinite loops such
as `while (true)` or `for (;;)`.

### 5.4 Return

```ebnf
ReturnStmt      ::=     "return" ( Expr )? 
```

### 5.5 Match (statement-only in L<sub>1</sub>)

```ebnf
MatchStmt       ::=     "match" "(" Expr ")" "{" ( MatchArm )+ "}"

MatchArm        ::=     Pattern "=>" Stmt
```

### 5.6 Case (scalar/string dispatch)

```ebnf
CaseStmt        ::=     "case" "(" Expr ")" "{" ( CaseArm+ | CaseArm* WildcardArm CaseArm* ) "}"

CaseArm         ::=     CaseArmValue "=>" Stmt

WildcardArm     ::=     "_" "=>" Stmt

CaseArmValue    ::=     ConstScalarExpr
ConstScalarExpr ::=     IntLiteral | FloatLiteral | ByteLiteral | StringLiteral | BoolLiteral | QualifiedIdent
```

In both `match` and `case`, a single `_ =>` fallback may appear anywhere. The scrutinee is evaluated once. A matching
explicit arm wins wherever it appears. The fallback runs only if every explicit arm misses. Exactly one selected arm
executes, with no fallthrough to another arm. Writing the fallback last is customary. In enum `match`, fully covering
the enum with valid named arms makes the wildcard unreachable and produces one `TYP-0105` warning at the wildcard.

`CaseArmValue` expressions are resolved semantically. In this bootstrap stage, they may be scalar/string/bool literals
or references to visible `const` declarations with comparable scalar/string/bool values. Referenced scalar constants may
use the same supported compile-time scalar expression subset as other const-value contexts. Direct binary expressions in
case arm syntax remain out of scope for this bootstrap subset. Mixed-precision real arms use the same comparison as
`==`. A `float` scrutinee widens to compare against a `double` arm, including a named constant. Real arms that compare
equal after exact widening produce `TYP-0108`. This includes `1.0f` and `1.0`, and both signs of zero.

For integer arms, compare the exact value with the scrutinee range. Out-of-range arms produce `TYP-0111` and cannot
match. Among the remaining arms, equal integer values produce `TYP-0108` regardless of base, leading zeros, declared
width or whether a constant came from an interface.

Patterns (current L<sub>1</sub> bootstrap subset):

```ebnf
Pattern             ::=     VariantPattern | WildcardPattern

VariantPattern      ::=     QualifiedIdent ( "(" ( PatternVarList )? ")" )?
PatternVarList      ::=     Ident ( "," Ident )*

WildcardPattern     ::=     "_"
```

No literal patterns, nested patterns, or or-patterns in the current L<sub>1</sub> bootstrap surface.

### 5.6 With (deterministic resource cleanup)

```ebnf
WithStmt        ::=     "with" "(" WithItemList ")" Block
                  |     "with" "(" WithItemList ")" Block "cleanup" Block

WithItemList    ::=     WithItem ( "," WithItem )*

WithItem        ::=     SimpleStmt "=>" SimpleStmt        (* inline cleanup *)
                  |     SimpleStmt                        (* cleanup-block form *)
```

Constraints enforced by the parser:

- All items must use `=>` (inline form) or none (cleanup-block form); mixing is rejected.
- The inline form (`=>`) and the `cleanup` block are mutually exclusive.
- When no items use `=>`, a trailing `cleanup` block is required.

Inline cleanup statements are executed in LIFO (reverse declaration) order.

Cleanup is guaranteed to run at block end and before any early exit (`return`, `break`, `continue`) from the body.

Cleanup statements are also guaranteed to run before any early exit from header initializers, including short-circuits
via `?` if the header expressions use that operator.

The inline form registers each cleanup after its header statement completes. A header `return`, `break` or `continue`
registers its own cleanup before control transfers. If `?` propagates during evaluation, including in a return operand,
only earlier statements have registered cleanups.

Inline cleanup statements share a child scope below the header. A local declaration becomes visible to subsequent
cleanup statements in execution order and goes out of scope before any enclosing cleanup runs. Each reachable
registration prefix is checked with its own visible declarations and expression types. An unregistered cleanup
declaration cannot shadow a binding used by an earlier cleanup. The first cleanup that transfers control ends the inline
sequence and replaces the pending exit.

Header initializers use the bindings visible at their position. For example, in
`with (let saved = n, let n: int? = n) {} cleanup {}` both initializers read the outer `n`. The body and cleanup see the
new `n`.

An inline cleanup can access a header variable's value only if its declaration has completed on every path reaching it.
Reading, assigning or dropping a skipped header variable reports `TYP-0156`, even for nullable variables. The name still
shadows any outer binding. For example, in `with (let x = 1 => use(y), let y = maybe()? => null) {}`, failure of
`maybe()?` would reach `use(y)` before `y` has storage. Attach `use(y)` to the item that declares `y`.

A `cleanup` block runs even if the first initializer fails. Nullable header variables start at `null` before evaluation.
If `?`, `return`, `break` or `continue` can skip initialization of a non-nullable header variable, the block cannot
read, assign or drop that variable (`TYP-0156`). Use a nullable header type or attach cleanup to that declaration.

Both cleanup forms may use a skipped variable in intrinsic `sizeof` or `len` of a fixed array. The compiler checks the
operand type without reading the variable. String and slice lengths and calls through a shadowing local still evaluate
their arguments.

## 6. Expressions

L<sub>1</sub> expressions are side-effectful, but assignment is not an expression.

**Evaluation order.** Evaluate eager binary operands and arguments to calls, struct constructors, enum variants and
`new` once, from left to right as written. Finish each operand, including its conversions and checks, before starting
the next. An earlier read keeps its value even if a later call changes its source. For example, if `tick(n)` increments
a counter from zero and returns the new count, `tick(n) - tick(n)` yields `-1` and leaves the counter at two.

Evaluate an indirect callee before its arguments. Named arguments follow written order even when their labels match
declaration order. Each label selects the expected type and destination slot. Argument checking, cleanup replay and
evaluation all follow written order. Array literal elements and packed variadic arguments also follow written order.

Select an assignment target once, from left to right, before evaluating the right-hand side. Finish the required
destination checks first. In `holder.child.value = redirect(holder, other)`, the selected child receives the value even
if `redirect` changes `holder.child`. Naming a whole binding for replacement does not read its old value. The same order
applies in a `for` update.

If `?` propagates from either operand, preserve completed effects, skip the rest of the assignment and run the usual
cleanups. An invalid target detected during selection fails even if the right-hand side would have propagated. When
evaluation resumes after a possible invalidation, validate the selected storage before using it again. A skipped store
needs no final check.

For indexed reads and writes, select the base before the index. Keep the original data pointer and length of a slice.
After the index completes, check the identity of known backing before converting the offset or checking bounds. An error
or propagation inside the index stops evaluation there. All required conversions and bounds checks precede the
assignment value, including in `--unchecked` mode.

The right operand of `&&` runs only when the left is true. The right operand of `||` runs only when the left is false.
If `?` propagates absence, skip the remaining operands and the enclosing operation. Run the usual cleanup for acquired
owners and active `with` resources, including pending fields of an unfinished value.

Precedence (from lowest to highest):

01. `||`
02. `&&`
03. `|` (bitwise OR)
04. `^` (bitwise XOR)
05. `&` (bitwise AND)
06. `==`, `!=`
07. `<`, `<=`, `>`, `>=`
08. `<<`, `>>`
09. `+`, `-`
10. `*`, `/`, `%`
11. unary `-`, `!`, `*`, `~`
12. postfix call, indexing, field access and null propagation (`?`)

There is **no** ternary `?:` operator in L<sub>1</sub>.

Bitwise operators follow the C-family ordering shown here: shifts bind tighter than relational operators, and unary `~`
shares the ordinary unary-precedence level with `-`, `!`, and dereference `*`.

Integer shifts normalize both operands through the common-integer-type lattice. The count must be non-negative and less
than the resulting 32-bit or 64-bit width. Signed `<<` is multiplication by `2^count` with checked representability,
including negative left operands; unsigned `<<` discards shifted-out high bits. Signed `>>` is arithmetic, while
unsigned `>>` is logical. Invalid counts and signed left-shift overflow produce runtime arithmetic errors in every
pointer-checking mode. These runtime rules do not expand the conservative compile-time expression subset.

Signed unary `-` preserves `tiny`, `short`, `int`, or `long` and reports overflow when negating that type's minimum
value. A later widening cannot prevent the overflow. Such a `const` initializer is non-evaluable (`SIG-0200`). An
ordinary `let` performs the checked operation at runtime, including during module initialization.

```ebnf
Expr                ::=     OrExpr

OrExpr              ::=     AndExpr ( "||" AndExpr )*

AndExpr             ::=     BitOrExpr ( "&&" BitOrExpr )*

BitOrExpr           ::=     BitXorExpr ( "|" BitXorExpr )*
BitXorExpr          ::=     BitAndExpr ( "^" BitAndExpr )*
BitAndExpr          ::=     EqualityExpr ( "&" EqualityExpr )*

EqualityExpr        ::=     RelExpr ( ( "==" | "!=" ) RelExpr )*

RelExpr             ::=     ShiftExpr ( ( "<" | "<=" | ">" | ">=" ) ShiftExpr )*

ShiftExpr           ::=     AddExpr ( ( "<<" | ">>" ) AddExpr )*

AddExpr             ::=     MulExpr ( ( "+" | "-" ) MulExpr )*

MulExpr             ::=     UnaryExpr ( ( "*" | "/" | "%" ) UnaryExpr )*

UnaryExpr           ::=     ( "-" | "!" | "*" | "~" ) UnaryExpr
                      |     CastExpr

CastExpr            ::=     PostfixExpr ( "as" Type )?

PostfixExpr         ::=     PrimaryExpr ( PostfixOp )*

PostfixOp           ::=     "(" ( ArgList )? ")"    (* function call *)
                      |     "[" Expr "]"            (* indexing *)
                      |     "." Ident               (* field access *)
                      |     "?"                     (* null propagation *)

ArgList             ::=     Arg ( "," Arg )*

Arg                 ::=     Ident ":" ArgValue
                      |     ArgValue ( "..." )?

ArgValue            ::=     TypeExpr
                      |     Expr

TypeExpr            ::=     BuiltinTypeName TypeSuffix*
                      |     QualifiedIdent PointerNullableSuffix+
PointerNullableSuffix
                    ::=     PointerSuffix | NullableSuffix

BuiltinTypeName     ::=     "tiny" | "short" | "int" | "long"
                      |     "byte" | "ushort" | "uint" | "ulong"
                      |     "float" | "double" | "bool" | "string" | "void"

PrimaryExpr         ::=     IntLiteral
                      |     FloatLiteral
                      |     ByteLiteral
                      |     StringLiteral
                      |     BoolLiteral
                      |     ArrayLiteral
                      |     ArrayConstructor
                      |     QualifiedIdent
                      |     "new" Type ( "(" ArgList? ")" )?
                      |     "(" Expr ")"

ArrayLiteral        ::=     "[" ( Expr ( "," Expr )* ","? )? "]"
ArrayConstructor    ::=     TypeWithArraySuffix "(" Expr ")"
TypeWithArraySuffix ::=     UnsuffixedType TypeSuffix* ArraySuffix TypeSuffix*
```

Notes:

- `QualifiedIdent` in expressions resolves to a module-qualified symbol reference. The module must be imported.
- `Ident` as a primary expression is a simple variable reference. When the identifier resolves to a zero-argument enum
  variant, it acts as a constructor (e.g. `Red` is equivalent to `Red()`).
- `as` casts support `T?` \<-> `T` conversion. Integer casts may also target nullable integer types when the same cast
  to the nullable inner type is valid, such as `0 as ulong?`.
- Type suffixes apply left-to-right. `T?*`, `T*?`, and `T??` are distinct types.
- The `?` type suffix denotes nullable types in the `Type` grammar.
- `?` as a postfix operator is the **null propagation operator** (also known as the **try operator**).
- `TypeExpr` allows types in argument position for intrinsics such as `dea::sizeof(int*)`. Qualified type names use
  `module.path::name`. A nested path such as `numbers::Bogus::Octet` is invalid even if `numbers::Octet` exists.
- `dea::fits(x, T)`, `dea::try_cast(x, T)` and `dea::saturate(x, T)` use ordinary calls with exactly two positional
  arguments and no spread. The first is a non-nullable integer or real expression, inferred independently of `T`. The
  second names a non-nullable integer type, including visible qualified aliases. Only `x` is evaluated. The result types
  are `bool`, `T?` and `T`, respectively. An oversized literal still needs a source context, as in
  `dea::fits(4294967296 as long, uint)`.
- For a real operand, `x as int` truncates toward zero and checks the resulting value. `x as int?` is invalid. Use
  `dea::try_cast(x, int)` to return `null` for overflow, infinity or NaN. In a nullable-returning function,
  `dea::try_cast(x, int)?` propagates a failed conversion. To propagate absence before conversion use
  `dea::fits((v?), byte)` or `dea::fits(get()?, byte)`. In `dea::fits(v?, byte)` the parser reads `v?` as a type.
- These intrinsics are available unqualified through the virtual prelude. Local bindings, parameters, module
  declarations and imports can shadow the unqualified names. The qualified calls remain available.
- A struct constructor requires a struct name or a transparent alias for that type. Calling a struct value produces
  `TYP-0180`, including when the value shadows a prelude name.
- An enum constructor requires a resolved variant. Calling a local enum value that hides a variant produces `TYP-0181`
  for both positional and named arguments.
- Call and `new` argument lists must be all positional or all named. Named arguments are accepted for function calls,
  struct constructors, and enum-variant constructors; labels are checked semantically against the required parameter,
  field, or payload names. Static constructors use the declared type of each labeled field for contextual conversion.
  The same mapping applies to enum payloads and to constructors exported in a module interface.
- A variadic call supplies the fixed prefix followed by zero or more values of the variadic element type. Variadic calls
  are positional-only. A final `pack...` forwards an existing compatible `T[]` (or contextually converted `T[N]`) as the
  complete variadic tail; individual trailing values cannot be combined with a spread pack.
- Array literals require an expected fixed-size array type `T[N]` and have no standalone type. Valid contexts include
  annotated locals, assignments, function parameters, constructor fields, enum payload fields, return expressions, and
  explicit array constructors. Short literals require a valid zero default for omitted trailing elements. Overlong
  literals are rejected. Slice targets such as `T[]` do not accept array literals directly.
- Array constructors are restricted to array type calls such as `int[3]([1, 2])`, `int[N]([1, 2])`, or
  `byte[1024](0xFF)`. Fill arguments have the outer array's element type, so `int[10][20]([1, 2, 3])` broadcasts one
  contextually-built `int[20]` row.
- In argument position, an array type followed by a constructor argument list starts a complete expression.
  `len(int[2]([1, 2]))` and `f(x: int[2]([1, 2])[0])` need no extra grouping. A bare type in `sizeof(int[2])` remains a
  type argument.
- A `TypeExpr` is syntactically unambiguous in call arguments: either a builtin type name, or an identifier (including a
  qualified name) followed by one or more `*`/`?` suffixes that end at an argument boundary (`,` or `)`).
- Builtin type expressions may include array suffixes, such as `sizeof(int[4])`. Qualified identifier array suffixes are
  parsed as value indexing first, so `value[index]` in a call argument remains value indexing. The `sizeof` semantic
  path recognizes `TypeName[4]`-shaped arguments as array type expressions when the base resolves to a type name.
- Plain identifiers like `sizeof(Point)` parse as `Expr`; the type checker resolves whether `Point` refers to a type or
  variable.
- Calls to `sizeof`, `ord`, `is`, `len`, and `slice` are parsed as ordinary function calls. Semantic analysis then
  resolves whether the callee is one of the implicit `dea` prelude symbols or an ordinary user-defined function.
- Intrinsic `sizeof(expr)` and `len(array)` check the operand's type without evaluating it. A nested `?` cannot
  propagate. After dropping `p: int[3]*`, both `sizeof(*p)` and `len(*p)` remain valid. The latter is 3. Intrinsic `len`
  evaluates slices and strings. Ordinary calls through a shadowing name evaluate their arguments.
- `len(x)` returns the `int` length of a fixed array, slice, or string. `slice(x)`, `slice(x, start)`, and
  `slice(x, start, count)` build a `T[]` view over a fixed array or slice; the third argument is `count`, not an end
  index. Check the original integer values of `start` and `count` against the base length and remaining length,
  respectively. A zero-length slice may start at the end.
- A fixed array `T[N]` converts to a slice `T[]` only in known slice target contexts: function arguments, annotated
  local initialization, and assignment to an existing slice variable. There is no unconstrained C-style array decay.
  Both implicit conversion and `slice` borrow the selected array location, including a field or row selected by a call.
  A selector such as `next()` in `boxes[next()].items` runs once. Only an array value without an existing location needs
  temporary backing. The view cannot outlive its backing.
