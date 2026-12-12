// Independent reference semantics for the spec's Filter / QueryExpr wire AST.
import { isDeepStrictEqual } from "node:util";
import { requireThat, record, reference, string, typeRef } from "./contract.mjs";
import { stringifyJson } from "./transport.mjs";
export const canonical = (value) =>
  Array.isArray(value)
    ? `[${value.map(canonical).join(",")}]`
    : value !== null && typeof value === "object"
      ? "{" +
        Object.keys(value)
          .sort()
          .map((k) => `${JSON.stringify(k)}:${canonical(value[k])}`)
          .join(",") +
        "}"
      : stringifyJson(value);
export function identity(ref, scope) {
  reference(ref);
  return ref.scope === "uri" ? ref.id : new URL(ref.id, ref.scope ?? scope).href;
}
export function field(value, path) {
  let found = value;
  for (const p of path) {
    if (found === null || typeof found !== "object" || !Object.hasOwn(found, p))
      return { present: false };
    found = found[p];
  }
  return { present: true, value: found };
}
function lexical(a, b) {
  const left = [...a],
    right = [...b];
  for (let i = 0; i < Math.max(left.length, right.length); i++) {
    if (left[i] === right[i]) continue;
    if (left[i] === undefined) return -1;
    if (right[i] === undefined) return 1;
    return left[i].codePointAt(0) - right[i].codePointAt(0);
  }
  return 0;
}
// `sort` uses one total order over JSON scalars (core.lumen.md#listCondition, the ruling on #610):
// null < false < true < number < string, numbers numerically and strings by code point. A
// structured value has no place in it. Returns undefined for one. An ordering operator uses the
// same order within one JSON type only (the ruling on #766): see `sameJsonType`.
const rank = (v) =>
  v === null
    ? 0
    : v === false
      ? 1
      : v === true
        ? 2
        : typeof v === "number"
          ? 3
          : typeof v === "string"
            ? 4
            : undefined;
const jsonType = (v) => (v === null ? "null" : typeof v);
// `lt`/`le`/`gt`/`ge` match only a value of the operand's JSON type (core.lumen.md#listCondition,
// the ruling on #766); any other type is a no-match.
export const sameJsonType = (a, b) => jsonType(a) === jsonType(b);
export function scalarOrder(a, b) {
  const left = rank(a),
    right = rank(b);
  if (left === undefined || right === undefined) return undefined;
  if (left !== right) return left - right;
  if (left === 3) return a < b ? -1 : a > b ? 1 : 0;
  return left === 4 ? lexical(a, b) : 0;
}
// isType (core.lumen.md#listCondition) tests a resource's type against a TypeRef: `exact` is equality,
// and `is-a`, the default, is membership in the type's own `supertypes` or the type itself,
// "NOT a type-path prefix scan". The chain is read from the BeadType that declares the resource's
// type (core.lumen.md#BeadType), found among `resources` by its `memberName`; a type nothing declares has no
// ancestors here, so only its own TypeRef is-a it. A TypeRef that names no authority is relative
// (core.lumen.md#TypeRef) and is compared by type path; one that names an authority also needs that authority.
const sameAuthority = (wanted, actual) =>
  wanted === undefined ||
  (actual !== undefined &&
    actual.id === wanted.id &&
    (actual.scope ?? null) === (wanted.scope ?? null));
const names = (ref, authority, type) =>
  ref.type === type && sameAuthority(ref.authority, authority);
