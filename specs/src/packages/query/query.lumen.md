# query — the query predicate, redesigned

**In development, kept apart.** This package redesigns the predicate of `stdlib/query`,
`QueryExpr` ([[stdlib.lumen#QueryExpr]]). It is not a new operation. `stdlib/query`, and every
stdlib operation that takes `where: QueryExpr`, keep their names and parameters; once the design
is done, the new `QueryExpr` is folded into `stdlib` in place of today's (Donna, 2026-12-12). It is
a sister to the `batch` package, kept apart the same way so the design can be iterated without
touching the packages that ship.

Its declarations are in plain `lumen` blocks for now, so they generate nothing, and it is excluded
from the generators (`scripts/pack_sources.py`). No released implementation parses `QueryExpr`
(code search, and bdp-rs main per Shelly, 2026-12-12). Two unmerged consumers emit today's shape;
they are listed under *Folding into stdlib*.

## Why it changes

Today `QueryExpr` wraps core's `listCondition` instead of re-listing it:

```
QueryExpr = all { of } | any { of } | not { expr } | cond { condition: listCondition } | via { … }
```

That gives a query two negations with different field names (`not.expr` here, `not.condition` in
core) and puts every leaf one layer down: `{"kind":"cond","condition":{"kind":"compare",…}}`. A
core `Filter` is not a valid query without rewrapping each condition. And one Lumen `!` would lower
to two different BDP shapes (donnabox/lumen#103, Q1).

Donna ruled to reshape it (2026-12-12, Q1 in donnabox/lumen#103). Getting the design right comes
first; which release carries it is Donna's call.

## The predicate

`QueryExpr` is a **closed superset** of core's `listCondition`. It re-lists every one of
`listCondition`'s arms with the same names and fields, adds `all`, `any` and `via`, and has exactly
one `not`, which takes a `QueryExpr`. It is not an extension of `listCondition`, which stays closed
(core's axiom: `union` is for closed sum types): core's `Filter` never admits `all`, `any` or
`via`.

So:
- **Every `listCondition` is a `QueryExpr`,** with the same encoding and the same meaning. A core
  `not` is a valid `QueryExpr` `not`, because its `condition` is a `listCondition`, and every
  `listCondition` is a `QueryExpr`.
- **A core `Filter` `[c₁, c₂]` is exactly the query `{"kind":"all","of":[c₁, c₂]}`.** Nothing is
  rewrapped.
- **The reverse does not hold.** A `QueryExpr` that uses `all`, `any` or `via`, at any depth, is not
  a `listCondition`.

Lumen has no form yet for spreading one union's arms into another, so the leaf arms are restated
here, and [query-leaves-match-core] keeps them from drifting.

```lumen
---: The full query predicate: core's field conditions, combined with and, or and not, plus edge traversal.
type QueryExpr is union {
  ---: Compare a field to a value with a scalar operator (or set membership, `in`). As core's `compare`.
  compare     { field: FieldPath, op: "eq"|"ne"|"lt"|"le"|"gt"|"ge"|"in", value: any }
  ---: Match a field's text against a pattern. As core's `matches`.
  matches     { field: FieldPath, pattern: string, using: "substring"|"glob"|"regex" }
  ---: The field is present (a `null` value counts as present). As core's `has`.
  has         { field: FieldPath }
  ---: The field is absent. As core's `missing`.
  missing     { field: FieldPath }
  ---: A list field contains the value. As core's `contains`.
  contains    { field: FieldPath, value: any }
  ---: A list field contains any of the values. As core's `containsAny`.
  containsAny { field: FieldPath, values: [ any ] }
  ---: A list field does not contain the value. As core's `excludes`.
  excludes    { field: FieldPath, value: any }
  ---: Test a resource's type, by refinement membership or exact equality. As core's `isType`.
  isType      { type: TypeRef, match: "exact" | "is-a" = "is-a" }
  ---: Negation: matches exactly when `condition` does not. Wider than core's `not`, which it accepts.
  not         { condition: QueryExpr }
  ---: Conjunction: every sub-expression holds. An empty `of` is true.
  all         { of: [ QueryExpr ] }
  ---: Disjunction: at least one sub-expression holds. An empty `of` is false.
  any         { of: [ QueryExpr ] }
  ---: Traverse a relationship and match on the far end.
  via         { edge: PathString, direction: "out" | "in" = "out", where?: QueryExpr }
}
```

- `via` holds when some neighbor reached over `edge` (a `rel<>` type-path) in `direction`
  satisfies `where`. With no `where`, any such neighbor will do. A resource with no such neighbor
  does not match.

**Absence is unchanged.** A condition on a member a resource lacks does not match that resource
([[core.lumen#listCondition]]), and that holds for `ne` too. So `ne` never matches a resource
without the member. To ask "is not", counting resources that lack the member, write `not` over
`eq`: `{"kind":"not","condition":{"kind":"compare","field":["body","pinned"],"op":"eq","value":true}}`.

## How it reads as Lumen

This is the lowering donnabox/lumen#103 reviews. The Lumen forms on the left depend on Lumen 0.3.1
work: a predicate rule for absent fields (F1), a predicate's subject `r` (F2), text-match
intrinsics (F3) and a graph operator (F4). The shape on the right is what this package fixes now.

| Lumen (proposed) | `QueryExpr` |
|---|---|
| `a && b && c` | `all { of: [a, b, c] }`, flattened |
| `a \|\| b` | `any { of: [a, b] }`, flattened |
| `!a` | `not { condition: a }` |
| `r.body.x == v`, `!=`, `<`, `<=`, `>`, `>=` | `compare` with `eq` … `ge` |
| `r.body.x in [v₁, v₂]` | `compare` with `in` |
| `v in r.body.xs` (a list) | `contains` |
| `"k" in r.body` (a record) | `has { field: ["body", "k"] }` |
| `r is T` | `isType { match: "is-a" }` |
| `regex(r.body.x, p)`, `glob(…)`, `contains(…)` | `matches` |
| `r.out(E).any((n) => p)` | `via { edge: E, direction: "out", where: p }` |

## Requirements

- **[query-leaves-match-core]** Every arm of `QueryExpr` except `not`, `all`, `any` and `via` has
  the same name, the same fields, the same defaults and the same meaning as the arm of
  [[core.lumen#listCondition]] it restates. A change to one is a change to both, in one PR.
- **[query-one-not]** `QueryExpr` has exactly one `not` arm. A core `not` (whose `condition` is a
  `listCondition`) is a valid `QueryExpr` `not` and means the same. The lowering to JSON Schema has
  one branch for kind `not`, so a core `not` never matches two branches of a `oneOf`.
- **[query-kinds-disjoint]** Without a `cond` wrapper, a query's own kinds and core's condition
  kinds share one `kind` namespace. `all`, `any` and `via` never name a core condition kind
  ([[core.lumen#ConditionKind]]), so core never adds a condition called `all`, `any` or `via`, and
  every `kind` in a `QueryExpr` names exactly one arm. A new core condition kind is added to
  `QueryExpr` in the same PR ([query-leaves-match-core]). An evaluator dispatches `not` once and
  recurses into its `condition` as a `QueryExpr` (Connie, 2026-12-12).
- **[query-floor]** A core `Filter` `[c₁, …, cₙ]` passed where a `QueryExpr` is expected means
  exactly `{"kind":"all","of":[c₁, …, cₙ]}`. A service that accepts a flat `Filter` as `where`
  treats it so.
- **[query-wire-encoding]** A `QueryExpr` is internally tagged with a `kind` discriminator equal to
  the arm name in kebab-case, the convention of [[core.lumen#Outcome]] and [[core.lumen#listCondition]]:
  `{"kind":"all","of":[…]}`, `{"kind":"any","of":[…]}`, `{"kind":"not","condition":…}`,
  `{"kind":"via","edge":…,"direction":"out"|"in","where"?:…}`, and each leaf in core's own
  encoding (`{"kind":"compare","field":["body","status"],"op":"eq","value":"open"}`).
- **[query-caps]** Which kinds a service must accept (see open question O1 for the choice):
  - The leaf kinds (`compare` … `isType`) are bounded by the scope's
    [[core.lumen#EnumerateCaps]] `conditions`. A leaf whose kind the scope does not advertise
    faults as the same condition does in `enumerate`'s `where`.
  - A service that offers `query` accepts `all`, `any` and `not`, at any depth.
  - `via` may be capability-gated, and faults `query-capability-unsupported` where it is not
    offered.

## Moving from today's shape

| Today | Redesigned |
|---|---|
| `{"kind":"cond","condition":c}` | `c` |
| `{"kind":"not","expr":e}` | `{"kind":"not","condition":e}` |
| `{"kind":"all","of":[…]}`, `{"kind":"any","of":[…]}`, `{"kind":"via",…}` | unchanged |

The rewrite is mechanical, so a fixture or a client converts with a few lines.

## Folding into stdlib

When the design is done, one PR replaces [[stdlib.lumen#QueryExpr]] with this type, rewrites
stdlib's `QueryExpr` prose and its `[queryexpr-wire-encoding]` requirement, and deletes this
package. The target is BDP 0.2.3's RC6, beside asdesired's fold, so beads repins once; if the design
needs longer, Donna decides where it lands (Donna, 2026-12-12). That PR also updates (Lydia,
2026-12-12):
- the conformance kit, which evaluates `QueryExpr`: `evaluate.mjs`, `readonly-operations.mjs`, its
  fixtures, and the read-only kit's document (Connie);
- `scripts/lumen-to-callables.py`, if it names `cond` or `expr`;
- bdp-rs: its main branch doesn't parse `QueryExpr`, but draft donnabox/bdp-rs#52 emits the `cond`
  shape for projected filter flags (`crates/bdp-cli/src/project.rs`), and its test fixture copies
  the asdesired corpus (Shelly, 2026-12-12);
- the asdesired test corpus in beads (gastownhall/beads#392), which expects the `cond` shape.
Nothing anywhere depends on `not { expr }`.

## Open questions

- **O1. Is `not` bounded by `EnumerateCaps.conditions`?** Core lists `not` among the condition
  kinds a scope advertises for `enumerate`. Today a `query` service must accept `not` whatever
  `conditions` says. The draft keeps that promise: `query` always accepts `not`, and `conditions`
  bounds only the eight field conditions. The alternative is that `conditions` bounds `not` in a
  query too, so a scope without it can't negate. Recommend the draft's rule: negation is a
  combinator in a query, and dropping it would narrow what `query` promises today.
- **O2. Should `via` match `stdlib/graph`?** `graph` takes `direction: "out" | "in" | "both"` and
  matches `edgeTypes` by type-path prefix. `via` takes only `"out" | "in"` and does not say how
  `edge` matches. Recommend adding `both`, and stating that `edge` matches by type-path prefix as
  `graph`'s `edgeTypes` do, in this reshape, since its wire changes anyway.
- **O3. An empty `any`.** The draft makes `any { of: [] }` false, the identity for "or", as an
  empty `all` is true, matching core's empty `Filter`. Today's text doesn't say. Connie agrees.
- **O4. An arm-spread form in Lumen.** If Lumen gains a way to spread a union's arms into another
  union (an additive Lumen 0.3.1 feature), the leaves here become one line and
  [query-leaves-match-core] becomes a fact of the source, not a rule to check.
