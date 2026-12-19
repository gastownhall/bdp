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
import { malformedCalls } from "./call-arguments.mjs";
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
  "core.enumerate-continuation",
  "core.enumerate-formats",
  "core.feed",
  "core.descriptors",
  "stdlib.query",
  "stdlib.query-limits",
  "stdlib.query-jsonl",
  "stdlib.query-rejections",
  "stdlib.query-via",
  "stdlib.count",
  "stdlib.search",
  "stdlib.graph",
  "stdlib.duplicates",
  "stdlib.similar",
  "stdlib.lint",
  "core.sorting",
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
const CHANGES = "-/changes";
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
      "https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md",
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
    lastEvent,
    retained,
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
  // After the first page the cursor carries the selection. Keep the route and page size.
  const opened = async (path, { check = () => {}, name = "stream" } = {}) => {
    const all = [],
      tokens = new Set();
    const url = new URL(path, target.scope);
    let first;
    for (let n = 0; n < (options.maxPages ?? 10000); n++) {
      const r = await request(url.href);
      const p = decoded(r);
      page(p);
      if (name === "enumerate") for (const contract of descriptions) contract.inventory(p);
      first ??= p;
      requireThat(
        /(^|,)\s*no-store\s*(,|$)/i.test(r.headers["cache-control"] ?? ""),
        "Paged read must carry Cache-Control: no-store",
      );
      if (url.searchParams.has("limit"))
        requireThat(
          p.items.length <= Number(url.searchParams.get("limit")),
          "Page exceeds requested limit",
        );
      for (const item of p.items) {
        check(item);
        all.push(item);
      }
      if (p.cursor === undefined) return { first, all };
      requireThat(
        p.items.length > 0 && !tokens.has(p.cursor),
        "Continuation cursor made no progress",
      );
      tokens.add(p.cursor);
      const limit = url.searchParams.get("limit");
      url.search = "";
      if (limit !== null) url.searchParams.set("limit", limit);
      url.searchParams.set("after", p.cursor);
      if (n && n % 100 === 0) progress({ stream: name, pages: n, items: all.length });
    }
    throw new HarnessError("Read exceeded checker page bound");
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
  // The URL selects the store. Even a redundant scope must fail before dispatch.
  const rejectExplicitScope = async (name, args) => {
    for (const scope of [null, target.scope]) {
      const refusal = await fault(`${stdlibRoot}/${name}/-/call`, [400], "invalid-parameter", {
        method: "POST",
        body: { arguments: { ...args, scope }, idempotencyKey: randomUUID() },
      });
      requireThat(!("callId" in refusal || "outcome" in refusal), "Expected a bare Problem");
    }
  };
  const invoke = async (name, args, init = {}) => {
    const cause = randomUUID();
    const path = `${stdlibRoot}/${name}/-/call`;
    const options = {
      method: "POST",
      body: {
        arguments: { ...args },
        idempotencyKey: randomUUID(),
        causedBy: cause,
      },
      ...init,
    };
    const r = await request(path, options);
    const streamed = init.headers?.Accept === "application/jsonl";
    let v, items;
    if (streamed) {
      // This profile checks the whole result against the inventory. First-item timing
      // and interruption are separate probes in call-stream.mjs.
      requireThat(
        r.status === 200 && r.headers["content-type"]?.split(";")[0].trim() === "application/jsonl",
        "Query must negotiate JSON Lines",
      );
      requireThat(
        /(^|,)\s*accept\s*(,|$)/i.test(r.headers.vary ?? ""),
        "Query must vary on Accept",
      );
      requireThat(
        r.headers["content-length"] !== undefined ||
          /\bchunked\b/i.test(r.headers["transfer-encoding"] ?? ""),
        "Query needs explicit HTTP completion framing",
      );
      const lines = r.text.split("\n");
      const tail = lines.pop();
      requireThat(tail.trim(), "Query needs an unterminated terminal Reply");
      v = parseJson(tail);
      items = lines.map(parseJson);
    } else v = decoded(r);
    reply(v, 200, { streamed });
    for (const check of descriptions) check.call(`/${path}`, options.body, v, streamed);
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
    return items ?? v.outcome.value;
  };
  const queryAll = async (where, select) => {
    const matches = await invoke("query", { where, ...(select ? { select } : {}) });
    requireThat(Array.isArray(matches), "Query success must be an array");
    for (const r of matches)
      resource(r, { partial: !!select, revisionModel: caps.scope.revisionModel });
    return matches;
  };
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
  const checkHeaders = (r, type) => {
    requireThat(
      r.status === 200 &&
        (r.headers["content-type"] ?? "").split(";")[0].trim().toLowerCase() === type,
      "Wrong changes status or media type",
    );
    requireThat(
      /(^|,)\s*accept\s*(,|$)/i.test(r.headers.vary ?? ""),
      "Changes must vary on Accept",
    );
    requireThat(
      /(^|,)\s*no-store\s*(,|$)/i.test(r.headers["cache-control"] ?? ""),
      "Changes must disable caching",
    );
  };
  const changes = async (after, limit, Accept = "application/jsonl") => {
    const q = new URLSearchParams();
    if (after !== undefined) q.set("after", String(after));
    if (limit !== undefined) q.set("limit", String(limit));
    const r = await request(`${CHANGES}?${q}`, { headers: { Accept } });
    if (after === 0 && r.status === 410) {
      requireThat(
        r.headers["content-type"]?.split(";")[0].trim() === "application/problem+json",
        "Expired changes need a Problem",
      );
      const refused = parseJson(r.text);
      problem(refused, 410);
      requireThat(refused.code === "cursor-expired", "Retention gaps must fault cursor-expired");
      return undefined;
    }
    checkHeaders(r, "application/jsonl");
    requireThat(
      r.headers["content-length"] !== undefined ||
        /\bchunked\b/i.test(r.headers["transfer-encoding"] ?? ""),
      "Change delivery needs explicit HTTP completion framing",
    );
    const lines = r.text.split("\n");
    if (lines.at(-1) === "") lines.pop();
    const events = lines.map(parseJson);
    if (limit !== undefined)
      requireThat(events.length <= limit, "Changes exceeded the requested limit");
    let prev = after ?? 0;
    for (const e of events) {
      changeEvent(e, caps.scope.revisionModel);
      requireThat(
        e.ordinal > prev,
        "Change positions must strictly increase after the supplied ordinal",
      );
      prev = e.ordinal;
    }
    return events;
  };
  const exportPosition = async (begin) => {
    if (!caps.core.changes) {
      requireThat(
        begin.changeOrdinal === undefined,
        "Export includes changeOrdinal without changes support",
      );
      return;
    }
    const n = begin.changeOrdinal;
    requireThat(
      (Number.isSafeInteger(n) || typeof n === "bigint") && n >= 0,
      "An export needs a non-negative changeOrdinal",
    );
    if (lastEvent)
      requireThat(n >= lastEvent.ordinal, "Export predates a change visible before the snapshot");
    requireThat((await changes(n)) !== undefined, "An export cannot resume at an expired position");
  };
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

      const r = requiredValue(restricted()[0], "inventory sample"),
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
    "core.enumerate-continuation": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.enumerate, "Enumerate is not offered");
      requiredValue(resources, "inventory");
      const { first, all } = await opened("-/enumerate?limit=1");
      sameSet(all, resources);
      if (resources.length > 1) {
        requireThat(
          first.items.length === 1 && typeof first.cursor === "string",
          "Missing continuation on a partial read",
        );
        const url = `-/enumerate?after=${encodeURIComponent(first.cursor)}`;
        const again = await opened(url);
        requireThat(
          isDeepStrictEqual(again.all, all.slice(1)),
          "Cursor did not replay the same snapshot suffix",
        );
        // A mismatched selection cannot silently reinterpret the cursor.
        await fault(
          `${url}&where=${encodeURIComponent(JSON.stringify([guard()]))}`,
          [400],
          "invalid-parameter",
        );
      }
      for (const limit of [0, -1])
        await fault(`-/enumerate?limit=${limit}`, [400], "invalid-parameter");
      const bound = caps.core.enumerate.maxLimit;
      // Everything fits: no cursor.
      if (resources.length && resources.length <= (bound ?? resources.length)) {
        const all = decoded(await request(`-/enumerate?limit=${resources.length}`));
        page(all);
        requireThat(
          all.cursor === undefined,
          "An answer that holds every member must name no cursor",
        );
        sameSet(all.items, resources);
      }
      // `maxLimit` is a ceiling a read pages past: a `limit` above it clamps to `maxLimit` items
      // and a resume cursor, and is not a fault (core.lumen.md#§2.2, core.lumen.md#CoreCapabilities).
      if (bound !== undefined) {
        const normal = decoded(await request("-/enumerate"));
        page(normal);
        requireThat(
          normal.items.length <= bound,
          "A first answer exceeded the advertised maxLimit",
        );
        const over = decoded(await request(`-/enumerate?limit=${bound + 1}`));
        page(over);
        requireThat(
          over.items.length === Math.min(resources.length, bound) &&
            (resources.length <= bound || typeof over.cursor === "string"),
          "A limit above maxLimit must clamp to maxLimit items and a cursor",
        );
      }
    },
    "core.enumerate-formats": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.enumerate, "Enumerate is not offered");
      requiredValue(resources, "inventory");
      for (const Accept of ["application/json", "*/*"]) {
        page(decoded(await request("-/enumerate", { headers: { Accept } })));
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
      await rejectExplicitScope("query", { where: { kind: "all", of: [] } });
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
    "stdlib.query-jsonl": async () => {
      requiredValue(caps, "discovery");
      ifOffered(hasStdlib("query"), "stdlib/query is not offered");
      requiredValue(resources, "inventory");
      const op = decoded(await request(`${stdlibRoot}/query`));
      requireThat(
        op.body.signature?.success?.kind === "array" &&
          isDeepStrictEqual(op.body.produces, ["json", "jsonl"]),
        "Query must reflect array success and its response formats",
      );
      const items = await invoke(
        "query",
        { where: { kind: "all", of: [] } },
        { headers: { Accept: "application/jsonl" } },
      );
      for (const r of items) resource(r, { revisionModel: caps.scope.revisionModel });
      sameSet(items, resources);
    },
    "stdlib.query-limits": async () => {
      requiredValue(caps, "discovery");
      ifOffered(hasStdlib("query"), "stdlib/query is not offered");
      requiredValue(resources, "inventory");
      if (resources.length < 2) throw new NotRun("Two resources are needed to test a limit");
      const where = cond(guard());
      const limited = await invoke("query", { where, limit: 1 });
      requireThat(
        Array.isArray(limited) &&
          limited.length === 1 &&
          restricted().some((r) => key(r) === key(limited[0])),
        "Query limit must bound the result array",
      );
      for (const limit of [0, -1])
        await fault(`${stdlibRoot}/query/-/call`, [400], "invalid-parameter", {
          method: "POST",
          body: {
            arguments: { where, limit },
            idempotencyKey: randomUUID(),
          },
        });
    },
    "stdlib.query-rejections": async () => {
      requiredValue(caps, "discovery");
      ifOffered(hasStdlib("query"), "stdlib/query is not offered");
      const path = `${stdlibRoot}/query/-/call`;
      const args = { where: { kind: "all", of: [] } };
      for (const [, body] of malformedCalls(args))
        await fault(path, [400], "malformed-request", { method: "POST", body });
      // Only the installed stdlib query has this known signature. Its optional
      // limit may be omitted, but an explicitly supplied null is not an integer.
      for (const invalid of [
        {},
        { ...args, Where: args.where },
        { ...args, limit: null },
        { ...args, limit: [1] },
      ])
        await fault(path, [400], "invalid-parameter", {
          method: "POST",
          body: { arguments: invalid, idempotencyKey: randomUUID() },
        });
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
            arguments: { where },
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
            arguments: { where: { kind: "via", edge: "provider-kit/absent" } },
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
      await rejectExplicitScope("count", {});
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
        opened,
        fault,
      });
    },
    "stdlib.search": async () => {
      ifOffered(
        hasStdlib("search") || options.requiredStdlib?.includes("search"),
        "Search not offered",
      );
      requireThat(hasStdlib("search"), "Required stdlib search capability is missing");
      await rejectExplicitScope("search", { text: "migration" });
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
      ifOffered(caps.core.changes, "Changes not offered");
      const events = await changes(undefined, undefined, "*/*");
      // A quiescent log may have pruned its beginning. Distinguish a complete replay from an explicit gap.
      const replay = await changes(0);
      if (replay !== undefined)
        requireThat(
          isDeepStrictEqual(replay, events),
          "Replaying from zero changed the retained sequence",
        );
      const first = await changes(undefined, 1);
      if (events.length)
        requireThat(
          isDeepStrictEqual(first[0], events[0]),
          "Catch-up must begin with the earliest retained event",
        );
      if (events.length >= 2) {
        const tail = await changes(events.at(-2).ordinal, 1);
        requireThat(
          isDeepStrictEqual(tail[0], events.at(-1)),
          "Exclusive resume skipped the next change",
        );
      }
      await fault(`${CHANGES}?limit=0`, [400], "invalid-parameter", {
        headers: { Accept: "application/jsonl" },
      });
      await fault(`${CHANGES}?after=invalid`, [400], "invalid-parameter", {
        headers: { Accept: "application/jsonl" },
      });
      await fault(CHANGES, [406], "not-acceptable", { headers: { Accept: "application/json" } });
      if (!caps.core.changes.sse)
        await fault(CHANGES, [406], "not-acceptable", { headers: { Accept: "text/event-stream" } });
      retained = events;
      lastEvent = events.at(-1);
      initialFeed = lastEvent?.ordinal ?? 0;
    },
    "core.live": async () => {
      requiredValue(caps, "discovery");
      ifOffered(caps.core.changes?.sse || options.requiredSse, "SSE not offered");
      requireThat(caps.core.changes?.sse === true, "Required live SSE capability is missing");
      const cursor = requiredValue(initialFeed, "change position");
      const windows = [{ path: CHANGES, headers: { Accept: "text/event-stream" } }];
      if (cursor)
        windows.push({
          path: `${CHANGES}?after=0`,
          headers: { Accept: "text/event-stream", "Last-Event-ID": String(cursor) },
        });
      for (const init of windows) {
        const r = await request(init.path, { headers: init.headers, observeForMs: 300 });
        checkHeaders(r, "text/event-stream");
        requireThat(r.live === true, "Advertised SSE must remain a live event-stream");
        const replay = init.headers["Last-Event-ID"] === undefined;
        let prev = replay ? 0 : cursor;
        let seen = 0;
        // Do not inspect an event whose terminating empty line has not yet arrived.
        for (const block of r.text.split(/\r?\n\r?\n/).slice(0, -1)) {
          const lines = block.split(/\r?\n/);
          const data = lines
            .filter((l) => l.startsWith("data:"))
            .map((l) => l.slice(5).trimStart())
            .join("\n");
          if (!data) continue;
          const e = parseJson(data);
          changeEvent(e, caps.scope.revisionModel);
          const id = lines
            .filter((l) => l.startsWith("id:"))
            .at(-1)
            ?.slice(3)
            .trimStart();
          requireThat(
            id === String(e.ordinal) && e.ordinal > prev,
            "SSE needs decimal IDs and exclusive resume",
          );
          if (replay && seen < retained.length)
            requireThat(
              isDeepStrictEqual(e, retained[seen]),
              "SSE catch-up differs from JSON Lines",
            );
          seen++;
          prev = e.ordinal;
        }
        if (replay && seen < retained.length)
          throw new NotRun("SSE catch-up did not finish inside the observation window");
      }
      await fault(`${CHANGES}?after=invalid`, [400], "invalid-parameter", {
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
      await exportPosition(begin);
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
        await exportPosition(begin);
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
      ifOffered(caps.core.changes, "Changes not offered");
      const events = await changes(requiredValue(initialFeed, "feed") || undefined);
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
