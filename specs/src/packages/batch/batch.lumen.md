---
distribution: BDP
status: draft
implementation: none
---

# batch — calls that run as one request

**In development, kept apart.** This package specifies `batch/run`, the REPLACEMENT for
`stdlib/batch`: a batch whose calls can use earlier calls' results (donnabox/lumen#61). It is a
peer of `stdlib` while the design is developed, so the work stays isolated from the packages that
ship (Donna, 2026-12-12). Once it lands, it becomes part of `stdlib` or moves elsewhere; that
placement is decided then.

Its declarations are in plain `lumen` blocks for now, so they generate nothing and no service is
asked to offer them. The [former Stdlib §2.4](https://github.com/gastownhall/bdp/blob/334454a4fbece71f7b3c6ec14532acecd91de4b7/specs/src/packages/stdlib/stdlib.lumen.md#24-batch) records the original types and rules referenced below. Stdlib has retired that declaration.

## Batches: calls that use earlier results

Today an item's `arguments` are literal values, so an item cannot use what an earlier item made:
"create a resource, then attach things to it" works only when the caller proposes the id
(gastownhall/bdp#738). `batch/run` lifts that (Donna, 2026-12-12).

A batch is a small AST, like the protocol's other ones (`Filter`, `QueryExpr`, `JsonPatch`). It
follows Lumen's own nodes, so a batch reads as a Lumen block: a list of steps, each of which calls
one operation, and a final expression that is the batch's result (Donna, 2026-12-12).

1. **A step's result is bound by its label.** A labelled step's result is reported under its
   label, and later steps read it by that label. A step with no label runs and binds nothing.
2. **An argument is an expression:** a literal, a `bindingRef` to a parameter or an earlier step's
   label, or a record or list built from more expressions.
3. **The batch has a result,** an expression built the same way.

A literal is a node of its own, so a caller's data is never read as an instruction: a value that
looks like a `bindingRef` inside a `literal` is just data. Nothing in it needs escaping.

```lumen
---: A value in a batch: an argument of a call, or the batch's result.
type BatchExpr is union {
  ---: A JSON value, taken exactly as written.
  literal    { value: any }
  ---: A parameter or an earlier step's result, by name, then a path into its value.
  bindingRef { name: LocalName, path?: FieldPath }
  ---: An object built member by member.
  record     { members: [ { name: string, value: BatchExpr } ] }
  ---: A list built element by element.
  list       { items: [ BatchExpr ] }
}

---: One argument of a call: a parameter name of the operation, and the expression that gives it.
type CallArgument {
  ---: The operation's parameter, as in [[core.lumen#Request]].
  name:  string,
  ---: The argument's value.
  value: BatchExpr
}

---: One call of an operation, as `BatchItem` names one.
type Call {
  ---: The operation to run, as `BatchItem.op`.
  op:        PathString,
  ---: Its arguments, by name.
  arguments: [ CallArgument ]
}

---: One step of a batch: a call, and the label its result is bound to, if any.
type Step {
  ---: The step's label: what a later `bindingRef` reads, and the `id` of its `BatchResult`.
  label?: LocalName,
  ---: The call the step makes.
  call:   Call
}

---: The body of a batch: its steps in the order they run, then its result.
type Batch {
  ---: The steps, in the order they run.
  steps:   [ Step ],
  ---: The batch's result. Absent means the response has none.
  result?: BatchExpr
}

---: What `batch/run` answers.
type BatchResponse {
  ---: One `BatchResult` per step, in step order; see the rules for its `id`.
  results: [ BatchResult ],
  ---: The batch's result, when the batch declares one and every step it reads succeeded.
  result?: any
}

---: Run a batch: many calls in one request, where a call may use earlier results.
---bdp.path: batch/run
command run(
    ---: The batch's inputs, by name.
    parameters: [ { name: LocalName, value: any } ] = [],

    ---: The steps and the result.
    batch: Batch,

    ---: `false` (the default) runs the steps best-effort; `true` commits all or nothing.
    atomic: bool = false
  ) -> BatchResponse
```

`batch/run` takes what `stdlib/batch` took and generalises it. `items` becomes `batch.steps`, and
each named property of an item's argument object becomes a `CallArgument` whose value is an expression.
`atomic` is unchanged. It adds two members: `parameters`, the batch's inputs in
a list of name/value pairs, and `batch.result`. It answers an object: each step's
`BatchResult`, as `stdlib/batch` declared them, and the batch's result when one is declared.

**It covers everything `stdlib/batch` did.** A batch with no parameters, no result, and only
`literal` arguments is a plain batch of literal items, so the replacement leaves nothing behind.

**How the nodes match Lumen's.** A batch is a Lumen block, which Lumen already defines as steps
followed by a final expression that supplies the block's result.

| batch | Lumen |
|---|---|
| `Batch { steps, result }` | a `Block`: its steps, then a final bare expression as its result |
| `Step { label, call }` | a `Step` whose `StepPrefix.label` is the label |
| `Call { op, arguments }` | `CallExpression { callee, arguments }` |
| `CallArgument { name, value }` | `CallArgument { name?, value }`; the name is required here |
| `bindingRef { name, path }` | `ReferenceExpression`, then `MemberExpression` / `IndexExpression` |
| `literal`, `record`, `list` | `LiteralExpression`, `RecordExpression`, `ArrayExpression` |

A call appears only as a step, never inside an expression, so every call has a `BatchResult`. A
batch holds no `let`: in Lumen a `let` binds a pure value, and every step here makes a call.

**Example.** A `batch/run` request that creates an issue the service names, then gives it an edge
and a comment. Both read the new id from the step labelled `make`; the scope and title are the
batch's parameters, and the edge's step has no label because nothing reads it. Read as Lumen, it
is:

```text
make: create(scope = scope, type = "issue/task", body = { title: title })
issue/dep/add(source = { id: make.id }, target = { id: "B" })
note: issue/comment(issue = { id: make.id }, body = "Opened by the build check.")
make.id
```

On the wire:

```json
{ "atomic": true,
  "parameters": [ { "name": "scope", "value": "https://beads.example/team" },
                  { "name": "title", "value": "Fix the build" } ],
  "batch": {
    "steps": [
      { "label": "make", "call": { "op": "create", "arguments": [
          { "name": "scope", "value": { "kind": "bindingRef", "name": "scope" } },
          { "name": "type",  "value": { "kind": "literal", "value": "issue/task" } },
          { "name": "body",  "value": { "kind": "record", "members": [
              { "name": "title", "value": { "kind": "bindingRef", "name": "title" } } ] } } ] } },
      { "call": { "op": "issue/dep/add", "arguments": [
          { "name": "source", "value": { "kind": "record", "members": [
              { "name": "id", "value": { "kind": "bindingRef", "name": "make", "path": ["id"] } } ] } },
          { "name": "target", "value": { "kind": "literal", "value": { "id": "B" } } } ] } },
      { "label": "note", "call": { "op": "issue/comment", "arguments": [
          { "name": "issue", "value": { "kind": "record", "members": [
              { "name": "id", "value": { "kind": "bindingRef", "name": "make", "path": ["id"] } } ] } },
          { "name": "body", "value": { "kind": "literal", "value": "Opened by the build check." } } ] } } ],
    "result": { "kind": "bindingRef", "name": "make", "path": ["id"] } } }
```

The response's `results` have the ids `"make"`, `"1"` and `"note"`: the unlabelled edge step is
reported under its position.

`create` answers with a pinned reference (`{ id, rev }`), so `make` with path `["id"]` reads the
bare id string. The edge and the comment name the new issue by id alone, so neither is pinned to
the revision `create` made.

### Rules

The rules a service follows once it offers `batch/run`. They are written as rules, not
requirements, until then.

- **`stdlib/batch`'s rules carry over.** `[batch-atomic-rollback]`, `[batch-whole-request-fault]`,
  `[batch-transport-status]` and `[batch-item-faults-wrapped]` apply to `batch/run` as written,
  with `maxBatch` counting its steps. A call whose `op` is `batch/run` or `stdlib/batch` faults
  the whole request (`nested-batch-unsupported`).
- **A `BatchExpr` is tagged by `kind`,** as `QueryExpr` is ([[stdlib.lumen#QueryExpr]]):
  `{"kind":"literal","value":…}`, `{"kind":"bindingRef","name":…,"path"?:…}`,
  `{"kind":"record","members":[…]}`, `{"kind":"list","items":[…]}`.
- **Labels and parameter names are `LocalName`s:** a letter, then letters, digits, `_` or `-`
  (`^[A-Za-z][A-Za-z0-9_-]*$`). They are case-sensitive: `make` and `Make` are different names.
- **A `BatchResult`'s `id` is a string.** For a labelled step it is the label. For an unlabelled
  step it is the step's position in `steps`, counted from 0, in decimal (`"0"`, `"1"`, …). A label
  starts with a letter, so the two never collide.
- **Names are unique and reach backward.** Parameter names and step labels are unique together in
  the request, and the member names of one `record` are unique too. A step's `bindingRef` names a
  parameter or the label of a step EARLIER in `steps`; a step's label is not visible in its own
  call. A repeated name (of a parameter, a label or a `record` member), an unknown name, or a name
  that reaches forward or names its own step faults the whole request with a bare `Problem`
  (`invalid-parameter`) before any call runs, as `[batch-whole-request-fault]` does.
- **The batch result reads any label.** Its `bindingRef`s may name any parameter or any step's
  label, since it is built after every step.
- **An expression is evaluated just before its call runs.** A `literal` gives its value as written.
  A `bindingRef` gives the parameter's value or the step's success value, read along `path`. A
  `record` gives an object of its members; a `list` gives a list of its items, in order.
- **A path reads one value, or one per element.** A `FieldPath` segment is an object key on an
  object, and an index (`"0"`) or `"*"` on a list. `"*"` reads the rest of the path on every
  element and gives a list, in element order. A segment that does not resolve faults the CALL that
  reads it (`invalid-parameter`), not the request.
- **There is no spread.** A list, such as one a `"*"` path gives, is one value wherever it goes: one
  member of a `record`, one item of a `list`, or one whole argument.
- **The type check is the operation's.** An evaluated argument is checked against the operation's
  parameter type exactly as a literal argument is.
- **A source that did not succeed cancels its readers.** In a best-effort batch, a step whose
  arguments read an earlier step whose outcome is not `success` does not run and settles
  `canceled { reason: "source-not-success" }`. In an atomic batch the first non-success already
  rolls everything back (`[batch-atomic-rollback]`).
- **The batch result is built last,** after every step settles, and only when every step it reads
  succeeded and every path it reads resolves. Otherwise the response has no result; the steps' own
  results stand, and nothing is rolled back because of it.
- **The scope is settled before anything runs** (`[batch-single-scope]`). An argument whose
  parameter type is `Scope` reads no step: it is built from literals and parameters only. Every
  such argument is evaluated before the first call runs, and each must name the scope the batch is
  addressed to: `batch/run` takes no `scope` of its own, so that one scope is its address.
  Otherwise the whole request faults with a bare `Problem` (`invalid-parameter`) and no call runs.

**How asbuilt's `applyBatch` maps onto a batch** (a note; asbuilt is unchanged). A create item's
`key` is its step's label. asbuilt's `key` is any string, but a label is a `LocalName`, so a key
that is not one (such as `"1"`, `"a.b"` or `"_x"`) is renamed to a `LocalName` that no other label
uses. A `Ref` with `key` is a `bindingRef` to that label with `path: ["id"]`. A `metadata_refs`
entry is a `bindingRef` member of the create body's `metadata` record, reaching backward only;
asbuilt's forward reach (a create naming an issue a later item creates) becomes a `patch` call
after both creates. The response's `keys` map is a batch result: a `record` of `bindingRef`s to
the creates' ids, whose member names are the ORIGINAL keys, since a record member name is any
string.
