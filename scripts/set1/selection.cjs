"use strict";
const assert = require("node:assert/strict");

// Executable examples for core-show-get and core-dynamic-filter.
// Walk only the authorized input. Keep the original pointer through
// recursion so removing an element cannot renumber a later selection.
const absent = Symbol("absent");
function project(resource, { include = [""], omit = [] }) {
  function visit(value, path, parentSelected) {
    if (omit.includes(path)) return absent;
    const selected = parentSelected || include.includes(path);
    if (value === null || typeof value !== "object") return selected ? value : absent;
    const entries = [];
    for (const [key, child] of Object.entries(value)) {
      const token = key.replaceAll("~", "~0").replaceAll("/", "~1");
      const kept = visit(child, `${path}/${token}`, selected);
      if (kept !== absent) entries.push([key, kept]);
    }
    if (!selected && !entries.length) return absent;
    return Array.isArray(value) ? entries.map(([, item]) => item) : Object.fromEntries(entries);
  }
  const result = visit(resource, "", false);
  return { ...(result === absent ? {} : result), id: resource.id, type: resource.type };
}

// Object or omitted bodies in the ad hoc examples below.
function markdown({ type, body, ...envelope }) {
  const front = { type, $bdp: envelope };
  if (body === undefined) envelope.bodyOmitted = true;
  else {
    for (const [key, value] of Object.entries(body)) {
      if (key === "type" || key === "$bdp") {
        envelope.fields ??= {};
        envelope.fields[key] = value;
      } else Object.defineProperty(front, key, { value, enumerable: true });
    }
  }
  return `---\n${JSON.stringify(front, null, 2)}\n---\n`;
}

