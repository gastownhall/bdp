// Wire assertions follow specs/generated/core.lumen. No provider code is imported.
export class Violation extends Error {}
export function requireThat(value, message) {
  if (!value) throw new Violation(message);
}
export const object = (value) =>
  value !== null && typeof value === "object" && !Array.isArray(value);
export function record(value, allowed, required = []) {
  requireThat(object(value), "Expected a JSON record");
  requireThat(
    Object.keys(value).every((k) => allowed.includes(k)),
    "Record contains an undefined member",
  );
  requireThat(
    required.every((k) => Object.hasOwn(value, k)),
    "Record omits a required member",
  );
}
export function string(value) {
  requireThat(typeof value === "string", "Expected a string");
}
export function boolean(value) {
  requireThat(typeof value === "boolean", "Expected a boolean");
}
export function integer(value) {
  requireThat(Number.isSafeInteger(value), "Expected an interoperable integer");
}
const uri = (value) => {
  string(value);
  try {
    new URL(value);
  } catch {
    throw new Violation("Expected an absolute URI");
  }
};
const timestamp = (value) => {
  string(value);
  requireThat(
    /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/.test(value) &&
      Number.isFinite(Date.parse(value)),
    "Expected an RFC3339 timestamp",
  );
};
// TypeRef (core.lumen.md#TypeRef): `{ authority?, type }`, the pair that names a type.
export function typeRef(value) {
  record(value, ["authority", "type"], ["type"]);
  string(value.type);
  if (value.authority !== undefined) reference(value.authority);
}
// BeadSchema (core.lumen.md#§2.1, core.lumen.md#BeadSchema): a type written down as a value. Its wire form is the closed,
// internally tagged union declared there (core.lumen.md#BeadSchema), each arm's `kind` the arm name in kebab-case; a
// JSON Schema document rides only in the `json-type` arm, by value or by URL (JsonSchemaSource,
// core.lumen.md#JsonSchemaSource), and is not opened here.
export function beadSchema(value) {
  requireThat(
    object(value) && typeof value.kind === "string",
    "BeadSchema must be an internally tagged union",
  );
  const bounds = (constraints, numbers, integers, strings = [], booleans = []) => {
    if (constraints === undefined) return;
    record(constraints, [...numbers, ...integers, ...strings, ...booleans]);
    for (const k of numbers)
      if (constraints[k] !== undefined)
        requireThat(Number.isFinite(constraints[k]), "Schema constraint must be a number");
    for (const k of integers) if (constraints[k] !== undefined) integer(constraints[k]);
    for (const k of strings) if (constraints[k] !== undefined) string(constraints[k]);
    for (const k of booleans) if (constraints[k] !== undefined) boolean(constraints[k]);
  };
  const list = (v) => requireThat(Array.isArray(v), "Schema arm expects an array");
  switch (value.kind) {
    case "scalar":
      record(value, ["kind", "of", "constraints"], ["kind", "of"]);
      requireThat(
        ["string", "number", "integer", "bool", "bytes"].includes(value.of),
        "Invalid scalar kind",
      );
      bounds(
        value.constraints,
        ["minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"],
        ["minLength", "maxLength"],
        ["pattern", "format"],
      );
      break;
    case "literal":
      record(value, ["kind", "value"], ["kind", "value"]);
      break;
    case "record":
      record(value, ["kind", "properties", "open"], ["kind", "properties", "open"]);
      list(value.properties);
      for (const p of value.properties) {
        record(
          p,
          ["name", "type", "required", "access", "about", "metadata"],
          ["name", "type", "required"],
        );
        string(p.name);
        annotations(p, "A Record property");
        beadSchema(p.type);
        boolean(p.required);
        // core.lumen.md#rep: at most one access mode applies, so it is one member and not two flags.
        if (p.access !== undefined)
          requireThat(["computed", "readonly"].includes(p.access), "Invalid property access mode");
      }
      boolean(value.open);
      break;
    case "d-u":
      record(value, ["kind", "arms"], ["kind", "arms"]);
      list(value.arms);
      for (const arm of value.arms) {
        record(arm, ["tag", "payload"], ["tag"]);
        string(arm.tag);
        if (arm.payload !== undefined) beadSchema(arm.payload);
      }
      break;
    case "union":
      record(value, ["kind", "options"], ["kind", "options"]);
      list(value.options);
      value.options.forEach(beadSchema);
      break;
    case "array":
      record(value, ["kind", "element", "constraints"], ["kind", "element"]);
      beadSchema(value.element);
      bounds(value.constraints, [], ["minItems", "maxItems"], [], ["uniqueItems"]);
      break;
    case "set":
      record(value, ["kind", "element", "on"], ["kind", "element"]);
      beadSchema(value.element);
      if (value.on !== undefined) {
        list(value.on);
        value.on.forEach(string);
      }
      break;
    case "ref":
      record(value, ["kind", "to"], ["kind"]);
      if (value.to !== undefined) typeRef(value.to);
      break;
    case "json-type": {
      record(value, ["kind", "jsonSchema", "id"], ["kind", "jsonSchema"]);
      const source = value.jsonSchema;
      requireThat(object(source), "JsonSchemaSource must be an internally tagged union");
      if (source.kind === "inline") {
        record(source, ["kind", "text"], ["kind", "text"]);
        string(source.text);
      } else if (source.kind === "url") {
        record(source, ["kind", "url"], ["kind", "url"]);
        string(source.url);
      } else requireThat(false, "Unknown JsonSchemaSource arm");
      if (value.id !== undefined) string(value.id);
      break;
    }
    default:
      requireThat(false, "Unknown closed BeadSchema arm");
  }
}
export function reference(value) {
  record(value, ["scope", "id", "rev"], ["id"]);
  string(value.id);
  if (value.scope !== undefined && value.scope !== null && value.scope !== "uri") uri(value.scope);
  if (value.scope === "uri") uri(value.id);
  if (value.rev !== undefined) string(value.rev);
}
function provenance(value) {
  record(
    value,
    ["principals", "inception", "committedAt", "previousRevision", "message", "metadata"],
    ["principals", "inception", "committedAt"],
  );
  requireThat(Array.isArray(value.principals), "Provenance principals must be an array");
  requireThat(
    ["create", "import", "revive", "unknown"].includes(value.inception),
    "Invalid provenance inception",
  );
  timestamp(value.committedAt);
  for (const p of value.principals) {
    record(p, ["id", "displayName", "roles", "basis", "authority"], ["id", "basis"]);
    uri(p.id);
    if (p.displayName !== undefined) string(p.displayName);
    if (p.roles !== undefined) {
      requireThat(Array.isArray(p.roles), "Principal roles must be an array");
      p.roles.forEach(string);
    }
    // IdentityBasis is explicitly open. Do not reject an unfamiliar authentication basis.
    requireThat(
      typeof p.basis === "string" || (object(p.basis) && typeof p.basis.kind === "string"),
      "Invalid open identity basis",
    );
    if (p.authority !== undefined) uri(p.authority);
  }
  if (value.previousRevision !== undefined) string(value.previousRevision);
  if (value.message !== undefined) string(value.message);
  if (value.metadata !== undefined)
    requireThat(object(value.metadata), "Metadata must remain an opaque record");
}
export function resource(value, { partial = false, revisionModel } = {}) {
  // rep (core.lumen.md#rep): the closed envelope, `retired` its last member. A tombstone carries
  // `retired: true` and a null body; a live revision has `retired` absent or false and a body that
  // is not null (core.lumen.md#rep).
  record(
    value,
    [
      "id",
      "authority",
      "type",
      "body",
      "metadata",
      "provenance",
      "createdAt",
      "storageClass",
      "retired",
    ],
    partial ? ["id", "type"] : ["id", "type", "body"],
  );
  if (value.retired !== undefined) boolean(value.retired);
  if (Object.hasOwn(value, "body"))
    requireThat(
      (value.retired === true) === (value.body === null),
      "A tombstone's body is null and a live resource's is not",
    );
  reference(value.id);
  string(value.type);
  if (revisionModel === "versioned") string(value.id.rev);
  if (revisionModel === "unversioned")
    requireThat(!Object.hasOwn(value.id, "rev"), "Unversioned resource carries a revision");
  if (value.authority !== undefined) {
    reference(value.authority);
    string(value.authority.rev);
  }
  if (value.metadata !== undefined)
    requireThat(object(value.metadata), "Metadata must remain an opaque record");
  if (value.provenance !== undefined) provenance(value.provenance);
  if (value.createdAt !== undefined) timestamp(value.createdAt);
  if (value.storageClass !== undefined) {
    // core.lumen.md#StorageClass: a bare-variant union, so a string on the wire.
    requireThat(
      ["durable", "ephemeral", "intrinsic"].includes(value.storageClass),
      "StorageClass must be durable, ephemeral or intrinsic",
    );
  }
}
// core.lumen.md#ConditionKind: each ConditionKind is the wire `kind` discriminator, the kebab-cased arm name.
export const conditionKinds = [
  "compare",
  "matches",
  "has",
  "missing",
  "contains",
  "contains-any",
  "excludes",
  "is-type",
  "not",
];
export const writeCapabilities = ["create", "put", "patch", "delete", "import", "push"];
// Core 0.2.3's closed capability records (core.lumen.md#§3.3): for each primitive, its members
// and their kinds. A member ending in `?` is optional; every other member is required.
const capabilityRecords = {
  show: { selector: "bool" }, // core.lumen.md#ShowCaps
  enumerate: {
    conditions: "conditions",
    selector: "bool",
    sort: "bool",
    compactFilter: "bool",
    "matchModes?": "matchModes",
    "maxLimit?": "bound",
    "filterFields?": "fieldPaths",
    "sortFields?": "fieldPaths",
  }, // core.lumen.md#EnumerateCaps
  pull: { sse: "bool", jsonl: "bool", filter: "bool", selector: "bool" }, // core.lumen.md#PullCaps
  create: { serverAllocatesId: "bool", clientProposedId: "bool", idempotencyKey: "bool" }, // core.lumen.md#CreateCaps
  put: { ifRevision: "bool", ifAbsent: "bool", precondition: "bool", revive: "bool" }, // core.lumen.md#PutCaps
  patch: { ifRevision: "bool", precondition: "bool" }, // core.lumen.md#PatchCaps
  delete: {
    ifRevision: "bool",
    precondition: "bool",
    "referentialIntegrity?": "bool",
    "cascade?": "bool",
    "dryRun?": "bool",
  }, // core.lumen.md#DeleteCaps
  revisions: { selector: "bool" }, // core.lumen.md#RevisionsCaps
  export: { revisions: "bool", selector: "bool" }, // core.lumen.md#ExportCaps
  import: { historyRestore: "bool", "window?": "bound" }, // core.lumen.md#ImportCaps
  push: { "maxBatch?": "bound", "window?": "bound" }, // core.lumen.md#PushCaps
  call: {}, // core.lumen.md#CallCaps
};
export function capabilities(value) {
  // core.lumen.md#Capabilities: Capabilities is `{ core, scope }`. `packs` is not Core's: it is where the kit reads the
  // stdlib pack's advertisement, which stdlib.lumen places "in discovery" without a Core member.
  record(value, ["core", "scope", "packs"], ["core", "scope"]);
  record(value.core, Object.keys(capabilityRecords), ["show"]); // core.lumen.md#CoreCapabilities
  for (const [name, members] of Object.entries(capabilityRecords)) {
    const c = value.core[name];
    if (c === undefined) continue;
    const keys = Object.keys(members).map((k) => k.replace(/\?$/, ""));
    record(
      c,
      keys,
      Object.keys(members).filter((k) => !k.endsWith("?")),
    );
    for (const [k, kind] of Object.entries(members)) {
      const v = c[k.replace(/\?$/, "")];
      if (v === undefined) continue;
      if (kind === "bool") boolean(v);
      if (kind === "bound") {
        integer(v);
        requireThat(v > 0, "Capability bound must be positive");
      }
      if (kind === "conditions")
        requireThat(
          Array.isArray(v) &&
            new Set(v).size === v.length &&
            v.every((k) => conditionKinds.includes(k)),
          "Invalid enumerate condition advertisement",
        );
      // core.lumen.md#EnumerateCaps `matchModes`: the `matches` modes the scope honours.
      if (kind === "matchModes")
        requireThat(
          Array.isArray(v) &&
            new Set(v).size === v.length &&
            v.every((m) => ["substring", "glob", "regex"].includes(m)),
          "Invalid enumerate matchModes advertisement",
        );
      // core.lumen.md#EnumerateCaps `filterFields`/`sortFields`: distinct non-empty FieldPath arrays.
      if (kind === "fieldPaths")
        requireThat(
          Array.isArray(v) &&
            v.every(
              (f) => Array.isArray(f) && f.length > 0 && f.every((seg) => typeof seg === "string"),
            ) &&
            new Set(v.map((f) => JSON.stringify(f))).size === v.length,
          `Invalid enumerate ${k.replace(/\?$/, "")} advertisement`,
        );
    }
  }
  // core.lumen.md#DeleteCaps: `cascade` requires `referentialIntegrity`.
  if (value.core.delete?.cascade === true)
    requireThat(
      value.core.delete.referentialIntegrity === true,
      "Delete cascade requires referentialIntegrity",
    );
  // core.lumen.md#ScopeCapabilities: `idModel` is stated outright; `aliases`, `bodyFormSpill` and
  // `maxRequestContext` are optional.
  record(
    value.scope,
    ["storageClasses", "revisionModel", "idModel", "aliases", "bodyFormSpill", "maxRequestContext"],
    ["storageClasses", "revisionModel", "idModel"],
  );
  if (value.scope.bodyFormSpill !== undefined) boolean(value.scope.bodyFormSpill);
  // core.lumen.md#ScopeCapabilities `maxRequestContext`: never below the 4096-byte floor (D.5).
  if (value.scope.maxRequestContext !== undefined) {
    integer(value.scope.maxRequestContext);
    requireThat(
      value.scope.maxRequestContext >= 4096,
      "maxRequestContext is below the 4096-byte floor",
    );
  }
  // ScopeCapabilities.aliases (AliasCaps) — presence signals the scope-root alias overlay.
  if (value.scope.aliases !== undefined)
    requireThat(object(value.scope.aliases), "AliasCaps must be a record when advertised");
  requireThat(
    ["versioned", "unversioned"].includes(value.scope.revisionModel),
    "Invalid scope revision model",
  );
  requireThat(["permanent", "reusable"].includes(value.scope.idModel), "Invalid scope id model");
  // core.lumen ScopeCapabilities#1: versioned+reusable is forbidden (versioned ⇒ permanent).
  requireThat(
    !(value.scope.revisionModel === "versioned" && value.scope.idModel === "reusable"),
    "versioned+reusable is a forbidden scope-trait combination",
  );
  // core.lumen.md#CoreCapabilities: `revisions` is offered only by a versioned scope.
  if (value.core.revisions !== undefined)
    requireThat(
      value.scope.revisionModel === "versioned",
      "Revisions are offered only by a versioned scope",
    );
  // core.lumen.md#IdModel: a reusable scope offering `delete` advertises `precondition` on delete.
  if (value.scope.idModel === "reusable" && value.core.delete !== undefined)
    requireThat(
      value.core.delete.precondition === true,
      "A reusable scope offering delete must advertise its precondition guard",
    );
  requireThat(
    Array.isArray(value.scope.storageClasses),
    "Scope persistence classes must be an array",
  );
  const kinds = value.scope.storageClasses;
  requireThat(
    kinds.every((k) => ["durable", "ephemeral"].includes(k)),
    "A persistence class is durable or ephemeral; intrinsic is universal and not advertised",
  );
  requireThat(new Set(kinds).size === kinds.length, "Duplicate persistence class");
  if (value.packs !== undefined) requireThat(object(value.packs), "Packs must be a record");
  return value;
}
// core.lumen.md#Page. A window of a FINITE sequence (`enumerate`, `revisions`, the `pull` of a channel
// they open) ends where it carries no `cursor`; an infinite one always carries one, with `head: true`
// once caught up. `channel` appears only on a first answer (`opening`), naming the channel by its
// `ref<Channel>`, which is a resource id (core.lumen.md#ref).
export function page(value, { finite = false, opening = false } = {}) {
  record(value, ["items", "cursor", "channel", "head"], ["items"]);
  requireThat(Array.isArray(value.items), "Page items must be an array");
  if (value.head !== undefined) boolean(value.head);
  if (value.cursor !== undefined && value.cursor !== null) string(value.cursor);
  if (value.channel !== undefined) {
    requireThat(opening, "Only a first answer names a channel");
    reference(value.channel);
  }
  if (finite)
    requireThat(
      value.cursor !== null,
      "The end of a finite sequence is an absent cursor, not null",
    );
  else
    requireThat(
      value.head === true || typeof value.cursor === "string",
      "Nonterminal Page needs a continuation cursor",
    );
}
export function problem(value, status) {
  record(
    value,
    ["type", "title", "status", "code", "retry", "detail", "instance"],
    ["type", "title", "status", "code", "retry"],
  );
  uri(value.type);
  string(value.title);
  integer(value.status);
  requireThat(value.status === status, "Problem status differs from HTTP status");
  string(value.code);
  requireThat(
    ["never", "after-state-change", "after-delay"].includes(value.retry),
    "Invalid Problem retry disposition",
  );
  if (value.detail !== undefined) string(value.detail);
  if (value.instance !== undefined) uri(value.instance);
}
export function reply(value, status = 200) {
  record(
    value,
    ["outcome", "cause", "callId", "transaction", "metadata"],
    ["outcome", "cause", "callId"],
  );
  string(value.cause);
  string(value.callId);
  requireThat(
    object(value.outcome) && typeof value.outcome.kind === "string",
    "Outcome must be internally tagged",
  );
  // Outcome arms are open records; unknown non-domain fates must remain readable.
  if (value.outcome.kind === "success")
    requireThat(status === 200 && Object.hasOwn(value.outcome, "value"), "Invalid success outcome");
  if (value.outcome.kind === "failure")
    requireThat(
      status === 409 && Object.hasOwn(value.outcome, "error"),
      "Invalid domain failure outcome",
    );
  if (value.outcome.kind === "fault") problem(value.outcome.problem, status);
  if (value.transaction !== undefined) string(value.transaction);
  if (value.metadata !== undefined)
    requireThat(object(value.metadata), "Reply metadata must be a record");
}
// The fixed type paths the core authority gives a package's member kinds (core.lumen.md#Authority): no
// `core/` prefix, and a relationship type beneath `beadtype`.
export const memberTypes = ["beadtype", "beadtype/relationship-type", "operation", "channel"];
const memberIdentity = ["packageAuthority", "memberName", "about"];
// The annotations Core gives a declaration (#881): `about` is Markdown text, `metadata` an open
// Metadata object (core.lumen.md#Metadata).
function annotations(value, what) {
  if (value.about !== undefined)
    requireThat(typeof value.about === "string", `${what}'s about must be Markdown text`);
  if (value.metadata !== undefined)
    requireThat(object(value.metadata), `${what}'s metadata must be an object`);
}
export function descriptor(value) {
  // A package's assets may be arbitrary resources. Validate only declared descriptor bodies.
  const kind = memberTypes.includes(value.type)
      ? value.type
      : value.type.split("/").at(-1) === "package-def"
        ? "package-def"
        : undefined,
    body = value.body;
  if (kind === "package-def") {
    record(body, ["semVer", "elements"], ["semVer", "elements"]);
    string(body.semVer);
    requireThat(object(body.elements), "Package elements must be a map");
    for (const element of Object.values(body.elements)) {
      resource(element);
      descriptor(element);
    }
  }
  if (memberTypes.includes(kind)) {
    // PackageMember (core.lumen.md#PackageMember), the identity a BeadType, an Operation and a Channel
    // share: `memberName`, and `packageAuthority` where the member's authority is not the
    // document's own.
    requireThat(object(body), "A package member's body must be a record");
    requireThat(Object.hasOwn(body, "memberName"), "A package member must state its memberName");
    string(body.memberName);
    if (body.packageAuthority !== undefined) reference(body.packageAuthority);
    annotations(body, "A package member");
  }
  if (kind === "beadtype" || kind === "beadtype/relationship-type") {
    // BeadType (core.lumen.md#BeadType): the type's structure as a BeadSchema, its single parent as a
    // TypeRef, and the service-computed chain of its ancestors, present on read. A relationship
    // type's descriptor is the RelationshipType refinement (core.lumen.md#RelationshipType), which adds the endpoints and
    // the graph and referential-integrity modifiers.
    const relationship = [
      "source",
      "target",
      "referentialIntegrity",
      "unique",
      "acyclic",
      "symmetric",
      "reflexive",
    ];
    record(
      body,
      [
        ...memberIdentity,
        "refines",
        "abstract",
        "bodySchema",
        "supertypes",
        ...(kind === "beadtype" ? [] : relationship),
      ],
      ["memberName", "bodySchema", "supertypes"],
    );
    if (body.refines !== undefined) typeRef(body.refines);
    if (body.abstract !== undefined) boolean(body.abstract);
    beadSchema(body.bodySchema);
    requireThat(Array.isArray(body.supertypes), "A type's supertypes must be an array");
    body.supertypes.forEach(typeRef);
    // core.lumen.md#BeadType: `supertypes` is the transitive `refines` chain, so a root type has none and a refining
    // type's chain holds its parent.
    requireThat(
      body.refines === undefined
        ? body.supertypes.length === 0
        : body.supertypes.some((t) => t.type === body.refines.type),
      "A type's supertypes disagree with what it refines",
    );
    if (kind !== "beadtype") {
      for (const k of ["source", "target"]) if (body[k] !== undefined) typeRef(body[k]);
      if (body.referentialIntegrity !== undefined)
        requireThat(
          ["cascade", "dangle"].includes(body.referentialIntegrity),
          "Invalid referential-integrity disposition",
        );
      for (const k of ["unique", "acyclic", "symmetric", "reflexive"])
        if (body[k] !== undefined) boolean(body[k]);
    }
  }
  if (kind === "operation") {
    // Operation (core.lumen.md#Operation). Main dropped its `implementation` carrier (core.lumen.md#call).
    record(
      body,
      [...memberIdentity, "signature", "pure", "safe", "idempotent", "atomic"],
      ["memberName", "signature"],
    );
    for (const k of ["pure", "safe", "idempotent", "atomic"])
      if (body[k] !== undefined) boolean(body[k]);
    requireThat(!(body.pure === true && body.safe === false), "Contradictory pure/safe guarantees");
    record(body.signature, ["parameters", "success", "failure", "returns", "creates"]);
    if (body.signature.returns !== undefined) {
      record(body.signature.returns, ["about", "metadata"]);
      annotations(body.signature.returns, "The return clause");
    }
    for (const key of ["success", "failure"])
      if (body.signature[key] !== undefined) beadSchema(body.signature[key]);
    if (body.signature.creates !== undefined) boolean(body.signature.creates);
    if (body.signature.parameters !== undefined) {
      requireThat(Array.isArray(body.signature.parameters), "Parameters must be declarations");
      for (const p of body.signature.parameters) {
        record(p, ["name", "type", "required", "about", "metadata"], ["name", "type"]);
        string(p.name);
        annotations(p, "A parameter");
        if (p.required !== undefined) boolean(p.required);
        beadSchema(p.type);
      }
      requireThat(
        new Set(body.signature.parameters.map((p) => p.name)).size ===
          body.signature.parameters.length,
        "Duplicate parameter declaration",
      );
    }
  }
  if (kind === "channel") {
    // Channel (core.lumen.md#Channel).
    record(
      body,
      [...memberIdentity, "pushSchema", "pullSchema", "direction", "retention", "cardinality"],
      ["memberName", "direction", "retention", "cardinality"],
    );
    requireThat(["source", "sink", "duplex"].includes(body.direction), "Invalid channel direction");
    requireThat(["single", "broadcast"].includes(body.cardinality), "Invalid channel cardinality");
    const push = body.pushSchema != null,
      pull = body.pullSchema != null;
    if (push) beadSchema(body.pushSchema);
    if (pull) beadSchema(body.pullSchema);
    requireThat(
      body.direction === "source"
        ? pull && !push
        : body.direction === "sink"
          ? push && !pull
          : push && pull,
      "Channel schemas disagree with its direction",
    );
    const retention = (r) => {
      requireThat(object(r), "Retention must be tagged");
      if (r.kind === "forever") record(r, ["kind"], ["kind"]);
      else if (r.kind === "window") {
        record(r, ["kind", "by", "amount"], ["kind", "by", "amount"]);
        requireThat(["time", "count", "size"].includes(r.by), "Invalid retention unit");
        integer(r.amount);
      } else if (r.kind === "compacted") {
        record(r, ["kind", "window"], ["kind"]);
        if (r.window !== undefined) retention(r.window);
      } else requireThat(false, "Invalid retention arm");
    };
    retention(body.retention);
  }
}
export function serviceDescriptor(value, { linkHeader } = {}) {
  // The GET / discovery signpost (core.lumen ServiceDescriptor / ServiceLinks): a thin
  // envelope naming the protocol and linking to the floor paths, never the resource set.
  record(
    value,
    ["version", "revision", "supportedVersions", "scope", "base", "links"],
    ["version", "links"],
  );
  string(value.version);
  requireThat(/^\d+\.\d+\.\d+/.test(value.version), "ServiceDescriptor version is not a SemVer");
  // Every BDP version the service can speak, `version` among them (core.lumen.md#ServiceDescriptor,
  // core.lumen.md#SupportedVersion).
  if (value.supportedVersions !== undefined) {
    requireThat(
      Array.isArray(value.supportedVersions),
      "ServiceDescriptor.supportedVersions must be an array",
    );
    for (const entry of value.supportedVersions) {
      record(entry, ["version", "spec"], ["version", "spec"]);
      string(entry.version);
      requireThat(/^\d+\.\d+\.\d+/.test(entry.version), "A SupportedVersion is not a SemVer");
      requireThat(
        typeof entry.spec === "string" && /^https?:$/.test(URL.parse(entry.spec)?.protocol ?? ""),
        "A SupportedVersion spec is not an absolute http(s) URL",
      );
    }
    requireThat(
      value.supportedVersions.some((e) => e.version === value.version),
      "ServiceDescriptor.supportedVersions does not include its version",
    );
    requireThat(
      new Set(value.supportedVersions.map((e) => e.version)).size ===
        value.supportedVersions.length,
      "ServiceDescriptor.supportedVersions lists a version twice",
    );
  }
  if (value.revision !== undefined) string(value.revision);
  if (value.base !== undefined) uri(value.base);
  requireThat(object(value.links), "ServiceDescriptor must carry a ServiceLinks set");
  record(value.links, ["serviceDesc", "serviceMeta", "serviceDoc", "changes"], []);
  for (const k of ["serviceDesc", "serviceMeta", "serviceDoc", "changes"])
    if (value.links[k] !== undefined) uri(value.links[k]);
  // When advertised, the RFC 8631 floor relations resolve to their fixed well-known paths.
  if (value.links.serviceMeta !== undefined)
    requireThat(
      new URL(value.links.serviceMeta).pathname.endsWith("/sys/capabilities"),
      "service-meta must point at /sys/capabilities",
    );
  if (value.links.serviceDesc !== undefined)
    requireThat(
      new URL(value.links.serviceDesc).pathname.endsWith("/bdp/openapi"),
      "service-desc must point at /bdp/openapi",
    );
  // The Link header (RFC 8288) is an OPTIONAL mirror of links; the body stays authoritative.
  if (linkHeader !== undefined)
    requireThat(typeof linkHeader === "string", "Link header must be a string when present");
  return value;
}
export function changeEvent(value, revisionModel) {
  requireThat(
    object(value) && typeof value.kind === "string",
    "ChangeEvent must be internally tagged",
  );
  const common = [
    "kind",
    "ordinal",
    "at",
    "transaction",
    "cause",
    "causedBy",
    "callId",
    "calledBy",
  ];
  integer(value.ordinal);
  requireThat(value.ordinal >= 0, "Negative event ordinal");
  timestamp(value.at);
  string(value.transaction);
  for (const k of ["cause", "causedBy", "callId", "calledBy"])
    if (value[k] !== undefined) string(value[k]);
  if (["created", "updated", "deleted"].includes(value.kind)) {
    record(
      value,
      [
        ...common,
        "subject",
        "subjectType",
        "subjectAuthority",
        "representation",
        "content",
        "provenance",
      ],
      [...["kind", "ordinal", "at", "transaction"], "subject"],
    );
    reference(value.subject);
    if (revisionModel === "versioned") string(value.subject.rev);
    if (value.kind === "created") resource(value.representation, { revisionModel });
    if (value.kind === "updated") {
      requireThat(object(value.content), "Missing update encoding");
      if (value.content.kind === "full") resource(value.content.representation, { revisionModel });
      else if (value.content.kind === "patch") {
        requireThat(Array.isArray(value.content.patch), "Patch encoding lacks a patch");
        provenance(value.content.provenance);
      } else requireThat(false, "Unrecognized update encoding");
    }
    if (value.kind === "deleted") provenance(value.provenance);
  } else if (value.kind === "call-enter") {
    record(value, [...common, "operation"], ["kind", "ordinal", "at", "transaction", "operation"]);
    reference(value.operation);
  } else if (value.kind === "call-leave") {
    record(value, [...common, "outcome"], ["kind", "ordinal", "at", "transaction", "outcome"]);
    requireThat(
      object(value.outcome) && typeof value.outcome.kind === "string",
      "Invalid call-leave outcome",
    );
  } else requireThat(false, "Unknown closed ChangeEvent arm");
}
