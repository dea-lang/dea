# Dea/L<sub>0</sub> Grammar

Version: 2026-12-31

The following is the formal grammar for level 0 of the Dea programming language (Dea/L<sub>0</sub>) in EBNF style. This
describes the concrete syntax that lexers and parsers should accept.

## 1. Lexical structure

### 1.1 Identifiers

```ebnf
Ident           ::=     Letter (Letter | Digit | "_")*

Letter          ::=     "A".."Z" | "a".."z" | "_"
Digit           ::=     "0".."9"
OctDigit        ::=     "0".."7"
HexDigit        ::=     "0".."9" | "A".."F" | "a".."f"
```

`Ident` is ASCII-only. `Letter` and `Digit` are limited to the ranges shown above; non-ASCII Unicode characters are not
part of identifiers even though Dea source files are UTF-8. See
[docs/specs/language/source-text-and-language-vocabulary.md](../../../docs/specs/language/source-text-and-language-vocabulary.md).

### 1.2 Literals

```ebnf
IntLiteral          ::=     ( "-" )? Digit+ (* ambiguity with unary minus operator resolved in context by the lexer *)

BoolLiteral         ::=     "true" | "false"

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

In a string literal, each `\uHHHH` or `\UHHHHHHHH` escape denotes one Unicode scalar value and produces its UTF-8 bytes.
For example, `"\u00E9"` and `"é"` both contain two bytes and compare equal, including in a string `case`. Values from
U+D800 through U+DFFF and values above U+10FFFF are invalid. In a byte literal, a Unicode escape must encode to a single
byte (U+0000 through U+007F).

Comments may also contain Unicode text valid under the source encoding. Outside strings and comments, the language
vocabulary remains ASCII-only.

### 1.3 Keywords

Reserved words (not valid as identifiers):

```text
module import func struct enum type extern let const
return match case if else while for break continue in with cleanup
true false null as new drop void bool string int byte
tiny short long ushort uint ulong float double
```

Builtin type names such as `void`, `bool`, `string`, `int`, and `byte` are reserved. In addition, `tiny`, `short`,
`long`, `ushort`, `uint`, `ulong`, `float`, and `double` are reserved for future extensions.

### 1.4 Symbols / operators

```text
{ } ( ) [ ] ; , : . ::
-> =>
= == != < <= > >=
+ - * / %
&& || !
?   (* nullable type suffix or postfix null propagation operator *)
```

L<sub>0</sub> reserves the bitwise and shift tokens `&`, `|`, `^`, `~`, `<<` and `>>`. Both parsers report `PAR-0226`
when these tokens are used as operators.

### 1.5 Special identifier `_`

The single identifier `_` is tokenized as a dedicated `UNDERSCORE` token and used only as the wildcard pattern. It is
not a normal Ident in patterns.

Line comments: `// ...` until end of line. Whitespace: spaces, tabs, newlines, carriage returns are skipped.

## 2. Top-level structure

One file corresponds to one module, path names are dot-separated.

```ebnf
CompilationUnit     ::=     ModuleDecl ImportDecl* TopLevelDecl*

ModuleDecl          ::=     "module" ModulePath ";"

ImportDecl          ::=     "import" ModulePath ";"

ModulePath          ::=     Ident ("." Ident)*
```

`Ident` here is the module name component (no hierarchical packages in L<sub>0</sub> beyond dot-separated modules). This
implies each module path component must be a valid identifier; hyphens and leading digits are not valid.

## 3. Top-level declarations

```ebnf
TopLevelDecl        ::=     FunctionDecl
                      |     StructDecl
                      |     EnumDecl
                      |     TypeAliasDecl
                      |     LetDecl
                      |     ExternFuncDecl
```

### 3.1 Functions

```ebnf
FunctionDecl        ::=     "func" Ident "(" ParamList? ")" "->" Type Block

ParamList           ::=     Param ("," Param)*
Param               ::=     Ident ":" Type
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
LetDecl ::= "let" Ident ( ":" Type )? "=" Expr ";"
```

A top-level initializer must be static. Literals, value constructors with static arguments, `sizeof`, and `ord` of a
statically known variant can initialize a binding. A function can use `new` or call another function to initialize a
local binding at runtime.

## 4. Types

L<sub>0</sub> has simple named types, pointer suffixes, and an optional nullable suffix.

