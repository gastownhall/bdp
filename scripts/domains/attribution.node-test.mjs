import assert from "node:assert/strict";
import test from "node:test";
import { isDeepStrictEqual } from "node:util";

const alice = { id: "urn:demo:alice", basis: "channel-authenticated" };
const assertion = { id: alice.id, basis: "writer-supplied" };
const bob = { id: "urn:demo:bob", basis: "channel-authenticated" };
const created = "2026-01-01T00:00:00Z";
const edited = "2026-01-02T00:00:00Z";

function project(provenance) {
  const ids = new Set(provenance?.creation?.principals.map((p) => p.id));
  return {
    ...(ids.size === 1 ? { createdBy: [...ids][0] } : {}),
    ...(provenance?.committedAt ? { updatedAt: provenance.committedAt } : {}),
  };
}
test("creation identity is independent of the latest editor and importer", () => {
  for (const principals of [[], [alice, bob], [bob, alice], [assertion], [alice, assertion]]) {
    const creation = { principals, committedAt: created };
    const pin = { ...creation, creation };
    const before = structuredClone(pin);
    const head = { creation, principals: [bob], committedAt: edited };
    const expected = principals.includes(assertion) ? { createdBy: alice.id } : {};
    assert.deepEqual(project(head), { ...expected, updatedAt: edited });
    assert.deepEqual(project(pin), { ...expected, updatedAt: created });
    assert.deepEqual(pin, before);
  }
  assert.deepEqual(project({ principals: [bob], committedAt: edited }), { updatedAt: edited });
  assert.deepEqual(project(), {});
});

// Independent rows in insertion order. Internal lookup keys are not revision IDs.
const comment = (id, target, author) => ({ id, type: "Comment", target, body: "same", author });
const file = [
  [comment("z", "one", bob.id), comment("k", "two", alice.id)],
  [comment("a", "one", alice.id), comment("b", "two", bob.id)],
];
function apply(db, pages, { preview = false, allowOther = false, caller, core = false } = {}) {
  if (caller && !db.provenance) throw Error("unsupported");
  const stage = structuredClone(db.rows);
  for (const row of pages.flat()) {
    if (row.type === "Comment") {
      if (core && "author" in row) throw Error("read only");
      if (!allowOther && row.author !== bob.id) throw Error("attribution");
    }
    const old = stage.get(row.id);
    if (old && isDeepStrictEqual(old.data, row)) continue;
    const facts = { principals: [bob, ...(caller ? [caller] : [])], committedAt: created };
    const record = { data: structuredClone(row) };
    if (db.provenance)
      record.provenance = { ...facts, creation: old?.provenance.creation ?? facts };
    stage.set(row.id, record);
  }
  if (!preview) db.rows = stage;
  return [...stage.keys()];
}
function refuses(db, action, error) {
  const before = structuredClone(db);
  assert.throws(action, error);
  assert.deepEqual(db, before);
}
const exportRows = (db) => Array.from(db.rows.values(), (x) => structuredClone(x.data));
const timeline = (db, target) =>
  exportRows(db)
    .filter((x) => x.target === target)
    .map((x) => x.id);
for (const provenance of [true, false])
  test(`unversioned annotation restore, provenance=${provenance}`, () => {
    const target = {
      id: "one",
      ...project(
        provenance ? { creation: { principals: [alice] }, committedAt: edited } : undefined,
      ),
    };
    const db = { provenance, target: structuredClone(target), rows: new Map() };
    for (const preview of [true, false])
      refuses(db, () => apply(db, file, { preview }), /attribution/);
    const same = { provenance, rows: new Map() };
    apply(same, [[file[0][0]]]);
    assert.equal(same.rows.get("z").data.author, bob.id);
    const allowed = { allowOther: true };
    if (!provenance)
      refuses(db, () => apply(db, file, { ...allowed, caller: assertion }), /unsupported/);
    const opts = provenance ? { ...allowed, caller: assertion } : allowed;
    const prediction = apply(db, file, { ...opts, preview: true });
    assert.equal(db.rows.size, 0);
    assert.deepEqual(apply(db, file, opts), prediction);
    assert.deepEqual(new Set(exportRows(db)), new Set(file.flat()));
    assert.deepEqual(timeline(db, "one"), ["z", "a"]);
    assert.deepEqual(timeline(db, "two"), ["k", "b"]);
    const before = structuredClone(db);
    apply(db, file, opts);
    assert.deepEqual(db, before);
    const edit = { ...file[0][0], body: "edited" };
    refuses(db, () => apply(db, [[edit]], { core: true, ...allowed }), /read only/);
    apply(db, [[edit]], opts);
    assert.deepEqual(new Set(exportRows(db)), new Set([edit, ...file.flat().slice(1)]));
    assert.deepEqual(timeline(db, "one"), ["z", "a"]);
    assert.deepEqual(timeline(db, "two"), ["k", "b"]);
    const restored = { provenance, rows: new Map() };
    apply(restored, [exportRows(db)], opts);
    for (const id of ["one", "two"]) assert.deepEqual(timeline(restored, id), timeline(db, id));
    apply(db, [[{ id: "label", target: "one", type: "Label", name: "urgent" }]], opts);
    for (const record of db.rows.values()) {
      assert.ok(!("rev" in record));
      if (provenance) assert.deepEqual(record.provenance.principals, [bob, assertion]);
      else assert.ok(!("provenance" in record));
    }
    assert.equal(db.rows.get("a").data.author, alice.id);
    assert.deepEqual(db.target, target);
  });
