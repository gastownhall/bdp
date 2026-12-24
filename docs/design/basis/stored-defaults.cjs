// Executable example for the three properties in the distribution chapter.
// The service supplies defaults before validation. AJV never mutates inputs.
const assert = require("node:assert/strict");
const { parseArgs } = require("node:util");
const Ajv = require("ajv/dist/2020.js");

module.exports = (schema, chapter) => {
  const example = chapter.split("Its reflected record has the following shape.")[1];
  const record = JSON.parse(example.split("```json")[1].split("```")[0]);
  assert.ok(schema(record), JSON.stringify(schema.errors));
  const [priority, note, comment] = record.properties;
  assert.equal(priority.required, true);
  assert.equal(priority.default, 2);
  assert.equal(note.default, null);
  assert.ok(!Object.hasOwn(comment, "default"));

  const ajv = new Ajv();
  const integer = ajv.compile({ type: "integer" });
  const valid = ajv.compile({
    type: "object",
    properties: { priority: { type: "integer" }, note: {}, comment: {} },
    required: ["priority"],
    additionalProperties: false,
  });
  function install(properties) {
    const defaults = {};
    for (const field of properties) {
      if (!Object.hasOwn(field, "default")) continue;
      if (field.access === "computed") throw new Error("computed default");
      if (field.name === "priority" && !integer(field.default)) throw new Error("invalid default");
      defaults[field.name] = field.default;
    }
    return defaults;
  }

  assert.throws(() => install([{ ...priority, default: "2" }]), /invalid default/);
  assert.throws(() => install([{ ...note, access: "computed" }]), /computed default/);
  const defaults = install(record.properties);
  assert.deepEqual(defaults, { priority: 2, note: null });
  const settled = new Map();
  function write(key, mode, body, currentDefaults) {
    if (settled.has(key)) return settled.get(key);
    const fresh = mode === "create" || mode === "revive";
    const candidate = fresh ? { ...currentDefaults, ...body } : { ...body };
    if (!valid(candidate)) throw new Error("invalid stored body");
    settled.set(key, candidate);
    return candidate;
  }
  const expected = new Map([
    ["one", { priority: 2, note: null }],
    ["two", { priority: 0, note: null }],
  ]);
  assert.deepEqual(write("one", "create", {}, defaults), expected.get("one"));
  assert.deepEqual(write("two", "create", { priority: 0 }, defaults), expected.get("two"));
  assert.deepEqual(settled, expected);
  assert.throws(() => write("three", "create", { priority: null }, defaults), /invalid stored/);
  assert.deepEqual(settled, expected);
  // The projected client has no initializer hint. Capture the actual
  // JSON arguments independently of service defaulting. The fixture
  // type is a declared record, so an omitted body starts as {}.
  function bind(argv) {
    const { values } = parseArgs({
      args: argv,
      options: { type: { type: "string" }, properties: { type: "string" } },
    });
    const args = { type: values.type };
    if (Object.hasOwn(values, "properties")) args.body = JSON.parse(values.properties);
    return args;
  }
  const direct = { type: "Card" };
  const starts = [
    [[], direct, { priority: 2, note: null }],
    [
      ["--properties", '{"priority":0}'],
      { ...direct, body: { priority: 0 } },
      { priority: 0, note: null },
    ],
    [["--properties", '{"priority":null}'], { ...direct, body: { priority: null } }, null],
  ];
  for (const [flags, args, result] of starts) {
    const cli = bind(["--type", "Card", ...flags]);
    assert.deepEqual(cli, args);
    for (const [channel, input] of [
      ["call", args],
      ["cli", cli],
    ]) {
      const key = channel + ":" + flags.join(" ");
      const sent = JSON.parse(JSON.stringify(input));
      const create = () =>
        write(key, "create", Object.hasOwn(sent, "body") ? sent.body : {}, defaults);
      if (result === null) assert.throws(create, /invalid stored/);
      else {
        assert.deepEqual(create(), result);
        expected.set(key, result);
      }
      assert.deepEqual(sent, args);
      assert.deepEqual(settled, expected);
    }
  }
  const changed = install([{ ...priority, default: 3 }, note, comment]);
  expected.set("four", { priority: 3, note: null });
  assert.deepEqual(write("four", "revive", {}, changed), expected.get("four"));
  assert.deepEqual(settled, expected);
  assert.deepEqual(write("one", "create", {}, changed), expected.get("one"));
  assert.deepEqual(settled, expected);
  for (const mode of ["replace", "retype"]) {
    assert.throws(() => write(mode, mode, { note: null }, changed), /invalid stored/);
    assert.deepEqual(settled, expected);
  }
  assert.ok(valid(defaults));
  assert.ok(!valid({ ...defaults, priority: null }));
  assert.ok(!valid({})); // Missing on live replacement or retype.
  for (const value of [false, 0, "", [], {}, null]) {
    const stored = { ...defaults, priority: 0, note: value };
    assert.ok(valid(stored));
    assert.deepEqual(stored, { priority: 0, note: value });
  }
};
