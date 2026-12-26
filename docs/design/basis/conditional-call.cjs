// Protocol §§3.7 and 5.4. A dedicated newest-eight operation, an injected
// clock and one shared cache. Tags are opaque outside this example.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");

module.exports = (validate) => {
  const posts = ["Z", "A", "M", "D", "E", "F", "G", "H", "I"].map((id) => ({ id, date: 0 }));
  posts.push({ id: "draft", date: 10, draft: true }, { id: "scheduled", date: 20 });
  let now = 0,
    binding = 1,
    dispatches = 0;
  const attempts = [];
  const cache = new Map();
  const path = "posts/newest/-/call?count=8";
  const noStore = { "Cache-Control": "no-store" };
  function origin(
    url,
    {
      method = "GET",
      account = "public",
      workspace = "",
      allowed = true,
      tag,
      outcome,
      stream = false,
    } = {},
  ) {
    attempts.push({ url, tag });
    if (!allowed || (stream && tag)) {
      const status = allowed ? 400 : 403;
      const code = allowed ? "invalid-parameter" : "forbidden";
      const body = {
        status,
        code,
        title: code,
        type: "tag:bdp.dev,2026:problem/" + code,
        retry: allowed ? "never" : "after-state-change",
      };
      assert.ok(validate("Problem")(body));
      return { status, headers: noStore, body };
    }
    const value = posts
      .filter((p) => !p.draft && p.date <= now)
      .sort((a, b) => b.date - a.date)
      .slice(0, 8)
      .map((p) => p.id);
    const result = outcome ?? { kind: "success", value };
    const headers = { ...noStore };
    if (method === "GET" && result.kind === "success") {
      const variant = [url, account, workspace, binding, value];
      headers.ETag = '"' + createHash("sha256").update(JSON.stringify(variant)).digest("hex") + '"';
      headers.Vary = "Accept, BDP-Version, Authorization, BDP-Meta-workspace, BDP-Request-Metadata";
      headers["Cache-Control"] =
        account === "public" && !workspace
          ? "public, max-age=" + (now < 20 ? 20 - now : 20) + ", must-revalidate"
          : "private, no-cache";
      if (headers.ETag === tag) return { status: 304, headers };
    }
    const id = "c" + ++dispatches;
    const reply = { outcome: result, callId: id, cause: id, metadata: { traceId: id } };
    assert.ok(validate("Reply")(reply));
    const status = result.problem?.status ?? (result.kind === "failure" ? 409 : 200);
    if (method === "POST") return { status, headers, body: reply };
    headers["BDP-Call-Id"] =
      headers["BDP-Cause"] =
      headers["BDP-Meta-traceId"] =
        JSON.stringify(id);
    return {
      status,
      headers,
      body: result,
    };
  }
  // Only the public variant is shared here. Never serve stale on an error.
  function shared(url, offline = false) {
    const entry = cache.get(url);
    if (entry && entry.expires > now) return entry.response;
    if (offline) return undefined;
    const response = origin(url, { tag: entry?.response.headers.ETag });
    const age = response.headers["Cache-Control"].match(/^public, max-age=(\d+), must-revalidate$/);
    assert.ok(age);
    const stored = response.status === 304 ? entry.response : response;
    cache.set(url, { response: stored, expires: now + Number(age[1]) });
    return stored;
  }
  for (const mount of ["/", "/blog/"]) {
    const url = "https://example.org" + mount + path;
    now = 0;
    const first = shared(url);
    assert.deepEqual(first.body, {
      kind: "success",
      value: ["Z", "A", "M", "D", "E", "F", "G", "H"],
    });
    const tag = first.headers.ETag;
    const before = dispatches;
    const warm = attempts.length;
    now = 19;
    assert.equal(shared(url), first);
    assert.equal(attempts.length, warm);
    const revalidated = origin(url, { tag });
    assert.deepEqual(attempts.slice(warm), [{ url, tag }]);
    assert.equal(revalidated.status, 304);
    assert.deepEqual(Object.keys(revalidated.headers).sort(), ["Cache-Control", "ETag", "Vary"]);
    assert.ok(!Object.hasOwn(revalidated, "body"));
    for (const options of [{ allowed: false }, { stream: true, tag: "*" }]) {
      const result = origin(url, { tag, ...options });
      assert.equal(result.status, options.stream ? 400 : 403);
      assert.deepEqual(result.headers, noStore);
    }
    assert.equal(dispatches, before);
    const alice = origin(url, { account: "a" });
    const otherMount = mount === "/" ? "/blog/" : "/";
    assert.equal(origin("https://example.org" + otherMount + path, { tag }).status, 200);
    for (const context of [{ account: "b" }, { account: "a", workspace: "changed" }]) {
      const other = origin(url, { tag: alice.headers.ETag, ...context });
      assert.deepEqual(alice.body, other.body);
      assert.notEqual(other.headers.ETag, alice.headers.ETag);
      assert.notEqual(other.headers["BDP-Call-Id"], alice.headers["BDP-Call-Id"]);
      assert.equal(other.headers["Cache-Control"], "private, no-cache");
    }
    const post = origin(url.split("?")[0], { method: "POST" });
    assert.deepEqual(post.body.outcome, first.body);
    assert.deepEqual(post.headers, noStore);
    for (const [outcome, status] of [
      [{ kind: "failure", error: { reason: "unavailable" } }, 409],
      [{ kind: "canceled" }, 200],
      [{ kind: "fault", problem: origin(url, { allowed: false }).body }, 403],
    ]) {
      const result = origin(url, { outcome, tag });
      const posted = origin(url.split("?")[0], { method: "POST", outcome });
      assert.equal(posted.status, status);
      assert.deepEqual(posted.body.outcome, outcome);
      assert.deepEqual(posted.headers, noStore);
      assert.deepEqual(result.body, outcome);
      assert.equal(result.status, status);
      assert.equal(result.headers["Cache-Control"], "no-store");
      assert.equal(result.headers.ETag, undefined);
      for (const name of ["BDP-Call-Id", "BDP-Cause", "BDP-Meta-traceId"])
        assert.equal(typeof JSON.parse(result.headers[name]), "string");
    }
    now = 20;
    assert.equal(shared(url, true), undefined);
    const expired = attempts.length;
    const next = shared(url);
    assert.deepEqual(attempts.slice(expired), [{ url, tag }]);
    assert.equal(next.status, 200);
    assert.notEqual(next.headers.ETag, tag);
    assert.deepEqual(next.body.value, ["scheduled", ...first.body.value.slice(0, 7)]);
    const updated = origin(url.split("?")[0], { method: "POST" });
    assert.deepEqual(updated.body.outcome, next.body);
    assert.deepEqual(updated.headers, noStore);
    binding++;
    const rebound = origin(url, { tag: next.headers.ETag });
    assert.equal(rebound.status, 200);
    assert.notEqual(rebound.headers.ETag, next.headers.ETag);
  }
};
