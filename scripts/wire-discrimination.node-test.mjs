import test from "node:test";
import assert from "node:assert/strict";
import { runV02Provider } from "./v02-provider-kit.mjs";
import { serveFixture } from "./test-support/v02-kit-provider.mjs";
import { capabilities, descriptor } from "./v02-provider-kit/contract.mjs";

// Preserved from scripts/v02-provider-kit.node-test.mjs when its clause-census was retired
// (adbbdb20). These two checks are census-INDEPENDENT: each asserts the checker's own
// discrimination (a specific obligation fails when its wire behaviour is mutated) or the
// capability contract — not the stale clause-coverage manifest. Kept because, with
// gastownhall/bdp main unprotected, they are the evidence that the still-live TS checker
// can fail at all.
//
// NOT ported: the "independent wire mutant" family's DISCRIMINATION assertions
// (claimEligible === false, state !== "pass") — the retired census forces both for every
// input via its harness-error, so they would pass without discriminating; their home is the
// Rust subject's own evidence (the teapot-probe red-green), built in the subsume. The
// family's THIRD assertion, a leak guard, IS census-independent and is ported below —
// without it the sentinel injected at test-support/v02-kit-provider.mjs:504 is planted with
// nothing reading it, which reads as coverage.

// The checker catches a broken OPTIONAL wire behaviour: the mutated obligation's own check
// sets its state to "fail", independent of the census.
for (const [mutation, row] of [
  ["search", "stdlib.search"],
  ["sort", "core.sorting"],
  ["graph", "stdlib.graph"],
  ["duplicates", "stdlib.duplicates"],
  ["similar", "stdlib.similar"],
  ["lint", "stdlib.lint"],
  ["history", "core.history"],
  ["live", "core.live"],
])
  test(`checker catches broken optional wire behavior: ${mutation}`, async () => {
    const r = await runV02Provider(await serveFixture(`extended-${mutation}`), {
      allowRefusalProbes: true,
      maxPages: 100,
    });
    assert.equal(r.obligations.find((x) => x.id === row)?.state, "fail");
  });

// External regression, reported by Chris Sells (#442 comment 7142885377): core.lumen
// declares ListCaps.compactFilter: bool (required). A scope omitting it was wrongly
// accepted and a valid `compactFilter: false` threw "undefined member"; both now correct.
test("ListCaps requires a boolean compactFilter, rejecting both omission and a non-boolean", () => {
  const caps = () => ({
    core: {
      get: { selector: true },
      list: { conditions: [], selector: true, sort: false, compactFilter: false },
    },
    scope: { storageClasses: [], revisionModel: "versioned", idModel: "permanent" },
  });
  // Present and boolean is accepted.
  capabilities(caps());
  // Omitting the required field is rejected.
  const omitted = caps();
  delete omitted.core.list.compactFilter;
  assert.throws(() => capabilities(omitted));
  // A non-boolean value is rejected.
  const stringly = caps();
  stringly.core.list.compactFilter = "false";
  assert.throws(() => capabilities(stringly));
});

// Core 0.2.3's capability records, core.lumen.md#§3.3. Every member of every record, each
// optional one present, so the closed records are checked against the whole definition.
const core023 = () => ({
  core: {
    get: { selector: true },
    list: {
      // L1852: the advertised spelling is the wire `kind`, kebab-case.
      conditions: [
        "compare",
        "matches",
        "has",
        "missing",
        "contains",
        "contains-any",
        "excludes",
        "is-type",
      ],
      selector: true,
      sort: true,
      compactFilter: false,
      maxLimit: 100,
    },
    pull: { sse: true, jsonl: true, filter: false, selector: false },
    create: { serverAllocatesId: true, clientProposedId: true, idempotencyKey: true },
    put: { ifRevision: true, ifAbsent: true, precondition: true },
    patch: { ifRevision: true, precondition: true },
    delete: {
      ifRevision: true,
      precondition: true,
      referentialIntegrity: true,
      cascade: true,
      dryRun: true,
    },
    revisions: { selector: true },
    export: { revisions: true, selector: true },
    import: { historyRestore: true, window: 100 },
    push: { maxBatch: 10, window: 100 },
    call: { async: true },
    cancel: {},
  },
  scope: {
    storageClasses: [{ kind: "durable" }],
    revisionModel: "versioned",
    idModel: "permanent",
    aliases: {},
    bodyFormSpill: false,
  },
});

