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
  const replace = {
    ...preview,
    imported: 3,
    created: 1,
    updated: 1,
    unchanged: 1,
    conflicts: [{ ordinal: 2, id: { id: "B" }, reason: "different stored value" }],
  };
  const skipped = {
    ...preview,
    imported: 2,
    created: 1,
    unchanged: 1,
    skipped: 1,
    conflicts: [{ ordinal: 2, id: { id: "B" }, reason: "different stored value" }],
  };
  for (const prediction of [replace, skipped]) {
    assert.ok(accepts(current, prediction, true));
    assert.ok(!accepts(current, { ...prediction, imported: prediction.imported + 1 }, true));
    assert.ok(accepts(current, { ...prediction, acceptedThrough: 3 }));
  }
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

  // Current-state decisions, independent of the HTTP report for a stopped
  // evaluation. This destination retains one ordered revision list per ID.
  // The only varying stored values here are Task properties.
  const { isDeepStrictEqual } = require("node:util");
  const input = [
    ["A", { title: "first" }],
    ["B", { title: "new", children: [{ id: "source-only" }] }],
    ["C", { title: "same" }],
  ];
  function applyCurrent(db, records, policy = "fail", { preview = false, allowed = true } = {}) {
    const decisions = [];
    for (const [id, source] of records) {
      const body = storedBody(source, task);
      const versions = db.get(id) ?? [];
      const head = versions.at(-1);
      let action = "create";
      if (head) {
        if (!head.retired && isDeepStrictEqual(head.body, body)) {
          decisions.push("unchanged");
          continue;
        }
        if (policy === "fail") {
          decisions.push("stop");
          break;
        }
        if (policy === "skip") {
          decisions.push("skip");
          continue;
        }
        assert.equal(policy, "replace");
        if (!allowed) {
          decisions.push("refuse");
          break;
        }
        action = head.retired ? "revive" : "update";
      }
      decisions.push(action);
      if (!preview) db.set(id, [...versions, { rev: `r${versions.length + 1}`, body }]);
    }
    return decisions;
  }
  // A completed current-state evaluation reports both what conflicted
  // and what happened to it. A refusal is not a successful replacement.
  function currentReport(records, decisions) {
    assert.equal(records.length, decisions.length);
    const report = { imported: 0, created: 0, updated: 0, unchanged: 0, skipped: 0, conflicts: [] };
    for (const [index, action] of decisions.entries()) {
      if (["skip", "update", "revive"].includes(action)) {
        const reason = action === "revive" ? "retired" : "different stored value";
        report.conflicts.push({ ordinal: index + 1, id: { id: records[index][0] }, reason });
      }
      if (action === "skip") {
        report.skipped++;
        continue;
      }
      if (action === "create") report.created++;
      else if (action === "unchanged") report.unchanged++;
      else {
        assert.ok(action === "update" || action === "revive");
        report.updated++;
      }
      report.imported++;
    }
    return report;
  }
  const live = { rev: "r1", body: { title: "old" } };
  const same = { rev: "r1", body: { title: "new" } };
  const tombstone = { rev: "r2", retired: true, body: null };
  const matrix = [
    [[], ["create", "create", "create"]],
    [[same], ["unchanged", "unchanged", "unchanged"]],
    [[live], ["stop", "skip", "update"]],
    [
      [live, tombstone],
      ["stop", "skip", "revive"],
    ],
  ];
  const originalInput = structuredClone(input);
  for (const [prior, expected] of matrix) {
    for (const [i, policy] of ["fail", "skip", "replace"].entries()) {
      const db = new Map(prior.length ? [["B", structuredClone(prior)]] : []);
      const before = structuredClone(db);
      const record = [input[1]];
      const action = expected[i];
      const write = ["create", "update", "revive"].includes(action);
      if (action === "update" || action === "revive") {
        for (const preview of [true, false]) {
          assert.deepEqual(applyCurrent(db, record, policy, { preview, allowed: false }), [
            "refuse",
          ]);
          assert.deepEqual(db, before);
        }
      }
      assert.deepEqual(applyCurrent(db, record, policy, { preview: true }), [action]);
      assert.deepEqual(db, before);
      assert.deepEqual(applyCurrent(db, record, policy), [action]);
      const after = structuredClone(before);
      if (write)
        after.set("B", [...prior, { rev: `r${prior.length + 1}`, body: { title: "new" } }]);
      assert.deepEqual(db, after);
      assert.deepEqual(applyCurrent(db, record, policy), [write ? "unchanged" : action]);
      assert.deepEqual(db, after);
      assert.deepEqual(input, originalInput);
    }
  }
  // A non-atomic importer has already published the first row. Distinguish
  // stopping from skipping without specifying a failed response shape.
  for (const [policy, expected, prediction] of [
    [undefined, ["create", "stop"]],
    ["skip", ["create", "skip", "unchanged"], skipped],
    ["replace", ["create", "update", "unchanged"], replace],
  ]) {
    const before = new Map([
      ["B", [live]],
      ["C", [{ rev: "r1", body: { title: "same" } }]],
    ]);
    const db = structuredClone(before);
    const decisions = applyCurrent(db, input, policy, { preview: true });
    assert.deepEqual(decisions, expected);
    assert.deepEqual(db, before);
    if (prediction) {
      assert.deepEqual(currentReport(input, decisions), prediction);
    }
    const committed = applyCurrent(db, input, policy);
    assert.deepEqual(committed, expected);
    if (prediction) assert.deepEqual(currentReport(input, committed), prediction);
    assert.deepEqual(db.get("A"), [{ rev: "r1", body: { title: "first" } }]);
    assert.deepEqual(
      db.get("B"),
      policy === "replace" ? [live, { rev: "r2", body: { title: "new" } }] : [live],
    );
    assert.deepEqual(db.get("C"), before.get("C"));
  }

  // #1339. File order, not sorted ID or destination revision order.
  const five = ["A", "B", "z", "C", "D"].map((id) => [id, { title: "new" }]);
  for (const retired of [false, true]) {
    const before = new Map(five.map(([id]) => [id, [same]]));
    before.set("z", retired ? [live, tombstone] : [live]);
    const db = structuredClone(before);
    const expected = {
      imported: 5,
      created: 0,
      updated: 1,
      unchanged: 4,
      skipped: 0,
      conflicts: [
        { ordinal: 3, id: { id: "z" }, reason: retired ? "retired" : "different stored value" },
      ],
    };
    for (const preview of [true, false]) {
      const report = currentReport(five, applyCurrent(db, five, "replace", { preview }));
      assert.ok(accepts(current, report, preview));
      assert.deepEqual(report, expected);
      if (preview) assert.deepEqual(db, before);
    }
    const after = structuredClone(before);
    after.get("z").push({ rev: retired ? "r3" : "r2", body: { title: "new" } });
    assert.deepEqual(db, after);
    // A new evaluation compares with the new head. It is not a receipt retry.
    const repeated = currentReport(five, applyCurrent(db, five, "replace"));
    assert.ok(accepts(current, repeated));
    assert.deepEqual(repeated, {
      imported: 5,
      created: 0,
      updated: 0,
      unchanged: 5,
      skipped: 0,
      conflicts: [],
    });
    assert.deepEqual(db, after);
  }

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
