# `extern.cli` review: is the vocabulary sound, and does it cover our scenarios?

Rachel, 2026-12-10. Requested by Donna: "our cli metadata is half pregnant — validate that our
`extern.cli` spec is sound and covers our scenarios, then teach the stack about it." This is the
validation half. It ends with the rulings it needs and a plan for teaching the stack.

**Baseline under review:** the per-attribute spec in
[`reflection-cli-scrub.md` §7.4](reflection-cli-scrub.md) (10 attributes, `extern.cli.*`).

**Checked against:**

- **The corpus:** the four packages in `specs/src/packages/*/*.lumen.md`, as of #745 + #753.
- **The scenarios:**
  - [`bdp-cli.md`](../../specs/src/bdp-cli.lumen.md) §5–§6 and Appendix B;
  - [`legacy-beads-cli.md`](../cli-design/legacy-beads-cli.md), "The type-driven write surface";
  - the native `bd` surface the packages describe in prose.
- **The language side:** Lumen [`metadata.md`](https://github.com/donnabox/lumen/blob/main/docs/spec/src/metadata.md)
  §2–§3 and [`interface/ffi.md`](https://github.com/donnabox/lumen/blob/main/docs/spec/src/interface/ffi.md).
- **The consumers:** every reader of CLI metadata in `bdp`, `bdp-rs` and `beads` (`contrib/bdp`).

## Verdict

**The vocabulary is the right shape but not yet sound, and it covers about two thirds of the scenarios.**

- The core of it works: a verb name, a positional slot, a long flag, a short flag, a default and hidden.
- Five problems make it unsound as written:
  - it has three names for one namespace;
  - two of its values disagree on spelling (with or without the dashes);
  - one key (`alias`) means two different things;
  - its attachment rule is too narrow;
  - its edge model gets the direction wrong.
- Three scenario families have no carrier at all: annotation sugar (labels), placing one verb in two places, and reading a value from a file.
- No tool consumes any of it except `cli.name`. That's the "half pregnant" part.

## What the corpus uses today

The counts are measured over the lowered extract of the four packages:

| key | on a declaration | on a member (field/parameter) | consumers |
|---|---|---|---|
| `cli.name` | 49 | — | `lumen-to-callables.py` (the catalog's `cli`) |
| `cli.positional` | — | 44 | none |
| `cli.flag` | — | 36 | none |
| `cli.alias` | 1 (`prune`, a verb alias) | 17 (`-t`, `-s`, … short flags) | none |
| `cli.default` | — | 2 (`status: open`, `priority: 2`) | none |
| `cli.hidden` | — | 1 | none |
| `cli.edge` | 1 (`Issue`, 3 entries, #753) | — | none |

These hints exist **only in prose** (as text in descriptions or section prose, not as metadata):

- `cli.name` on all 8 `ops` operations, and on 7 of the 12 `stdlib` operations, written as
  "(`ops/health`; `cli.name: "health"`)".
- **Package placement:** `cli.mount` for `issue` (`/`), `memory` (`/memory`) and `stdlib` (`/`). A package has no metadata subject to carry it.
- **Verb aliases:** `ping` (`health`) and `gc` (`maintain`).
- **Root placement for four memory verbs:** `remember`, `recall`, `forget` and `memories` are also top-level commands.
- **Issue's label sugar:** `--labels`/`-l`, `--add-label`, `--remove-label` and `--set-labels`.
- **Issue's designated create flows:** `--parent`, `--graph` and `-f`.

**Mechanically consistent:**

- No operation has a positional, short-flag or long-flag collision.
- Positional slots are contiguous from 0.
- One verb clash is latent: `ops:purge` and `issue:sweepIssues` (`cli.name: "purge"`). It's harmless only while `ops` mounts under its own name, and `ops`'s mount is unstated.

## Findings

### F1 — Three names for one namespace

| where | spelling |
|---|---|
| the corpus | bare `cli.*` |
| this repo's design (§7.4) | `extern.cli.*` |
| Lumen `metadata.md` §3 / `interface/ffi.md` | `ffi.cli.*` (in §3's examples) and `ffi.bdp.cli.*` (in the chapter) |

Donna ratified `ffi.*` → `extern.*` on 2026-12-05, but it hasn't been applied in Lumen yet.

**Ruled (Donna, 2026-12-10): `extern.cli.*`.**
- A CLI is a projection of *any* Lumen declaration, not just a BDP one. That's what §3's general targets say.
- `bdp`'s CLI is one consumer of it.
- The Lumen chapter's `ffi.bdp.cli` predates both the rename and that framing.

**Ruling needed (R1).**

### F2 — The value spellings disagree

| doc | long flag | short flag |
|---|---|---|
| §7.4 | `string (long name, no --)` | "a short token; single-letter ⇒ `-x`" |
| `legacy-beads-cli.md` / the old discovery shape | — | "the bare short letter (`s` → the CLI renders `-s`)"; edge `flag: "blocks"` → `--blocks` |
| the corpus | `--type` (with dashes) | `-t` (with dash) |

**Proposed:** bare tokens (`flag: type`, `short: t`), with the renderer adding the dashes. It's one spelling across metadata, discovery and catalogs, and it can't be got half-right (`-type`, `---type`). The corpus migration is mechanical (53 lines). **Ruling needed (R2).**

### F3 — `alias` means two things

On a member, `cli.alias` is a short flag (`-s`). On an operation it's an alternate verb (`prune`). The two have different value types and different collision domains.

**Proposed:** split it in two:
- `extern.cli.short`: one letter, on a field or parameter.
- `extern.cli.aliases`: a list of alternate verb names, on an operation.

`ping` and `gc` move out of prose into `aliases`. **Ruling needed (R3).**

### F4 — The attachment rule is too narrow

§7.4 attaches `positional`, `flag`, `alias` and `default` to **parameters**. The corpus and both CLI docs also put them on **fields of a creatable type**. For example, `Issue.title` is positional 0, `status` is `-s` with default `open`, and `priority` is `-p` with default `2`. These shape the generic `create <type>` and `update` commands.

**Proposed:** these keys apply to an operation parameter **or a property of a type**. On a property, they shape the generic `create`/`update` verbs for that type, and a property slot counts after the type argument. This is a spec fix only; no corpus change.

### F5 — The edge model in §7.4 gets the direction wrong

§7.4 puts `edge` on a parameter, and always dispatches with `source` = the new bead and `target` = the flag value. Our three scenarios need more than that:

| flag | edge type | new bead is | flag value is |
|---|---|---|---|
| `--blocks TARGET` | `Blocks` | **target** (the blocker) | source |
| `--blocked-by TARGET` | `Blocks` | source (the blocked) | target |
| `--deps TYPE:ID` | from the value (default `Blocks`) | source | target (from the value) |

Under `issue.lumen`'s `Blocks` definition ("the source depends on the target"), `--blocks` puts the new bead at the **target** end. §7.4's fixed direction can't express that.

The older discovery shape in `legacy-beads-cli.md` (`edges[]`: `{flag, summary?, op, self, other, args?}`) *can* express it. But its own prose example says the opposite ("source = the new task, target = `bd-42`" for `--blocks`), which contradicts the `Blocks` definition.

**Proposed:** `extern.cli.edge` is a **list on the type**. Each entry has:
- `flag`, `op` (the edge operation's path, such as `issue/dep/add`), and `summary`;
- `self`: the op parameter that receives the new bead;
- `other`: the op parameter that receives the flag's value;
- `args` (fixed op arguments);
- `value` (a grammar for the flag's value, for `--deps TYPE:ID` → `{type, other}`).

The flag is repeatable. `issue.lumen`'s direction stands, and the legacy prose example gets corrected. #753's interim shape (`{flag, type, source, target, doc}`) gets reshaped to this before it merges. **Ruling needed (R4).**

### F6 — `mount` has no carrier, and the memory verbs need two placements

`cli.mount` is a package-level fact, but a package has no metadata subject. All three packages state their mount in prose.

Separately, `memory` mounts at `/memory`, and four of its verbs *also* need to be top-level. The legacy rule says "a pack does not get both".

**Proposed:**
- Package-level metadata rides Lumen's module-attach position (a `---` block at the head of the package's first fence, per `syntax.lumen` MODULE ATTACH).
- A verb that needs a second home carries it in `extern.cli.aliases` as an **absolute** path (`/remember`). So mount stays a single placement, and the dual placement is explicit per verb.

**Ruling needed (R5).**

### F7 — The create "trapdoor" is named but not specified

`legacy-beads-cli.md` defines `cli.create = <operationRef>` (likewise `update` and `delete`): the generic verb delegates to a designated operation. §7.4 lists `create` as "least-settled". `issue` names three flows (`--parent`, `--graph`, `-f`) as designated operations, but **no such operations exist** in the `issue` package. So this is a coverage gap, not just a spec gap.

**Proposed:** `extern.cli.create` / `update` / `delete` take an op path. Each designated op either gets declared, or the flows are recorded as deferred.

### F8 — Annotation sugar has no carrier

`--labels`/`-l` on create, plus `--add-label`, `--remove-label` and `--set-labels` on update, create or delete `stdlib` `Label` annotations. That's the same "flag → follow-up operation" pattern as F5, extended in two ways:
- it also runs on **update**, not only on create;
- it has a **set** form, which reconciles the labels to exactly the given set.

**Proposed:** generalize F5's entry with an `on: [create, update]` field and an `effect: add | remove | set` field. Then labels are entries on `Issue` pointing at the `Label` create/delete. One mechanism covers edges and annotations. **Ruling needed (R6)**, with R4.

### F9 — Keys used in docs but missing from §7.4, and keys in §7.4 nobody uses

- **`cli.summary`:** the table columns for `--output-mode text` (bdp-cli.md §5.1, B-105). It's real and needed: add it, as a list of property names, on a type.
- **`cli.md`** (a markdown help hint): it has no uses, and it duplicates the `///` doc comment. Under Lumen's rules the first paragraph *is* the help summary. **Proposed: drop it.**
- **`cli.update` / `cli.delete`:** see F7.

### F10 — Values from a file or stdin

Three scenarios read a value from a file:
- `addComment`'s text, `-f FILE`;
- `deleteMany`, `--from-file`;
- create `-f` (one issue per heading). That one is a designated op (F7).

`bdp-cli.md` defers this. **Proposed:** a universal convention, not a per-parameter hint. Any text- or list-typed flag accepts `@path` (or `@-` for stdin), and a short `-f` is an ordinary `short` on that parameter. No new key.

### F11 — Nothing consumes the hints

`lumen-to-callables.py` reads `cli.name` only. No generator emits positional, flag, short or default.

The discovery and reflect shape that used to carry them (`properties[].cli{alias, flag, positional, default}`, `edgeFlags[]`) left core with the package machinery (#571). It survives only in `beads`' vendored copy of core.

So today no client can render a typed command from metadata: `bdp`, `bd` and the bridge all hand-code their surfaces.

## Proposed vocabulary, after R1–R6

Every key is **optional and presentational**: it shapes the CLI and never the wire, an operation's identity, or a property name.

| key | on | value | effect |
|---|---|---|---|
| `extern.cli.mount` | a package | path (`/`, `/memory`) | where the package's verbs attach; one placement |
| `extern.cli.name` | an operation | string; a space nests (`"dep add"`) | the verb; unique within its mount |
| `extern.cli.aliases` | an operation | list of strings; a leading `/` is an absolute placement | alternate verbs, including a second home |
| `extern.cli.hidden` | an operation, parameter or property | bool | off help and listings; still works |
| `extern.cli.positional` | a parameter or property | integer slot | a bare positional; slots contiguous from 0 |
| `extern.cli.flag` | a parameter or property | bare long name (`type`) | the long flag; default is the kebab-case property name |
| `extern.cli.short` | a parameter or property | one letter (`t`) | the short flag |
| `extern.cli.default` | a parameter or property | a literal of its type | the value when the flag is omitted |
| `extern.cli.edge` | a type | list of `{flag, op, self, other, args?, value?, on?, effect?, summary?}` | a repeatable flag that runs a follow-up operation (edges, annotations) |
| `extern.cli.create` / `update` / `delete` | a type | op path | the generic verb delegates to that operation |
| `extern.cli.summary` | a type | list of property names | the table columns for `--output-mode text` |

**Validation (what a checker enforces):**
- every key is known;
- every value matches its schema;
- slots are contiguous and unique;
- no flag, short or verb collides within its operation or mount;
- an `edge` `op` resolves to a declared operation, and its `self` and `other` name real parameters;
- a `default` type-checks against its member.

## Teaching the stack (after the rulings)

Each step is its own PR, in order:

1. **Lumen spec** (Rachel, `donnabox/lumen`):
   - apply `ffi.*` → `extern.*` in `metadata.md` and `interface/ffi.md`;
   - replace the stale CLI paragraph in `ffi.md` with a pointer to the `extern.cli` table;
   - fix its stale value-grammar sentence ("quoted, never a bare word" predates YAML).
2. **Corpus** (Rachel, `bdp`; byte-identical generated output):
   - `cli.*` → `extern.cli.*`;
   - bare tokens (R2);
   - `alias` split (R3);
   - `edge` reshape (R4);
   - prose-only hints become metadata: `ops`' and `stdlib`'s `cli.name`, `ping`/`gc`, the three `mount`s, memory's root verbs.
3. **Checker:**
   - a metadata check in CI: every `---` group parses as YAML (today it's a local script on Ruby's parser), and every `extern.cli.*` key and value matches the table above;
   - it needs a YAML parser in CI: either the `yaml` npm package as a dev dependency, or a vendored subset.
4. **Generators:** the callables catalog, and the reflect/discovery surface, emit a `cli` block per operation, parameter and property, plus `edges[]`, `create`/`update`/`delete` and `summary` per type. This is the contract a CLI renders from.
5. **Clients:**
   - `bdp` (bdp-rs, Shelly) renders typed commands from the catalog;
   - `bd`'s BDP bridge (`contrib/bdp`) does the same;
   - `bdp-cli.md` (Shelly, #642) adopts the table as its normative spelling.

## Rulings needed

- **R1 — RULED (Donna, 2026-12-10): `extern.cli.*`** (not `extern.bdp.cli.*`).
- **R2 — RULED (Donna, 2026-12-10): bare tokens.** The key decides the dash: `short` → `-t`, `flag` → `--type`. No single-dash long flags.
- **R3 — RULED (Donna, 2026-12-10): split** into `short` (a member) and `aliases` (an operation).
- **R4 — WITHDRAWN (Donna, 2026-12-10).** Edge flags aren't CLI metadata. `--blocks X` describes the data model (a `Blocks` relationship with Issue endpoints, created alongside the issue), so a client derives the flags from the model. There's no `extern.cli.edge`. The only fact the model may lack is a relationship type's reverse name (`blocked-by`), and that's ordinary metadata on the type, not `extern.cli` (open).
- **R5 — REVISED (Donna, 2026-12-10): file front matter.** A package's metadata (`extern.cli.mount`) is the `.lumen.md` file's leading `---` front matter (Lumen `metadata.md`: front matter carries the file's metadata). The extractor must carry it through to the generators. A verb's second home stays an absolute path in its `aliases`.
- **R6 — WITHDRAWN (Donna, 2026-12-10)** with R4. Label flags follow from the model the same way: a `Label` is an annotation targeting the issue.

The rest (F4, F7, F9, F10) are proposals with a recommendation. They need a nod, not a design discussion.
