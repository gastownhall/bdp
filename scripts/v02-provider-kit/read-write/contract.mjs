// Wire-shape checks for the read/write profile, each written from specs/generated/core.lumen (line
// numbers are that file's as it is in this tree). A Lumen record lowers to a CLOSED JSON object
// (`additionalProperties: false`, Appendix C), unless it is declared open (`...: any`). These are
// the profile's own rather than ../contract.mjs's: that module checks a read-only scope's shapes,
// and a read/write scope's capabilities, ConditionKinds and write results differ. No provider code
// is imported, and no reason repeats a provider value.
import { requireThat } from "./errors.mjs";

export const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);

export function closedRecord(value, allowed, required, what) {
  requireThat(isObject(value), `${what} must be a JSON object`);
  for (const key of Object.keys(value))
    requireThat(allowed.includes(key), `${what} carries an undeclared member`);
  for (const key of required)
    requireThat(Object.hasOwn(value, key), `${what} lacks required member \`${key}\``);
}

export function booleans(value, keys, what) {
  for (const key of keys) {
    if (Object.hasOwn(value, key))
      requireThat(typeof value[key] === "boolean", `${what}.${key} must be a boolean`);
  }
}

// core.lumen ProblemCode (core.lumen:992): the closed Core register.
export const problemCodes = [
  "malformed-request",
  "invalid-parameter",
  "unauthenticated",
  "forbidden",
  "resource-not-found",
  "resource-erased",
  "revision-mismatch",
  "precondition-failed",
  "identity-taken",
  "referential-integrity",
  "validation-failed",
  "cursor-expired",
  "request-too-large",
  "limit-exceeded",
  "rate-limited",
  "capability-not-supported",
  "not-enumerable",
  "channel-not-pushable",
];

// Problem (core.lumen:994-1016): RFC 9457 plus `code` and `retry`; open; the HTTP status
// line governs and `status` must equal it (core.lumen:998); `type` is
// `tag:bdp.dev,2026:problem/<code>` (core.lumen:996). A 415 has no registered code
// (D.8 core.lumen:2274, D.9), so its code is checked only for presence.
export function problem(value, httpStatus, { registered = true } = {}) {
  requireThat(isObject(value), "A Problem must be a JSON object");
  for (const key of ["type", "title", "status", "code", "retry"]) {
    requireThat(Object.hasOwn(value, key), `Problem lacks required member \`${key}\``);
  }
  requireThat(typeof value.title === "string", "Problem.title must be a string");
  requireThat(
    value.status === httpStatus,
    `Problem.status differs from the HTTP status ${httpStatus}`,
  );
  requireThat(
    ["never", "after-state-change", "after-delay"].includes(value.retry),
    "Problem.retry is outside its enumeration",
  );
  requireThat(
    typeof value.code === "string" && value.code.length > 0,
    "Problem.code must be a string",
  );
  if (httpStatus !== 415 && registered) {
    requireThat(problemCodes.includes(value.code), "Problem.code is not a Core ProblemCode");
  }
  requireThat(
    value.type === `tag:bdp.dev,2026:problem/${value.code}`,
    "Problem.type is not the stable URI for its code",
  );
}

// ResourceId (core.lumen:144-153) / ResourceRef (core.lumen:163-165). Writes on a versioned scope
// return a pinned ref: `rev` present (core.lumen:1807).
export function ref(value, { pinned = false, what = "ResourceRef" } = {}) {
  closedRecord(value, ["scope", "id", "rev"], ["id"], what);
  requireThat(
    typeof value.id === "string" && value.id.length > 0,
    `${what}.id must be a non-empty string`,
  );
  if (pinned)
    requireThat(
      typeof value.rev === "string" && value.rev.length > 0,
      `${what} must be pinned (rev present) on a versioned scope`,
    );
}

