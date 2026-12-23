---
distribution: BDP
status: draft
implementation: partial
package: operation
version: 0.2.3
imports:
  model: "^0.2"
  core: "^0.2"
---

# operation

[Model](../model/model.lumen.md) · [Core references](../core/wire.lumen.md#ref) · [Examples](examples.lumen.md) · [Tests](../../../../scripts/operation/README.md)

A caller can send a computation to the scope that owns the data. For
example, a caller can read a resource, use its revision in a guarded
write and return a record containing the old and new values. The same
block can run immediately or become the body of a callable operation.

The package has five ordinary operations. Their inputs are values and
trees. A scope offering this package exposes the five installed members
through discovery. The names below identify members relative to the
package authority. Examples use one possible local installation path.

| Member | Computation | Result |
|---|---|---|
| `eval` | Evaluate a pure expression | Its value |
| `exec` | Run a sequence of named calls | The block result or null |
| `lambda` | Bind a signature to an expression or block | A private, callable Operation reference |
| `cond` | Evaluate a boolean and run one branch | The selected result or null |
| `map` | Evaluate an array and apply a body to each item | An ordered array of results |

For example, to run three calls when `x < y` and a different three
otherwise, pass a `lessThan` expression as `test` and a block for each
branch of `cond`. Put the calls in each block's `steps` in execution
order. Give a step a label only if its result is needed. A block can
return all three results together using `record` or `list`.

```lumen!
using model
using core

---bdp.path: operation/eval
fn eval(expr: Expression, args?: Bindings) -> any

---bdp.path: operation/exec
operation exec(body: Block, args?: Bindings) -> any

---bdp.path: operation/lambda
operation lambda(signature: Signature, body: LambdaBody) -> ref<Operation>

---bdp.path: operation/cond
operation cond(test: Expression, then: OperationBody, else?: OperationBody,
               args?: Bindings) -> any

---bdp.path: operation/map
operation map(items: Expression, apply: OperationBody, item?: LocalName,
              args?: Bindings) -> [any]
```

## Values and bindings

```lumen!
type Bindings { ...: any }

type Expression is union {
  literal    { value: any }
  bindingRef { name: LocalName, path?: [string] }
  record     { fields: { ...: Expression } }
  list       { items: [Expression] }
  lessThan   { left: Expression, right: Expression }
  call       { op: ref<Operation>, arguments: { ...: Expression } }
}
```

The wire tag is the exact arm name in `kind`, including `bindingRef` and
`lessThan`. The dictionaries `fields` and `arguments` map each key to an
Expression. The values of `Bindings` are ordinary data.

#### [operation-bindings] Bind values explicitly

Omitted `args` supplies an empty record. Every binding name MUST be a
case-sensitive `LocalName`. Each value, including null, is present as
supplied. Reject duplicate names. A nested computation receives only
the bindings supplied to it. It cannot capture a surrounding environment.

#### [operation-expression] Evaluate an expression once

`eval` is pure and safe. It evaluates its expression against the supplied bindings and returns
the resulting value. Evaluate a list in item order and a record in
ascending Unicode scalar order of field names. Field names are arbitrary
strings and MUST be unique. Each child contributes one value. A literal
returns its entire value unchanged, including any object that resembles
an expression. This lets a step pass an unevaluated tree to another
operation by enclosing the tree in a literal.

For `lessThan`, evaluate the left operand and then the right. Compare
two numbers by numeric value or two strings lexicographically by Unicode
scalar value, without normalization or locale rules. Reject other pairs
with `invalid-parameter`. Never coerce strings or booleans to numbers.

#### [operation-path] Read one value

A binding reference starts at the named binding. An absent or empty path
returns that value. Each constant string segment selects an exact key on
an object or a zero-based index on an array. Array indices use decimal
digits matching `^(0|[1-9][0-9]*)$`. A missing key, out-of-range index,
invalid index or descent through a scalar faults with `invalid-parameter`.
A present null at the end of the path succeeds. On an object `*` is a
literal key. Use `map` for traversal.

## Ordered blocks

```lumen!
type Block {
  steps: [Step]
  result?: Expression
}

type Step {
  label?: LocalName
  call: CallExpression
}

type CallExpression {
  op: ref<Operation>
  arguments: { ...: Expression }
}
```

#### [operation-block] Execute in order

`exec` runs each step once in array order until a non-success stops it.
Evaluate the argument expressions in the current environment in the same
order as record fields. Bind their values by parameter name under the
target's signature. A successful labelled step binds its success value
for subsequent steps and the result. An unlabelled step runs without
creating a binding. No label is visible inside its own call.

After all steps succeed, evaluate `result` once and return that value.
An omitted result yields null, including for an empty block. A block
may return a record or list assembled from any number of labels.

#### [operation-validation] Check structure before effects

Before running a block, validate its shape, the uniqueness of labels
across the block and its input names, and the visibility of all binding
references. Reject shadowing, self-reference, forward references, unknown
names and missing or extra argument names at statically resolved targets.
Validate a literal only as data. When a receiving operation accepts that
value as a tree, it performs its own validation before executing it.
Check paths and value-dependent types only when their expressions run.

#### [operation-local] Stay within the addressed scope

Resolve operation references in the addressed scope. Never forward a
call to another scope or reinterpret a foreign reference as local.
A foreign reference may travel as ordinary data. Apply the target's
authorization, signature, limits and invocation rules to every use,
including calls from a stored body. A read intrinsic keeps its own read
semantics, including any requested revision.

#### [operation-effects] Admit only proven effects

Expression calls require a target that explicitly guarantees purity.
An unknown effect or safety alone is insufficient. This applies to
arguments, tests and result expressions. Block steps may perform writes.
The one exception for a safe read is the root of `map.items` below.
Recheck the effective guarantee at invocation. No evaluation strategy
may change observable values, call order, authorization, faults or effects.

## Choice and traversal

```lumen!
type OperationBody is union {
  operation { op: ref<Operation> }
  block     { body: Block }
}
```

#### [operation-body] Supply a branch or item body

An inline block receives the entire current environment. For a referenced
operation, pass only the bindings matching its declared parameter names.
Omit absent optional parameters and reject missing required parameters.
Do not bind by position. The result is the selected body's success value.

#### [operation-cond] Select one arm

Evaluate `test` once. Require a boolean. True selects `then`, false selects
`else`. False with no else yields null. Check the shape of both arms but
evaluate only the selected arm. Never read a data path, resolve a target
or perform an effect solely for the unselected arm.

#### [operation-map] Preserve positions

Evaluate `items` once. Its outermost expression may call an explicitly
safe operation with pure argument expressions. Require an array. For
each element in input order, make a fresh copy of the supplied bindings
and bind the element to `item`, whose default name is `item`. Reject a
name collision before reading the input. Run `apply` once per element.
Return the resulting array in the same order, preserving duplicates,
nulls and nested arrays. An empty array yields an empty array without
invoking the body. Labels and item bindings never escape an iteration.

## Published implementations

The optional `operation.implementation` key on a published operation's
`$metadata` associates a body with the declaration. Interpret it here,
above Model, using the [LambdaBody](#transient-operations) value form. The
installed signature and effect guarantees remain sufficient for a
client to call the operation. A transient lambda ID cannot stand in for
a published body. Storing or importing a definition never authorizes
execution. No public evaluation endpoint is required.

### Requirements

#### [implementation-show] Evaluate the transformation on an authorized input

This draft defines portable execution only for a [Core Show lens](../core/core.lumen.md#show-lenses).
Accept the `expression` arm with only `literal`, `bindingRef` and `record`
nodes recursively. Bind only `src` to the authorized whole source read
by the host. The caller supplies the declared reference, never this
binding. Evaluate `expr` once under the path and expression rules.
The result is the target body. The host constructs and validates the
whole representation under the lens contract. A missing path fails.
A present null remains null and must satisfy the target schema.

An external interpreter, native implementation or compiled plan may
supply this behavior. Preserve authorization, effective imports,
revision selection, values, limits and failures. Revalidate a plan
when its inputs or implementation change. Reject unsupported required
behavior before activation. An unconstrained `exec` block can write,
including via a nested branch. Never accept one as a portable readonly
implementation on the strength of its result signature.

## Transient operations

```lumen!
type LambdaBody is union {
  expression { expr: Expression }
  block      { body: Block }
}
```

#### [operation-lambda] Construct without executing

`lambda` validates the signature and body, using only parameter names as
initial bindings. Creation MUST NOT evaluate the body. Reject unsupported
schemas before allocating an identity. Return a fresh local reference to
an Operation with that signature. Invoking it binds the actual arguments
once. An expression body follows `eval` and must satisfy its purity rules.
A block body follows `exec`. Check the declared success schema on return.
The factory allocates identity. Its purity cannot be inferred from the
body it receives.

#### [operation-lifetime] Keep the result private to its scope

The returned reference remains usable across separate calls during the
same service lifetime, independently of transport connections. A service
MUST document the boundary at which transient references expire. It
may invalidate them on restart. While callable, the Operation MUST be
readable by its ID subject to authorization. Possession confers no
additional rights. The result has no installed membership and MUST be
absent from package discovery, reflection and ordinary enumeration.
Creation accepts neither a publication name nor a package authority.

An expired ID MUST never be rebound. A fresh lookup or invocation of it
reports `resource-not-found`. Replaying a recorded creation returns its
original reference, even if expired. A replay MUST NOT recreate the body
under a new ID within the advertised replay window.

## Settlement

#### [operation-stop] Stop at the first non-success

Reject invalid input detected before dispatch with a bare
`invalid-parameter` Problem. After dispatch, report errors through the
enclosing Outcome even if no write has happened. Preserve a fault's
Problem and a cancellation's reason. Propagate a declared failure when
the enclosing signature admits its value. Otherwise report an execution
fault. A value outside the declared success schema is also a fault. Never turn a non-success into a successful null.

Stop at the first failed expression, step or item. Skip all subsequent
work, including the aggregate result. Earlier effects may remain. A
failure in the final result does not undo successful steps. Replay of
a settled outer call under the same valid replay key MUST return the
recorded settlement without repeating the completed prefix.
