// Successor example for [relationship-definition]. These are read shapes
// for the example only. Endpoint membership still requires a live store.
const assert = require("node:assert/strict");
const Ajv = require("ajv/dist/2020.js");

module.exports = (model) => {
  assignments();
  const section = model.split("#### [relationship-definition]")[1].split("#### ")[0];
  const { owner, entry, edge } = JSON.parse(section.split("```json\n")[1].split("```")[0]);
  const ref = {
    type: "object",
    properties: { id: { type: "string" } },
    required: ["id"],
    additionalProperties: false,
  };
  const arc = {
    type: "object",
    properties: { target: ref, weight: { type: "integer" } },
    required: ["target"],
    additionalProperties: false,
  };
  const ajv = new Ajv();
  const embedded = ajv.compile(arc);
  const compact = ajv.compile(ref);
  const detached = ajv.compile({
    type: "object",
    required: ["source", "arc"],
    properties: {
      source: { ...ref, properties: { ...ref.properties, rev: { type: "string" } } },
      arc,
    },
    additionalProperties: false,
  });

  const [link] = owner.body.links;
  assert.deepEqual(owner.id, { id: "A", rev: "r7" });
  assert.deepEqual(link, { target: { id: "B" }, weight: 7 });
  assert.ok(embedded(link));
  assert.ok(detached(entry));
  assert.deepEqual(entry, { source: owner.id, arc: link });
  assert.deepEqual(edge, {
    source: owner.id,
    target: link.target,
    pointer: "/links/0/target",
    type: "links/target",
  });
  assert.ok(!detached({ arc: link }));
  assert.ok(!detached({ ...entry, arc: { ...link, source: owner.id } }));
  assert.ok(compact(link.target));
  assert.ok(!compact({ target: link.target }));
  assert.ok(!compact({ ...link.target, source: owner.id }));

  // The revision in an otherwise valid entry must match the observed owner.
  const matches = (value, observed) =>
    detached(value) && value.source.id === observed.id && value.source.rev === observed.rev;
  // Select stored fields from this one occurrence. A requested source
  // cannot materialize a nested property, even on a pinned read.
  const select = (value, names) =>
    Object.fromEntries(Object.entries(value).filter(([key]) => names.includes(key)));
  assert.deepEqual(select(link, ["target", "source"]), { target: link.target });
  assert.deepEqual(select(link, ["source"]), {});
  assert.deepEqual(select(link, ["weight"]), { weight: 7 });

  // Reversing the walk changes the next endpoint, never the edge.
  const expectedEntry = structuredClone(entry);
  const expectedEdge = structuredClone(edge);
  const walk = (start) => {
    if (start === edge.target.id) return { next: edge.source, entry, edge };
    if (start === edge.source.id) return { next: edge.target, entry, edge };
    throw new Error("not incident");
  };
  const forward = walk("A");
  const reverse = walk("B");
  assert.deepEqual(forward.next, { id: "B" });
  assert.deepEqual(reverse.next, { id: "A", rev: "r7" });
  for (const result of [forward, reverse]) {
    assert.deepEqual(result.entry, expectedEntry);
    assert.deepEqual(result.edge, expectedEdge);
  }
  assert.deepEqual(reverse.next, owner.id);
  assert.deepEqual(reverse.edge, walk("A").edge);
  assert.ok(matches(reverse.entry, owner.id));
  assert.ok(!matches({ ...entry, source: link.target }, owner.id));
  assert.deepEqual(reverse.edge.target, link.target);
  assert.equal(reverse.edge.pointer, "/links/0/target");
  assert.ok(!Object.hasOwn(reverse.entry.arc, "source"));

  const current = { id: "A", rev: "r8" };
  const unversioned = { id: "A" };
  assert.ok(matches(entry, owner.id));
  assert.ok(!matches(entry, current));
  assert.ok(!matches(entry, unversioned));
  assert.ok(matches({ ...entry, source: current }, current));
  assert.ok(matches({ ...entry, source: unversioned }, unversioned));
};

