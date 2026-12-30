// Core write decision examples. Each fixture has one permanent ID.
const assert = require("node:assert/strict");

module.exports = (schema, callables) => {
  const operation = (name) => callables.find((op) => op.path === `core/${name}`);
  assert.ok(!operation("create").parameters.some((p) => p.name === "revive"));
  registration(operation("delete"));
  lifecycle(schema);
  transitions();
};

// Compare already resolved parameters. Delete's effective Call defaults
// come from [write-delete], independently of the CLI preview default.
function registration(remove) {
  const signature = remove.parameters.map(({ name, type, required }) => {
    const p = { name, type, required };
    if (name === "cascade" || name === "dryRun") p.default = false;
    return p;
  });
  let installed;
  function install(candidate) {
    assert.deepEqual(candidate, signature, "incompatible registration");
    installed = structuredClone(candidate);
  }
  for (const existing of [false, true]) {
    if (existing) install(signature);
    for (const change of ["flip", "omit"]) {
      const candidate = structuredClone(signature);
      const cascade = candidate.find((p) => p.name === "cascade");
      if (change === "flip") cascade.default = true;
      else delete cascade.default;
      assert.throws(() => install(candidate), /incompatible registration/);
      assert.deepEqual(installed, existing ? signature : undefined);
    }
  }
}

function lifecycle(schema) {
  const target = { id: "work/42" };
  const requestedId = { kind: "exact", value: target.id };
  const type = "Card";
  const authority = "urn:example:work";
  const fresh = { title: "new" };
  const merge = { kind: "merge", value: fresh };
  const create = { type, authority, body: fresh, requestedId };
  const update = { target, body: merge };
  const untyped = { ...update, upsert: true };
  const upsert = { ...untyped, type };
  const initial = { principals: [], committedAt: "2026-09-01T12:00:00Z" };
  const latest = { principals: [], committedAt: "2026-09-01T14:00:00Z" };
  const live = {
    id: { ...target, rev: "r1" },
    type,
    authority,
    createdAt: initial.committedAt,
    body: { title: "old", keep: false },
    provenance: { ...initial, inception: "create", creation: initial },
  };
  // Revival must ignore the former binding, even for a same-named type.
  const old = { ...live, authority: "urn:example:earlier" };
  const retired = {
    ...old,
    id: { ...target, rev: "r2" },
    body: null,
    retired: true,
    provenance: { ...live.provenance, committedAt: "2026-09-01T13:00:00Z", previousRevision: "r1" },
  };
  const histories = [[], [live], [old, retired]];
  const conflict = [409, "identity-taken"];
  const missing = [404, "resource-not-found"];
  const erased = [410, "resource-retired"];
  const invalid = [400, "invalid-parameter"];

  // Only Core can pass the current tombstone to the registered creator.
  // The public argument list has no way to authorize identity reuse.
  function execute(rows, verb, args, trace, allowed) {
    function fault(status, code, bare = false) {
      const problem = {
        type: `tag:bdp.dev,2026:problem/${code}`,
        title: code,
        status,
        code,
        retry: status === 400 ? "never" : "after-state-change",
      };
      return bare ? problem : reply({ kind: "fault", problem });
    }
    const reply = (outcome) => ({ callId: "c1", cause: "example", outcome });
    if (Object.hasOwn(args, "revive")) return fault(400, "invalid-parameter", true);
    if (!allowed) return fault(404, "resource-not-found", true); // Concealed by local policy.
    const head = rows.at(-1);
    const id = { ...target, rev: `r${rows.length + 1}` };
    function commit(body, inception, creation, resolved) {
      const provenance = { ...latest, inception, creation };
      if (head) provenance.previousRevision = head.id.rev;
      const row = {
        id,
        type: resolved.type,
        authority: resolved.authority,
        createdAt: head?.createdAt ?? latest.committedAt,
        provenance,
        body,
      };
      if (body === null) row.retired = true;
      rows.push(row);
      return reply({
        kind: "success",
        value: row.retired ? { affected: [id], cascadeRequired: false, dryRun: false } : row,
      });
    }
    function registeredCreate(input, tombstone) {
      if (head && (!head.retired || tombstone !== head)) return fault(409, "identity-taken");
      trace.push(["registered.create", input, tombstone?.id.rev]);
      return commit(input.body, tombstone ? "revive" : "create", latest, input);
    }
    if (verb === "create" || verb === "registered.create") return registeredCreate(args);
    if ((!head || head.retired) && !args.upsert)
      return head ? fault(410, "resource-retired") : fault(404, "resource-not-found");
    if (args.ifRevision !== undefined && !head) return fault(404, "resource-not-found");
    if (args.ifRevision !== undefined && args.ifRevision !== head.id.rev)
      return fault(412, "revision-mismatch");
    if (!head || head.retired) {
      if (!args.type) return fault(400, "invalid-parameter");
      return registeredCreate(
        { type: args.type, authority, body: args.body.value, requestedId },
        head,
      );
    }
    if (args.ifAbsent) return fault(412, "precondition-failed");
    trace.push([`registered.${verb}`, args]);
    return commit(
      verb === "delete" ? null : { ...head.body, ...args.body.value },
      head.provenance.inception,
      head.provenance.creation,
      head,
    );
  }

  function check(index, verb, args, expected, allowed = true, bare = false) {
    const rows = structuredClone(histories[index]);
    const before = structuredClone(rows);
    const trace = [];
    const result = execute(rows, verb, structuredClone(args), trace, allowed);
    assert.ok(schema(bare ? "Problem" : "Reply")(result));
    if (Array.isArray(expected)) {
      const problem = bare ? result : result.outcome.problem;
      if (!bare) assert.equal(result.outcome.kind, "fault");
      assert.deepEqual([problem.status, problem.code], expected);
      assert.deepEqual([rows, trace], [before, []]);
      return;
    }
    const id = { ...target, rev: ["r1", "r2", "r3"][index] };
    const row = {
      id,
      type,
      authority,
      body:
        expected === "retire" ? null : expected === "edit" ? { title: "new", keep: false } : fresh,
      createdAt: index === 0 ? latest.committedAt : initial.committedAt,
      provenance: {
        ...latest,
        inception: expected === "revive" ? "revive" : "create",
        creation: index === 1 ? initial : latest,
      },
    };
    if (index) row.provenance.previousRevision = index === 1 ? "r1" : "r2";
    if (expected === "retire") row.retired = true;
    assert.ok(schema("Resource")(row));
    assert.deepEqual(rows, [...before, row]);
    assert.deepEqual(
      trace,
      index === 1
        ? [[`registered.${verb}`, args]]
        : [["registered.create", create, index === 2 ? "r2" : undefined]],
    );
    const value =
      expected === "retire" ? { affected: [id], cascadeRequired: false, dryRun: false } : row;
    assert.deepEqual(result.outcome, { kind: "success", value });
  }

  for (const [verb, args, ...outcomes] of [
    ["create", create, "create", conflict, conflict],
    ["update", update, missing, "edit", erased],
    ["update", upsert, "create", "edit", "revive"],
    ["delete", { target }, missing, "retire", erased],
    ["update", untyped, invalid, "edit", invalid],
  ]) {
    for (const [index, expected] of outcomes.entries()) check(index, verb, args, expected);
  }
  check(2, "registered.create", create, conflict);
  check(2, "registered.create", { ...create, revive: true }, invalid, true, true);
  check(2, "update", upsert, missing, false, true);
  check(0, "update", { ...upsert, ifRevision: "r1" }, missing);
  check(1, "update", { ...upsert, ifRevision: "r2" }, [412, "revision-mismatch"]);
  check(2, "update", { ...upsert, ifRevision: "r1" }, [412, "revision-mismatch"]);
  check(2, "update", { ...upsert, ifRevision: "r2" }, "revive");
  check(1, "update", { ...upsert, ifAbsent: true }, [412, "precondition-failed"]);
}

