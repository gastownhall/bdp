// The Core 0.2.3 read/write profile. Every obligation cites the normative text it checks, as
// `core.lumen L<line> <anchor>` in specs/generated/core.lumen; a test holds each cited line to
// existing text. Nothing here is read from any implementation.
import { statusObligations } from "./statuses.mjs";
import { applicableIf, requireThat } from "./errors.mjs";
import { randomUUID } from "node:crypto";
import { malformedCalls } from "../call-arguments.mjs";
import { idPath } from "./http.mjs";
import {
  closedRecord,
  booleans,
  isObject,
  resource,
  projectedResource,
  absoluteHttpUrl,
  conditionKinds,
  serviceOnlyProvenance,
  serviceOnlyPrincipal,
} from "./contract.mjs";
import { writeObligations } from "./writes.mjs";
import { historyObligations } from "./history.mjs";
import { feedObligations } from "./feed.mjs";
import { commitObligations } from "./commit.mjs";
import { revisionObligations } from "./revs.mjs";

const D = ["core.discovery"];

export const coreObligations = [
  {
    id: "core.discovery",
    title: "The signpost and /sys/capabilities describe a scope offering the read/write primitives",
    cites: [
      "core.lumen.md#ServiceDescriptor ServiceDescriptor",
      "core.lumen.md#SupportedVersion SupportedVersion",
      "core.lumen.md#Capabilities Capabilities (a Bead: get /sys/capabilities is a rep)",
      "core.lumen.md#CoreCapabilities CoreCapabilities",
      "core.lumen.md#ScopeCapabilities ScopeCapabilities",
      "core.lumen.md#ShowCaps ShowCaps, EnumerateCaps, ChangesCaps",
      "core.lumen.md#ExportCaps ExportCaps, ImportCaps",
      "core.lumen.md#ConditionKind ConditionKind (RC3.1: the wire kind, kebab-cased)",
      "core.lumen.md#ServiceLinks ServiceLinks",
      "core.lumen.md#AbsoluteHttpUrl AbsoluteHttpUrl (RC3.1)",
    ],
    run: async (ctx) => {
      const signpost = ctx.json(await ctx.request("GET", ""), 200, "GET / (ServiceDescriptor)");
      closedRecord(
        signpost,
        ["version", "revision", "supportedVersions", "scope", "base", "links"],
        ["version", "links"],
        "ServiceDescriptor",
      );
      // Every BDP version the service can speak, `version` among them
      // (core.lumen.md#ServiceDescriptor, core.lumen.md#SupportedVersion).
      if (signpost.supportedVersions !== undefined) {
        requireThat(
          Array.isArray(signpost.supportedVersions),
          "ServiceDescriptor.supportedVersions must be an array",
        );
        for (const [i, entry] of signpost.supportedVersions.entries()) {
          closedRecord(
            entry,
            ["version", "spec"],
            ["version", "spec"],
            `ServiceDescriptor.supportedVersions[${i}]`,
          );
          requireThat(
            typeof entry.version === "string" && /^\d+\.\d+\.\d+/.test(entry.version),
            `ServiceDescriptor.supportedVersions[${i}].version is not a SemVer`,
          );
          absoluteHttpUrl(entry.spec, `ServiceDescriptor.supportedVersions[${i}].spec`);
        }
        requireThat(
          signpost.supportedVersions.some((e) => e.version === signpost.version),
          "ServiceDescriptor.supportedVersions does not include its version",
        );
        requireThat(
          new Set(signpost.supportedVersions.map((e) => e.version)).size ===
            signpost.supportedVersions.length,
          "ServiceDescriptor.supportedVersions lists a version twice",
        );
      }
      requireThat(
        /^0\.2\.3(?:[-+].*)?$/.test(signpost.version),
        "ServiceDescriptor.version is not 0.2.3",
      );
      closedRecord(
        signpost.links,
        ["serviceMeta", "serviceDoc", "changes"],
        [],
        "ServiceDescriptor.links",
      );
      if (signpost.base !== undefined) absoluteHttpUrl(signpost.base, "ServiceDescriptor.base");
      for (const [name, url] of Object.entries(signpost.links))
        absoluteHttpUrl(url, `ServiceDescriptor.links.${name}`);

      const rep = ctx.json(
        await ctx.request("GET", "sys/capabilities"),
        200,
        "GET /sys/capabilities",
      );
      // Read before the revision model is known. The revision a versioned scope owes it is
      // core.rev.every-resource's to check, so that defect fails that obligation alone.
      resource(rep, { what: "/sys/capabilities", versioned: false });
      const caps = rep.body;
      closedRecord(caps, ["core", "scope"], ["core", "scope"], "Capabilities");
      const primitives = [
        "show",
        "enumerate",
        "changes",
        "create",
        "put",
        "patch",
        "delete",
        "revisions",
        "export",
        "import",
        "call",
      ];
      closedRecord(caps.core, primitives, ["show"], "CoreCapabilities");
      closedRecord(caps.core.show, ["selector"], ["selector"], "ShowCaps");
      booleans(caps.core.show, ["selector"], "ShowCaps");
      closedRecord(
        caps.scope,
        ["storageClasses", "revisionModel", "idModel", "aliases", "bodyFormSpill"],
        ["storageClasses", "revisionModel", "idModel"],
        "ScopeCapabilities",
      );
      requireThat(
        Array.isArray(caps.scope.storageClasses),
        "ScopeCapabilities.storageClasses must be an array",
      );
      requireThat(
        ["versioned", "unversioned"].includes(caps.scope.revisionModel),
        "revisionModel is outside its enumeration",
      );
      requireThat(
        ["permanent", "reusable"].includes(caps.scope.idModel),
        "idModel is outside its enumeration",
      );
      if (caps.scope.aliases !== undefined)
        requireThat(isObject(caps.scope.aliases), "AliasCaps must be an object");
      // The read side this profile relies on.
      for (const p of ["enumerate", "changes", "export"])
        requireThat(
          caps.core[p] !== undefined,
          `A read/write scope must advertise \`${p}\` for this profile`,
        );
      closedRecord(
        caps.core.enumerate,
        ["conditions", "selector", "sort", "compactFilter", "matchModes", "maxLimit"],
        ["conditions", "selector", "sort", "compactFilter"],
        "EnumerateCaps",
      );
      booleans(caps.core.enumerate, ["selector", "sort", "compactFilter"], "EnumerateCaps");
      requireThat(
        Array.isArray(caps.core.enumerate.conditions),
        "EnumerateCaps.conditions must be an array",
      );
      for (const kind of caps.core.enumerate.conditions) {
        requireThat(
          conditionKinds.includes(kind),
          "EnumerateCaps.conditions advertises a value that is not a ConditionKind: each is the wire `kind`, kebab-cased",
        );
      }
      closedRecord(caps.core.changes, ["sse"], ["sse"], "ChangesCaps");
      booleans(caps.core.changes, ["sse"], "ChangesCaps");
      closedRecord(
        caps.core.export,
        ["revisions", "selector"],
        ["revisions", "selector"],
        "ExportCaps",
      );
      booleans(caps.core.export, ["revisions", "selector"], "ExportCaps");
      if (caps.core.import !== undefined) {
        closedRecord(
          caps.core.import,
          ["historyRestore", "window"],
          ["historyRestore"],
          "ImportCaps",
        );
        booleans(caps.core.import, ["historyRestore"], "ImportCaps");
      }
      ctx.caps = caps;
    },
  },
  {
    id: "core.discovery.versioned",
    needs: D,
    title: "The scope is versioned and advertises revisions with a closed RevisionsCaps",
    cites: [
      "core.lumen.md#CoreCapabilities CoreCapabilities.revisions (present iff versioned)",
      "core.lumen.md#RevisionModel RevisionModel",
      "core.lumen.md#RevisionsCaps RevisionsCaps { selector: bool }",
      "core.lumen.md#Appendix C Appendix C (a record lowers closed)",
    ],
    run: async ({ caps }) => {
      requireThat(
        caps.scope.revisionModel === "versioned",
        "revisionModel is not `versioned`; this profile qualifies a versioned scope",
      );
      requireThat(
        caps.core.revisions !== undefined,
        "A versioned scope must advertise `revisions`",
      );
      closedRecord(caps.core.revisions, ["selector"], ["selector"], "RevisionsCaps");
      booleans(caps.core.revisions, ["selector"], "RevisionsCaps");
    },
  },
  {
    id: "core.discovery.permanent",
    needs: D,
    title: "The scope declares permanent ids (versioned requires permanent)",
    cites: [
      "core.lumen.md#ScopeCapabilities ScopeCapabilities (versioned ⇒ permanent)",
      "core.lumen.md#IdModel IdModel",
    ],
    run: async ({ caps }) => {
      requireThat(
        caps.scope.idModel === "permanent",
        `idModel is \`${caps.scope.idModel}\`; a versioned scope must be permanent`,
      );
    },
  },
  {
    id: "core.discovery.writes",
    needs: D,
    title: "create, put, patch and delete are advertised with their closed capability records",
    cites: [
      "core.lumen.md#CoreCapabilities CoreCapabilities (create/put/patch/delete)",
      "core.lumen.md#CreateCaps CreateCaps",
      "core.lumen.md#PutCaps PutCaps",
      "core.lumen.md#PatchCaps PatchCaps",
      "core.lumen.md#DeleteCaps DeleteCaps (cascade requires referentialIntegrity)",
    ],
    run: async ({ caps }) => {
      for (const p of ["create", "put", "patch", "delete"])
        requireThat(caps.core[p] !== undefined, `A read/write scope must advertise \`${p}\``);
      const c = caps.core;
      closedRecord(
        c.create,
        ["serverAllocatesId", "clientProposedId", "idempotencyKey"],
        ["serverAllocatesId", "clientProposedId", "idempotencyKey"],
        "CreateCaps",
      );
      booleans(c.create, ["serverAllocatesId", "clientProposedId", "idempotencyKey"], "CreateCaps");
      requireThat(
        c.create.serverAllocatesId || c.create.clientProposedId,
        "CreateCaps offers no way to name a created resource",
      );
      closedRecord(
        c.put,
        ["ifRevision", "ifAbsent", "precondition", "revive"],
        ["ifRevision", "ifAbsent", "precondition", "revive"],
        "PutCaps",
      );
      booleans(c.put, ["ifRevision", "ifAbsent", "precondition", "revive"], "PutCaps");
      closedRecord(
        c.patch,
        ["ifRevision", "precondition"],
        ["ifRevision", "precondition"],
        "PatchCaps",
      );
      booleans(c.patch, ["ifRevision", "precondition"], "PatchCaps");
      closedRecord(
        c.delete,
        ["ifRevision", "precondition", "referentialIntegrity", "cascade", "dryRun"],
        ["ifRevision", "precondition"],
        "DeleteCaps",
      );
      booleans(
        c.delete,
        ["ifRevision", "precondition", "referentialIntegrity", "cascade", "dryRun"],
        "DeleteCaps",
      );
      if (c.delete.cascade)
        requireThat(
          c.delete.referentialIntegrity === true,
          "DeleteCaps.cascade requires referentialIntegrity",
        );
    },
  },
  {
    id: "core.discovery.call",
    needs: D,
    title: "call, where advertised, carries its closed, empty record",
    cites: [
      "core.lumen.md#CoreCapabilities CoreCapabilities.call",
      "core.lumen.md#CallCaps CallCaps",
    ],
    run: async ({ caps }) => {
      applicableIf(caps.core.call !== undefined, "call is not advertised");
      closedRecord(caps.core.call, [], [], "CallCaps");
    },
  },
  {
    id: "core.projection",
    needs: ["core.discovery", "core.discovery.writes", "core.discovery.versioned"],
    title:
      "A projected get, enumerate item or revision is a ProjectedResource: the body omitted when asked, id and type never dropped",
    cites: [
      "core.lumen.md#ProjectedResource ProjectedResource (RC3.1)",
      "core.lumen.md#show show (success: ProjectedResource)",
      "core.lumen.md#ResourcePage ResourcePage (items: [ProjectedResource])",
      "core.lumen.md#selector selector (baseline ?omit=; type/id are never dropped)",
      "core.lumen.md#ShowCaps ShowCaps.selector, EnumerateCaps.selector",
      "core.lumen.md#RevisionsCaps RevisionsCaps.selector",
    ],
    run: async (ctx) => {
      const c = ctx.caps.core;
      applicableIf(
        c.show.selector || c.enumerate?.selector || c.revisions?.selector,
        "No read advertises a selector",
      );
      const text = ctx.text("projection");
      const created = await ctx.create("projection", ctx.body(text));
      const omitted = (item, what) => {
        projectedResource(item, { what });
        requireThat(item.body === undefined, `${what} carries the body it was asked to omit`);
      };
      if (c.show.selector) {
        const p = ctx.json(
          await ctx.request("GET", idPath(created.id), { query: { omit: "/body" } }),
          200,
          "get ?omit=/body",
        );
        omitted(p, "get ?omit=/body");
        requireThat(p.id.id === created.id, "A projected get names another resource");
        const kept = ctx.json(
          await ctx.request("GET", idPath(created.id), { query: { omit: "/id,/type,/body" } }),
          200,
          "get ?omit=/id,/type,/body",
        );
        omitted(kept, "get ?omit=/id,/type,/body");
        requireThat(kept.id.id === created.id, "A selector dropped the id");
      }
      if (c.enumerate?.selector) {
        const items = await ctx.enumerate([ctx.eq(["body", ctx.subject.textField], text)], {
          omit: "/body",
        });
        requireThat(
          items.length === 1 && items[0].id?.id === created.id,
          "A projected enumerate did not find the one resource its where names",
        );
        omitted(items[0], "enumerate ?omit=/body item");
      }
      if (c.revisions?.selector) {
        const r = await ctx.request("GET", `${idPath(created.id)}/-/revisions`, {
          query: { omit: "/body" },
        });
        const page = ctx.json(r, 200, "revisions ?omit=/body");
        requireThat(
          Array.isArray(page.items) && page.items.length === 1,
          "A projected history did not carry the one revision",
        );
        omitted(page.items[0], "revisions ?omit=/body item");
      }
    },
  },
  {
    id: "core.call.named-arguments",
    needs: D,
    title: "Refusal only — malformed argument objects and duplicate names fail before dispatch",
    cites: ["core.lumen.md#Request Request", "core.lumen.md#call call (call-named-arguments)"],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.call !== undefined, "`call` is not advertised");
      applicableIf(ctx.subject.call !== undefined, "The subject names no operation to call");
      const { operation, arguments: args } = ctx.subject.call;
      for (const [what, body] of malformedCalls(args)) {
        const response = await ctx.request("POST", `${idPath(operation)}/-/call`, {
          headers: { "Content-Type": "application/json" },
          body,
        });
        const p = ctx.fault(response, 400, "malformed-request", what);
        requireThat(
          !Object.hasOwn(p, "outcome") && !Object.hasOwn(p, "callId"),
          "Pre-dispatch refusal carries an outcome or callId",
        );
      }
    },
  },
  {
    id: "core.call.provenance",
    needs: D,
    title:
      "call takes the caller's part of provenance as a closed CallerProvenance: service-only fields and a principal's basis are refused 400",
    cites: [
      "core.lumen.md#Request Request (provenance: CallerProvenance, RC3.1)",
      "core.lumen.md#CallerProvenance CallerProvenance (closed; service-only fields refused 400 invalid-parameter)",
      "core.lumen.md#CallerPrincipal CallerPrincipal (no basis, no authority)",
      "core.lumen.md#call call",
      "core.lumen.md#CoreCapabilities CoreCapabilities.call",
    ],
    run: async (ctx) => {
      applicableIf(ctx.caps.core.call !== undefined, "`call` is not advertised");
      // Core no longer discovers the installed operations (core.lumen.md#§3): the subject names one to call.
      applicableIf(ctx.subject.call !== undefined, "The subject names no operation to call");
      const { operation, arguments: args } = ctx.subject.call;
      const send = (provenance) =>
        ctx.request("POST", `${idPath(operation)}/-/call`, {
          body: {
            arguments: args,
            idempotencyKey: `conf-${randomUUID()}`,
            ...(provenance === undefined ? {} : { provenance }),
          },
        });
      const attested = {
        id: "urn:bdp-conformance:attested",
        displayName: "bdp-conformance",
        roles: ["observer"],
      };
      const reply = ctx.json(
        await send({
          principals: [attested],
          message: "bdp-conformance call provenance",
          metadata: { run: ctx.runId },
        }),
        200,
        `call of ${operation} with a CallerProvenance`,
      );
      requireThat(
        isObject(reply.outcome) && typeof reply.outcome.kind === "string",
        "A call answers a Reply with an outcome",
      );
      const refused = [
        ...serviceOnlyProvenance.map((field) => [
          `provenance.${field}`,
          {
            message: "forged",
            [field]:
              field === "previousRevision"
                ? "1"
                : field === "inception"
                  ? "import"
                  : "2000-01-01T00:00:00Z",
          },
        ]),
        ...serviceOnlyPrincipal.map((field) => [
          `a principal's ${field}`,
          {
            principals: [
              {
                ...attested,
                [field]: field === "basis" ? "channel-authenticated" : "https://elsewhere.test/",
              },
            ],
          },
        ]),
        ["an undeclared member", { message: "forged", undeclared: true }],
      ];
      for (const [what, provenance] of refused)
        ctx.fault(
          await send(provenance),
          400,
          "invalid-parameter",
          `a call whose provenance carries ${what}`,
        );
    },
  },
  ...writeObligations,
  ...historyObligations,
  ...feedObligations,
  ...commitObligations,
  ...revisionObligations,
  // Last, so it holds every fault the run provoked.
  ...statusObligations,
];