// rep<T> (core.lumen:215-239): the closed envelope.
const envelope = [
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
export function resource(value, { what = "Resource", versioned = true } = {}) {
  closedRecord(value, envelope, ["id", "type", "body"], what);
  ref(value.id, { pinned: versioned, what: `${what}.id` });
  requireThat(typeof value.type === "string", `${what}.type must be a string`);
  if (value.retired === true)
    requireThat(value.body === null, `${what} is a tombstone whose body is not null`);
  else requireThat(value.body !== null, `${what} is live with a null body`);
  if (value.provenance !== undefined) provenance(value.provenance, `${what}.provenance`);
}

// ProjectedResource (core.lumen:245-268, RC3.1): the read envelope a selector may project. `id` and `type` are never dropped;
// every other member, `body` included, may be absent. Closed like rep.
export function projectedResource(value, { what = "ProjectedResource", versioned = true } = {}) {
  closedRecord(value, envelope, ["id", "type"], what);
  ref(value.id, { pinned: versioned, what: `${what}.id` });
  requireThat(typeof value.type === "string", `${what}.type must be a string`);
  if (value.provenance !== undefined) provenance(value.provenance, `${what}.provenance`);
}

// AbsoluteHttpUrl (core.lumen:402-405, RC3.1): an absolute, dereferenceable http(s) URL.
export function absoluteHttpUrl(value, what) {
  let url;
  try {
    url = new URL(value);
  } catch {
    url = undefined;
  }
  requireThat(
    typeof value === "string" && url !== undefined && ["http:", "https:"].includes(url.protocol),
    `${what} must be an absolute http(s) URL (AbsoluteHttpUrl)`,
  );
}

// ConditionKind (core.lumen:1838-1842, RC3.1): each value IS the wire `kind`, the kebab-cased listCondition arm.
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

// CallerProvenance (core.lumen:351-361) and CallerPrincipal (core.lumen:363-371), RC3.1: the closed caller's part of provenance.
export const serviceOnlyProvenance = ["inception", "committedAt", "previousRevision"];
export const serviceOnlyPrincipal = ["basis", "authority"];

const timestamp = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$/;
export const isTimestamp = (v) =>
  typeof v === "string" && timestamp.test(v) && !Number.isNaN(Date.parse(v));

// Provenance (core.lumen:304-320), Principal (core.lumen:322-336).
export function provenance(value, what = "provenance") {
  closedRecord(
    value,
    ["principals", "inception", "committedAt", "previousRevision", "message", "metadata"],
    ["principals", "inception", "committedAt"],
    what,
  );
  requireThat(Array.isArray(value.principals), `${what}.principals must be an array`);
  for (const p of value.principals) {
    closedRecord(
      p,
      ["id", "displayName", "roles", "basis", "authority"],
      ["id", "basis"],
      `${what} principal`,
    );
    requireThat(
      typeof p.id === "string" && /^[A-Za-z][A-Za-z0-9+.-]*:/.test(p.id),
      `${what} principal id must be an absolute URI`,
    );
    requireThat(typeof p.basis === "string", `${what} principal basis must be a string`);
  }
  requireThat(
    ["create", "import", "revive", "unknown"].includes(value.inception),
    `${what}.inception is outside its enumeration`,
  );
  requireThat(
    isTimestamp(value.committedAt),
    `${what}.committedAt must be an RFC 3339 timestamp with uppercase T and Z`,
  );
}

// Page<T> / ResourcePage (core.lumen.md#Page, core.lumen.md#ResourcePage). `enumerator` and `cut`
// appear only on a first answer (`opening`) of `enumerate` or an operation; `enumerator` names it by
// its `ref<Enumerator>`, a resource id (core.lumen.md#ref).
export function page(value, what = "Page", { opening = false } = {}) {
  closedRecord(value, ["items", "cursor", "enumerator", "head", "cut"], ["items"], what);
  requireThat(Array.isArray(value.items), `${what}.items must be an array`);
  if (value.cursor !== undefined)
    requireThat(typeof value.cursor === "string", `${what}.cursor must be a string`);
  if (value.head !== undefined)
    requireThat(typeof value.head === "boolean", `${what}.head must be a boolean`);
  if (value.enumerator !== undefined) {
    requireThat(opening, `${what} names an enumerator, which only a first answer does`);
    ref(value.enumerator, { what: `${what}.enumerator` });
  }
  if (value.cut !== undefined) {
    requireThat(opening, `${what} carries a cut, which only a first answer does`);
    requireThat(typeof value.cut === "string", `${what}.cut must be a string`);
  }
}

// DeleteResult (core.lumen:128-137).
export function deleteResult(value, { dryRun }) {
  closedRecord(value, ["rev", "cascaded", "dryRun"], ["cascaded", "dryRun"], "DeleteResult");
  requireThat(Array.isArray(value.cascaded), "DeleteResult.cascaded must be an array");
  for (const r of value.cascaded) ref(r, { what: "DeleteResult.cascaded[]" });
  requireThat(value.dryRun === dryRun, `DeleteResult.dryRun must echo the request (${dryRun})`);
  if (dryRun) requireThat(value.rev === undefined, "A dryRun DeleteResult must not carry a rev");
  else
    requireThat(
      typeof value.rev === "string" && value.rev.length > 0,
      "A DeleteResult must carry the tombstone rev",
    );
}

// ChangeEvent (core.lumen:1430-1523): the resource arms carry `kind` = the arm name
// lowercased (core.lumen:1443-1445).
export function changeEvent(value) {
  requireThat(isObject(value), "A ChangeEvent must be a JSON object");
  requireThat(
    ["created", "updated", "deleted", "call-enter", "call-leave"].includes(value.kind),
    "ChangeEvent.kind is not an arm",
  );
  requireThat(Number.isInteger(value.ordinal), "ChangeEvent.ordinal must be an integer");
  requireThat(isTimestamp(value.at), "ChangeEvent.at must be a Timestamp");
  requireThat(
    typeof value.transaction === "string" && value.transaction.length > 0,
    "ChangeEvent.transaction is always present",
  );
  if (["created", "updated", "deleted"].includes(value.kind)) {
    ref(value.subject, { pinned: true, what: "ChangeEvent.subject" });
    if (value.kind === "created")
      resource(value.representation, { what: "Created.representation" });
    if (value.kind === "updated") {
      requireThat(
        isObject(value.content) && ["full", "patch"].includes(value.content.kind),
        "Updated.content must be the full or patch arm",
      );
      if (value.content.kind === "full")
        resource(value.content.representation, { what: "Updated.content.representation" });
      else provenance(value.content.provenance, "Updated.content.provenance");
    }
    if (value.kind === "deleted") provenance(value.provenance, "Deleted.provenance");
  }
}