module.exports = (schema) => {
  const target = { id: "post" };
  const identity = { id: { ...target, rev: "r1" }, type: "note" };
  const resource = {
    ...identity,
    metadata: { bag: [0, 1, 2, 3, 4] },
    body: { "a/b~": [[0], [null, false, 2], [3, 4, 5]], color: null },
  };
  assert.ok(schema("Resource")(resource));
  const original = structuredClone(resource);
  const bag = "/metadata/bag/";
  const array = "/body/a~1b~0/";
  for (const [include, omit, expected] of [
    ...[
      [1, [3, 4]],
      [0, [1, 3, 4]],
      [3, [1, 4]],
    ].map(([drop, kept]) => [
      [4, 1, 3, 4, 9].map((i) => bag + i),
      [bag + drop, bag + drop, "/id", "/type"],
      { metadata: { bag: kept } },
    ]),
    [
      ["2/2", "1/1", "1/0", "1/1", "2/0", "0/0"].map((i) => array + i),
      [`${array}0`, `${array}2/0`, `${array}1/2`],
      { body: { "a/b~": [[null, false], [5]] } },
    ],
  ]) {
    for (const order of [include, [...include].reverse()]) {
      const select = { include: order, omit };
      assert.ok(schema("Args_show")({ target, select }));
      assert.ok(schema("Args_list")({ select }));
      const result = project(resource, select);
      assert.deepEqual(result, { ...identity, ...expected });
      assert.ok(schema("Success_show")(result));
      assert.ok(schema("Success_list")([result]));
      // Inline ad hoc front matter for this fixture. The renderer
      // receives the selection only, never the original indices.
      const value = JSON.parse(markdown(result).split("---\n")[1]);
      assert.deepEqual(value, {
        type: identity.type,
        $bdp: {
          id: identity.id,
          ...(expected.metadata ? { metadata: expected.metadata, bodyOmitted: true } : {}),
        },
        ...expected.body,
      });
    }
  }
  assert.deepEqual(project(resource, { omit: [`${bag}0`, `${bag}2`, `${bag}4`] }), {
    ...identity,
    body: original.body,
    metadata: { bag: [1, 3] },
  });
  assert.deepEqual(resource, original);

  const { choose } = require("../../docs/design/basis/discovery.cjs");
  const json = "application/json",
    md = "text/markdown";
  const item = {
    ...identity,
    body: {
      title: "Not a heading",
      description: "line\n---\n",
      tags: [],
      count: 0,
      empty: "",
      flag: false,
      other: null,
      type: "inside",
      $bdp: { id: 42 },
    },
  };
  assert.ok(schema("Resource")(item));
  const expectedFront = {
    type: "note",
    $bdp: { id: { id: "post", rev: "r1" }, fields: { type: "inside", $bdp: { id: 42 } } },
    title: "Not a heading",
    description: "line\n---\n",
    tags: [],
    count: 0,
    empty: "",
    flag: false,
    other: null,
  };
  for (const [accept, expected] of [
    [undefined, md],
    [md, md],
    [json, json],
    ["*/*", json],
  ]) {
    const media = choose([json, md], accept);
    assert.equal(media, expected);
    const bytes = media === md ? markdown(item) : JSON.stringify(item);
    if (expected === md) {
      const [prefix, front, tail] = bytes.split("---\n");
      assert.equal(prefix, "");
      assert.equal(tail, "");
      assert.deepEqual(JSON.parse(front), expectedFront);
    } else assert.deepEqual(JSON.parse(bytes), item);
  }

  for (const data of [false, { nested: true }]) {
    const entry = { ...identity, body: { ["__proto__"]: data, other: "excluded" } };
    const selected = project(entry, { include: ["/body/__proto__"] });
    assert.deepEqual(selected, { ...identity, body: { ["__proto__"]: data } });
    const fields = JSON.parse(markdown(selected).split("---\n")[1]);
    assert.deepEqual(fields, { type: "note", $bdp: { id: identity.id }, ["__proto__"]: data });
  }

  // The same local ID names different resources on these mounts.
  // Vary request context independently of the route for current and pinned reads.
  const addresses = ["https://example.org/", "https://example.org/blog/"];
  const routes = new Map(addresses.map((base, i) => [base + target.id, i]));
  for (const [i, base] of addresses.entries()) {
    const calls = [];
    const cap = new URL("-/capabilities", base);
    assert.equal(cap.pathname, i === 0 ? "/-/capabilities" : "/blog/-/capabilities");
    const show = (ref, requested, context, offer) => {
      const url = new URL(ref.id, base);
      if (ref.rev) url.searchParams.set("revision", ref.rev);
      url.searchParams.set("select", JSON.stringify(requested));
      calls.push(url.href);
      const select = JSON.parse(url.searchParams.get("select"));
      const mount = routes.get(url.origin + url.pathname);
      if (context.account !== mount || context.workspace !== mount) return 403;
      if (!schema("selector")(select)) return 400;
      for (const pointer of [...(select.include ?? []), ...(select.omit ?? [])]) {
        if ((pointer && !pointer.startsWith("/")) || /~(?![01])/u.test(pointer)) return 400;
      }
      if (select.expand?.length && !offer.show.expand) return 501;
      const rev = url.searchParams.get("revision") ?? "r2";
      // This fixture has a single permitted local expansion.
      const body = { workspace: mount, private: "omitted", peer: { id: "other" } };
      if (select.expand?.includes("peer"))
        body.peer = { id: { id: "other" }, type: "note", body: { workspace: mount } };
      return project({ id: { ...target, rev }, type: "note", body }, select);
    };
    const selected = { include: ["/body"], omit: ["/body/private"] };
    const ctx = { account: i, workspace: i };
    for (const ref of [target, identity.id]) {
      for (const hints of [{}, { expand: false }, { expand: true }]) {
        const offer = { show: hints, list: {}, types: {}, operations: {} };
        assert.ok(schema("IntrinsicCapabilities")(offer));
        const before = calls.length;
        const check = (options, context = ctx) => show(ref, options, context, offer);
        const expected = {
          id: { ...target, rev: ref.rev ?? "r2" },
          type: "note",
          body: { workspace: i, peer: { id: "other" } },
        };
        assert.deepEqual(check(selected), expected);
        assert.deepEqual(check(selected, { ...ctx, trace: "another" }), expected);
        assert.equal(check(selected, { ...ctx, workspace: 1 - i }), 403);
        assert.equal(check(selected, { ...ctx, account: 1 - i }), 403);
        assert.equal(check({ expand: [false] }), 400);
        assert.equal(check({ include: ["body/title"] }), 400);
        assert.equal(check({ omit: ["/body/a~"] }), 400);
        const expanded = check({ ...selected, expand: ["peer"] });
        if (hints.expand)
          assert.deepEqual(expanded, {
            ...expected,
            body: {
              workspace: i,
              peer: { id: { id: "other" }, type: "note", body: { workspace: i } },
            },
          });
        else assert.equal(expanded, 501);
        assert.equal(calls.length, before + 8);
        const ordinary = { include: ["/body"], omit: ["/body/private"] };
        const expectedRequests = [
          ordinary,
          ordinary,
          ordinary,
          ordinary,
          { expand: [false] },
          { include: ["body/title"] },
          { omit: ["/body/a~"] },
          { ...ordinary, expand: ["peer"] },
        ];
        assert.equal(new Set(calls.slice(before, before + 4)).size, 1);
        for (const [n, call] of calls.slice(before).entries()) {
          const url = new URL(call);
          assert.equal(url.origin + url.pathname, `${base}post`);
          assert.equal(url.searchParams.get("revision"), ref.rev ?? null);
          assert.equal(url.searchParams.getAll("select").length, 1);
          assert.deepEqual(JSON.parse(url.searchParams.get("select")), expectedRequests[n]);
          assert.deepEqual(
            [...url.searchParams.keys()].sort(),
            ref.rev ? ["revision", "select"] : ["select"],
          );
        }
      }
    }
  }

  // The schema checks shape. Resolve path roots from the same Resource
  // declaration, before the executor can inspect a row or mutate state.
  const fields = schema("Resource").schema.properties;
  for (const key of ["body", "metadata", "id", "provenance", "type"])
    assert.ok(Object.hasOwn(fields, key));
  function checkPath(path) {
    if (!path.length || !Object.hasOwn(fields, path[0])) throw new Error("invalid-parameter");
  }
  function checkCondition(c) {
    if (c.kind === "not") checkCondition(c.condition);
    else if (Object.hasOwn(c, "field")) checkPath(c.field);
  }
  const executions = [];
  function submit(verb, args) {
    if (verb === "groupCount") assert.ok(schema("FieldPath")(args.by));
    else assert.ok(schema(`Args_${verb}`)(args));
    for (const cond of args.where ?? args.precondition ?? []) checkCondition(cond);
    for (const key of args.sort ?? []) checkPath(key.field);
    if (args.by) checkPath(args.by);
    executions.push(verb);
  }
  const valid = { kind: "missing", field: ["body", "title"] };
  for (const field of [[], ["title"], ["__proto__"], ["Body", "title"], [""]]) {
    const bad = { kind: "missing", field };
    const nested = { kind: "not", condition: { kind: "not", condition: bad } };
    for (const [verb, args] of [
      ["list", { where: [{ kind: "has", field: valid.field }, nested] }],
      ["list", { sort: [{ field: ["id"] }, { field }] }],
      ["groupCount", { by: field }],
      [
        "update",
        { target, body: { kind: "merge", value: { title: "changed" } }, precondition: [bad] },
      ],
      ["delete", { target, dryRun: false, precondition: [nested] }],
    ])
      assert.throws(() => submit(verb, args), /invalid-parameter/);
  }
  assert.deepEqual(executions, []);
  for (const name of Object.keys(fields))
    submit("list", { where: [{ kind: "has", field: [name] }] });
  submit("list", { where: [valid], sort: [{ field: ["body", "color"] }] });
  submit("groupCount", { by: valid.field });
  submit("update", {
    target,
    body: { kind: "merge", value: { title: "added" } },
    precondition: [valid],
  });
  submit("delete", { target, dryRun: true, precondition: [valid] });
  assert.deepEqual(executions.slice(-4), ["list", "groupCount", "update", "delete"]);
  const missing = (field) => {
    checkPath(field);
    let current = resource;
    for (const name of field) {
      if (current === null || typeof current !== "object" || !Object.hasOwn(current, name))
        return true;
      current = current[name];
    }
    return false;
  };
  assert.ok(missing(valid.field));
  assert.ok(missing(["provenance"]));
  assert.ok(!missing(["body", "color"]));
  assert.ok(!Object.hasOwn(resource.body, "title"));
  assert.ok(Object.hasOwn(resource.body, "color"));
  assert.equal(resource.body.color, null);
};

// Share the pointer walk with the one-hop expansion examples.
module.exports.project = project;
