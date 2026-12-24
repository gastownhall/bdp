// Bounded examples for creation, explicit sorting and matching.
const assert = require("node:assert/strict");

module.exports = (schema) => {
  unionDefaults(schema);
  explicitOrder(schema);
  patterns(schema);
};

function unionDefaults(schema) {
  // A record member named settings has a union of closed record types.
  const arm = (value, type = { kind: "any" }) => ({
    kind: "record",
    open: false,
    properties: [{ name: "priority", required: true, type, default: value }],
  });
  function complete(options, input, fresh) {
    assert.ok(schema("BeadSchema")({ kind: "union", options }));
    const results = [];
    for (const {
      properties: [property],
    } of options) {
      const body = structuredClone(input);
      if (fresh && !Object.hasOwn(body, property.name))
        body[property.name] = structuredClone(property.default);
      if (!Object.hasOwn(body, property.name)) continue;
      if (property.type.kind === "scalar" && !Number.isInteger(body[property.name])) continue;
      // These inputs are finite JSON values in the exact fixture range.
      // JSON serialization normalizes signed zero at every depth.
      results.push(JSON.parse(JSON.stringify(body)));
    }
    if (!results.length) throw Error("no valid result");
    for (const result of results) assert.deepEqual(result, results[0], "ambiguous result");
    return results[0];
  }
  const integer = arm(2, { kind: "scalar", of: "integer" });
  for (const [left, right, input, expected] of [
    [integer, arm(2), {}, { priority: 2 }],
    [arm(-0), arm(0), {}, { priority: 0 }],
    [arm({ n: [-0] }), arm({ n: [0] }), {}, { priority: { n: [0] } }],
    [arm({ x: true, y: 0 }), arm({ y: 0, x: true }), {}, { priority: { x: true, y: 0 } }],
    [integer, arm(3), {}, /ambiguous/],
    [arm(0), arm(false), {}, /ambiguous/],
    [integer, arm(3), { priority: null }, { priority: null }],
    [integer, arm(3), { priority: 0 }, { priority: 0 }],
    [integer, arm(3, integer.properties[0].type), { priority: null }, /no valid/],
  ]) {
    const before = structuredClone(input);
    for (const options of [
      [left, right],
      [right, left],
    ]) {
      const run = () => complete(options, input, true);
      if (expected instanceof RegExp) assert.throws(run, expected);
      else assert.deepEqual(run(), expected);
      assert.deepEqual(input, before);
    }
  }
  assert.throws(() => complete([integer, arm(2)], {}, false), /no valid/);
}

function explicitOrder(schema) {
  const data = [
    ["q", 10],
    ["z", {}],
    ["i", null],
    ["a"],
    ["b", []],
    ["r", 2],
    ["k", true],
    ["l", false],
    ["p", "\u{10000}"],
    ["n", "\ue000"],
    ["c", "a"],
    ["d", "aa"],
  ].map(([id, value], position) => ({
    id: { id },
    type: "Card",
    body: { ...(value === undefined ? {} : { value }), position },
  }));
  // Equal keys keep this service's insertion order. Never reverse the
  // tie-breaker merely because a requested key changes direction.
  function rank(x) {
    if (x === null) return 1;
    if (x === false) return 2;
    if (x === true) return 3;
    if (typeof x === "number") return 4;
    if (typeof x === "string") return 5;
    return 0;
  }
  function compare(a, b) {
    if (rank(a) !== rank(b)) return rank(a) - rank(b);
    if (typeof a === "number") return a - b; // Small exact integers here.
    if (typeof a === "string") return Buffer.compare(Buffer.from(a), Buffer.from(b));
    return 0;
  }
  function pages(operation, args) {
    if (operation === "query") assert.deepEqual(args.where, { kind: "all", of: [] });
    else assert.deepEqual(args.where, []);
    const keys = args.sort ?? [];
    for (const key of keys) assert.ok(schema("SortKey")(key));
    const ordered = [...data].sort((a, b) => {
      for (const {
        field: [, name],
        direction = "asc",
      } of keys) {
        const delta = compare(a.body[name], b.body[name]);
        if (delta) return direction === "desc" ? -delta : delta;
      }
      return 0;
    });
    const result = [];
    while (ordered.length)
      result.push(
        ordered
          .splice(0, 2)
          .map((row) => row.id.id)
          .join(""),
      );
    return result;
  }
  const key = { field: ["body", "value"] };
  const secondary = { field: ["body", "position"], direction: "desc" };
  for (const [sort, expected] of [
    [undefined, ["qz", "ia", "br", "kl", "pn", "cd"]],
    [[key], ["za", "bi", "lk", "rq", "cd", "np"]],
    [[{ ...key, direction: "desc" }], ["pn", "dc", "qr", "kl", "iz", "ab"]],
    [
      [key, secondary],
      ["ba", "zi", "lk", "rq", "cd", "np"],
    ],
  ]) {
    assert.deepEqual(pages("list", { sort, where: [] }), expected);
    assert.deepEqual(pages("query", { sort, where: { kind: "all", of: [] } }), expected);
  }
}

