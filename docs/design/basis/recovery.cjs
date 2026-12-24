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
    epoch: "e1",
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
    assert.equal(item.epoch, "e1", "log replaced");
    if (pending.length) assert.equal(item.transaction, pending[0].transaction, "split commit");
    pending.push(item);
    return item.lastInTransaction ? pending.splice(0) : [];
  };
  const pending = [];
  assert.deepEqual(receive(pending, first), []);
  assert.throws(() => receive(pending, { ...last, transaction: "U" }), /split commit/);
  assert.throws(() => receive(pending, { ...last, epoch: "e2" }), /log replaced/);
  assert.deepEqual(pending, [first]);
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
    outputFormat: "jsonl",
    epoch: "e1",
    ordinal: 50,
    at,
    callId: "c",
    cause: "c",
    streamed: true,
    outcome: { kind: "success", value: null },
  };
  valid("ChangeEvent", frame);
  const { outputFormat, ...untraced } = frame;
  assert.ok(!schema("ChangeEvent")(untraced));
  assert.ok(!schema("ChangeEvent")({ ...frame, outputFormat: "text" }));
  valid("Request", { arguments: {}, outputFormat: "markdown" });
  assert.ok(!schema("Request")({ arguments: {}, outputFormat: "text" }));
  assert.ok(!schema("ChangeEvent")({ ...frame, lastInTransaction: true }));
  const begin = {
    kind: "export-begin",
    scope: "https://example.org/a/",
    cursor: "cut",
    history: true,
    changeEpoch: "e1",
    changeOrdinal: 50,
  };
  // Restart at a complete export cut, then restart again after
  // receiving only the first event in the following transaction.
  const checkpoint = { epoch: begin.changeEpoch, after: begin.changeOrdinal };
  const next = (id, rev, ordinal, final) => ({
    ...event(ordinal, row(id, rev, "next", true, { title: id }), final),
    transaction: "next",
  });
  const following = [next("C", "r4", 52, false), next("D", "r5", 58, true)];
  function resumeLog(saved, delivered) {
    const state = JSON.parse(saved);
    const staged = [];
    for (const entry of delivered) {
      if (entry.epoch !== state.cursor.epoch) throw new Error("cursor-expired");
      if (entry.ordinal <= state.cursor.after) continue;
      const batch = receive(staged, entry);
      if (!batch.length) continue;
      state.applied.push(...batch.map((r) => r.subject));
      state.cursor.after = entry.ordinal;
    }
    return JSON.stringify(state);
  }
  const saved = JSON.stringify({ cursor: checkpoint, applied: [] });
  assert.deepEqual(JSON.parse(saved), { cursor: { epoch: "e1", after: 50 }, applied: [] });
  const atCut = next("E", "r8", 50, true);
  assert.equal(resumeLog(saved, [atCut]), saved);
  assert.throws(() => resumeLog(saved, [{ ...first, epoch: "reset" }]), /cursor-expired/);
  assert.deepEqual(JSON.parse(resumeLog(saved, [next("E", "r9", 51, true)])), {
    cursor: { epoch: "e1", after: 51 },
    applied: [{ id: "E", rev: "r9" }],
  });
  const interrupted = resumeLog(saved, [first, last, following[0]]);
  assert.equal(interrupted, saved);
  assert.throws(() => resumeLog(saved, [{ ...following[0], epoch: "reset" }]), /cursor-expired/);
  const completed = resumeLog(interrupted, following);
  assert.deepEqual(JSON.parse(completed), {
    cursor: { epoch: "e1", after: 58 },
    applied: [
      { id: "C", rev: "r4" },
      { id: "D", rev: "r5" },
    ],
  });
  assert.equal(resumeLog(completed, following), completed);
  require("./checkpoints.cjs")(schema, protocol, begin, first);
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
  require("./prefix.cjs")(schema, begin, [a, b, newer]);
  require("./import-segments.cjs")(schema, begin, [a, b, newer]);
  const prefix = [begin, a];
  assert.throws(() => restore(prefix));
  const complete = [...prefix, b, newer, end];
  // Preserve full export records and the transaction boundary across pages.
  const walk = require("./page-walk.cjs");
  walk(schema, complete);
  walk(schema, following);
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
      (header.history || report.imported === report.created + report.updated + report.unchanged) &&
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

  // Compare the resulting stored values. A skipped conflict has no successful outcome.
  const replay = { ...preview, imported: 2, unchanged: 2 };
  assert.ok(accepts(current, replay));
  assert.ok(!accepts(current, { ...replay, imported: 0 }));
  const mixed = { ...preview, imported: 3, created: 1, updated: 1, unchanged: 1, skipped: 1 };
  assert.ok(accepts(current, mixed, true));
  assert.ok(!accepts(current, { ...mixed, imported: 4 }, true));
  assert.ok(accepts(current, { ...mixed, acceptedThrough: 4 }));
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
  // File positions are independent of staging order and source pins.
  function boundaries(
    rows,
    { atomic = true, dryRun = false, policy = "fail", retained = [] } = {},
  ) {
    const committed = [];
    const seen = new Map();
    const live = new Set(retained);
    const required = new Set();
    for (const [n, item] of rows.entries()) {
      const pos = n + 1;
      if (seen.has(item.id))
        return { error: "invalid-parameter", positions: [seen.get(item.id), pos], committed };
      seen.set(item.id, pos);
      if (item.conflict && policy === "fail") return { error: "conflict", committed };
      if (!(item.conflict && policy === "skip")) {
        live.add(item.id);
        if (item.requires) required.add(item.requires);
      }
      if (!dryRun && !atomic && [...required].every((id) => live.has(id))) committed.push(pos);
    }
    if (![...required].every((id) => live.has(id))) return { error: "integrity", committed };
    if (!dryRun && atomic && rows.length) committed.push(rows.length);
    return { committed };
  }
  const file = [{ id: "A" }, { id: "B", requires: "C" }, { id: "C" }, { id: "D" }];
  const partial = { atomic: false };
  assert.deepEqual(boundaries(file), { committed: [4] });
  assert.deepEqual(boundaries(file, partial), { committed: [1, 3, 4] });
  assert.deepEqual(
    boundaries(
      [
        { id: "B", requires: "C" },
        { id: "C", requires: "B" },
      ],
      partial,
    ),
    { committed: [2] },
  );
  const unresolved = file.map((r) => (r.id === "C" ? { ...r, conflict: true } : r));
  const skip = { policy: "skip" };
  assert.deepEqual(boundaries(unresolved, skip), { error: "integrity", committed: [] });
  assert.deepEqual(boundaries(unresolved, { ...partial, ...skip }), {
    error: "integrity",
    committed: [1],
  });
  assert.deepEqual(boundaries(unresolved, { ...skip, retained: ["C"] }), { committed: [4] });
  for (const policy of ["fail", "skip", "replace"]) {
    for (const duplicate of [file[1], { id: "B", rev: "different" }]) {
      const duplicates = [...file.slice(0, 3), duplicate];
      for (const opts of [{}, partial, { ...partial, dryRun: true }, { dryRun: true }]) {
        assert.deepEqual(boundaries(duplicates, { policy, ...opts }), {
          error: "invalid-parameter",
          positions: [2, 4],
          committed: opts.atomic === false && !opts.dryRun ? [1, 3] : [],
        });
      }
    }
  }

  // A Task inherits its inverse and its lease rules from Issue.
  const lease = ["leaseExpiresAt", "heartbeatAt", "leaseGrantedNode"];
  const issue = { computed: ["children"], stored: ["status", "assignee", ...lease], clear: lease };
  const task = { ...issue, stored: [...issue.stored, "title"] };
  function storedBody(body, shape) {
    const stored = {};
    for (const [k, v] of Object.entries(body)) {
      if (shape.computed.includes(k)) continue;
      assert.ok(shape.stored.includes(k), "undeclared field");
      if (!shape.clear?.includes(k)) stored[k] = v;
    }
    return stored;
  }
  const assignment = { title: "Example", status: "in_progress", assignee: "alice" };
  for (const expires of [
    "2026-12-20T00:00:00Z",
    "2026-12-21T00:00:00Z",
    "2026-12-18T00:00:00Z",
    null,
  ]) {
    const fields = expires
      ? { leaseExpiresAt: expires, heartbeatAt: "2026-12-17T00:00:00Z", leaseGrantedNode: "x" }
      : {};
    const expected = expires ? assignment : { title: "Example", status: "open" };
    const input = { ...expected, ...fields, children: [{ id: "stale" }] };
    const destination = new Map([["child", { parent: "restored" }]]);
    const apply = (dryRun) => {
      const body = storedBody(input, task);
      const prior = destination.get("restored");
      if (prior) {
        assert.deepEqual(prior, body);
        return "unchanged";
      }
      if (!dryRun) destination.set("restored", body);
      return "created";
    };
    assert.equal(apply(true), "created");
    assert.equal(destination.has("restored"), false);
    assert.equal(apply(false), "created");
    assert.deepEqual(destination.get("restored"), expected);
    const children = [...destination]
      .filter(([, v]) => v.parent === "restored")
      .map(([id]) => ({ id }));
    assert.deepEqual(children, [{ id: "child" }]);
    input.children = children;
    assert.equal(apply(false), "unchanged");
  }
  assert.throws(() => storedBody({ unknown: 1 }, task), /undeclared/);
  assert.deepEqual(storedBody({ children: 2 }, { computed: [], stored: ["children"] }), {
    children: 2,
  });

  // File-order insertion within each target. Preserve existing positions.
  const timeline = new Map();
  function append({ id, target, author, body }, importer, delegated = false) {
    assert.ok(author === importer || delegated, "unauthorized author");
    const old = timeline.get(id);
    if (old) assert.equal(old.author, author);
    timeline.set(id, { target, author, body, at, importer });
  }
  const original = { id: "z", target: "post", author: "amy", body: "first" };
  append(original, "amy");
  const later = { ...original, id: "a", body: "second" };
  assert.throws(() => append(later, "bob"), /unauthorized/);
  assert.equal(timeline.size, 1);
  append({ ...original, id: "x", target: "other" }, "amy");
  append(later, "bob", true);
  append({ ...original, body: "edit" }, "amy");
  append(later, "bob", true);
  assert.deepEqual(
    [...timeline].filter(([, r]) => r.target === "post").map(([id]) => id),
    ["z", "a"],
  );
  assert.equal(timeline.get("a").author, "amy");
  assert.equal(timeline.get("a").importer, "bob");
};