// One optional property on four closed records. The stored value can be
// caller data on Draft or a protected assertion on a reviewed document.
function transitions() {
  const access = { Draft: "writable", Reviewed: "readonly", Signed: "readonly", Plain: "absent" };
  function retype(
    state,
    type,
    { remove = false, retained = true, registered = false, authorized = true, manage = false } = {},
  ) {
    if (!authorized) throw Error("transition denied");
    const old = state.at(-1);
    const from = retained ? access[old.type] : undefined;
    if (!from) throw Error("missing source schema");
    const body = structuredClone(old.body);
    const to = access[type];
    if (remove) {
      if (from !== "writable") throw Error("protected removal");
      delete body.approved;
    }
    if (registered) {
      if (!manage) throw Error("management denied");
      // The trusted initializer finds no approval on file.
      if (to === "readonly") body.approved = false;
      else delete body.approved;
    } else if (Object.hasOwn(body, "approved") && from !== to) {
      throw Error("incompatible access");
    }
    state.push({ type, body, rev: "r2" });
  }
  function check(source, target, policy, expected) {
    // Source binding is inactive in every case. Only its schema may survive.
    const original = { type: source, body: { approved: true }, rev: "r1" };
    const rows = [structuredClone(original)];
    const run = () => retype(rows, target, policy);
    if (expected instanceof RegExp) {
      assert.throws(run, expected);
      assert.deepEqual(rows, [original]);
    } else {
      run();
      assert.deepEqual(rows, [original, { type: target, body: expected, rev: "r2" }]);
    }
  }
  const trusted = { registered: true, manage: true };
  check("Draft", "Reviewed", {}, /incompatible/);
  check("Draft", "Reviewed", { registered: true }, /management denied/);
  check("Draft", "Reviewed", { ...trusted, authorized: false }, /transition denied/);
  check("Draft", "Reviewed", trusted, { approved: false });
  check("Reviewed", "Draft", {}, /incompatible/);
  check("Reviewed", "Plain", {}, /incompatible/);
  check("Reviewed", "Plain", { remove: true }, /protected removal/);
  check("Reviewed", "Plain", trusted, {});
  check("Draft", "Plain", {}, /incompatible/);
  check("Draft", "Plain", { remove: true }, {});
  check("Reviewed", "Signed", { authorized: false }, /transition denied/);
  check("Reviewed", "Signed", {}, { approved: true });
  check("Reviewed", "Signed", { retained: false }, /missing source schema/);
}