function patterns(schema) {
  // For these fixed fixtures only. Translate ordinary text, dot, escaped
  // star and a letter category per RFC 9485 §5.3. Stop on any other
  // valid construct rather than mistaking it for a malformed pattern.
  function regex(pattern) {
    if (pattern.includes("(?") || /\\[0-9d]/u.test(pattern)) throw Error("invalid-parameter");
    if (pattern.includes("[") && !pattern.includes("]")) throw Error("invalid-parameter");
    let expression = "";
    for (const token of pattern.match(/\\p\{L\}\+|\\\*|./gsu) ?? []) {
      if (token === ".") expression += String.raw`[^\r\n]`;
      else if (token === String.raw`\p{L}+` || token === String.raw`\*`) expression += token;
      else {
        assert.match(token, /^[a-z^$/]$/u, "outside regex fixture");
        expression += `\\u{${token.codePointAt(0).toString(16)}}`;
      }
    }
    return new RegExp(`^(?:${expression})$`, "u");
  }
  function bind({ kind, using, pattern, condition }) {
    if (kind === "not") {
      const nested = bind(condition);
      return (value) => !nested(value);
    }
    if (using === "substring")
      return (value) => typeof value === "string" && value.includes(pattern);
    if (using === "regex") {
      const matcher = regex(pattern);
      return (value) => typeof value === "string" && matcher.test(value);
    }
    assert.equal(using, "glob");
    let expression = "";
    const chars = [...pattern];
    for (let i = 0; i < chars.length; i++) {
      const c = chars[i];
      if (c === "*") expression += ".*";
      else if (c === "?") expression += ".";
      else {
        if (c === "\\" && ++i === chars.length) throw Error("invalid-parameter");
        expression += `\\u{${chars[i].codePointAt(0).toString(16)}}`;
      }
    }
    const matcher = new RegExp(`^(?:${expression})$`, "su");
    return (value) => typeof value === "string" && matcher.test(value);
  }
  const field = ["body", "title"];
  const leaf = (using, pattern) => ({ kind: "matches", field, using, pattern });
  function invoke(op, filter, rows, trace) {
    assert.ok(schema("Filter")(filter));
    const predicates = filter.map(bind);
    trace.push("dispatch");
    const selected = rows.filter((row) => predicates.every((test) => test(row.body.title)));
    if (op !== "list" && selected.length) trace.push(op);
    return selected;
  }
  for (const [using, pattern, value, hit] of [
    ["substring", "cat", "catalog", true],
    ["substring", "*", "cat", false],
    ["substring", "é", "e\u0301", false],
    ["substring", "", "", true],
    ["glob", "cat", "catalog", false],
    ["glob", "a/*", "a/b/c", true],
    ["glob", "*", "a\nb", true],
    ["glob", "?", "🐈", true],
    ["glob", "?", "e\u0301", false],
    ["glob", String.raw`a/\*`, "a/*", true],
    ["glob", String.raw`a/\*`, "a/b", false],
    ["glob", String.raw`\?`, "?", true],
    ["glob", String.raw`\\`, "\\", true],
    ["glob", "[ab]", "a", false],
    ["glob", "[ab]", "[ab]", true],
    ["regex", "cat", "catalog", false],
    ["regex", "cat", "cat", true],
    ["regex", "c.t", "c🐈t", true],
    ["regex", "c.t", "c\nt", false],
    ["regex", "^cat$", "cat", false],
    ["regex", "^cat$", "^cat$", true],
    ["regex", String.raw`a\*`, "a*", true],
    ["regex", "a/b", "a/b", true],
    ["regex", String.raw`\p{L}+`, "商品", true],
    ["regex", "", "cat", false],
    ["regex", "", "", true],
  ]) {
    const row = { body: { title: value } };
    for (const op of ["list", "update", "delete"]) {
      const trace = [];
      assert.deepEqual(invoke(op, [leaf(using, pattern)], [row], trace), hit ? [row] : []);
      assert.deepEqual(trace, hit && op !== "list" ? ["dispatch", op] : ["dispatch"]);
      const negated = [{ kind: "not", condition: leaf(using, pattern) }];
      assert.deepEqual(invoke(op, negated, [row], []), hit ? [] : [row]);
    }
  }
  for (const using of ["substring", "glob", "regex"]) {
    for (const value of [undefined, null, false, 0, {}, [], "CAT"]) {
      const body = value === undefined ? {} : { title: value };
      for (const op of ["list", "update", "delete"]) {
        const pattern = value === "CAT" ? "cat" : "";
        assert.deepEqual(invoke(op, [leaf(using, pattern)], [{ body }], []), []);
      }
    }
  }
  for (const bad of [
    leaf("glob", "a\\"),
    ...["[", "(?=cat)", String.raw`(a)\1`, String.raw`\d`].map((pattern) => leaf("regex", pattern)),
  ]) {
    for (const rows of [[], [{ body: { title: "cat" } }]]) {
      for (const op of ["list", "update", "delete"]) {
        for (const filter of [[bad], [leaf("substring", "dog"), { kind: "not", condition: bad }]]) {
          const trace = [];
          assert.throws(() => invoke(op, filter, rows, trace), /invalid-parameter/);
          assert.deepEqual(trace, []);
        }
      }
    }
  }
}
