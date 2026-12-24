// Executable examples for §4.5. These use the real wire schemas and
// a tiny in-memory log, not a live transport or general patch engine.
const assert = require("node:assert/strict");

module.exports = (schema, protocol, begin, first) => {
  const epoch = "e1";
  const valid = (name, value) => {
    const check = schema(name);
    assert.ok(check(value), JSON.stringify(check.errors));
  };
  function resume({ head = 5100n, behind = false, compacted = false, query = {}, last }) {
    let { epoch: token, after } = query;
    if (last !== undefined) {
      if (typeof last !== "string" || last.split(":").length !== 2) return 400;
      [token, after] = last.split(":");
    }
    if (token !== undefined && !schema("Epoch")(token)) return 400;
    if (after !== undefined && !/^[0-9]+$/.test(after)) return 400;
    const position = after === undefined ? null : BigInt(after);
    if (position > 0n && token === undefined) return 400;
    if (behind) return 503;
    if (token !== undefined && token !== epoch) return 410;
    if (position !== null && position > head) return 400;
    if (compacted && position !== null && position < 42n) return 410;
    return { headers: { "BDP-Change-Epoch": epoch }, position };
  }
  assert.match(protocol, /BDP-Change-Epoch/);
  const old = { epoch: "previous", after: "5000" };
  for (const head of [20n, 5100n]) {
    assert.equal(resume({ query: old, head }), 410);
    assert.equal(resume({ query: { epoch, after: "2" }, last: "previous:5000", head }), 410);
  }
  for (const last of ["", ":5", "e1", "e1:5:0", "e1:-2", "e1:1.5", "e1:", "x".repeat(129) + ":1"])
    assert.equal(resume({ last }), 400);
  assert.equal(resume({ query: old, last: "e1:57" }).position, 57n);
  assert.equal(resume({ query: { after: "5000" } }), 400);
  assert.equal(resume({ query: { epoch, after: "21" }, head: 20n }), 400);
  assert.equal(resume({ query: { epoch, after: "21" }, head: 20n, behind: true }), 503);
  assert.equal(resume({ query: { epoch, after: "21" }, head: 21n }).position, 21n);
  assert.equal(resume({ query: { after: "0" }, compacted: true }), 410);
  assert.equal(resume({ compacted: true }).position, null);
  assert.equal(resume({ head: 0n }).headers["BDP-Change-Epoch"], epoch);
  assert.equal(resume({ head: 0n, query: { epoch, after: "0" } }).position, 0n);
  assert.equal(resume({ head: 9007199254740992n, last: "e1:9007199254740993" }), 400);
  function cut(value) {
    valid("ExportBegin", value);
    assert.equal(Object.hasOwn(value, "changeEpoch"), Object.hasOwn(value, "changeOrdinal"));
    if (value.changeEpoch !== undefined) assert.ok(value.changeOrdinal >= 0);
  }
  const { changeEpoch, changeOrdinal, ...noFeed } = begin;
  cut(begin);
  cut(noFeed);
  cut({ ...begin, changeOrdinal: 0 });
  assert.throws(() => cut({ ...noFeed, changeEpoch }));
  assert.throws(() => cut({ ...noFeed, changeOrdinal, metadata: { changeEpoch } }));
  assert.throws(() => cut({ ...begin, changeOrdinal: -1 }));
  assert.throws(() => cut({ ...begin, changeEpoch: "bad:token" }));
  const { epoch: ignored, representation, ...rest } = first;
  assert.equal(ignored, epoch);
  assert.ok(!schema("ChangeEvent")({ ...rest, representation }));
  const content = JSON.parse(
    protocol.split("###### [change-patch]")[1].split("```json")[1].split("```")[0],
  );
  const update = { ...rest, epoch, kind: "updated", subject: { id: "A", rev: "r5" }, content };
  valid("ChangeEvent", update);
  const { base, ...missing } = content;
  assert.equal(base, "r4");
  assert.ok(!schema("ChangeEvent")({ ...update, content: missing }));
  const row = { ...representation, id: { id: "A", rev: "r4" }, metadata: { draft: true } };
  const prior = structuredClone(row);
  // The Task fixture has only two stored leaves. Every other pointer,
  // including computed properties and the document root, is inaccessible.
  function apply(event, scope = "s1", row = prior) {
    valid("ChangeEvent", event);
    const delta = event.content;
    assert.equal(scope, "s1");
    assert.equal(event.epoch, epoch);
    assert.equal(event.subject.id, row.id.id);
    assert.ok(Object.hasOwn(event.subject, "rev"));
    assert.equal(delta.base, row.id.rev);
    if (Object.hasOwn(delta.provenance, "previousRevision"))
      assert.equal(delta.provenance.previousRevision, delta.base);
    const copy = structuredClone(row);
    const leaf = (pointer) => {
      assert.ok(["/body/title", "/metadata/draft"].includes(pointer), "stored path");
      const [, bag, name] = pointer.split("/");
      return [copy[bag], name];
    };
    for (const step of delta.patch) {
      const [bag, name] = leaf(step.path);
      if (step.op === "copy" || step.op === "move") {
        const [src, key] = leaf(step.from);
        assert.ok(Object.hasOwn(src, key), "missing source");
        bag[name] = src[key];
        if (step.op === "move" && step.from !== step.path) delete src[key];
      } else {
        assert.ok(Object.hasOwn(bag, name), "missing destination");
        if (step.op === "remove") delete bag[name];
        else {
          assert.equal(step.op, "replace");
          bag[name] = step.value;
        }
      }
    }
    return { ...copy, id: event.subject, provenance: delta.provenance };
  }
  const stale = { ...structuredClone(prior), id: { id: "A", rev: "r3" } };
  assert.throws(() => apply(update, "s1", stale), /r3/);
  assert.deepEqual(stale, { ...row, id: { id: "A", rev: "r3" } });
  const result = apply(update);
  const expected = {
    ...prior,
    id: { id: "A", rev: "r5" },
    type: "task",
    body: { title: "Ship it" },
    metadata: {},
    provenance: {
      principals: [],
      inception: "create",
      committedAt: "2026-12-23T22:00:00Z",
      previousRevision: "r4",
    },
  };
  assert.deepEqual(result, expected);
  const altered = (patch) => ({ ...update, content: { ...content, patch } });
  const copyTitle = { op: "copy", from: "/body/title", path: "/metadata/draft" };
  assert.equal(apply(altered([...content.patch, copyTitle])).metadata.draft, "Ship it");
  assert.throws(
    () => apply(altered([...content.patch, { ...copyTitle, from: "/metadata/draft" }])),
    /missing source/,
  );
  for (const path of [
    "",
    "/id/rev",
    "/title",
    "/representation/body/title",
    "/body/ready",
    "/provenance",
  ]) {
    assert.throws(() => apply(altered([{ op: "replace", path, value: 1 }])), /stored path/);
    for (const op of ["copy", "move"])
      assert.throws(() => apply(altered([{ ...copyTitle, op, from: path }])), /stored path/);
  }
  assert.throws(() => apply(update, "other"));
  for (const changes of [
    { epoch: "e2" },
    { subject: { id: "B", rev: "r5" } },
    { subject: { id: "A" } },
    { content: { ...content, base: "r3" } },
    { content: { ...content, provenance: { ...content.provenance, previousRevision: "r3" } } },
  ])
    assert.throws(() => apply({ ...update, ...changes }));
  // A mismatch cannot overwrite the local copy, even after a
  // successful first step. Ask for the exact subject, never current.
  const wrongBase = { ...update, lastInTransaction: true, content: { ...content, base: "r3" } };
  const broken = {
    ...altered([...content.patch, { op: "remove", path: "/metadata/missing" }]),
    lastInTransaction: true,
  };
  const durable = { epoch, after: "44", image: structuredClone(prior) };
  const recovered = { epoch, after: String(update.ordinal), image: expected };
  for (const invalid of [wrongBase, broken]) {
    assert.throws(() => apply(invalid));
    for (const available of [
      result,
      undefined,
      { ...result, id: { id: "B", rev: "r5" } },
      { ...result, id: { id: "A", rev: "r6" } },
    ]) {
      const state = structuredClone(durable);
      const reads = [];
      const recover = (ref) => {
        reads.push(structuredClone(ref));
        if (!available || available.id.id !== ref.id || available.id.rev !== ref.rev)
          return "baseline";
        state.after = String(invalid.ordinal);
        state.image = structuredClone(available);
        return "recovered";
      };
      const status = recover(invalid.subject);
      assert.deepEqual(reads, [{ id: "A", rev: "r5" }]);
      assert.equal(status, available === result ? "recovered" : "baseline");
      assert.deepEqual(state, available === result ? recovered : durable);
    }
  }
  assert.deepEqual(row, prior);
};
