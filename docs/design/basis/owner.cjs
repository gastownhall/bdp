// Successor example for [relationship-definition]. These are read shapes
// for the example only. Endpoint membership still requires a live store.
const assert = require("node:assert/strict");
const Ajv = require("ajv/dist/2020.js");

module.exports = (model) => {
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
