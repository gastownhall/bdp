// Focused Core admission examples. The input to authoring is parsed front
// matter. Restore and ordinary HTTP read projections are separate.
const assert = require("node:assert/strict");
module.exports = (schema) => {
  const scope = {
    revisionModel: "unversioned",
    idModel: "permanent",
    storageClasses: ["durable"],
    provenance: false,
  };
  const valid = schema("ScopeCapabilities");
  assert.ok(valid(scope));
  for (const adHoc of [true, false]) assert.ok(valid({ ...scope, adHoc }));
  for (const adHoc of [null, "true", 0, {}]) assert.ok(!valid({ ...scope, adHoc }));
  const record = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
  const args = (type, ...argv) => {
    if (!argv.length) return { type };
    if (argv.length !== 2 || !["--body", "--properties"].includes(argv[0])) throw Error("usage");
    const body = JSON.parse(argv[1]);
    if (argv[0] === "--properties" && !record(body)) throw Error("usage");
    return { type, body };
  };
  // This installation maps exact package prefixes to members. Its only
  // non-bead example is a registered media type with a string contract.
  const name = "game/character",
    authority = "urn:example:game";
  const entry = { type: "character", authority, prefix: "game" };
  const resolvedEntry = { type: entry.type, authority };
  const document = { type: name, body: { level: 0, meta: { enabled: false, note: null } } };
  function create(caps, input, installed) {
    const { type, body = {} } = input;
    if (type === "text/plain" && !Object.hasOwn(input, "authority")) {
      if (typeof body !== "string") throw Error("invalid media body");
      return { type, body };
    }
    if (!record(body)) throw Error("invalid bead body");
    let matches = [];
    if (Object.hasOwn(input, "authority")) {
      if (input.authority !== null) {
        matches = installed.filter((t) => t.authority === input.authority && type === t.type);
        if (!matches.length) throw Error("unresolved");
      }
    } else {
      // All descriptor IDs in this example are outside the input names.
      const bound = installed.filter((t) => t.prefix && type.startsWith(t.prefix + "/"));
      matches = bound.length
        ? bound.filter((t) => type === `${t.prefix}/${t.type}`)
        : installed.filter((t) => t.type === type || t.type.endsWith("/" + type));
      if (bound.length && !matches.length) throw Error("unresolved");
    }
    matches = [...new Map(matches.map((t) => [JSON.stringify([t.authority, t.type]), t])).values()];
    if (!matches.length) {
      if (caps.adHoc !== true) throw Error("capability-not-supported");
      return { type, body };
    }
    if (matches.length > 1) throw Error("ambiguous");
    const [resolved] = matches;
    if (resolved.hidden) throw Error("denied");
    return { type: resolved.type, authority: resolved.authority, body };
  }
  const enabled = { ...scope, adHoc: true };
  const body = JSON.stringify(document.body);
  const stored = create(enabled, document, []);
  assert.deepEqual(stored, document);
  assert.deepEqual(args(name), { type: name });
  for (const flag of ["--body", "--properties"]) {
    assert.deepEqual(args(name, flag, body), document);
    for (const other of ["--properties", "--body"])
      assert.throws(() => args(name, flag, body, other, body), /usage/);
  }
  for (const input of [document, args(name, "--properties", body), args(name, "--body", body)]) {
    for (const caps of [scope, { ...scope, adHoc: false }]) {
      for (const request of [input, { ...input, authority: null }])
        assert.throws(() => create(caps, request, []), /capability-not-supported/);
      assert.deepEqual(create(caps, input, [entry]), { ...resolvedEntry, body: document.body });
    }
    assert.deepEqual(create(enabled, input, []), document);
    assert.deepEqual(create(enabled, { ...input, authority: null }, [entry]), document);
    assert.deepEqual(create(enabled, { ...input, ...resolvedEntry }, [entry]), {
      ...resolvedEntry,
      body: document.body,
    });
    assert.throws(() => create(enabled, { ...input, authority }, [entry]), /unresolved/);
    assert.throws(
      () => create(enabled, { ...input, type: "game/charcter" }, [entry]),
      /unresolved/,
    );
    assert.throws(() => create(enabled, input, [{ ...entry, hidden: true }]), /denied/);
    assert.throws(
      () =>
        create(enabled, { ...input, type: "character" }, [
          entry,
          { ...entry, prefix: "other", authority: "urn:example:other", hidden: true },
        ]),
      /ambiguous/,
    );
  }
  // Permanent ID, one authorized writer. Keep the full sequence of pins
  // and stage sibling metadata alongside the requested type transition.
  // Inputs here are values after applying both replacement edits locally.
  function writeHead(caps, pins, request, retire = false) {
    const current = pins.at(-1);
    if (request.ifRevision !== undefined && current?.rev !== request.ifRevision) return 412;
    const live = current && !current.retired;
    if (!live && !request.upsert) return current ? 410 : 404;
    if (retire) {
      pins.push({ rev: "r" + (pins.length + 1), retired: true });
      return 200;
    }
    const { type = live ? current.type : undefined, body, metadata } = request;
    const unchanged = live && type === current.type && !Object.hasOwn(request, "authority");
    const previous = live && current.authority ? { authority: current.authority } : {};
    const destination = unchanged
      ? { type, ...previous, body }
      : create(caps, { ...request, type }, [entry]);
    const { isDeepStrictEqual } = require("node:util");
    if (live && isDeepStrictEqual({ ...destination, metadata, rev: current.rev }, current))
      return 200;
    // A stored pin owns its data independently of the input and other pins.
    pins.push(structuredClone({ ...destination, metadata, rev: "r" + (pins.length + 1) }));
    return 200;
  }
  const legacy = { rev: "r1", type: entry.type, body: { old: true }, metadata: { old: true } };
  const retired = { rev: "r2", retired: true };
  const declared = { ...legacy, authority };
  const change = { body: { level: 1 }, metadata: { changed: true } };
  for (const option of [{}, { adHoc: false }]) {
    const caps = { ...scope, revisionModel: "versioned", provenance: true, ...option };
    assert.ok(valid(caps));
    for (const start of [[], [legacy, retired], [declared]]) {
      const pins = structuredClone(start);
      const guard = start.length ? { ifRevision: start.at(-1).rev } : {};
      const write = { ...change, ...guard, upsert: !start.length || !!start.at(-1).retired };
      for (const target of [{ type: "unknown" }, { type: entry.type, authority: null }]) {
        assert.throws(
          () => writeHead(caps, pins, { ...write, ...target }),
          /capability-not-supported/,
        );
        assert.deepEqual(pins, start);
      }
      if (start.length === 2) {
        assert.equal(writeHead(caps, pins, { ...write, type: name, ifRevision: "r1" }), 412);
        assert.deepEqual(pins, start);
      }
      assert.equal(writeHead(caps, pins, { ...write, type: name }), 200);
      assert.deepEqual(pins, [
        ...start,
        { ...resolvedEntry, ...change, rev: "r" + (start.length + 1) },
      ]);
    }
    const retained = structuredClone([legacy]);
    assert.equal(writeHead(caps, retained, { ifRevision: "r1" }, true), 200);
    assert.deepEqual(retained, [legacy, retired]);
    const same = structuredClone([declared]);
    assert.throws(
      () => writeHead(caps, same, { ...change, authority: null }),
      /capability-not-supported/,
    );
    assert.deepEqual(same, [declared]);
    const pins = structuredClone([legacy]);
    assert.equal(writeHead(caps, pins, { ...change, ifRevision: "old" }), 412);
    assert.deepEqual(pins, [legacy]);
    assert.equal(writeHead(caps, pins, { ...change, ifRevision: "r1" }), 200);
    const next = { ...change, body: { level: 2 } };
    assert.equal(writeHead(caps, pins, { ...next, type: entry.type, ifRevision: "r2" }), 200);
    const retainedPins = [
      legacy,
      { type: entry.type, ...change, rev: "r2" },
      { type: entry.type, ...next, rev: "r3" },
    ];
    assert.deepEqual(pins, retainedPins);
    assert.equal(writeHead(caps, pins, { ...next, ifRevision: "r3" }), 200);
    assert.deepEqual(pins, retainedPins);
    assert.equal(writeHead(caps, pins, { ...next, ...resolvedEntry, ifRevision: "r3" }), 200);
    assert.deepEqual(pins, [...retainedPins, { ...resolvedEntry, ...next, rev: "r4" }]);
    assert.notEqual(pins[1].metadata, change.metadata);
    assert.notEqual(pins[2].body, pins[3].body);
  }
  const hero = {
    prefix: "elsewhere",
    type: "hero/character",
    authority: "urn:example:hero",
    hidden: true,
  };
  const short = { type: "character" };
  assert.throws(() => create(enabled, short, [hero]), /denied/);
  assert.throws(() => create(enabled, short, [entry, hero]), /ambiguous/);
  assert.deepEqual(create(enabled, short, [entry, { ...entry, prefix: "duplicate" }]), {
    ...resolvedEntry,
    body: {},
  });
  assert.deepEqual(create(enabled, document, [hero]), document);
  assert.deepEqual(create(enabled, { type: "aracter" }, [hero]), { type: "aracter", body: {} });
  assert.deepEqual(stored, {
    type: name,
    body: { level: 0, meta: { enabled: false, note: null } },
  });
  for (const value of ["null", "[]", "0", "false", '"hello"']) {
    assert.throws(() => args(name, "--properties", value), /usage/);
    for (const types of [[], [entry]])
      assert.throws(() => create(enabled, args(name, "--body", value), types), /invalid bead body/);
  }
  assert.deepEqual(create(scope, args("text/plain", "--body", '"hello"'), []), {
    type: "text/plain",
    body: "hello",
  });
};
