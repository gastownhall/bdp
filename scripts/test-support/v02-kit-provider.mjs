// Small wire fixture for CHECKER regression tests, not a substitute for provider staging.
import catalog from "../../specs/generated/openapi/core.openapi.json" with { type: "json" };
import http from "node:http";
import { randomUUID } from "node:crypto";
import { isDeepStrictEqual } from "node:util";
export async function serveFixture(mutation = "none") {
  const extended = mutation.startsWith("extended") || mutation === "openapi-missing-type";
  let origin;
  const caps = {
    core: {
      show: { selector: true },
      enumerate: {
        conditions: [
          "compare",
          "matches",
          "has",
          "missing",
          "contains",
          "contains-any",
          "excludes",
          "is-type",
          "not",
        ],
        selector: true,
        sort: false,
        compactFilter: false,
        maxLimit: 2,
      },
      pull: { sse: false, jsonl: true, filter: false, selector: false },
      export: { revisions: false, selector: false },
    },
    scope: {
      storageClasses: ["durable"],
      revisionModel: "versioned",
      idModel: "permanent",
    },
    packs: { stdlib: { query: { via: true }, count: {} } },
  };
  // A scope advertising the alias overlay (core.lumen.md#Alias). `aliases` holds an alias and
  // serves the overlay; `aliases-advertised` advertises it with no alias to read through;
  // `aliases-no-overlay` does not resolve a name; `aliases-no-content-location` resolves without
  // naming the target.
  const aliased = mutation.startsWith("aliases");
  if (aliased) caps.scope.aliases = {};
  // A reusable/unversioned scope (reusable requires unversioned): the model-gated
  // §4 guarantees relax here (guarantee 1 "never reused" and guarantee 5 "revision changes"
  // are vacuous), so the kit must NOT fail them by model, only by offering.
  if (mutation === "reusable") {
    caps.scope.revisionModel = "unversioned";
    caps.scope.idModel = "reusable";
  }
  // A Core 0.2.3 scope that takes writes, advertising each write primitive with its guard
  // members (core.lumen.md#§3.3) and `call` (core.lumen.md#CallCaps). The read-only profile must admit the
  // record at discovery and then refuse the scope at core.read-only, not at discovery.
  if (mutation === "read-write")
    Object.assign(caps.core, {
      create: { serverAllocatesId: true, clientProposedId: true, idempotencyKey: false },
      put: { ifRevision: true, ifAbsent: true, precondition: false, revive: false },
      patch: { ifRevision: true, precondition: false },
      delete: { ifRevision: true, precondition: false, dryRun: false },
      import: { historyRestore: false },
      call: {},
    });
  // The scope's data is Durable, as a store's authored resources are; its capabilities and
  // changefeed channel are Intrinsic, computed by the service and not stored (core.lumen.md#StorageClass).
  const wrap = (id, type, body, kind = "durable") => ({
    id: { id, rev: "1" },
    type,
    body,
    storageClass: kind,
  });
  const a = wrap("a", "note", { title: "Alpha", priority: 10, tags: ["red"] }),
    b = wrap("b", "note/task", { title: "Beta", priority: 2, tags: ["blue"] }),
    c = wrap("c", "notebook", { title: "Gamma", priority: 0, tags: [] });
  const data = [
    a,
    b,
    c,
    wrap("edge/ab", "edge", { source: { id: "a" }, target: { id: "b" } }),
    wrap("sys/capabilities", "capabilities", caps, "intrinsic"),
    wrap(
      "sys/changes",
      "channel",
      {
        // Channel is a PackageMember (core.lumen.md#Channel) and its schemas are BeadSchema values (core.lumen.md#BeadSchema).
        memberName: "sys/changes",
        direction: "source",
        pushSchema: null,
        pullSchema: {
          kind: "json-type",
          jsonSchema: { kind: "inline", text: '{"type":"object"}' },
        },
        retention: { kind: "forever" },
        cardinality: "broadcast",
      },
      "intrinsic",
    ),
  ];
  if (aliased && mutation !== "aliases-advertised")
    data.push(wrap("sys/aliases/alpha", "alias", { target: { id: "a" } }));
  // Under `unversioned` a resource carries no `rev` (RevisionModel#1 / resource contract).
  if (mutation === "reusable") for (const r of data) delete r.id.rev;
  if (extended) {
    a.body.text = "Alpha reference content ".repeat(6);
    b.body.text = "Beta reference content ".repeat(6);
    a.body.kind = b.body.kind = "article";
    a.body.ordinal = 2;
    b.body.ordinal = 10;
    c.body.ordinal = 0;
    b.type = "note";
    caps.core.enumerate.sort = true;
    caps.packs.stdlib.query.sortOrder = "scalar";
    caps.core.pull.sse = true;
    caps.core.revisions = { selector: false };
    caps.core.export.revisions = true;
    Object.assign(caps.packs.stdlib, {
      search: { modes: ["lexical"] },
      graph: { maxGraphDepth: 4 },
      duplicates: {},
      similar: { similarityModes: ["lexical"] },
      lint: {},
    });
    data.push(wrap("edge/ba", "edge", { source: { id: "b" }, target: { id: "a" } }));
    // The types are declared by BeadType beads (core.lumen.md#BeadType), installed members at
    // /sys/packages/<binding>/<memberName> (core.lumen.md#PathString). `notebook` refines `note`, and its path does
    // not sit beneath `note/`: `is-a` reads the declared `supertypes`, never the path (core.lumen.md#listCondition).
    const declare = (memberName, parent) =>
      wrap(
        `sys/packages/kit/${memberName}`,
        "beadtype",
        {
          memberName,
          about: `The kit's ${memberName} type.`,
          ...(parent ? { refines: { type: parent } } : {}),
          bodySchema: {
            kind: "record",
            properties: [
              {
                name: "title",
                type: { kind: "scalar", of: "string" },
                required: true,
                about: "A short title.",
                metadata: { "kit.ui": { label: "Title" } },
              },
            ],
            open: true,
          },
          supertypes: parent ? [{ type: parent }] : [],
        },
        "intrinsic",
      );
    const decl = declare("note");
    decl.metadata = {
      lint: [{ field: ["body", "published"], required: true, message: "Publication date missing" }],
    };
    data.push(decl, declare("notebook", "note"));
  }
  // The standard library's operations are installed members too: each an Operation resource at
  // /sys/packages/stdlib/<memberName>, called at that path (core.lumen.md#PathString, core.lumen.md#Operation, core.lumen.md#call).
  // Core's Capabilities names no package (core.lumen.md#Capabilities), so the bounds an operation states are served
  // in a `packs` member or, with mutation `stdlib-on-operations`, as each Operation's own
  // `metadata.capabilities`. Mutation `stdlib-short-form` answers only at the dropped
  // `stdlib/<op>` address and installs nothing.
  const offered = Object.keys(caps.packs.stdlib);
  const stdlibCall =
    mutation === "stdlib-short-form"
      ? /^\/stdlib\/([a-z]+)\/-\/call$/
      : /^\/sys\/packages\/stdlib\/([a-z]+)\/-\/call$/;
  if (mutation !== "stdlib-short-form")
    for (const name of offered) {
      const operation = wrap(
        `sys/packages/stdlib/${name}`,
        "operation",
        {
          memberName: name,
          // A member, its parameters and its return clause carry `about` and `metadata` (#881).
          about: mutation === "descriptor-about-not-text" ? 42 : `The standard library's ${name}.`,
          signature: {
            parameters: [
              {
                name: "kitProbe",
                type: { kind: "scalar", of: "string" },
                required: false,
                about: "Never sent by the kit.",
                metadata: { "kit.ui": { hidden: true } },
              },
            ],
            returns: {
              about: "The operation's answer.",
              metadata:
                mutation === "descriptor-returns-metadata-not-object" ? "x" : { "kit.ui": {} },
            },
          },
          safe: true,
        },
        "intrinsic",
      );
      if (mutation === "stdlib-on-operations")
        operation.metadata = { capabilities: caps.packs.stdlib[name] };
      data.push(operation);
    }
  if (mutation === "stdlib-on-operations") delete caps.packs;
  const supertypes = (r) =>
    data.find((d) => d.type === "beadtype" && d.body.memberName === r.type)?.body.supertypes ?? [];
  const field = (r, path) => {
    let x = r;
    for (const p of path) {
      if (x === null || typeof x !== "object" || !Object.hasOwn(x, p)) return { exists: false };
      x = x[p];
    }
    return { exists: true, value: x };
  };
  // The nine closed envelope roots (core.lumen#listCondition). A root-addressed `FieldPath`'s first
  // segment must be one of these; a sort key naming anything else faults 400, the same malformed-field
  // rule core.lumen#SortKey inherits from Filter.
  const ENVELOPE_ROOTS = [
    "id",
    "authority",
    "type",
    "body",
    "metadata",
    "provenance",
    "createdAt",
    "storageClass",
    "retired",
  ];
  // Kept separate from the checker reference evaluator. Tests below also assert literal results.
  function match(c, r) {
    // `not` matches exactly when its one inner condition does not (core.lumen.md#listCondition).
    if (c.kind === "not") return !match(c.condition, r);
    // isType takes a TypeRef and matches `exact` or `is-a` (core.lumen.md#listCondition); anything else is a
    // malformed filter. Mutation `extended-istype-prefix` scans the type path instead of reading
    // the declared supertypes, as a provider from before #653 did.
    if (c.kind === "is-type") {
      if (typeof c.type?.type !== "string" || !["exact", "is-a", undefined].includes(c.match))
        throw Object.assign(Error(), { status: 400, code: "invalid-parameter" });
      if (r.type === c.type.type) return true;
      if (c.match === "exact") return false;
      return mutation === "extended-istype-prefix"
        ? r.type.startsWith(`${c.type.type}/`)
        : supertypes(r).some((t) => t.type === c.type.type);
    }
    const f = field(r, c.field);
    if (c.kind === "has") return f.exists;
    if (c.kind === "missing") return !f.exists;
    if (!f.exists) return false;
    const x = f.value;
    if (c.kind === "matches") {
      if (typeof x !== "string") return false;
      if (c.using === "substring") return x.includes(c.pattern);
      if (c.using === "glob") return c.pattern === "*" || x === c.pattern;
      throw Error();
    }
    if (c.kind === "contains")
      return Array.isArray(x) && x.some((y) => isDeepStrictEqual(y, c.value));
    if (c.kind === "contains-any")
      return Array.isArray(x) && x.some((y) => c.values.some((z) => isDeepStrictEqual(y, z)));
    if (c.kind === "excludes")
      return Array.isArray(x) && !x.some((y) => isDeepStrictEqual(y, c.value));
    if (c.op === "eq") return isDeepStrictEqual(x, c.value);
    if (c.op === "ne") return !isDeepStrictEqual(x, c.value);
    if (c.op === "in") return c.value.some((y) => isDeepStrictEqual(x, y));
    // An ordering comparison matches only a value of the operand's JSON type, and orders within it
    // (core.lumen.md#listCondition, the ruling on #766). Mutation `lexical-compare` compares the two
    // values as text, as a provider from before the #610 ruling did.
    if (mutation === "lexical-compare") {
      const l = String(x),
        rvalue = String(c.value);
      return { lt: l < rvalue, le: l <= rvalue, gt: l > rvalue, ge: l >= rvalue }[c.op];
    }
    const place = (v) => [null, false, true].indexOf(v) + 1 || { number: 4, string: 5 }[typeof v];
    if (!place(x) || !place(c.value)) return false;
    if ((x === null ? "null" : typeof x) !== (c.value === null ? "null" : typeof c.value))
      return false;
    const codePoints = (v) => [...v].map((ch) => ch.codePointAt(0));
    const text = (l, rvalue) => {
      for (let i = 0; i < Math.max(l.length, rvalue.length); i++)
        if (l[i] !== rvalue[i]) return (l[i] ?? -1) - (rvalue[i] ?? -1);
      return 0;
    };
    const order =
      place(x) - place(c.value) ||
      (typeof x === "number"
        ? x - c.value
        : typeof x === "string"
          ? text(codePoints(x), codePoints(c.value))
          : 0);
    return { lt: order < 0, le: order <= 0, gt: order > 0, ge: order >= 0 }[c.op];
  }
  function admit(expr) {
    if (!expr || typeof expr !== "object" || Array.isArray(expr)) throw Error();
    const keys = {
      all: ["kind", "of"],
      any: ["kind", "of"],
      not: ["kind", "expr"],
      cond: ["kind", "condition"],
      via: ["kind", "edge", "direction", "where"],
    }[expr.kind];
    if (!keys || Object.keys(expr).some((k) => !keys.includes(k))) throw Error();
    if (["all", "any"].includes(expr.kind)) {
      if (!Array.isArray(expr.of)) throw Error();
      expr.of.forEach(admit);
    }
    if (expr.kind === "not") admit(expr.expr);
    if (expr.kind === "via" && expr.where) admit(expr.where);
    if (
      expr.kind === "cond" &&
      !Array.isArray(expr.condition.field) &&
      expr.condition.kind !== "is-type"
    )
      throw Error();
  }
  function predicate(expr, r) {
    switch (expr.kind) {
      case "all":
        return expr.of.every((x) => predicate(x, r));
      case "any":
        return expr.of.some((x) => predicate(x, r));
      case "not":
        return !predicate(expr.expr, r);
      case "cond":
        return match(expr.condition, r);
      case "via":
        return data
          .filter((x) => x.type === expr.edge)
          .some((edge) => {
            const inbound = mutation === "via-direction" ? false : expr.direction === "in";
            const from = inbound ? edge.body.target : edge.body.source,
              to = inbound ? edge.body.source : edge.body.target;
            const neighbor = data.find((r) => r.id.id === to.id);
            return from.id === r.id.id && (!expr.where || predicate(expr.where, neighbor));
          });
    }
  }
  function select(r, s) {
    if (!s) return structuredClone(r);
    if (s.include?.includes("")) return structuredClone(r);
    const out = s.include ? { id: r.id, type: r.type } : structuredClone(r);
    if (s.include?.includes("/body/title") && r.body.title !== undefined)
      out.body = { title: r.body.title };
    if (s.omit?.includes("/body")) delete out.body;
    return mutation === "selector" ? structuredClone(r) : out;
  }
  // A read's selector: `?select=<JSON>` is the complete form, and `?include=` / `?omit=`
  // (comma-separated JSON Pointers, the leading `/` optional) and `?expand=` (comma-separated names)
  // are the baseline params it lowers to (core.lumen.md#selector). Mutation
  // `selector-params-ignored` honors only `?select=`.
  const selectorOf = (url) => {
    if (url.searchParams.has("select")) return JSON.parse(url.searchParams.get("select"));
    if (mutation === "selector-params-ignored") return undefined;
    const s = {};
    for (const k of ["include", "omit"])
      if (url.searchParams.has(k))
        s[k] = url.searchParams
          .get(k)
          .split(",")
          .map((p) => (p === "" || p.startsWith("/") ? p : `/${p}`));
    if (url.searchParams.has("expand")) s.expand = url.searchParams.get("expand").split(",");
    return Object.keys(s).length ? s : undefined;
  };
  const token = (stream, selection, offset) =>
    Buffer.from(JSON.stringify({ stream, selection, offset })).toString("base64url");
  const position = (t, stream, selection) => {
    const c = JSON.parse(Buffer.from(t, "base64url"));
    if (c.stream !== stream || (mutation !== "cursor-unbound" && c.selection !== selection))
      throw Error();
    return c.offset;
  };
  // `enumerate` and `revisions` open a channel (core.lumen.md#enumerate): the first answer carries up
  // to `limit` members and, when more remain or `limit` is 0, a channel holding every member from
  // the first, with the cursor where `items` stops. A channel never changes once opened, and this
  // fixture never retires one.
  const channels = new Map();
  const bound = (raw) => {
    if (raw === null) return undefined;
    if (!/^\d+$/.test(raw))
      throw Object.assign(Error(), { status: 400, code: "invalid-parameter" });
    const ceiling = caps.core.enumerate.maxLimit;
    if (mutation === "overlimit-refused" && Number(raw) > ceiling)
      throw Object.assign(Error(), { status: 400, code: "limit-exceeded" });
    return Math.min(Number(raw), ceiling);
  };
  const open = (items, url) => openWith(items, bound(url.searchParams.get("limit")));
  const openWith = (items, limit) => {
    const n = limit ?? Math.min(items.length, caps.core.enumerate.maxLimit);
    if (limit !== 0 && items.length <= n) return { items };
    const id = `sys/channels/${channels.size + 1}`;
    channels.set(id, items);
    return n === 0
      ? { items: [], channel: { id } }
      : { items: items.slice(0, n), channel: { id }, cursor: token(id, "", n) };
  };
  const pullChannel = (id, url) => {
    const items = channels.get(id);
    if (url.searchParams.has("from")) throw Object.assign(Error(), { status: 400 });
    const start = url.searchParams.has("after")
      ? position(url.searchParams.get("after"), id, "")
      : 0;
    const limit = bound(url.searchParams.get("limit")) ?? caps.core.enumerate.maxLimit;
    const end = Math.min(items.length, start + limit);
    return end < items.length
      ? { items: items.slice(start, end), cursor: token(id, "", end) }
      : { items: items.slice(start, end) };
  };
  const sorted = (items, sort) =>
    !sort || mutation === "extended-sort"
      ? items
      : [...items].sort((a, b) => {
          for (const k of sort) {
            const left = field(a, k.field).value,
              right = field(b, k.field).value,
              x = typeof left === "number" && typeof right === "number" ? left : String(left),
              y = typeof left === "number" && typeof right === "number" ? right : String(right),
              n = x < y ? -1 : x > y ? 1 : 0;
            if (n) return k.direction === "desc" ? -n : n;
          }
          return a.id.id < b.id.id ? -1 : a.id.id > b.id.id ? 1 : 0;
        });
  function optional(name, args, items, fail) {
    if (name === "search") {
      if (args.mode && args.mode !== "lexical") fail(422, "search-mode-unsupported");
      const matches = items
        .filter((r) => JSON.stringify(r.body).toLowerCase().includes(args.text.toLowerCase()))
        .slice(0, args.limit ?? 20)
        .map((r) => ({
          resource: args.select ? select(r, args.select) : r.id,
          score: 1,
          snippet: r.body.text ?? r.body.title,
        }));
      return mutation === "extended-search" ? { items: matches, cursor: null } : matches;
    }
    if (name === "graph") {
      if (args.depth > 4) fail(422, "graph-depth-exceeded");
      const dir = args.direction ?? "out",
        depth = args.depth ?? 1,
        depths = new Map(args.roots.map((r) => [r.id, 0])),
        queue = [...depths.keys()],
        edges = new Map();
      for (const current of queue) {
        if (depths.get(current) >= depth) continue;
        for (const edge of data.filter((r) => r.body.source && r.body.target)) {
          if (
            args.edgeTypes &&
            !args.edgeTypes.some((t) => edge.type === t || edge.type.startsWith(`${t}/`))
          )
            continue;
          const next = [];
          if (dir !== "in" && edge.body.source.id === current) next.push(edge.body.target.id);
          if (dir !== "out" && edge.body.target.id === current) next.push(edge.body.source.id);
          for (const id of next) {
            edges.set(edge.id.id, {
              edge: edge.id,
              type: edge.type,
              source: edge.body.source,
              target: edge.body.target,
            });
            if (!depths.has(id)) {
              depths.set(id, depths.get(current) + 1);
              queue.push(id);
            }
          }
        }
      }
      return {
        nodes: queue.map((id) => ({
          resource: data.find((r) => r.id.id === id).id,
          depth: depths.get(id),
        })),
        edges: mutation === "extended-graph" ? [] : [...edges.values()],
      };
    }
    if (name === "duplicates") {
      if (!args.fields) fail();
      const groups = new Map();
      for (const r of items.filter(
        (r) => r.type === args.type || r.type.startsWith(`${args.type}/`),
      )) {
        const k = JSON.stringify(args.fields.map((f) => field(r, f).value));
        groups.set(k, [...(groups.get(k) ?? []), r.id]);
      }
      return mutation === "extended-duplicates"
        ? [{ members: [a.id] }]
        : [...groups.values()].filter((g) => g.length > 1).map((members) => ({ members }));
    }
    if (name === "similar") {
      if (args.mode && args.mode !== "lexical") fail(422, "similarity-mode-unsupported");
      const selected = items.filter(
          (r) => r.type === args.type || r.type.startsWith(`${args.type}/`),
        ),
        pairs = [];
      for (let i = 0; i < selected.length; i++)
        for (let j = i + 1; j < selected.length; j++)
          if ((args.threshold ?? 0) <= 0.5)
            pairs.push({
              a: selected[i].id,
              b: mutation === "extended-similar" ? selected[i].id : selected[j].id,
              score: 0.5,
            });
      return pairs.slice(0, args.limit ?? 20);
    }
    if (name === "lint")
      return mutation === "extended-lint"
        ? []
        : items
            .filter((r) => r.type === "note" && !r.body.published)
            .slice(0, args.limit ?? 100)
            .map((r) => ({ resource: r.id, findings: ["Publication date missing"] }));
  }
  const server = http.createServer(async (req, res) => {
    // Model an HTTP server rejecting a malformed request target before routing.
    // This is not a BDP reply and deliberately carries no protocol headers.
    if (mutation === "extended-edge-parser" && /%(?![0-9a-f]{2})/i.test(req.url)) {
      res.writeHead(400, { "Content-Type": "text/html" });
      res.end("<h1>400 Bad Request</h1>");
      return;
    }
    const url = new URL(req.url, origin),
      method = req.method;
    let code = 200,
      contentType = "application/json",
      value;
    const cause = req.headers["bdp-cause"] ?? randomUUID();
    res.setHeader("BDP-Cause", cause);
    const fail = (status = 400, code = "invalid-parameter") => {
      throw Object.assign(Error(), { status, code });
    };
    try {
      const bytes = ["bdp-cause", "bdp-provenance", "bdp-metadata"].reduce(
        (n, k) => n + Buffer.byteLength(req.headers[k] ?? ""),
        0,
      );
      if (bytes > (mutation === "context-floor" ? 4095 : 4096)) fail(413, "request-too-large");
      if (!["GET", "HEAD", "POST"].includes(method)) fail(405, "capability-not-supported");
      const format =
        url.searchParams.get("transport") ??
        (req.headers.accept === "application/jsonl"
          ? "jsonl"
          : req.headers.accept === "text/event-stream"
            ? "sse"
            : undefined);
      const accept = req.headers.accept;
      if (accept === "text/html" || accept?.startsWith("application/json;q=0"))
        fail(406, "capability-not-supported");
      // The changefeed is a source channel (core.lumen.md#§3.2): `push` rides the action fence
      // at POST /{channel}/-/push (core.lumen.md#push) and a source refuses it 405 `channel-not-pushable` (core.lumen.md#push,
      // core.lumen.md#D.8). Mutation `extended-pushable-feed` accepts it instead.
      if (method === "POST" && url.pathname === "/sys/changes/-/push") {
        if (mutation !== "extended-pushable-feed") fail(405, "channel-not-pushable");
        value = { acceptedThrough: 0, credit: 0, results: [] };
      } else if (method === "POST") {
        const name = stdlibCall.exec(url.pathname)?.[1];
        if (!offered.includes(name)) fail(405, "capability-not-supported");
        const chunks = [];
        for await (const chunk of req) chunks.push(chunk);
        const input = JSON.parse(Buffer.concat(chunks));
        const args = Object.fromEntries(input.arguments.map((a) => [a.name, a.value]));
        let where = args.where ?? { kind: "all", of: [] };
        try {
          admit(where);
        } catch {
          if (mutation !== "malformed-query") fail(400, "malformed-query");
          where = { kind: "any", of: [] };
        }
        const items = sorted(
          data.filter((r) => predicate(where, r)),
          args.sort,
        );
        let result;
        if (url.pathname.includes("count")) result = items.length;
        else if (name === "query") {
          // stdlib query (stdlib.lumen#query) takes `limit`, not a `request` record: an argument it
          // does not declare, or a negative `limit`, faults on the call ([query-checked-on-call]).
          // The reply holds the first resources and, when more remain or `limit` is 0, a channel
          // holding them all from the first ([query-result], [query-channel]).
          // Mutation `query-request-paging`: a provider from before the channel, which pages by a
          // `request` record and does not know `limit`.
          const declared = mutation.endsWith("query-request-paging")
            ? ["scope", "where", "sort", "select", "request"]
            : ["scope", "where", "sort", "select", "limit"];
          if (Object.keys(args).some((k) => !declared.includes(k))) fail(400, "invalid-parameter");
          const limit = mutation.endsWith("query-request-paging")
            ? args.request?.limit
            : args.limit;
          if (limit !== undefined && !(Number.isInteger(limit) && limit >= 0))
            fail(400, "invalid-parameter");
          const projected = items.map((r) => select(r, args.select));
          result = openWith(
            projected,
            limit === undefined ? undefined : Math.min(limit, caps.core.enumerate.maxLimit),
          );
          // Mutation `query-channel-short`: a channel that ends one resource early.
          if (mutation === "query-channel-short" && result.channel)
            channels.set(result.channel.id, projected.slice(0, -1));
        }
        if (!["query", "count"].includes(name)) result = optional(name, args, items, fail);
        if (mutation === "count" && typeof result === "number") result = String(result);
        value = {
          outcome: { kind: "success", value: result },
          cause: input.causedBy ?? cause,
          callId: randomUUID(),
        };
        res.setHeader("BDP-Cause", value.cause);
        if (mutation === "safe-transaction") value.transaction = "invented-commit";
      } else if (
        // `pull` rides the action fence at GET /{channel}/-/pull (core.lumen.md#pull); the bare
        // GET /sys/changes is a `get` of the channel's own resource, served below with the rest.
        // Mutation `extended-unfenced-feed` is a provider from before #649: it serves the events at
        // the bare path and has no fence.
        mutation === "extended-unfenced-feed"
          ? url.pathname === "/sys/changes"
          : url.pathname === "/sys/changes/-/pull"
      ) {
        if (format === "sse") {
          if (!extended) fail(422, "capability-not-supported");
          if (url.searchParams.has("after") && url.searchParams.get("after") !== "cut") fail();
          res.writeHead(200, { "Content-Type": "text/event-stream" });
          res.write(": waiting\n\n");
          if (mutation === "extended-live") res.end();
          return;
        }
        if (url.searchParams.has("after") && url.searchParams.get("after") !== "cut") fail();
        value = { items: [], cursor: "cut", head: true };
        if (format === "jsonl") {
          contentType = "application/jsonl";
          value = "";
        }
      } else if (url.pathname === "/-/export") {
        // export's only problem status is 400 (core.lumen.md#export), so history a scope does not
        // offer (ExportCaps.revisions false) is refused 400 invalid-parameter.
        if (!extended && url.searchParams.get("revisions") === "true")
          fail(400, "invalid-parameter");
        contentType = "application/jsonl";
        // Export includes only Durable resources (core.lumen.md#StorageClass). The mutations break that each
        // way, an Intrinsic resource exported or a Durable one left out, in both exports or only in
        // the history export.
        const history = url.searchParams.get("revisions") === "true";
        let exported = data.filter((r) => r.storageClass === "durable");
        if (
          mutation === "extended-export-intrinsic" ||
          (history && mutation === "extended-history-export-intrinsic")
        )
          exported = data;
        if (
          mutation === "extended-export-omits-durable" ||
          (history && mutation === "extended-history-export-omits-durable")
        )
          exported = exported.slice(1);
        // A retired resource's tombstone, which a current-state export may carry (core.lumen
        // core.lumen.md#import) and `list` does not. Mutation `extended-export-retires-listed` gives one for a
        // resource the list still holds.
        if (
          mutation === "extended-export-tombstone" ||
          mutation === "extended-export-retires-listed"
        )
          exported = [
            ...exported,
            {
              id: { id: mutation === "extended-export-tombstone" ? "gone" : "a", rev: "2" },
              type: "note",
              body: null,
              storageClass: "durable",
              retired: true,
            },
          ];
        const records = [
          {
            kind: "export-begin",
            scope: `${origin}/`,
            cursor: mutation === "export-cut" ? "wrong-cut" : "cut",
          },
          ...exported,
          { kind: "export-end", count: mutation === "export-count" ? 999 : exported.length },
        ];
        if (mutation === "export-truncated") records.pop();
        if (mutation === "export-state") records[1] = { ...records[1], body: { title: "changed" } };
        value = `${records.map(JSON.stringify).join("\n")}\n`;
      } else if (url.pathname === "/contracts/scope.json" && mutation !== "unserved-openapi") {
        value = structuredClone(catalog);
        const { ProjectedResource, Reply } = value.components.schemas;
        if (mutation === "not-openapi") value = {};
        if (mutation === "openapi-missing-call") delete value.paths["/{opPath}/-/call"];
        if (mutation === "openapi-missing-enumerate") delete value.paths["/-/enumerate"];
        if (mutation === "openapi-stale-signature")
          ProjectedResource.properties.body = {
            properties: {
              signature: {
                properties: {
                  parameters: { items: { properties: { name: { const: "oldName" } } } },
                },
              },
            },
          };
        if (mutation === "openapi-missing-type")
          ProjectedResource.properties.type = { not: { const: "beadtype" } };
        if (mutation === "openapi-wrong-request")
          value.components.schemas.Request.required.push("params");
        if (mutation === "openapi-wrong-reply") Reply.required.push("result");
      } else if (url.pathname === "/") {
        // GET / is the discovery signpost (ServiceDescriptor), not the collection.
        value = {
          version: mutation === "bad-version" ? "nope" : "0.2.3",
          // One entry per version spoken, `version` among them (core.lumen.md#SupportedVersion).
          supportedVersions: [
            {
              version: mutation === "supported-versions-without-version" ? "0.2.2" : "0.2.3",
              spec:
                mutation === "supported-versions-bad-spec"
                  ? "core.lumen.md"
                  : "https://github.com/gastownhall/bdp/blob/main/specs/src/core/core.lumen.md",
            },
            ...(mutation === "supported-versions-duplicate"
              ? [
                  {
                    version: "0.2.3",
                    spec: "https://github.com/gastownhall/bdp/blob/main/specs/src/core/core.lumen.md",
                  },
                ]
              : []),
          ],
          base: `${origin}/`,
          links: {
            ...(mutation === "obsolete-link" ? { serviceDesc: origin } : {}),
            serviceMeta: `${origin}/sys/capabilities`,
            changes: `${origin}/sys/changes`,
          },
        };
        const links = ['<sys/capabilities>; rel="service-meta"; title="Live, service"'];
        if (mutation.includes("openapi"))
          links.push('<contracts/scope.json>; type="application/openapi+json"; rel="service-desc"');
        if (mutation === "other-description")
          links.push('<other.xml>; rel=service-desc; type="application/wsdl+xml"');
        res.setHeader("Link", links.join(", "));
      } else if (url.pathname === "/-/enumerate") {
        // The scope's resources are enumerated behind the action fence (/-/enumerate).
        if (mutation === "extended-no-inventory") fail(503, "unavailable");
        // The first answer is a JSON Page: `transport` is `pull`'s alone, so one sent here is not
        // read (core.lumen.md#Transport).
        const where = JSON.parse(url.searchParams.get("where") ?? "[]");
        const fielded = (c) =>
          c.kind === "not" ? fielded(c.condition) : c.kind === "is-type" || Array.isArray(c.field);
        if (!where.every(fielded)) fail();
        // core enumerate `sort` carries a [SortKey] — `{ field: root-addressed FieldPath,
        // direction?: "asc"|"desc" }` (core.lumen#SortKey), as stdlib query's `sort` does. A first
        // segment outside the nine envelope roots, or a `direction` other than asc/desc, faults 400
        // invalid-parameter.
        let listSort;
        if (url.searchParams.has("sort")) {
          const keys = JSON.parse(url.searchParams.get("sort"));
          for (const k of keys) {
            if (!Array.isArray(k.field) || !ENVELOPE_ROOTS.includes(k.field[0]))
              fail(400, "invalid-parameter");
            if (k.direction !== undefined && k.direction !== "asc" && k.direction !== "desc")
              fail(400, "invalid-parameter");
          }
          listSort = keys;
        }
        const selector = selectorOf(url);
        const items = sorted(
          mutation === "filter" ? data : data.filter((r) => where.every((c) => match(c, r))),
          listSort,
        ).map((r) => select(r, selector));
        value = open(items, url);
        res.setHeader("Cache-Control", "no-store");
      } else if (
        url.pathname.endsWith("/-/pull") &&
        channels.has(decodeURIComponent(url.pathname.slice(1, -"/-/pull".length)))
      ) {
        value = pullChannel(decodeURIComponent(url.pathname.slice(1, -"/-/pull".length)), url);
      } else {
        if (mutation === "magic-path" && url.searchParams.get("select")?.includes("__proto__"))
          fail();
        const id = decodeURIComponent(url.pathname.slice(1));
        if (id.endsWith("/-/revisions")) {
          if (!extended) fail(422, "capability-not-supported");
          const found = data.find((r) => r.id.id === id.slice(0, -"/-/revisions".length));
          if (!found) fail(404, "resource-not-found");
          // An Intrinsic keeps no history (core.lumen.md#StorageClass).
          if (found.storageClass === "intrinsic" && !mutation.endsWith("intrinsic-has-history"))
            fail(400, "invalid-parameter");
          value = open(mutation === "extended-history" ? [] : [found], url);
          res.setHeader("Cache-Control", "no-store");
        } else {
          // THE OVERLAY: a bare id naming an Alias resolves through it to its target, served as
          // that read with Content-Location naming the target (core.lumen.md#Alias).
          const binding = aliased && data.find((r) => r.id.id === `sys/aliases/${id}`);
          const resolved =
            binding && mutation !== "aliases-no-overlay" ? binding.body.target.id : id;
          if (resolved !== id && mutation !== "aliases-no-content-location")
            res.setHeader("Content-Location", `/${resolved}`);
          const found = data.find((r) => r.id.id === resolved);
          if (!found) fail(404, "resource-not-found");
          // An Intrinsic's rev is a validator, so a show pinned to it is refused, at any rev
          // (core.lumen.md#StorageClass).
          if (
            found.storageClass === "intrinsic" &&
            url.searchParams.has("revision") &&
            !mutation.endsWith("intrinsic-pinnable")
          )
            fail(400, "invalid-parameter");
          res.setHeader("ETag", '"1"');
          if (req.headers["if-none-match"] === '"1"') {
            res.writeHead(304);
            res.end();
            return;
          }
          value = select(found, selectorOf(url));
        }
      }
      if (mutation === "extra-envelope") {
        const mutate = (r) =>
          r?.id && r.type ? { ...r, notDefined: "DO_NOT_REPORT_SERVER_VALUE" } : r;
        if (contentType === "application/json") {
          if (value?.items) value.items = value.items.map(mutate);
          else value = mutate(value);
        }
      }
      if (mutation === "storage" && value?.id) value.storageClass = "intrinsic";
      if (mutation === "discovery" && url.pathname === "/sys/capabilities")
        value.body = { ...value.body, core: { enumerate: caps.core.enumerate } };
      if (mutation === "missing-cause") res.removeHeader("BDP-Cause");
    } catch (error) {
      code = error.status ?? 400;
      contentType = "application/problem+json";
      value = {
        type: "urn:bdp:test-problem",
        title: "Fixture refusal",
        status: code,
        code: error.code ?? "invalid-parameter",
        retry: "never",
      };
    }
    if (
      mutation === "extended-history-missing-cause" &&
      code === 400 &&
      url.pathname.endsWith("/-/revisions")
    )
      res.removeHeader("BDP-Cause");
    res.writeHead(code, { "Content-Type": contentType });
    res.end(
      method === "HEAD"
        ? undefined
        : typeof value === "string" && contentType !== "application/json"
          ? value
          : JSON.stringify(value),
    );
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  origin = `http://127.0.0.1:${server.address().port}`;
  return {
    scope: `${origin}/`,
    cleanup: () =>
      new Promise((resolve) => {
        server.close(resolve);
        server.closeAllConnections();
      }),
  };
}
