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
      ["-/types", [md, json, "application/jsonl", machine]],
      ["-/operations", [md, json, "application/jsonl", machine]],
      ["-/list", [json, "application/jsonl", machine]],
      ["-/changes", ["application/jsonl", "text/event-stream"]],
      ["-/pages/live", [machine, md]],
    ]);
    // HEAD runs the access, negotiation and validator checks only.
    const request = (method, url, { allowed = true, accept, tag } = {}) => {
      assert.ok(url.startsWith(root));
      const parsed = new URL(url);
      const path = parsed.pathname.slice(mount.length);
      if (!["GET", "HEAD"].includes(method)) return { status: 405, allow: "GET, HEAD" };
      if (!allowed) return { status: 403 };
      if (path === "-/pages/expired") return { status: 410 };
      const params = parsed.searchParams;
      const rev = params.get("revision");
      const resource = path === "x";
      if (resource && rev === null) return { status: 410 };
      const offers = resource ? [json, md] : offersByPath.get(path);
      if (!offers || (resource && !pins.has(rev))) return { status: 404 };
      const formats = params.getAll("format");
      if (formats.length > 1 || formats[0] === "") return { status: 400 };
      const names = new Map([
        ["markdown", md],
        ["json", json],
        ["page", machine],
        ["jsonl", "application/jsonl"],
        ["sse", "text/event-stream"],
      ]);
      const override = names.get(formats[0]);
      const sizes = params.getAll("pageSize");
      if (sizes.length > 1 || (sizes.length && !/^[1-9][0-9]*$/.test(sizes[0])))
        return { status: 400 };
      const bounded = sizes.length && ["-/list", "-/types", "-/operations"].includes(path);
      if (sizes.length && !bounded) return { status: 400 };
      const candidates = bounded && path === "-/list" ? [...offers, md] : offers;
      if (formats.length && !candidates.includes(override)) return { status: 406 };
      const previous = path === "-/pages/live";
      const fallback = previous ? machine : bounded ? md : undefined;
      // Only explicit Page ranges opt in on initial reads. A URL
      // override selects independently. A continuation already opted in.
      const explicit = accept?.split(",").some((range) => range.trim().split(";q=")[0] === machine);
      const initial = previous || explicit ? candidates : candidates.filter((v) => v !== machine);
      const media =
        override ?? (accept === undefined && fallback ? fallback : choose(initial, accept));
      if (bounded && media === json) return { status: 400 };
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
      const result = request("GET", url);
      if (rev === "old" || rev === "end") {
        assert.equal(result.status, 200);
        assert.deepEqual(result.body, rev === "old" ? old : tomb);
      } else assert.deepEqual(result, { status: 404 });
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
      assert.equal(headers.status, 200);
      assert.equal(headers.version, version);
      assert.deepEqual(request("HEAD", pin, { accept, tag: '"other"' }), headers);
      for (const method of ["GET", "HEAD"]) {
        assert.deepEqual(request(method, pin, hit), { ...headers, status: 304 });
        assert.deepEqual(request(method, pin, { ...hit, allowed: false }), { status: 403 });
      }
      const other = media === json ? md : json;
      const cross = request("HEAD", pin, { ...hit, accept: other });
      assert.equal(cross.status, 200);
      assert.equal(cross.media, other);
      assert.notEqual(cross.tag, headers.tag);
      assert.ok(!Object.hasOwn(cross, "body"));
      assert.deepEqual(actions, before);
    }
    for (const [path, accept, status, media] of [
      ["?format=json", md, 200, json],
      ["-/types", "application/json;q=0,application/jsonl;q=0,text/markdown;q=0,*/*;q=1", 406],
      ["-/list", "application/json;q=0,application/jsonl;q=0,*/*;q=1", 406],
      ["-/list", "application/*", 200, json],
      ["-/list", "application/json;q=0.5,application/jsonl;q=0.1,*/*;q=1", 200, json],
      ["-/list", "application/json;q=0.5,application/jsonl;q=0.1,application/*;q=1", 200, json],
      ["-/changes?epoch=e1&after=42", undefined, 200, "application/jsonl"],
      ["-/list", machine + ";q=0,*/*", 200, json],
      ["-/types", machine, 200, machine],
      ["-/list", machine, 200, machine],
      ["-/list?format=page", json, 200, machine],
      ["-/pages/live", "*/*", 200, machine],
      ["-/pages/live", machine + ";q=0,*/*", 200, md],
      ["-/types?format=json", md, 200, json],
      ["-/types?pageSize=8&format=page", md, 200, machine],
      ["-/operations?pageSize=8&format=markdown", json, 200, md],
      ["-/list?type=Post&body.published=true&pageSize=8&format=markdown", json, 200, md],
      ["-/list?pageSize=8", undefined, 200, md],
      ["-/types?pageSize=8&format=json", md, 400],
      ["-/types?format=json&format=json", md, 400],
      ["-/pages/live?format=page", md, 200, machine],
      ["-/pages/live?format=markdown", json, 200, md],
      ["-/pages/live?format=jsonl", json, 406],
      ["-/changes?format=sse", json, 200, "text/event-stream"],
    ]) {
      const before = actions.slice();
      const probe = request("HEAD", root + path, { accept });
      assert.equal(probe.status, status);
      assert.equal(probe.media, media);
      assert.ok(!Object.hasOwn(probe, "body"));
      assert.deepEqual(actions, before);
      const { body, ...headers } = request("GET", root + path, { accept });
      assert.deepEqual(headers, probe);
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
    const original = structuredClone(data);
    const visible = new Set(["a", "b", "c", "d", "e", "f", "h", "k"]);
    const pages = new Map();
    const tokens = new Map();
    const checked = [];
    const predicate = (v) => {
      assert.ok(visible.has(v.id.id));
      return v.body.hit;
    };
    const list = (url, { enumerate = true, supported = true, match = predicate } = {}) => {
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
      if (result.next !== undefined) {
        const next = new URL(result.next);
        assert.equal(next.origin, new URL(root).origin);
        assert.ok(next.pathname.startsWith(mount + "-/pages/"));
        assert.match(next.pathname.slice((mount + "-/pages/").length), /^[^/]+$/);
        assert.equal(next.username + next.password + next.hash, "");
      }
      url = result.next;
    }
    assert.deepEqual(received, [original[5], original[7], original[10]]);
    assert.ok(checked.every((id) => visible.has(id)));
    const resume = list(start).next;
    assert.ok(resume);
    visible.delete("h");
    assert.deepEqual(list(resume), { items: [data[10]] });
    assert.deepEqual(data, original);
    visible.clear();
    assert.deepEqual(list(start), { items: [] });
  }
};
