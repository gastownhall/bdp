// Executable examples for Protocol §§3.6–3.7 and §§4.2–4.3.
// The opaque continuation table is local to a single authorized walk.
const assert = require("node:assert/strict");

module.exports = (schema, choose) => {
  const json = "application/json";
  const md = "text/markdown";
  const machine = `${json};bdp=page`;
  const version = "0.2.3-rc.8.1.2";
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
      ["-/list", [md, json, "application/jsonl", machine]],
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
      const params = new URLSearchParams(parsed.search.replaceAll("+", "%2B"));
      const system = params.getAll("includeSystem");
      if (
        system.length &&
        (path !== "-/list" || system.length !== 1 || !["true", "false"].includes(system[0]))
      )
        return { status: 400 };
      const rev = params.get("revision");
      const resource = path === "x";
      if (resource && rev === null) return { status: 410 };
      const offers = resource ? [md, json] : offersByPath.get(path);
      if (!offers || (resource && !pins.has(rev))) return { status: 404 };
      const formats = params.getAll("bdp-format");
      if (formats.length > 1 || formats[0] === "") return { status: 400 };
      const names = new Map([
        ["markdown", md],
        ["json", json],
        ["page", machine],
        ["jsonl", "application/jsonl"],
        ["sse", "text/event-stream"],
      ]);
      const override = names.get(formats[0]);
      const sizes = params.getAll("bdp-page-size");
      const badSize = sizes.length > 1 || (sizes.length && !/^[1-9][0-9]*$/.test(sizes[0]));
      const bounded = sizes.length && ["-/list", "-/types", "-/operations"].includes(path);
      if (formats.length && !offers.includes(override)) return { status: 406 };
      const previous = path === "-/pages/live";
      const fallback = previous ? machine : bounded ? md : undefined;
      // Only explicit Page ranges opt in on initial reads. A URL
      // override selects independently. A continuation already opted in.
      const explicit = accept?.split(",").some((range) => range.trim().split(";q=")[0] === machine);
      const initial = previous ? offers : offers.filter((v) => v !== machine);
      if (!previous && explicit && offers.includes(machine)) initial.unshift(machine);
      const media =
        override ?? (accept === undefined && fallback ? fallback : choose(initial, accept));
      if (bounded && ![md, machine, 406].includes(media)) return { status: 400 };
      if (media === 406) return { status: 406 };
      if (badSize || (sizes.length && !bounded)) return { status: 400 };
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
        const read = request("GET", root + "x?revision=" + rev + "&bdp-format=" + format, {
          accept,
        });
        assert.equal(read.media, expected);
        assert.deepEqual(read.body, rev === "old" ? old : tomb);
      }
      assert.equal(request("GET", root + "x", { accept }).status, 410);
    }
    for (const [format, status] of [
      ["jsonl", 406],
      ["", 400],
      ["json&bdp-format=json", 400],
    ]) {
      assert.equal(request("GET", pin + "&bdp-format=" + format).status, status);
    }
    for (const [accept, media] of [
      [undefined, md],
      ["*/*", md],
      [json + ", " + md, md],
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
      ["?bdp-format=json", md, 200, json],
      ["-/list?bdp-page-size=0", "image/png", 406],
      ["-/pages/live", json, 200, machine],
      ["-/pages/unknown", json, 404],
      ["-/types", "application/json;q=0,application/jsonl;q=0,text/markdown;q=0,*/*;q=1", 406],
      ["-/list", undefined, 200, md],
      ["-/list?includeSystem=true", "*/*", 200, md],
      ["-/list?includeSystem=false&bdp-format=json", md, 200, json],
      ["-/list?includeSystem=true&include%53ystem=true", json, 400],
      ["-/list?includeSystem=0", md, 400],
      ["-/types?includeSystem=true", md, 400],
      ["-/operations?includeSystem=true", json, 400],
      ["-/changes?includeSystem=false", undefined, 400],
      ["x?revision=old&includeSystem=true", json, 400],
      ["-/list", "*/*", 200, md],
      ["-/list", "text/html,*/*;q=0.8", 200, md],
      ["-/list", "text/html", 406],
      ["-/list", "text/markdown;q=0,*/*", 200, json],
      ["-/list", "application/json;q=0,application/jsonl;q=0,*/*;q=1", 200, md],
      ["-/list", "application/*", 200, json],
      ["-/list", "application/json;q=0.5,application/jsonl;q=0.1,*/*;q=1", 200, md],
      ["-/list", "application/json;q=0.5,application/jsonl;q=0.1,application/*;q=1", 200, json],
      ["-/changes?epoch=e1&after=42", undefined, 200, "application/jsonl"],
      ["-/list", machine + ";q=0,*/*", 200, md],
      ["-/types", machine, 200, machine],
      ["-/list", machine, 200, machine],
      ["-/list", machine + "," + json, 200, machine],
      ["-/list", machine + ";q=0.5," + md, 200, md],
      ["-/list?bdp-page-size=1", machine + ";q=0.5," + json, 400],
      ["-/list?bdp-format=page", json, 200, machine],
      ["-/pages/live", "*/*", 200, machine],
      ["-/pages/live", machine + ";q=0,*/*", 200, md],
      ["-/types?bdp-format=json", md, 200, json],
      ["-/types?bdp-page-size=8&bdp-format=page", md, 200, machine],
      ["-/operations?bdp-page-size=8&bdp-format=markdown", json, 200, md],
      ["-/list?type=Post&body.published=true&bdp-page-size=8&bdp-format=markdown", json, 200, md],
      ["-/list?bdp-page-size=8", undefined, 200, md],
      ["-/types?bdp-page-size=8&bdp-format=json", md, 400],
      ["-/types?bdp-format=json&bdp-format=json", md, 400],
      ["-/pages/live?bdp-format=page", md, 200, machine],
      ["-/pages/live?bdp-format=markdown", json, 200, md],
      ["-/pages/live?bdp-format=jsonl", json, 406],
      ["-/changes?bdp-format=sse", json, 200, "text/event-stream"],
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

    require("./list.cjs")(schema, root, row, request);
  }
};