```ebnf
Type                ::=     SimpleType PointerSuffix* NullableSuffix?

SimpleType          ::=     QualifiedIdent
PointerSuffix       ::=     "*"
NullableSuffix      ::=     "?"     (* applies to the preceding type syntactically *)

QualifiedIdent      ::=     Ident
                      |     ModulePath "::" Ident
                      |     ModulePath "::" Ident ( "::" Ident )+   (* parsed, rejected semantically *)
```

Note: multi-segment `::` paths (e.g. `color::Color::Red`) are consumed by the parser to avoid confusing leftover-token
errors, but are rejected during semantic analysis with a diagnostic suggesting the correct single-`::` form.

Examples (all syntactically valid types in L<sub>0</sub>):

- `string`
- `Expr*`
- `Expr**`
- `int?`
- `Expr*?`

Exact semantic rules (e.g. when `?` is allowed) are enforced in the type checker, not in the grammar.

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
includes nominal type identity and every nested pointer and optional layer. The table uses `Ptr` and `Maybe` from the
example above.

| From     | To       | Allowed? | Reason                                                 |
| -------- | -------- | -------- | ------------------------------------------------------ |
| `byte`   | `int`    | Yes      | The copied value widens.                               |
| `byte*`  | `int*`   | No       | The stored numeric types differ.                       |
| `int*`   | `int*?`  | Yes      | The copy of the pointer gains an outer optional layer. |
| `Ptr*`   | `int**`  | Yes      | The alias resolves to the same type.                   |
| `Ptr*`   | `Maybe*` | No       | Only the destination slot would accept null.           |
| `int**`  | `void*`  | Yes      | The address passes directly to a raw pointer.          |
| `void*`  | `int**`  | Explicit | Use `as int**` after verifying the storage type.       |
| `int**`  | `void**` | No       | The stored pointer types differ.                       |
| `void**` | `int**`  | No       | The same restriction applies in reverse.               |

#### The raw pointer boundary

The `void*` exception applies only to the address being converted. A `void**` points to a slot that stores a `void*`, so
the exception does not apply to that slot's contents.

Erasing `T*` to `void*` is implicit. Recovering a typed pointer requires an explicit `as T*` cast, including through
aliases, function results and constructor arguments. An expected type never supplies the cast. Erasing `T*?` to `void*?`
preserves absence. For `raw: void*?`, `raw as T*?` preserves absence and `raw as T*` checks presence before recovery.
With the alias `Maybe = Ptr?` above, `raw as Maybe?` adds a present outer optional even when the pointer inside it is
absent.

In L0 the cast records a manual audit obligation. There is no unsafe block or additional warning. With the original
`slot` above, recover its type using `let raw: void* = slot;` and `let restored = raw as Ptr*;`.

The compiler cannot prove that the selected type matches the original storage. For example, recovering the same address
as `Maybe*` would allow writing null into the original non-null slot.