test("capabilities accepts every record and member Core 0.2.3 defines", () => {
  capabilities(core023());
  // The members core.lumen marks optional (`?`) may be left out.
  const minimal = core023();
  for (const k of ["list", "pull", "create", "put", "patch", "delete", "revisions"])
    delete minimal.core[k];
  for (const k of ["export", "import", "push", "call", "cancel"]) delete minimal.core[k];
  delete minimal.scope.aliases;
  delete minimal.scope.bodyFormSpill;
  capabilities(minimal);
  const bare = core023();
  delete bare.core.list.maxLimit;
  for (const k of ["referentialIntegrity", "cascade", "dryRun"]) delete bare.core.delete[k];
  delete bare.core.import.window;
  bare.core.push = {};
  capabilities(bare);
});

// Each mutation leaves the record outside Core 0.2.3 by exactly one member or rule. The
// unmutated record is accepted first, so a rejection here is the mutation's and not the base's.
for (const [name, mutate] of [
  // L1852: the pre-#606 camelCase spellings are not ConditionKinds.
  ["camelCase containsAny", (c) => (c.core.list.conditions[5] = "containsAny")],
  ["camelCase isType", (c) => (c.core.list.conditions[7] = "isType")],
  ["an undefined condition kind", (c) => c.core.list.conditions.push("near")],
  ["a repeated condition kind", (c) => c.core.list.conditions.push("compare")],
  // L1666-1693: the core record is closed.
  ["an undefined core primitive", (c) => (c.core.apply = {})],
  // L1771-1776: CreateCaps' three members are required.
  ["create without idempotencyKey", (c) => delete c.core.create.idempotencyKey],
  // L1782-1787: PutCaps' guards are required booleans.
  ["put without ifAbsent", (c) => delete c.core.put.ifAbsent],
  ["put without precondition", (c) => delete c.core.put.precondition],
  ["a non-boolean put guard", (c) => (c.core.put.ifRevision = "true")],
  // L1793-1796: the If-Match guard is `ifRevision`, not the pre-0.2.3 `ifMatch`.
  ["patch with ifMatch", (c) => (c.core.patch.ifMatch = true)],
  ["patch without ifRevision", (c) => delete c.core.patch.ifRevision],
  ["delete without precondition", (c) => delete c.core.delete.precondition],
  ["a non-boolean delete dryRun", (c) => (c.core.delete.dryRun = 1)],
  // L1807: `cascade` requires `referentialIntegrity`.
  ["delete cascade without referentialIntegrity", (c) => delete c.core.delete.referentialIntegrity],
  // L1817: RevisionsCaps carries a required `selector`.
  ["revisions without selector", (c) => (c.core.revisions = {})],
  // L1681: `revisions` is offered only by a versioned scope.
  ["revisions on an unversioned scope", (c) => (c.scope.revisionModel = "unversioned")],
  // L1822-1827: ExportCaps' `selector` is required.
  ["export without selector", (c) => delete c.core.export.selector],
  // L1833-1836: ImportCaps' `window` is a bound.
  ["a zero import window", (c) => (c.core.import.window = 0)],
  // L1849-1852: CallCaps carries a required boolean `async`.
  ["call without async", (c) => (c.core.call = {})],
  ["a non-boolean call async", (c) => (c.core.call.async = "no")],
  // L1855-1856: CancelCaps is empty, and is offered only where `call` advertises `async`.
  ["cancel with a member", (c) => (c.core.cancel = { async: true })],
  ["cancel without async call", (c) => (c.core.call.async = false)],
  // L1698-1709: ScopeCapabilities states `idModel` outright, and `bodyFormSpill` is a boolean.
  ["scope without idModel", (c) => delete c.scope.idModel],
  ["a non-boolean bodyFormSpill", (c) => (c.scope.bodyFormSpill = "yes")],
  // L1724: a reusable scope offering delete advertises `precondition` on delete.
  [
    "a reusable scope deleting without precondition",
    (c) => {
      c.scope.revisionModel = "unversioned";
      c.scope.idModel = "reusable";
      delete c.core.revisions;
      c.core.delete.precondition = false;
    },
  ],
])
  test(`capabilities rejects a record outside Core 0.2.3: ${name}`, () => {
    assert.doesNotThrow(() => capabilities(core023()));
    const c = core023();
    mutate(c);
    assert.throws(() => capabilities(c));
  });

