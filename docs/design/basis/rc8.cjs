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
  const dispatches = [];
  const frames = [];
  // Inputs below are already parsed media preferences for the five fixture offers.
  function call({
    wanted,
    accepted,
    input = json,
    size,
    slot = "sequence",
    outcome = "success",
    opened = false,
  }) {
    if (input !== json) return 415;
    if (size !== undefined && (!/^[1-9][0-9]*$/.test(size) || slot === "array")) return 400;
    if (wanted && accepted && accepted !== "*/*" && accepted !== media[wanted]) return 400;
    const format = wanted ?? (slot === "stream" ? "jsonl" : "json");
    if (size !== undefined && !["markdown", "page"].includes(format)) return 400;
    if (slot === "array" && format === "page") return 406;
    if (slot === "stream" && ["json", "markdown", "page"].includes(format)) return 406;
    const request = { arguments: {}, ...(wanted ? { outputFormat: wanted } : {}) };
    assert.ok(validate("Request")(request));
    dispatches.push(request);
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
      operation: { id: "actions/list" },
    };
    const leave = {
      ...common,
      kind: "call-leave",
      ordinal: frames.length + 2,
      outputFormat: actual,
      outcome:
        outcome === "success"
          ? { kind: "success", value: [] }
          : { kind: "failure", error: "declined" },
    };
    for (const event of [enter, leave]) {
      assert.ok(validate("ChangeEvent")(event), JSON.stringify(validate("ChangeEvent").errors));
      frames.push(event);
    }
    return outcome === "success" || opened ? 200 : 409;
  }
  for (const [input, status] of [
    [{ wanted: "page", accepted: json }, 400],
    [{ wanted: "page", accepted: json, input: "text/plain" }, 415],
    [{ wanted: "json", size: "4" }, 400],
    [{ wanted: "page", size: "0" }, 400],
    [{ wanted: "page", slot: "array" }, 406],
    [{ wanted: "page", slot: "stream" }, 406],
    [{ wanted: "json", slot: "stream" }, 406],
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
