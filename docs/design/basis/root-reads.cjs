// CLI §3. Synthetic descriptor projections after bootstrap. The adapter
// supplies compatibility and equivalence judgments for the exact request.
// Native calls capture argv, without inventing a native transport.
"use strict";

const assert = require("node:assert/strict");

const nonempty = (s) => typeof s === "string" && s.length > 0;
function path(id, error = "inventory") {
  if (
    !nonempty(id) ||
    id.includes("@") ||
    id.split("/").some((part) => ["", ".", "..", "-"].includes(part))
  )
    throw Error(error);
  return id.split("/").map(encodeURIComponent).join("/");
}
const core = "urn:example:core";
const member = (memberName, id, extra = {}) => ({
  id: { id },
  body: { packageAuthority: core, memberName, compatible: true, ...extra },
});

// Finish visible discovery before considering compatibility. There is no
// package lookup, speculative invocation or retry on another route.
function choose(request, discovery) {
  const { client, explicit, native, verb, intrinsic } = request;
  if (explicit === "intrinsic") {
    if (!intrinsic) throw Error("unsupported");
    return "intrinsic";
  }
  if (client === "bd" && explicit !== "installed") {
    if (native === "available") return "native";
    if (explicit || native !== "absent" || !intrinsic) throw Error("native");
    return "intrinsic";
  }
  const matches = [];
  for (const page of discovery()) {
    if (!Array.isArray(page)) throw Error("inventory");
    for (const item of page) {
      path(item?.id?.id);
      if (
        !nonempty(item.body?.packageAuthority) ||
        !URL.canParse(item.body.packageAuthority) ||
        !nonempty(item.body.memberName) ||
        typeof item.body.compatible !== "boolean"
      )
        throw Error("inventory");
      if (item.body.packageAuthority === core && item.body.memberName === verb) matches.push(item);
    }
  }
  if (matches.length > 1) throw Error("ambiguous");
  if (!matches.length) {
    if (explicit || !intrinsic) throw Error("absent");
    return "intrinsic";
  }
  const [match] = matches;
  if (!match.body.compatible) throw Error("incompatible");
  if (!explicit && intrinsic && request.equivalent) return "intrinsic";
  return { id: match.id.id };
}

