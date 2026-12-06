# extern.cli scrub — vocabulary, divergences, and the three-file edit inventory

Rachel, 2026-12-05. Companion to [`reflection-beadtype.md`](reflection-beadtype.md) (the design of
record). This is the "pull together the edits to the three files" deliverable — the routing packet for
Lydia (core) and Shelly (CLI envelope / gate).

**Scanned:** `specs/src/packs/**` (cli.* usage), `docs/cli-design/bdp-cli.md` §6/§7, and
`specs/src/core/core.lumen @ eb47128b` (BeadSchema 547, TypeRef 567, authority 224/290–291, Bead 270).

---

## 1. The CLI-projection vocabulary today

The projection attributes are a bare **`cli.*`** namespace, written in the **old `///` metadata** form
(the form that is going away — see §2). Usage across the packs:

| attribute | uses | meaning | §7 role |
|---|---|---|---|
| `cli.name` | 73 | rename the verb/command | **rename** |
| `cli.positional` | 44 | param → positional arg N | flag/arg projection (§4) |
| `cli.flag` | 36 | param → `--flag` long name (presentational; property NOT renamed) | flag projection (§4) |
| `cli.alias` | 18 | short alias for a command/flag | flag projection (§4) |
| `cli.mount` | 5 | pack mount point (`"/"`, `"/memory"`) | **re-group / merge** (`/` = merge-to-root) |
| `cli.md` | 3 | help/markdown hint | help text |
| `cli.edge` | 3 | relationship-edge create sugar (`--blocks <ref>` → edge op) | adjacent (edge sugar) |
| `cli.default` | 2 | default value for a flag | flag projection (§4) |
| `cli.hidden` | 1 | hide from the CLI surface | **hide** |
| `cli.create` | 1 | create-command hint | create projection |

**Verdict:** the §7 override set we locked (rename / re-group / hide / promote + per-param flag
projection) **already exists** as `cli.name` / `cli.mount` / `cli.hidden` / `cli.flag` / `cli.alias` /
`cli.positional` / `cli.default`. The scrub is reconciliation, not green-field.

---

## 2. Namespace decision — `cli.*` → `extern.cli.*`

Two migrations touch these attributes; **both ride the 0.3.0 interface pass, neither happens in this
pass:**

1. **Bucket qualifier.** The canonical home is the **External-projections** bucket, so the projection
   namespace is **`extern.cli.*`** (the former `ffi.bdp.cli.*`). Today the packs use bare `cli.*` with
   no qualifier. The rename `cli.* → extern.cli.*` lands with the `ffi.* → extern.*` rename.
2. **Attribute spelling.** The `///` metadata form is the **old** Lumen syntax and is being retired for
   the YAML attribute form. The `///`→YAML migration is gated behind the literate branches landing, so
   this scrub leaves the `///` lines in place and only specifies the *target vocabulary*.

