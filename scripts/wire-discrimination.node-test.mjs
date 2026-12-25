import test from "node:test";
import assert from "node:assert/strict";
import { runV02Provider } from "./v02-provider-kit.mjs";
import { HarnessError, parseJson, stringifyJson } from "./v02-provider-kit/transport.mjs";
import { serveFixture } from "./test-support/v02-kit-provider.mjs";
import { capabilities, descriptor, resource } from "./v02-provider-kit/contract.mjs";
import { condition, validateCondition } from "./v02-provider-kit/evaluate.mjs";

const enumerated = async (f, opening) => {
  const url = new URL(opening, f.scope);
  const items = [];
  for (let n = 0; n < 100; n++) {
    const page = await fetch(url).then((x) => x.json());
    items.push(...page.items);
    if (page.cursor === undefined) return items;
    url.searchParams.set("after", page.cursor);
  }
  assert.fail("Enumeration did not terminate");
};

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
  ["sort-forgotten", "core.sorting"],
  ["sort-unbound", "core.sorting"],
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

for (const variant of ["extended", "extended-accept-null", "extended-accept-scope"]) {
  test(`Stdlib reads reject explicit scope before dispatch on ${variant}`, async () => {
    const report = await runV02Provider(await serveFixture(variant), { maxPages: 100 });
    for (const name of ["query", "count", "search"]) {
      const row = report.obligations.find((item) => item.id === `stdlib.${name}`);
      assert.equal(row?.state, variant === "extended" ? "pass" : "fail", name);
    }
  });
}

// The checker reads an integer beyond 2^53 exactly, as a BigInt from its source text, and writes it
// back exactly (core.lumen.md#integer: no protocol magnitude bound; core.lumen.md#rep: round-trip
// fidelity). What a double cannot hold losslessly, it still refuses as a harness error.
test("the checker carries integers beyond 2^53 exactly, both ways", () => {
  const read = parseJson(
    '{"a":9007199254740993,"b":[-123456789012345678901234567890,1e30,12.0e1],"c":1.5,"d":42}',
  );
  assert.equal(read.a, 9007199254740993n);
  assert.deepEqual(read.b, [
    -123456789012345678901234567890n,
    1000000000000000000000000000000n,
    120,
  ]);
  assert.equal(read.c, 1.5);
  assert.equal(read.d, 42);
  assert.equal(
    stringifyJson(read),
    '{"a":9007199254740993,"b":[-123456789012345678901234567890,1000000000000000000000000000000,120],"c":1.5,"d":42}',
  );
  for (const text of ["1e400", "9007199254740993.5"])
    assert.throws(() => parseJson(text), HarnessError, text);
});

// The unmutated extended fixture passes core.sorting. Without this, a kit and fixture that agree on a
// wrong key (they once both used `order`; SortKey's member is `direction`, core.lumen#SortKey) pass
// together while the mutation test above still sees a fail.
test("the extended fixture passes core.sorting", async () => {
  const r = await runV02Provider(await serveFixture("extended"), {
    allowRefusalProbes: true,
    maxPages: 100,
  });
  const row = r.obligations.find((x) => x.id === "core.sorting");
  assert.equal(row?.state, "pass", row?.reason);
});

test("after alone preserves sort, filter and projection across multiple pages", async () => {
  const f = await serveFixture("extended");
  try {
    const first = new URL("-/enumerate", f.scope);
    const sort = [{ field: ["body", "ordinal"], direction: "desc" }];
    first.searchParams.set("sort", JSON.stringify(sort));
    first.searchParams.set(
      "where",
      JSON.stringify([{ kind: "compare", field: ["id", "id"], op: "in", value: ["a", "b", "c"] }]),
    );
    first.searchParams.set("include", "body/title");
    first.searchParams.set("limit", "1");
    const page = async (url) => {
      const r = await fetch(url);
      assert.equal(r.status, 200);
      const p = await r.json();
      assert.equal(p.items.length, 1);
      assert.deepEqual(Object.keys(p.items[0].body), ["title"]);
      return p;
    };
    const start = await page(first);
    assert.equal(start.items[0].id.id, "b");
    const resume = new URL("-/enumerate?limit=1", f.scope);
    resume.searchParams.set("after", start.cursor);
    const second = await page(resume);
    assert.equal(second.items[0].id.id, "a");
    resume.searchParams.set("after", second.cursor);
    resume.searchParams.delete("limit");
    const last = await page(resume);
    assert.equal(last.items[0].id.id, "c");
    assert.equal(last.cursor, undefined);
    resume.searchParams.set("sort", JSON.stringify(sort));
    const partial = await fetch(resume);
    assert.equal(partial.status, 400);
    assert.equal((await partial.json()).code, "invalid-parameter");
    first.searchParams.set("after", second.cursor);
    first.searchParams.set(
      "sort",
      JSON.stringify([{ direction: "desc", field: ["body", "ordinal"] }], null, 1),
    );
    first.searchParams.delete("include");
    first.searchParams.set("select", JSON.stringify({ include: ["/body/title"] }));
    assert.deepEqual(await page(first), last);
    first.searchParams.set(
      "sort",
      JSON.stringify([{ field: ["body", "ordinal"], direction: "asc" }]),
    );
    const bad = await fetch(first);
    assert.equal(bad.status, 400);
    assert.equal((await bad.json()).code, "invalid-parameter");
  } finally {
    await f.cleanup();
  }
});

