// Small wire fixture for CHECKER regression tests, not a substitute for provider staging.
import catalog from "../../specs/generated/openapi/core.openapi.json" with { type: "json" };
import { parseJson } from "../v02-provider-kit/transport.mjs";
import http from "node:http";
import { randomUUID } from "node:crypto";
import { isDeepStrictEqual } from "node:util";
export async function serveFixture(mutation = "none") {
  const extended = mutation.startsWith("extended") || mutation.startsWith("openapi-missing-type");
  let origin;
  const searches = [];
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
      changes: { sse: false },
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
  // The scope's data is Durable, as a store's authored resources are; its capabilities
  // are Intrinsic, computed by the service and not stored (core.lumen.md#StorageClass).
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
  ];
  if (aliased && mutation !== "aliases-advertised")
    data.push(wrap("sys/aliases/alpha", "alias", { target: { id: "a" } }));
  // Under `unversioned` a resource carries no `rev` (RevisionModel#1 / resource contract).
  if (mutation === "reusable") for (const r of data) delete r.id.rev;
  if (extended) {
    // Both openings are common. A 64-character slice
    // starting at the rare anchor each cut a word in the first article.
    a.body.text =
      "Shared reference marigold grows in the sheltered garden near the greenhouse windowsill";
    b.body.text = "Shared reference bluebell blooms in spring";
    a.body.kind = b.body.kind = "article";
    a.body.ordinal = 2;
    b.body.ordinal = 10;
    c.body.ordinal = 0;
    b.type = "note";
    caps.core.enumerate.sort = true;
    caps.packs.stdlib.query.sortOrder = "scalar";
    caps.core.changes.sse = true;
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
          ...(name === "query" ? { produces: ["json", "jsonl"] } : {}),
          signature: {
            ...(name === "query"
              ? {
                  success: {
                    kind: "array",
                    element: { kind: "record", properties: [], open: true },
                  },
                }
              : {}),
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
  // Each opaque continuation carries the original snapshot, even if the caller
  // omitted every selection parameter on the request that produced it.
  const cursors = new Map();
  const selectionOf = (url) => {
    const selection = {};
    for (const name of ["where", "sort"]) {
      if (url.searchParams.has(name)) selection[name] = JSON.parse(url.searchParams.get(name));
    }
    const selector = selectorOf(url);
    if (selector !== undefined) selection.select = selector;
    return selection;
  };
  const bound = (raw) => {
    if (raw === null) return undefined;
    if (!/^\d+$/.test(raw) || Number(raw) < 1)
      throw Object.assign(Error(), { status: 400, code: "invalid-parameter" });
    const ceiling = caps.core.enumerate.maxLimit;
    if (mutation === "overlimit-refused" && Number(raw) > ceiling)
      throw Object.assign(Error(), { status: 400, code: "limit-exceeded" });
    return Math.min(Number(raw), ceiling);
  };
  const open = (items, url) => {
    const requested = selectionOf(url);
    const snapshot = url.searchParams.has("after")
      ? cursors.get(url.searchParams.get("after"))
      : { path: url.pathname, selection: requested, items, start: 0 };
    if (!snapshot || snapshot.path !== url.pathname) throw Error();
    const { selection, start } = snapshot;
    if (
      Object.keys(requested).length &&
      !isDeepStrictEqual(selection, requested) &&
      mutation !== "cursor-unbound" &&
      !(mutation === "extended-sort-unbound" && selection.sort)
    )
      throw Error();
    const size = bound(url.searchParams.get("limit")) ?? caps.core.enumerate.maxLimit;
    const values =
      mutation === "extended-sort-forgotten" && selection.sort ? items : snapshot.items;
    const end = Math.min(values.length, start + size);
    const page = { items: values.slice(start, end) };
    if (end < values.length) {
      page.cursor = randomUUID();
      cursors.set(page.cursor, { ...snapshot, start: end });
    }
    return page;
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
      searches.push(args.text);
      if (mutation === "extended-search-refused") fail(400, "limit-exceeded");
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
      const accept = req.headers.accept;
      if (accept === "text/html" || accept?.startsWith("application/json;q=0"))
        fail(406, "capability-not-supported");
      if (method === "POST") {
        const name = stdlibCall.exec(url.pathname)?.[1];
        if (!offered.includes(name)) fail(405, "capability-not-supported");
        const chunks = [];
        for await (const chunk of req) chunks.push(chunk);
        const raw = Buffer.concat(chunks).toString("utf8");
        let input;
        try {
          input = mutation === "call-duplicates" ? JSON.parse(raw) : parseJson(raw);
        } catch {
          fail(400, "malformed-request");
        }
        let args = input?.arguments;
        if (mutation === "call-missing" && args === undefined) args = {};
        if (mutation === "call-empty-array" && Array.isArray(args) && !args.length) args = {};
        if (mutation === "call-legacy" && Array.isArray(args) && args.length)
          args = Object.fromEntries(args.map(({ name, value }) => [name, value]));
        if (!args || typeof args !== "object" || Array.isArray(args))
          fail(400, "malformed-request");
        if (["query", "count", "search"].includes(name) && Object.hasOwn(args, "scope")) {
          const accepts = args.scope === null ? "extended-accept-null" : "extended-accept-scope";
          if (mutation !== accepts) fail(400, "invalid-parameter");
        }
        if (name === "query") {
          if (!Object.hasOwn(args, "where") && mutation !== "call-missing-required")
            fail(400, "invalid-parameter");
          if (mutation === "call-unwrapped" && Array.isArray(args.limit))
            args.limit = args.limit[0];
          if (mutation === "call-null-optional" && args.limit === null) delete args.limit;
        }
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
          const declared = mutation.endsWith("query-request-paging")
            ? ["scope", "where", "sort", "select", "request"]
            : ["scope", "where", "sort", "select", "limit"];
          if (mutation !== "call-unknown" && Object.keys(args).some((k) => !declared.includes(k)))
            fail(400, "invalid-parameter");
          const limit = mutation.endsWith("query-request-paging")
            ? args.request?.limit
            : args.limit;
          if (limit !== undefined && !(Number.isInteger(limit) && limit > 0))
            fail(400, "invalid-parameter");
          const projected = items.map((r) => select(r, args.select));
          result = projected.slice(0, limit);
          if (
            accept !== "application/jsonl" &&
            mutation === "query-short" &&
            limit === undefined &&
            args.where.kind === "all" &&
            args.where.of.length === 0
          )
            result = result.slice(0, -1);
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
        if (name === "query") {
          res.setHeader("Vary", "Accept");
          if (accept === "application/jsonl") {
            contentType = "application/jsonl";
            value.outcome.value = null;
            const items = result.map((r) => JSON.stringify(r) + "\n").join("");
            value = items + (mutation === "query-no-settlement" ? "" : JSON.stringify(value));
          }
        }
      } else if (url.pathname === "/-/changes" && mutation !== "extended-unfenced-feed") {
        const sse = accept === "text/event-stream";
        if (
          sse ? !caps.core.changes.sse : ![undefined, "*/*", "application/jsonl"].includes(accept)
        )
          fail(406, "not-acceptable");
        const after =
          (sse && mutation !== "extended-ignore-last-id"
            ? req.headers["last-event-id"]
            : undefined) ?? url.searchParams.get("after");
        if (after !== null && !/^\d+$/.test(after)) fail();
        if (after !== null && BigInt(after) < 2n)
          fail(410, mutation === "extended-bad-retention" ? "resource-erased" : "cursor-expired");
        const limit = url.searchParams.get("limit");
        if (limit !== null && (!/^\d+$/.test(limit) || !Number(limit))) fail();
        const events = [a, b]
          .map((rep, i) => ({
            kind: "created",
            ordinal: i ? 7 : 3,
            at: "2026-01-01T00:00:00Z",
            transaction: "t" + i,
            subject: rep.id,
            representation: rep,
          }))
          .filter((e) => after === null || e.ordinal > BigInt(after))
          .slice(0, Number(limit ?? 2));
        res.setHeader("Vary", "Accept");
        res.setHeader("Cache-Control", "no-store");
        if (sse) {
          res.writeHead(200, { "Content-Type": "text/event-stream" });
          res.write(": waiting\n\n");
          for (const e of events)
            res.write(
              `id: ${mutation === "extended-bad-event-id" ? "opaque" : e.ordinal}\ndata: ${JSON.stringify(e)}\n\n`,
            );
          if (mutation === "extended-live") res.end();
          return;
        }
        if (mutation === "extended-reverse-feed") events.reverse();
        contentType = "application/jsonl";
        value = events.map((e) => JSON.stringify(e) + "\n").join("");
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
            cursor: "opaque-cut",
            changeOrdinal: mutation === "export-cut" ? undefined : 7,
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
        if (mutation === "openapi-missing-jsonl")
          delete value.paths["/{opPath}/-/call"].post.responses["200"].content["application/jsonl"];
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
        // The same component also describes enumerated items. Restrict just show
        // to test member checks independently of later inventory pages.
        if (mutation === "openapi-missing-type") {
          const show = value.paths["/{id}"].get.responses["200"].content["application/json"];
          show.schema = structuredClone(ProjectedResource);
          show.schema.properties.type = { not: { const: "beadtype" } };
        }
        if (mutation === "openapi-missing-type-page")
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
                  : "https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md",
            },
            ...(mutation === "supported-versions-duplicate"
              ? [
                  {
                    version: "0.2.3",
                    spec: "https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md",
                  },
                ]
              : []),
          ],
          base: `${origin}/`,
          links: {
            ...(mutation === "obsolete-link" ? { serviceDesc: origin } : {}),
            serviceMeta: `${origin}/sys/capabilities`,
            changes: `${origin}/-/changes`,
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
        value = open(mutation === "empty-inventory" ? [] : items, url);
        res.setHeader("Cache-Control", "no-store");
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
    searches,
    cleanup: () =>
      new Promise((resolve) => {
        server.close(resolve);
        server.closeAllConnections();
      }),
  };
}
