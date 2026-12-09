import test from "node:test";
import assert from "node:assert/strict";
import { runV02Provider } from "./v02-provider-kit.mjs";
import { serveFixture } from "./test-support/v02-kit-provider.mjs";
import { capabilities } from "./v02-provider-kit/contract.mjs";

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
    scope: { storageClasses: [], revisionModel: "versioned" },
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
// (core.lumen L717), and a bare GET /{channel} is a `get` of the channel's own resource. `push`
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
