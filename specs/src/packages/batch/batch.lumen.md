# batch — calls that run as one request

**In development, kept apart.** This package specifies `batch/run`, the REPLACEMENT for
`stdlib/batch`: a batch whose calls can use earlier calls' results (donnabox/lumen#61). It is a
peer of `stdlib` while the design is developed, so the work stays isolated from the packages that
ship (Donna, 2026-12-12). Once it lands, it becomes part of `stdlib` or moves elsewhere; that
placement is decided then.

Its declarations are in plain `lumen` blocks for now, so they generate nothing and no service is
asked to offer them. When implementation starts (planned from about 2026-12-14), they become
`lumen!` blocks. Nobody has implemented `stdlib/batch` ([[stdlib.lumen#batch]]), so nothing
migrates: it stays declared in stdlib §2.4 only until this replacement lands, and is retired then.

## Batches: calls that use earlier results

Today an item's `arguments` are literal values, so an item cannot use what an earlier item made:
"create a resource, then attach things to it" works only when the caller proposes the id
(gastownhall/bdp#738). `batch/run` lifts that (Donna, 2026-12-12).

A batch is a small AST, like the protocol's other ones (`Filter`, `QueryExpr`, `JsonPatch`). It
follows Lumen's own expression nodes, so a batch reads as a function body: a list of `let`
bindings, each of which calls one operation, and a result built from what they bound.

1. **Every call is bound to a name** by a `let`. Its result is reported under that name, and later
   calls read it by that name.
2. **An argument is an expression:** a literal, a `bindingRef` to a parameter or an earlier binding,
   or a record or list built from more expressions.
3. **The batch has a result,** an expression built the same way.

A literal is a node of its own, so a caller's data is never read as an instruction: a value that
looks like a `bindingRef` inside a `literal` is just data. Nothing in it needs escaping.

```lumen
---: A value in a batch: an argument of a call, or the batch's result.
type BatchExpr is union {
  ---: A JSON value, taken exactly as written.
  literal    { value: any }
  ---: A parameter or an earlier binding, by name, then a path into its value.
  bindingRef { name: string, path?: FieldPath }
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

---: One step of a batch: a call, and the name its result is bound to.
type Let {
  ---: The binding's name: what a later `bindingRef` reads, and the `id` of its `BatchResult`.
  name:  string,
  ---: The call that gives the binding its value.
  value: Call
}

---: The body of a batch: its bindings in the order they run, then its result.
type Batch {
  ---: The steps, in the order they run.
  bindings: [ Let ],
  ---: The batch's result. Absent means the response has none.
  result?:  BatchExpr
}

---: What `batch/run` answers.
type BatchResponse {
  ---: One `BatchResult` per binding, in binding order, each with the binding's name as its `id`.
  results: [ BatchResult ],
  ---: The batch's result, when the batch declares one and every binding it reads succeeded.
  result?: any
}

---: Run a batch: many calls in one request, where a call may use earlier results.
---bdp.path: batch/run
command run(
    ---: The batch's inputs, by name.
    parameters: [ { name: string, value: any } ] = [],

    ---: The bindings and the result.
    batch: Batch,

    ---: `false` (the default) runs the bindings best-effort; `true` commits all or nothing.
    atomic: bool = false
  ) -> BatchResponse
```

`batch/run` takes what `stdlib/batch` took and generalises it. `items` becomes `batch.bindings`, and
each item's literal `{ name, value }` argument becomes a `CallArgument` whose value is an expression.
`atomic` is unchanged. It adds two members: `parameters`, the batch's inputs in
[[core.lumen#Request]]'s name/value shape, and `batch.result`. It answers an object: each binding's
`BatchResult`, as `stdlib/batch` declared them, and the batch's result when one is declared.

**It covers everything `stdlib/batch` did.** A batch with no parameters, no result, and only
`literal` arguments is a plain batch of literal items, so the replacement leaves nothing behind.

**How the nodes match Lumen's.** A batch is a Lumen function body, with one change Lumen makes for
BDP: a `let` here binds an operation call, which has effects. In Lumen a `let` binds a pure
expression, and an effectful call is a step.

| batch | Lumen |
|---|---|
| `Batch { bindings, result }` | `FunctionBody { bindings, result }` |
| `Let { name, value }` | `LetForm { name, value }`, whose value here is a `Call` |
| `Call { op, arguments }` | `CallExpression { callee, arguments }` |
| `CallArgument { name, value }` | `CallArgument { name?, value }`; the name is required here |
| `bindingRef { name, path }` | `ReferenceExpression`, then `MemberExpression` / `IndexExpression` |
| `literal`, `record`, `list` | `LiteralExpression`, `RecordExpression`, `ArrayExpression` |

A call appears only as a binding's value, never inside an expression, so every call has a name and
a `BatchResult`.

**Example.** A `batch/run` request that creates an issue the service names, then gives it an edge
and a comment. Both read the new id from the `make` binding; the scope and title are the batch's
parameters. Read as Lumen, it is:

```text
let make  = create(scope = scope, type = "issue/task", body = { title: title })
let block = issue/dep/add(source = { id: make.id }, target = { id: "B" })
let note  = issue/comment(issue = { id: make.id }, body = "Opened by the build check.")
make.id
```

On the wire:

```json
{ "atomic": true,
  "parameters": [ { "name": "scope", "value": "https://beads.example/team" },
                  { "name": "title", "value": "Fix the build" } ],
  "batch": {
    "bindings": [
      { "name": "make", "value": { "op": "create", "arguments": [
          { "name": "scope", "value": { "kind": "bindingRef", "name": "scope" } },
          { "name": "type",  "value": { "kind": "literal", "value": "issue/task" } },
          { "name": "body",  "value": { "kind": "record", "members": [
              { "name": "title", "value": { "kind": "bindingRef", "name": "title" } } ] } } ] } },
      { "name": "block", "value": { "op": "issue/dep/add", "arguments": [
          { "name": "source", "value": { "kind": "record", "members": [
              { "name": "id", "value": { "kind": "bindingRef", "name": "make", "path": ["id"] } } ] } },
          { "name": "target", "value": { "kind": "literal", "value": { "id": "B" } } } ] } },
      { "name": "note", "value": { "op": "issue/comment", "arguments": [
          { "name": "issue", "value": { "kind": "record", "members": [
              { "name": "id", "value": { "kind": "bindingRef", "name": "make", "path": ["id"] } } ] } },
          { "name": "body", "value": { "kind": "literal", "value": "Opened by the build check." } } ] } } ],
    "result": { "kind": "bindingRef", "name": "make", "path": ["id"] } } }
```

`create` answers with a pinned reference (`{ id, rev }`), so `make` with path `["id"]` reads the
bare id string. The edge and the comment name the new issue by id alone, so neither is pinned to
the revision `create` made.

### Rules

The rules a service follows once it offers `batch/run`. They are written as rules, not
requirements, until then.

- **`stdlib/batch`'s rules carry over.** `[batch-atomic-rollback]`, `[batch-whole-request-fault]`,
  `[batch-transport-status]` and `[batch-item-faults-wrapped]` apply to `batch/run` as written,
  with `maxBatch` counting its bindings. A call whose `op` is `batch/run` or `stdlib/batch` faults
  the whole request (`nested-batch-unsupported`).
- **A `BatchExpr` is tagged by `kind`,** as `QueryExpr` is ([[stdlib.lumen#QueryExpr]]):
  `{"kind":"literal","value":…}`, `{"kind":"bindingRef","name":…,"path"?:…}`,
  `{"kind":"record","members":[…]}`, `{"kind":"list","items":[…]}`.
- **Names are unique and reach backward,** as Lumen's `let` does. Parameter names and binding names
  are unique together in the request, and the member names of one `record` are unique too. A
  `bindingRef` names a parameter or a binding EARLIER in `bindings`; a binding's name is not visible
  in its own call. A repeated name (of a parameter, a binding or a `record` member), an unknown
  name, or a name that reaches forward or names its own binding faults the whole request with a
  bare `Problem` (`invalid-parameter`) before any call runs, as `[batch-whole-request-fault]` does.
- **An expression is evaluated just before its call runs.** A `literal` gives its value as written.
  A `bindingRef` gives the parameter's value or the binding's success value, read along `path`. A
  `record` gives an object of its members; a `list` gives a list of its items, in order.
- **A path reads one value, or one per element.** A `FieldPath` segment is an object key on an
  object, and an index (`"0"`) or `"*"` on a list. `"*"` reads the rest of the path on every
  element and gives a list, in element order. A segment that does not resolve faults the CALL that
  reads it (`invalid-parameter`), not the request.
- **There is no spread.** A list, such as one a `"*"` path gives, is one value wherever it goes: one
  member of a `record`, one item of a `list`, or one whole argument.
- **The type check is the operation's.** An evaluated argument is checked against the operation's
  parameter type exactly as a literal argument is.
- **A source that did not succeed cancels its readers.** In a best-effort batch, a binding whose
  arguments read an earlier binding whose outcome is not `success` does not run and settles
  `canceled { reason: "source-not-success" }`. In an atomic batch the first non-success already
  rolls everything back (`[batch-atomic-rollback]`).
- **The batch result is built last,** after every binding settles, and only when every binding it
  reads succeeded and every path it reads resolves. Otherwise the response has no result; the
  bindings' own results stand, and nothing is rolled back because of it.
- **The scope is settled before anything runs** (`[batch-single-scope]`). An argument whose
  parameter type is `Scope` reads no binding: it is built from literals and parameters only. Every
  such argument is evaluated before the first call runs, and each must name the scope the batch is
  addressed to: `batch/run` takes no `scope` of its own, so that one scope is its address.
  Otherwise the whole request faults with a bare `Problem` (`invalid-parameter`) and no call runs.

**How asbuilt's `applyBatch` maps onto a batch** (a note; asbuilt is unchanged). A create item's
`key` is its binding's name. A `Ref` with `key` is a `bindingRef` to that binding with
`path: ["id"]`. A `metadata_refs` entry is a `bindingRef` member of the create body's `metadata`
record, reaching backward only; asbuilt's forward reach (a create naming an issue a later item
creates) becomes a `patch` call after both creates. The response's `keys` map is a batch result: a
`record` of `bindingRef`s to the creates' ids.
