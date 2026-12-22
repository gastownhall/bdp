// Executable examples for a consumer of Protocol §§4.5 and 6.
// These fixtures validate framing and staging, without assuming a provider.
const assert = require("node:assert/strict");

module.exports = (schema, protocol) => {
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
  const example = protocol.split("###### [export-frame-metadata]")[1].split("```jsonl")[1];
  const frames = example
    .split("```")[0]
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line));
  restore(frames);
  for (const frame of frames) {
    valid("ExportRecord", { ...frame, metadata: {} });
    for (const metadata of [null, false, 0, "tag", []])
      assert.ok(!schema("ExportRecord")({ ...frame, metadata }));
    assert.ok(!schema("ExportRecord")({ ...frame, unknown: true }));
  }
  const header = { ...begin, metadata: { trace: [null, false, 0], history: false } };
  const footer = { ...end, metadata: { trace: { elapsed: 1 }, count: 2 } };
  for (const start of [begin, header]) {
    for (const finish of [end, footer]) {
      const read = restore([start, a, b, newer, finish]);
      for (const record of [a, b, newer]) assert.deepEqual(read(record.id), record);
    }
  }
  assert.throws(() => restore([header, a, b, newer, { ...footer, count: 2 }]));
  assert.equal(lookup({ id: "A" }).body.title, "later");
  assert.equal(lookup({ id: "A", rev: "r1" }).body.title, "first");
  assert.equal(lookup(lookup({ id: "B" }).body.pointer), a);
  assert.throws(() => restore([...complete.slice(0, -1), { ...end, count: 2 }]));
  assert.throws(() => restore([begin, { ...a, current: true }, b, newer, end]));
  // [import-current-counts] The file header supplies the context missing from the wire shape.
  const section = protocol.split("###### [import-current-counts]")[1].split("### 6.4")[0];
  const [preview, historical] = [...section.matchAll(/^```json\n([\s\S]*?)\n```/gm)].map(
    ([, body]) => JSON.parse(body),
  );
  const keys = ["created", "updated", "unchanged"];
  function accepts(header, report, dryRun = false) {
    return (
      schema("ImportReport")(report) &&
      keys.every((key) => Object.hasOwn(report, key) === !header.history) &&
      ["identities", "revisions"].every((key) => Object.hasOwn(report, key) === !!header.history) &&
      (!header.history ||
        (report.identities <= report.revisions &&
          (report.identities === 0) === (report.revisions === 0))) &&
      !(dryRun && Object.hasOwn(report, "acceptedThrough"))
    );
  }
  const current = { ...begin, history: false };
  assert.ok(accepts(current, preview, true));
  assert.ok(accepts({}, preview, true));
  assert.deepEqual(historical, {
    imported: 2,
    skipped: 0,
    conflicts: [],
    identities: 1,
    revisions: 2,
    acceptedThrough: 2,
  });
  const empty = { imported: 0, skipped: 0, conflicts: [], identities: 0, revisions: 0 };
  assert.ok(accepts(begin, empty, true));
  assert.ok(!accepts(begin, historical, true));
  assert.ok(!accepts(begin, { ...historical, identities: 3 }));
  assert.ok(!accepts(begin, { ...historical, identities: 0 }));
  for (const key of ["identities", "revisions"]) {
    const incomplete = { ...historical };
    delete incomplete[key];
    assert.ok(!accepts(begin, incomplete));
    assert.ok(!accepts(current, { ...preview, [key]: 0 }));
    for (const bad of [-1, 1.5, null, "1"])
      assert.ok(!accepts(begin, { ...historical, [key]: bad }));
  }
  assert.ok(accepts(begin, historical));
  assert.ok(!accepts(begin, preview));
  assert.ok(!accepts(current, historical));
  assert.ok(!accepts(current, { ...preview, acceptedThrough: 0 }, true));
  for (const key of keys) {
    const incomplete = { ...preview };
    delete incomplete[key];
    assert.ok(!accepts(current, incomplete));
    for (const bad of [-1, 1.5, null, "1"])
      assert.ok(!accepts(current, { ...preview, [key]: bad }));
  }

  // Compare editable state only. A skipped conflict has no successful outcome.
  const destination = new Map([
    ["a", "old"],
    ["b", "same"],
  ]);
  const records = [
    ["a", "new"],
    ["b", "same"],
    ["c", "first"],
    ["d", "conflict"],
  ];
  function tally(dryRun, prefix) {
    const state = dryRun ? new Map(destination) : destination;
    const counts = { created: 0, updated: 0, unchanged: 0 };
    for (const [id, value] of records.slice(0, prefix)) {
      if (id === "d") continue;
      if (!state.has(id)) counts.created++;
      else if (state.get(id) === value) counts.unchanged++;
      else counts.updated++;
      state.set(id, value);
    }
    return counts;
  }
  assert.deepEqual(tally(true, 1), { created: 0, updated: 1, unchanged: 0 });
  const predicted = tally(true);
  assert.deepEqual(predicted, { created: 1, updated: 1, unchanged: 1 });
  assert.equal(destination.get("a"), "old");
  assert.ok(!destination.has("c"));
  assert.deepEqual(tally(false), predicted);
  assert.deepEqual(tally(false), { created: 0, updated: 0, unchanged: 3 });
  assert.ok(!destination.has("d"));
};
