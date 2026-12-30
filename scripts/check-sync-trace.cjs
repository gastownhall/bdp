// Offline contract exercise for specs/guidance/sync-endpoints.md.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const Ajv = require("ajv/dist/2020.js");
const [, , schema, trace] = process.argv;
const read = (name) => readFileSync(name, "utf8");
const ajv = new Ajv({ strict: false, validateFormats: false });
const definitions = JSON.parse(read(schema)).$defs;
ajv.addSchema({ $defs: definitions }, "urn:bdp:sync");
const validate = (name, value) => {
  const check = ajv.getSchema(`urn:bdp:sync#/$defs/${name}`);
  assert.ok(check(value), `${name}: ${ajv.errorsText(check.errors)}`);
};
const update = JSON.parse(
  read("specs/guidance/sync-endpoints.md").split("```json\n")[1].split("\n```")[0],
);
validate("Request", update);
validate("Args_update", update.arguments);
function refusal(response, status, code, phase) {
  assert.equal(response.status, status);
  const body = response.body;
  const dispatched = Object.hasOwn(body, "outcome");
  if (phase) assert.equal(dispatched, phase === "fault");
  if (dispatched) {
    validate("Reply", body);
    assert.equal(body.outcome.kind, "fault");
  } else assert.ok(!Object.hasOwn(body, "callId"));
  const problem = dispatched ? body.outcome.problem : body;
  validate("Problem", problem);
  assert.equal(problem.status, status);
  assert.equal(problem.retry, status === 412 ? "after-state-change" : "never");
  assert.equal(problem.code, code);
  assert.equal(problem.type, `tag:bdp.dev,2026:problem/${code}`);
}
function success(response, verb) {
  assert.equal(response.status, 200);
  validate("Reply", response.body);
  assert.equal(response.body.outcome.kind, "success");
  const rep = response.body.outcome.value;
  validate(`Success_${verb}`, rep);
  return rep;
}
function check(t) {
  validate("ServiceDescriptor", t.discovery);
  assert.equal(t.discovery.scope, t.expectedScope);
  assert.ok(new URL(t.expectedScope).protocol);
  validate("Request", t.create);
  validate("Args_create", t.create.arguments);
  for (const request of [t.matchRequest, t.raceRequest]) {
    validate("Request", request);
    validate("Args_update", request.arguments);
    const target = request.arguments.target;
    assert.ok(target.id);
    assert.deepEqual(request.arguments, { ...update.arguments, target: { id: target.id } });
  }
  assert.deepEqual(t.matchRequest.arguments, t.raceRequest.arguments);
  assert.equal(
    new Set([t.matchRequest, t.raceRequest, t.create].map((r) => r.idempotencyKey)).size,
    3,
  );
  const unsupported = t.match.status === 501;
  if (unsupported) {
    refusal(t.match, 501, "capability-not-supported");
    refusal(t.race, 501, "capability-not-supported");
    assert.equal(t.afterMatch, "Draft");
  } else {
    const rep = success(t.match, "update");
    assert.equal(rep.id.id, t.matchRequest.arguments.target.id);
    assert.equal(rep.body.title, "Ready");
    assert.equal(t.afterMatch, "Ready");
    refusal(t.race, 412, "precondition-failed", "fault");
  }
  assert.equal(t.afterRace, "Concurrent");
  assert.equal(t.createdCount, 1);
  const first = success(t.first, "create");
  assert.equal(first.body.title, t.create.arguments.body.title);
  assert.deepEqual(t.retryRequest, t.create);
  const unknown = t.retry.status === 503;
  if (unknown) {
    const code = t.retry.body.code;
    assert.ok(["outcome-unknown", "committed-result-unavailable"].includes(code));
    refusal(t.retry, 503, code, "bare");
  } else assert.deepEqual(t.retry, t.first);
  return {
    guard: unsupported ? "unsupported" : "matched and rejected stale value",
    create: unknown ? "unknown" : "replayed",
  };
}
function reply(id, title) {
  return {
    status: 200,
    body: {
      callId: `c${id}`,
      cause: "sync",
      outcome: { kind: "success", value: { id: { id }, type: "github/issue", body: { title } } },
    },
  };
}
function error(status, code) {
  return {
    status,
    body: {
      type: `tag:bdp.dev,2026:problem/${code}`,
      title: code,
      status,
      code,
      retry: status === 412 ? "after-state-change" : "never",
    },
  };
}
const expectedScope = "urn:uuid:67c6ab74-805d-46fc-9bbe-1b94de927765";
const first = reply("43", "New");
const create = {
  arguments: { type: "github/issue", body: { title: "New" } },
  idempotencyKey: "sync-create-1",
};
const example = {
  expectedScope,
  discovery: {
    version: "0.2.3-rc.8.1.2",
    scope: expectedScope,
  },
  matchRequest: update,
  raceRequest: { ...update, idempotencyKey: "sync-race-1" },
  match: reply("42", "Ready"),
  afterMatch: "Ready",
  race: {
    status: 412,
    body: {
      callId: "race",
      cause: "sync",
      outcome: { kind: "fault", problem: error(412, "precondition-failed").body },
    },
  },
  afterRace: "Concurrent",
  create,
  first,
  retryRequest: structuredClone(create),
  retry: structuredClone(first),
  createdCount: 1,
};
if (trace === "--example") console.log(JSON.stringify(example, null, 2));
else if (trace) console.log(check(JSON.parse(read(trace))));
else {
  check(example);
  const unsupported = error(501, "capability-not-supported");
  check({
    ...example,
    match: unsupported,
    race: unsupported,
    afterMatch: "Draft",
    retry: error(503, "outcome-unknown"),
  });
  check({ ...example, retry: error(503, "committed-result-unavailable") });
  for (const delta of [
    {
      discovery: {
        ...example.discovery,
        links: { serviceMeta: "https://example.org/sys/capabilities" },
      },
    },
    { retry: error(503, "temporarily-unavailable") },
    { createdCount: 2 },
    {
      raceRequest: { ...update, arguments: { target: { id: "42" }, body: update.arguments.body } },
    },
    { afterRace: "Ready" },
    { expectedScope: "urn:wrong" },
    { race: error(412, "precondition-failed") },
    { retry: reply("43", "Later") },
    { retryRequest: { ...create, idempotencyKey: "fresh" } },
  ]) {
    assert.throws(() => check({ ...example, ...delta }), assert.AssertionError);
  }
  console.log("Synthetic traces only: replay, refusal and nine negative controls passed");
}
