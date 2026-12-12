# batch — plans that run as one request

**In development, kept apart.** This package specifies `batch/run`, the REPLACEMENT for
`stdlib/batch`: a plan runner (donnabox/lumen#61: an operation body is a plan, and a plan runs as
one batch). It is a peer of `stdlib` while the design is developed, so the work stays isolated from
the packages that ship (Donna, 2026-12-12). Once it lands, it becomes part of `stdlib` or moves
elsewhere; that placement is decided then.

Its declarations are in plain `lumen` blocks for now, so they generate nothing and no service is
asked to offer them. When implementation starts (planned from about 2026-12-14), they become
`lumen!` blocks. Nobody has implemented `stdlib/batch` ([[stdlib.lumen#batch]]), so nothing
migrates: it stays declared in stdlib §2.4 only until this replacement lands, and is retired then.

## Plans: items that use earlier results

Today an item's `arguments` are literal values, so an item cannot use what an earlier item made:
"create a resource, then attach things to it" works only when the caller proposes the id
(gastownhall/bdp#738). A plan lifts that. `batch/run` replaces `stdlib/batch` with a plan runner
(Donna, 2026-12-12). A plan adds three things to a batch:

1. **Every item's result has a name:** its `id`, which later items refer to.
2. **An argument can take its value from a source:** a path into an earlier item's result, or a
   parameter of the plan.
3. **The plan has a result,** built the same way, from literals and sources.

A resolved value goes into an argument as a **splice**: a typed instruction beside the literal value,
never a marker inside it. A marker such as `${step.id}` would collide with a caller's own data, has
no escape, and cannot be type-checked.

```lumen
---: One argument of a batch item: a literal value, with resolved values written into it.
type BatchArgument {
  ---: The argument's name, as in [[core.lumen#Request]].
  name:     string,
  ---: The literal part. Absent when a splice at `""` supplies the whole value.
  value?:   any,
  ---: Resolved values to write into `value`, in order.
  splices?: [ Splice ]
}

---: One resolved value, and where in the argument it goes.
type Splice {
  ---: Where the value goes, as a JSON Pointer into `value`. `""` is the whole value.
  at:   JsonPointer,
  ---: Where the value comes from.
  from: Source
}

---: Where a resolved value comes from.
type Source is union {
  ---: An earlier item's success value, by the item's `id`, then a path into it.
  result    { item: string, path?: FieldPath },
  ---: A parameter of the plan, by name, then a path into it.
  parameter { name: string, path?: FieldPath }
}

---: The plan's own result: a literal value, with resolved values written into it.
type PlanResult {
  ---: The literal part. Absent when a splice at `""` supplies the whole value.
  value?:   any,
  ---: Resolved values to write into `value`, in order.
  splices?: [ Splice ]
}

---: One step of a plan: a `BatchItem` whose arguments may take resolved values.
type PlanItem {
  ---: The item's name: echoed on its result, and what a later `result` source names.
  id:        string,
  ---: The operation to run, as `BatchItem.op`.
  op:        PathString,
  ---: Its inputs, each a literal value with splices.
  arguments: [ BatchArgument ]
}

---: What `batch/run` answers.
type PlanResponse {
  ---: One `BatchResult` per item, in item order.
  items:   [ BatchResult ],
  ---: The plan's result, when the request declares one and every item it reads succeeded.
  result?: any
}

---: Run a plan: many invocations in one request, where items may use earlier results.
---bdp.path: batch/run
command run(
    ---: The plan's inputs, by name.
    parameters: [ { name: string, value: any } ] = [],

    ---: The steps, in the order they run.
    items: [ PlanItem ],

    ---: How to build the plan's result. Absent means the response has none.
    result?: PlanResult,

    ---: `false` (the default) runs the items best-effort; `true` commits all or nothing.
    atomic: bool = false
  ) -> PlanResponse
```

`batch/run` takes everything `stdlib/batch` took (`items`, `atomic`) and adds two members:
`parameters`, the plan's inputs in [[core.lumen#Request]]'s name/value shape, and `result`, how to
build the plan's result. Each item's arguments may carry splices. It answers an object: each item's
`BatchResult`, as `stdlib/batch` declared them, and the plan's result when one is declared.

**It covers everything `stdlib/batch` did.** A request with no parameters, no splices and no result
is a plain batch of literal items, so the replacement leaves nothing behind.

**Example.** A `batch/run` request that creates an issue the service names, then gives it an edge
and a comment. Both read the new id from the `make` item; the scope and title are the plan's
parameters:

```json
{ "atomic": true,
  "parameters": [ { "name": "scope", "value": "https://beads.example/team" }, { "name": "title", "value": "Fix the build" } ],
  "items": [
    { "id": "make", "op": "create",
      "arguments": [ { "name": "scope", "splices": [ { "at": "", "from": { "parameter": { "name": "scope" } } } ] },
                     { "name": "type", "value": "issue/task" },
                     { "name": "body", "value": { "title": null },
                       "splices": [ { "at": "/title", "from": { "parameter": { "name": "title" } } } ] } ] },
    { "id": "block", "op": "issue/dep/add",
      "arguments": [ { "name": "source", "value": { "id": null },
                       "splices": [ { "at": "/id", "from": { "result": { "item": "make", "path": ["id"] } } } ] },
                     { "name": "target", "value": { "id": "B" } } ] },
    { "id": "note", "op": "issue/comment",
      "arguments": [ { "name": "issue", "value": { "id": null },
                       "splices": [ { "at": "/id", "from": { "result": { "item": "make", "path": ["id"] } } } ] },
                     { "name": "body", "value": "Opened by the build check." } ] } ],
  "result": { "splices": [ { "at": "", "from": { "result": { "item": "make", "path": ["id"] } } } ] } }
```

`create` answers with a pinned reference (`{ id, rev }`), so `["id"]` reads the bare id string, and
the splice at `/id` writes that string. The edge and the comment
name the new issue by id alone, so neither is pinned to the revision `create` made.

### Rules

The rules a service follows once it offers plans. They are written as rules, not requirements, until
then.

- **`stdlib/batch`'s rules carry over.** `[batch-atomic-rollback]`, `[batch-whole-request-fault]`,
  `[batch-transport-status]` and `[batch-item-faults-wrapped]` apply to `batch/run` as written, with
  `maxBatch` counting its items. An item whose `op` is `batch/run` faults the whole
  request (`nested-batch-unsupported`).
- **Names are unique and reach backward.** Item `id`s are unique in the request. A `result` source
  names an item EARLIER in `items`. A repeated `id`, an unknown name, or a name that reaches forward
  or names its own item faults the whole request with a bare `Problem` (`invalid-parameter`) before
  any item runs, as `[batch-whole-request-fault]` does.
- **A path reads one value, or one per element.** A `FieldPath` segment is an object key on an
  object, and an index (`"0"`) or `"*"` on a list. `"*"` reads the rest of the path on every element
  and gives a list, in element order. A segment that does not resolve faults the ITEM that reads it
  (`invalid-parameter`), not the request.
- **A splice writes one whole value.** It replaces what is at `at`; `at: ""` is the whole argument.
  A list, such as one a `"*"` path gives, goes in as one value: there is no spread.
  Splices apply in order, after the literal `value`. A pointer whose parent does not exist in
  `value` faults the item (`invalid-parameter`). A splice never edits inside a string.
- **The type check is the operation's.** A spliced argument is checked against the item operation's
  parameter type exactly as a literal argument is, after every splice is written.
- **A source that did not succeed cancels its readers.** In a best-effort batch, an item that reads
  an earlier item whose outcome is not `success` does not run and settles
  `canceled { reason: "source-not-success" }`. In an atomic batch the first non-success already
  rolls everything back (`[batch-atomic-rollback]`).
- **The plan result is built last,** after every item settles, and only when every item it reads
  succeeded; otherwise the response has no plan result.
- **Parameters are the plan's inputs,** checked by name; a `parameter` source naming none faults the
  whole request (`invalid-parameter`).
- **The scope is settled before anything runs** (`[batch-single-scope]`). An argument whose parameter
  type is `Scope` takes a literal or a `parameter` source, never a `result` source. Every such
  argument is resolved before the first item runs, and each must name the scope the batch is
  addressed to: `batch/run` takes no `scope` of its own, so that one scope is its address. Otherwise
  the whole request faults with a bare `Problem` (`invalid-parameter`) and no item runs.

**How asbuilt's `applyBatch` maps onto plans** (a note; asbuilt is unchanged). A create item's `key`
is the item's `id`. A `Ref` with `key` is a `result` source with `path: ["id"]`, spliced at `""`. A
`metadata_refs` entry is a splice at `/metadata/<name>` on the create's body, reaching backward only;
asbuilt's forward reach (a create naming an issue a later item creates) becomes a `patch` item after
both creates. The response's `keys` map is a plan result built from the creates' ids.
