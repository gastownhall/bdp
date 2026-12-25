// Offline report-only pilot. One application exchange per case. Discovery,
// transport integrity and state provenance must be checked by the caller.
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

const commit = "1c7028fbfde50e91fbf6fc229211ce3976f7cb80";
const link = (file, lines) =>
  `https://github.com/gastownhall/bdp/blob/${commit}/specs/src/${file}.lumen.md#L${lines}`;
const core = (lines) => link("packages/core/core", lines);
const protocol = (lines) => link("protocol", lines);
const command = "node conformance/rc8-client/revision-wire.mjs";

// This matrix assumes one visible live resource, revision support, no
// dependents, and installed operations at these addresses. A different
// installation needs its own independently verified route inputs.
export function* contrasts(mount) {
  for (const route of ["point", "show-get", "show-post"]) {
    for (const variant of ["head", "pin"]) yield { mount, route, variant };
  }
  for (const route of ["update", "preview", "delete"]) {
    for (const guard of [false, true]) {
      for (const variant of ["omit", "null", "string"]) yield { mount, route, variant, guard };
    }
    yield { mount, route, variant: "stale", guard: true };
  }
}

function contract({ mount, route, variant, guard }, seed) {
  const { id, rev } = seed;
  const read = ["head", "pin"].includes(variant);
  const pin = variant === "pin";
  const target = { id };
  if (pin || variant === "string") target.rev = rev;
  if (variant === "null") target.rev = null;
  const refused = ["string", "null"].includes(variant);
  const status = refused ? 400 : variant === "stale" ? 412 : 200;
  const post = route !== "point" && route !== "show-get";
  const member = read ? "show" : route === "preview" ? "delete" : route;
  const args = { target };
  if (guard) args.ifRevision = variant === "stale" ? "different" : rev;
  if (!read) {
    if (route === "update") args.body = { kind: "merge", value: { title: "edited" } };
    else args.dryRun = route === "preview";
  }
  // The fixed corpus uses plain ASCII IDs and revision tokens.
  const base = `${mount}/sys/packages/core/${member}/-/call`;
  const path =
    route === "point"
      ? `${mount}/${id}${pin ? `?revision=${rev}` : ""}`
      : post
        ? base
        : `${base}?target=${encodeURIComponent(pin ? `${id}@${rev}` : id)}`;
  return {
    request: post ? { method: "POST", path, arguments: args } : { method: "GET", path },
    status,
    arm: refused ? "bare" : route === "point" ? "resource" : post ? "reply" : "outcome",
    dispatches: refused || route === "point" ? 0 : 1,
    changed: status === 200 && !read && route !== "preview",
  };
}

function problem(value, code, status, retry) {
  assert.equal(value.status, status);
  assert.equal(value.type, `tag:bdp.dev,2026:problem/${code}`);
  assert.equal(value.code, code);
  assert.equal(value.retry, retry);
}

// Supply ordered attempts including fallbacks. Headers are lower-case
// multimaps. Never manufacture a dispatch count from the response shape.
export function grade(c, seed, trace) {
  assert.match(seed.id, /^[a-z0-9-]+$/i);
  assert.match(seed.rev, /^[a-z0-9-]+$/i);
  assert.notEqual(seed.rev, "different");
  const expected = contract(c, seed);
  assert.deepEqual(trace.requests, [expected.request], "application request");
  const { status, headers, body } = trace.response;
  assert.equal(status, expected.status, "HTTP status");
  const bare = expected.arm === "bare";
  assert.deepEqual(headers["content-type"], [
    bare ? "application/problem+json" : "application/json",
  ]);
  let outcome;
  if (bare) {
    problem(body, "invalid-parameter", 400, "never");
    for (const k of ["outcome", "callId", "cause"]) assert(!Object.hasOwn(body, k), k);
    for (const k of ["bdp-call-id", "bdp-cause"]) assert(!Object.hasOwn(headers, k), k);
  } else if (expected.arm === "outcome") {
    for (const k of ["bdp-call-id", "bdp-cause"]) {
      assert.equal(headers[k]?.length, 1);
      const id = JSON.parse(headers[k][0]);
      assert(typeof id === "string" && id.length > 0);
    }
    outcome = body;
  } else if (expected.arm === "reply") {
    for (const k of ["callId", "cause"]) assert(typeof body[k] === "string" && body[k].length > 0);
    outcome = body.outcome;
  }
  if (!bare) {
    if (expected.arm !== "resource")
      assert.equal(outcome.kind, status === 412 ? "fault" : "success");
    if (status === 412) problem(outcome.problem, "revision-mismatch", 412, "after-state-change");
    else {
      const value = expected.arm === "resource" ? body : outcome.value;
      if (c.route === "preview" || c.route === "delete") {
        assert.equal(value.dryRun, c.route === "preview");
        assert.equal(value.cascadeRequired, false);
        assert.equal(value.affected.length, 1);
        const [ref] = value.affected;
        assert.equal(ref.id, seed.id);
        if (value.dryRun) assert(!Object.hasOwn(ref, "rev"));
        else assert(typeof ref.rev === "string" && ref.rev.length > 0 && ref.rev !== seed.rev);
      } else {
        assert.equal(value.id.id, seed.id);
        if (c.route === "update") {
          assert.equal(value.body.title, "edited");
          assert(
            typeof value.id.rev === "string" &&
              value.id.rev.length > 0 &&
              value.id.rev !== seed.rev,
          );
        } else assert.equal(value.id.rev, seed.rev, "resolved revision");
      }
    }
  }
  const result = { wire: "passed" };
  for (const key of ["dispatches", "changed"]) {
    if (trace[key] === undefined) result[key] = "blocked";
    else {
      assert.equal(trace[key], expected[key], key);
      result[key] = "passed";
    }
  }
  return result;
}

