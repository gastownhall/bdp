// Offline contract examples. Version syntax and auth evidence below
// are fixtures. No login, external helper or network access is needed.
const assert = require("node:assert/strict");

module.exports = (validate, choose) => {
  for (const previous of ["0.2.3-rc.8", "0.2.3-rc.8.1", "0.2.3-rc.8.1.1"]) {
    checkBootstrap(validate, choose, previous);
  }
};

function checkBootstrap(validate, choose, previous) {
  const rc = "0.2.3-rc.8.1.2";
  const future = "0.2.4";
  const offers = ["text/markdown", "application/json"];
  const contracts = [rc, future].map((version) => ({
    version,
    spec: "https://example.org/spec/" + version,
  }));
  const manual = { scheme: "Bearer", flow: "manual" };
  const device = {
    scheme: "Bearer",
    flow: "oauth-device",
    issuer: "https://id.example.org",
    clientId: "demo",
  };
  const failure = (status, code, retry = "never") => {
    const body = { type: "tag:bdp.dev,2026:problem/" + code, title: code, status, code, retry };
    assert.ok(validate("Problem")(body));
    return { status, body };
  };
  const calls = [];
  let preferred = future;
  const settled = new Map();
  // One operation, one constant input. Only a protected retry under the
  // original selected contract is exercised here.
  function browser(origin, result) {
    const headers = { ...result.headers, Vary: "Accept, BDP-Version, Origin" };
    if (origin === "https://reader.example.org") {
      headers["Access-Control-Allow-Origin"] = origin;
      headers["Access-Control-Allow-Headers"] = "BDP-Version, Authorization, BDP-Request-Metadata";
      headers["Access-Control-Expose-Headers"] = "BDP-Version, Vary, Content-Type";
    }
    return { ...result, headers };
  }
  // Test representatives of the parsed exact version strings.
  const exact = new Set([rc, previous, future, "0.2.3", "0.2.3-rc.7.1"]);
  function serve(
    base,
    { selectors = [], account, accept, mutation = false, continuation, key, only } = {},
  ) {
    if (selectors.length > 1 || (selectors.length && !exact.has(selectors[0])))
      return failure(400, "invalid-parameter");
    const version = selectors[0] ?? continuation?.version ?? only ?? preferred;
    if (continuation && version !== continuation.version) return failure(400, "invalid-parameter");
    if (only ? version !== only : !contracts.some((v) => v.version === version))
      return failure(406, "unsupported-version");
    const headers = { "BDP-Version": version, Vary: "Accept, BDP-Version" };
    const media = choose(mutation ? ["application/json"] : offers, accept);
    if (media === 406) return { ...failure(406, "not-acceptable"), headers };
    if (continuation) {
      if (account !== continuation.owner)
        return { ...failure(403, "forbidden", "after-state-change"), headers };
      if (continuation.expired) return { ...failure(410, "cursor-expired"), headers };
      return { status: 200, headers, body: { items: [] } };
    }
    if (mutation) {
      const slot = JSON.stringify([base, account, key]);
      if (key && settled.has(slot)) return structuredClone(settled.get(slot));
      calls.push({ base, version });
      const receipt = { status: 200, headers, serial: calls.length };
      if (key) settled.set(slot, structuredClone(receipt));
      return receipt;
    }
    const body = {
      version,
      ...(!only && { supportedVersions: structuredClone(contracts) }),
      scope: "urn:example:posts",
      authentication: { methods: [manual, device] },
      metadata: { "example.org/hint": "public" },
      about: "Read [types](" + base + "-/types).\n",
    };
    if (version === future) body.futureOnly = true;
    return { status: 200, headers: { ...headers, "Content-Type": media }, body };
  }
  // Inspect the shared floor before applying our closed RC8 schema.
  function inventory(body, expected) {
    if (!body || typeof body.version !== "string") return false;
    if (!Object.hasOwn(body, "supportedVersions")) return body.version === expected;
    const available = body.supportedVersions;
    if (!Array.isArray(available)) return false;
    if (
      !available.every(
        (entry) =>
          entry &&
          typeof entry.version === "string" &&
          entry.version.length > 0 &&
          typeof entry.spec === "string" &&
          URL.canParse(entry.spec) &&
          ["https:", "http:"].includes(new URL(entry.spec).protocol),
      )
    )
      return false;
    const versions = new Set(available.map((v) => v.version));
    return (
      available.length === versions.size && versions.has(body.version) && versions.has(expected)
    );
  }
  function connect(get) {
    const advertised = get([]);
    if (advertised.status !== 200) return false;
    const floor = advertised.body;
    if (!inventory(floor, rc)) return false;
    const result = floor.version === rc ? advertised : get([rc]);
    return (
      result.status === 200 &&
      result.headers?.["BDP-Version"] === rc &&
      result.body?.version === rc &&
      inventory(result.body, floor.version) &&
      validate("ServiceDescriptor")(result.body)
    );
  }
  for (const base of ["https://example.org/", "https://example.org/blog/"]) {
    preferred = future;
    const requests = [];
    const get = (selectors) => {
      requests.push(selectors);
      return serve(base, { selectors, accept: "application/json" });
    };
    const initial = serve(base);
    assert.equal(initial.body.version, future);
    assert.equal(initial.headers["BDP-Version"], future);
    assert.ok(!validate("ServiceDescriptor")(initial.body));
    assert.equal(connect(get), true);
    assert.deepEqual(requests, [[], [rc]]);
    const root = serve(base, { selectors: [rc] });
    assert.deepEqual(root.body.supportedVersions, contracts);
    assert.equal(root.body.scope, "urn:example:posts");
    assert.equal(root.body.scope, initial.body.scope);
    assert.equal(root.headers["BDP-Version"], rc);
    assert.deepEqual(root.body.metadata, { "example.org/hint": "public" });
    assert.deepEqual(root.body.authentication.methods, [manual, device]);
    assert.equal(root.headers.Vary, "Accept, BDP-Version");
    assert.equal(root.headers["Content-Type"], "text/markdown");
    assert.equal(root.body.about, "Read [types](" + base + "-/types).\n");
    for (const account of [undefined, "alice", "bob"]) {
      for (const accept of ["*/*", ...offers]) {
        const response = serve(base, { selectors: [rc], account, accept });
        assert.deepEqual(response, {
          ...root,
          headers: {
            ...root.headers,
            "Content-Type": accept === "application/json" ? accept : "text/markdown",
          },
        });
      }
    }
    // A cached descriptor cannot turn an error into a confirmed contract.
    for (const failAt of [1, 2]) {
      const trace = [];
      assert.equal(
        connect((args) => {
          trace.push(args);
          const response = args.length ? root : initial;
          return trace.length === failAt ? { ...response, status: 503 } : response;
        }),
        false,
      );
      assert.deepEqual(trace, failAt === 1 ? [[]] : [[], [rc]]);
    }
    for (const peer of [
      initial,
      { ...root, headers: undefined },
      { ...root, headers: {} },
      { ...root, body: { version: rc } },
      { ...root, body: { version: future, supportedVersions: contracts } },
      { ...root, headers: { "BDP-Version": future } },
      { ...root, body: { ...root.body, futureOnly: true } },
    ])
      assert.equal(
        connect((args) => (args.length ? peer : initial)),
        false,
      );
    assert.equal(
      connect(() => ({ ...root, body: { version: rc } })),
      true,
    );
    for (const list of [
      [contracts[0]],
      [contracts[1]],
      [...contracts, contracts[1]],
      [{ version: rc }, contracts[1]],
      [contracts[0], { version: future, spec: "relative" }],
      [contracts[0], { version: future, spec: "urn:example:spec" }],
      [...contracts, null],
      [],
      null,
    ]) {
      const bad = { ...initial, body: { ...initial.body, supportedVersions: list } };
      assert.equal(
        connect((args) => {
          assert.deepEqual(args, []);
          return bad;
        }),
        false,
      );
      assert.equal(
        connect((args) =>
          args.length ? { ...root, body: { ...root.body, supportedVersions: list } } : initial,
        ),
        false,
      );
    }
    for (const body of [null, {}, { version: "0.2.3" }, { version: rc, supportedVersions: null }])
      assert.equal(
        connect(() => ({ ...root, body })),
        false,
      );
    const start = calls.length;
    // A dual reader picks its supported fallback on the floor. A
    // future-only peer has no contract in common with an RC8 reader.
    const single = serve(base, { only: rc });
    for (const peer of [
      { ...single, headers: {} },
      { ...single, headers: { "BDP-Version": future } },
      { ...single, body: { ...single.body, unexpected: true } },
    ]) {
      const trace = [];
      assert.equal(
        connect((args) => {
          trace.push(args);
          return peer;
        }),
        false,
      );
      assert.deepEqual(trace, [[]]);
    }
    assert.ok(!Object.hasOwn(single.body, "supportedVersions"));
    assert.equal(
      connect(() => single),
      true,
    );
    assert.deepEqual(serve(base, { only: rc, selectors: [rc] }), single);
    assert.equal(
      connect(() => serve(base, { only: future })),
      false,
    );
    const refused = serve(base, { only: rc, selectors: [future], mutation: true });
    assert.equal(refused.status, 406);
    assert.equal(refused.body.code, "unsupported-version");
    assert.equal(calls.length, start);
    // Ruling 66. A shared prerelease prefix does not confirm a contract.
    for (const [only, want] of [
      [previous, rc],
      [rc, previous],
    ]) {
      for (const mutation of [false, true]) {
        const reply = serve(base, { only, selectors: [want], mutation });
        assert.deepEqual(reply, failure(406, "unsupported-version"));
        assert.equal(calls.length, start);
      }
    }
    const allowed = "https://reader.example.org";
    for (const reply of [root, serve(base, { selectors: [rc], accept: "text/plain" })]) {
      const exposed = browser(allowed, reply);
      assert.equal(exposed.headers["Access-Control-Allow-Origin"], allowed);
      assert.equal(exposed.headers["BDP-Version"], rc);
      assert.equal(exposed.headers.Vary, "Accept, BDP-Version, Origin");
      for (const field of ["BDP-Version", "Authorization", "BDP-Request-Metadata"])
        assert.ok(exposed.headers["Access-Control-Allow-Headers"].split(", ").includes(field));
      assert.ok(
        exposed.headers["Access-Control-Expose-Headers"].split(", ").includes("BDP-Version"),
      );
      assert.ok(
        !("Access-Control-Allow-Origin" in browser("https://other.example.org", reply).headers),
      );
    }
    for (const [selectors, accept, status, code] of [
      [[""], undefined, 400, "invalid-parameter"],
      [["0.2"], undefined, 400, "invalid-parameter"],
      [[rc, rc], undefined, 400, "invalid-parameter"],
      [["0.2.3"], undefined, 406, "unsupported-version"],
      [[previous], undefined, 406, "unsupported-version"],
      [["0.2.3-rc.7.1"], undefined, 406, "unsupported-version"],
      [[rc], "text/plain", 406, "not-acceptable"],
    ]) {
      const result = serve(base, { selectors, accept, mutation: true });
      assert.equal(result.status, status);
      assert.deepEqual(result.body, {
        type: "tag:bdp.dev,2026:problem/" + code,
        title: code,
        code,
        status,
        retry: "never",
      });
      if (code === "not-acceptable") assert.equal(result.headers["BDP-Version"], rc);
      assert.equal(calls.length, start);
    }
    const request = { selectors: [rc], account: "alice", key: "saved", mutation: true };
    const success = serve(base, request);
    assert.equal(success.serial, start + 1);
    assert.equal(success.status, 200);
    assert.equal(success.headers["BDP-Version"], rc);
    const bob = { ...request, account: "bob" };
    const independent = serve(base, bob);
    assert.deepEqual(independent, { ...success, serial: start + 2 });
    const receipts = structuredClone(settled);
    const effects = structuredClone(calls);
    const continuation = { version: rc, owner: "alice" };
    for (const current of [rc, future]) {
      preferred = current;
      assert.equal(serve(base).body.version, current);
      assert.deepEqual(serve(base, bob), independent);
      assert.deepEqual(settled, receipts);
      assert.deepEqual(calls, effects);
      assert.deepEqual(serve(base, request), success);
      assert.deepEqual(settled, receipts);
      assert.deepEqual(calls, effects);
      for (const selectors of [[], [rc]]) {
        const result = serve(base, { continuation, selectors, account: "alice" });
        assert.equal(result.status, 200);
        assert.equal(result.headers["BDP-Version"], rc);
        assert.equal(result.headers.Vary, "Accept, BDP-Version");
        assert.deepEqual(settled, receipts);
        assert.deepEqual(calls, effects);
        assert.deepEqual(result.body, { items: [] });
      }
      for (const [options, status, code, retry] of [
        [{ selectors: [future] }, 400, "invalid-parameter", "never"],
        [{ account: "bob" }, 403, "forbidden", "after-state-change"],
        [{ continuation: { ...continuation, expired: true } }, 410, "cursor-expired", "never"],
      ]) {
        const refusal = serve(base, { continuation, account: "alice", ...options });
        assert.equal(refusal.status, status);
        assert.deepEqual(refusal.body, {
          type: "tag:bdp.dev,2026:problem/" + code,
          title: code,
          status,
          code,
          retry,
        });
        if (status !== 400) {
          assert.equal(refusal.headers["BDP-Version"], rc);
          assert.equal(refusal.headers.Vary, "Accept, BDP-Version");
        }
        assert.deepEqual(settled, receipts);
        assert.deepEqual(calls, effects);
      }
    }
    assert.deepEqual(calls.slice(start), [
      { base, version: rc },
      { base, version: rc },
    ]);
    // Old default with an explicit successor offer. Keep both versions
    // advertised on confirmation. A failed confirmation permits no Call.
    const versions = [previous, rc].map((version) => ({
      version,
      spec: "https://example.org/spec/" + version,
    }));
    const descriptor = (version) => ({
      status: 200,
      headers: { "BDP-Version": version },
      body: { version, supportedVersions: versions },
    });
    for (const [first, confirmation, expected] of [
      [descriptor(rc), null, true],
      [descriptor(previous), descriptor(rc), true],
      [serve(base, { only: previous }), null, false],
      [descriptor(previous), descriptor(previous), false],
      [descriptor(previous), { ...descriptor(rc), headers: descriptor(previous).headers }, false],
      [descriptor(previous), { ...descriptor(rc), body: descriptor(previous).body }, false],
      [descriptor(previous), failure(406, "unsupported-version"), false],
    ]) {
      const trace = [];
      const confirmed = connect((selectors) => {
        trace.push(["GET", base, ...selectors]);
        return selectors.length ? confirmation : first;
      });
      const before = calls.length;
      if (confirmed) {
        const reply = serve(base, { selectors: [rc], mutation: true });
        assert.equal(reply.status, 200);
        trace.push(["POST", base + "actions/edit/-/call", reply.headers["BDP-Version"]]);
      }
      assert.deepEqual(calls.slice(before), expected ? [{ base, version: rc }] : []);
      const wanted = [["GET", base]];
      if (confirmation) wanted.push(["GET", base, rc]);
      if (expected) wanted.push(["POST", base + "actions/edit/-/call", rc]);
      assert.deepEqual(trace, wanted);
    }
  }
}