// External regression, reported by Chris Sells (#442 comment 7142885377): core.lumen
// declares EnumerateCaps.compactFilter: bool (required; it was ListCaps until `list` became
// `enumerate`). A scope omitting it was wrongly accepted and a valid `compactFilter: false` threw
// "undefined member"; both now correct.
test("EnumerateCaps requires a boolean compactFilter, rejecting both omission and a non-boolean", () => {
  const caps = () => ({
    core: {
      show: { selector: true },
      enumerate: { conditions: [], selector: true, sort: false, compactFilter: false },
    },
    scope: { storageClasses: [], revisionModel: "versioned", idModel: "permanent" },
  });
  // Present and boolean is accepted.
  capabilities(caps());
  // Omitting the required field is rejected.
  const omitted = caps();
  delete omitted.core.enumerate.compactFilter;
  assert.throws(() => capabilities(omitted));
  // A non-boolean value is rejected.
  const stringly = caps();
  stringly.core.enumerate.compactFilter = "false";
  assert.throws(() => capabilities(stringly));
});

// Core 0.2.3's capability records, core.lumen.md#§3.3. Every member of every record, each
// optional one present, so the closed records are checked against the whole definition.
const core023 = () => ({
  core: {
    show: { selector: true },
    enumerate: {
      // core.lumen.md#ConditionKind: the advertised spelling is the wire `kind`, kebab-case.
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
    changes: { sse: true },
    create: { serverAllocatesId: true, clientProposedId: true, idempotencyKey: true },
    put: { ifRevision: true, ifAbsent: true, precondition: true, revive: false },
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
    call: {},
  },
  scope: {
    storageClasses: ["durable"],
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
  for (const k of ["enumerate", "changes", "create", "put", "patch", "delete", "revisions"])
    delete minimal.core[k];
  for (const k of ["export", "import", "call"]) delete minimal.core[k];
  delete minimal.scope.aliases;
  delete minimal.scope.bodyFormSpill;
  capabilities(minimal);
  const bare = core023();
  delete bare.core.enumerate.maxLimit;
  for (const k of ["referentialIntegrity", "cascade", "dryRun"]) delete bare.core.delete[k];
  delete bare.core.import.window;
  capabilities(bare);
});

// Each mutation leaves the record outside Core 0.2.3 by exactly one member or rule. The
// unmutated record is accepted first, so a rejection here is the mutation's and not the base's.
for (const [name, mutate] of [
  // core.lumen.md#ConditionKind: the pre-#606 camelCase spellings are not ConditionKinds.
  ["camelCase containsAny", (c) => (c.core.enumerate.conditions[5] = "containsAny")],
  ["camelCase isType", (c) => (c.core.enumerate.conditions[7] = "isType")],
  ["an undefined condition kind", (c) => c.core.enumerate.conditions.push("near")],
  ["a repeated condition kind", (c) => c.core.enumerate.conditions.push("compare")],
  // core.lumen.md#CoreCapabilities: the core record is closed.
  ["an undefined core primitive", (c) => (c.core.apply = {})],
  // core.lumen.md#CreateCaps: CreateCaps' three members are required.
  ["create without idempotencyKey", (c) => delete c.core.create.idempotencyKey],
  // core.lumen.md#PutCaps: PutCaps' guards are required booleans.
  ["put without ifAbsent", (c) => delete c.core.put.ifAbsent],
  ["put without precondition", (c) => delete c.core.put.precondition],
  ["a non-boolean put guard", (c) => (c.core.put.ifRevision = "true")],
  // core.lumen.md#PatchCaps: the If-Match guard is `ifRevision`, not the pre-0.2.3 `ifMatch`.
  ["patch with ifMatch", (c) => (c.core.patch.ifMatch = true)],
  ["patch without ifRevision", (c) => delete c.core.patch.ifRevision],
  ["delete without precondition", (c) => delete c.core.delete.precondition],
  ["a non-boolean delete dryRun", (c) => (c.core.delete.dryRun = 1)],
  // core.lumen.md#DeleteCaps: `cascade` requires `referentialIntegrity`.
  ["delete cascade without referentialIntegrity", (c) => delete c.core.delete.referentialIntegrity],
  // core.lumen.md#RevisionsCaps: RevisionsCaps carries a required `selector`.
  ["revisions without selector", (c) => (c.core.revisions = {})],
  // core.lumen.md#CoreCapabilities: `revisions` is offered only by a versioned scope.
  ["revisions on an unversioned scope", (c) => (c.scope.revisionModel = "unversioned")],
  // core.lumen.md#ExportCaps: ExportCaps' `selector` is required.
  ["export without selector", (c) => delete c.core.export.selector],
  // core.lumen.md#ImportCaps: ImportCaps' `window` is a bound.
  ["a zero import window", (c) => (c.core.import.window = 0)],
  // core.lumen.md#CallCaps: CallCaps is empty and closed; asynchronous invocation is not in Core.
  ["call with an async member", (c) => (c.core.call = { async: false })],
  // core.lumen.md#CoreCapabilities: `cancel` is not a Core primitive.
  ["a retired pull", (c) => (c.core.pull = {})],
  ["a retired push", (c) => (c.core.push = {})],
  ["changes missing sse", (c) => (c.core.changes = {})],
  ["an advertised cancel", (c) => (c.core.cancel = {})],
  // core.lumen.md#ScopeCapabilities: ScopeCapabilities states `idModel` outright, and `bodyFormSpill` is a boolean.
  ["scope without idModel", (c) => delete c.scope.idModel],
  // core.lumen.md#StorageClass is a string; an advertised class is never `intrinsic`.
  ["an object storage class", (c) => (c.scope.storageClasses = [{ kind: "durable" }])],
  ["an advertised intrinsic class", (c) => (c.scope.storageClasses = ["intrinsic"])],
  ["a non-boolean bodyFormSpill", (c) => (c.scope.bodyFormSpill = "yes")],
  // core.lumen.md#IdModel: a reusable scope offering delete advertises `precondition` on delete.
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
    for (const id of [
      "core.discovery",
      "core.read-only",
      "core.inventory",
      "core.enumerate-filter",
    ])
      assert.equal(state(id), "pass", id);
  } finally {
    await f.cleanup();
  }
});

// The standard library is found where it is installed, and called there (core.lumen.md#PathString, core.lumen.md#call;
// gastownhall/bdp#727 dropped the short `stdlib/<op>` form). Its bounds are read from a `packs`
// member or from each Operation's metadata: Core's Capabilities names no package.
test("the kit finds the stdlib by its installed operations, with or without a packs member", async () => {
  for (const mutation of ["none", "stdlib-on-operations"]) {
    const f = await serveFixture(mutation);
    try {
      const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
      const state = (id) => r.obligations.find((x) => x.id === id)?.state;
      assert.deepEqual(r.discovered.stdlib, { query: true, count: true }, mutation);
      // The fixture answers a call at the installed address alone, so these pass only there.
      for (const id of ["core.discovery", "stdlib.query", "stdlib.count"])
        assert.equal(state(id), "pass", `${mutation} ${id}`);
    } finally {
      await f.cleanup();
    }
  }
});

// A package member, a parameter, a Record property and the return clause carry `about` (Markdown)
// and the last three `metadata` (core.lumen.md#PackageMember, #ParameterDeclaration, #Signature;
// #881). The kit reads them, and fails one that is not text or not an object.
for (const [mutation, expected] of [
  ["none", "pass"],
  ["descriptor-about-not-text", "fail"],
  ["descriptor-returns-metadata-not-object", "fail"],
])
  test(`core.descriptors reads about, returns and metadata: ${mutation}`, async () => {
    const f = await serveFixture(mutation);
    try {
      const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
      const row = r.obligations.find((x) => x.id === "core.descriptors");
      assert.equal(row?.state, expected, JSON.stringify(row));
    } finally {
      await f.cleanup();
    }
  });

// An enumerated Intrinsic is computed, not stored: a show pinned to its rev and `revisions` of it
// are each 400 invalid-parameter (core.lumen.md#StorageClass). The kit samples it as Core answers
// it, and fails a scope that pins or keeps history for one.
for (const [mutation, id, expected] of [
  ["extended", "core.point-read", "pass"],
  ["extended", "core.history", "pass"],
  ["extended-intrinsic-pinnable", "core.point-read", "fail"],
  ["extended-intrinsic-has-history", "core.history", "fail"],
])
  test(`an enumerated Intrinsic is read as Core answers it: ${mutation} ${id}`, async () => {
    const f = await serveFixture(mutation);
    try {
      const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
      const row = r.obligations.find((x) => x.id === id);
      assert.equal(row?.state, expected, JSON.stringify(row));
      const failing = r.obligations.filter((x) => x.state === "fail").map((x) => x.id);
      assert.deepEqual(failing, expected === "fail" ? [id] : []);
    } finally {
      await f.cleanup();
    }
  });

// The default query reply delivers an array. Its limit bounds that array.
for (const [mutation, failing] of [
  ["none", []],
  ["query-request-paging", ["stdlib.query-limits"]],
  ["query-short", ["stdlib.query"]],
  ["query-no-settlement", ["stdlib.query-jsonl"]],
  ["cursor-unbound", ["core.enumerate-continuation"]],
  ["export-cut", ["core.export"]],
  ["extended", []],
  ["extended-query-request-paging", ["stdlib.query-limits"]],
])
  test(`sequence contract discrimination: ${mutation}`, async () => {
    const f = await serveFixture(mutation);
    try {
      const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
      const failed = r.obligations.filter((x) => x.state === "fail").map((x) => x.id);
      assert.deepEqual(failed.sort(), failing);
    } finally {
      await f.cleanup();
    }
  });

// `?include=` and `?omit=` are the baseline params a selector lowers to (core.lumen.md#selector);
// a scope that honors only `?select=` fails core.projection.
for (const [mutation, expected] of [
  ["none", "pass"],
  ["selector-params-ignored", "fail"],
])
  test(`core.projection reads the baseline selector params: ${mutation}`, async () => {
    const f = await serveFixture(mutation);
    try {
      const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
      const row = r.obligations.find((x) => x.id === "core.projection");
      assert.equal(row?.state, expected, JSON.stringify(row));
    } finally {
      await f.cleanup();
    }
  });

// THE OVERLAY (core.lumen.md#Alias): on a scope advertising `aliases`, GET {name} is served as
// GET {target} with Content-Location naming the target, and enumerate on `body.target` finds the
// name. A scope with no alias to read through leaves the check not run, never passed.
for (const [mutation, expected] of [
  ["none", "not-applicable"],
  ["aliases", "pass"],
  ["aliases-advertised", "not-run"],
  ["aliases-no-overlay", "fail"],
  ["aliases-no-content-location", "fail"],
])
  test(`core.alias.overlay: ${mutation}`, async () => {
    const f = await serveFixture(mutation);
    try {
      const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
      const row = r.obligations.find((x) => x.id === "core.alias.overlay");
      assert.equal(row?.state, expected, JSON.stringify(row));
      if (expected === "fail" || expected === "pass")
        assert.deepEqual(
          r.obligations.filter((x) => x.state === "fail").map((x) => x.id),
          expected === "fail" ? ["core.alias.overlay"] : [],
        );
    } finally {
      await f.cleanup();
    }
  });

// ServiceDescriptor.supportedVersions is optional: one SupportedVersion per BDP version the service
// speaks, `version` among them (core.lumen.md#ServiceDescriptor, core.lumen.md#SupportedVersion).
for (const [mutation, expected] of [
  ["none", "pass"],
  ["supported-versions-without-version", "fail"],
  ["supported-versions-bad-spec", "fail"],
  ["supported-versions-duplicate", "fail"],
])
  test(`core.discovery reads ServiceDescriptor.supportedVersions: ${mutation}`, async () => {
    const f = await serveFixture(mutation);
    try {
      const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
      const row = r.obligations.find((x) => x.id === "core.discovery");
      assert.equal(row?.state, expected, JSON.stringify(row));
    } finally {
      await f.cleanup();
    }
  });

test("checker catches a stdlib advertised but answered only at the short address", async () => {
  const f = await serveFixture("stdlib-short-form");
  try {
    const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
    assert.equal(r.obligations.find((x) => x.id === "core.discovery")?.state, "fail");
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

for (const [mutation, prerequisite, dependent] of [
  ["empty-inventory", "core.inventory", "core.enumerate-filter"],
  ["missing-cause", "core.discovery", "core.live"],
])
  test(`${dependent} waits for failed ${prerequisite} on ${mutation}`, async () => {
    const report = await runV02Provider(await serveFixture(mutation), {
      only: ["core.discovery", prerequisite, dependent],
    });
    const row = (id) => report.obligations.find((o) => o.id === id);
    assert.equal(row(prerequisite).state, "fail");
    assert.equal(row(dependent).state, "not-run");
    assert.equal(row(dependent).required, true);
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
  // A retired resource's tombstone is a Resource (core.lumen.md#rep) a current-state export may
  // carry (core.lumen.md#import); the list does not hold it. One for a resource the list holds is a contradiction.
  ["extended-export-tombstone", "pass"],
  ["extended-export-retires-listed", "fail"],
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

// A type is declared by a BeadType (core.lumen.md#BeadType), a PackageMember (core.lumen.md#PackageMember) under the
// fixed type path `beadtype` (core.lumen.md#Authority): its `memberName`, its structure as a BeadSchema value (the
// closed union of core.lumen.md#§2.1, core.lumen.md#BeadSchema, not a JSON Schema document), the single parent it `refines` as a
// TypeRef (core.lumen.md#TypeRef) and the computed `supertypes`. A relationship type's is the RelationshipType
// refinement (core.lumen.md#RelationshipType) at `beadtype/relationship-type`.
const member = (type, body) => ({ id: { id: "sys/packages/kit/note/task", rev: "1" }, type, body });
const beadType = () => ({
  packageAuthority: { scope: "https://example.test/", id: "sys/packages/kit" },
  memberName: "note/task",
  refines: { authority: { scope: "https://example.test/", id: "sys/packages/kit" }, type: "note" },
  abstract: false,
  bodySchema: {
    kind: "record",
    properties: [
      { name: "title", type: { kind: "scalar", of: "string" }, required: true },
      {
        name: "updated",
        type: { kind: "scalar", of: "string", constraints: { format: "date-time" } },
        required: false,
        access: "readonly",
      },
      {
        name: "words",
        type: { kind: "scalar", of: "integer" },
        required: false,
        access: "computed",
      },
      {
        name: "tags",
        type: { kind: "array", element: { kind: "scalar", of: "string" } },
        required: false,
      },
      { name: "parent", type: { kind: "ref", to: { type: "note" } }, required: false },
      {
        name: "extra",
        type: { kind: "json-type", jsonSchema: { kind: "inline", text: '{"type":"object"}' } },
        required: false,
      },
    ],
    open: false,
  },
  supertypes: [
    { authority: { scope: "https://example.test/", id: "sys/packages/kit" }, type: "note" },
  ],
});
test("descriptors admit main's BeadType and RelationshipType", () => {
  descriptor(member("beadtype", beadType()));
  descriptor(
    member("beadtype", {
      memberName: "note",
      bodySchema: { kind: "record", properties: [], open: true },
      supertypes: [],
    }),
  );
  descriptor(
    member("beadtype/relationship-type", {
      ...beadType(),
      source: { type: "note" },
      target: { type: "note" },
      referentialIntegrity: "dangle",
      acyclic: true,
    }),
  );
});
for (const [name, mutate] of [
  ["no memberName", (b) => delete b.memberName],
  ["a non-string memberName", (b) => (b.memberName = 1)],
  ["a packageAuthority that is not a reference", (b) => (b.packageAuthority = "kit")],
  ["an undeclared member", (b) => (b.extra = true)],
  ["RC3's properties in place of bodySchema", (b) => (b.properties = [])],
  ["no bodySchema", (b) => delete b.bodySchema],
  ["a JSON Schema document as bodySchema", (b) => (b.bodySchema = { type: "object" })],
  [
    "a pre-#653 Record of fields",
    (b) => (b.bodySchema = { kind: "record", fields: [], open: true }),
  ],
  ["a property that omits required", (b) => delete b.bodySchema.properties[0].required],
  ["RC3's readonly flag on a property", (b) => (b.bodySchema.properties[1].readonly = true)],
  [
    "an access mode outside computed and readonly",
    (b) => (b.bodySchema.properties[1].access = "initOnly"),
  ],
  ["a pre-#707 facet", (b) => (b.bodySchema.properties[2].type.constraints = { min: 0 })],
  ["a JsonType with no source", (b) => delete b.bodySchema.properties[5].type.jsonSchema],
  ["refines by a bare path", (b) => (b.refines = "note")],
  ["refines without its type", (b) => delete b.refines.type],
  ["no supertypes", (b) => delete b.supertypes],
  ["supertypes that omit the parent", (b) => (b.supertypes = [])],
  ["supertypes as bare paths", (b) => (b.supertypes = ["note"])],
  ["a relationship member on a plain BeadType", (b) => (b.acyclic = true)],
])
  test(`descriptors reject a BeadType outside main's: ${name}`, () => {
    const b = beadType();
    descriptor(member("beadtype", b));
    mutate(b);
    assert.throws(() => descriptor(member("beadtype", b)));
  });

test("Operation descriptors reflect streaming only on array successes", () => {
  const operation = () => ({ memberName: "query", signature: {}, pure: true, safe: true });
  descriptor(member("operation", operation()));
  const array = () => ({
    ...operation(),
    signature: { success: { kind: "array", element: { kind: "scalar", of: "integer" } } },
    produces: ["jsonl", "sse"],
  });
  descriptor(member("operation", array()));
  for (const [type, body, mutate] of [
    ["operation", operation(), (b) => delete b.memberName],
    ["operation", operation(), (b) => (b.implementation = {})],
    ["operation", operation(), (b) => (b.produces = ["jsonl"])],
    ["operation", array(), (b) => (b.produces = [])],
    ["operation", array(), (b) => (b.produces = ["sse", "sse"])],
    ["operation", array(), (b) => (b.produces = ["csv"])],
  ]) {
    mutate(body);
    assert.throws(() => descriptor(member(type, body)), type);
  }
  // The core authority's member types have no `core/` prefix (core.lumen.md#Authority): another type whose path
  // happens to end the same way is not a member and its body is its own.
  descriptor(member("core/type-def", { properties: [] }));
  descriptor(member("acme/channel", { anything: true }));
});

// isType names a TypeRef and matches `exact` or `is-a` (core.lumen.md#listCondition). `is-a` is
// membership in the type's own declared `supertypes` or the type itself, never a scan of the type
// path: `notebook` refines `note` and is-a `note`, and `note/task`, which nothing declares, is not.
test("the reference evaluator reads isType as a TypeRef with exact and is-a", () => {
  const r = (id, type, authority) => ({
    id: { id },
    type,
    body: {},
    ...(authority ? { authority } : {}),
  });
  const kit = { id: "sys/packages/kit" };
  const resources = [
    r("a", "note"),
    r("b", "note/task"),
    r("c", "notebook", kit),
    {
      id: { id: "sys/packages/kit/notebook" },
      type: "beadtype",
      body: {
        packageAuthority: kit,
        memberName: "notebook",
        refines: { type: "note" },
        bodySchema: { kind: "record", properties: [], open: true },
        supertypes: [{ authority: kit, type: "note" }],
      },
    },
  ];
  const ids = (c) => resources.filter((x) => condition(c, x, resources)).map((x) => x.id.id);
  assert.deepEqual(ids({ kind: "is-type", type: { type: "note" } }), ["a", "c"]);
  assert.deepEqual(ids({ kind: "is-type", type: { type: "note" }, match: "is-a" }), ["a", "c"]);
  assert.deepEqual(ids({ kind: "is-type", type: { type: "note" }, match: "exact" }), ["a"]);
  assert.deepEqual(ids({ kind: "is-type", type: { type: "notebook" }, match: "exact" }), ["c"]);
  // A TypeRef that names an authority needs it: `a` states none, and `c`'s ancestor carries it.
  assert.deepEqual(ids({ kind: "is-type", type: { authority: kit, type: "note" } }), ["c"]);
  assert.deepEqual(ids({ kind: "is-type", type: { authority: kit, type: "notebook" } }), ["c"]);
  validateCondition({ kind: "is-type", type: { type: "note" } });
  validateCondition({ kind: "is-type", type: { authority: kit, type: "note" }, match: "is-a" });
  assert.throws(() => validateCondition({ kind: "is-type", type: "note" }));
  assert.throws(() =>
    validateCondition({ kind: "is-type", type: { type: "note" }, match: "prefix" }),
  );
});

// The fixture is held to those lines first: it refuses a bare type path and `prefix`, and gives
// `notebook` as a `note`. Then the kit's enumerate-filter probes pass against it, and fail against a
// provider that scans the type path, which misses `notebook`.
test("core.enumerate-filter probes isType with TypeRefs, and by supertypes", async () => {
  const f = await serveFixture("extended");
  try {
    const where = (c) => `${f.scope}-/enumerate?where=${encodeURIComponent(JSON.stringify([c]))}`;
    const listed = async (c) => (await enumerated(f, where(c))).map((x) => x.id.id);
    assert.deepEqual(await listed({ kind: "is-type", type: { type: "note" } }), ["a", "b", "c"]);
    assert.deepEqual(await listed({ kind: "is-type", type: { type: "note" }, match: "exact" }), [
      "a",
      "b",
    ]);
    for (const c of [
      { kind: "is-type", type: "note" },
      { kind: "is-type", type: { type: "note" }, match: "prefix" },
    ])
      assert.equal((await fetch(where(c))).status, 400);
    const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
    const state = (id) => r.obligations.find((x) => x.id === id)?.state;
    for (const id of ["core.enumerate-filter", "core.descriptors", "stdlib.count", "stdlib.lint"])
      assert.equal(state(id), "pass", id);
  } finally {
    await f.cleanup();
  }
});
// A `limit` above `maxLimit` clamps to `maxLimit` items and a cursor: `maxLimit` is a ceiling a
// read pages past, not a bound it faults on (core.lumen.md#§2.2, core.lumen.md#CoreCapabilities). The fixture's ceiling is
// 2; a provider that refuses the request, as one might before #630 settled it, fails
// core.enumerate-continuation.
test("core.enumerate-continuation expects a limit above maxLimit to clamp", async () => {
  const f = await serveFixture("none");
  try {
    const over = await fetch(`${f.scope}-/enumerate?limit=3`);
    assert.equal(over.status, 200);
    const p = await over.json();
    assert.equal(p.items.length, 2);
    assert.equal(typeof p.cursor, "string");
    assert.equal(p.channel, undefined);
    const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
    assert.equal(r.obligations.find((x) => x.id === "core.enumerate-continuation")?.state, "pass");
  } finally {
    await f.cleanup();
  }
  const refusing = await serveFixture("overlimit-refused");
  try {
    assert.equal((await fetch(`${refusing.scope}-/enumerate?limit=3`)).status, 400);
    const r = await runV02Provider(refusing, { allowRefusalProbes: true, maxPages: 100 });
    assert.equal(r.obligations.find((x) => x.id === "core.enumerate-continuation")?.state, "fail");
  } finally {
    await refusing.cleanup();
  }
});
// An ordering comparison matches only a value of the operand's JSON type, numbers numerically and
// strings by code point (core.lumen.md#listCondition, the rulings on #610 and #766). A provider
// that compares the values as text answers other resources, and the checker's own reference must
// not: it compared as text, and so failed every provider that follows the rule.
test("an ordering comparison is by JSON type, and the checker catches one made as text", async () => {
  const ids = async (f, condition) => {
    const where = encodeURIComponent(JSON.stringify([condition]));
    return (await enumerated(f, `${f.scope}-/enumerate?where=${where}`)).map((r) => r.id.id).sort();
  };
  const byPriority = (op, value) => ({ kind: "compare", field: ["body", "priority"], op, value });
  const byId = (op, value) => ({ kind: "compare", field: ["id", "id"], op, value });
  const f = await serveFixture();
  try {
    // Numbers order numerically: 0 and 2 are below 10, and 10 is not below 2.
    assert.deepEqual(await ids(f, byPriority("lt", 10)), ["b", "c"]);
    assert.deepEqual(await ids(f, byPriority("gt", 2)), ["a"]);
    // A value of another JSON type is a no-match, whichever way the bound points.
    assert.deepEqual(await ids(f, byPriority("lt", "")), []);
    assert.deepEqual(await ids(f, byPriority("gt", "")), []);
    assert.deepEqual(await ids(f, byId("lt", true)), []);
    assert.deepEqual(await ids(f, byId("lt", 2)), []);
    assert.deepEqual(await ids(f, byId("gt", null)), []);
    // Strings order by code point among strings.
    assert.deepEqual(await ids(f, byId("ge", "")), await ids(f, { kind: "has", field: ["id"] }));
    const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
    assert.equal(r.obligations.find((x) => x.id === "core.enumerate-filter")?.state, "pass");
  } finally {
    await f.cleanup();
  }
  const textual = await serveFixture("lexical-compare");
  try {
    assert.deepEqual(await ids(textual, byPriority("lt", 10)), ["c"]);
    const r = await runV02Provider(textual, { allowRefusalProbes: true, maxPages: 100 });
    assert.equal(r.obligations.find((x) => x.id === "core.enumerate-filter")?.state, "fail");
  } finally {
    await textual.cleanup();
  }
});
test("checker catches isType answered by a type-path prefix scan", async () => {
  const f = await serveFixture("extended-istype-prefix");
  try {
    const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
    assert.equal(r.obligations.find((x) => x.id === "core.enumerate-filter")?.state, "fail");
  } finally {
    await f.cleanup();
  }
});

// The envelope's last member is `retired` (core.lumen.md#rep): true on a tombstone, whose body
// is null, and absent or false on a live revision, whose body is not (core.lumen.md#rep).
test("a resource may be a tombstone, and only a tombstone has a null body", () => {
  const rep = (more) => ({ id: { id: "a", rev: "2" }, type: "note", ...more });
  resource(rep({ body: null, retired: true }));
  resource(rep({ body: { title: "Alpha" }, retired: false }));
  resource(rep({ body: { title: "Alpha" } }));
  resource(rep({ retired: true }), { partial: true });
  assert.throws(() => resource(rep({ body: { title: "Alpha" }, retired: true })));
  assert.throws(() => resource(rep({ body: null })));
  assert.throws(() => resource(rep({ body: null, retired: "true" })));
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
  const served = await fetch(`${f.scope}-/enumerate`, {
    headers: { accept: "application/json" },
  }).then((r) => r.text());
  assert.ok(
    served.includes("DO_NOT_REPORT_SERVER_VALUE"),
    "sentinel must be on the wire or this leak guard is vacuous",
  );
  const report = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
  assert.equal(JSON.stringify(report).includes("DO_NOT_REPORT_SERVER_VALUE"), false);
});

test("changes defaults to JSON Lines and permits gaps in retained ordinals", async () => {
  const f = await serveFixture("extended");
  try {
    const log = await fetch(`${f.scope}-/changes`);
    assert.equal(log.headers.get("content-type"), "application/jsonl");
    assert.deepEqual(
      (await log.text())
        .trimEnd()
        .split("\n")
        .map((line) => JSON.parse(line).ordinal),
      [3, 7],
    );
    const expired = await fetch(`${f.scope}-/changes?after=1`);
    assert.equal(expired.status, 410);
    assert.equal((await expired.json()).code, "cursor-expired");
    const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
    const state = (id) => r.obligations.find((x) => x.id === id)?.state;
    for (const id of ["core.feed", "core.live", "core.safe-reads", "core.unoffered"])
      assert.equal(state(id), "pass", id);
  } finally {
    await f.cleanup();
  }
});

for (const [mutation, row] of [
  ["unfenced-feed", "core.feed"],
  ["reverse-feed", "core.feed"],
  ["bad-retention", "core.feed"],
  ["bad-event-id", "core.live"],
  ["ignore-last-id", "core.live"],
])
  test(`checker catches a broken change log: ${mutation}`, async () => {
    const f = await serveFixture(`extended-${mutation}`);
    try {
      const r = await runV02Provider(f, { allowRefusalProbes: true, maxPages: 100 });
      assert.equal(r.obligations.find((x) => x.id === row)?.state, "fail");
    } finally {
      await f.cleanup();
    }
  });

for (const [mutation, expected, reason] of [
  ["openapi"],
  ["other-description"],
  ["obsolete-link", "core.discovery", /undefined member/],
  ["unserved-openapi", "core.discovery", /not served/],
  ["not-openapi", "core.discovery", /OpenAPI 3/],
  ["openapi-missing-jsonl", "stdlib.query-jsonl", /Missing JSON Lines response/],
  ["openapi-missing-call", "core.discovery", /Missing OpenAPI post/],
  ["openapi-stale-signature", "core.discovery", /rejects reflected .*stdlib/],
  ["openapi-wrong-request", "core.discovery", /rejects reflected .*Request/],
  ["openapi-missing-enumerate", "core.inventory", /Missing OpenAPI GET/],
  ["openapi-missing-type-page", "core.inventory", /rejects reflected enumeration page/],
  ["openapi-missing-type", "core.descriptors", /rejects reflected .*kit/],
  ["openapi-wrong-reply", "stdlib.query", /rejects reflected .*Reply/],
])
  test(`optional service description matches the reflected surface: ${mutation}`, async () => {
    const f = await serveFixture(mutation);
    try {
      const r = await runV02Provider(f);
      const failures = r.obligations.filter(
        (row) => row.state === "fail" || row.state === "harness-error",
      );
      if (!expected) assert.deepEqual(failures, []);
      else {
        const row = failures.find((row) => row.id === expected);
        assert.equal(row?.state, "fail", JSON.stringify(failures));
        assert.match(row.reason, reason);
      }
    } finally {
      await f.cleanup();
    }
  });

for (const mutation of [
  "none",
  "call-missing",
  "call-empty-array",
  "call-unwrapped",
  "call-legacy",
  "call-duplicates",
  "call-missing-required",
  "call-unknown",
  "call-null-optional",
])
  test(`named argument refusals on stdlib query: ${mutation}`, async () => {
    const report = await runV02Provider(await serveFixture(mutation), {
      only: ["core.discovery", "stdlib.query-rejections"],
    });
    const row = report.obligations.find((o) => o.id === "stdlib.query-rejections");
    assert.equal(row.state, mutation === "none" ? "pass" : "fail", row.reason);
  });

for (const refused of [false, true]) {
  test(`lexical search uses a rare whole-word phrase (refused=${refused})`, async () => {
    const fixture = await serveFixture(refused ? "extended-search-refused" : "extended");
    const report = await runV02Provider(fixture, { allowRefusalProbes: true, maxPages: 100 });
    const row = report.obligations.find((item) => item.id === "stdlib.search");
    assert.equal(fixture.searches[0], "marigold grows in the sheltered garden near the greenhouse");
    assert.equal(row?.state, refused ? "fail" : "pass", row?.reason);
  });
}
