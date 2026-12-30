// Protocol §§4.3 and 4.8. One fixed observation per initial request.
// Storage order here is insertion order, also used to break equal dates.
const assert = require("node:assert/strict");

module.exports = (schema, root, row, negotiate) => {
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
  // Advertise independent bounds for the two bindings in the bounded cases.
  let intrinsicMaximum;
  let installedMaximum;
  function read({
    limit,
    orderById,
    afterId,
    maximum,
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
    if (typeof includeSystem !== "boolean") return 400;
    if (Object.keys(extra).length || !Number.isInteger(size) || size < 1) return 400;
    if (limit !== undefined && (!Number.isInteger(limit) || limit < 0 || limit > maximum))
      return 400;
    const rows = data.filter(
      (v) =>
        allowed(v) &&
        (afterId === undefined || Buffer.compare(Buffer.from(v.id.id), Buffer.from(afterId)) > 0) &&
        !v.retired &&
        (includeSystem || !v.id.id.startsWith("sys/")) &&
        (!identity || (v.type === identity.type && v.authority === identity.authority)) &&
        (published === undefined || v.body.published === published),
    );
    if (orderById) rows.sort((a, b) => Buffer.compare(Buffer.from(a.id.id), Buffer.from(b.id.id)));
    if (newest) rows.sort((a, b) => b.body.date - a.body.date);
    if (!limit && rows.length > maximum) return 422;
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
  function intrinsic(query, enumerate = true) {
    const args = {};
    for (const [key, value] of new URLSearchParams(query.replaceAll("+", "%2B"))) {
      if (key === "orderById") {
        if (args.orderById || value !== "true") return 400;
        args.orderById = true;
        continue;
      }
      if (key === "afterId") {
        if (args.afterId || !value.split("/").every(schema("NameSegment"))) return 400;
        args.afterId = value;
        continue;
      }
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
    if (args.afterId && !args.orderById) return 400;
    return read({ ...args, enumerate, maximum: intrinsicMaximum });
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
  intrinsicMaximum = 8;
  installedMaximum = 8;
  for (const q of [
    "orderById=false",
    "orderById=true&orderById=true",
    "afterId=A",
    "orderById=true&afterId=A&afterId=B",
    "orderById=true&afterId=a%2F..",
    "orderById=true&afterId=notes%2F2%40r7",
    "orderById=true&afterId=a@",
    "orderById=true&afterId=",
    "orderById=true&afterId=a%2F%2Fb",
    "orderById=true&afterId=a%2F-",
    "orderById=true&sort=id",
    "after=A",
    "bdp-args=%7B%7D",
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
  assert.equal(read({ limit: 9, maximum: installedMaximum }), 400);
  const expected = ["Z", "A", "M", "C", "T", "Q", "U", "R", "F"];
  const ids = (pages) => pages.flat().map((v) => v.id.id);
  const count = positions.size;
  for (const query of ["", "limit=0", "body.published=true&bdp-page-size=1"])
    assert.equal(intrinsic(query), 422);
  assert.equal(intrinsic("type=Missing&limit=9"), 400);
  assert.equal(positions.size, count);
  const scan = "orderById=true&limit=8&bdp-page-size=3";
  const window = intrinsic(scan);
  const keys = ["A", "C", "D", "F", "M", "Q", "R", "T"];
  assert.deepEqual(ids(walk(window)), keys);
  assert.deepEqual(
    ids(walk(intrinsic("orderById=true&afterId=D"))),
    keys.slice(3).concat("U", "Z"),
  );
  // Exactly eight matches when B (never assigned) excludes only A
  // from the nine published rows. A literal %40 is not an at sign.
  const missing = "orderById=true&body.published=true&afterId=B";
  const remaining = ["C", "F", "M", "Q", "R", "T", "U", "Z"];
  assert.deepEqual(ids(walk(intrinsic(missing))), remaining);
  assert.deepEqual(ids(walk(intrinsic(missing + "%2540"))), remaining);
  // With no installed operations, derive each boundary from the last
  // returned Page. Include the empty terminal window at a multiple of five.
  let boundaryQuery = "";
  const seen = [];
  for (const length of [5, 5, 0]) {
    const result = ids(walk(intrinsic("orderById=true&limit=5" + boundaryQuery)));
    assert.equal(result.length, length);
    seen.push(...result);
    if (length) boundaryQuery = "&afterId=" + encodeURIComponent(result.at(-1));
  }
  assert.deepEqual(seen, ["A", "C", "D", "F", "M", "Q", "R", "T", "U", "Z"]);
  const tail = scan + "&afterId=T";
  assert.deepEqual(ids(walk(intrinsic(tail))), ["U", "Z"]);
  const boundary = data.find((v) => v.id.id === "T");
  boundary.retired = true;
  assert.deepEqual(ids(walk(window)), keys);
  assert.equal(intrinsic(tail, false), 403);
  assert.deepEqual(ids(walk(intrinsic(tail))), ["U", "Z"]);
  delete boundary.retired;
  intrinsicMaximum = installedMaximum = undefined;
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

  // Cross a full scan window before the first ordinary match. Neither the
  // hidden row nor the tombstone may reappear on opt-in or after sorting.
  const post = (id, date) => row(id, "r1", { date, published: true });
  data.splice(
    0,
    data.length,
    post("sys/private", 10),
    row("sys/gone", "r2", null),
    post("sys/a", 1),
    post("sys/b", 4),
    post("sys/c", 3),
    post("sysadmin/x", 5),
    post("sys/d", 2),
    { ...post("sys/note", 6), type: "Note" },
    post("z", 3),
  );
  for (const v of data.slice(1)) visible.add(v.id.id);
  const ordinaryIds = ["sysadmin/x", "z"];
  const both = ["sys/a", "sys/b", "sys/c", "sysadmin/x", "sys/d", "sys/note", "z"];

  // A relocated installed List. Only model the scalar GET arguments
  // and the exact Post predicate, descending date and ID projection used here.
  function call(method, url, body, enumerate = true) {
    if (!enumerate) return 403;
    const target = new URL(url);
    if (target.origin + target.pathname !== root + "actions/42/-/call") return 404;
    const args = {};
    if (method === "GET") {
      for (const [key, value] of target.searchParams) {
        if (Object.hasOwn(args, key)) return 400;
        if (key === "includeSystem" && ["true", "false"].includes(value))
          args.includeSystem = value === "true";
        else if (key === "limit" && /^\d+$/.test(value)) args.limit = Number(value);
        else return 400;
      }
    } else {
      if (target.search || !schema("Request")(body)) return 400;
      const { where, sort, select, ...rest } = body.arguments;
      if (Object.keys(rest).some((k) => !["limit", "includeSystem"].includes(k))) return 400;
      Object.assign(args, rest);
      if (where) {
        assert.deepEqual(where, [{ kind: "is-type", type: { type: "Post" }, match: "exact" }]);
        args.identity = { type: "Post" };
      }
      if (sort) {
        assert.deepEqual(sort, [{ field: ["body", "date"], direction: "desc" }]);
        args.newest = true;
      }
      if (select) {
        assert.deepEqual(select, { include: [] });
        args.project = true;
      }
    }
    return read({ ...args, maximum: installedMaximum });
  }
  const path = root + "actions/42/-/call";
  intrinsicMaximum = 2;
  installedMaximum = 1;
  assert.deepEqual(ids(walk(intrinsic(""))), ordinaryIds);
  for (const limit of [undefined, 0, 1, 2]) {
    const query = limit === undefined ? "" : "?limit=" + limit;
    const args = limit === undefined ? {} : { limit };
    const get = call("GET", path + query);
    assert.deepEqual(get, call("POST", path, { arguments: args }));
    if (limit === 1) assert.deepEqual(ids(walk(get)), ordinaryIds.slice(0, 1));
    else assert.equal(get, limit === 2 ? 400 : 422);
  }
  intrinsicMaximum = undefined;
  assert.deepEqual(ids(walk(intrinsic("limit=2"))), ordinaryIds);
  assert.deepEqual(ids(walk(intrinsic(""))), ordinaryIds);
  assert.equal(call("GET", path + "?limit=2"), 400);
  assert.equal(call("GET", path), 422);
  installedMaximum = undefined;
  intrinsicMaximum = 1;
  assert.equal(intrinsic("limit=2"), 400);
  assert.equal(intrinsic(""), 422);
  assert.deepEqual(ids(walk(call("GET", path + "?limit=2"))), ordinaryIds);
  assert.deepEqual(ids(walk(call("POST", path, { arguments: {} }))), ordinaryIds);
  intrinsicMaximum = undefined;
  for (const option of [{}, { includeSystem: false }, { includeSystem: true }]) {
    const expected = option.includeSystem ? both : ordinaryIds;
    const query = new URLSearchParams(option).toString();
    const get = path + (query ? "?" + query : "");
    assert.equal(call("GET", get, undefined, false), 403);
    assert.equal(call("POST", path, { arguments: option }, false), 403);
    assert.equal(intrinsic(query, false), 403);
    for (const typed of [false, true]) {
      const matches = typed ? expected.filter((id) => id !== "sys/note") : expected;
      const search = [query, typed && "type=Post"].filter(Boolean).join("&");
      const url = root + "-/list" + (search ? "?" + search : "");
      for (const accept of [undefined, "text/markdown", "application/json"]) {
        const { media, status } = negotiate("GET", url, { accept });
        assert.equal(status, 200);
        assert.equal(media, accept ?? "text/markdown");
        const pages = walk(intrinsic(search));
        assert.deepEqual(ids(pages), matches);
        if (media === "text/markdown") assert.deepEqual(ids([pages[0]]), matches.slice(0, 2));
      }
      const args = typed
        ? { ...option, where: [{ kind: "is-type", type: { type: "Post" }, match: "exact" }] }
        : option;
      assert.deepEqual(ids(walk(call("POST", path, { arguments: args }))), matches);
      const projected = walk(
        call("POST", path, {
          arguments: {
            ...args,
            sort: [{ field: ["body", "date"], direction: "desc" }],
            limit: 3,
            select: { include: [] },
          },
        }),
      );
      assert.deepEqual(
        ids(projected),
        !option.includeSystem
          ? ordinaryIds
          : typed
            ? ["sysadmin/x", "sys/b", "sys/c"]
            : ["sys/note", "sysadmin/x", "sys/b"],
      );
      assert.ok(projected.flat().every((v) => !Object.hasOwn(v, "body")));
    }
    assert.deepEqual(ids(walk(call("GET", get))), expected);
    const limited = new URLSearchParams({ ...option, limit: 1 }).toString();
    for (const first of [
      intrinsic(limited),
      call("GET", path + "?" + limited),
      call("POST", path, { arguments: { ...option, limit: 1 } }),
    ]) {
      assert.deepEqual(ids(walk(first)), expected.slice(0, 1));
      assert.equal(first.next, undefined);
    }
  }
  for (const bad of [
    "includeSystem",
    "includeSystem=",
    "includeSystem=1",
    "includeSystem=TRUE",
    "includeSystem=null",
    "includeSystem=%22true%22",
    "includeSystem=true&include%53ystem=true",
    "includeSystem=true&debug=1",
    "include-system=true",
    "includeSystem=%2574rue",
  ]) {
    assert.equal(intrinsic(bad), 400);
    assert.equal(call("GET", path + "?" + bad), 400);
  }
  for (const includeSystem of [null, "true", 1, [], {}])
    assert.equal(call("POST", path, { arguments: { includeSystem } }), 400);
  assert.equal(call("POST", path + "?includeSystem=true", { arguments: {} }), 400);
  const combined = call("POST", path, { arguments: { includeSystem: true } });
  visible.delete("sys/c");
  assert.equal(resume(combined.next), 403);
  visible.add("sys/c");
  assert.deepEqual(ids(walk(combined)), both);

  for (const id of ordinaryIds) visible.delete(id);
  for (const option of [{}, { includeSystem: false }, { includeSystem: true }]) {
    const query = new URLSearchParams(option).toString();
    for (const first of [
      intrinsic(query),
      call("GET", path + "?" + query),
      call("POST", path, { arguments: option }),
    ]) {
      if (option.includeSystem)
        assert.deepEqual(ids(walk(first)), ["sys/a", "sys/b", "sys/c", "sys/d", "sys/note"]);
      else assert.deepEqual(first, { items: [] });
    }
  }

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
