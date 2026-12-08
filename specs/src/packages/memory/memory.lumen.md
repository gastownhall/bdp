# memory package

*Faithful `.lumen.md` format landing of `specs/src/packs/memory/memory.lumen`, verbatim. The single `lumen!` fence below holds the hand-authored declarations unchanged; run `scripts/lumen-md-extract.py` on this file to recover the plain `.lumen`. No declaration, field or comment is altered — this is a format landing only, and the plain-`.lumen` under `specs/src/packs/` remains canonical until cutover (a separate decision).*

```lumen!
// =============================================================================
// memory.lumen — the Memory pack (the resource / relationship model)
// =============================================================================
// A BDP pack modelling arbitrary knowledge (Memory) and obligations (the
// Constraint family) on the 0.2.3 resource model, with §2 deriving the command
// surface. Companion to the Issue and stdlib packs; a sibling of issue.lumen in
// form.
//
// This is a PORT of the preview-3 ("v0.1", now end-of-lifed) Memory pack onto the
// 0.2.3 model. Preview 3 wrote its relationships as a markdown Link/edge DSL;
// here they are first-class `rel<F, T>` RELATIONSHIP RESOURCES (core `rel`), the
// same construct the Issue pack uses for `Dependency` — NOT the obsolete
// graph-mode edge model.
//
// SOURCE OF AUTHORITY. [[memory-cli.md]] is the design intent for WHAT
// relationships exist and their semantics (endpoints, ownership, cardinality,
// acyclicity). Its generic Link-creation CLI (`bd link create --type …` and the
// `bd memory …` facades defined over it) is SUPERSEDED and is NOT the authority
// for the command surface. A `rel<F, T>` relationship IS a resource, so §2
// follows the current 0.2.3 resource model and the issue.lumen pattern: a
// relationship is created, deleted and read with the core primitives (and the
// pack commands below), exactly as `issue.lumen` creates a `Dependency` through
// `addDependency` + `create`, never through a generic link-create CLI.
//
// PRINCIPLES — why it is shaped this way (as issue.lumen):
//   1. Model before commands. §1 models the Memory and the relationships
//      completely; §2's commands are a thin surface over that model, never the
//      reverse.
//   2. Relationships are relationship RESOURCES. A relationship between two beads
//      is a `rel<F, T>` — a bead with its own identity, revision history and
//      provenance (core §rel). The five Memory relationships (References,
//      SupersededBy, Requires, Subrequirement, SubjectTo) are concrete
//      relationship types; the §2.B pack commands CREATE them over the core
//      `create` primitive (as `issue.lumen`'s `addDependency` creates a
//      `Dependency`), and the §2.C reads TRAVERSE them. A bare `ref<T>` in a body
//      field is data, not a relationship.
//   3. Owned vs unowned follows core referential integrity. An OWNED Link's write
//      revises its source, not its target (SupersededBy, Requires, Subrequirement,
//      SubjectTo); plain References is UNOWNED and revises neither endpoint. The
//      ≤1-cardinality pointers of preview 3 (`supersededBy`, `subrequirementOf`)
//      are the COMPUTED reverse-lookup projections of the owning Links — revision-
//      transparent, never authored fields.
//   4. Compat by rendering. The trained `bd memory …` names render over this
//      model; output format is the orthogonal `--output-format`, never a
//      semantic — so no signature here mentions it.
// =============================================================================

/// description: Markdown text — a nominal string (lowers to a nominal over string).
type markdown is string


// #############################################################################
// §1. The model
// #############################################################################

// -----------------------------------------------------------------------------
// §1.1  Memory — arbitrary knowledge (root; OPEN, directly instantiable)
// -----------------------------------------------------------------------------

/// description: Memory — a unit of arbitrary knowledge. Plain memories exist and the Constraint family refines subtypes. `title`/`status` are the named-content labels; `body` is Markdown and MAY be empty.
/// normative: A Memory holds NO relationship fields. Its context pointers, its replacement and (for the Constraint subtypes) its obligations are `rel<F, T>` Links (§1.3), not fields here. `createdAt`/`revision`/provenance live on the core envelope, not in the body.
/// normative: `supersededBy` is COMPUTED — the projection of this Memory's ≤1 outgoing `SupersededBy` Link (§1.3.2). It is revision-transparent: reading it never advances the Memory's revision, emits no event and never enters its content hash. Absent when the Memory has no successor.
type Memory is Bead {
  /// cli.flag: --title
  title?:  string { minLength: 1 },
  /// cli.flag: --body
  body:    markdown,                       // Markdown; may be empty
  /// cli.flag: --status
  status?: string { minLength: 1 },        // descriptive label; adds no workflow transition

  // -- computed: the ≤1 outgoing replacement, projected from the owning Link --
  computed supersededBy: ref<SupersededBy>,
}


// -----------------------------------------------------------------------------
// §1.2  The Constraint family — obligations (abstract; four concrete subtypes)
// -----------------------------------------------------------------------------
// A Constraint is a kind of Memory. Its obligations — what it requires, what it
// nests under, what it governs — are Links (§1.3), not fields. `subrequirementOf`
// is the COMPUTED projection of its ≤1 incoming `Subrequirement` Link.

/// description: Constraint — an obligation expressed as a Memory. Abstract: only the concrete subtypes below are instantiated (creation requires a concrete Type; a read may select the family through the abstract name).
/// normative: `subrequirementOf` is COMPUTED — the ≤1 incoming `Subrequirement` Link that nests this Constraint under a parent (§1.3.4). Revision-transparent; absent when the Constraint has no parent.
abstract type Constraint is Memory {
  // -- computed: the ≤1 parent, projected from the owning Subrequirement Link --
  computed subrequirementOf: ref<Subrequirement>,
}
/// description: Policy — an independently maintained rule (e.g. a data-handling policy).
type Policy is Constraint {}
/// description: Requirement — a necessary condition, often a subrequirement of a Specification.
type Requirement is Constraint {}
/// description: Scenario — an expected-behaviour case, often a subrequirement of a Specification.
type Scenario is Constraint {}
/// description: Specification — a composite Constraint decomposed into Requirement and Scenario subrequirements.
type Specification is Constraint {}


// -----------------------------------------------------------------------------
// §1.3  The relationship Links — `rel<F, T>` resources
// -----------------------------------------------------------------------------
// Five concrete relationship types. Each is a bead: it has its own identity,
// revision history and provenance; its `source`/`target` are structural. A Link
// carries NO named content — it is a pure structural edge, read by identity and
// provenance (`bd show`). Creating, re-typing or deleting a Link is a
// delete+create of the Link resource and does NOT touch a non-owning endpoint's
// revision; delete is a tombstone.

// §1.3.1  References — unowned context pointer
/// description: References — a context pointer linking a Memory and any resource, the Memory on EITHER end. UNOWNED: a write revises neither endpoint. The canonical "this refers to that".
/// normative: Endpoint eligibility: a reference is `rel<Memory, resource> | rel<resource, Memory>` — AT LEAST ONE endpoint is a Memory and the OTHER may be ANY resource, with the Memory on either side. The structural parent is the widest `rel<resource, resource>`; the one-end-a-Memory restriction is writer-enforced and the signature cannot narrow to it. NOT `unique` — parallel References over one pair coexist (separate calls do not deduplicate) and cycles are allowed; a self-Link (source = target by identity) is refused. Unowned ⇒ no source-revision guard.
type References is rel<resource, resource> {}

// §1.3.2  SupersededBy — owned replacement, ≤1 outgoing, acyclic
/// description: SupersededBy — normative succession: OLD (source) has been replaced by NEW (target); readers should follow NEW for current guidance. OWNED by OLD: recording it revises OLD, not NEW. Both endpoints are distinct Memory identities.
/// normative: A source has AT MOST ONE outgoing SupersededBy Link — an existing one refuses a second even when it names the same NEW; it is not a per-pair uniqueness but a per-SOURCE cardinality of one, so `Memory.supersededBy` (§1.1) projects it as a single ref. The replacement graph is ACYCLIC. Recording succession does not approve NEW, change status, rewrite SubjectTo declarations or erase history; OLD stays readable and its References are unchanged.
type SupersededBy is acyclic rel<Memory, Memory> {}

// §1.3.3  Requires — owned Constraint→Constraint dependency, cyclic
/// description: Requires — a necessary-dependency Link between two Constraints: SOURCE's obligations include TARGET, which is maintained independently. OWNED by SOURCE. Stating the dependency neither executes either Constraint nor proves satisfaction.
/// normative: A Requires CYCLE through distinct Constraint identities is PERMITTED (a read must terminate repeated expansion while preserving its selected edges); a same-identity self-Link is refused. Owned ⇒ a source-revision guard is accepted.
type Requires is rel<Constraint, Constraint> {}

// §1.3.4  Subrequirement — a refinement of Requires: owned, ≤1 incoming, acyclic
/// description: Subrequirement — CHILD (target) is a subrequirement of PARENT (source), nested arbitrarily deep; a refinement of `Requires` (a subrequirement is a necessary dependency). OWNED by PARENT. Matches `Specification` nesting `Requirement`|`Scenario`.
/// normative: `is Requires` — a Subrequirement Link IS a Requires Link for family reads. A child identity has AT MOST ONE live incoming Subrequirement Link (a second refuses even from the same parent), so `Constraint.subrequirementOf` (§1.2) projects it as a single ref — each Constraint has ≤1 parent, so subrequirements form a tree of arbitrary depth. The Subrequirement graph is ACYCLIC. Nesting children does not assert they exhaust the parent's obligations; the parent's own body still applies. `acyclic` restipulates `rel<Constraint, Constraint>`.
type Subrequirement is Requires, acyclic rel<Constraint, Constraint> {}

// §1.3.5  SubjectTo — owned governance declaration, Bead→Constraint
/// description: SubjectTo — a declaration that SUBJECT (source) is governed by CONSTRAINT (target). SOURCE may be any Bead whose installed Type and writer support ownership of this Link; the target is a Constraint. OWNED by SUBJECT (under its installed ownership declaration).
/// normative: Endpoint eligibility: source is a Bead that declares ownership support (e.g. native Issue support in the Issue Type and writer); target is a Constraint or admitted refinement. A same-identity self-Link is refused. Recording a declaration neither executes the Constraint, establishes compliance nor changes readiness. Owned ⇒ a source-revision guard is accepted where ownership is installed.
type SubjectTo is rel<Bead, Constraint> {}


// #############################################################################
// §2. The command surface — derived from §1
// #############################################################################
// As issue.lumen: the generic verbs (§2.A) render core primitives, pinned as thin
// declared ops in §2.D; §2.0 is the error model; §2.B creates the relationship
// resources; §2.C is the relationship reads. Queries are `fn` (safe); writes are
// `command`.
// The signatures model the SHAPE — representative parameters, not every field.
// The relationship SEMANTICS are [[memory-cli.md]]'s; the command FORM follows
// the 0.2.3 resource model and issue.lumen, not memory-cli.md's superseded
// link-create CLI.
//
// CLI MOUNT: this pack mounts at `bd memory` — `cli.mount: "/memory"` — so its
// ops render as `bd memory reference` / `bd memory requires`; `remember` /
// `recall` / `memories` / `forget` are RETAINED as top-level compatibility
// aliases (§2.A). `cli.mount` is a PACK-level hint, stated here in prose until the
// pack-machinery spec defines a package-declaration anchor.

// -----------------------------------------------------------------------------
// §2 lean return views — the CLI reads content, not the envelope
// -----------------------------------------------------------------------------
// A Memory read returns its CONTENT, not the provenance envelope: the CLI never
// shreds provenance noise to surface a title or body. `bd show` / core `get`
// return the full `rep<Memory>` when the envelope is wanted.

/// description: MemorySummary — the lean row view of a Memory for lists and traversals: its ref and the two content labels, no body and no provenance. Full content via `recall`; full envelope via `bd show`.
type MemorySummary = { ref: ResourceRef, title?: string, status?: string }

/// description: MemoryView — the lean single-Memory view: the `body` content and the `title`/`status` labels, without the provenance envelope. `bd show` returns the full `rep<Memory>`.
type MemoryView = { title?: string, status?: string, body: markdown }

// -----------------------------------------------------------------------------
// §2.A  Generic verbs → core primitives (rendered, never redefined)
// -----------------------------------------------------------------------------
//   remember  → put(Memory) upsert / create  recall    → get(ref<Memory>)
//   memories   → list(Memory, where?)        update    → patch(ref<Memory>, …)
//   forget     → delete(ref<Memory>)         show      → get(ref<Memory>)
// `remember`/`recall`/`memories`/`forget` are the canonical Memory spellings of
// the existing top-level commands; both paths share one handler. A generic verb
// gains no Memory-specific behaviour — behaviour lives in §2.B/§2.C — but these
// four are PINNED as thin declared ops in §2.D so their CLI shape is specified:
// `remember` is an upsert (keyed by `--key`, else create), `recall` is a `get`
// projected to the lean content (`show` returns the full envelope), `memories`
// is a `list`, `forget` is `delete`. Ordinary Bead CRUD is otherwise the core
// primitives', not re-specified; a relationship, being a resource, is likewise
// created/deleted/read with those primitives — §2.B adds a pack command only
// where there is relationship behaviour beyond a bare `create` (endpoint
// eligibility, self-link, cardinality, acyclicity).

// -----------------------------------------------------------------------------
// §2.0  The error model — primitives fault; operations declare a Result<T, E>
// -----------------------------------------------------------------------------
// As issue.lumen §2.0: a PRIMITIVE returns its value or faults with a `Problem`
// (not-found, conflict, precondition — a transport-level fault, not a domain
// `E`). A relationship-creation `command` with
// its own domain "no" declares `Result<T, E>`: `T` is the created `rep<X>`, `E` is
// that op's DOMAIN refusals (business rules only). Safe reads (`fn`) read-or-fault
// and carry no domain `E`.

/// description: Domain refusals of `createReference`.
type ReferenceError      = "ineligible-endpoints" | "self-link"
/// description: Domain refusals of `supersedeMemory`.
type SupersedeError      = "existing-successor" | "would-cycle" | "ineligible-endpoint"
/// description: Domain refusals of `createRequires`.
type RequiresError       = "ineligible-endpoints" | "self-link"
/// description: Domain refusals of `createSubrequirement` (≤1 incoming; acyclic).
type SubrequirementError = "existing-parent" | "would-cycle" | "ineligible-endpoints"
/// description: Domain refusals of `createSubjectTo`.
type SubjectToError      = "ineligible-target" | "self-link" | "ownership-unsupported"

// -----------------------------------------------------------------------------
// §2.B  Relationship-creation commands — CREATE a `rel<F, T>` resource
// -----------------------------------------------------------------------------
// Each creates one concrete relationship resource via the core `create`
// primitive and enforces that type's invariants (endpoint eligibility, self-link,
// cardinality, acyclicity), returning the created `rep<X>` or a domain refusal —
// the issue.lumen `addDependency` pattern, a pack command over a `rel` resource,
// NOT a facade over a generic link-create CLI. Each takes just its two endpoints
// as positional arguments.

/// description: Create a References Link between a Memory and any resource (the Memory on either end; unowned; §1.3.1). Eligible pairs only; a self-Link refuses; no owner guard. `bd memory reference`. (`memory/reference`.)
/// cli.name: "reference"
command createReference(
    /// cli.positional: 0
    source: ref<resource>,
    /// cli.positional: 1
    referent: ref<resource>
  ) -> Result<rep<References>, ReferenceError>

/// description: Record that OLD is superseded by NEW — creates the ≤1 outgoing, acyclic `SupersededBy` Link owned by OLD (§1.3.2). `bd memory supersede`. (`memory/supersede`.)
/// cli.name: "supersede"
command supersedeMemory(
    /// cli.positional: 0
    old: ref<Memory>,
    /// cli.positional: 1
    new: ref<Memory>
  ) -> Result<rep<SupersededBy>, SupersedeError>

/// description: Record that one Constraint requires another — creates the owned, cyclic `Requires` Link (§1.3.3). `bd memory requires`. (`memory/requires`.)
/// cli.name: "requires"
command createRequires(
    /// cli.positional: 0
    dependent: ref<Constraint>,
    /// cli.positional: 1
    dependency: ref<Constraint>
  ) -> Result<rep<Requires>, RequiresError>

/// description: Nest a Constraint as a subrequirement of another — creates the owned, ≤1-incoming, acyclic `Subrequirement` Link (§1.3.4). `bd memory subrequirement`. (`memory/subrequirement`.)
/// cli.name: "subrequirement"
command createSubrequirement(
    /// cli.positional: 0
    parent: ref<Constraint>,
    /// cli.positional: 1
    child: ref<Constraint>
  ) -> Result<rep<Subrequirement>, SubrequirementError>

/// description: Declare that a Bead is subject to a Constraint — creates the owned `SubjectTo` Link (§1.3.5). Source must install ownership support. `bd memory subject-to`. (`memory/subject-to`.)
/// cli.name: "subject-to"
command createSubjectTo(
    /// cli.positional: 0
    subject: ref<Bead>,
    /// cli.positional: 1
    constraint: ref<Constraint>
  ) -> Result<rep<SubjectTo>, SubjectToError>

// -----------------------------------------------------------------------------
// §2.C  Relationship reads — bounded traversals over the Links
// -----------------------------------------------------------------------------
// Each read requires one or more roots and returns a bounded, consistent tree
// view; the signature models the REACHED nodes. `--depth N` bounds the eight
// ordinary family traversals (default a 1000-hop bound); `referenced-by`,
// `supersedes`, `required-by`, `parent` and `subjects` are DIRECT (one hop,
// no `--depth`), and `constraints` is a staged SubjectTo-then-Requires bound.
// All are safe (`fn`); none floats pins or transfers one subject's governing
// rules onto another under shared expansion.
// Memory/Constraint-typed reads return the lean `MemorySummary`; the three
// cross-resource reads (`references`, `referenced-by`, `subjects`) reach ARBITRARY
// resources, which have no Memory projection, so they return `rep<resource>` /
// `rep<Bead>` until a core-level resource summary exists (see OPEN at §2.C end).

// References (§1.3.1)
/// description: The direct-and-onward context of a resource — the resources reached by following References from the root(s), to `depth`. (`memory/references`.)
/// cli.name: "references"
fn listReferences(
    /// cli.positional: 0
    root:   ref<resource>,
    /// cli.flag: --depth
    depth?: integer
  ) -> [ rep<resource> ]

/// description: The resources that directly reference the root — the incoming References (one hop). (`memory/referenced-by`.)
/// cli.name: "referenced-by"
fn listReferencedBy(
    /// cli.positional: 0
    root: ref<resource>
  ) -> [ rep<resource> ]

// SupersededBy (§1.3.2)
/// description: The replacement path from a Memory — the acyclic SupersededBy chain of successors, followed to `depth`. (`memory/successor`.)
/// cli.name: "successor"
fn getSuccessorChain(
    /// cli.positional: 0
    root:   ref<Memory>,
    /// cli.flag: --depth
    depth?: integer
  ) -> [ MemorySummary ]

/// description: The Memories directly superseded BY the root — the incoming SupersededBy Links (one hop). (`memory/supersedes`.)
/// cli.name: "supersedes"
fn listSupersedes(
    /// cli.positional: 0
    root: ref<Memory>
  ) -> [ MemorySummary ]

// Requires / Subrequirement (§1.3.3, §1.3.4)
/// description: A Constraint's requirements — the Constraints reached by following Requires (Subrequirement included, as a Requires refinement) from the root(s), to `depth`. (`memory/requirements`.)
/// cli.name: "requirements"
fn listRequirements(
    /// cli.positional: 0
    root:   ref<Constraint>,
    /// cli.flag: --depth
    depth?: integer
  ) -> [ MemorySummary ]

/// description: The Constraints that directly require the root — the incoming Requires Links (one hop). (`memory/required-by`.)
/// cli.name: "required-by"
fn listRequiredBy(
    /// cli.positional: 0
    root: ref<Constraint>
  ) -> [ MemorySummary ]

/// description: A Constraint's subrequirements — its child subrequirements over the Subrequirement subgraph, to `depth` (nested children shown before other Requires dependencies). (`memory/subrequirements`.)
/// cli.name: "subrequirements"
fn getSubrequirements(
    /// cli.positional: 0
    root:   ref<Constraint>,
    /// cli.flag: --depth
    depth?: integer
  ) -> [ MemorySummary ]

/// description: The ≤1 parent of a Constraint — the incoming Subrequirement Link (one hop; 0 or 1). (`memory/parent`.)
/// cli.name: "parent"
fn getParent(
    /// cli.positional: 0
    root: ref<Constraint>
  ) -> [ MemorySummary ]

// SubjectTo (§1.3.5)
/// description: The obligations explicitly governing a subject — the Constraints reached from the subject over SubjectTo, then those Constraints' Requires (a staged bound, not one generic traversal). (`memory/constraints`.)
/// cli.name: "constraints"
fn listConstraints(
    /// cli.positional: 0
    subject: ref<Bead>
  ) -> [ MemorySummary ]

/// description: The subjects directly subject to a Constraint — the incoming SubjectTo Links (one hop, direct only). (`memory/subjects`.)
/// cli.name: "subjects"
fn listSubjects(
    /// cli.positional: 0
    constraint: ref<Constraint>
  ) -> [ rep<Bead> ]

// > **Open** — the three cross-resource reads (`references`, `referenced-by`,
// > `subjects`) reach arbitrary resources and so return `rep<resource>` / `rep<Bead>`
// > rather than a lean summary. A lean, cross-type row (ref + display label + type)
// > would need a core-level `ResourceSummary`; parked as a core question.

// -----------------------------------------------------------------------------
// §2.D  Convenience entry points — the Memory spellings of core CRUD
// -----------------------------------------------------------------------------
// The four retained compatibility names (§2.A), pinned here as THIN declared ops
// so their CLI shape is specified rather than left to the rendering. Each adds no
// behaviour beyond the one core primitive it renders: `remember` is an upsert
// (`put` keyed by `--key`, or `create` when the key is absent), `recall` and
// `memories` are reads (`get`/`list`), `forget` is `delete`. Writes are `command`,
// reads `fn` (§2); a core-primitive fault (not-found, conflict, precondition)
// surfaces as a `Problem`, so none carries a domain `Result<T, E>`. Their returns
// are the lean content views (§2); `bd show` gives the full `rep<Memory>`.

/// description: Remember a Memory — create one, or upsert onto `--key` when given; the Memory spelling of `put`/`create` (§2.A). Returns the stored content (lean `MemoryView`; full envelope via `bd show`). `bd memory remember` / top-level `remember`. (`memory/remember`.)
/// cli.name: "remember"
command remember(
    /// cli.positional: 0
    title: string,
    /// cli.flag: --key
    key?:  Id,
    /// cli.flag: --body
    body?: markdown
  ) -> MemoryView

/// description: Recall a Memory by id — returns its content (`title`/`status`/`body`), not the provenance envelope; `bd show`/`get` is the full `rep<Memory>`. `bd memory recall` / top-level `recall`. (`memory/recall`.)
/// cli.name: "recall"
fn recall(
    /// cli.positional: 0
    key: Id
  ) -> MemoryView

/// description: Forget a Memory by id — the Memory spelling of `delete`; returns the tombstone `Rev` ([[core.lumen#delete]]). Idempotent on an existing Memory. `bd memory forget` / top-level `forget`. (`memory/forget`.)
/// cli.name: "forget"
idempotent command forget(
    /// cli.positional: 0
    key: Id
  ) -> Rev

/// description: List Memories — the Memory spelling of `list`, optionally narrowed by `searchText`; returns lean `MemorySummary` rows (`recall`/`bd show` for a given one). `bd memory memories` / top-level `memories`. (`memory/memories`.)
/// cli.name: "memories"
fn memories(
    /// cli.positional: 0
    searchText?: string
  ) -> [ MemorySummary ]
```
