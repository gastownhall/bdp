// Lower the experimental module independently of the published Issue catalog.
// With a second path, verify a redacted set of GitHub Issue sync successes.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { mkdtempSync, readFileSync, rmSync } = require("node:fs");
const { join } = require("node:path");
const { tmpdir } = require("node:os");
const Ajv = require("ajv/dist/2020.js");

const [wire, capture, authority, version, transcript] = process.argv.slice(2);
const read = (path) => JSON.parse(readFileSync(path, "utf8"));
const source = "specs/src/packages/issue/modules/sync.lumen.md";
function lower() {
  const dir = mkdtempSync(join(tmpdir(), "issue-sync-"));
  const input = join(dir, "issue.lumen");
  const output = join(dir, "out.json");
  const run = (tool, ...args) => execFileSync("python3", ["-B", `scripts/${tool}.py`, ...args]);
  try {
    run("lumen-md-extract", "--attrs", "--markers", source, input);
    run("lumen-to-jsonschema", input, output);
    const defs = read(output).$defs;
    run("lumen-to-callables", input, output);
    return [defs, read(output).callables];
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
const [defs, ops] = lower();
const names = ["fetchIssue", "fetchIssues", "createIssue", "updateIssue"];
assert.deepEqual(
  ops.map((op) => op.path),
  names.map((n) => `issue/sync/${n}`),
);
const schema = (t) =>
  t.startsWith("[")
    ? { type: "array", items: schema(t.slice(1, -1)) }
    : t === "string"
      ? { type: t }
      : { $ref: `#/$defs/${t}` };
for (const op of ops) {
  const ps = op.parameters;
  defs[`Args_${op.operation}`] = {
    type: "object",
    properties: Object.fromEntries(ps.map((p) => [p.name, schema(p.type)])),
    required: ps.filter((p) => p.required).map((p) => p.name),
    additionalProperties: false,
  };
  defs[`Result_${op.operation}`] = schema(op.returns);
}
const ajv = new Ajv({ strict: false, validateFormats: false });
const root = "urn:bdp:issue-sync";
ajv.addSchema({ $defs: { ...read(wire).$defs, ...defs } }, root);
const check = (name, value) => {
  const valid = ajv.getSchema(`${root}#/$defs/${name}`);
  assert.ok(valid(value), `${name} ${ajv.errorsText(valid.errors)}`);
};
function utcSecond(value) {
  assert.equal(typeof value, "string");
  assert.ok(!value.startsWith("0000") && value.length === 20);
  const time = Date.parse(value);
  assert.ok(Number.isFinite(time));
  assert.equal(new Date(time).toISOString(), value.slice(0, -1) + ".000Z");
  assert.ok(value.endsWith("Z"));
}
function inventory(rows, since) {
  check("Result_fetchIssues", rows);
  assert.equal(new Set(rows.map((r) => r.ref.id)).size, rows.length);
  for (const item of rows) {
    utcSecond(item.updatedAt);
    if (since !== undefined) assert.ok(item.updatedAt >= since);
  }
}
function args(name, a) {
  check(`Args_${name}`, a);
  if ("since" in a) utcSecond(a.since);
  const edges = [
    ...(a.dependencies ?? []),
    ...(a.addDependencies ?? []),
    ...(a.removeDependencies ?? []),
  ];
  if (name === "updateIssue") assert.ok(a.fields || edges.length);
  const seen = new Set();
  for (const { kind, direction, peer } of edges) {
    assert.notEqual(peer.id, a.target?.id);
    if (kind === "Related") assert.equal(direction, "outgoing");
    const key = JSON.stringify([kind, direction, peer.id]);
    assert.ok(!seen.has(key));
    seen.add(key);
  }
}
const target = { id: "5" };
const edge = { kind: "Blocks", direction: "outgoing", peer: { id: "6" } };
const fields = { title: "A", description: null, status: "open", blocked: false };
const row = { ref: target, fields, dependencies: [edge] };
for (const [i, arguments_] of [
  { target },
  {},
  { fields },
  { target, fields: { blocked: false }, removeDependencies: [edge] },
].entries()) {
  args(names[i], arguments_);
  check(`Result_${names[i]}`, i === 1 ? [row] : row);
}
for (const status of ["open", "in_progress", "deferred", "closed"]) {
  for (const blocked of [true, false]) check("SyncFields", { ...fields, status, blocked });
}
function githubLimits(name) {
  const create = name === "createIssue";
  return {
    fields: ["title", "description", "status", "blocked", "assignee", "labels"],
    statuses: create ? ["open"] : ["open", "closed"],
    dependencyKinds: create ? [] : ["Blocks", "ParentChild"],
    maxDependencyEdits: create ? 0 : 1,
    mixedEdits: false,
    ifRevision: false,
  };
}
function supported(name, a) {
  args(name, a);
  const limits = githubLimits(name);
  for (const key of Object.keys(a.fields ?? {})) assert.ok(limits.fields.includes(key));
  if (a.fields?.status) assert.ok(limits.statuses.includes(a.fields.status));
  for (const label of a.fields?.labels ?? [])
    assert.notEqual(label.toLowerCase(), "status::blocked");
  assert.equal(a.ifRevision, undefined);
  const edges = [
    ...(a.dependencies ?? []),
    ...(a.addDependencies ?? []),
    ...(a.removeDependencies ?? []),
  ];
  assert.ok(edges.length <= limits.maxDependencyEdits);
  assert.ok(!edges.length || !a.fields);
  for (const e of edges) assert.ok(limits.dependencyKinds.includes(e.kind));
}
for (const name of names) check("SyncLimits", githubLimits(name));
supported("updateIssue", { target, fields: { blocked: false } });
supported("updateIssue", { target, addDependencies: [edge] });
supported("updateIssue", { target, removeDependencies: [edge] });
const since = "2024-02-29T19:00:00Z";
const observed = { ...row, updatedAt: since };
args("fetchIssues", { since });
inventory([], since);
inventory([observed, { ...observed, ref: { id: "7" } }], since);
inventory([{ ...observed, fields: { ...fields, title: "Same second edit" } }], since);
check("SyncLimits", { since: false });
const negatives = [
  ...[
    null,
    "2025-02-29T00:00:00Z",
    "2024-01-01T24:00:00Z",
    "0000-01-01T00:00:00Z",
    "2024-02-29T19:00:00.1Z",
    "2024-02-29T19:00:00+00:00",
  ].map((bad) => () => args("fetchIssues", { since: bad })),
  () => args("fetchIssue", { target, since }),
  () => args("createIssue", { fields: { ...fields, updatedAt: since } }),
  () => inventory([observed, observed], since),
  () => inventory([row], since),
  () => inventory([observed], "2024-02-29T19:00:01Z"),
  () => check("SyncLimits", { since: "false" }),
  () => supported("updateIssue", { target, fields: { priority: 2 } }),
  () => supported("updateIssue", { target, fields: { blocked: true }, addDependencies: [edge] }),
  () => supported("updateIssue", { target, fields: { labels: ["STATUS::BLOCKED"] } }),
  () => supported("createIssue", { fields: { title: "x", status: "closed" } }),
  () => supported("createIssue", { fields: { title: "x" }, dependencies: [edge] }),
  () => supported("updateIssue", { target, fields: { title: "x" }, ifRevision: "r1" }),
  () => supported("updateIssue", { target, addDependencies: [{ ...edge, kind: "Related" }] }),
  () => args("fetchIssues", { scope: null }),
  () => args("fetchIssue", { target: { ...target, rev: "old" } }),
  () => args("createIssue", { fields: { description: "no title" } }),
  () => args("updateIssue", { target }),
  ...[
    {},
    { blocked: null },
    { title: null },
    { status: "blocked" },
    { priority: 5 },
    { issueType: "gate" },
    { labels: ["x", "x"] },
  ].map((delta) => () => args("updateIssue", { target, fields: delta })),
  () => args("updateIssue", { target, addDependencies: [edge], removeDependencies: [edge] }),
  () => args("updateIssue", { target, addDependencies: [{ ...edge, peer: target }] }),
  () => check("SyncIssue", { ...row, dependencies: [edge, edge] }),
  () => check("SyncIssue", { ...row, fields: { title: "A", status: "open" } }),
  () => check("SyncLimits", { maxDependencyEdits: -1 }),
];
for (const test of negatives) assert.throws(test, assert.AssertionError);
console.log("Issue sync: four signatures and", negatives.length, "negative controls passed");

function bindingMatches(body, name, expected) {
  return body.memberName === `sync/${name}` && body.packageAuthority === expected;
}

function checkRetry(op, body, request) {
  if (!op.safe) {
    assert.equal(body.idempotency, true);
    assert.ok(request.idempotencyKey);
  }
  if (request.idempotencyKey !== undefined) assert.equal(body.idempotency, true);
}

const fixture = { memberName: "sync/fetchIssue", packageAuthority: "urn:example:issue:1" };
assert.ok(bindingMatches(fixture, "fetchIssue", "urn:example:issue:1"));
assert.ok(!bindingMatches(fixture, "fetchIssues", "urn:example:issue:1"));
assert.ok(!bindingMatches(fixture, "fetchIssue", "urn:example:issue:2"));
assert.ok(
  !bindingMatches(
    { ...fixture, packageAuthority: { id: fixture.packageAuthority } },
    "fetchIssue",
    fixture.packageAuthority,
  ),
);
for (const op of ops) {
  assert.equal(op.safe, ["fetchIssue", "fetchIssues"].includes(op.operation));
  const keyed = { idempotencyKey: "original" };
  checkRetry(op, { idempotency: true }, keyed);
  for (const body of [{}, { idempotency: false }]) {
    assert.throws(() => checkRetry(op, body, keyed), assert.AssertionError);
    if (op.safe) checkRetry(op, body, {});
    else assert.throws(() => checkRetry(op, body, {}), assert.AssertionError);
  }
  if (!op.safe)
    assert.throws(() => checkRetry(op, { idempotency: true }, {}), assert.AssertionError);
}

// This RC8.1.2 capture predates native reflection. Keep its Operation
// validator pinned independently of the current Request and Reply checks.
const fixtureRoot = "urn:bdp:issue-sync:rc812";
if (authority === "urn:bdp:issue-sync:fixture:5f099ada") {
  const path = "conformance/v3/client/fixtures/rc812/specs/generated/combined/set1.schema.json";
  ajv.addSchema({ $defs: read(path).$defs }, fixtureRoot);
}

// Only whole installed descriptors require this link. A transient declaration can omit it.
function installed(op) {
  if (authority === "urn:bdp:issue-sync:fixture:5f099ada") {
    const valid = ajv.getSchema(`${fixtureRoot}#/$defs/model.Operation`);
    assert.ok(valid(op.body), ajv.errorsText(valid.errors));
  } else check("Operation", op.body);
  const ref = op.body.definition;
  assert.ok(ref && ref.id && !Object.hasOwn(ref, "scope"));
  assert.equal(Object.hasOwn(ref, "rev"), Object.hasOwn(op.id, "rev"));
  return ref;
}
if (capture) {
  assert.ok(
    authority && URL.canParse(authority),
    "supply the independently pinned Issue authority URI",
  );
  assert.ok(version, "supply the pinned Issue version");
  const { descriptor, operations } = read(join(capture, "discovery.json"));
  check("ServiceDescriptor", descriptor);
  const legacy = read("conformance/v3/issue-sync/legacy-discovery.json");
  assert.throws(() => check("ServiceDescriptor", legacy.descriptor), assert.AssertionError);
  for (const op of legacy.operations) assert.throws(() => installed(op), assert.AssertionError);
  assert.ok(descriptor.scope);
  const ids = new Set();
  let definition;
  for (const op of ops) {
    const name = op.operation;
    const matches = operations.filter(({ body }) => bindingMatches(body, name, authority));
    assert.equal(matches.length, 1, name);
    const { id, body } = matches[0];
    assert.ok(id.id && !ids.has(id.id));
    ids.add(id.id);
    const ref = installed(matches[0]);
    definition ??= ref;
    assert.deepEqual(ref, definition);
    assert.equal(body.limitsFor, version);
    check("SyncLimits", body.limits);
    if (name === "fetchIssues") assert.notEqual(body.limits.since, false);
    const expected = githubLimits(name);
    for (const [key, value] of Object.entries(expected)) {
      if (op.safe && ["mixedEdits", "ifRevision", "maxDependencyEdits"].includes(key)) continue;
      if (Array.isArray(value)) assert.deepEqual([...body.limits[key]].sort(), value.sort());
      else assert.equal(body.limits[key], value);
    }
    assert.equal(body.safe, op.safe);
    assert.deepEqual(
      (body.signature.parameters ?? []).map((p) => [p.name, !!p.required]),
      op.parameters.map((p) => [p.name, p.required]),
    );
    const { request, reply } = read(join(capture, `${name}.json`));
    verify(op, body, request, reply);
    console.log(
      "Validated GitHub capture",
      name,
      name === "fetchIssues" ? reply.outcome.value.length : 1,
    );
  }
  if (transcript) {
    const calls = read(transcript);
    assert.ok(Array.isArray(calls) && calls.length > 0);
    const seen = new Set();
    for (const { name, address, request, reply } of calls) {
      const op = ops.find((candidate) => candidate.operation === name);
      assert.ok(op, "unexpected member");
      const installed = operations.find(({ body }) => bindingMatches(body, name, authority));
      assert.equal(address, installed.id.id, "call used wrong installed ID");
      verify(op, installed.body, request, reply);
      seen.add(name);
    }
    assert.deepEqual(seen, new Set(names));
    console.log("Validated all successful exchanges", calls.length);
  }
}

function verify(op, body, request, reply) {
  const name = op.operation;
  check("Request", request);
  checkRetry(op, body, request);
  supported(name, request.arguments);
  check("Reply", reply);
  assert.equal(reply.outcome.kind, "success");
  const value = reply.outcome.value;
  check(`Result_${name}`, value);
  const rows = name === "fetchIssues" ? value : [value];
  assert.equal(new Set(rows.map((r) => r.ref.id)).size, rows.length);
  if (name === "fetchIssues") inventory(rows, request.arguments.since);
  for (const r of rows) {
    utcSecond(r.updatedAt);
    assert.equal(typeof r.identifier, "string");
    assert.ok(Array.isArray(r.dependencies));
    for (const d of r.dependencies) {
      assert.notEqual(d.peer.id, r.ref.id);
      assert.ok(["Blocks", "ParentChild"].includes(d.kind));
    }
    assert.match(r.identifier, /^[1-9][0-9]*$/);
    assert.equal(typeof r.fields.blocked, "boolean");
    assert.ok(["open", "closed"].includes(r.fields.status));
    assert.ok(!r.fields.labels.some((l) => l.toLowerCase() === "status::blocked"));
    if (request.arguments.target) assert.deepEqual(r.ref, request.arguments.target);
  }
}
