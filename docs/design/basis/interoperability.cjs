// Offline examples for independently implemented bindings. No network or credentials.
"use strict";
const assert = require("node:assert/strict");
const Ajv = require("ajv/dist/2020.js");

function declarations(validate, protocol) {
  const map = protocol.split("###### [protocol-dependencies]")[1].split("## Contents")[0];
  for (const type of [
    "ServiceDescriptor",
    "Problem",
    "Capabilities",
    "Resource",
    "Page",
    "Request",
    "Reply",
    "ImportProgress",
    "ImportReport",
  ]) {
    assert.ok(map.includes("#" + type.toLowerCase() + ")"), type);
    assert.equal(typeof validate(type), "function");
  }
  const root = {
    version: "0.2.3-rc.8.1.2",
    scope: "urn:example:news",
    authentication: { methods: [{ scheme: "Bearer", flow: "manual" }] },
  };
  const capabilities = {
    scope: {
      storageClasses: ["durable"],
      revisionModel: "unversioned",
      idModel: "permanent",
      provenance: false,
    },
    intrinsics: { show: {}, list: {}, types: {}, operations: {} },
    replyMetadata: [{ name: "traceId", type: { kind: "scalar", of: "string" }, required: true }],
  };
  // The local client knows this one declaration shape. A bare challenge
  // has no successful response metadata. Values stay pending through login.
  for (const mount of ["/", "/v-bdp/"]) {
    const discover = (
      pending,
      reply,
      { descriptor = root, success = capabilities, login = true } = {},
    ) => {
      const log = [mount];
      const state = { log, used: [] };
      if (descriptor.version !== root.version || !validate("ServiceDescriptor")(descriptor))
        return state;
      state.version = descriptor.version;
      const url = mount + "-/capabilities";
      log.push(url, 401);
      if (!login || descriptor.authentication?.methods[0].flow !== "manual") return state;
      log.push(url, 200);
      if (!validate("Capabilities")(success)) return state;
      assert.deepEqual(success.replyMetadata, capabilities.replyMetadata);
      for (const raw of [reply, pending]) {
        if (raw.length !== 1 || typeof JSON.parse(raw[0]) !== "string") return state;
      }
      state.used.push(JSON.parse(pending[0]), JSON.parse(reply[0]));
      return state;
    };
    const ok = ['"root"'],
      declared = ['"caps"'];
    const stop = { version: root.version, log: [mount, mount + "-/capabilities", 401], used: [] };
    const completed = [...stop.log, mount + "-/capabilities", 200];
    assert.deepEqual(discover(ok, declared, { login: false }), stop);
    assert.deepEqual(discover(["not-json"], declared, { login: false }), stop);
    assert.throws(() => discover(["not-json"], declared), SyntaxError);
    assert.deepEqual(discover(ok, declared), { ...stop, log: completed, used: ["root", "caps"] });
    for (const bad of [[], ["null"], ["1"], [...ok, ...ok]]) {
      for (const args of [
        [ok, bad],
        [bad, declared],
      ])
        assert.deepEqual(discover(...args), { ...stop, log: completed });
    }
    assert.deepEqual(discover(ok, declared, { success: { ...capabilities, intrinsics: {} } }), {
      ...stop,
      log: completed,
    });
    assert.deepEqual(discover(ok, declared, { descriptor: { ...root, unexpected: true } }), {
      log: [mount],
      used: [],
    });
  }
  assert.equal(protocol.match(/offer no validators and/g).length, 1);
  assert.ok(
    !protocol.split("###### [login-discovery]")[1].split("###### ")[0].includes("If-None-Match"),
  );
}

