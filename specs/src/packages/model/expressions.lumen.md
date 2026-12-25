---
distribution: BDP
status: draft
implementation: partial
---

# Expressions over beads and graphs

A check on one bead can travel with its schema and run offline. A check
that follows an edge needs a graph and a visibility context. The distinction
is present in the type of the tree, even underneath a negation.

This is a proposed lowering target. The nodes are ordinary data. No
Lumen syntax, source spans, executable functions or source parser are
required at the receiver. The existing Core filter and stdlib query
encodings retain their own contracts.

## One vocabulary, two recursion boundaries

The parameter names the expression family allowed in **every** child
position. A field path is a nonempty list of exact property names relative
to the current bead body. A literal wraps a JSON value so an object with a
`kind` property cannot accidentally be executed.

### LocalNode

The operators available without traversing an edge.

```lumen!
type LocalNode<E> is union {
  literal { value: any }
  field { path: [string] }
  has { path: [string] }
  isType { type: TypeTest, match: "exact" | "is-a" }
  compare { op: "eq" | "ne" | "lt" | "le" | "gt" | "ge", left: E, right: E }
  all { of: [E] }
  any { of: [E] }
  not { expr: E }
}
```

### BeadExpression

An expression restricted to one bead.

```lumen!
type BeadExpression is LocalNode<BeadExpression>
```

A graph predicate can mix local tests with traversal at any depth.
The alternatives share a single internal `kind` tag. There is no
additional wrapper around a local node in a graph.

### Traversal

A step to a neighbor along a declared reference property.

```lumen!
type Traversal<E> is union {
  via { edge: PathString, direction: "out" | "in", where?: E }
}
```

### GraphExpression

An expression that permits traversal in child positions.

```lumen!
type GraphExpression is LocalNode<GraphExpression> | Traversal<GraphExpression>
```

## Evaluation

### Requirements

#### [expression-check] Check before evaluating

Check every branch, including unreachable branches. Reject unknown nodes,
malformed paths, statically incompatible operands and nonboolean predicate
roots. Check declared fields against the root schema. Optional fields are
legal. A type guard may narrow the input to later conjuncts. Bind type
tests by [Model type lookup](model.lumen.md#type-lookup-resolve-shorthand-once).
For declared types, `isType` with `match: "exact"` excludes descendants.
Use [ad hoc matching](model.lumen.md#ad-hoc-type-test-bind-the-operand-once-before-scanning)
for unqualified ad hoc identities. For present operands
apply [shared value equality](values.lumen.md#value-equality-compare-values-in-their-declared-context)
in the declared context.
Ordering accepts numbers with numbers or strings with strings in Unicode
scalar order. Never coerce values to the host's truth or numeric conventions.

#### [expression-type-evidence] Require proof for offline type tests

An offline evaluator MUST use verified binding and ancestry evidence
for the applicable scope and read point. Supply it in evaluation context.
A portable expression need not carry an installation snapshot. Check and
bind every branch before evaluation, even one that will short-circuit.
A partial visible inventory cannot prove that shorthand is unambiguous.

For a reached declared type test, verify the subject identity. Exact
matching needs no parent walk. For `is-a`, prove a match by identity or
verified ancestry. A negative result requires evidence excluding the
requested type, such as a complete chain ending at a known root. Refuse
evaluation on missing, stale or conflicting evidence needed for the
decision. This refusal is not a Boolean and propagates through `not`
and guards. Do not demand runtime ancestry for a skipped branch.

For example, a verified Bug → Ticket chain proves that Bug is a Ticket.
A missing parent record does not prove that Bug is unrelated to Ticket.
With Ticket already bound, `any` starting with literal true can skip
that walk. An ambiguous Ticket binding still fails before evaluation.

#### [dynamic-field-test] Evaluate unknown fields as JSON

Apply these field rules also to Core conditions and Stdlib predicates.
An ad hoc body, an `any` value or an unconstrained extra property of an
open record admits dynamic paths. Defer only checks that depend on the
value. A property step through a non-object or an absent key yields
absence. Read each key literally, including dots and numeric strings.

Compare present dynamic values by JSON equality. A string and a number differ.
Ordering across incompatible kinds returns false. Preserve numeric
distinctions or refuse the request before returning results. For example,
`9007199254740993` must not match its predecessor after rounding.
Runtime mismatch never excuses a malformed expression.

#### [expression-presence] Preserve missing values

A missing path yields absence, distinct from JSON null. A present null
passes `has`. A comparison with either operand absent yields false,
including `ne`. Negation complements the resulting boolean. This draft
extends the keyed query rule to two field operands for review.

| Body | has owner | owner ne "a" | not (owner eq "a") |
| --- | --- | --- | --- |
| `{}` | false | false | true |
| `{"owner":null}` | true | true | true |
| `{"owner":"b"}` | true | true | true |

Evaluate `all` and `any` left to right, stopping on the first decisive
answer. Empty `all` is true and empty `any` is false. Reject unsupported
lowerings rather than replacing a condition with a weaker one.

#### [expression-traversal] Change the current bead for one step

An ad hoc body contributes no outgoing edges. Neither an ID-shaped
object nor a string that looks like a URL declares a reference. A visible
incoming edge still belongs to its declared source if its target constraints
permit that endpoint. Resolve the declared reference path before evaluating.
For an [ordinary reference](model.lumen.md#relationship-occurrence-traverse-stored-references-once)
with an explicit target constraint, test the endpoint at its stored
pin, or at the current head for an unpinned reference. A missing,
retired or type-incompatible endpoint contributes no match in either
direction. Never retry a missing pin at the head.
Outgoing traversal starts
at the source and incoming traversal at the target. Check `where` against
the far endpoint type. A traversal holds if at least one visible edge
reaches a visible bead that satisfies the predicate, which defaults to
true. Evaluate against one read snapshot. No visible neighbor means false.
An evaluation failure or exhausted budget MUST NOT become a negative match.

## Lowering witnesses

For `priority < limit` both operands are expressions. A producer can
emit this same JSON tree in either family.

```json
{"kind":"compare","op":"lt","left":{"kind":"field","path":["priority"]},"right":{"kind":"field","path":["limit"]}}
```

A bead with no outgoing blocker whose owner is present satisfies the
following graph predicate. Reject this tree as a BeadExpression even
though the root is a local operator.

```json
{"kind":"not","expr":{"kind":"via","edge":"blocks","direction":"out","where":{"kind":"has","path":["owner"]}}}
```

A legacy query adapter must account for the old root-relative paths and
the `cond` wrapper. Field-to-field comparison has no general equivalent
in the old field-to-literal leaf. Pattern matching, collection operations
and the complete set of lowering rules remain open.
