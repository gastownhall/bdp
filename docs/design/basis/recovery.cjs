// Executable examples for a consumer of Protocol §§4.5 and 6.
// These fixtures validate framing and staging, without assuming a provider.
const assert = require("node:assert/strict");

module.exports = (schema) => {
  const valid = (type, value) =>
    assert.ok(schema(type)(value), JSON.stringify(schema(type).errors));
  const at = "2026-12-19T00:00:00Z";
  const row = (id, rev, transaction, current, body) => ({
    id: { id, rev },
    type: "task",
    transaction,
    current,
    body,
    provenance: { principals: [], inception: "create", committedAt: at },
  });
  const a = row("A", "r1", "T", false, { title: "first" });
  const b = row("B", "r2", "T", true, { pointer: a.id });
  const newer = row("A", "r3", "U", true, { title: "later" });
  newer.provenance.previousRevision = "r1";
  const event = (ordinal, representation, lastInTransaction) => ({
    kind: "created",
    ordinal,
    at,
    transaction: "T",
    subject: representation.id,
    representation,
    lastInTransaction,
  });
  const first = event(45, a, false);
  const last = event(49, b, true);
  const receive = (pending, item) => {
    valid("ChangeEvent", item);
    if (pending.length) assert.equal(item.transaction, pending[0].transaction, "split commit");
    pending.push(item);
    return item.lastInTransaction ? pending.splice(0) : [];
  };
  const pending = [];
  assert.deepEqual(receive(pending, first), []);
  assert.throws(() => receive(pending, { ...last, transaction: "U" }), /split commit/);
  // Lose volatile state, then resume at the previous durable checkpoint.
  const again = [];
  assert.deepEqual(receive(again, first), []);
  assert.deepEqual(receive(again, last), [first, last]);
  assert.deepEqual(receive([], event(45, a, true)).length, 1);
  assert.ok(!schema("ChangeEvent")({ ...first, lastInTransaction: null }));
  const missing = { ...first };
  delete missing.lastInTransaction;
  assert.ok(!schema("ChangeEvent")(missing));
  const frame = {
    kind: "call-leave",
    ordinal: 50,
    at,
    callId: "c",
    cause: "c",
    streamed: true,
    outcome: { kind: "success", value: null },
  };
  valid("ChangeEvent", frame);
  assert.ok(!schema("ChangeEvent")({ ...frame, lastInTransaction: true }));
  const begin = {
    kind: "export-begin",
    scope: "https://example.org/a/",
    cursor: "cut",
    history: true,
    changeOrdinal: 50,
  };
  const end = { kind: "export-end", count: 3 };
  const restore = (records) => {
    for (const item of records) valid("ExportRecord", item);
    assert.equal(records[0].kind, "export-begin");
    assert.equal(records.at(-1).kind, "export-end");
    assert.equal(records.at(-1).count, records.length - 2);
    const ids = new Set();
    const heads = new Map();
    const history = new Map();
    for (const item of records.slice(1, -1)) {
      assert.ok(item.transaction && typeof item.current === "boolean");
      ids.add(item.id.id);
      if (item.current) {
        assert.ok(!heads.has(item.id.id));
        heads.set(item.id.id, item);
      }
      history.set(JSON.stringify([item.id.id, item.id.rev]), item);
    }
    assert.equal(heads.size, ids.size);
    return ({ id, rev }) => (rev ? history.get(JSON.stringify([id, rev])) : heads.get(id));
  };
  const prefix = [begin, a];
  assert.throws(() => restore(prefix));
  const complete = [...prefix, b, newer, end];
  const lookup = restore(complete);
  assert.equal(lookup({ id: "A" }).body.title, "later");
  assert.equal(lookup({ id: "A", rev: "r1" }).body.title, "first");
  assert.equal(lookup(lookup({ id: "B" }).body.pointer), a);
  assert.throws(() => restore([...complete.slice(0, -1), { ...end, count: 2 }]));
  assert.throws(() => restore([begin, { ...a, current: true }, b, newer, end]));
  valid("ImportReport", { imported: 2, skipped: 0, conflicts: [], acceptedThrough: 2 });
};