// The read-only profile against Core 0.2.3 scopes: it admits the kebab-case ConditionKinds at
// discovery and sends each advertised one as its probe; a scope that takes writes is refused at
// core.read-only, the row whose job that is, and not at core.discovery.
test("the kit admits a Core 0.2.3 scope and probes each advertised condition kind", async () => {
  const f = await serveFixture("extended");
  try {
    const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
    const state = (id) => r.obligations.find((x) => x.id === id)?.state;
    for (const id of ["core.discovery", "core.read-only", "core.inventory", "core.list-filter"])
      assert.equal(state(id), "pass", id);
  } finally {
    await f.cleanup();
  }
});

test("a Core 0.2.3 scope that takes writes passes discovery and fails read-only admission", async () => {
  const f = await serveFixture("read-write");
  try {
    const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
    const row = (id) => r.obligations.find((x) => x.id === id);
    assert.equal(row("core.discovery")?.state, "pass");
    assert.equal(row("core.read-only")?.state, "fail");
    assert.equal(row("core.unoffered")?.state, "not-run");
  } finally {
    await f.cleanup();
  }
});

// When the inventory fails, the rows that compare against it wait for it instead of throwing
// into a harness error; export still checks the export on its own.
test("rows that compare against the inventory wait for it when it fails", async () => {
  const f = await serveFixture("extended-no-inventory");
  try {
    const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
    const state = (id) => r.obligations.find((x) => x.id === id)?.state;
    assert.equal(state("core.inventory"), "fail");
    assert.equal(state("core.export"), "pass");
    assert.equal(state("core.sorting"), "not-run");
    assert.equal(state("core.history"), "not-run");
  } finally {
    await f.cleanup();
  }
});

// Export includes only Durable resources (core.lumen.md#StorageClass). The fixture's data is Durable and its
// capabilities and channel are Intrinsic, so core.export expects exactly the Durable ones, in the
// current-state export and in the history export, and fails either export when it holds an
// Intrinsic resource or omits a Durable one.
for (const [mutation, expected] of [
  ["extended", "pass"],
  ["extended-export-intrinsic", "fail"],
  ["extended-export-omits-durable", "fail"],
  ["extended-history-export-intrinsic", "fail"],
  ["extended-history-export-omits-durable", "fail"],
])
  test(`core.export expects exactly the Durable resources: ${mutation}`, async () => {
    const f = await serveFixture(mutation);
    try {
      const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
      const row = r.obligations.find((x) => x.id === "core.export");
      assert.equal(row?.state, expected, JSON.stringify(row));
    } finally {
      await f.cleanup();
    }
  });

// A type definition is checked against Core 0.2.3-rc3's TypeDef (its core.lumen.md#§2.1 and
// L546-554): the type's own `authority` and `name`, `refines` as a TypeRef `{ authority?, type }`,
// and a property's access modes `computed` and `readonly`, at most one of them set.
const typeDef = (body) => ({
  id: { id: "types/note", rev: "1" },
  type: "core/type-def",
  body,
});
const rc3TypeDef = () => ({
  authority: { scope: "https://example.test/", id: "types" },
  name: "note/task",
  refines: { authority: { id: "types" }, type: "note" },
  abstract: false,
  properties: [
    { name: "title", type: { type: "string" } },
    { name: "updated", type: { type: "string" }, readonly: true },
    { name: "words", type: { type: "number" }, computed: true },
  ],
});
test("descriptors admit Core 0.2.3-rc3's TypeDef", () => {
  descriptor(typeDef(rc3TypeDef()));
  descriptor(typeDef({ properties: [{ name: "title", type: { type: "string" } }] }));
});
for (const [name, mutate] of [
  ["an unknown TypeDef member", (b) => (b.bodySchema = {})],
  ["no properties", (b) => delete b.properties],
  ["a non-string name", (b) => (b.name = 1)],
  ["an authority that is not a reference", (b) => (b.authority = "types")],
  ["refines by a pre-rc3 path", (b) => (b.refines = { path: "note" })],
  ["refines without its type", (b) => delete b.refines.type],
  [
    "a pre-rc3 readOnly property",
    (b) => (b.properties[1] = { ...b.properties[1], readOnly: true }),
  ],
  ["the dropped initOnly", (b) => (b.properties[0].initOnly = true)],
  ["a non-boolean readonly", (b) => (b.properties[1].readonly = "yes")],
  ["both computed and readonly", (b) => (b.properties[2].readonly = true)],
])
  test(`descriptors reject a TypeDef outside Core 0.2.3-rc3: ${name}`, () => {
    const b = rc3TypeDef();
    descriptor(typeDef(b));
    mutate(b);
    assert.throws(() => descriptor(typeDef(b)));
  });

