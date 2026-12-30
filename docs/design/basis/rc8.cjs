// Executable protocol examples. Neither a provider nor a client adapter.
const assert = require("node:assert/strict");

module.exports = (validate) => {
  const machine = "application/json;bdp=page";
  const json = "application/json";
  const md = "text/markdown";
  const media = {
    page: machine,
    markdown: md,
    json,
    sse: "text/event-stream",
    jsonl: "application/jsonl",
  };
  const scope = "urn:example:archive";
  const version = "0.2.3-rc.8.1.3";
  const successor = "0.2.4";
  const root = {
    version,
    scope,
    supportedVersions: [version, successor].map((v) => ({
      version: v,
      spec: "https://example.org/spec/" + v,
    })),
  };
  function confirm(want, header, doc) {
    if (doc.version !== want || header !== want || !validate("ServiceDescriptor")(doc))
      return false;
    if (!doc.supportedVersions) return true;
    const set = new Set(doc.supportedVersions.map((entry) => entry.version));
    return set.size === doc.supportedVersions.length && set.has(want);
  }
  assert.ok(confirm(version, version, root));
  assert.ok(!confirm(version, undefined, root));
  assert.ok(!confirm(version, version, { ...root, version: successor }));
  assert.ok(
    !confirm(version, version, { ...root, supportedVersions: root.supportedVersions.slice(1) }),
  );
  assert.ok(
    !confirm(version, version, {
      ...root,
      supportedVersions: root.supportedVersions.concat(root.supportedVersions),
    }),
  );
  const choose = require("./discovery.cjs").choose;
  const deliveries = [];
  const dispatches = [];
  const frames = [];
  const receipts = new Map();
  // Each call delivery below issues its own opaque URLs. Store whole
  // remaining pages, so GET resumes the actual delivery after a retry.
  const tails = new Map();
  function paginate(values, count) {
    assert.ok(Number.isSafeInteger(count) && count > 0);
    const first = { items: structuredClone(values.slice(0, count)) };
    let previous = first;
    for (let i = count; i < values.length; i += count) {
      previous.next = "https://example.org/-/pages/t" + (tails.size + 1);
      const page = { items: structuredClone(values.slice(i, i + count)) };
      tails.set(previous.next, page);
      previous = page;
    }
    return first;
  }
  function resume(url, permitted = true) {
    if (!permitted) return 403;
    if (!tails.has(url)) return 404;
    const page = structuredClone(tails.get(url));
    assert.ok(validate("Page")(page));
    return page;
  }
  assert.equal(resume("https://example.org/-/pages/unissued"), 404);
  const attempts = [];
  // Inputs below are already parsed media preferences for the five fixture offers.
  function call({
    wanted,
    accepted,
    input = json,
    size,
    slot = "sequence",
    boundedStream = false,
    items = [],
    safe = false,
    outcome = "success",
    opened = false,
    key,
    pause,
    address = "actions/report",
  }) {
    if (input !== json) return 415;
    // Parsed names and simple weighted media ranges, as in the GET fixture.
    const ranges = accepted?.split(",").map((part) => part.trim().split(";q=")[0]);
    const optIn = ranges?.includes(machine);
    const constrained = accepted !== undefined && accepted !== "*/*";
    if (
      wanted &&
      constrained &&
      ((wanted === "page" && !optIn) || choose([media[wanted]], accepted) === 406)
    )
      return 400;
    const offers =
      slot === "stream"
        ? [media.jsonl, media.sse]
        : slot === "array"
          ? [json, md]
          : [json, md, media.jsonl, media.sse];
    if (optIn && slot !== "array" && (slot !== "stream" || boundedStream)) offers.unshift(machine);
    if (slot === "stream" && boundedStream && size !== undefined) offers.push(md);
    const picked = accepted === undefined ? offers[0] : choose(offers, accepted);
    if (!wanted && picked === 406) return 406;
    const format = wanted ?? Object.keys(media).find((key) => media[key] === picked);
    if (slot === "array" && !offers.includes(media[format])) return 406;
    const paged = format === "page" || (format === "markdown" && size !== undefined);
    if (
      slot === "stream" &&
      (format === "json" || (format === "markdown" && !paged) || (paged && !boundedStream))
    )
      return 406;
    if (
      size !== undefined &&
      (typeof size !== "string" || !/^[1-9][0-9]*$/.test(size) || slot === "array")
    )
      return 400;
    if (size !== undefined && !["markdown", "page"].includes(format)) return 400;
    if (size !== undefined && format === "markdown" && !wanted && !ranges?.includes(md)) return 400;
    const request = {
      arguments: {},
      ...(wanted ? { outputFormat: wanted } : {}),
      ...(key ? { idempotencyKey: key } : {}),
    };
    assert.ok(validate("Request")(request));
    attempts.push(structuredClone(request));
    // Fixed caller, operation and arguments. For this sequence the only
    // changing input on retry is the delivery preference.
    const saved = key && receipts.get(key);
    const result = saved ? saved.outcome.value : items;
    if (paged && outcome === "success") {
      // Clamp before narrowing to a machine integer. This offer defaults
      // to two items and has a maximum of three per delivery.
      const amount = BigInt(size ?? "2");
      const count = amount > 3n ? 3 : Number(amount);
      const page = paginate(result, count);
      assert.ok(validate("Page")(page));
      deliveries.push(page);
    }
    if (saved) return { format, reply: structuredClone(saved) };
    dispatches.push(request);
    // Safe calls emit no frames. The other examples use unspecified
    // operations with an explicit page offer, independent of Core List.
    const status = outcome === "failure" && !opened ? 409 : 200;
    if (safe) return status;
    const common = {
      epoch: "e7",
      at: "2026-12-23T12:00:00Z",
      callId: "c" + dispatches.length,
      cause: "caller",
    };
    const actual = outcome === "success" || opened ? format : "json";
    const enter = {
      ...common,
      kind: "call-enter",
      ordinal: frames.length + 1,
      outputFormat: format,
      operation: { id: address },
    };
    const streamed = actual === "jsonl" || actual === "sse";
    const leave = {
      ...common,
      kind: "call-leave",
      ordinal: frames.length + 2,
      outputFormat: actual,
      ...(streamed ? { streamed: true } : {}),
      outcome:
        outcome === "success"
          ? { kind: "success", value: streamed ? null : items }
          : outcome === "canceled"
            ? { kind: "canceled" }
            : { kind: "failure", error: "declined" },
    };
    assert.ok(validate("ChangeEvent")(enter));
    frames.push(enter);
    function settle() {
      assert.ok(validate("ChangeEvent")(leave));
      frames.push(leave);
      if (key) {
        const reply = { callId: leave.callId, cause: leave.cause, outcome: leave.outcome };
        assert.ok(validate("Reply")(reply));
        receipts.set(key, structuredClone(reply));
      }
      return status;
    }
    if (pause) return settle;
    return settle();
  }
  for (const [input, status] of [
    [{ wanted: "page", accepted: json }, 400],
    [{ wanted: "page", accepted: "application/*" }, 400],
    [{ wanted: "page", accepted: machine + ";q=0, */*" }, 400],
    [{ wanted: "json", accepted: json + ";q=0, application/*" }, 400],
    [{ wanted: "markdown", accepted: md + ";q=0, */*" }, 400],
    [{ wanted: "page", accepted: json, input: "text/plain" }, 415],
    [{ wanted: "json", size: "4" }, 400],
    [{ wanted: "page", size: "0" }, 400],
    [{ wanted: "page", slot: "array" }, 406],
    [{ wanted: "page", slot: "stream" }, 406],
    [{ wanted: "json", slot: "stream" }, 406],
    [{ accepted: json, slot: "stream", boundedStream: true }, 406],
    [{ accepted: md, slot: "stream", boundedStream: true }, 406],
    [{ accepted: md, size: "1", slot: "stream" }, 406],
    [{ size: "2" }, 400],
    [{ accepted: machine, size: ["1", "2"] }, 400],
    [{ accepted: "image/png" }, 406],
    [{ accepted: machine, slot: "array", size: "1" }, 406],
    [{ wanted: "page", accepted: machine, slot: "array", size: "0" }, 406],
    [{ wanted: "page", accepted: json, slot: "array", size: "0" }, 400],
    [{ accepted: "text/*", size: "1" }, 400],
    [{ size: "-1", accepted: machine }, 400],
  ])
    assert.equal(call(input), status);
  assert.equal(dispatches.length, 0);
  for (const wanted of ["jsonl", "sse"]) {
    const slot = "array";
    assert.equal(call({ slot, accepted: media[wanted] }), 406);
    assert.equal(call({ slot, wanted, accepted: json }), 400);
    for (const accepted of [media[wanted], undefined, "*/*"])
      assert.equal(call({ slot, wanted, accepted, key: "unavailable" }), 406);
  }
  assert.deepEqual(
    { dispatches, attempts, frames, deliveries, receipts, tails },
    {
      dispatches: [],
      attempts: [],
      frames: [],
      deliveries: [],
      receipts: new Map(),
      tails: new Map(),
    },
  );
  assert.equal(call({}), 200);
  assert.equal(call({ wanted: "markdown", accepted: md, outcome: "failure" }), 409);
  assert.equal(call({ wanted: "jsonl", slot: "stream", opened: true, outcome: "failure" }), 200);
  assert.equal(call({ wanted: "page", accepted: machine, size: "8" }), 200);
  assert.deepEqual(dispatches, [
    { arguments: {} },
    { arguments: {}, outputFormat: "markdown" },
    { arguments: {}, outputFormat: "jsonl" },
    { arguments: {}, outputFormat: "page" },
  ]);
  for (const [index, entry, actual, outcome] of [
    [0, "json", "json", { kind: "success", value: [] }],
    [1, "markdown", "json", { kind: "failure", error: "declined" }],
    [2, "jsonl", "jsonl", { kind: "failure", error: "declined" }],
    [3, "page", "page", { kind: "success", value: [] }],
  ]) {
    const common = {
      epoch: "e7",
      at: "2026-12-23T12:00:00Z",
      cause: "caller",
      callId: "c" + (index + 1),
    };
    assert.deepEqual(frames.slice(2 * index, 2 * index + 2), [
      {
        ...common,
        kind: "call-enter",
        ordinal: 2 * index + 1,
        operation: { id: "actions/report" },
        outputFormat: entry,
      },
      {
        ...common,
        kind: "call-leave",
        ordinal: 2 * index + 2,
        outputFormat: actual,
        outcome,
        ...(index === 2 && { streamed: true }),
      },
    ]);
  }
  const before = structuredClone(frames);
  for (const mount of ["/", "/blog/"]) {
    const base = "https://example.org" + mount;
    const link = (i, format) => base + "-/pages/" + i + "-" + format;
    // Both variants of one position can be retried after the server changes defaults.
    const get = (url, offer, selected, allowed = true) => {
      if (!allowed) return 403;
      if (selected && selected !== version) return 400;
      const token = url.slice((base + "-/pages/").length);
      const [i, previous] = token.split("-");
      const format = offer ?? previous;
      return { format, version, items: [], ...(i === "1" ? { next: link("2", format) } : {}) };
    };
    const start = link("1", "page");
    const a = get(start, "markdown"),
      b = get(start);
    assert.equal(get(start, undefined, successor), 400);
    assert.equal(get(start, undefined, version, false), 403);
    for (const branch of [a, b, b, a]) {
      assert.ok(validate("Page")({ items: branch.items, next: branch.next }));
      assert.deepEqual(get(branch.next), { items: [], version, format: branch.format });
    }
    // A selective List must pass empty scan windows before applying a result limit.
    const ids = Array.from({ length: 10001 }, (_, i) => i);
    const page = (match) => ({ items: ids.filter(match).slice(0, 1) });
    assert.deepEqual(
      page((i) => i === 10000),
      { items: [10000] },
    );
    assert.deepEqual(
      page(() => false),
      { items: [] },
    );
  }
  assert.deepEqual(frames, before);
  assert.deepEqual(
    frames.map((e) => e.outputFormat),
    ["json", "json", "markdown", "json", "jsonl", "jsonl", "page", "page"],
  );
  assert.equal(dispatches.length, 4);
  assert.equal(frames[5].streamed, true);
  assert.deepEqual(frames[5].outcome, { kind: "failure", error: "declined" });
  assert.equal(call({ safe: true, accepted: machine }), 200);
  assert.deepEqual(frames, before);

  for (const [wanted, accepted, resolved] of [
    ["markdown", md + ";q=0.1, " + json, "markdown"],
    ["page", machine + ";q=0.1, " + json, "page"],
    ["page", "*/*", "page"],
    ["page", undefined, "page"],
    [undefined, "*/*", "json"],
    [undefined, "application/*", "json"],
    [undefined, machine + ";q=0, " + json, "json"],
    [undefined, json + ";q=0.1, " + machine, "page"],
    [undefined, json + ", " + machine, "page"],
    [undefined, json + ";q=0.1, " + md, "markdown"],
  ]) {
    const count = dispatches.length;
    assert.equal(call({ wanted, accepted }), 200);
    assert.deepEqual(dispatches.slice(count), [
      wanted ? { arguments: {}, outputFormat: wanted } : { arguments: {} },
    ]);
    assert.equal(frames.at(-2).outputFormat, resolved);
    assert.equal(frames.at(-1).outputFormat, resolved);
  }
  for (const wanted of ["jsonl", "sse", "json", "markdown"]) {
    const count = dispatches.length;
    const slot = ["json", "markdown"].includes(wanted) ? "array" : "sequence";
    assert.equal(call({ slot, wanted, accepted: media[wanted] }), 200);
    assert.deepEqual(dispatches.slice(count), [{ arguments: {}, outputFormat: wanted }]);
    assert.equal(frames.at(-2).outputFormat, wanted);
    assert.equal(frames.at(-1).outputFormat, wanted);
  }
  for (const [wanted, opened, actual] of [
    ["page", false, "json"],
    ["jsonl", true, "jsonl"],
    ["sse", true, "sse"],
  ]) {
    assert.equal(call({ wanted, accepted: media[wanted], outcome: "canceled", opened }), 200);
    assert.equal(frames.at(-2).outputFormat, wanted);
    const leave = frames.at(-1);
    assert.equal(leave.outputFormat, actual);
    assert.equal(frames.at(-2).cause, "caller");
    assert.equal(leave.cause, frames.at(-2).cause);
    assert.equal(leave.callId, frames.at(-2).callId);
    assert.equal(leave.streamed, opened || undefined);
    assert.deepEqual(leave.outcome, { kind: "canceled" });
  }

  // A stream with an explicit bounded delivery offer can return an
  // empty or nonempty Page. Its unpaged offers remain JSONL and SSE.
  for (const [accepted, size, items] of [
    [machine, undefined, []],
    [md, "1", [1]],
  ]) {
    assert.equal(call({ accepted, size, slot: "stream", boundedStream: true, items }), 200);
    assert.deepEqual(deliveries.at(-1), { items });
    assert.equal(frames.at(-2).outputFormat, accepted === md ? "markdown" : "page");
  }
  assert.equal(call({ slot: "stream" }), 200);
  assert.equal(frames.at(-2).outputFormat, "jsonl");
  assert.equal(call({ slot: "stream", accepted: media.sse, items: [1, 2] }), 200);
  assert.equal(frames.at(-2).outputFormat, "sse");
  assert.equal(frames.at(-1).streamed, true);
  assert.deepEqual(frames.at(-1).outcome, { kind: "success", value: null });

  for (const [size, expected] of [
    [undefined, 2],
    ["1", 1],
    ["9".repeat(50), 3],
    ["18446744073709551616", 3],
  ]) {
    const items = [1, 2, 3, 4];
    assert.equal(call({ accepted: machine, items, size }), 200);
    assert.deepEqual(deliveries.at(-1).items, items.slice(0, expected));
    assert.ok(deliveries.at(-1).next);
    assert.deepEqual(frames.at(-1).outcome.value, items);
  }

  // Lose the HTTP connection after entry. Execution continues under the
  // original contract. Only settlement publishes the receipt and leave.
  const key = "report-1";
  const results = [0, false, null, ["a", "b"]];
  const offset = frames.length;
  const count = dispatches.length;
  const requestCount = attempts.length;
  const finish = call({
    key,
    wanted: "json",
    accepted: json,
    items: structuredClone(results),
    pause: true,
  });
  const common = {
    epoch: "e7",
    at: "2026-12-23T12:00:00Z",
    cause: "caller",
    callId: "c" + (count + 1),
  };
  const enter = {
    ...common,
    ordinal: offset + 1,
    kind: "call-enter",
    outputFormat: "json",
    operation: { id: "actions/report" },
  };
  assert.deepEqual(frames.slice(offset), [enter]);
  assert.equal(receipts.has(key), false);
  assert.equal(finish(), 200);
  const outcome = { kind: "success", value: results };
  const reply = { cause: "caller", callId: common.callId, outcome };
  assert.deepEqual(frames.slice(offset), [
    enter,
    { ...common, ordinal: offset + 2, kind: "call-leave", outputFormat: "json", outcome },
  ]);
  assert.deepEqual(receipts.get(key), reply);
  const history = structuredClone({ receipts, frames, dispatches });
  const request = { arguments: {}, idempotencyKey: key, outputFormat: "json" };
  assert.deepEqual(dispatches.slice(count), [request]);
  const expected = [request];
  for (const format of ["page", "json", "page"]) {
    const savedCount = deliveries.length;
    assert.deepEqual(call({ key, wanted: format, accepted: media[format] }), { format, reply });
    expected.push({ ...request, outputFormat: format });
    assert.deepEqual(attempts.slice(requestCount), expected);
    assert.deepEqual({ receipts, frames, dispatches }, history);
    if (format === "json") {
      assert.equal(deliveries.length, savedCount);
      continue;
    }
    assert.equal(deliveries.length, savedCount + 1);
    const page = deliveries[savedCount];
    assert.deepEqual(page.items, [0, false]);
    assert.match(page.next, /^https:\/\/example\.org\/-\/pages\/[^/?#]+$/);
    const beforeRead = structuredClone({ tails, deliveries });
    assert.equal(resume(page.next, false), 403);
    const last = resume(page.next);
    assert.deepEqual(last, { items: [null, ["a", "b"]] });
    assert.deepEqual([...page.items, ...last.items], results);
    assert.deepEqual(resume(page.next), last);
    assert.deepEqual({ tails, deliveries }, beforeRead);
    assert.deepEqual({ receipts, frames, dispatches }, history);
    assert.deepEqual(attempts.slice(requestCount), expected);
  }
  require("./page-walk.cjs")(validate, reply.outcome.value);

  // Two contenders observe r5. Compare at commit, before constructing fresh state.
  const pins = new Map();
  let head;
  // Local observations of creations, not serialized change records.
  const creations = [];
  const executions = [];
  const state = () => structuredClone({ head, pins, creations });
  // Only the guarded revival branch of Update is modeled. A missing
  // head represents an unknown ID. Guards on live updates are separate.
  function revive(revision, body, { versioned = true, predicate = false, upsert = true } = {}) {
    if (!versioned) return [501, "capability-not-supported"];
    executions.push(revision);
    if (head === undefined) return [404, "resource-not-found"];
    if (pins.get(head) === null && (!upsert || predicate)) return [410, "resource-retired"];
    if (revision !== head) return [412, "revision-mismatch"];
    assert.equal(pins.get(head), null);
    const previous = head;
    head = "r" + (Number(head.slice(1)) + 1);
    pins.set(head, structuredClone(body));
    creations.push({ kind: "created", rev: head, previous });
    return [200, head];
  }
  const refuse = (options, expected, dispatched = true) => {
    const before = state();
    const n = executions.length;
    assert.deepEqual(revive("r5", { title: "two" }, options), expected);
    assert.deepEqual(state(), before);
    assert.deepEqual(executions.slice(n), dispatched ? ["r5"] : []);
  };
  refuse({ versioned: false }, [501, "capability-not-supported"], false);
  refuse({}, [404, "resource-not-found"]);
  pins.set("r5", null);
  head = "r5";
  refuse({ upsert: false }, [410, "resource-retired"]);
  refuse({ predicate: true }, [410, "resource-retired"]);
  assert.deepEqual(revive("r5", { title: "one" }), [200, "r6"]);
  const created = [{ kind: "created", rev: "r6", previous: "r5" }];
  const original = [
    ["r5", null],
    ["r6", { title: "one" }],
  ];
  assert.deepEqual(state(), { head: "r6", pins: new Map(original), creations: created });
  refuse({}, [412, "revision-mismatch"]);
  pins.set("r7", { title: "edited" });
  pins.set("r8", null);
  head = "r8";
  refuse({}, [412, "revision-mismatch"]);
  assert.deepEqual(state(), {
    head: "r8",
    pins: new Map([...original, ["r7", { title: "edited" }], ["r8", null]]),
    creations: created,
  });
  assert.deepEqual(executions, Array(6).fill("r5"));
  // Pins are opaque. A lexically greater token must fail too.
  const retired = state();
  assert.deepEqual(revive("z-other", { title: "wrong" }), [412, "revision-mismatch"]);
  assert.deepEqual(state(), retired);
  assert.deepEqual(executions.slice(6), ["z-other"]);
  // Acquiring the new pin is a separate decision from a stale retry.
  assert.deepEqual(revive("r8", { title: "three" }), [200, "r9"]);
  assert.deepEqual(executions, [...Array(6).fill("r5"), "z-other", "r8"]);
  assert.deepEqual(state(), {
    head: "r9",
    pins: new Map([
      ...original,
      ["r7", { title: "edited" }],
      ["r8", null],
      ["r9", { title: "three" }],
    ]),
    creations: [...created, { kind: "created", rev: "r9", previous: "r8" }],
  });
  const guard = (scope, target, rows) => JSON.stringify([scope, target, [...rows].sort()]);
  const group = [
    ["A", "one"],
    ["B", "two"],
  ];
  const token = guard(scope, "A", group);
  assert.equal(token, guard(scope, "A", [...group].reverse()));
  for (const values of [
    ["other", "A", group],
    [scope, "B", group],
    [scope, "A", group.slice(1)],
    [scope, "A", [group[0], ["B", "three"]]],
  ])
    assert.notEqual(token, guard(...values));

  // [call-target-only] Invoke has no forwarding endpoint. The report fixture
  // deliberately has the same member name under another authority.
  const catalog = require("../../../specs/generated/set1/operations.json");
  const trusted = catalog["core/show"].packageAuthority;
  const installed = new Map([
    ["actions/report", { packageAuthority: "other", memberName: "invoke", transport: "Call" }],
  ]);
  const grants = [];
  function addressed(path, method, options, access = 200, capability = true) {
    grants.push(path);
    if (access !== 200) return access;
    if (!capability) return 501;
    if (path === "retired") return 410;
    const op = installed.get(path);
    if (!op) return 404;
    if (op.packageAuthority === trusted && op.transport !== "Call" && op.memberName !== "show")
      return { status: 405, allow: "" };
    if (method !== "POST") return 405; // This report is not safe.
    return call({ ...options, address: path });
  }
  const report = "actions/report";
  const delivery = { key: "report-2", items: [false], wanted: "json" };
  const snapshot = () => structuredClone({ dispatches, frames, receipts, attempts });
  const start = snapshot();
  // Direct Call with no installed Invoke and no preceding descriptor read.
  assert.equal(addressed(report, "POST", delivery), 200);
  assert.deepEqual(grants, [report]);
  assert.deepEqual(dispatches.slice(start.dispatches.length), [
    { arguments: {}, idempotencyKey: "report-2", outputFormat: "json" },
  ]);
  const emitted = frames.slice(start.frames.length);
  assert.deepEqual(
    emitted.map((f) => f.kind),
    ["call-enter", "call-leave"],
  );
  assert.deepEqual(emitted[0].operation, { id: report });
  const targetReply = {
    callId: emitted[0].callId,
    cause: "caller",
    outcome: { kind: "success", value: [false] },
  };
  assert.equal(emitted[0].cause, targetReply.cause);
  assert.equal(emitted[1].callId, targetReply.callId);
  assert.equal(emitted[1].cause, targetReply.cause);
  assert.deepEqual(emitted[1].outcome, targetReply.outcome);
  assert.deepEqual(receipts.get(delivery.key), targetReply);
  assert.equal(receipts.size, start.receipts.size + 1);
  const settled = snapshot();
  for (const name of [
    "invoke",
    "types",
    "operations",
    "revisions",
    "changes",
    "import",
    "export",
  ]) {
    const path = "tools/" + (name === "invoke" ? "run" : name);
    installed.set(path, catalog["core/" + name]);
    for (const method of ["GET", "POST"]) {
      for (const status of [401, 403, 404]) {
        assert.equal(addressed(path, method, delivery, status, false), status);
        assert.equal(addressed(path, method, delivery, status), status);
      }
      assert.equal(addressed(path, method, delivery, 200, false), 501);
      assert.deepEqual(addressed(path, method, delivery), { status: 405, allow: "" });
    }
  }
  assert.equal(addressed("unknown", "POST", delivery), 404);
  assert.equal(addressed("retired", "POST", delivery), 410);
  assert.equal(addressed(report, "POST", delivery, 403), 403);
  assert.deepEqual(snapshot(), settled);
  grants.length = 0;
  assert.deepEqual(addressed(report, "POST", delivery), { format: "json", reply: targetReply });
  assert.deepEqual(grants, [report]);
  settled.attempts.push({ arguments: {}, idempotencyKey: "report-2", outputFormat: "json" });
  assert.deepEqual(snapshot(), settled);
};
