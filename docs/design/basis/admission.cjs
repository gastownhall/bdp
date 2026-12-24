// Focused Core Create examples. The input to authoring is parsed front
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
