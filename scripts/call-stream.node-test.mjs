import assert from "node:assert/strict";
import { once } from "node:events";
import { readdirSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import test from "node:test";
import Ajv2020 from "ajv/dist/2020.js";
import { probeArrayCall, probeCallRefusal } from "./v02-provider-kit/call-stream.mjs";

test("call and the proposed batch draft require an argument object while reflection keeps parameter declarations", () => {
  const load = (path) =>
    JSON.parse(readFileSync(new URL(`../specs/generated/${path}`, import.meta.url), "utf8"));
  const bundle = load("schema/core.schema.json");
  const core = bundle.$defs;
  const ajv = new Ajv2020({ strict: false, validateFormats: false });
  const valid = ajv.compile({ $defs: core, $ref: "#/$defs/Request" });
  const envelope = { idempotencyKey: "search-7" };
  assert.ok(valid({ ...envelope, arguments: {} }));
  assert.ok(valid({ ...envelope, arguments: { tags: ["bug", "urgent"], limit: null } }));
  assert.ok(!valid(envelope));
  for (const args of [null, [], [{ name: "limit", value: 2 }]]) {
    assert.ok(!valid({ ...envelope, arguments: args }));
  }
  const api = load("openapi/core.openapi.json").components.schemas;
  const stdlib = load("schema/stdlib.schema.json").$defs;
  assert.ok(!("BatchItem" in stdlib) && !("BatchResult" in stdlib));
  const { callables } = load("callables/stdlib.callables.json");
  assert.ok(!callables.some((op) => op.path === "stdlib/batch"));
  const proposed = load("schema/proposed.schema.json").$defs;
  for (const schema of [core.Request, api.Request, proposed.BatchItem]) {
    assert.ok(schema.required.includes("arguments"));
    assert.equal(schema.properties.arguments.type, "object");
    assert.equal(schema.properties.arguments.additionalProperties, true);
  }
  for (const defs of [core, api]) {
    assert.equal(defs.Signature.properties.parameters.type, "array");
    assert.match(defs.Signature.properties.parameters.items.$ref, /\/ParameterDeclaration$/);
  }
});

test("Stdlib reads take scope only from the addressed URL", () => {
  const { callables } = JSON.parse(
    readFileSync(
      new URL("../specs/generated/callables/stdlib.callables.json", import.meta.url),
      "utf8",
    ),
  );
  const expected = {
    query: ["where", "sort", "select", "limit"],
    count: ["where"],
    search: ["text", "where", "mode", "select", "limit"],
  };
  for (const [name, names] of Object.entries(expected)) {
    const op = callables.find((entry) => entry.path === `stdlib/${name}`);
    assert.deepEqual(
      op.parameters.map((p) => p.name),
      names,
      name,
    );
  }
});

test("RC6 retains root graph without draft relationship or alias operations", () => {
  const { callables } = JSON.parse(
    readFileSync(
      new URL("../specs/generated/callables/stdlib.callables.json", import.meta.url),
      "utf8",
    ),
  );
  assert.equal(callables.filter((op) => op.path === "stdlib/graph").length, 1);
  for (const op of callables) {
    assert.doesNotMatch(op.path, /^stdlib\/(relationship|alias)\//);
  }
});

test("Each RC6 operation has one authored package declaration", () => {
  const root = new URL("../specs/src/packages/", import.meta.url);
  const core = ["show", "list", "create", "update", "delete"];
  const stdlib = ["query", "count", "search", "graph"];
  const expected = new Map();
  for (const [pkg, names] of Object.entries({ core, stdlib })) {
    for (const name of names) expected.set(`${pkg}/${name}`, [`${pkg}/${pkg}.lumen.md`]);
  }
  // The first draft placed the five Core commands under Stdlib.
  for (const name of core) expected.set(`stdlib/${name}`, []);
  const declarations = new Map();
  for (const file of readdirSync(root, { recursive: true })) {
    if (!file.endsWith(".lumen.md")) continue;
    const text = readFileSync(new URL(file, root), "utf8");
    for (const [, block] of text.matchAll(/^```lumen!\s*\n([\s\S]*?)^```\s*$/gm)) {
      // Split packages specify bdp.path. The staged catalog uses qualified declarations.
      for (const [, path] of block.matchAll(
        /^\s*(?:---bdp\.path:\s*|(?:(?:readonly|safe|idempotent)\s+)*(?:operation|fn)\s+)((?:core|stdlib)[/.]\w+)(?=\s*(?:\(|$))/gm,
      )) {
        const key = path.replace(".", "/");
        if (!declarations.has(key)) declarations.set(key, []);
        declarations.get(key).push(file.replaceAll("\\", "/"));
      }
    }
  }
  for (const [path, owners] of expected)
    assert.deepEqual(declarations.get(path) ?? [], owners, path);
});

test("Migrated Core and Stdlib operations have no proposed duplicates", () => {
  const load = (path) =>
    JSON.parse(readFileSync(new URL(`../specs/generated/${path}`, import.meta.url), "utf8"));
  const { callables } = load("callables/stdlib.callables.json");
  assert.ok(!callables.some((op) => op.path === "stdlib/showMany"));
  const stdlib = load("schema/stdlib.schema.json").$defs;
  for (const name of ["ShowManyResult", "ShowManyHit", "MissingRef"]) {
    assert.ok(!(name in stdlib));
  }
  const proposed = load("schema/proposed.schema.json").$defs;
  const draft = load("callables/proposed.callables.json").callables;
  const paths = new Set(draft.map((op) => op.path));
  for (const name of [
    "show",
    "list",
    "create",
    "update",
    "delete",
    "query",
    "count",
    "search",
    "graph",
  ]) {
    assert.ok(!paths.has(`stdlib/${name}`), name);
  }
  for (const name of ["ShowResult", "MissingRef", "ShowHit", "ResourceCount", "CountGroup"]) {
    assert.ok(!(name in proposed), name);
  }
  assert.ok(proposed.UpdateOutcome);
  assert.ok(paths.has("issue/update"));
  assert.deepEqual(
    draft.find((op) => op.path === "stdlib/createGraph").metadata.extern.cli.modeOf,
    {
      of: "core/create",
      flag: "graph",
    },
  );
});

// An operation returning Result<[any], string>. No shared wire codec with the probe.
const types = { json: "application/json", jsonl: "application/jsonl", sse: "text/event-stream" };
const request = { arguments: { limit: 2 }, idempotencyKey: "once" };
const success = { kind: "success", value: null };
const failure = { kind: "failure", error: "late" };
const reply = (outcome) => ({ cause: "c", callId: "k", outcome });
const values = [reply(failure), "résumé"];
const problem = (status, code) => ({
  type: `tag:bdp.dev,2026:problem/${code}`,
  title: code,
  status,
  code,
  retry: "never",
});

async function fixture(t, serve) {
  let calls = 0;
  const server = createServer(async (req, res) => {
    calls++;
    assert.equal(req.method, "POST");
    assert.equal(req.url, "/example/-/call");
    let body = "";
    for await (const chunk of req) body += chunk;
    assert.deepEqual(JSON.parse(body), request);
    res.setHeader("Vary", "Accept");
    await serve(req, res);
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => {
    server.close();
    server.closeAllConnections();
    assert.equal(calls, 1, "An interrupted POST must never be reinvoked");
  });
  return `http://127.0.0.1:${server.address().port}/example/-/call`;
}

for (const [status, code] of [
  [415, "unsupported-media-type"],
  [406, "not-acceptable"],
]) {
  test(`array call rejects before dispatch with ${status} ${code}`, async (t) => {
    const url = await fixture(t, (req, res) => {
      const wrongType = req.headers["content-type"] !== types.json;
      const unacceptable = req.headers.accept === "text/plain";
      assert.equal(wrongType, status === 415);
      assert.equal(unacceptable, status === 406);
      res
        .writeHead(status, { "Content-Type": "application/problem+json" })
        .end(JSON.stringify(problem(status, code)));
    });
    await probeCallRefusal(url, { request, status });
  });
}

for (const [accept, format] of [
  [null, "json"],
  ["*/*", "json"],
  ["text/event-stream, application/jsonl", "jsonl"],
  ["application/json;q=0.25, text/event-stream;q=0.9", "sse"],
]) {
  test(`Accept ${accept} selects ${format} from [json, jsonl, sse]`, async (t) => {
    const url = await fixture(t, (req, res) => {
      assert.equal(req.headers["content-type"], "application/json");
      assert.equal(req.headers.accept, accept ?? undefined);
      res.writeHead(200, { "Content-Type": types[format] });
      const done = JSON.stringify(reply(success));
      if (format === "json") res.end(JSON.stringify(reply({ kind: "success", value: [] })));
      if (format === "jsonl") res.end(done);
      if (format === "sse") res.end(`event: reply\ndata: ${done}\n\n`);
    });
    const result = await probeArrayCall(url, { request, format, accept });
    assert.deepEqual(result.items, []);
  });
}

test("JSON returns the entire array in one Reply", async (t) => {
  const url = await fixture(t, (_req, res) => {
    res
      .writeHead(200, { "Content-Type": types.json })
      .end(JSON.stringify(reply({ kind: "success", value: values })));
  });
  assert.deepEqual((await probeArrayCall(url, { request, format: "json" })).items, values);
});

test("a response ignoring the preferred array format fails", async (t) => {
  const url = await fixture(t, (_req, res) => {
    res
      .writeHead(200, { "Content-Type": types.json })
      .end(JSON.stringify(reply({ kind: "success", value: [] })));
  });
  await assert.rejects(
    probeArrayCall(url, {
      request,
      format: "sse",
      accept: "application/json;q=0.1, text/event-stream",
    }),
    /Expected text\/event-stream/,
  );
});

test("a 406 Outcome.fault is not a pre-dispatch refusal", async (t) => {
  const url = await fixture(t, (_req, res) => {
    res
      .writeHead(406, { "Content-Type": types.json })
      .end(JSON.stringify(reply({ kind: "fault", problem: problem(406, "not-acceptable") })));
  });
  await assert.rejects(probeCallRefusal(url, { request, status: 406 }), /application\/problem/);
});

for (const format of ["jsonl", "sse"]) {
  const frame = (value, terminal = false) => {
    const text = JSON.stringify(value);
    if (format === "jsonl") return terminal ? text : `${text}\n`;
    return `${terminal ? "event: reply\r\n" : ""}data: ${text}\r\n\r\n`;
  };
  for (const outcome of [
    success,
    failure,
    { kind: "fault", problem: problem(404, "resource-not-found") },
    { kind: "canceled", reason: "stopped" },
  ]) {
    test(`${format} delivers Reply-shaped data before terminal ${outcome.kind}`, async (t) => {
      // The server cannot settle until the checker observes the first item.
      const first = Promise.withResolvers();
      const url = await fixture(t, async (req, res) => {
        assert.equal(req.headers["content-type"], types.json);
        assert.equal(req.headers.accept, types[format]);
        res.writeHead(200, { "Content-Type": types[format] });
        res.write(frame(values[0]));
        await first.promise;
        const bytes = Buffer.from(frame(values[1]));
        const split = bytes.indexOf(0xc3) + 1;
        res.write(bytes.subarray(0, split));
        await new Promise((resolve) => setImmediate(resolve));
        res.write(bytes.subarray(split));
        if (format === "sse")
          res.write(frame(reply(outcome), true)); // settle without EOF
        else res.end(frame(reply(outcome), true));
      });
      const received = [];
      const result = await probeArrayCall(url, {
        request,
        format,
        timeoutMs: 3000,
        onItem(value) {
          received.push(value);
          first.resolve();
        },
      });
      assert.deepEqual(received, values);
      assert.deepEqual(result, { items: values, reply: reply(outcome) });
    });
  }

  for (const [defect, end, reason] of [
    ["missing settlement", "", /Missing terminal/],
    ["Reply sent as item", frame(reply(success)), /Missing terminal/],
    [
      "non-null terminal value",
      frame(reply({ kind: "success", value: [] }), true),
      /must carry null/,
    ],
    ["malformed terminal", frame({ outcome: success }, true), /required member/],
    ["missing error", frame(reply({ kind: "failure" }), true), /Invalid domain failure/],
    [
      "fault copying delivery status",
      frame(reply({ kind: "fault", problem: problem(200, "resource-not-found") }), true),
      /Invalid late fault status/,
    ],
    ["non-string cancel reason", frame(reply({ kind: "canceled", reason: 1 }), true), /string/],
  ]) {
    test(`${format} rejects ${defect} even after every item`, async (t) => {
      const url = await fixture(t, (_req, res) => {
        res
          .writeHead(200, { "Content-Type": types[format] })
          .end(values.map((v) => frame(v)).join("") + end);
      });
      await assert.rejects(probeArrayCall(url, { request, format }), reason);
    });
  }
  test(`${format} truncation never settles or triggers a retry`, async (t) => {
    const url = await fixture(t, (_req, res) => {
      const body = frame(values[0]) + frame(reply(success), true);
      res.writeHead(200, {
        "Content-Type": types[format],
        Connection: "close",
        "Content-Length": Buffer.byteLength(body),
      });
      // An unlabeled EOF in the middle of the SSE dispatch delimiter is not an event.
      res.end(body.slice(0, -2));
    });
    await assert.rejects(
      probeArrayCall(url, { request, format, timeoutMs: 2000 }),
      /aborted|reset|incomplete/i,
    );
  });
}

test("a non-array success is invalid in the JSON form", async (t) => {
  const url = await fixture(t, (_req, res) => {
    res.writeHead(200, { "Content-Type": types.json }).end(JSON.stringify(reply(success)));
  });
  await assert.rejects(probeArrayCall(url, { request, format: "json" }), /array success/);
});

test("an SSE message needs its final blank line to dispatch", async (t) => {
  const url = await fixture(t, (_req, res) => {
    const terminal = JSON.stringify(reply(success));
    res.writeHead(200, { "Content-Type": types.sse }).end(`event: reply\ndata: ${terminal}\n`);
  });
  await assert.rejects(probeArrayCall(url, { request, format: "sse" }), /Missing terminal/);
});

test("a valid JSONL terminal at connection close alone cannot establish settlement", async (t) => {
  const url = await fixture(t, (_req, res) => {
    res.useChunkedEncodingByDefault = false;
    res.writeHead(200, { "Content-Type": types.jsonl, Connection: "close" });
    res.write(JSON.stringify(reply(success)));
    res.end();
  });
  await assert.rejects(probeArrayCall(url, { request, format: "jsonl" }), /completion framing/);
});

test("a complete JSON value with a truncated HTTP body cannot settle", async (t) => {
  const url = await fixture(t, (_req, res) => {
    const tail = JSON.stringify(reply(success));
    res
      .writeHead(200, {
        "Content-Type": types.jsonl,
        Connection: "close",
        "Content-Length": Buffer.byteLength(tail) + 1,
      })
      .end(tail);
  });
  await assert.rejects(
    probeArrayCall(url, { request, format: "jsonl" }),
    /aborted|reset|incomplete/i,
  );
});
