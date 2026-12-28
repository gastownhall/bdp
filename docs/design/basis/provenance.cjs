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
    for (const person of evidence) {
      if (Object.hasOwn(person, "id")) assert.ok(URL.canParse(person.id), "invalid ID");
      assert.ok(person.id || person.displayName, "missing identity");
      if (person.basis === "channel-authenticated") assert.ok(person.id, "authenticated ID");
    }
    const write = { principals: evidence, committedAt, ...other };
    const state = { ...write, inception, creation: previous ? previous.creation : write };
    assert.ok(schema("Provenance")(state));
    return state;
  }
  function project(state) {
    const ids = new Set(state?.creation?.principals.map((person) => person.id));
    return {
      ...(ids.size === 1 && !ids.has(undefined) ? { createdBy: [...ids][0] } : {}),
      ...(state ? { updatedAt: state.committedAt } : {}),
    };
  }
  const empty = { arguments: {} };
  const request = { ...empty, provenance: supplied };

  const byName = (displayName) => ({
    arguments: {},
    provenance: { principals: [{ displayName }] },
  });
  const named = commit(versioned, byName("Alex"), undefined, t1, "create");
  const updated = commit(versioned, byName("Sam"), alice, t2, "create", named);
  assert.deepEqual(updated.creation.principals, [
    { displayName: "Alex", basis: "writer-supplied" },
  ]);
  assert.deepEqual(updated.principals, [{ displayName: "Sam", basis: "writer-supplied" }, alice]);
  assert.deepEqual(project(updated), { updatedAt: t2 });
  for (const person of [{}, { roles: ["author"] }, { displayName: "" }])
    assert.throws(
      () =>
        commit(
          versioned,
          { arguments: {}, provenance: { principals: [person] } },
          alice,
          t1,
          "create",
        ),
      /missing identity/,
    );
  const unauthenticated = { displayName: "Alex", basis: "channel-authenticated" };
  assert.throws(() => commit(versioned, empty, unauthenticated, t1, "create"), /authenticated ID/);

  // Read a prior pin after a later edit. The test checks retained
  // evidence, including a caller identity different from the channel.
  for (const withKey of [false, true]) {
    const claim = { id: "urn:example:editor", roles: ["author"] };
    const input = {
      arguments: {},
      provenance: { principals: [claim], message: "import", metadata: { flag: false, count: 0 } },
      ...(withKey ? { idempotencyKey: "once" } : {}),
    };
    const proof = {
      principals: [
        { id: "urn:example:editor", roles: ["author"], basis: "writer-supplied" },
        { id: "urn:example:alice", basis: "channel-authenticated" },
      ],
      message: "import",
      metadata: { flag: false, count: 0 },
      committedAt: t1,
    };
    const first = commit(versioned, input, alice, t1, "create");
    const log = new Map([["r1", structuredClone(first)]]);
    log.set("r2", structuredClone(commit(versioned, empty, bob, t2, "create", first)));
    assert.deepEqual(log.get("r2"), {
      principals: [{ id: "urn:example:bob", basis: "channel-authenticated" }],
      committedAt: t2,
      inception: "create",
      creation: proof,
    });
    assert.deepEqual(log.get("r1"), { ...proof, inception: "create", creation: proof });
    assert.deepEqual(project(log.get("r1")), { updatedAt: t1 });
    assert.equal(log.size, 2);
  }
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

  // A versioned upsert through a tombstone starts a new period at the same ID.
  const t4 = "2026-09-01T15:00:00Z";
  const created = commit(versioned, empty, alice, t1, "create");
  const retired = {
    ...commit(versioned, empty, alice, t2, "create", created),
    previousRevision: "r1",
  };
  const revived = { ...commit(versioned, empty, bob, t3, "revive"), previousRevision: "r2" };
  const edited = {
    ...commit(versioned, empty, alice, t4, "revive", revived),
    previousRevision: "r3",
  };
  const change = (ordinal, at, fields) => ({
    epoch: "e1",
    ordinal,
    at,
    transaction: `T${ordinal}`,
    lastInTransaction: true,
    subject: { id: "A", rev: `r${ordinal}` },
    ...fields,
  });
  const image = (rev, body, provenance) => ({
    id: { id: "A", rev },
    type: "task",
    createdAt: t1,
    body,
    provenance,
  });
  const first = image("r1", { old: true }, created);
  const fresh = image("r3", { title: "new" }, revived);
  const final = image("r4", { title: "edited" }, edited);
  const trace = [
    change(1, t1, { kind: "created", representation: first }),
    change(2, t2, { kind: "deleted", provenance: retired }),
    change(3, t3, { kind: "created", representation: fresh }),
    change(4, t4, { kind: "updated", content: { kind: "full", representation: final } }),
  ];
  for (const item of trace) assert.ok(schema("ChangeEvent")(item), JSON.stringify(item));
  function checkRevival(event) {
    assert.equal(event.kind, "created");
    assert.deepEqual(event.subject, fresh.id);
    assert.deepEqual(event.representation, fresh);
    assert.equal(event.representation.provenance.previousRevision, trace[1].subject.rev);
    assert.deepEqual(project(event.representation.provenance), {
      createdBy: bob.id,
      updatedAt: t3,
    });
  }
  checkRevival(trace[2]);
  assert.equal(edited.inception, "revive");
  assert.deepEqual(edited.creation, revived.creation);
  assert.throws(() => checkRevival(trace[3]));
  for (const representation of [
    { ...fresh, body: { ...first.body, ...fresh.body } },
    { ...fresh, provenance: { ...revived, previousRevision: "r1" } },
    { ...fresh, provenance: { ...revived, inception: "create" } },
  ])
    assert.throws(() => checkRevival({ ...trace[2], representation }));
  const reusable = { ...unversioned, idModel: "reusable" };
  assert.ok(supports(reusable));
  const allocated = commit(reusable, empty, bob, t3, "create");
  assert.equal(allocated.inception, "create");
  assert.ok(!("previousRevision" in allocated));
};
