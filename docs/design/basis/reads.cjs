// Executable examples for Protocol §§3.6–3.7 and §§4.2–4.3.
// The opaque continuation table is local to a single authorized walk.
const assert = require("node:assert/strict");

module.exports = (schema, choose) => {
  const json = "application/json";
  const md = "text/markdown";
  const machine = `${json};bdp=page`;
  const version = "0.2.3-rc.8";
  const row = (id, rev, body) => ({
    id: { id, rev },
    type: "Post",
    ...(body === null ? { retired: true } : {}),
    body,
  });
  const old = row("x", "old", { title: "first" });
  const tomb = row("x", "end", null);
  const image = JSON.stringify([row("x", "pruned", {}), old, tomb]);
  for (const mount of ["/", "/blog/"]) {
    const root = `https://example.org${mount}`;
    // Compare observations on either side of a serialized restart.
    for (const rows of [[old, tomb], JSON.parse(image).slice(1)]) {
      const history = new Map(rows.map((v) => [v.id.rev, v]));
      const show = (rev) => {
        const value = history.get(rev ?? "end");
        if (!value) return 404;
        if (rev === undefined && value.retired) return 410;
        return value;
      };
      assert.deepEqual(show("old"), old);
      assert.deepEqual(show("end"), tomb);
      assert.equal(show(), 410);
      for (const rev of ["pruned", "never-issued"]) assert.equal(show(rev), 404);
      for (const value of rows) assert.ok(schema("Resource")(value));
    }

    const actions = [];
    const pins = new Map(
      JSON.parse(image)
        .slice(1)
        .map((item) => [item.id.rev, item]),
    );
    const offersByPath = new Map([
      ["", [md, json]],
      ["-/types", [md, json, "application/jsonl"]],
      ["-/changes", ["text/event-stream"]],
      ["-/pages/live", [machine, md]],
    ]);
    // HEAD runs the access, negotiation and validator checks only.
    const request = (method, url, { allowed = true, accept, tag } = {}) => {
      assert.ok(url.startsWith(root));
      const path = url.slice(root.length);
      if (!["GET", "HEAD"].includes(method)) return { status: 405, allow: "GET, HEAD" };
      if (!allowed) return { status: 403 };
      if (path === "-/pages/expired") return { status: 410 };
      const params = new URL(url).searchParams;
      const rev = params.get("revision");
      const resource = new URL(url).pathname === `${mount}x`;
      if (resource && rev === null) return { status: 410 };
      const offers = resource ? [json, md] : offersByPath.get(path);
      if (!offers || (resource && !pins.has(rev))) return { status: 404 };
      const formats = params.getAll("format");
      if (formats.length > 1 || formats[0] === "") return { status: 400 };
      const override = new Map([
        ["markdown", md],
        ["json", json],
      ]).get(formats[0]);
      if (formats.length && !offers.includes(override)) return { status: 406 };
      const media =
        override ?? (path === "-/pages/live" && !accept ? machine : choose(offers, accept));
      if (media === 406) return { status: 406 };
      const headers = { media, version, vary: "Accept, BDP-Version" };
      if (resource) {
        headers.tag = `"${rev}-${media === json ? "json" : "md"}"`;
        if (tag === headers.tag) return { status: 304, ...headers };
      }
      if (method === "HEAD") return { status: 200, ...headers };
      actions.push(path);
      return { status: 200, ...headers, body: resource ? pins.get(rev) : { items: [] } };
    };
    for (const rev of ["old", "end", "pruned", "never-issued"]) {
      const url = `${root}x?revision=${rev}`;
      assert.deepEqual(request("GET", url, { allowed: false }), { status: 403 });
      assert.equal(request("GET", url).status, ["old", "end"].includes(rev) ? 200 : 404);
    }
    const pin = `${root}x?revision=end`;
    for (const [format, expected, accept] of [
      ["json", json, md],
      ["markdown", md, json],
    ]) {
      for (const rev of ["old", "end"]) {
        const read = request("GET", root + "x?revision=" + rev + "&format=" + format, { accept });
        assert.equal(read.media, expected);
        assert.deepEqual(read.body, rev === "old" ? old : tomb);
      }
      assert.equal(request("GET", root + "x", { accept }).status, 410);
    }
    for (const [format, status] of [
      ["jsonl", 406],
      ["", 400],
      ["json&format=json", 400],
    ]) {
      assert.equal(request("GET", pin + "&format=" + format).status, status);
    }
    for (const [accept, media] of [
      [undefined, md],
      ["*/*", json],
      [json, json],
      [md, md],
    ]) {
      const result = request("GET", pin, { accept });
      assert.equal(result.media, media);
      assert.deepEqual(result.body, tomb);
      const { body, ...headers } = result;
      const before = actions.slice();
      assert.deepEqual(request("HEAD", pin, { accept }), headers);
      const hit = { accept, tag: headers.tag };
      assert.equal(request("HEAD", pin, hit).status, 304);
      assert.equal(request("HEAD", pin, { accept, tag: '"other"' }).status, 200);
      for (const method of ["GET", "HEAD"])
        assert.deepEqual(request(method, pin, { ...hit, allowed: false }), { status: 403 });
      assert.deepEqual(actions, before);
    }
    const page = `${root}-/pages/live`;
    const before = actions.slice();
    for (const [url, accept, status] of [
      [root, json, 200],
      [`${root}-/types`, json, 200],
      [`${root}-/types`, "text/plain", 406],
      [`${root}-/changes`, "text/event-stream", 200],
      [page, machine, 200],
      [`${root}-/pages/expired`, machine, 410],
    ]) {
      const probe = request("HEAD", url, { accept });
      assert.equal(probe.status, status);
      assert.ok(!Object.hasOwn(probe, "body"));
      if (status === 200) assert.equal(probe.media, accept);
    }
    assert.deepEqual(request("PUT", pin), { status: 405, allow: "GET, HEAD" });
    assert.deepEqual(actions, before);
    const first = request("GET", page);
    assert.equal(first.status, 200);
    request("HEAD", page);
    assert.deepEqual(request("GET", page), first);
    assert.deepEqual(actions.slice(before.length), ["-/pages/live", "-/pages/live"]);

    // Two internal rows per scan window. The late matches are separated by hidden rows.
    const data = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k"].map((id, i) =>
      row(id, `r${i}`, { hit: i >= 5 }),
    );
    const visible = new Set(["a", "b", "c", "d", "e", "f", "h", "k"]);
    const pages = new Map();
    const tokens = new Map();
    const checked = [];
    const list = (url, { enumerate = true, supported = true, match = (v) => v.body.hit } = {}) => {
      if (!supported) return 501;
      if (!enumerate) return 403;
      const after = url === start ? "" : pages.get(url);
      if (after === undefined) return 410;
      const offset = data.findIndex((item) => item.id.id > after);
      if (offset === -1) return { items: [] };
      const found = [];
      for (let i = offset; i < data.length; i += 2) {
        for (const item of data.slice(i, i + 2)) {
          if (!visible.has(item.id.id)) continue;
          checked.push(item.id.id);
          if (match(item)) found.push(item);
        }
        if (found.length > 1) break;
      }
      const out = { items: found.slice(0, 1) };
      if (found.length > 1) {
        const startAfter = found[0].id.id;
        if (!tokens.has(startAfter)) tokens.set(startAfter, `${root}-/pages/token${tokens.size}`);
        out.next = tokens.get(startAfter);
        pages.set(out.next, startAfter);
      }
      assert.ok(schema("Page")(out));
      return out;
    };
    const start = `${root}-/list`;
    assert.equal(list(start, { supported: false }), 501);
    assert.equal(list(start, { enumerate: false }), 403);
    assert.deepEqual(checked, []);
    assert.deepEqual(list(start, { match: () => false }), { items: [] });
    const received = [];
    let url = start;
    while (url) {
      const result = list(url);
      assert.equal(list(url, { enumerate: false }), 403);
      assert.deepEqual(list(url), result);
      assert.equal(result.items.length, 1);
      received.push(...result.items);
      assert.ok(received.length <= 3);
      url = result.next;
    }
    assert.deepEqual(received, [data[5], data[7], data[10]]);
    assert.ok(checked.every((id) => visible.has(id)));
    const resume = list(start).next;
    assert.ok(resume);
    visible.delete("h");
    assert.deepEqual(list(resume), { items: [data[10]] });
    visible.clear();
    assert.deepEqual(list(start), { items: [] });
  }
};