Before dereferencing a recovered pointer, ensure the storage is live, suitably aligned, large enough and valid for the
recovered type. A raw conversion transfers no ownership. See
[l0/docs/reference/ownership.md](ownership.md#raw-and-foreign-memory-boundaries).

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

A cast from `byte?` to `int?` keeps the optional layer. It widens a present byte and preserves absence. Converting a
`T?` value to a non-optional destination never silently turns absence into a value, including at the raw pointer
boundary. Only conversions allowed for the extracted payload are available after an unwrap. Incompatible pointer types
still follow the mutable pointer rules above. The compiler reports `TYP-0701` for a provably empty pointer unwrap and
`TYP-0230` for an invalid payload conversion.

## 5. Blocks and statements

```ebnf
Block           ::=     "{" Stmt* "}"

Stmt            ::=     Block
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

### 5.1 Variable declarations

```ebnf
LetStmt     ::=     "let" Ident ( ":" Type )? "=" Expr
```

### 5.2 Assignments

Assignments are *statements only* in L<sub>0</sub>; `=` does not appear as an expression operator.

```ebnf
AssignStmt      ::=     LValue "=" Expr 

LValue          ::=     PrimaryExpr ( PostfixOp )*
                        (* Must resolve to an assignable location; checked semantically. *)
```

A writable location is a mutable binding, a field embedded in writable storage, or a dereferenced pointer. Parentheses
preserve the location. A pointer returned by a call can select writable storage through dereference or field access.
Literals, arithmetic results, casts, calls returning values and fields of temporary values cannot be assigned to
(`TYP-0317`).

Select an assignment target once, from left to right, before evaluating the right-hand side. Finish the required
destination checks first. In `holder.child.value = redirect(holder, other)`, the selected child receives the value even
if `redirect` changes `holder.child`. Naming a whole binding for replacement does not read its old value. The same order
applies in a `for` update.

If `?` propagates from either operand, preserve completed effects, skip the rest of the assignment and run the usual
cleanups. An invalid target detected during selection fails even if the right-hand side would have propagated. When
evaluation resumes after a possible invalidation, validate the selected storage before using it again. A skipped store
needs no final check.

Only a successful assignment to the whole local binding revives it after `drop`. The RHS still sees the dropped binding.
A store to a qualified module name cannot revive a local with the same spelling. When `?` skips the store, active
cleanups see the state before replacement.

### 5.3 Conditionals and loops

```ebnf
IfStmt          ::=     "if" "(" Expr ")" Stmt ( "else" Stmt )?

WhileStmt       ::=     "while" "(" Expr ")" Block

ForStmt         ::=     "for" "(" ( ForInitStmt )? ";" ( Expr )? ";" ( ForUpdateStmt )? ")" Block

ForInitStmt     ::=     SimpleStmt

ForUpdateStmt   ::=     NonDeclStmt

BreakStmt       ::=     "break" 

ContinueStmt    ::=     "continue" 
```

The initialization and update clauses execute in the surrounding loop context. A `break` or `continue` in either clause
therefore targets an enclosing loop and is invalid when no enclosing loop exists. Only the body belongs to the new `for`
loop. The update clause excludes `let` declarations but otherwise accepts every non-declaration simple statement.
Definite-return analysis remains conservative: loop bodies do not prove that a function returns on every path, even for
syntactically infinite loops such as `while (true)` or `for (;;)`.

### 5.4 Return

```ebnf
ReturnStmt      ::=     "return" ( Expr )? 
```

### 5.5 Match (statement-only in L<sub>0</sub>)

```ebnf
MatchStmt       ::=     "match" "(" Expr ")" "{" ( MatchArm )+ "}"

MatchArm        ::=     Pattern "=>" Block
```

### 5.6 Case (scalar/string dispatch)

```ebnf
CaseStmt        ::=     "case" "(" Expr ")" "{" ( CaseArm+ | CaseArm* WildcardArm CaseArm* ) "}"

CaseArm         ::=     CaseLiteral "=>" Stmt

WildcardArm     ::=     "_" "=>" Stmt

CaseLiteral     ::=     IntLiteral | ByteLiteral | StringLiteral | BoolLiteral
```

In both `match` and `case`, a single `_ =>` fallback may appear anywhere. The scrutinee is evaluated once. A matching
explicit arm wins wherever it appears. The fallback runs only if every explicit arm misses. Exactly one selected arm
executes, with no fallthrough to another arm. Writing the fallback last is customary. In enum `match`, fully covering
the enum with valid named arms makes the wildcard unreachable and produces one `TYP-0105` warning at the wildcard.

Patterns (L<sub>0</sub> subset):

```ebnf
Pattern             ::=     VariantPattern | WildcardPattern

VariantPattern      ::=     QualifiedIdent ( "(" ( PatternVarList )? ")" )?
PatternVarList      ::=     Ident ( "," Ident )*

WildcardPattern     ::=     "_"
```

No literal patterns, nested patterns, or or-patterns in L<sub>0</sub>.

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

Both cleanup forms may use a skipped variable in intrinsic `sizeof`. The compiler checks the operand type without
reading the variable. For example, `sizeof(y + 1)` is valid in the earlier inline cleanup when `y` has type `int`.

## 6. Expressions

L<sub>0</sub> expressions are side-effectful, but assignment is not an expression.

**Evaluation order.** Evaluate eager binary operands and arguments to calls, struct constructors, enum variants and
`new` once, from left to right as written. Finish each operand, including its conversions and checks, before starting
the next. An earlier read keeps its value even if a later call changes its source. For example, if `tick(n)` increments
a counter from zero and returns the new count, `tick(n) - tick(n)` yields `-1` and leaves the counter at two.

The right operand of `&&` runs only when the left is true. The right operand of `||` runs only when the left is false.
If `?` propagates absence, skip the remaining operands and the enclosing operation. Run the usual cleanup for acquired
owners and active `with` resources, including pending fields of an unfinished value.

Precedence (from lowest to highest):

1. `||`
2. `&&`
3. `==`, `!=`
4. `<`, `<=`, `>`, `>=`
5. `+`, `-`
6. `*`, `/`, `%` (remainder)
7. unary `-`, `!`, `*` (dereference)
8. `as` cast
9. postfix call, indexing, field access and null propagation (`?`)

For a pointer `p` of type `int*`, `*p % 3` parses as `(*p) % 3`. The dereference binds more tightly than remainder.

There is **no** ternary `?:` operator in L<sub>0</sub>.

```ebnf
Expr                ::=     OrExpr

OrExpr              ::=     AndExpr ( "||" AndExpr )*

AndExpr             ::=     EqualityExpr ( "&&" EqualityExpr )*

EqualityExpr        ::=     RelExpr ( ( "==" | "!=" ) RelExpr )*

RelExpr             ::=     AddExpr ( ( "<" | "<=" | ">" | ">=" ) AddExpr )*

AddExpr             ::=     MulExpr ( ( "+" | "-" ) MulExpr )*

MulExpr             ::=     UnaryExpr ( ( "*" | "/" | "%" ) UnaryExpr )*

UnaryExpr           ::=     ( "-" | "!" | "*" ) UnaryExpr
                      |     CastExpr

CastExpr            ::=     PostfixExpr ( "as" Type )?

PostfixExpr         ::=     PrimaryExpr ( PostfixOp )*

PostfixOp           ::=     "(" ( ArgList )? ")"    (* function call *)
                      |     "[" Expr "]"            (* indexing *)
                      |     "." Ident               (* field access *)
                      |     "?"                     (* null propagation *)

ArgList             ::=     Arg ( "," Arg )*

Arg                 ::=     TypeExpr
                      |     Expr

TypeExpr            ::=     BuiltinTypeName ( "*" )* ( "?" )?
                      |     QualifiedIdent ( "*" )+ ( "?" )?

BuiltinTypeName     ::=     "int" | "byte" | "bool" | "string" | "void"

PrimaryExpr         ::=     IntLiteral
                      |     ByteLiteral
                      |     StringLiteral
                      |     BoolLiteral
                      |     QualifiedIdent
                      |     "new" Type ( "(" ArgList? ")" )?
                      |     "(" Expr ")"
```

Notes:

- A qualified reference selects a declaration owned by the current module or an explicitly imported module. This also
  applies to qualified enum variant patterns.
- A function call names a declaration directly, as in `increment(41)` or `math::increment(41)`. This includes
  `extern func` declarations. Functions have no runtime value in L0. Using a function as data, even in an unused binding
  such as `let callback = increment;`, is an error (`TYP-0151`). Parentheses around a callee, as in `(increment)(41)`,
  do not form a direct call (`TYP-0180`).
- `Ident` as a primary expression is a simple variable reference. When the identifier resolves to a zero-argument enum
  variant, it acts as a constructor (e.g. `Red` is equivalent to `Red()`).
- `as` casts support `T?` \<-> `T` conversion.
- The `?` type suffix denotes nullable types in the `Type` grammar.
- `?` as a postfix operator is the **null propagation operator** (also known as the **try operator**).
- `TypeExpr` allows types in argument position for intrinsics like `sizeof(int*)`.
- A `TypeExpr` is syntactically unambiguous: either a builtin type name, or an identifier (including a qualified name)
  followed by `*` or `?` suffixes that end at an argument boundary (`,` or `)`).
- Plain identifiers like `sizeof(Point)` parse as `Expr`; the type checker resolves whether `Point` refers to a type or
  variable.
- `sizeof(expr)` checks the operand's type without evaluating it. In `sizeof(maybe()?)`, the call and propagation never
  run. For a pointer `p`, `sizeof(*p)` is valid after `drop p` because the referent type remains known. An adjacent
  evaluated `*p` still requires a live pointer.
- Only bare `sizeof(T)`, `sizeof(expr)` and `ord(enum_value)` calls invoke intrinsics. The names `sizeof` and `ord` are
  reserved in module declarations, including extern functions, enum variants, type aliases and top-level `let`. They
  remain ordinary identifiers in module paths, parameters, locals, pattern bindings and fields.

This grammar is intended to be just expressive enough to:

- Write the compiler and standard library in L<sub>0</sub>.
- Avoid undefined behavior at the language level.
- Keep the lexer/parser implementation straightforward.