function dispatch(validate) {
  // The decoder retains field names after unescaping and before overwriting.
  // Both methods use the same installed identities, independent of path.
  const core = "urn:example:core";
  const members = new Map([
    ["trial/0", {}],
    ["write", { memberName: "save" }],
    ["relocated/i", { packageAuthority: core, memberName: "import" }],
    ["relocated/e", { packageAuthority: core, memberName: "export", safe: true }],
    ["core/import", { packageAuthority: "urn:other", memberName: "import", safe: true }],
  ]);
  const frames = [],
    saved = new Map();
  const parents = new Map([["parent", "cause-7"]]);
  const duplicate = (names) => new Set(names).size !== names.length;
  function call({
    path = "write",
    method = "POST",
    visible = true,
    input = "application/json",
    args = [],
    meta = [],
    request = { arguments: {} },
    mirror = true,
    offered = true,
    size = true,
    keys = false,
  } = {}) {
    if (!visible) return [403];
    const member = members.get(path);
    if (!member) return [404];
    if (
      !member.memberName ||
      (member.packageAuthority === core && ["export", "import"].includes(member.memberName))
    )
      return [405, ""];
    if (method === "GET" && !member.safe) return [405, "POST"];
    if (method === "POST" && input !== "application/json") return [415];
    if (duplicate(args) || !validate("Request")(request)) return [400, "malformed-request"];
    if (duplicate(meta) || !mirror) return [400, "invalid-parameter"];
    if (!offered) return [406];
    if (!size) return [400, "invalid-parameter"];
    const { idempotencyKey: key, calledBy, causedBy } = request;
    if (key && !keys) return [501];
    // One account, same operation and identical retry bytes in this fixture.
    if (key && saved.has(key)) return structuredClone(saved.get(key));
    if (calledBy !== undefined && (causedBy !== undefined || !parents.has(calledBy)))
      return [400, "invalid-parameter"];
    const callId = "c" + frames.length;
    const result = [
      200,
      { callId, cause: parents.get(calledBy) ?? callId, outcome: { kind: "success", value: null } },
    ];
    frames.push(["enter", callId], ["leave", callId]);
    if (key) saved.set(key, structuredClone(result));
    return result;
  }
  const bad = ["a", "a"],
    invalid = [400, "invalid-parameter"],
    malformed = [400, "malformed-request"];
  for (const method of ["GET", "POST"]) {
    for (const path of ["trial/0", "relocated/i", "relocated/e"]) {
      assert.deepEqual(call({ method, path }), [405, ""]);
      assert.deepEqual(call({ method, path, visible: false }), [403]);
    }
    assert.deepEqual(call({ method, path: "unknown" }), [404]);
  }
  for (const [options, result] of [
    [{ method: "GET" }, [405, "POST"]],
    [{ input: "text/plain", args: bad }, [415]],
    [{ args: bad, meta: bad }, malformed],
    [{ meta: bad, offered: false }, invalid],
    [{ mirror: false, offered: false }, invalid],
    [{ size: false, offered: false }, [406]],
    [{ request: { arguments: {}, idempotencyKey: "a.b" } }, malformed],
    [{ request: { arguments: {}, idempotencyKey: "ab" } }, [501]],
    [{ request: { arguments: {}, calledBy: "unknown" } }, invalid],
    [{ request: { arguments: {}, calledBy: "parent", causedBy: "other" } }, invalid],
  ])
    assert.deepEqual(call(options), result);
  assert.deepEqual(frames, []);
  // A local duplicate rejection never reaches the service. Contrast the
  // deliberate malformed request above, which does reach the decoder.
  let sent = 0;
  const submit = (args) => {
    if (duplicate(args)) throw new Error("duplicate argument");
    sent++;
    return call({ args });
  };
  assert.throws(() => submit(bad), /duplicate argument/);
  assert.equal(sent, 0);
  const nested = {
    request: { arguments: {}, calledBy: "parent", idempotencyKey: "child" },
    keys: true,
  };
  const first = call(nested);
  assert.equal(first[1].cause, "cause-7");
  parents.clear();
  assert.deepEqual(call(nested), first);
  assert.equal(frames.length, 2);
  const detached = call({ request: { arguments: {}, causedBy: "cause-7" } });
  assert.equal(detached[1].cause, detached[1].callId);
  assert.notEqual(detached[1].cause, "cause-7");
  for (const [, body] of [first, detached]) {
    assert.ok(validate("Reply")(body));
    assert.deepEqual(body.outcome, { kind: "success", value: null });
    assert.ok(!validate("Reply")({ ...body, outcome: { kind: "success" } }));
  }
  assert.equal(call({ method: "GET", path: "core/import" })[0], 200);
}

function transferControls() {
  for (const mount of ["/", "/v-bdp/"]) {
    const start = new URL(mount + "-/export?limit=1", "https://example.org");
    const next = new URL(start);
    next.searchParams.set("after", "checkpoint");
    const follow = (url) => {
      if (
        url.origin !== start.origin ||
        url.pathname !== start.pathname ||
        url.searchParams.get("after") !== "checkpoint"
      )
        return 400;
      const controls = new URLSearchParams(url.search);
      controls.delete("after");
      return controls.toString() === start.searchParams.toString() ? 200 : 400;
    };
    assert.equal(follow(next), 200);
    assert.equal(follow(new URL("?after=checkpoint", start)), 400);
    next.searchParams.append("history", "false");
    assert.equal(follow(next), 400);
  }
  // Authorized evidence at a destination without local attribution.
  const original = { id: "A", creation: { principals: [], committedAt: "2026-12-24T00:00:00Z" } };
  function restore(retains, preview) {
    const rows = [];
    if (original.creation && !retains) return [501, rows];
    if (!preview) rows.push({ id: original.id, evidence: structuredClone(original.creation) });
    return [200, rows];
  }
  for (const preview of [true, false]) assert.deepEqual(restore(false, preview), [501, []]);
  assert.deepEqual(restore(true, true), [200, []]);
  assert.deepEqual(restore(true, false), [200, [{ id: "A", evidence: original.creation }]]);
}

function schemaDialect(validate) {
  const schema = {
    $defs: { labels: { type: "object", additionalProperties: { type: "string" } } },
    type: "array",
    minItems: 2,
    items: false,
    prefixItems: [{ type: "integer" }, { $ref: "#/$defs/labels", minProperties: 1 }],
  };
  const source = {
    kind: "json-type",
    jsonSchema: { kind: "inline", text: JSON.stringify(schema) },
  };
  // The standalone validator still understands tuples. Reflection refuses
  // the legacy wrapper rather than weakening this constraint to Any.
  assert.ok(!validate("BeadSchema")(source));
  const record = { kind: "record", properties: [] };
  assert.ok(validate("BeadSchema")({ ...record, additionalProperties: { kind: "never" } }));
  assert.ok(!validate("BeadSchema")({ ...record, open: false }));
  assert.ok(!validate("BeadSchema")({ ...record, additionalProperties: source }));
  assert.ok(!validate("BeadSchema")({ ...source, of: "string" }));
  const ajv = new Ajv({ strict: false });
  const accepts = ajv.compile(JSON.parse(source.jsonSchema.text));
  assert.ok(accepts([1, { label: "x" }]));
  for (const invalid of [
    [1, {}],
    [1, { label: 1 }],
    ["1", { label: "x" }],
    [1, { label: "x" }, 3],
  ])
    assert.ok(!accepts(invalid));
  assert.throws(() => ajv.compile({ $ref: "https://example.invalid/schema" }), /resolve reference/);
}

module.exports = (validate, protocol) => {
  declarations(validate, protocol);
  dispatch(validate);
  schemaDialect(validate);
  transferControls();
};
