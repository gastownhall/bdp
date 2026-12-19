import test from "node:test";
import assert from "node:assert/strict";
import { execFile, execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { parseV02Arguments, runReadWrite } from "./v02-provider-kit.mjs";
import { defaultSubject, normalizeSubject } from "./v02-provider-kit/read-write/context.mjs";
import { obligationIds, obligations } from "./v02-provider-kit/read-write/runner.mjs";
import { serveReadWriteFixture } from "./test-support/v02-read-write-provider.mjs";

// The read/write profile against a minimal in-memory scope written from core.lumen, and against
// deliberately broken variants of it. The conformant scope must pass every obligation; each broken
// variant must fail the obligation that names its defect, and no other.

const run = async (variant, options = {}) =>
  runReadWrite(await serveReadWriteFixture(variant), { maxPages: 1000, ...options });
const notPassing = (report) =>
  report.obligations
    .filter((o) => o.state !== "pass")
    .map((o) => `${o.id}: ${o.state}: ${o.reason}`);

test("subject calls require a named argument object and preserve arrays and null as values", () => {
  const subject = (args) => ({
    ...defaultSubject,
    call: { ...defaultSubject.call, arguments: args },
  });
  for (const args of [null, undefined, [], [{ name: "text", value: "probe" }]])
    assert.throws(() => normalizeSubject(subject(args)), /arguments object/);
  for (const args of [{}, { tags: ["bug", "urgent"], optional: null }])
    assert.deepEqual(normalizeSubject(subject(args)).call.arguments, args);
});

test("the conformant scope passes every obligation", async () => {
  const report = await run();
  assert.deepEqual(notPassing(report), []);
  assert.deepEqual(
    report.obligations.map((o) => o.id),
    obligationIds,
  );
  assert.equal(report.state, "pass");
  assert.equal(report.exitCode, 0);
  assert.equal(report.claimEligible, true);
  assert.equal(report.lifecycle.cleanup, "pass");
});

for (const [variant, state] of [
  ["oneShotOnly", "not-applicable"],
  ["tinyWindow", "pass"],
  ["busyImport", "not-run"],
  ["spentCredit", "not-run"],
  ["badReplay", "fail"],
]) {
  test(`chunked import with ${variant} is ${state}`, async () => {
    const id = "core.import.chunked";
    const report = await run(variant, { only: [id] });
    const row = report.obligations.find((o) => o.id === id);
    assert.equal(row.state, state, row.reason);
    if (variant === "busyImport") assert.match(row.reason, /deferred/);
    if (variant === "spentCredit") assert.match(row.reason, /credit/);
    if (variant === "badReplay") assert.match(row.reason, /Deduped/);
  });
}

// Rev is opaque and per resource (core.lumen.md#Rev): two resources may share a token.
test("a scope whose revisions are numbered per resource passes every obligation", async () => {
  assert.deepEqual(notPassing(await run("perResourceRevs")), []);
});

// Every obligation cites the Core text it checks BY NAME, never by line: a line cite breaks the
// moment text moves, and before this change 157 of 209 named cites had already drifted to the
// wrong declaration. An anchor is `core.lumen.md#<X>`, where X is a declaration (its `#### `X``
// heading), a section or part (`§3.1`, `§3`, `§0`), an Appendix D item (`D.6`), or an
// appendix (`Appendix D`). An anchor that resolves to nothing means the spec moved under the
// profile. Obligation-level precision comes with the stable obligation ids (#756).
test("every obligation cites a Core anchor that exists", () => {
  const md = execFileSync(
    "python3",
    [fileURLToPath(new URL("./rc6-source.py", import.meta.url)), "core"],
    { encoding: "utf8" },
  ).split("\n");
  // Each anchor form: the line shape that declares it, and the name a cite uses for it.
  const anchorForms = [
    [/^#### (`\w+`(?: · `\w+`)*)$/, (x) => x.match(/\w+/g)],
    [/^### (\d+\.\d+) /, (x) => `§${x}`],
    [/^## (\d+)\. /, (x) => `§${x}`],
    [/^### (§\d+)\./, (x) => x],
    [/^## (Appendix [A-Z])\./, (x) => x],
    [/^### ([A-E]\.\d+) /, (x) => x],
  ];
  const names = new Set();
  for (const l of md) {
    for (const [form, name] of anchorForms) {
      const m = form.exec(l);
      if (m) {
        for (const n of [name(m[1])].flat()) names.add(n);
        break;
      }
    }
  }
  for (const o of obligations) {
    assert.ok(o.cites.length > 0, `${o.id} cites nothing`);
    for (const cite of o.cites) {
      assert.match(cite, /^core\.lumen\.md#/, `${o.id}: ${cite}`);
      const anchors = [...cite.matchAll(/core\.lumen\.md#((?:Appendix [A-Z])|[^\s,;:)]+)/g)].map(
        (m) => m[1],
      );
      for (const a of anchors) assert.ok(names.has(a), `${o.id}: ${cite} — no anchor ${a}`);
    }
  }
});

const broken = [
  ["closedRevisionsCaps", "core.discovery.versioned"],
  ["missing412", "core.guard.if-match"],
  ["raceTwoWinners", "core.concurrency"],
  ["patchMergeFallback", "core.patch.media-type"],
  ["reuseTombstone", "core.delete.permanent"],
  ["feedNoChangeEvent", "core.feed.every-write"],
  ["pinnedReturnsCurrent", "core.versions.pinned"],
  ["acceptProjectedImport", "core.import.round-trip"],
  ["reviveIgnored", "core.put.revive"],
  ["patchTestIgnored", "core.patch.test-op"],
  ["importDeletesOthers", "core.import.leaves-others"],
  ["resumeDropsFilter", "core.export.resume-keeps-selection"],
  ["resumeDropsProjection", "core.export.resume-keeps-projection"],
  ["resumeDropsRevisions", "core.export.resume-keeps-revisions"],
  ["resumeAcceptsDifferentSelection", "core.export.resume-differing-selection"],
  ["reviveFeedUpdated", "core.put.revive"],
  ["reviveGuardsSkipped", "core.put.revive"],
  ["numbersRounded", "core.put.exact-scalars"],
  ["textNormalized", "core.put.exact-scalars"],
  ["supportedVersionsWithoutVersion", "core.discovery"],
  ["supportedVersionsDuplicate", "core.discovery"],
  ["reservedPutOpen", "core.write.reserved-roots"],
  ["reservedPatchOpen", "core.write.reserved-roots"],
  ["reservedDeleteOpen", "core.write.reserved-roots"],
  ["reservedCreateOpen", "core.write.reserved-roots"],
  ["reservedCreatePrefixOpen", "core.write.reserved-roots"],
  ["filterRounded", "core.filter.eq-large-integer"],
  ["noChangeByBytes", "core.put.no-change-json-equality"],
  ["camelConditions", "core.discovery"],
  ["projectionDropsIdentity", "core.projection"],
  ["callEscapedDuplicate", "core.call.named-arguments"],
  ["callIdOnRefusal", "core.call.named-arguments"],
  ["callOutcome", "core.call.named-arguments"],
  ["callLegacy", "core.call.named-arguments"],
  ["callNull", "core.call.named-arguments"],
  ["callerProvenanceOpen", "core.call.provenance"],
  ["missingVary", "core.feed.negotiation"],
  ["freshSnapshot", "core.enumerate.continuation"],
  ["freshHistory", "core.versions.window"],
  ["changedSelection", "core.enumerate.continuation"],
  ["requiresFilter", "core.enumerate.continuation"],
  ["wrongChangeOrdinal", "core.export.current"],
  ["jsonlIgnored", "core.feed.jsonl"],
  ["sseNotLive", "core.feed.sse"],
  ["sseIgnoresLastEventId", "core.feed.sse"],
  ["enumerateJsonl", "core.enumerate.json-only"],
  ["patchLiteralPaths", "core.patch.read-only"],
  ["importRetiredFault", "core.import.retired-target", "core.declared-statuses"],
  ["oneShotPartial", "core.import.one-shot-window"],
  ["absentGuard404", "core.put.guard-absent", "core.declared-statuses"],
  ["redeleteGuardRefused", "core.delete.guarded-idempotent"],
  ["aliasChains", "core.alias.single-hop"],
  ["latin1Cursors", "core.cursor.any-id"],
  ["transactionOnNoChange", "core.reply.transaction"],
  ["claimTxnSplit", "core.transaction.shared"],
  ["eventNoCause", "core.cause"],
  ["revisionsLimitIgnored", "core.versions.window"],
  ["createdAtMoves", "core.put.created-at"],
  ["putCreates201", "core.put.create"],
  // Every resource of a versioned scope carries a rev, not only those written (core.lumen.md#rep,
  // core.lumen.md#StorageClass, core.lumen.md#RevisionModel), and a pinned get never answers another state under it.
  ["capabilitiesUnpinned", "core.rev.every-resource"],
  ["enumeratedUnpinned", "core.rev.every-resource"],
  ["intrinsicPinnable", "core.rev.intrinsic"],
  ["intrinsicNo304", "core.rev.intrinsic"],
];

test("changes without after starts at retention, an incomplete resume fails before delivery", async () => {
  const fixture = await serveReadWriteFixture("shortRetention");
  const headers = { Authorization: fixture.authorization };
  try {
    for (const n of [1, 2, 3]) {
      const written = await fetch(new URL("retention", fixture.scope), {
        method: "PUT",
        headers: { ...headers, "Content-Type": "application/json" },
        body: JSON.stringify({ type: "note", body: { title: String(n) } }),
      });
      assert.ok(written.ok);
      await written.text();
    }
    const current = await fetch(new URL("-/changes", fixture.scope), { headers });
    assert.equal(current.status, 200);
    assert.deepEqual(
      (await current.text())
        .trim()
        .split("\n")
        .map((line) => JSON.parse(line).ordinal),
      [2, 3],
    );
    for (const Accept of ["application/jsonl", "text/event-stream"]) {
      const expired = await fetch(new URL("-/changes?after=0", fixture.scope), {
        headers: { ...headers, Accept },
      });
      assert.equal(expired.status, 410);
      assert.equal((await expired.json()).code, "cursor-expired");
    }
  } finally {
    await fixture.cleanup();
  }
});

test("a changes provider without SSE refuses live delivery", async () => {
  const report = await run("withoutSse", { only: ["core.feed.sse"] });
  assert.equal(report.obligations.find((r) => r.id === "core.feed.sse")?.state, "pass");
});

// A variant may name more than one obligation: a fault outside its operation's declared statuses
// also fails core.declared-statuses (gastownhall/bdp#452).
for (const [variant, id, ...also] of broken)
  test(`the ${variant} variant fails ${[id, ...also].join(" and ")} and no other obligation`, async () => {
    const report = await run(variant);
    const row = report.obligations.find((o) => o.id === id);
    assert.ok(row, `no obligation ${id}`);
    assert.equal(row.state, "fail", `${id} was ${row.state}: ${row.reason}`);
    assert.deepEqual(
      report.obligations.filter((o) => o.state === "fail").map((o) => o.id),
      [id, ...also],
    );
    assert.equal(report.state, "fail");
    assert.equal(report.exitCode, 1);
    assert.equal(report.claimEligible, false);
  });

// Integers have no protocol magnitude bound (core.lumen.md#integer). A scope whose data already
// holds one beyond 2^53 is read exactly: before the checker carried such integers as BigInt, every
// changefeed and export read of it was a harness error.
test("a scope already holding an integer beyond 2^53 passes every obligation", async () => {
  const fixture = await serveReadWriteFixture();
  try {
    const seeded = await fetch(new URL("seed/large-integer", fixture.scope), {
      method: "PUT",
      headers: { Authorization: fixture.authorization, "Content-Type": "application/json" },
      body: '{"type":"note","body":{"title":"seed","note":"seed"},"metadata":{"n":123456789012345678901234567890}}',
    });
    assert.ok([200, 201].includes(seeded.status), `seed put answered ${seeded.status}`);
    const report = await runReadWrite(fixture, { maxPages: 1000 });
    assert.deepEqual(notPassing(report), []);
    assert.equal(report.state, "pass");
  } finally {
    await fixture.cleanup();
  }
});

// A scope that does not advertise aliases sanctions nothing under sys/aliases/ (core.lumen.md#reserved
// roots): a put there is refused like any other reserved-root write, and one that takes it fails.
for (const [variant, expected] of [
  ["noAliases", "pass"],
  ["aliasesUnadvertisedWritable", "fail"],
])
  test(`core.write.reserved-roots on a scope without aliases: ${variant}`, async () => {
    const report = await run(variant);
    const row = report.obligations.find((o) => o.id === "core.write.reserved-roots");
    assert.equal(row?.state, expected, row?.reason);
  });

test("a focused run cannot qualify", async () => {
  const report = await run(undefined, { only: ["core.put.replace"] });
  assert.equal(report.obligations.find((o) => o.id === "core.put.replace").state, "pass");
  assert.equal(report.claimEligible, false);
  assert.equal(report.state, "incomplete");
  assert.equal(report.exitCode, 2);
});

test("the read-write profile needs --allow-writes and takes none of the read-only flags", () => {
  const scope = ["--spec", "v0.2", "--profile", "read-write", "--scope", "http://127.0.0.1:1/"];
  assert.equal(parseV02Arguments(scope), null);
  assert.ok(parseV02Arguments([...scope, "--allow-writes"]));
  assert.equal(parseV02Arguments([...scope, "--allow-writes", "--allow-refusal-probes"]), null);
  assert.equal(parseV02Arguments([...scope, "--allow-writes", "--max-bytes", "10"]), null);
  const readOnly = ["--spec", "v0.2", "--profile", "read-only", "--scope", "http://127.0.0.1:1/"];
  assert.equal(parseV02Arguments([...readOnly, "--allow-writes"]), null);
  assert.equal(parseV02Arguments([...readOnly, "--subject", "subject.json"]), null);
});

test("the CLI takes the token from the environment and keeps it out of its output", async () => {
  const fixture = await serveReadWriteFixture();
  const token = fixture.authorization.replace(/^Bearer /, "");
  try {
    const cli = fileURLToPath(new URL("./current-provider-kit.mjs", import.meta.url));
    const result = await new Promise((resolve) =>
      execFile(
        process.execPath,
        [
          cli,
          ...["--spec", "v0.2", "--profile", "read-write", "--scope", fixture.scope],
          ...["--allow-writes", "--token-env", "READ_WRITE_KIT_TOKEN"],
        ],
        { env: { ...process.env, READ_WRITE_KIT_TOKEN: token }, maxBuffer: 64 * 1024 * 1024 },
        (error, stdout, stderr) => resolve({ code: error ? error.code : 0, stdout, stderr }),
      ),
    );
    assert.equal(result.code, 0, result.stdout.slice(-2000));
    const report = JSON.parse(result.stdout);
    assert.equal(report.kit, "bdp-v0.2-read-write");
    assert.equal(report.state, "pass");
    assert.ok(!result.stdout.includes(token) && !result.stderr.includes(token));
  } finally {
    await fixture.cleanup();
  }
});