module.exports = () => {
  const show = member("show", "views/s");
  const list = member("list", "actions/l");
  const unrelated = [
    member("delete", "actions/d"),
    member("list", "core/list", { packageAuthority: "urn:example:other" }),
    member("show", "core/show", { packageAuthority: "urn:example:other" }),
  ];
  const selected = { select: { include: ["/body/title"] } };
  const target = { id: "work/42", rev: "r7" };
  const denial = { status: 403, code: "forbidden" };
  const empty = { status: 200, items: [] };
  for (const base of ["https://example.org/", "https://example.org/blog/"]) {
    const inventory = `${base}-/operations`;
    const next = `${base}-/pages/next`;
    const showGet = ["GET", `${base}work/42?revision=r7`];
    const listGet = ["GET", `${base}-/list`];
    const showCall = ["POST", `${base}views/s/-/call`, { arguments: { target } }];
    const listCall = ["POST", `${base}actions/l/-/call`, { arguments: {} }];
    const nativeList = ["list", "--status", "open", "--json"];
    const nativeShow = ["show", "work/42@r7"];
    const standard = { client: "bdp", intrinsic: true, verb: "list" };
    const pinned = { ...standard, verb: "show", equivalent: true };
    const projected = { ...standard, intrinsic: false, args: selected };
    const bd = { ...standard, client: "bd", native: "available", argv: nativeList };

    // Only the service fixture sees the full installation set. A terminal
    // error after a valid first page is never an authoritative end.
    const run = (options, pages, expected, outcome = empty) => {
      const bootstrap = [];
      const continuations = [];
      const requests = [];
      const request = structuredClone(options);
      const caller = request.caller ?? "alice";
      function* discover() {
        for (const [i, page] of pages.entries()) {
          bootstrap.push([caller, i === 0 ? inventory : next]);
          if (!Array.isArray(page)) throw Error("inventory");
          yield page.filter((item) => !item.visibleTo || item.visibleTo === caller);
        }
      }
      const invoke = () => {
        const route = choose(request, discover);
        const args = { ...request.args };
        if (request.verb === "list") {
          const maximum =
            route === "intrinsic" ? request.intrinsicMaximum : request.installedMaximum;
          if (args.limit > maximum || (request.afterId !== undefined && !request.scan))
            throw Error("unsupported");
          if (request.afterId !== undefined) path(request.afterId, "unsupported");
          if (request.scan) {
            if (args.sort) throw Error("unsupported");
            if (route === "intrinsic") {
              args.orderById = true;
              if (request.afterId !== undefined) args.afterId = request.afterId;
            } else {
              const field = ["id", "id"];
              args.sort = [{ field, direction: "asc" }];
              if (request.afterId !== undefined)
                args.where = [
                  ...(args.where ?? []),
                  { kind: "compare", field, op: "gt", value: request.afterId },
                ];
            }
          }
        }
        const operand = request.target ?? target;
        if (route === "native") requests.push(["native", request.argv]);
        else if (route === "intrinsic") {
          if (request.verb === "list") {
            const url = new URL("-/list", base);
            for (const [name, value] of Object.entries(args)) {
              if (!["limit", "includeSystem", "orderById", "afterId"].includes(name))
                throw Error("unsupported");
              url.searchParams.set(name, value);
            }
            requests.push(["GET", url.href]);
          } else {
            const url = new URL("./" + path(operand.id), base);
            if (operand.rev) url.searchParams.set("revision", operand.rev);
            if (args.select) url.searchParams.set("select", JSON.stringify(args.select));
            requests.push(["GET", url.href]);
          }
        } else {
          const input = request.verb === "show" ? { target: operand, ...args } : args;
          requests.push(["POST", `${base}${path(route.id)}/-/call`, { arguments: input }]);
        }
        if (outcome === "timeout") throw Error("timeout");
        if (outcome.next && request.follow) continuations.push(["GET", outcome.next]);
        return structuredClone(outcome);
      };
      if (typeof expected === "string") assert.throws(invoke, { message: expected });
      else if (outcome === "timeout") assert.throws(invoke, /timeout/);
      else assert.deepEqual(invoke(), outcome);
      assert.deepEqual(requests, typeof expected === "string" ? [] : [expected]);
      const reads = pages.map((_, i) => [options.caller ?? "alice", i === 0 ? inventory : next]);
      assert.deepEqual(bootstrap, reads);
      assert.deepEqual(request, options);
      return continuations;
    };

    for (const items of [[], unrelated]) {
      run(pinned, [items], showGet);
      run(standard, [items], listGet);
      run(projected, [items], "absent");
    }
    run(pinned, [[list]], showGet);
    run(standard, [[show]], listGet);
    run({ ...pinned, equivalent: false }, [[list]], showGet);
    run({ ...pinned, equivalent: false }, [[show]], showCall);
    run(standard, [[list]], listCall);
    run(standard, [unrelated, [list]], listCall);
    run({ ...pinned, equivalent: false }, [unrelated, [show]], showCall);
    run({ ...standard, equivalent: true }, [[list]], listGet);
    run(pinned, [[show]], showGet);
    run(
      { ...pinned, args: selected },
      [[show]],
      [
        "GET",
        `${base}work/42?revision=r7&select=%7B%22include%22%3A%5B%22%2Fbody%2Ftitle%22%5D%7D`,
      ],
    );
    run(projected, [[list]], ["POST", listCall[1], { arguments: selected }]);
    const scan = {
      ...standard,
      scan: true,
      args: { limit: 2 },
      intrinsicMaximum: 2,
      installedMaximum: 1,
    };
    run(scan, [[]], ["GET", listGet[1] + "?limit=2&orderById=true"]);
    const later = { ...scan, afterId: "notes/2" };
    const resumed = ["GET", listGet[1] + "?limit=2&orderById=true&afterId=notes%2F2"];
    run(later, [[]], resumed, { status: 422, code: "limit-exceeded" });
    run(later, [[list]], "unsupported");
    run({ ...later, scan: false }, [[]], "unsupported");
    for (const items of [[], [list]]) {
      const options = { ...scan, installedMaximum: 2 };
      for (const afterId of ["", "a/", "a/../b", "a/-", "@", "notes/2@r7"])
        run({ ...options, afterId }, [items], "unsupported");
      run({ ...options, scan: false, afterId: "a" }, [items], "unsupported");
      run({ ...options, args: { sort: [{ field: ["body", "date"] }] } }, [items], "unsupported");
    }
    run(
      { ...scan, afterId: "notes/%40" },
      [[]],
      ["GET", listGet[1] + "?limit=2&orderById=true&afterId=notes%2F%2540"],
    );
    run(
      { ...later, installedMaximum: 2 },
      [[list]],
      [
        "POST",
        listCall[1],
        {
          arguments: {
            limit: 2,
            sort: [{ field: ["id", "id"], direction: "asc" }],
            where: [{ kind: "compare", field: ["id", "id"], op: "gt", value: "notes/2" }],
          },
        },
      ],
    );
    for (const limit of [0, 8]) {
      const request = { ...standard, equivalent: true, args: { limit } };
      for (const items of [[], [list]])
        run(request, [items], ["GET", `${base}-/list?limit=${limit}`]);
    }
    run({ ...standard, args: selected }, [[]], "unsupported");
    run(
      { ...pinned, target: { id: "work/a#b?%2D", rev: "r7" } },
      [[]],
      ["GET", `${base}work/a%23b%3F%252D?revision=r7`],
    );
    run(
      { ...pinned, explicit: "installed", args: selected },
      [[show]],
      ["POST", showCall[1], { arguments: { target, ...selected } }],
    );
    run(
      standard,
      [[member("list", "a/%2D#")]],
      ["POST", `${base}a/%252D%23/-/call`, { arguments: {} }],
    );
    for (const bad of [
      member("list", 42),
      member("list", "a/-"),
      member("list", "a", { packageAuthority: 5 }),
      member("list", "a", { compatible: "false" }),
      member(7, "a"),
    ])
      run(standard, [[bad]], "inventory");
    const hiddenPackage = { ...list, packageVisible: false };
    run(standard, [[hiddenPackage]], listCall);
    const privateMember = { ...list, visibleTo: "bob" };
    run(standard, [[privateMember]], listGet);
    run({ ...standard, caller: "bob" }, [[privateMember]], listCall);
    run(standard, [[privateMember]], listGet);

    for (const [options, item] of [
      [standard, list],
      [pinned, show],
    ]) {
      const incompatible = member(options.verb, "late/read", { compatible: false });
      run(options, [[incompatible]], "incompatible");
      run(options, [[item], [incompatible]], "ambiguous");
      run(options, [[item], [member(options.verb, "late/read")]], "ambiguous");
      for (const failure of [denial, "truncated", [{}]]) {
        run(options, [failure], "inventory");
        run(options, [[], failure], "inventory");
        run(options, [[item], failure], "inventory");
      }
      run({ ...options, explicit: "installed" }, [[]], "absent");
      run(
        { ...options, explicit: "installed" },
        [[item]],
        options.verb === "show" ? showCall : listCall,
      );
    }
    run({ ...projected, explicit: "intrinsic" }, [], "unsupported");
    run({ ...standard, explicit: "intrinsic" }, [], listGet);
    run({ ...bd, argv: ["list"], explicit: "installed" }, [[list]], listCall);
    run({ ...bd, argv: ["list"], explicit: "installed" }, [[]], "absent");
    run({ ...bd, native: "absent", explicit: "native" }, [], "native");
    run({ ...bd, native: "absent", intrinsic: false }, [], "native");
    for (const native of ["unsupported-option", "unknown", "denied"])
      run({ ...bd, native }, [], "native");
    // The installed inventory cursor and the requested result cursor
    // are distinct. Following one result Page takes no second Call.
    const firstPage = {
      status: 200,
      items: [{ id: target, type: "Post" }],
      next: `${base}-/pages/result`,
    };
    const walk = run({ ...standard, follow: true }, [unrelated, [list]], listCall, firstPage);
    assert.deepEqual(walk, [["GET", `${base}-/pages/result`]]);
    assert.deepEqual(run(standard, [[list]], listCall, firstPage), []);
    for (const includeSystem of [false, true]) {
      const args = { limit: 2, includeSystem };
      const options = { ...standard, args, follow: true };
      const get = ["GET", `${base}-/list?limit=2&includeSystem=${includeSystem}`];
      const post = ["POST", listCall[1], { arguments: args }];
      assert.deepEqual(run(options, [[list]], post, firstPage), walk);
      assert.deepEqual(run({ ...options, equivalent: true }, [[list]], get, firstPage), walk);
      run(options, [[]], get, denial);
      run(options, [[list]], post, denial);
    }
    // Repeat operands independently, retaining the miss at its position.
    for (const [operand, expected, result] of [
      [target, showGet, { status: 200 }],
      [{ id: "work/missing" }, ["GET", `${base}work/missing`], { status: 404 }],
      [target, showGet, { status: 200 }],
    ])
      run({ ...pinned, target: operand }, [[show]], expected, result);
    for (const result of [empty, denial, { status: 404 }, { status: 503 }, "timeout"]) {
      run(standard, [[list]], listCall, result);
      run(standard, [[]], listGet, result);
      run(pinned, [[show]], showGet, result);
      run({ ...pinned, equivalent: false }, [[show]], showCall, result);
      run(bd, [], ["native", nativeList], result);
      run({ ...bd, verb: "show", argv: nativeShow }, [], ["native", nativeShow], result);
      run({ ...bd, native: "absent", verb: "show", argv: nativeShow }, [], showGet, result);
    }
  }
};
