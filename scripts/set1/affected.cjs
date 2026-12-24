// Example deletion policy: a post owns all its comments. Incarnation
// identifiers survive edits but change on reuse, even in an unversioned store.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");

module.exports = (schema) => {
  const scope = "https://example.org/blog/";
  const post = { id: "A", birth: "a1", rev: "r7" };
  const comment = { id: "B", birth: "b1", rev: "r1" };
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
  function remove(db, args, { base = scope, denied, supported = true } = {}) {
    assert.ok(schema("Args_delete")(args));
    assert.ok(schema("DeleteLimits")({ ifAffected: supported }));
    if (args.ifAffected !== undefined && !supported) return 501;
    // The whole evaluation takes place on this invocation's state.
    const root = db.rows.find((row) => row.id === args.target.id);
    if (!root) return 404;
    if (db.rows.some((row) => row.id === denied)) return 403;
    if (args.ifRevision !== undefined && root.rev !== args.ifRevision) return 412;
    // This fixture supports one precondition, checking for an absent title.
    if (args.precondition) {
      assert.deepEqual(args.precondition, [{ kind: "missing", field: ["body", "title"] }]);
      if (Object.hasOwn(root, "title")) return 412;
    }
    const token = witness(base, root.id, db.rows);
    if (args.ifAffected !== undefined && args.ifAffected !== token) return 412;
    const cascadeRequired = db.rows.length > 1;
    const dryRun = args.dryRun ?? false;
    if (!dryRun && cascadeRequired && !args.cascade) return 409;
    const result = {
      dryRun,
      cascadeRequired,
      affected: db.rows.map(({ id }) => (dryRun ? { id } : { id, rev: `t-${id}` })),
    };
    if (dryRun && supported) result.affectedToken = token;
    assert.ok(schema("Success_delete")(result));
    if (!dryRun) {
      db.events.push(...result.affected);
      db.rows = [];
    }
    return result;
  }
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
  assert.deepEqual(remove(db, preview, { supported: false }), report);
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
  for (const args of [
    commit,
    { ...commit, target: { id: "missing" } },
    { ...commit, ifRevision: "stale" },
  ])
    assert.equal(remove(inaccessible, args, { supported: false, denied: "B" }), 501);
  assert.equal(remove(db, { ...commit, target: { id: "missing" } }), 404);
  assert.deepEqual(db, fixture());
  const late = { id: "C", birth: "c1", rev: "r1" };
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
    [null, {}, { supported: false }, 501],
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
    const ids =
      edit === "unguarded" ? ["A", "B", "C"] : edit === "reorder" ? ["B", "A"] : ["A", "B"];
    const affected = ids.map((id) => ({ id, rev: `t-${id}` }));
    assert.deepEqual(remove(state, args), { affected, cascadeRequired: true, dryRun: false });
    assert.deepEqual(state, { rows: [], events: affected });
  }
};
