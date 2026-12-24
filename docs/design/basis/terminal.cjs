// CLI §§3, 5. One mounted, already-discovered read. The transport records
// native selection without assuming a particular product or v0 wire shape.
const assert = require("node:assert/strict");
const { parseArgs } = require("node:util");
const catalog = require("../../../specs/generated/set1/operations.json");
const json = "application/json";
const md = "text/markdown";
const installedId = "actions/books";
const media = { json, markdown: md, page: "application/json;bdp=page" };

function read(client, base, argv, context, send) {
  const {
    values,
    positionals: [verb, id],
  } = parseArgs({
    args: argv,
    allowPositionals: true,
    options: { "output-format": { type: "string" } },
  });
  const { preferred, explicit, select, selector, tty } = context;
  const first = client === "bd" ? "native" : "installed";
  const route = explicit ?? (preferred === "absent" ? "intrinsic" : first);
  if (route !== first && route !== "intrinsic") throw Error("unsupported route");
  if (route === first && preferred !== "available") throw Error("unavailable");
  if (route === "native") return send({ route, verb, id });
  const signature = catalog["core/" + verb];
  const call = route === "installed" && signature.transport === "Call";
  if (select && verb === "list" && (!call || selector === false)) throw Error("selection");
  const ordinary =
    route === "intrinsic" && verb === "list" ? ["json", "jsonl"] : signature.responseFormat;
  // Core List is a safe finite sequence. Its Page offer is independent
  // of the unpaged catalog formats, as is the intrinsic List offer.
  const offers = verb === "list" ? [...ordinary, "page"] : ordinary;
  const choice = values["output-format"];
  const format = choice ?? (tty && offers.includes("markdown") ? "markdown" : "json");
  if (!Object.hasOwn(media, format) || !offers.includes(format)) throw Error("format");
  const url = new URL(call ? installedId + "/-/call" : verb === "show" ? id : "-/list", base);
  if (select && !call) url.searchParams.set("select", JSON.stringify(select));
  const request = { route, method: call ? "POST" : "GET", url: url.href, accept: media[format] };
  if (call)
    request.body = { arguments: select ? { select } : {}, ...(choice && { outputFormat: format }) };
  const result = send(request);
  if (result.status !== 200) return result;
  if (format === "markdown" || choice || !tty) return result;
  return { status: 200, display: present(result.value, context) };
}

// Formatting input, before local styling. A role set belongs to the
// authorized type at this revision. Keys in this fixture are simple names.
function present(value, { descriptor, select }) {
  const list = Array.isArray(value);
  return (list ? value : [value]).map(({ id, type, body }) => {
    const hints =
      descriptor?.type === type && descriptor.rev === id.rev && descriptor.authorized
        ? descriptor
        : undefined;
    const names = Object.keys(body ?? {});
    const fields = list
      ? (select?.include?.map((path) => path.slice("/body/".length)) ??
        hints?.list ??
        (hints?.title ? [hints.title] : names.filter((n) => n !== hints?.body)))
      : hints
        ? [hints.title, ...names.filter((n) => n !== hints.title && n !== hints.body), hints.body]
        : names;
    return [
      id,
      type,
      ...fields
        .filter((n) => n !== undefined && Object.hasOwn(body ?? {}, n))
        .map((n) => [n, body[n]]),
    ];
  });
}