// Fixed examples independent of the grader. The two observations below
// stand in for dispatch instrumentation and a durable state comparison.
function example({ route, mount, variant, guard }) {
  const id = "n";
  const rev = variant === "pin" ? "r6" : "r7";
  const seed = { id, rev };
  const headers = { "content-type": ["application/json"] };
  const path = `${mount}/sys/packages/core/`;
  const resource = { id: { id, rev }, type: "note", body: { title: "before" } };
  let request,
    body,
    status = 200,
    dispatches = 1,
    changed = false;
  function reply(value) {
    return { callId: "c7", cause: "c7", outcome: { kind: "success", value } };
  }
  if (route === "point") {
    request = { method: "GET", path: mount + (variant === "pin" ? "/n?revision=r6" : "/n") };
    body = resource;
    dispatches = 0;
  } else if (route === "show-get") {
    request = {
      method: "GET",
      path: `${path}show/-/call?target=${variant === "pin" ? "n%40r6" : "n"}`,
    };
    headers["bdp-call-id"] = ['"c7"'];
    headers["bdp-cause"] = ['"c7"'];
    body = { kind: "success", value: resource };
  } else if (route === "show-post") {
    request = {
      method: "POST",
      path: `${path}show/-/call`,
      arguments: { target: variant === "pin" ? { id, rev } : { id } },
    };
    body = reply(resource);
  } else {
    const update = route === "update";
    const preview = route === "preview";
    const target = { id };
    const args = update
      ? { target, body: { kind: "merge", value: { title: "edited" } } }
      : { target, dryRun: preview };
    request = {
      method: "POST",
      path: `${path + (update ? "update" : "delete")}/-/call`,
      arguments: args,
    };
    if (guard) args.ifRevision = "r7";
    switch (variant) {
      case "null":
      case "string":
        target.rev = variant === "null" ? null : "r7";
        headers["content-type"] = ["application/problem+json"];
        status = 400;
        dispatches = 0;
        body = {
          status: 400,
          code: "invalid-parameter",
          retry: "never",
          title: "Invalid parameter",
          type: "tag:bdp.dev,2026:problem/invalid-parameter",
        };
        break;
      case "stale":
        args.ifRevision = "different";
        status = 412;
        body = {
          callId: "c7",
          cause: "c7",
          outcome: {
            kind: "fault",
            problem: {
              status: 412,
              code: "revision-mismatch",
              retry: "after-state-change",
              title: "Revision mismatch",
              type: "tag:bdp.dev,2026:problem/revision-mismatch",
            },
          },
        };
        break;
      case "omit":
        changed = !preview;
        body = reply(
          update
            ? { id: { id, rev: "r8" }, type: "note", body: { title: "edited" } }
            : {
                dryRun: preview,
                affected: [preview ? { id } : { id, rev: "r8" }],
                cascadeRequired: false,
              },
        );
        break;
    }
  }
  return {
    seed,
    trace: { requests: [request], response: { status, headers, body }, dispatches, changed },
  };
}