**Recommendation:** treat `extern.cli.*` as canonical in the spec prose now; migrate the pack
attribute spellings (both qualifier and `///`→YAML) in the interface pass, not here. **Open for
Donna/Lydia:** confirm `extern.cli.*` as the label and the sequencing. (See reflection-beadtype.md
"Still open" #4.)

---

## 3. Divergences — current bdp-cli.md / core vs the locked model

- **D1 — `--authority` meaning (soft; aligns).** bdp-cli.md §6 (257–268) spells `--authority` as a
  **bare `PackageRef` (`{id, scope?, rev?}`)** — a ref to a Package resource. The locked model has
  `--authority <url>` = the Package's **global identity (a URL)**, and `--authority <url> --type <name>`
  = the literal `TypeRef{authority,name}`. **These reconcile:** core *already* models `authority` as a
  URL/defining-body ref with optional `rev` (core.lumen:224, 290–291 — "authority MAY be
  caller-supplied … else server-resolved from type; installed default → IANA → ad-hoc"). So
  `--authority <url>` is the same axis, just the URL spelling the §6 "Known limit" note (266–268)
  already anticipated. **Edit:** §6 `--authority` accepts the URL form (and the bare-ref remains sugar);
  no core change to the `authority` axis itself.
- **D2 — `--kind` is already banned, which is why `--member-type` is right.** §6 (270–275): "There is
  **no `--kind` flag and no `kind` argument** … the subtype selector is `--type` only." That ban is
  about **create / concrete-type selection**. Our **`--member-type`** is a *different* axis — the
  `reflect` filter (type|operation|channel) — so there is no contradiction, and it correctly avoids the
  overloaded `kind`. **Edit:** a one-line note in §7 that `--member-type` is the reflect filter, not a
  `--kind` resurrection.
- **D3 — §7 introspection is `type`/`pack` wrappers over `TypeDef`/`PackageDef`.** §7 (339–354) makes
  `bd type` / `bd pack` convenience wrappers over `show`/`list` of `TypeDef` / `PackageDef` resources.
  The locked model: members are `BeadType` / `Operation` / `Channel` (`PackageMember`), surfaced by
  **`bd reflect`**. `TypeDef` → **`BeadType`** (its successor); `PackageDef` → the **deferred 0.2.4
  Package bead** (for now the authority URL + binding node). **Edit:** restructure §7 around
  `bd reflect` (reflection-beadtype.md §6/§7); keep `bd type` / `bd pack` as **sugar** over
  `bd reflect` where they still read well; retire the `TypeDef`/`PackageDef` names.
- **D4 — type-name resolution is narrower than §4.** §6 (270–275) resolves `--type` by **last segment
  only**, ambiguous → refused. Locked §4 generalizes: `://`→plain-URL exact · `content/…`→IANA exact ·
  leading `/`→absolute BeadID · else **shortest-unique suffix** (not strictly last-segment). **Edit:**
  promote the resolution rule into a dedicated **§4** with the four branches + `--authority` bypass +
  PascalCase→kebab + type-driven flag parsing.
- **D5 — BeadSchema surgery (core).** core.lumen:547 still carries the pre-reflection union: has
  `Nominal{name,base,refinement?}`, `Record{fields,…}` (field name `fields`, no `access`),
  `Scalar{of}` / `Array{element}` (no constraint facets), and the type-as-value arm is `TypeRef{to}`.
  The in-source TODO (544) literally asks "do we need the `Nominal` arm?" — we answer it. **Edit (core,
  Lydia's lane):** drop `Nominal`; rename `TypeRef` arm → **`Type{to}`**; **add `Ref{to}`** (`ref<T>`);
  `Record.fields` → **`properties`** + `required` + `access?`; add the fixed constraint facets to
  `Scalar` / `Array`; keep `JsonSchema{text}` as the opaque-passthrough escape.

---

## 4. The three-file edit inventory

### A. `docs/cli-design/bdp-cli.md` — **mine** (§6/§7)
1. **New §4-equivalent "Type-name grammar"** (or fold into §6): the four-branch resolution + the
   `--authority <url> --type <name>` literal-`TypeRef` bypass + PascalCase→kebab lowering + type-driven
   flag parsing keyed on the param's BeadSchema arm (`Ref`/`Type` take the grammar). Supersedes the
   last-segment-only rule (D4).
2. **§6 `--authority`**: accept the URL form, bare-ref as sugar (D1); keep "JSON object is refused".
3. **§7 restructure around `bd reflect`** (D3): one `reflect` op; `bd reflect [--member-type
   type|operation|channel] [--authority <url>]`; `type`/`operation`/`channel` subtrees as sugar over
   `--member-type`; `bd type`/`bd pack` kept as sugar; `TypeDef`→`BeadType`, `PackageDef`→deferred
   Package; note `--member-type` ≠ `--kind` (D2). `scope`/`capabilities` unchanged
   (`bd show sys/capabilities`).
4. Note the projection vocabulary is `extern.cli.*` (canonical), migration deferred (§2).

### B. `specs/src/packs/stdlib/stdlib.lumen` — **mine** (next to the alias ops)
1. The **`reflect`** operation: `reflect(authority?: Authority, memberType?: "type"|"operation"|
   "channel") returns [PackageMember] fails Problem` — pure, safe; rides `call`, no new wire.
2. The **`/sys/packages/<binding>/<name…>`** id-space convention + the binding node
   (`{authority, version}`) + reserved bindings **`-`** (local) and **`content`** (IANA). `reflect` is
   the CLI verb; `packages` is the bead namespace.
3. `typeof` / `istype` parked as **0.2.4** reflect verbs (not authored now).

### C. `specs/src/core/core.lumen` — **Lydia's single-writer lane; I DRAFT, route, coordinate**
1. **BeadSchema surgery** (D5): drop `Nominal`; `TypeRef` arm → `Type{to}`; add `Ref{to}`;
   `Record.fields`→`properties`+`required`+`access?`; `Scalar`/`Array` constraint facets; keep
   `JsonSchema{text}` + its opaque-passthrough rule.
2. **`PackageMember` base** (`is Bead`, abstract, sealed; `{authority?, name}`); **re-parent**
   `Operation` (790) and `Channel` (590) `is Bead` → `is PackageMember`; add **`BeadType` in core** as
   `is PackageMember` (TypeDef's successor) with `refines?: ref<BeadType>`, `abstract?`, `bodySchema`,
   `ancestors: [TypeRef] /*computed*/`.
3. **is-a / resolve-from-type** (reflection-beadtype.md §3): resources carry only their leaf `type`;
   the is-a closure lives type-side (ancestors + a service-maintained descendant index); no denormalized
   ancestor array on resources. `isType` (1308) resolves the descendant set then `type IN set`.
4. **Field-naming** reconciliation: core `TypeRef.type` (567) vs the base's `PackageMember.name`. Propose
   `name` on the base, = the `type` a TypeRef cites; **Lydia's call** inside the core edit.
5. **All wire-affecting** → rides the 0.3.0 interface-pass core-wire increment (alongside `extern.*`),
   NOT rc4's bugs-only line.

---

## 5. Open for Donna / Lydia
- Confirm **`extern.cli.*`** as the projection label + the `cli.* → extern.cli.*` / `///`→YAML
  sequencing (interface pass).
- **Field naming** `PackageMember.name` vs `TypeRef.type` (Lydia, in the core edit).
- Core-wire increment **version label** + sequencing with the `extern.*` rename.
