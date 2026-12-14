import { openApiLinks, reflectionContract } from "./openapi.mjs";
import { randomUUID } from "node:crypto";
import { isDeepStrictEqual } from "node:util";
import {
  capabilities,
  changeEvent,
  descriptor,
  memberTypes,
  page,
  problem,
  reply,
  requireThat,
  resource,
  serviceDescriptor,
  Violation,
  writeCapabilities,
} from "./contract.mjs";
import { canonical, filter, identity, projected, query, supertypesOf } from "./evaluate.mjs";
import {
  duplicatesCase,
  graphCase,
  historyCase,
  lintCase,
  searchCase,
  similarCase,
  sortingCase,
} from "./readonly-operations.mjs";
import { qualify } from "./specification.mjs";
import { HarnessError, hash, parseJson, transport } from "./transport.mjs";
export const rowIds = [
  "core.discovery",
  "core.read-only",
  "core.inventory",
  "core.representations",
  "core.point-read",
  "core.stability",
  "core.absence",
  "core.http",
  "core.context",
  "core.projection",
  "core.alias.overlay",
  "core.enumerate-filter",
  "core.enumerate-channel",
  "core.enumerate-formats",
  "core.descriptors",
  "stdlib.query",
  "stdlib.query-cursors",
  "stdlib.query-rejections",
  "stdlib.query-via",
  "stdlib.count",
  "stdlib.search",
  "stdlib.graph",
  "stdlib.duplicates",
  "stdlib.similar",
  "stdlib.lint",
  "core.sorting",
  "core.feed",
  "core.live",
  "core.export",
  "core.safe-reads",
  "core.unoffered",
  "core.history",
  "core.restart",
];
export class NotApplicable extends Error {}
export class NotRun extends Error {}
const ifOffered = (condition, reason) => {
  if (!condition) throw new NotApplicable(reason);
};
const cond = (condition) => ({ kind: "cond", condition });
// The changefeed is the channel at /sys/changes (core.lumen.md#§3.2). Its events are pulled at
// the action fence, GET /{channel}/-/pull, and a bare GET /{channel} is a `get` of the channel's
// own resource (core.lumen.md#pull); `push` rides POST /{channel}/-/push (core.lumen.md#push).
const CHANNEL = "sys/changes",
  PULL = `${CHANNEL}/-/pull`;
