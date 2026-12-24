// Offline policy example for §3.7 and §3.8. No credential acquisition.
// Identities and permission changes are inputs to the example.
const assert = require("node:assert/strict");
module.exports = (validate, challenge, denied) => {
  const origins = ["https://example.org/", "https://example.org/blog/"];
  const attempts = [];
  const tags = new Map();
  const cache = new Map();
  function inspect(
    base,
    account,
    media,
    { tag, allowed = true, store = true, target = "existing" } = {},
  ) {
    const policy = store ? "private, no-cache" : "private, no-store";
    if (!["alice", "bob"].includes(account))
      return {
        status: 401,
        headers: { "WWW-Authenticate": "Bearer", "Cache-Control": policy },
        body: structuredClone(challenge),
      };
    if (!allowed)
      return { status: 403, headers: { "Cache-Control": policy }, body: structuredClone(denied) };
    attempts.push([base, account, media, target]);
    // A fixture validator for one authorized representation.
    const key = JSON.stringify([base, account, media]);
    if (!tags.has(key)) tags.set(key, '"v' + (tags.size + 1) + '"');
    const etag = tags.get(key);
    const headers = { "Cache-Control": policy, ETag: etag };
    if (tag === etag) return { status: 304, headers };
    return { status: 200, headers, body: [account] };
  }
  for (const base of origins) {
    const start = attempts.length;
    for (const account of [undefined, "invalid"]) {
      for (const target of ["existing", "absent", "retired", "wrong method", "saved result"]) {
        assert.deepEqual(inspect(base, account, "json", { target }), {
          status: 401,
          headers: { "WWW-Authenticate": "Bearer", "Cache-Control": "private, no-cache" },
          body: challenge,
        });
      }
    }
    assert.equal(attempts.length, start);
    for (const account of ["alice", "bob"]) {
      for (const media of ["json", "markdown"]) {
        const key = JSON.stringify([base, account, media]);
        const read = (options) => inspect(base, account, media, options);
        const first = read();
        const tag = first.headers.ETag;
        assert.equal(first.status, 200);
        assert.deepEqual(first.body, [account]);
        assert.ok(tag);
        assert.equal(first.headers["Cache-Control"], "private, no-cache");
        for (const prior of cache.values()) {
          assert.notEqual(prior, tag);
          assert.deepEqual(read({ tag: prior }), first);
        }
        cache.set(key, tag);
        assert.deepEqual(read({ tag }), { status: 304, headers: first.headers });
        assert.deepEqual(read({ store: false }), {
          ...first,
          headers: { ...first.headers, "Cache-Control": "private, no-store" },
        });
        for (const store of [true, false]) {
          const before = attempts.length;
          for (const unauthenticated of [undefined, "invalid"]) {
            assert.deepEqual(inspect(base, unauthenticated, media, { tag, store }), {
              status: 401,
              headers: {
                "WWW-Authenticate": "Bearer",
                "Cache-Control": store ? "private, no-cache" : "private, no-store",
              },
              body: challenge,
            });
          }
          assert.deepEqual(read({ allowed: false, tag, store }), {
            status: 403,
            headers: { "Cache-Control": store ? "private, no-cache" : "private, no-store" },
            body: denied,
          });
          assert.equal(attempts.length, before);
        }
      }
    }
  }
  assert.equal(cache.size, 8);
  assert.ok(validate("Problem")(challenge) && validate("Problem")(denied));
};
