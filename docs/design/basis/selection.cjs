"use strict";

const assert = require("node:assert/strict");
const { project } = require("../../../scripts/set1/selection.cjs");

// Core Show and installed List. Only the resolved slots below are
// expandable. The fixture's filter and sort read the original owner ID.
module.exports = (schema) => {
  const ref = (id, rev) => (rev ? { id, rev } : { id });
  const actor = ref("amy");
  const denied = ref("bob");
  const missing = ref("nobody");
  const historical = ref("amy", "r2");
  const lost = ref("amy", "r1");
  const local = "https://here.example/blog/";
  const named = { ...actor, scope: local };
  const localNull = { ...actor, scope: null };
  const foreign = { scope: "https://other.example/", id: "amy" };
  const current = {
    id: ref("amy", "r3"),
    type: "Person",
    body: { name: "Amy", owner: { id: "amy" } },
  };
  const earlier = { id: historical, type: "Person", body: { name: "A" } };
  const hidden = { id: ref("bob", "r1"), type: "Person", body: { name: "Bob" } };
  const identity = { id: ref("post", "r7"), type: "Note" };
  // 'details' contains an unrelated JSON object. 'children' is a computed
  // inverse. A record link has a reference in its payload as well.
  const visible = {
    ...identity,
    metadata: { seen: false },
    body: {
      owner: actor,
      reviewers: [actor, denied, actor, missing, lost, historical, foreign, named, localNull],
      self: ref("post"),
      details: { id: "amy", nested: actor },
      parent: actor,
      links: [
        { kind: "by", target: actor, via: actor, rank: 0 },
        { kind: "by", target: denied, via: actor, rank: 1 },
      ],
      children: [actor],
    },
  };
  const saved = structuredClone({
    note: {
      ...visible,
      current: true,
      transaction: "t7",
      body: { ...visible.body, private: "not visible" },
    },
    amy: { ...current, body: { ...current.body, private: "not visible" } },
    earlier,
    hidden,
  });
  const before = structuredClone(saved);
  function authorized({
    id,
    type,
    body: { private: _secret, ...body },
    current: _marker,
    transaction: _commit,
    ...rest
  }) {
    return { id, type, ...rest, body };
  }
  // #1331. A pin selects a revision, not the head marker at an export cut.
  const history = [false, true].map((head, i) => ({
    id: ref("other", "r" + (i + 1)),
    type: "Note",
    body: { current: false, transaction: "user" },
    current: head,
    transaction: "t" + (i + 1),
  }));
  const retained = structuredClone(history);
  for (const row of history) {
    assert.ok(schema("ExportRecord")(row));
    assert.ok(!schema("ProjectedResource")(row));
    const whole = { id: row.id, type: "Note", body: { current: false, transaction: "user" } };
    const result = authorized(row);
    assert.deepEqual(result, whole);
    assert.ok(schema("Resource")(result));
    assert.ok(schema("ProjectedResource")(result));
    assert.deepEqual(project(result, { include: ["/current", "/transaction", "/body/current"] }), {
      id: row.id,
      type: "Note",
      body: { current: false },
    });
  }
  assert.deepEqual(history, retained);
  // Resolve a pin by its exact pair. Never retry a missing pin as current.
  const heads = new Map([saved.note, saved.amy, saved.hidden].map((item) => [item.id.id, item]));
  const pins = new Map([
    [actor.id, new Map([saved.earlier, saved.amy].map((item) => [item.id.rev, item]))],
  ]);
  // The traces check this eager fixture. An implementation may avoid
  // reads for excluded fields or share a lookup across duplicate slots.
  const reads = [];
  function resolve(reference) {
    if (reference.scope != null && reference.scope !== local) return reference;
    reads.push(structuredClone(reference));
    const target =
      reference.rev == null ? heads.get(reference.id) : pins.get(reference.id)?.get(reference.rev);
    if (!target || target === saved.hidden) return reference;
    return authorized(target);
  }
  // This table represents the effective declarations for Note. Compact
  // links and ordinary references have the same inline substitution.
  const slots = new Map([
    ["owner", resolve],
    ["parent", resolve],
    ["self", resolve],
    ["reviewers", (values) => values.map(resolve)],
    ["links", (values) => values.map((link) => ({ ...link, target: resolve(link.target) }))],
  ]);
  function select(source, selector) {
    const row = structuredClone(source);
    for (const name of new Set(selector.expand)) {
      const substitute = slots.get(name);
      if (substitute && Object.hasOwn(row.body, name)) row.body[name] = substitute(row.body[name]);
    }
    return project(row, selector);
  }
  function show(selector, expand = true) {
    if (!schema("selector")(selector)) return 400;
    if (selector.expand?.length && !expand) return 501;
    return select(authorized(saved.note), selector);
  }
  function list(selector, enabled = true) {
    if (!schema("selector")(selector) || !enabled) return 400;
    // The filtered row would otherwise sort first. The first remaining
    // input row would win if we limited before sorting.
    const candidates = [denied, ref("a0")].map((owner) => ({
      ...identity,
      id: ref(`${owner.id}-post`, "r1"),
      body: { owner },
    }));
    candidates.push(authorized(saved.note));
    return candidates
      .filter((row) => {
        assert.ok(!Object.hasOwn(row.body, "private"));
        assert.equal(typeof row.body.owner.id, "string");
        return row.body.owner.id !== "a0";
      })
      .sort((a, b) => (a.body.owner.id < b.body.owner.id ? -1 : 1))
      .slice(0, 1)
      .map((row) => select(row, selector));
  }
  function check(selector, expected, expectedReads = []) {
    for (const invoke of [show, list]) {
      reads.length = 0;
      const result = invoke(selector);
      assert.deepEqual(result, invoke === show ? expected : [expected]);
      assert.ok(schema("ProjectedResource")(invoke === show ? result : result[0]));
      assert.deepEqual(reads, expectedReads);
      assert.deepEqual(saved, before);
    }
  }
  check({}, visible);
  check({ include: ["/current", "/transaction"] }, identity);
  check({ include: [] }, identity);
  check({ include: ["/id"] }, identity);
  check({ include: ["/id"], omit: ["/id", "/type"] }, identity);
  assert.deepEqual(show({ expand: [], include: [] }, false), identity);
  assert.deepEqual(reads, []);
  const tags = { ...identity, body: { tags: ["one"] } };
  const omit = ["/body/tags/0"];
  assert.deepEqual(project(tags, { include: omit, omit }), identity);
  assert.deepEqual(project(tags, { include: ["/body/tags"], omit }), {
    ...identity,
    body: { tags: [] },
  });
  assert.deepEqual(project(tags, { include: ["/body"], omit: ["/body/tags"] }), {
    ...identity,
    body: {},
  });
  check({ omit: ["/body", "/id", "/type"] }, { ...identity, metadata: { seen: false } });
  const expand = ["owner", "reviewers", "self", "details", "parent", "links", "children"];
  check(
    { expand },
    {
      ...visible,
      body: {
        ...visible.body,
        owner: current,
        reviewers: [current, denied, current, missing, lost, earlier, foreign, current, current],
        self: visible,
        parent: current,
        links: [
          { kind: "by", target: current, via: actor, rank: 0 },
          { kind: "by", target: denied, via: actor, rank: 1 },
        ],
      },
    },
    [
      actor,
      actor,
      denied,
      actor,
      missing,
      lost,
      historical,
      named,
      localNull,
      ref("post"),
      actor,
      actor,
      denied,
    ],
  );
  const owner = { expand: ["owner"] };
  check(
    { ...owner, include: ["/body/owner/body/name"] },
    { ...identity, body: { owner: { body: { name: "Amy" } } } },
    [actor],
  );
  check(
    { ...owner, include: ["/body/owner"], omit: ["/body/owner/body/name"] },
    { ...identity, body: { owner: { ...current, body: { owner: actor } } } },
    [actor],
  );
  check({ ...owner, include: [] }, identity, [actor]);
  check(
    { expand: ["reviewers"], include: ["/body/reviewers/1/body/name", "/body/reviewers/4"] },
    { ...identity, body: { reviewers: [lost] } },
    [actor, denied, actor, missing, lost, historical, named, localNull],
  );
  reads.length = 0;
  assert.equal(show({ ...owner, include: [] }, false), 501);
  assert.equal(show({ expand: [false] }, false), 400);
  assert.equal(list(owner, false), 400);
  assert.deepEqual(reads, []);
  check({}, visible);
};