// A local Ref.to expressed here by its resolved type, independent of
// declaration syntax. No target is inferred from an ordinary ref<T>.
function assignments() {
  const post = "site/Post";
  const current = { id: "B" };
  const pin = { id: "B", rev: "b1" };
  const initial = { ...pin, type: "site/Article" };
  const owner = { id: "A", rev: "a1", to: post, ref: current };
  const state = { rows: new Map(), history: new Map(), events: [] };
  function member(rows, ref, to) {
    const target = ref.rev === undefined ? rows.get(ref.id) : state.history.get(ref.rev);
    return (
      target?.id === ref.id &&
      !target.retired &&
      (target.type === to || (to === post && target.type === "site/Article"))
    );
  }
  // Stage complete records together, as in an atomic current-state import
  // after conflict handling. Rows and events change only upon success.
  function publish(...changes) {
    const rows = new Map(state.rows);
    for (const row of changes) rows.set(row.id, row);
    for (const row of changes) {
      if (!row.to) continue;
      const prior = state.rows.get(row.id);
      if (prior?.to === row.to && prior.ref.id === row.ref.id && prior.ref.rev === row.ref.rev)
        continue;
      if (!member(rows, row.ref, row.to)) throw new Error("assignment");
    }
    for (const row of rows.values()) {
      if (row.link && !member(rows, row.link, post)) throw new Error("managed");
    }
    for (const row of changes) {
      state.history.set(row.rev, row);
      state.events.push([row.id, row.rev]);
    }
    state.rows = rows;
  }
  function refuse(reason, ...changes) {
    const before = structuredClone(state);
    assert.throws(() => publish(...changes), reason);
    assert.deepEqual(state, before);
  }
  function traverse(id) {
    const { ref, to } = state.rows.get(id);
    return member(state.rows, ref, to);
  }
  refuse(/assignment/, owner);
  refuse(/assignment/, owner, { ...initial, type: "site/Person" });
  publish(owner, initial); // Forward reference to the later resource.
  assert.deepEqual(state.events, [
    ["A", "a1"],
    ["B", "b1"],
  ]);
  assert.ok(traverse("A"));
  const changed = { ...initial, rev: "b2", type: "site/Person" };
  const saved = structuredClone(state.rows.get("A"));
  publish(changed);
  assert.deepEqual(state.rows.get("A"), saved);
  assert.deepEqual(state.events, [
    ["A", "a1"],
    ["B", "b1"],
    ["B", "b2"],
  ]);
  assert.equal(traverse("A"), false);
  const edited = { ...owner, ref: { ...current }, rev: "a2", title: "unrelated" };
  publish(edited);
  assert.deepEqual(state.rows.get("A"), edited);
  const pinned = { ...owner, id: "P", rev: "p1", ref: pin };
  publish(pinned);
  assert.ok(traverse("P"));
  const next = { ...edited, rev: "a3" };
  refuse(/assignment/, { ...next, ref: { id: "B", rev: "b2" } });
  refuse(/assignment/, { ...next, ref: { id: "X", rev: "b1" } });
  refuse(/assignment/, { ...next, to: "site/User" });
  // Intent alone permits dangling references. An explicit target does not.
  const loose = { id: "L", rev: "l1", ref: { id: "missing" } };
  publish(loose);
  refuse(/assignment/, { ...loose, rev: "l2", to: post });
  const retired = { id: "B", rev: "b3", retired: true };
  publish(retired);
  assert.equal(traverse("A"), false);
  assert.ok(traverse("P"));
  assert.deepEqual(state.rows.get("A"), edited);
  assert.deepEqual(state.rows.get("P"), pinned);
  publish({ ...initial, rev: "b4" });
  assert.ok(traverse("A"));
  for (const rev of ["b2", "b3", "gone"]) refuse(/assignment/, { ...next, ref: { id: "B", rev } });
  publish({ id: "M", rev: "m1", link: current });
  refuse(/managed/, { ...changed, rev: "b5" });
  refuse(/managed/, { ...retired, rev: "b5" });
  publish({ id: "M", rev: "m2" }, { ...changed, rev: "b5" });
  assert.equal(traverse("A"), false);
  assert.ok(traverse("P"));
}
