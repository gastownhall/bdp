// Example deletion policy: a post owns all its comments. Incarnation
// identifiers survive edits but change on reuse, even in an unversioned store.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");

module.exports = (schema) => {
  const scope = "https://example.org/blog/";
  const post = { id: "A", birth: "a1", rev: "r7" };
  const comment = { id: "B", birth: "b1", rev: "r1", repliesTo: ["A"] };
  function fixture() {
    return { rows: structuredClone([post, comment]), events: [] };
  }
  // An example equality witness only. The contract specifies no token syntax or digest.
  function witness(base, target, rows) {
    const members = rows
      .map(({ id, birth }) => [id, birth])
      .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
    return createHash("sha256")
      .update(JSON.stringify([base, target, "post-with-comments", members]))
      .digest("hex");
  }
  function remove(
    db,
    args,
    { base = scope, denied, key, limits = { ifAffected: true }, registered = true } = {},
  ) {
    assert.ok(schema("Args_delete")(args));
    assert.ok(schema("DeleteLimits")(limits));
    const supported = limits.ifAffected === true;
    if (args.ifAffected !== undefined && !supported) return 501;
    if (key !== undefined) db.reserve(key);
    // The whole evaluation takes place on this invocation's state.
    const root = db.rows.find((row) => row.id === args.target.id);
    if (!root) return 404;
    // The registered implementation follows replies. The generic path
    // does not follow this ordinary reference. Each ID is visited once.
    const affected = new Map([[root.id, root]]);
    const visits = [];
    for (const id of affected.keys()) {
      visits.push(id);
      if (id === denied) return 403;
      if (registered) {
        for (const row of db.rows)
          if (row.repliesTo?.includes(id) && !affected.has(row.id)) affected.set(row.id, row);
      }
    }
    assert.deepEqual(visits, [...affected.keys()]);
    const members = [...affected.values()];
    const survivors = db.rows.filter((row) => !affected.has(row.id));
    if (survivors.some((row) => affected.has(row.restricted))) return 409;
    if (args.ifRevision !== undefined && root.rev !== args.ifRevision) return 412;
    // This fixture supports one precondition, checking for an absent title.
    if (args.precondition) {
      assert.deepEqual(args.precondition, [{ kind: "missing", field: ["body", "title"] }]);
      if (Object.hasOwn(root, "title")) return 412;
    }
    const token = witness(base, root.id, members);
    if (args.ifAffected !== undefined && args.ifAffected !== token) return 412;
    const cascadeRequired = members.length > 1;
    const dryRun = args.dryRun ?? false;
    if (!dryRun && cascadeRequired && !args.cascade) return 409;
    const result = {
      dryRun,
      cascadeRequired,
      affected: members.map(({ id }) => (dryRun ? { id } : { id, rev: `t-${id}` })),
    };
    if (dryRun && supported) result.affectedToken = token;
    assert.ok(schema("Success_delete")(result));
    if (!dryRun) {
      db.events.push(...result.affected);
      db.rows = survivors;
    }
    return result;
  }
  const disabled = { ifAffected: false };
  const preview = { target: { id: "A" }, dryRun: true };
  const db = fixture();
  for (const denied of ["A", "B"]) {
    assert.equal(remove(db, preview, { denied }), 403);
    assert.deepEqual(db, fixture());
  }
  const result = remove(db, preview);
  const { affectedToken } = result;
  assert.equal(typeof affectedToken, "string");
  assert.ok(affectedToken.length);
  const report = { dryRun: true, cascadeRequired: true, affected: [{ id: "A" }, { id: "B" }] };
  assert.deepEqual(result, { ...report, affectedToken });
  assert.deepEqual(remove(db, preview, { limits: disabled }), report);
  assert.deepEqual(db, fixture());
  const commit = { target: { id: "A" }, cascade: true, dryRun: false, ifAffected: affectedToken };
  // Unsupported membership guards fail at binding, even when execution
  // would discover a missing target, stale revision or denied dependent.
  const inaccessible = {
    get rows() {
      throw new Error("evaluated state before guard admission");
    },
    get events() {
      throw new Error("evaluated events before guard admission");
    },
  };
  for (const guarded of [{ ...preview, ifAffected: affectedToken }, commit]) {
    for (const args of [
      guarded,
      { ...guarded, target: { id: "missing" } },
      { ...guarded, ifRevision: "stale" },
    ]) {
      assert.equal(remove(inaccessible, args, { limits: disabled }), 501);
    }
    assert.equal(remove(inaccessible, guarded, { limits: disabled, denied: "B" }), 501);
  }
  // A supplied unsupported guard cannot even consult a previously used key.
  const reserved = new Set(["used"]);
  const keyed = {
    ...fixture(),
    reserve(key) {
      assert.ok(!reserved.has(key));
      reserved.add(key);
    },
  };
  for (const args of [{ ...preview, ifAffected: affectedToken }, commit]) {
    assert.equal(remove(inaccessible, args, { limits: {} }), 501);
    for (const key of ["used", "fresh"]) {
      assert.equal(remove(keyed, args, { limits: disabled, key }), 501);
      assert.deepEqual(reserved, new Set(["used"]));
      assert.deepEqual({ rows: keyed.rows, events: keyed.events }, fixture());
    }
  }
  assert.deepEqual(remove(keyed, preview, { limits: disabled, key: "fresh" }), report);
  assert.deepEqual(reserved, new Set(["used", "fresh"]));
  assert.deepEqual({ rows: keyed.rows, events: keyed.events }, fixture());
  for (const guard of [
    { ifRevision: "old" },
    { precondition: [{ kind: "missing", field: ["body", "title"] }] },
  ]) {
    const state = fixture();
    state.rows[0].title = "present";
    const before = structuredClone(state);
    assert.equal(remove(state, { ...preview, ...guard }, { limits: disabled }), 412);
    assert.deepEqual(state, before);
  }
  assert.equal(remove(db, { ...commit, target: { id: "missing" } }), 404);
  assert.deepEqual(db, fixture());
  const late = { id: "C", birth: "c1", rev: "r1", repliesTo: ["A"] };
  const add = (state) => state.rows.push(late);
  for (const [modify, args, options, status] of [
    [add, { ifRevision: "r7" }, {}, 412],
    [(s) => s.rows.pop(), {}, {}, 412],
    [
      (s) => {
        s.rows[1].birth = "b2";
      },
      {},
      {},
      412,
    ],
    [
      (s) => {
        s.rows[0].birth = "a2";
      },
      {},
      {},
      412,
    ],
    [null, {}, { base: "https://example.org/" }, 412],
    [null, { target: { id: "B" } }, {}, 412],
    [null, { ifRevision: "r6" }, {}, 412],
    [
      (s) => {
        s.rows[0].title = "edited";
      },
      { precondition: [{ kind: "missing", field: ["body", "title"] }] },
      {},
      412,
    ],
    [null, { cascade: false }, {}, 409],
    [null, {}, { denied: "B" }, 403],
    [null, { cascade: false }, { denied: "B" }, 403],
    [null, {}, { limits: disabled }, 501],
  ]) {
    const state = fixture();
    modify?.(state);
    const before = structuredClone(state);
    assert.equal(remove(state, { ...commit, ...args }, options), status);
    assert.deepEqual(state, before);
  }
  for (const edit of ["unchanged", "content", "root edit", "reorder", "unguarded"]) {
    const state = fixture();
    const args = { ...commit };
    if (edit === "root edit") state.rows[0].rev = "r8";
    if (edit === "content") state.rows[1].rev = "r2";
    if (edit === "reorder") state.rows.reverse();
    if (edit === "unguarded") {
      add(state);
      delete args.ifAffected;
    }
    const ids = edit === "unguarded" ? ["A", "B", "C"] : ["A", "B"];
    const affected = ids.map((id) => ({ id, rev: `t-${id}` }));
    assert.deepEqual(remove(state, args), { affected, cascadeRequired: true, dryRun: false });
    assert.deepEqual(state, { rows: [], events: affected });
  }

  // Same permanent ID, new live period, same attachment. Exercise a
  // complete retirement before revival, retaining the original events.
  const revived = fixture();
  assert.deepEqual(remove(revived, { target: { id: "B" } }), {
    affected: [{ id: "B", rev: "t-B" }],
    cascadeRequired: false,
    dryRun: false,
  });
  assert.deepEqual(revived.rows, [post]);
  revived.rows.push({ ...comment, birth: "b2", rev: "r3" });
  revived.events.push({ id: "B", rev: "r3" });
  const reattached = structuredClone(revived);
  const fresh = remove(revived, preview);
  assert.deepEqual(fresh.affected, report.affected);
  assert.notEqual(fresh.affectedToken, affectedToken);
  assert.equal(remove(revived, commit), 412);
  assert.deepEqual(revived, reattached);

  // Without registration, B survives even when cascade is authorized.
  const plain = fixture();
  assert.deepEqual(remove(plain, preview, { registered: false, limits: disabled }), {
    affected: [{ id: "A" }],
    cascadeRequired: false,
    dryRun: true,
  });
  assert.deepEqual(plain, fixture());
  const single = [{ id: "A", rev: "t-A" }];
  assert.deepEqual(
    remove(plain, { ...preview, dryRun: false, cascade: true }, { registered: false }),
    {
      affected: single,
      cascadeRequired: false,
      dryRun: false,
    },
  );
  assert.deepEqual(plain, { rows: [comment], events: single });

  // Shared D is discovered twice, and its replies include a cycle back
  // to A. A managed link from D to B disappears with the entire set.
  const diamond = fixture();
  diamond.rows[0].repliesTo = ["D"];
  diamond.rows.push(late, {
    id: "D",
    birth: "d1",
    rev: "r1",
    repliesTo: ["B", "C"],
    restricted: "B",
  });
  const intact = structuredClone(diamond);
  const plan = remove(diamond, preview);
  assert.deepEqual(diamond, intact);
  function checkSet(result, dryRun) {
    assert.equal(result.cascadeRequired, true);
    assert.equal(result.dryRun, dryRun);
    const ref = (id) => (dryRun ? { id } : { id, rev: `t-${id}` });
    const [root, ...others] = result.affected;
    assert.deepEqual(root, ref("A"));
    assert.equal(others.length, 3);
    assert.deepEqual(new Set(others), new Set(["B", "C", "D"].map(ref)));
  }
  checkSet(plan, true);
  diamond.rows.reverse();
  const confirm = { ...commit, ifAffected: plan.affectedToken };
  const reordered = structuredClone(diamond);
  checkSet(remove(diamond, preview), true);
  assert.deepEqual(diamond, reordered);
  for (const args of [preview, confirm]) {
    const blocked = structuredClone(diamond);
    blocked.rows.push({ id: "E", birth: "e1", rev: "r1", restricted: "D" });
    const before = structuredClone(blocked);
    assert.equal(remove(blocked, args), 409);
    assert.deepEqual(blocked, before);
    assert.equal(remove(diamond, args, { denied: "D" }), 403);
    assert.deepEqual(diamond, reordered);
  }
  const retired = remove(diamond, confirm);
  checkSet(retired, false);
  assert.deepEqual(diamond, { rows: [], events: retired.affected });
};