// The standard library is an installed package. Each operation it offers is an Operation resource
// at /sys/packages/<binding>/<memberName> (core.lumen.md#PathString) and is called at that path, its path
// from the root: Core gives `call` no short form (core.lumen.md#call), and `stdlib/<op>` is not an address
// (gastownhall/bdp#727). `stdlib` is the package's default binding; a service may bind another.
const STDLIB_OPERATIONS = ["query", "count", "search", "graph", "duplicates", "similar", "lint"];
export async function runV02Provider(target, options = {}) {
  const report = {
    kit: "bdp-v0.2-read-only",
    qualificationScope: "Core read-only; advertised read-only stdlib operations",
    specification:
      "https://github.com/gastownhall/bdp/blob/bdp-core-0.2.3-rc1/specs/src/core/core.lumen",
    profile: "read-only",
    scope: target.scope,
    qualificationComplete: false,
    claimEligible: false,
    obligations: [],
    exchanges: [],
    lifecycle: { provision: "pass", cleanup: "not-run" },
  };
  const io = transport(target.scope, { ...options, authorization: target.authorization });
  const stdlibRoot = `sys/packages/${options.stdlibBinding ?? "stdlib"}`;
  let caps,
    stdlib,
    discovery,
    resources,
    samples,
    initialFeed,
    readOnlyVerified = false;
  const descriptions = [];
  const safeCalls = new Set();
  const progress = options.progress ?? (() => {}),
    done = new Map();
  const requiredValue = (value, name) => {
    if (value === undefined) throw new NotRun(`Prerequisite did not complete: ${name}`);
    return value;
  };
  const urlOf = (ref) => {
    const scope = ref.scope ?? target.scope;
    if (scope === "uri") return ref.id;
    return new URL(ref.id.split("/").map(encodeURIComponent).join("/"), scope).href;
  };
  // A channel is read like any other resource: the fence keeps its events off the bare path (core.lumen.md#pull).
  const pointUrl = (r) => urlOf(r.id);
  const decoded = (r, expected = 200) => {
    requireThat(r.status === expected, "Unexpected HTTP status");
    requireThat(
      (r.headers["content-type"] ?? "").split(";")[0].trim() === "application/json",
      "Expected application/json",
    );
    return parseJson(r.text);
  };
  const causeHeader = (r) => {
    requireThat(
      typeof r.headers["bdp-cause"] === "string" && r.headers["bdp-cause"].length > 0,
      "Missing response BDP-Cause",
    );
    requireThat(
      r.rawHeaders.filter((v, i) => i % 2 === 0 && v.toLowerCase() === "bdp-cause").length === 1,
      "Repeated response BDP-Cause",
    );
  };
  const request = async (...args) => {
    const r = await io.request(...args);
    causeHeader(r);
    return r;
  };
  const fault = async (target, statuses, code, init) => {
    const r = await request(target, init);
    requireThat(statuses.includes(r.status), "Expected refusal HTTP status");
    requireThat(
      (r.headers["content-type"] ?? "").split(";")[0].trim() === "application/problem+json",
      "Fault must use application/problem+json",
    );
    const p = parseJson(r.text);
    problem(p, r.status);
    if (code) requireThat(p.code === code, "Incorrect Problem code");
    return p;
  };
  const key = (r) => identity(r.id, target.scope);
  const sameSet = (actual, expected) => {
    requireThat(
      actual.length === new Set(actual.map(key)).size,
      "Result repeats a resource identity",
    );
    requireThat(
      canonical(actual.map(key).sort()) === canonical(expected.map(key).sort()),
      "Read selected the wrong resource identities",
    );
  };
  const collect = async (load, { check = () => {}, name = "stream" } = {}) => {
    const result = [],
      _seen = new Set(),
      tokens = new Set();
    let after;
    for (let n = 0; n < (options.maxPages ?? 10000); n++) {
      const p = await load(after);
      page(p);
      for (const r of p.items) {
        check(r);
        result.push(r);
      }
      if (p.head === true || p.cursor == null) return result;
      requireThat(!tokens.has(p.cursor), "Continuation cursor made no progress");
      tokens.add(p.cursor);
      after = p.cursor;
      if (n && n % 100 === 0) progress({ stream: name, pages: n, items: result.length });
    }
    throw new HarnessError("Read exceeded checker page bound");
  };
  // `enumerate` and `revisions` OPEN A CHANNEL (core.lumen.md#enumerate, core.lumen.md#revisions): the
  // first answer is a Page carrying the first members and, when more remain (or `limit` is 0), the
  // channel holding every member from the first, with the cursor where `items` stops. The rest is
  // `pull`ed from that channel (core.lumen.md#pull); a pull with no `after` starts at its first member.
  // A window of the channel carries a cursor while it continues and none once it delivers the last
  // member, so the walk ends there.
  const pullOf = (channel, params = {}) =>
    request(
      `${urlOf(channel)}/-/pull?${new URLSearchParams(
        Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined)),
      )}`,
    );
  const drain = async (channel, after, { check = () => {}, name = "stream", limit } = {}) => {
    const result = [],
      tokens = new Set();
    for (let n = 0; n < (options.maxPages ?? 10000); n++) {
      const p = decoded(await pullOf(channel, { after, limit }));
      page(p, { finite: true });
      for (const r of p.items) {
        check(r);
        result.push(r);
      }
      if (p.cursor === undefined) return result;
      requireThat(!tokens.has(p.cursor), "Continuation cursor made no progress");
      tokens.add(p.cursor);
      after = p.cursor;
      if (n && n % 100 === 0) progress({ stream: name, pages: n, items: result.length });
    }
    throw new HarnessError("Read exceeded checker page bound");
  };
  // A first answer and the channel behind it, whether the answer came from a read or as a call's
  // value (stdlib query's ResourcePage, stdlib.lumen#query: [query-result], [query-channel]).
  const follow = async (first, { check = () => {}, name = "stream", limit } = {}) => {
    page(first, { finite: true, opening: true });
    for (const r of first.items) check(r);
    if (first.channel === undefined) {
      requireThat(first.cursor === undefined, "A first answer with a cursor must name its channel");
      return { first, all: first.items };
    }
    requireThat(
      first.items.length === 0 || typeof first.cursor === "string",
      "A first answer naming a channel past its items must carry the cursor where they stop",
    );
    const rest = await drain(first.channel, first.cursor, { check, name, limit });
    return { first, all: [...first.items, ...rest] };
  };
  const opened = async (target, options) => {
    const first = decoded(await request(target));
    if (target.startsWith("-/enumerate?")) for (const check of descriptions) check.inventory(first);
    return follow(first, options);
  };
  const enumerateQuery = (where, extra = {}) =>
    new URLSearchParams({
      ...extra,
      ...(where === undefined ? {} : { where: JSON.stringify(where) }),
    });
  const list = async (where, extra = {}) =>
    (
      await opened(`-/enumerate?${enumerateQuery(where, extra)}`, {
        check: (r) => resource(r, { revisionModel: caps.scope.revisionModel }),
        name: "enumerate",
      })
    ).all;
  const invoke = async (name, args, init = {}) => {
    const cause = randomUUID();
    const path = `${stdlibRoot}/${name}/-/call`;
    const options = {
      method: "POST",
      body: {
        arguments: Object.entries({
          ...(["query", "count", "search"].includes(name) ? { scope: null } : {}),
          ...args,
        }).map(([name, value]) => ({
          name,
          value,
        })),
        idempotencyKey: randomUUID(),
        causedBy: cause,
      },
      ...init,
    };
    const r = await request(path, options);
    const v = decoded(r);
    reply(v);
    for (const check of descriptions) check.call(`/${path}`, options.body, v);
    requireThat(v.outcome.kind === "success", "Safe operation did not succeed");
    requireThat(
      v.cause === cause && r.headers["bdp-cause"] === cause,
      "Call correlation was not propagated",
    );
    requireThat(
      v.transaction === undefined && r.headers["bdp-transaction"] === undefined,
      "Safe read reported a commit",
    );
    safeCalls.add(v.callId);
    return v.outcome.value;
  };
  // stdlib query answers its first resources and, when more remain, a channel holding them all
  // (stdlib.lumen#query: [query-result], [query-channel]); the rest is pulled from the channel, so
  // the query is sent once.
  const queryAll = async (where, select) =>
    (
      await follow(
        await invoke("query", {
          where,
          ...(select ? { select } : {}),
          limit: Math.min(caps.core.enumerate?.maxLimit ?? 100, 100),
        }),
        {
          check: (r) => resource(r, { partial: !!select, revisionModel: caps.scope.revisionModel }),
          name: "query",
        },
      )
    ).all;
  const hasStdlib = (name) => !!stdlib && Object.hasOwn(stdlib, name);
  const restricted = () => {
    requiredValue(resources, "inventory");
    return resources
      .slice(0, 8)
      .concat(resources.find((r) => r.id.id === "sys/capabilities") ?? []);
  };
  const guard = () => ({
    kind: "compare",
    field: ["id", "id"],
    op: "in",
    value: restricted().map((r) => r.id.id),
  });
  const rows = {
    "core.discovery": async () => {
      // GET / is the discovery signpost (a ServiceDescriptor), not the scope's
      // resource collection — the scope is enumerated at /-/enumerate (core.lumen.md#ServiceDescriptor).
      const signpost = await request("");
      serviceDescriptor(decoded(signpost), {
        scope: target.scope,
        linkHeader: signpost.headers.link,
      });
      for (const href of openApiLinks(signpost.headers.link)) {
        // Descriptions are ordinary HTTP documents. Keep the transport's origin guard.
        const served = await io.request(href);
        requireThat(served.status === 200, "Advertised service-desc is not served");
        descriptions.push(await reflectionContract(parseJson(served.text)));
      }
      discovery = decoded(await request("sys/capabilities"));
      resource(discovery);
      for (const check of descriptions) check.show(discovery);
      caps = capabilities(discovery.body);
      report.discovered = {
        core: Object.keys(caps.core),
        revisionModel: caps.scope.revisionModel,
        idModel: caps.scope.idModel,
        storageClasses: caps.scope.storageClasses,
      };
      resource(discovery, { revisionModel: caps.scope.revisionModel });
      // What the standard library offers is what is installed: an operation is offered where its
      // Operation resource is. Core's Capabilities is `{ core, scope }` (core.lumen.md#Capabilities) and names no
      // package, so an operation's bounds (search's modes, graph's depth, query's `via`) are read
      // where the scope states them: a `packs.stdlib` member where it serves one, else the
      // Operation's own `metadata.capabilities`. A scope that states none is held to the floor.
      const installed = {};
      for (const name of STDLIB_OPERATIONS) {
        const r = await request(`${stdlibRoot}/${name}`);
        if (r.status === 404) {
          requireThat(
            !caps.packs?.stdlib || !Object.hasOwn(caps.packs.stdlib, name),
            "An advertised stdlib operation is not installed at its address",
          );
          continue;
        }
        const operation = decoded(r);
        resource(operation, { revisionModel: caps.scope.revisionModel });
        requireThat(operation.type === "operation", "A stdlib operation must be an Operation");
        for (const check of descriptions) check.member(operation);
        installed[name] = caps.packs?.stdlib?.[name] ?? operation.metadata?.capabilities ?? {};
        requireThat(
          installed[name] !== null && typeof installed[name] === "object",
          "A stdlib operation's stated bounds must be a record",
        );
      }
      stdlib = installed;
      report.discovered.stdlib = { query: hasStdlib("query"), count: hasStdlib("count") };
    },
    "core.read-only": async () => {
      requiredValue(caps, "discovery");
      requireThat(
        writeCapabilities.every((k) => !Object.hasOwn(caps.core, k)),
        "Read-only qualification refuses an advertised mutation capability",
      );
      readOnlyVerified = true;
    },
    "core.inventory": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.enumerate, "Enumerate is not offered");
      resources = await list();
      requireThat(
        new Set(resources.map(key)).size === resources.length,
        "Inventory repeats a stable identity",
      );
      requireThat(
        resources.some((r) => key(r) === key(discovery)),
        "Enumerate omits the readable capabilities resource",
      );
      samples = [...new Map(resources.map((r) => [r.type, r])).values()];
      report.inventory = {
        resources: resources.length,
        types: samples.length,
        sha256: hash(canonical(resources)),
      };
    },
    "core.representations": async () => {
      requiredValue(caps, "discovery");
      for (const r of resources ?? [discovery])
        resource(r, { revisionModel: caps.scope.revisionModel });
    },
    "core.point-read": async () => {
      requiredValue(caps, "discovery");
      for (const r of samples ?? [discovery]) {
        const v = decoded(await request(pointUrl(r)));
        resource(v, { revisionModel: caps.scope.revisionModel });
        requireThat(isDeepStrictEqual(v, r), "Point read differs from inventory representation");
        if (r.id.rev !== undefined) {
          const u = new URL(urlOf(r.id));
          u.searchParams.set("revision", r.id.rev);
          // An Intrinsic's rev is a validator, not a revision: a show pinned to it faults 400
          // invalid-parameter, at any rev, the current one included (core.lumen.md#StorageClass).
          if (r.storageClass === "intrinsic") await fault(u.href, [400], "invalid-parameter");
          else
            requireThat(
              isDeepStrictEqual(decoded(await request(u.href)), r),
              "Pinned revision differs from current state",
            );
        }
      }
    },
    "core.stability": async () => {
      requiredValue(caps, "discovery");
      for (const r of samples ?? [discovery]) {
        const again = decoded(await request(pointUrl(r)));
        requireThat(
          isDeepStrictEqual(again, r),
          "Safe repeat read changed identity, revision, type, body or metadata",
        );
      }
    },
    "core.absence": async () => {
      const p = await fault(`provider-kit-missing-${randomUUID()}`, [404], "resource-not-found");
      const q = await fault(
        "provider-kit-missing-" +
          randomUUID() +
          "?select=" +
          encodeURIComponent('{"include":["/type"]}'),
        [404],
        "resource-not-found",
      );
      requireThat(p.status === q.status && p.code === q.code, "Absence varies by read shaping");
    },
    "core.http": async () => {
      await fault("sys/capabilities", [406], undefined, { headers: { Accept: "text/html" } });
      await fault("sys/capabilities", [406], undefined, {
        headers: { Accept: "application/json;q=0, */*;q=1" },
      });
      const r = await request("sys/capabilities", { method: "HEAD" });
      requireThat([200, 405].includes(r.status), "HEAD has an invalid HTTP result");
      requireThat(r.text === "", "HEAD returned a response body");
      const get = await request("sys/capabilities");
      if (get.headers.etag) {
        const notModified = await request("sys/capabilities", {
          headers: { "If-None-Match": get.headers.etag },
        });
        requireThat(
          notModified.status === 304 && notModified.text === "",
          "Conditional GET did not preserve HTTP semantics",
        );
      }
    },
    "core.context": async () => {
      const cause = randomUUID(),
        metadata = { opaque: "", nested: { array: [true, null, 1] } };
      metadata.opaque = "x".repeat(
        4096 - Buffer.byteLength(cause) - Buffer.byteLength(JSON.stringify(metadata)),
      );
      decoded(
        await request("sys/capabilities", {
          headers: { "BDP-Cause": cause, "BDP-Metadata": JSON.stringify(metadata) },
        }),
      );
      const r = await request("sys/capabilities", { headers: { "BDP-Cause": cause } });
      requireThat(r.headers["bdp-cause"] === cause, "Response changed incoming cause");
      requireThat(r.headers["bdp-transaction"] === undefined, "Safe point read reported a commit");
    },
    "core.projection": async () => {
      requiredValue(caps, "discovery");
      if (!caps.core.show.selector) {
        await fault(
          `sys/capabilities?select=${encodeURIComponent('{"include":["/type"]}')}`,
          [422, 405],
          "capability-not-supported",
        );
        return;
      }
      for (const selector of [
        { include: ["/id", "/type"] },
        { omit: ["/id", "/type", "/body"] },
        { include: [""] },
        { include: ["/body/__proto__/provider-kit-missing"] },
      ]) {
        const u = `sys/capabilities?select=${encodeURIComponent(JSON.stringify(selector))}`;
        const v = decoded(await request(u));
        resource(v, { partial: true, revisionModel: caps.scope.revisionModel });
        requireThat(
          isDeepStrictEqual(v, projected(discovery, selector)),
          "Selector changed retained identity/type or projected the wrong fields",
        );
      }
      // The baseline params the selector lowers to (core.lumen.md#selector): `?include=` and
      // `?omit=` carry comma-separated JSON Pointers, a leading `/` optional, and project as the
      // `?select=` form of the same selector does.
      for (const [params, selector] of [
        ["include=/id,/type", { include: ["/id", "/type"] }],
        ["include=id,type", { include: ["/id", "/type"] }],
        ["omit=/body", { omit: ["/body"] }],
        ["omit=id,type,body", { omit: ["/id", "/type", "/body"] }],
      ]) {
        const v = decoded(await request(`sys/capabilities?${params}`));
        resource(v, { partial: true, revisionModel: caps.scope.revisionModel });
        requireThat(
          isDeepStrictEqual(v, projected(discovery, selector)),
          `?${params} did not project as the selector it lowers to`,
        );
      }
    },
    // THE OVERLAY (core.lumen.md#Alias): on a scope advertising `aliases`, a bare id that names an
    // Alias resolves through it, by transparent rewrite, to its target. `GET {name}` is served as
    // `GET {target}` and answers `Content-Location: /{target}`, and `enumerate` filtered on
    // `body.target` finds the name. A reader can only use the aliases the scope already holds, so a
    // scope advertising `aliases` with none in its inventory leaves this not run.
    "core.alias.overlay": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.scope.aliases !== undefined, "aliases is not advertised");
      requiredValue(resources, "inventory");
      const live = new Map(resources.map((r) => [r.id.id, r]));
      const alias = resources.find(
        (r) =>
          r.id.id.startsWith("sys/aliases/") &&
          !r.retired &&
          live.has(r.body?.target?.id) &&
          !live.get(r.body.target.id).retired,
      );
      if (!alias) throw new NotRun("No alias with a live target to read through");
      const name = alias.id.id.slice("sys/aliases/".length),
        target = live.get(alias.body.target.id);
      const r = await request(urlOf({ id: name }));
      requireThat(r.status === 200, `GET of the alias name ${name} did not resolve`);
      const v = decoded(r);
      resource(v, { revisionModel: caps.scope.revisionModel });
      requireThat(
        isDeepStrictEqual(v.id, target.id),
        "A read through an alias must return the target's id and rev",
      );
      requireThat(
        r.headers["content-location"] === `/${target.id.id}`,
        "A read through an alias must answer Content-Location naming the target",
      );
      const found = await list([
        { kind: "compare", field: ["body", "target", "id"], op: "eq", value: target.id.id },
      ]);
      requireThat(
        found.some((x) => x.id.id === alias.id.id),
        "enumerate filtered on target must find the alias",
      );
    },
    "core.enumerate-filter": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.enumerate, "Enumerate is not offered");

      requiredValue(resources, "inventory");
      const r = restricted()[0],
        type = r.type;
      const probes = {
        compare: [
          { kind: "compare", field: ["id", "id"], op: "eq", value: r.id.id },
          { kind: "compare", field: ["id", "id"], op: "ne", value: r.id.id },
          // An ordering operator matches only a value of the operand's JSON type
          // (core.lumen.md#listCondition, the ruling on #766). An id is a string, so a number, a
          // boolean or a null operand matches nothing, whatever the id's text.
          { kind: "compare", field: ["id", "id"], op: "lt", value: 2 },
          { kind: "compare", field: ["id", "id"], op: "ge", value: "10" },
          { kind: "compare", field: ["id", "id"], op: "lt", value: true },
          { kind: "compare", field: ["id", "id"], op: "gt", value: null },
        ],
        matches: [
          { kind: "matches", field: ["type"], using: "substring", pattern: type },
          { kind: "matches", field: ["type"], using: "substring", pattern: type.toUpperCase() },
          { kind: "matches", field: ["type"], using: "glob", pattern: "*" },
        ],
        has: [{ kind: "has", field: ["body"] }],
        // `not` matches exactly when its inner condition does not, so over an absent member it
        // matches (core.lumen.md#listCondition).
        not: [
          { kind: "not", condition: { kind: "has", field: ["body"] } },
          { kind: "not", condition: { kind: "has", field: ["metadata", "provider-kit-absent"] } },
          {
            kind: "not",
            condition: { kind: "compare", field: ["id", "id"], op: "eq", value: r.id.id },
          },
        ],
        missing: [
          { kind: "missing", field: ["metadata", "provider-kit-absent"] },
          { kind: "missing", field: ["body", "constructor"] },
          { kind: "missing", field: ["body", "__proto__", "provider-kit-missing"] },
        ],
        contains: [
          {
            kind: "contains",
            field: ["body", "scope", "storageClasses"],
            value: "durable",
          },
        ],
        "contains-any": [
          { kind: "contains-any", field: ["body", "scope", "storageClasses"], values: [] },
        ],
        excludes: [
          { kind: "excludes", field: ["body", "scope", "storageClasses"], value: "absent" },
        ],
        // isType names a TypeRef and matches by `exact` equality or, by default, `is-a`: membership
        // in the type's declared `supertypes` or the type itself, never a path prefix (core.lumen
        // core.lumen.md#listCondition). The probes ask for the sample's own type each way, for the path one
        // character short of it, which is another type or none, and for every ancestor the sample
        // types declare.
        "is-type": [
          { kind: "is-type", type: { type } },
          { kind: "is-type", type: { type }, match: "is-a" },
          { kind: "is-type", type: { type }, match: "exact" },
          { kind: "is-type", type: { type: type.slice(0, -1) }, match: "is-a" },
          ...[
            ...new Set(
              restricted()
                .flatMap((v) => supertypesOf(v, resources))
                .map((t) => t.type),
            ),
          ]
            .slice(0, 3)
            .flatMap((ancestor) => [
              { kind: "is-type", type: { type: ancestor }, match: "is-a" },
              { kind: "is-type", type: { type: ancestor }, match: "exact" },
            ]),
        ],
      };
      // A scope MAY list the `matches` modes it honours (core.lumen.md#EnumerateCaps `matchModes`);
      // a mode it does not list is declined `400` `invalid-parameter`, so it is not probed for rows.
      const modes = caps.core.enumerate.matchModes;
      const honours = (mode) => modes === undefined || modes.includes(mode);
      for (const kind of caps.core.enumerate.conditions) {
        for (const c of probes[kind]) {
          if (c.kind === "matches" && !honours(c.using)) continue;
          const where = caps.core.enumerate.conditions.includes("compare") ? [guard(), c] : [c];
          sameSet(
            await list(where),
            resources.filter((r) => filter(where, r, resources)),
          );
        }
      }
      if (caps.core.enumerate.conditions.includes("matches") && modes !== undefined) {
        const unlisted = ["substring", "glob", "regex"].find((m) => !modes.includes(m));
        if (unlisted !== undefined)
          await fault(
            `-/enumerate?where=${encodeURIComponent(
              JSON.stringify([{ kind: "matches", field: ["type"], using: unlisted, pattern: "x" }]),
            )}`,
            [400],
            "invalid-parameter",
          );
      }
      if (
        caps.core.enumerate.conditions.includes("matches") &&
        caps.core.enumerate.conditions.includes("compare") &&
        honours("glob")
      ) {
        const textResource = restricted().find(
          (r) => typeof r.body?.text === "string" && r.body.text.length > 2000,
        );
        if (textResource) {
          const where = [
            { kind: "compare", field: ["id", "id"], op: "eq", value: textResource.id.id },
            {
              kind: "matches",
              field: ["body", "text"],
              using: "glob",
              pattern: "*e".repeat(24) + "*\uffff",
            },
          ];
          sameSet(
            await list(where),
            resources.filter((r) => filter(where, r, resources)),
          );
        }
      }
      await fault(
        `-/enumerate?where=${encodeURIComponent('[{"kind":"has","field":"body.x"}]')}`,
        [400],
      );
    },
    // A channel holds EVERY member from the first, and a position it has delivered is fixed
    // (core.lumen.md#enumerate, core.lumen.md#call): walking it reconstructs the set, a mid-walk cursor
    // resumes at the same place, and a pull with no `after` starts at the first member again. Order is
    // only kept WITHIN one enumeration ("an order the service chooses and keeps for that enumeration"),
    // so every comparison here stays inside one channel.
    "core.enumerate-channel": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.enumerate, "Enumerate is not offered");
      requiredValue(resources, "inventory");
      const opening = await request("-/enumerate?limit=1");
      requireThat(
        /(^|,)\s*no-store\s*(,|$)/i.test(opening.headers["cache-control"] ?? ""),
        "An enumerate answer must carry Cache-Control: no-store",
      );
      const first = decoded(opening);
      page(first, { finite: true, opening: true });
      if (resources.length > 1) {
        requireThat(
          first.items.length === 1 &&
            first.channel !== undefined &&
            typeof first.cursor === "string",
          "Enumerate with limit 1 over more members must answer one, the channel and a cursor",
        );
        const rest = await drain(first.channel, first.cursor, { limit: 1, name: "enumerate" });
        const walk = [...first.items, ...rest];
        sameSet(walk, resources);
        // Resume from a mid-walk cursor: the same suffix, in the same order.
        const mid = decoded(await pullOf(first.channel, { after: first.cursor, limit: 1 }));
        page(mid, { finite: true });
        if (typeof mid.cursor === "string")
          requireThat(
            isDeepStrictEqual(
              await drain(first.channel, mid.cursor, { name: "enumerate" }),
              walk.slice(2),
            ),
            "Resuming the channel from a mid-walk cursor did not give the rest of the walk",
          );
        // A bare pull, after the walk has reached the end, starts again at the first member.
        requireThat(
          isDeepStrictEqual(await drain(first.channel, undefined, { name: "enumerate" }), walk),
          "A pull with no after did not start at the channel's first member",
        );
        // `from` is for a monotonic stream; a pull of an enumerate channel refuses it
        // (core.lumen.md#ReadRequest), and supplying both resume points is malformed.
        await fault(`${urlOf(first.channel)}/-/pull?from=1`, [400], "invalid-parameter");
        await fault(
          `${urlOf(first.channel)}/-/pull?from=0&after=${encodeURIComponent(first.cursor)}`,
          [400],
        );
      }
      // `limit: 0` sends no members, always names the channel, and carries no cursor.
      const none = decoded(await request("-/enumerate?limit=0"));
      page(none, { finite: true, opening: true });
      requireThat(
        none.items.length === 0 && none.channel !== undefined && none.cursor === undefined,
        "Enumerate with limit 0 must answer no members, the channel and no cursor",
      );
      sameSet(await drain(none.channel, undefined, { name: "enumerate" }), resources);
      // Below 0 is refused (core.lumen.md#enumerate).
      await fault("-/enumerate?limit=-1", [400], "invalid-parameter");
      const bound = caps.core.enumerate.maxLimit;
      // Everything fits: no channel and no cursor.
      if (resources.length <= (bound ?? resources.length)) {
        const all = decoded(await request(`-/enumerate?limit=${resources.length}`));
        page(all, { finite: true, opening: true });
        requireThat(
          all.channel === undefined && all.cursor === undefined,
          "An answer that holds every member must name no channel and no cursor",
        );
        sameSet(all.items, resources);
      }
      // `maxLimit` is a ceiling a read pages past: a `limit` above it clamps to `maxLimit` items
      // and a resume cursor, and is not a fault (core.lumen.md#§2.2, core.lumen.md#CoreCapabilities).
      if (bound !== undefined) {
        const normal = decoded(await request("-/enumerate"));
        page(normal, { finite: true, opening: true });
        requireThat(
          normal.items.length <= bound,
          "A first answer exceeded the advertised maxLimit",
        );
        const over = decoded(await request(`-/enumerate?limit=${bound + 1}`));
        page(over, { finite: true, opening: true });
        requireThat(
          over.items.length === Math.min(resources.length, bound) &&
            (resources.length <= bound ||
              (over.channel !== undefined && typeof over.cursor === "string")),
          "A limit above maxLimit must clamp to maxLimit items, the channel and a cursor",
        );
      }
    },
    "core.enumerate-formats": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.enumerate, "Enumerate is not offered");
      requiredValue(resources, "inventory");
      // The first answer of `enumerate` is a JSON Page. `transport` is a parameter of `pull` only, so
      // one sent to `enumerate` is not read (core.lumen.md#Transport); the channel it opens is
      // pulled in any pattern `pull` offers.
      for (const transport of ["jsonl", "sse"]) {
        const p = decoded(await request("-/enumerate", { headers: { transport } }));
        requireThat(
          Array.isArray(p.items),
          "enumerate must answer a Page whatever transport is sent",
        );
      }
    },
    "core.descriptors": async () => {
      requiredValue(caps, "discovery");
      for (const r of resources ?? [discovery]) {
        descriptor(r);
        if (memberTypes.includes(r.type)) for (const check of descriptions) check.member(r);
      }
      for (const p of (resources ?? []).filter((r) => r.type.split("/").at(-1) === "package-def"))
        for (const [path, element] of Object.entries(p.body.elements)) {
          if (element.type.split("/").at(-1) === "type-def") {
            const parent = path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : undefined;
            if (parent)
              requireThat(
                Object.hasOwn(p.body.elements, parent),
                "Type hierarchy omits its implicit same-package parent",
              );
          }
        }
    },
    "stdlib.query": async () => {
      requiredValue(caps, "discovery");
      ifOffered(hasStdlib("query"), "stdlib/query is not offered");
      requiredValue(resources, "inventory");
      sameSet(await queryAll({ kind: "all", of: [] }), resources);
      for (const expr of [
        { kind: "any", of: [] },
        { kind: "all", of: [cond(guard()), { kind: "not", expr: { kind: "any", of: [] } }] },
        {
          kind: "all",
          of: [
            cond(guard()),
            {
              kind: "any",
              of: [
                { kind: "not", expr: cond({ kind: "has", field: ["body"] }) },
                cond({ kind: "has", field: ["id"] }),
              ],
            },
          ],
        },
      ])
        sameSet(
          await queryAll(expr),
          resources.filter((r) => query(expr, r, resources, target.scope)),
        );
    },
    "stdlib.query-cursors": async () => {
      requiredValue(caps, "discovery");
      ifOffered(hasStdlib("query"), "stdlib/query is not offered");
      requiredValue(resources, "inventory");
      if (resources.length < 2)
        throw new NotRun("Two visible resources are needed for continuation");
      const where = cond(guard());
      // [query-result]: with more remaining than `limit`, the reply carries the channel and the
      // cursor just past its items.
      const first = await invoke("query", { where, limit: 1 });
      page(first, { finite: true, opening: true });
      requireThat(
        first.items.length === 1 && first.channel && typeof first.cursor === "string",
        "A query with more than limit matches must answer a channel and a cursor",
      );
      requireThat(first.head === undefined, "A query result does not carry head");
      // [query-channel]: the channel continues from the cursor, and ends.
      const rest = await drain(first.channel, first.cursor, { name: "query", limit: 1 });
      requireThat(
        rest.length > 0 && rest.every((r) => r.id.id !== first.items[0].id.id),
        "The query channel repeated the reply's items",
      );
      // [query-fixed]: the channel holds the whole result from its first event, so a pull from the
      // beginning delivers the reply's items again, at the same positions.
      const again = await drain(first.channel, undefined, { name: "query" });
      requireThat(
        canonical(again.map((r) => r.id)) === canonical([...first.items, ...rest].map((r) => r.id)),
        "A pull from the channel's beginning did not deliver the same result in the same order",
      );
      // [query-result]: `limit: 0` sends no resources and always opens the channel; a `limit`
      // below 0 faults invalid-parameter on the call.
      const none = await invoke("query", { where, limit: 0 });
      page(none, { finite: true, opening: true });
      requireThat(
        none.items.length === 0 && none.channel && none.cursor === undefined,
        "limit 0 must answer no items, a channel and no cursor",
      );
      await fault(`${stdlibRoot}/query/-/call`, [400], "invalid-parameter", {
        method: "POST",
        body: {
          arguments: [
            { name: "scope", value: null },
            { name: "where", value: where },
            { name: "limit", value: -1 },
          ],
          idempotencyKey: randomUUID(),
        },
      });
    },
    "stdlib.query-rejections": async () => {
      requiredValue(caps, "discovery");
      ifOffered(hasStdlib("query"), "stdlib/query is not offered");
      for (const where of [
        { kind: "unknown" },
        { kind: "any", of: [{ kind: "all", of: [] }, { kind: "unknown" }] },
        { kind: "cond", condition: { kind: "has", field: "body.x" } },
        { all: [] },
        { kind: "all", of: [], extra: true },
      ])
        await fault(`${stdlibRoot}/query/-/call`, [400], "malformed-query", {
          method: "POST",
          body: {
            arguments: [
              { name: "scope", value: null },
              { name: "where", value: where },
            ],
            idempotencyKey: randomUUID(),
          },
        });
    },
    "stdlib.query-via": async () => {
      requiredValue(caps, "discovery");
      ifOffered(hasStdlib("query"), "stdlib/query is not offered");
      if (stdlib.query.via !== true) {
        await fault(`${stdlibRoot}/query/-/call`, [422], "query-capability-unsupported", {
          method: "POST",
          body: {
            arguments: [
              { name: "scope", value: null },
              { name: "where", value: { kind: "via", edge: "provider-kit/absent" } },
            ],
            idempotencyKey: randomUUID(),
          },
        });
        return;
      }
      requiredValue(resources, "inventory");
      const edge = resources.find((r) => r.body?.source && r.body?.target);
      if (!edge) throw new NotRun("An existing relationship is needed as a traversal witness");
      for (const direction of ["out", "in"]) {
        const subject = direction === "out" ? edge.body.source : edge.body.target,
          neighbor = direction === "out" ? edge.body.target : edge.body.source;
        const where = {
          kind: "all",
          of: [
            cond({ kind: "compare", field: ["id", "id"], op: "eq", value: subject.id }),
            {
              kind: "via",
              edge: edge.type,
              direction,
              where: cond({ kind: "compare", field: ["id", "id"], op: "eq", value: neighbor.id }),
            },
          ],
        };
        sameSet(
          await queryAll(where),
          resources.filter((r) => query(where, r, resources, target.scope)),
        );
      }
    },
    "stdlib.count": async () => {
      requiredValue(caps, "discovery");
      ifOffered(hasStdlib("count"), "stdlib/count is not offered");
      requiredValue(resources, "inventory");
      requireThat(
        (await invoke("count", {})) === resources.length,
        "Count with omitted where differs from inventory",
      );
      const where = {
        kind: "not",
        expr: cond({ kind: "is-type", type: { type: resources[0].type }, match: "exact" }),
      };
      requireThat(
        (await invoke("count", { where })) ===
          resources.filter((r) => query(where, r, resources, target.scope)).length,
        "Count ignored the Query predicate",
      );
    },
    "stdlib.lint": async () => {
      ifOffered(hasStdlib("lint") || options.requiredStdlib?.includes("lint"), "Lint not offered");
      requireThat(hasStdlib("lint"), "Required stdlib lint capability is missing");
      await lintCase({
        caps,
        stdlib,
        stdlibRoot,
        resources,
        scope: target.scope,
        invoke,
        fault,
      });
    },
    "stdlib.similar": async () => {
      ifOffered(
        hasStdlib("similar") || options.requiredStdlib?.includes("similar"),
        "Similar not offered",
      );
      requireThat(hasStdlib("similar"), "Required stdlib similar capability is missing");
      await similarCase({
        caps,
        stdlib,
        stdlibRoot,
        resources,
        scope: target.scope,
        invoke,
        fault,
      });
    },
    "stdlib.duplicates": async () => {
      ifOffered(
        hasStdlib("duplicates") || options.requiredStdlib?.includes("duplicates"),
        "Duplicates not offered",
      );
      requireThat(hasStdlib("duplicates"), "Required stdlib duplicates capability is missing");
      await duplicatesCase({
        caps,
        stdlib,
        stdlibRoot,
        resources,
        scope: target.scope,
        invoke,
        fault,
      });
    },
    "stdlib.graph": async () => {
      ifOffered(
        hasStdlib("graph") || options.requiredStdlib?.includes("graph"),
        "Graph not offered",
      );
      requireThat(hasStdlib("graph"), "Required stdlib graph capability is missing");
      await graphCase({
        caps,
        stdlib,
        stdlibRoot,
        resources,
        scope: target.scope,
        invoke,
        fault,
      });
    },
    "core.sorting": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.enumerate?.sort || options.requiredSort, "Server sorting not offered");
      requiredValue(resources, "inventory");
      await sortingCase({
        caps,
        resources,
        scope: target.scope,
        invoke,
        request,
        decoded,
        fault,
        follow,
      });
    },
    "stdlib.search": async () => {
      ifOffered(
        hasStdlib("search") || options.requiredStdlib?.includes("search"),
        "Search not offered",
      );
      requireThat(hasStdlib("search"), "Required stdlib search capability is missing");
      await searchCase({
        caps,
        stdlib,
        stdlibRoot,
        resources,
        scope: target.scope,
        invoke,
        fault,
      });
    },
    "core.feed": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.pull, "Pull is not offered");
      if (caps.core.pull.filter || caps.core.pull.selector)
        throw new NotRun("Filtered/projected event streams need additional qualification cases");
      // A bare GET of the changefeed is a `get` of its channel resource (core.lumen.md#pull), a source whose
      // `pullSchema` is the ChangeEvent (core.lumen.md#Channel, core.lumen.md#§3.2), never a page of its events.
      const channel = decoded(await request(CHANNEL));
      resource(channel, { revisionModel: caps.scope.revisionModel });
      requireThat(
        channel.id.id === CHANNEL && !Object.hasOwn(channel, "items"),
        "A bare GET of the changefeed must return its channel resource, not its events",
      );
      // The changefeed's type is the core authority's fixed path `channel` (core.lumen.md#Authority).
      requireThat(channel.type === "channel", "The changefeed resource must be a channel");
      descriptor(channel);
      requireThat(channel.body.direction === "source", "The changefeed must be a source channel");
      const r = decoded(await request(PULL));
      page(r);
      r.items.forEach((e) => {
        changeEvent(e, caps.scope.revisionModel);
      });
      let p = r;
      const cursors = new Set();
      while (!p.head) {
        if (!p.cursor || cursors.has(p.cursor))
          throw new Violation("Changefeed continuation made no progress");
        cursors.add(p.cursor);
        p = decoded(await request(`${PULL}?after=${encodeURIComponent(p.cursor)}`));
        page(p);
        p.items.forEach((e) => {
          changeEvent(e, caps.scope.revisionModel);
        });
      }
      requireThat(
        typeof p.cursor === "string",
        "At-head changefeed must supply a cursor for future resumption",
      );
      initialFeed = p.cursor;
      const again = decoded(await request(`${PULL}?after=${encodeURIComponent(initialFeed)}`));
      page(again);
      if (caps.core.pull.jsonl) {
        const stream = await request(
          `${PULL}?transport=jsonl&after=${encodeURIComponent(initialFeed)}`,
          { headers: { Accept: "application/jsonl" } },
        );
        requireThat(
          stream.status === 200 &&
            (stream.headers["content-type"] ?? "").split(";")[0] === "application/jsonl",
          "Advertised JSONL pull is missing",
        );
        if (stream.text.trim())
          stream.text
            .trimEnd()
            .split("\n")
            .map(parseJson)
            .forEach((e) => {
              changeEvent(e, caps.scope.revisionModel);
            });
      }

      if (!caps.core.pull.sse)
        await fault(`${PULL}?transport=sse`, [400, 406, 422], "capability-not-supported");
    },
    "core.live": async () => {
      ifOffered(caps.core.pull?.sse || options.requiredSse, "SSE not offered");
      requireThat(caps.core.pull?.sse === true, "Required live SSE capability is missing");
      const cursor = requiredValue(initialFeed, "feed cursor");
      for (const init of [
        {
          path: `${PULL}?transport=sse&after=${encodeURIComponent(cursor)}`,
          headers: { Accept: "text/event-stream" },
        },
        { path: PULL, headers: { Accept: "text/event-stream", "Last-Event-ID": cursor } },
      ]) {
        const r = await request(init.path, { headers: init.headers, observeForMs: 300 });
        requireThat(
          r.status === 200 &&
            (r.headers["content-type"] ?? "").split(";")[0] === "text/event-stream" &&
            r.live === true,
          "Advertised SSE must remain a live event-stream",
        );
        for (const block of r.text.split(/\r?\n\r?\n/)) {
          const lines = block.split(/\r?\n/),
            data = lines
              .filter((l) => l.startsWith("data:"))
              .map((l) => l.slice(5).trimStart())
              .join("\n");
          if (data) {
            requireThat(
              lines.some((l) => l.startsWith("id:")),
              "SSE event needs resumable id",
            );
            changeEvent(parseJson(data), caps.scope.revisionModel);
          }
        }
      }
      await fault(`${PULL}?transport=sse&after=invalid-cursor`, [400, 410, 422], undefined, {
        headers: { Accept: "text/event-stream" },
      });
    },
    "core.export": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.export, "Export is not offered");
      const r = await request("-/export", {
        headers: { Accept: "application/jsonl" },
      });
      requireThat(
        r.status === 200 && (r.headers["content-type"] ?? "").split(";")[0] === "application/jsonl",
        "Export must offer JSONL",
      );

      const lines = r.text.trimEnd().split("\n").map(parseJson),
        begin = lines.shift(),
        end = lines.pop();
      requireThat(
        begin?.kind === "export-begin" &&
          begin.scope === target.scope &&
          typeof begin.cursor === "string",
        "Missing or malformed export begin",
      );
      requireThat(
        end?.kind === "export-end" && end.count === lines.length,
        "Export is truncated or count is wrong",
      );
      for (const r of lines) resource(r, { revisionModel: caps.scope.revisionModel });
      // Export includes only Durable resources (core.lumen.md#StorageClass): never an Ephemeral one, and never
      // an Intrinsic one, which is computed by the service and not stored. A resource that states
      // no storage class is taken as Durable.
      const durable = (r) => (r.storageClass ?? "durable") === "durable";
      requireThat(lines.every(durable), "Export holds a resource that is not Durable");
      // A retired resource's current state is its tombstone, and a current-state export may carry
      // it (core.lumen.md#import: "a current-state import of a tombstone leaves the id retired"). `list` gives
      // the current resources, so the inventory is compared with the export's live records, and a
      // tombstone must not be of a resource the inventory holds.
      const live = lines.filter((r) => r.retired !== true);
      if (resources) {
        const expected = resources.filter(durable);
        sameSet(live, expected);
        const byId = new Map(expected.map((r) => [key(r), canonical(r)]));
        requireThat(
          live.every((r) => canonical(r) === byId.get(key(r))),
          "Export post-images differ from the same baseline inventory",
        );
        const listed = new Set(resources.map(key));
        requireThat(
          lines.every((r) => r.retired !== true || !listed.has(key(r))),
          "Export retires a resource the inventory lists",
        );
      }
      if (caps.core.pull) {
        const p = decoded(await request(`${PULL}?after=${encodeURIComponent(begin.cursor)}`));
        page(p);
      }
      if (caps.core.export.revisions) {
        const history = await request("-/export?revisions=true", {
          headers: { Accept: "application/jsonl" },
        });
        requireThat(history.status === 200, "History export unavailable");
        const records = history.text.trimEnd().split("\n").map(parseJson),
          begin = records.shift(),
          end = records.pop();
        requireThat(
          begin?.kind === "export-begin" &&
            typeof begin.cursor === "string" &&
            end?.kind === "export-end" &&
            end.count === records.length,
          "History export incomplete",
        );
        requireThat(records.every(durable), "History export holds a resource that is not Durable");
        const keys = new Set();
        for (const r of records) {
          resource(r);
          const k = canonical([key(r), r.id.rev]);
          requireThat(!keys.has(k), "History export repeats a revision");
          keys.add(k);
        }
        // Checked against the inventory when it completed, like the current-state export above.
        for (const r of (resources ?? []).filter(durable))
          requireThat(
            keys.has(canonical([key(r), r.id.rev])),
            "History export omits a known revision",
          );
      }
      if (!caps.core.export.revisions)
        await fault("-/export?revisions=true", [400], "invalid-parameter");
    },
    "core.safe-reads": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.pull, "Pull is not offered");
      requiredValue(initialFeed, "feed");
      const events = await collect(
        (after) =>
          request(`${PULL}?after=${encodeURIComponent(after ?? initialFeed)}`).then(decoded),
        { check: (e) => changeEvent(e, caps.scope.revisionModel) },
      );
      requireThat(
        !events.some(
          (e) => ["call-enter", "call-leave"].includes(e.kind) && safeCalls.has(e.callId),
        ),
        "Safe operation emitted an unsafe call frame",
      );
    },
    "core.unoffered": async () => {
      requiredValue(caps, "discovery");
      if (!readOnlyVerified) throw new NotRun("Read-only capability admission failed");
      if (!options.allowRefusalProbes)
        throw new NotRun(
          "Explicit refusal-probe permission is required for mutation-method negative checks",
        );
      const targetId = `provider-kit-refusal-${randomUUID()}`;
      for (const method of ["PUT", "PATCH", "DELETE", "POST"])
        await fault(targetId, [405, 422], "capability-not-supported", { method, body: {} });
      // The changefeed is a source (core.lumen.md#§3.2), so a push at its fence (core.lumen.md#push) faults 405
      // `channel-not-pushable` (core.lumen.md#push, core.lumen.md#D.8), or `capability-not-supported` where push itself is
      // not offered (core.lumen.md#D.8).
      if (caps.core.pull) {
        const p = await fault(`${CHANNEL}/-/push`, [405], undefined, {
          method: "POST",
          body: "{}\n",
          headers: { "Content-Type": "application/jsonl" },
        });
        requireThat(
          (caps.core.push
            ? ["channel-not-pushable"]
            : ["channel-not-pushable", "capability-not-supported"]
          ).includes(p.code),
          "A push to the changefeed must be refused channel-not-pushable",
        );
      }
      if (!caps.core.revisions)
        await fault("sys/capabilities/-/revisions", [405, 422], "capability-not-supported");
    },
    "core.history": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.revisions || options.requiredHistory, "Prior history is not offered");
      requiredValue(resources, "inventory");
      await historyCase({
        caps,
        resources,
        scope: target.scope,
        request,
        decoded,
        fault,
        opened,
      });
    },
    "core.restart": async () => {
      requiredValue(caps, "discovery");
      const durable =
        caps.scope.storageClasses.includes("durable") ||
        (resources ?? []).some((r) => r.storageClass === "durable");
      ifOffered(durable, "No durable persistence is offered; intrinsic baseline is computed");
      if (!target.restart)
        throw new NotRun("Durable read-only data needs a provider restart witness");
      await target.restart();
      for (const r of samples ?? [discovery])
        requireThat(
          isDeepStrictEqual(decoded(await request(pointUrl(r))), r),
          "Resource changed after restart",
        );
    },
  };
  try {
    for (const id of rowIds) {
      const start = performance.now();
      const row = { id, required: true, state: "not-run" };
      try {
        if (options.only && !options.only.includes(id))
          throw new NotRun("Outside focused development run");
        await rows[id]();
        row.state = "pass";
      } catch (error) {
        row.state =
          error instanceof NotApplicable
            ? "not-applicable"
            : error instanceof NotRun
              ? "not-run"
              : error instanceof Violation
                ? "fail"
                : "harness-error";
        row.reason =
          error instanceof Violation ||
          error instanceof NotApplicable ||
          error instanceof NotRun ||
          error instanceof HarnessError
            ? error.message
            : "Checker could not complete observation";
        if (error instanceof NotApplicable) row.required = false;
      }
      row.durationMs = Math.round(performance.now() - start);
      report.obligations.push(row);
      done.set(id, row);
      progress({ completed: done.size, total: rowIds.length, id, state: row.state });
    }
  } finally {
    io.close();
    try {
      await target.cleanup?.();
      report.lifecycle.cleanup = "pass";
    } catch {
      report.lifecycle.cleanup = "harness-error";
    }
  }
  report.exchanges = io.receipts;
  return qualify(report, { executionIds: rowIds });
}
