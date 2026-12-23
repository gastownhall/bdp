// Executable stored-state examples. These are independent of provider storage.
const assert = require("node:assert/strict");

module.exports = (schema) => {
  const versioned = {
    storageClasses: ["durable"],
    revisionModel: "versioned",
    idModel: "permanent",
    provenance: true,
  };
  const unversioned = { ...versioned, revisionModel: "unversioned" };
  const optedOut = { ...unversioned, provenance: false };
  const supports = (scope) =>
    schema("ScopeCapabilities")(scope) && (scope.revisionModel !== "versioned" || scope.provenance);
  for (const scope of [versioned, unversioned, optedOut]) assert.ok(supports(scope));
  for (const provenance of [false, undefined, "true"])
    assert.ok(!supports({ ...versioned, provenance }));
  assert.ok(!supports({ ...unversioned, provenance: undefined }));

  const alice = { id: "urn:example:alice", basis: "channel-authenticated" };
  const bob = { id: "urn:example:bob", basis: "channel-authenticated" };
  const assertion = { id: alice.id, displayName: "A", roles: ["reviewer"] };
  const supplied = {
    principals: [assertion],
    message: "review",
    metadata: { count: 0, flag: false },
  };
  const t1 = "2026-09-01T12:00:00Z";
  const t2 = "2026-09-01T13:00:00Z";
  const t3 = "2026-09-01T14:00:00Z";

  function commit(scope, request, actor, committedAt, inception, previous) {
    assert.ok(schema("Request")(request));
    if (!scope.provenance) {
      assert.ok(!request.provenance, "unsupported provenance");
      return undefined;
    }
    const { principals = [], ...other } = request.provenance ?? {};
    const evidence = principals.map((p) => ({ ...p, basis: "writer-supplied" }));
    if (actor) evidence.push(actor);
    const write = { principals: evidence, committedAt, ...other };
    const state = { ...write, inception, creation: previous ? previous.creation : write };
    assert.ok(schema("Provenance")(state));
    return state;
  }
  function project(state) {
    const ids = new Set(state?.creation?.principals.map((person) => person.id));
    return {
      ...(ids.size === 1 ? { createdBy: [...ids][0] } : {}),
      ...(state ? { updatedAt: state.committedAt } : {}),
    };
  }
  const empty = { arguments: {} };
  const request = { ...empty, provenance: supplied };
  assert.ok(!schema("CallerProvenance")({ principals: [alice] }));
  assert.throws(() => commit(optedOut, request, alice, t1, "create"), /unsupported/);
  assert.deepEqual(project(commit(optedOut, empty, alice, t1, "create")), {});

  for (const scope of [versioned, unversioned]) {
    for (const extra of [{}, { idempotencyKey: "create-one" }]) {
      const first = commit(scope, { ...request, ...extra }, alice, t1, "create");
      assert.deepEqual(first.principals, [{ ...assertion, basis: "writer-supplied" }, alice]);
      assert.equal(first.message, supplied.message);
      assert.deepEqual(first.metadata, supplied.metadata);
      const next = commit(scope, empty, bob, t2, "create", first);
      assert.deepEqual(next.principals, [bob]);
      assert.deepEqual(next.creation, first.creation);
      assert.deepEqual(project(next), { createdBy: alice.id, updatedAt: t2 });
      assert.deepEqual(project(first), { createdBy: alice.id, updatedAt: t1 });
      const restored = commit(scope, empty, bob, t3, "import", next);
      assert.deepEqual(project(restored), { createdBy: alice.id, updatedAt: t3 });
      assert.deepEqual(project(commit(scope, empty, bob, t3, "import", {})), { updatedAt: t3 });
      assert.deepEqual(project(commit(scope, empty, bob, t3, "revive")), {
        createdBy: bob.id,
        updatedAt: t3,
      });
    }
    for (const principals of [[], [alice, bob], [bob, alice]]) {
      const creation = { principals, committedAt: t1 };
      const edited = commit(scope, empty, bob, t2, "create", { creation });
      assert.deepEqual(project(edited), { updatedAt: t2 });
    }
  }
};