export function supertypesOf(r, resources = []) {
  const declared = resources.filter(
    (d) =>
      (d.type === "beadtype" || d.type.startsWith("beadtype/")) && d.body?.memberName === r.type,
  );
  const own = declared.filter(
    (d) => r.authority !== undefined && sameAuthority(d.body.packageAuthority, r.authority),
  );
  const declaration = (own.length ? own : declared)[0];
  return Array.isArray(declaration?.body.supertypes) ? declaration.body.supertypes : [];
}
export function condition(c, r, resources) {
  // `not` matches exactly when its one inner condition does not (core.lumen.md#listCondition), so
  // over a condition on an absent member it matches.
  if (c.kind === "not") return !condition(c.condition, r, resources);
  if (c.kind === "is-type")
    return (
      names(c.type, r.authority, r.type) ||
      (c.match !== "exact" &&
        supertypesOf(r, resources).some((t) => names(c.type, t.authority, t.type)))
    );
  const f = field(r, c.field);
  if (c.kind === "has") return f.present;
  if (c.kind === "missing") return !f.present;
  if (!f.present) return false;
  const value = f.value;
  if (c.kind === "compare") {
    if (c.op === "eq") return isDeepStrictEqual(value, c.value);
    if (c.op === "ne") return !isDeepStrictEqual(value, c.value);
    if (c.op === "in") return c.value.some((v) => isDeepStrictEqual(v, value));
    if (!sameJsonType(value, c.value)) return false;
    const order = scalarOrder(value, c.value);
    if (order === undefined) return false;
    return { lt: order < 0, le: order <= 0, gt: order > 0, ge: order >= 0 }[c.op];
  }
  if (c.kind === "contains")
    return Array.isArray(value) && value.some((v) => isDeepStrictEqual(v, c.value));
  if (c.kind === "contains-any")
    return Array.isArray(value) && value.some((v) => c.values.some((w) => isDeepStrictEqual(v, w)));
  if (c.kind === "excludes")
    return Array.isArray(value) && value.every((v) => !isDeepStrictEqual(v, c.value));
  if (c.kind === "matches") {
    if (typeof value !== "string") return false;
    if (c.using === "substring") return value.includes(c.pattern);
    if (c.using === "regex") return new RegExp(c.pattern, "u").test(value);
    // Independent dynamic-programming glob evaluator; no backtracking regex.
    const pattern = [...c.pattern],
      text = [...value];
    let previous = new Uint8Array(pattern.length + 1);
    previous[0] = 1;
    for (let j = 1; j <= pattern.length; j++)
      previous[j] = pattern[j - 1] === "*" ? previous[j - 1] : 0;
    for (const ch of text) {
      const next = new Uint8Array(pattern.length + 1);
      for (let j = 1; j <= pattern.length; j++)
        next[j] =
          pattern[j - 1] === "*"
            ? previous[j] || next[j - 1]
            : (pattern[j - 1] === "?" || pattern[j - 1] === ch) && previous[j - 1];
      previous = next;
    }
    return !!previous[pattern.length];
  }
  throw Error("Unknown reference condition");
}
export const filter = (where, r, resources) => where.every((c) => condition(c, r, resources));
export function query(expr, r, resources, scope) {
  switch (expr.kind) {
    case "all":
      return expr.of.every((e) => query(e, r, resources, scope));
    case "any":
      return expr.of.some((e) => query(e, r, resources, scope));
    case "not":
      return !query(expr.expr, r, resources, scope);
    case "cond":
      return condition(expr.condition, r, resources);
    case "via":
      return resources.some((edge) => {
        if (edge.type !== expr.edge || !edge.body?.source || !edge.body?.target) return false;
        const [from, to] =
          expr.direction === "in"
            ? [edge.body.target, edge.body.source]
            : [edge.body.source, edge.body.target];
        if (identity(from, scope) !== identity(r.id, scope)) return false;
        const neighbor = resources.find((v) => identity(v.id, scope) === identity(to, scope));
        return (
          neighbor !== undefined &&
          (expr.where === undefined || query(expr.where, neighbor, resources, scope))
        );
      });
  }
  throw Error("Unknown reference QueryExpr");
}
export function projected(resource, selector) {
  let result = structuredClone(resource);
  const parts = (pointer) =>
    pointer === ""
      ? []
      : pointer
          .slice(1)
          .split("/")
          .map((p) => p.replaceAll("~1", "/").replaceAll("~0", "~"));
  if (selector.include) {
    result = { id: structuredClone(resource.id), type: resource.type };
    for (const pointer of selector.include) {
      const path = parts(pointer);
      if (!path.length) {
        result = structuredClone(resource);
        continue;
      }
      const f = field(resource, path);
      if (!f.present) continue;
      let dest = result,
        original = resource;
      for (const key of path.slice(0, -1)) {
        original = original[key];
        if (!Object.hasOwn(dest, key))
          Object.defineProperty(dest, key, {
            value: Array.isArray(original) ? [] : {},
            writable: true,
            enumerable: true,
            configurable: true,
          });
        dest = dest[key];
      }
      Object.defineProperty(dest, path.at(-1), {
        value: structuredClone(f.value),
        writable: true,
        enumerable: true,
        configurable: true,
      });
    }
  }
  for (const pointer of selector.omit ?? []) {
    const path = parts(pointer);
    if (!path.length) {
      result = { id: structuredClone(resource.id), type: resource.type };
      continue;
    }
    if (["id", "type"].includes(path[0])) continue;
    let dest = result;
    for (const key of path.slice(0, -1)) dest = dest?.[key];
    if (dest && typeof dest === "object") delete dest[path.at(-1)];
  }
  return result;
}
export function validateCondition(value) {
  requireThat(
    value !== null && typeof value === "object" && !Array.isArray(value),
    "Condition must be a record",
  );
  const spec = {
    compare: ["field", "op", "value"],
    matches: ["field", "pattern", "using"],
    has: ["field"],
    missing: ["field"],
    contains: ["field", "value"],
    "contains-any": ["field", "values"],
    excludes: ["field", "value"],
    "is-type": ["type", "match"],
    not: ["condition"],
  };
  requireThat(Object.hasOwn(spec, value.kind), "Unknown condition");
  const keys = spec[value.kind];
  record(value, ["kind", ...keys], ["kind", ...keys.filter((k) => k !== "match")]);
  if (value.kind === "not") {
    validateCondition(value.condition);
    return;
  }
  if (value.kind === "is-type") {
    typeRef(value.type);
    requireThat(
      value.match === undefined || ["exact", "is-a"].includes(value.match),
      "Invalid type match",
    );
    return;
  }
  requireThat(
    Array.isArray(value.field) && value.field.every((v) => typeof v === "string"),
    "Invalid FieldPath",
  );
  if (value.kind === "compare") {
    requireThat(
      ["eq", "ne", "lt", "le", "gt", "ge", "in"].includes(value.op),
      "Invalid comparison",
    );
    if (value.op === "in") requireThat(Array.isArray(value.value), "in expects an array");
  }
  if (value.kind === "matches") {
    string(value.pattern);
    requireThat(["substring", "glob", "regex"].includes(value.using), "Invalid matching mode");
  }
  if (value.kind === "contains-any")
    requireThat(Array.isArray(value.values), "contains-any expects an array");
}
