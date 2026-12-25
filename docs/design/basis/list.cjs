// Protocol §§4.3 and 4.8. One fixed observation per initial request.
// Storage order here is insertion order, also used to break equal dates.
const assert = require("node:assert/strict");

module.exports = (schema, root, row) => {
  const data = ["Z", "A", "M", "D", "C", "T", "Q", "U", "R", "F", "X"].map((id, i) =>
    row(id, "r" + i, { date: i === 2 ? 3 : 2, published: id !== "D" }),
  );
  const visible = new Set(data.map((v) => v.id.id).filter((id) => id !== "X"));
  const positions = new Map();
  let now = 0;
  const allowed = (v) => visible.has(v.id.id);
  function page(items, size) {
    const result = { items: items.slice(0, size) };
    if (items.length > size) {
      result.next = root + "-/pages/token" + positions.size;
      positions.set(result.next, { items: items.slice(size), size, expires: now + 10 });
    }
    assert.ok(schema("Page")(result));
    return result;
  }
  function resume(url, enumerate = true) {
    if (!enumerate) return 403;
    const pos = positions.get(url);
    if (!pos || now >= pos.expires) return 410;
    if (!pos.items.every(allowed)) return 403;
    pos.result ??= page(pos.items, pos.size);
    return structuredClone(pos.result);
  }
  // Model a service with maxLimit 8, maxPageSize 3 and default size 2.
  function read({
    limit,
    size = 2,
    newest,
    project,
    published,
    identity,
    includeSystem = false,
    capacity = true,
    enumerate = true,
    ...extra
  } = {}) {
    if (!enumerate) return 403;
    if (Object.keys(extra).length || !Number.isInteger(size) || size < 1) return 400;
    if (limit !== undefined && (!Number.isInteger(limit) || limit < 0 || limit > 8)) return 400;
    const rows = data.filter(
      (v) =>
        allowed(v) &&
        !v.retired &&
        (includeSystem || !v.id.id.startsWith("sys/")) &&
        (!identity || (v.type === identity.type && v.authority === identity.authority)) &&
        (published === undefined || v.body.published === published),
    );
    if (newest) rows.sort((a, b) => b.body.date - a.body.date);
    const selected = rows
      .slice(0, limit || rows.length)
      .map((v) => (project ? { id: v.id, type: v.type } : v));
    if (!capacity && selected.length > Math.min(size, 3)) return 422;
    return page(structuredClone(selected), Math.min(size, 3));
  }
  const installed = { type: "PackageDefinition", authority: "urn:example:model" };
  const descriptor = "sys/packages/model/PackageDefinition";
  const definitionNames = new Set([
    installed.type,
    "model/" + installed.type,
    descriptor,
    "/" + descriptor,
  ]);
  function intrinsic(query) {
    const args = {};
    for (const [key, value] of new URLSearchParams(query)) {
      if (key === "includeSystem") {
        if ("includeSystem" in args || !["true", "false"].includes(value)) return 400;
        args.includeSystem = value === "true";
        continue;
      }
      if (key === "type") {
        if (args.identity) return 400;
        // One unambiguous installed declaration in this fixture.
        args.identity = definitionNames.has(value) ? installed : { type: value };
        continue;
      }
      if (key === "body.published") {
        if ("published" in args || !["true", "false"].includes(value)) return 400;
        args.published = value === "true";
        continue;
      }
      const name = new Map([
        ["limit", "limit"],
        ["bdp-page-size", "size"],
      ]).get(key);
      if (!name || Object.hasOwn(args, name) || !/^[0-9]+$/.test(value)) return 400;
      args[name] = name === "size" && BigInt(value) > 3n ? 3 : Number(value);
    }
    return read(args);
  }
  function walk(first) {
    const deliveries = [];
    for (let current = first; current; current = current.next && resume(current.next)) {
      deliveries.push(current.items);
      assert.ok(deliveries.length <= data.length);
      if (!current.next) break;
      assert.ok(current.items.length > 0);
      assert.ok(current.next.startsWith(root + "-/pages/"));
      const next = new URL(current.next);
      assert.match(next.pathname.slice(new URL(root).pathname.length), /^-\/pages\/[^/]+$/);
      assert.equal(next.username + next.password + next.hash, "");
      assert.equal(resume(current.next, false), 403);
      assert.deepEqual(resume(current.next), resume(current.next));
    }
    return deliveries;
  }
  for (const q of [
    "after=A",
    "limit=-1",
    "limit=1.2",
    "limit=9",
    "limit=0&limit=0",
    "bdp-page-size=0",
    "pageSize=1",
    "format=json",
  ])
    assert.equal(intrinsic(q), 400);
  assert.equal(read({ enumerate: false }), 403);
  assert.equal(read({ after: "Z" }), 400);
  assert.equal(read({ limit: 9 }), 400);
  const expected = ["Z", "A", "M", "C", "T", "Q", "U", "R", "F"];
  const ids = (pages) => pages.flat().map((v) => v.id.id);
  assert.equal(read({ capacity: false }), 422);
  const all = walk(intrinsic(""));
  assert.deepEqual(ids(all), ["Z", "A", "M", "D", "C", "T", "Q", "U", "R", "F"]);
  assert.deepEqual(walk(read({})), all);
  assert.deepEqual(walk(intrinsic("limit=0")), all);
  assert.equal(intrinsic("bdp-page-size=" + "9".repeat(400)).items.length, 3);
  for (const size of [1, 2, 5]) {
    const pages = walk(intrinsic("body.published=true&bdp-page-size=" + size));
    assert.deepEqual(ids(pages), expected);
    assert.deepEqual(walk(read({ limit: 0, size, published: true })), pages);
    assert.deepEqual(ids(walk(read({ newest: true, size, published: true }))), [
      "M",
      "Z",
      "A",
      ...expected.slice(3),
    ]);
  }
  const eight = walk(intrinsic("body.published=true&limit=8&bdp-page-size=5"));
  assert.deepEqual(
    eight.map((items) => items.length),
    [3, 3, 2],
  );
  assert.deepEqual(ids(eight), expected.slice(0, 8));
  const selected = walk(read({ published: true, limit: 4, newest: true, project: true }));
  assert.deepEqual(ids(selected), ["M", "Z", "A", "C"]);
  assert.ok(selected.flat().every((v) => !Object.hasOwn(v, "body")));
  const before = structuredClone(data);
  const first = intrinsic("body.published=true");
  data.unshift(row("N", "new", { date: 4, published: true }));
  visible.add("N");
  data[3].body.date = 5;
  data[3].id.rev = "edited";
  data[5] = row("C", "gone", null);
  const saved = walk(first);
  assert.deepEqual(
    saved.flat(),
    before.filter((v) => expected.includes(v.id.id)),
  );
  assert.deepEqual(ids(walk(read({ published: true }))), [
    "N",
    "Z",
    "A",
    "M",
    "T",
    "Q",
    "U",
    "R",
    "F",
  ]);
  visible.delete("M");
  assert.equal(resume(first.next), 403);
  visible.add("M");
  assert.deepEqual(resume(first.next).items, saved[1]);
  now = 10;
  assert.equal(resume(first.next), 410);
  visible.clear();
  assert.deepEqual(intrinsic(""), { items: [] });

  // Exact identity precedes both limit and paging. Each definition describes
  // a different package, but all share one declared resource type.
  const definition = (key, id) => ({
    ...row(key, "rev-" + id, {
      packageAuthority: "urn:example:" + id,
      document: [
        "---",
        JSON.stringify({ package: "tools" + id, version: "1.0.0", authority: "urn:example:" + id }),
        "---",
        "# Tools " + id,
      ].join("\n"),
    }),
    type: "PackageDefinition",
    authority: "urn:example:model",
  });
  const definitions = ["f", "a", "e", "c", "d", "b"].map((id) => definition("sys/docs/" + id, id));
  const decoy = (id) => ({ ...row(id, "old", definitions[0].body), type: installed.type });
  // IDs here are decoded and scope-relative. Only full sys/ is reserved.
  const ordinary = ["system/A", "inbox/sys/B", "sys-user/C"].map((id, i) =>
    definition(id, "local" + i),
  );
  const legacy = decoy("legacy");
  const other = { ...decoy("different"), type: "Other", authority: installed.authority };
  const mixed = [
    ...definitions.slice(0, 3),
    ordinary[0],
    legacy,
    definitions[3],
    decoy("sys/other"),
    ordinary[1],
    other,
    ...definitions.slice(4),
    ordinary[2],
  ];
  const hidden = definition("sys/private", "private");
  for (const population of [definitions, mixed]) {
    const image = [hidden, ...population];
    for (const snapshot of [image, JSON.parse(JSON.stringify(image))]) {
      data.splice(0, data.length, ...structuredClone(snapshot));
      visible.clear();
      for (const item of population) visible.add(item.id.id);
      for (const option of ["", "includeSystem=false", "includeSystem=true"]) {
        const expected =
          option === "includeSystem=true"
            ? population
            : population === definitions
              ? []
              : [ordinary[0], legacy, ordinary[1], other, ordinary[2]];
        const all = walk(intrinsic(option)).flat();
        assert.deepEqual(all, expected);
        assert.deepEqual(
          walk(intrinsic([option, "limit=4"].filter(Boolean).join("&"))).flat(),
          expected.slice(0, 4),
        );
        const matching = all.filter(
          (item) => item.type === "PackageDefinition" && item.authority === "urn:example:model",
        );
        for (const name of [
          "PackageDefinition",
          "model/PackageDefinition",
          "sys/packages/model/PackageDefinition",
          "/sys/packages/model/PackageDefinition",
        ]) {
          const query = [option, "type=" + encodeURIComponent(name), "bdp-page-size=2"]
            .filter(Boolean)
            .join("&");
          const pages = walk(intrinsic(query));
          assert.deepEqual(pages.flat(), matching);
          assert.ok(pages.every((items) => items.length <= 2));
          assert.deepEqual(walk(intrinsic(query + "&limit=4")).flat(), matching.slice(0, 4));
        }
      }
    }
  }
  for (const invalid of [
    "includeSystem=maybe",
    "includeSystem=true&includeSystem=false",
    "type=PackageDefinition&type=PackageDefinition",
  ])
    assert.equal(intrinsic(invalid), 400);
  assert.deepEqual(intrinsic("type=PackageDef&includeSystem=true"), { items: [] });
};