function exercise(c) {
  const { seed, trace } = example(c);
  assert.deepEqual(grade(c, seed, trace), {
    wire: "passed",
    dispatches: "passed",
    changed: "passed",
  });
  const { dispatches, changed, ...wire } = trace;
  assert.deepEqual(grade(c, seed, wire), {
    wire: "passed",
    dispatches: "blocked",
    changed: "blocked",
  });
  const detected = [];
  function reject(name, alter) {
    const copy = structuredClone(trace);
    alter(copy);
    assert.throws(() => grade(c, seed, copy), assert.AssertionError, name);
    detected.push(name);
  }
  reject("status", (t) => {
    t.response.status = t.response.status === 200 ? 400 : 200;
  });
  reject("retry", (t) => t.requests.push(t.requests[0]));
  reject("dispatch", (t) => {
    t.dispatches++;
  });
  reject("effect", (t) => {
    t.changed = !changed;
  });
  reject("path", (t) => {
    t.requests[0].path += "/other";
  });
  if (c.route === "show-get")
    reject("repeated correlation", (t) => t.response.headers["bdp-call-id"].push('"c7"'));
  if (trace.requests[0].method === "POST" && dispatches === 1)
    reject("missing correlation", (t) => {
      delete t.response.body.callId;
    });
  if (c.guard)
    reject("lost guard", (t) => {
      delete t.requests[0].arguments.ifRevision;
    });
  if (dispatches === 0 && c.route !== "point") {
    reject("correlated refusal", (t) => {
      t.response.headers["bdp-call-id"] = ['"c7"'];
    });
    reject("fault envelope", (t) => {
      t.response.body.outcome = { kind: "fault" };
    });
    reject("stripped revision", (t) => {
      delete t.requests[0].arguments.target.rev;
    });
  } else if (c.variant === "pin") {
    reject("substituted head", (t) => {
      const b = t.response.body;
      const value = c.route === "point" ? b : c.route === "show-get" ? b.value : b.outcome.value;
      value.id.rev = "r7";
    });
  } else if (c.variant === "omit") {
    reject("returned revision", (t) => {
      const value = t.response.body.outcome.value;
      if (c.route === "update") value.id.rev = seed.rev;
      else if (c.route === "delete") delete value.affected[0].rev;
      else value.affected[0].rev = seed.rev;
    });
    reject("null accepted", (t) => {
      t.requests[0].arguments.target.rev = null;
    });
  }
  const point = c.route === "point";
  const read = point || c.route.startsWith("show");
  const clauses = read
    ? [
        core("148-L156"),
        point ? core("220-L226") : protocol("2043-L2049"),
        point ? protocol("1244") : protocol("2283-L2290"),
      ]
    : [
        link("packages/core/wire", "129-L137"),
        core("627-L635"),
        protocol("1945-L1947"),
        protocol("2043-L2049"),
        c.route === "update" ? core("835-L842") : core("996-L1003"),
        protocol("2283-L2290"),
        protocol(
          trace.response.status === 200
            ? "1906-L1908"
            : trace.response.status === 412
              ? "742"
              : "730",
        ),
      ];
  if (!read && c.route !== "update") clauses.push(core("1055-L1057"));
  if (c.route === "show-get") clauses.push(protocol("1825-L1843"));
  const expected = contract(c, seed);
  return {
    id: [
      "wire",
      "1329",
      c.mount ? "mounted" : "root",
      c.route,
      c.variant,
      c.guard ? "guard" : "plain",
    ].join("."),
    issue: 1329,
    clause: clauses,
    layer: "wire",
    owner: "Connie",
    command,
    requiredCapabilities: [
      "versioned",
      ...(point ? [] : [read ? "show" : c.route === "preview" ? "delete" : c.route]),
      ...(c.guard ? ["ifRevision"] : []),
    ],
    expected,
    evidence: {
      inputs: { source: commit, fixture: c, seed },
      verdict: "passed",
      observations: { scope: "offline example", ...trace, detected },
      references: ["https://github.com/gastownhall/bdp/issues/1329"],
    },
  };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const rows = ["", "/v-bdp"].flatMap((mount) => Array.from(contrasts(mount), exercise));
  assert.equal(rows.length, 54);
  assert.equal(new Set(rows.map((row) => row.id)).size, rows.length);
  for (const row of rows) console.log(JSON.stringify(row));
}