// Leak guard (the census-independent third assertion of the retired mutant family): the
// checker must not echo a server-supplied value into its report. The sentinel
// `DO_NOT_REPORT_SERVER_VALUE` is injected into served records ONLY under
// mutation === "extra-envelope" (the CONDITIONAL at test-support/v02-kit-provider.mjs:502,
// not just the injection at :504) — so the fixture must be "extra-envelope" or the guard is
// vacuous. The positive arm pins that non-vacuity IN the test: the sentinel must be on the
// wire before we assert the checker does not echo it.
test("checker does not echo a server-supplied value into its report", async () => {
  const f = await serveFixture("extra-envelope");
  const served = await fetch(`${f.scope}-/list`, {
    headers: { accept: "application/json" },
  }).then((r) => r.text());
  assert.ok(
    served.includes("DO_NOT_REPORT_SERVER_VALUE"),
    "sentinel must be on the wire or this leak guard is vacuous",
  );
  const report = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
  assert.equal(JSON.stringify(report).includes("DO_NOT_REPORT_SERVER_VALUE"), false);
});

// #652: since #649 a channel's events are pulled at the action fence, GET /{channel}/-/pull
// (core.lumen.md#pull), and a bare GET /{channel} is a `get` of the channel's own resource. `push`
// rides POST /{channel}/-/push (L733), and the changefeed, a source (L1337-1339), refuses it 405
// `channel-not-pushable` (L729, L2180). The fixture is checked against those lines first, so the
// kit's passes below are passes against the spec and not against the kit's own reading of it.
test("the kit reads the changefeed at the action fence and the bare path as the channel", async () => {
  const f = await serveFixture("extended");
  try {
    const bare = await fetch(`${f.scope}sys/changes`).then((r) => r.json());
    assert.equal(bare.id.id, "sys/changes");
    assert.equal(bare.type.split("/").at(-1), "channel");
    assert.equal(bare.body.direction, "source");
    assert.equal(Object.hasOwn(bare, "items"), false);
    const pulled = await fetch(`${f.scope}sys/changes/-/pull`).then((r) => r.json());
    assert.ok(Array.isArray(pulled.items));
    const pushed = await fetch(`${f.scope}sys/changes/-/push`, {
      method: "POST",
      headers: { "Content-Type": "application/jsonl" },
      body: "{}\n",
    });
    assert.equal(pushed.status, 405);
    assert.equal((await pushed.json()).code, "channel-not-pushable");
    const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
    const state = (id) => r.obligations.find((x) => x.id === id)?.state;
    for (const id of ["core.feed", "core.live", "core.safe-reads", "core.unoffered"])
      assert.equal(state(id), "pass", id);
  } finally {
    await f.cleanup();
  }
});

// A provider from before #649, serving the events at the bare channel path, fails the feed; one
// that takes a push to the changefeed fails the refusal probes.
for (const [mutation, row] of [
  ["unfenced-feed", "core.feed"],
  ["pushable-feed", "core.unoffered"],
])
  test(`checker catches a changefeed off the action fence: ${mutation}`, async () => {
    const f = await serveFixture(`extended-${mutation}`);
    try {
      const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
      assert.equal(r.obligations.find((x) => x.id === row)?.state, "fail");
    } finally {
      await f.cleanup();
    }
  });
