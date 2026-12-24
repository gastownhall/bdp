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
  const version = "0.2.3-rc.8";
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
  const deliveries = [];
  const dispatches = [];
  const frames = [];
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
  }) {
    if (input !== json) return 415;
    if (
      size !== undefined &&
      (typeof size !== "string" || !/^[1-9][0-9]*$/.test(size) || slot === "array")
    )
      return 400;
    if (wanted && accepted && accepted !== "*/*" && accepted !== media[wanted]) return 400;
    const selected = Object.keys(media).find((key) => media[key] === accepted);
    if (accepted && accepted !== "*/*" && !selected) return 406;
    const format = wanted ?? selected ?? (slot === "stream" ? "jsonl" : "json");
    if (size !== undefined && !["markdown", "page"].includes(format)) return 400;
    if (slot === "array" && format === "page") return 406;
    const paged = format === "page" || (format === "markdown" && size !== undefined);
    if (
      slot === "stream" &&
      (format === "json" || (format === "markdown" && !paged) || (paged && !boundedStream))
    )
      return 406;
    if (paged && outcome === "success") {
      // Clamp before narrowing to a machine integer. This offer defaults
      // to two items and has a maximum of three per delivery.
      const amount = BigInt(size ?? "2");
      const count = amount > 3n ? 3 : Number(amount);
      const page = { items: items.slice(0, count) };
      if (count < items.length) page.next = "https://example.org/-/pages/next";
      assert.ok(validate("Page")(page));
      deliveries.push(page);
    }
    const request = { arguments: {}, ...(wanted ? { outputFormat: wanted } : {}) };
    assert.ok(validate("Request")(request));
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
      operation: { id: "actions/report" },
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
    for (const event of [enter, leave]) {
      assert.ok(validate("ChangeEvent")(event), JSON.stringify(validate("ChangeEvent").errors));
      frames.push(event);
    }
    return status;
  }
  for (const [input, status] of [
    [{ wanted: "page", accepted: json }, 400],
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
    [{ accepted: machine, slot: "array", size: "1" }, 400],
    [{ size: "-1", accepted: machine }, 400],
  ])
    assert.equal(call(input), status);
  assert.equal(dispatches.length, 0);
  assert.equal(call({}), 200);
  assert.equal(call({ wanted: "markdown", accepted: md, outcome: "failure" }), 409);
  assert.equal(call({ wanted: "jsonl", slot: "stream", opened: true, outcome: "failure" }), 200);
  assert.equal(call({ wanted: "page", accepted: machine, size: "8" }), 200);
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

  // Two contenders observe r5. Compare at commit, before constructing fresh state.
  const pins = new Map([["r5", null]]);
  let head = "r5";
  const revive = (revision, body) => {
    if (revision !== head) return "revision-mismatch";
    head = "r" + (Number(head.slice(1)) + 1);
    pins.set(head, body);
    return "created";
  };
  assert.equal(revive("r5", { title: "one" }), "created");
  assert.equal(revive("r5", { title: "two" }), "revision-mismatch");
  assert.deepEqual(pins.get("r6"), { title: "one" });
  pins.set("r7", { title: "edited" });
  pins.set("r8", null);
  head = "r8";
  assert.equal(revive("r5", {}), "revision-mismatch");
  assert.equal(pins.size, 4);
  assert.equal(pins.get("r5"), null);
  assert.equal(pins.get(head), null);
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
};