module.exports = (validate) => {
  const record = {
    id: { id: "work/42", rev: "r7" },
    type: "demo/Card",
    body: {
      title: "ordinary",
      text: "last",
      count: 0,
      flag: false,
      note: null,
      empty: "",
      tags: [],
      data: {},
      name: "Top",
    },
  };
  const descriptor = {
    type: "demo/Card",
    rev: "r7",
    authorized: true,
    title: "name",
    body: "text",
    list: ["name", "count"],
  };
  const generic = [
    { id: "work/42", rev: "r7" },
    "demo/Card",
    ["title", "ordinary"],
    ["text", "last"],
    ["count", 0],
    ["flag", false],
    ["note", null],
    ["empty", ""],
    ["tags", []],
    ["data", {}],
    ["name", "Top"],
  ];
  const identity = generic.slice(0, 2);
  assert.deepEqual(present(record, { descriptor }), [
    [...identity, ["name", "Top"], generic[2], ...generic.slice(4, -1), ["text", "last"]],
  ]);
  for (const hints of [
    undefined,
    { ...descriptor, rev: "old" },
    { ...descriptor, type: "other/Card" },
    { ...descriptor, authorized: false },
  ]) {
    for (const value of [record, [record]])
      assert.deepEqual(present(value, { descriptor: hints }), [generic]);
  }
  const next = { ...record, id: { id: "work/73", rev: "r7" } };
  assert.deepEqual(present([record, next], { descriptor }), [
    [...identity, ["name", "Top"], ["count", 0]],
    [{ id: "work/73", rev: "r7" }, "demo/Card", ["name", "Top"], ["count", 0]],
  ]);
  assert.deepEqual(present([record], { descriptor: { ...descriptor, list: [] } }), [identity]);
  const select = { include: ["/body/flag", "/body/missing", "/body/count"] };
  const output = [[...identity, ["flag", false], ["count", 0]]];
  const source = "---\nitems: []\n---\n\nNothing here.\n";
  for (const base of ["https://example.org/", "https://example.org/blog/"]) {
    const observed = [];
    function run(client, argv, context, expected, response = { status: 200, value: [] }) {
      observed.length = 0;
      const input = structuredClone(response);
      const invoke = () =>
        read(client, base, argv, context, (req) => {
          observed.push(structuredClone(req));
          if (req.body) assert.ok(validate("Request")(req.body));
          return input;
        });
      if (!expected) {
        assert.throws(invoke);
        assert.deepEqual(observed, []);
        return;
      }
      const result = invoke();
      assert.deepEqual(observed, [expected]);
      assert.deepEqual(input, response);
      return result;
    }
    const available = { preferred: "available" };
    const list = {
      route: "installed",
      method: "POST",
      url: base + "actions/books/-/call",
      accept: json,
      body: { arguments: {} },
    };
    const show = { route: "installed", method: "GET", url: base + "work/42", accept: json };
    const intrinsic = { route: "intrinsic", method: "GET", url: base + "-/list", accept: json };
    for (const client of ["bd", "bdp"]) {
      for (const [verb, id] of [
        ["show", "work/42"],
        ["list", undefined],
      ]) {
        const args = id ? [verb, id] : [verb];
        const primary = client === "bd" ? { route: "native", verb, id } : id ? show : list;
        const fallback = id ? { ...show, route: "intrinsic" } : intrinsic;
        for (const status of [200, 403, 404, 406, 503]) {
          const reply = { status };
          for (const [ctx, expected] of [
            [available, primary],
            [{ ...available, explicit: primary.route }, primary],
            [{ preferred: "absent" }, fallback],
            [{ ...available, explicit: "intrinsic" }, fallback],
          ])
            assert.deepEqual(run(client, args, ctx, expected, reply), reply);
        }
        for (const preferred of ["ambiguous", "denied", "incompatible"])
          run(client, args, { preferred });
        run(client, args, { preferred: "absent", explicit: primary.route });
        run(client, args, { ...available, explicit: "unknown" });
        run(
          client,
          args,
          {
            preferred: "absent",
            select: verb === "list" ? select : undefined,
            explicit: "intrinsic",
          },
          id ? fallback : undefined,
        );
        for (const tty of [true, false]) {
          for (const flag of [["--output-format", "json"], ["--output-format=json"]]) {
            for (const argv of [
              [...flag, ...args],
              [...args, ...flag],
            ]) {
              const context = { preferred: "absent", tty };
              const reply = { status: 200, value: id ? record : [record] };
              assert.deepEqual(run(client, argv, context, fallback, reply), reply);
            }
          }
          for (const argv of [
            ["--output-mode", "json", ...args],
            [...args, "--output-mode=json"],
          ])
            run(client, argv, { preferred: "absent", tty });
        }
      }
    }
    for (const tty of [true, false]) {
      const explicit = { ...list, body: { arguments: {}, outputFormat: "json" } };
      const incoming = { status: 200, value: [record] };
      for (const argv of [
        ["list", "--output-format=json"],
        ["--output-format", "json", "list"],
      ])
        assert.deepEqual(run("bdp", argv, { ...available, tty }, explicit, incoming), incoming);
      const doc = { status: 200, value: source };
      assert.deepEqual(
        run(
          "bdp",
          ["list", "--output-format", "markdown"],
          { ...available, tty },
          { ...list, accept: md, body: { arguments: {}, outputFormat: "markdown" } },
          doc,
        ),
        doc,
      );
    }
    // A Page stays a machine value, including an empty intermediate page.
    const pending = { status: 200, value: { items: [], next: base + "-/pages/later" } };
    const pageRequest = {
      ...list,
      accept: "application/json;bdp=page",
      body: { arguments: {}, outputFormat: "page" },
    };
    assert.deepEqual(
      run(
        "bdp",
        ["list", "--output-format=page"],
        { ...available, tty: true },
        pageRequest,
        pending,
      ),
      pending,
    );
    const pipe = { status: 200, value: [record] };
    assert.deepEqual(run("bdp", ["list"], available, list, pipe), pipe);
    const terminal = { ...available, tty: true, descriptor };
    for (const client of ["bd", "bdp"]) {
      const local = { tty: true, preferred: "absent" };
      assert.deepEqual(run(client, ["list"], local, intrinsic, pipe), {
        status: 200,
        display: [generic],
      });
      for (const status of [403, 406, 500]) {
        assert.deepEqual(run(client, ["list"], local, intrinsic, { status }), { status });
      }
      const plain = { status: 200, value: record };
      const get = { ...show, route: "intrinsic" };
      assert.deepEqual(
        run(client, ["show", "work/42"], { ...local, tty: false }, get, plain),
        plain,
      );
      const raw = { status: 200, value: "---\ntype: demo/Card\n---\n" };
      assert.deepEqual(run(client, ["show", "work/42"], local, { ...get, accept: md }, raw), raw);
    }
    const doc = { status: 200, value: source };
    assert.deepEqual(run("bdp", ["list"], terminal, { ...list, accept: md }, doc), doc);
    assert.deepEqual(run("bdp", ["list"], { ...terminal, preferred: "absent" }, intrinsic, pipe), {
      status: 200,
      display: [[...identity, ["name", "Top"], ["count", 0]]],
    });
    assert.deepEqual(run("bdp", ["list"], { ...terminal, preferred: "absent" }, intrinsic), {
      status: 200,
      display: [],
    });
    const showArgs = ["show", "work/42"];
    const projected = { status: 200, value: { ...record, body: { flag: false, count: 0 } } };
    const exactURL =
      base +
      "work/42?select=%7B%22include%22%3A%5B%22%2Fbody%2Fflag%22%2C%22%2Fbody%2Fmissing%22%2C%22%2Fbody%2Fcount%22%5D%7D";
    for (const client of ["bd", "bdp"]) {
      const selected = {
        ...show,
        url: exactURL,
        route: client === "bd" ? "intrinsic" : "installed",
      };
      const ctx = { preferred: client === "bd" ? "absent" : "available", select };
      assert.deepEqual(run(client, showArgs, ctx, selected, projected), projected);
      const refused = { status: 403 };
      assert.deepEqual(run(client, showArgs, ctx, selected, refused), refused);
    }
    run("bdp", ["list"], { ...available, select, selector: false });
    for (const selector of [true, undefined]) {
      const req = { ...list, body: { arguments: { select } } };
      const rows = { status: 200, value: [projected.value] };
      assert.deepEqual(run("bdp", ["list"], { ...available, select, selector }, req, rows), rows);
      const denied = { status: 403 };
      assert.deepEqual(
        run("bdp", ["list"], { ...available, select, selector }, req, denied),
        denied,
      );
    }
    assert.deepEqual(present([record], { descriptor, select }), output);
    assert.deepEqual(present([projected.value], { descriptor, select }), output);
    assert.deepEqual(present([{ id: record.id, type: record.type }], { descriptor }), [identity]);
    assert.deepEqual(present([record], { descriptor, select: { include: [] } }), [identity]);
  }
};
