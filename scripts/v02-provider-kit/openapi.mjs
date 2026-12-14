import { object, requireThat, Violation } from "./contract.mjs";

// RFC 8288 link-values can contain commas in both URI references and quoted parameters.
// A service-desc can also identify a different description language.
export function openApiLinks(header = "") {
  const links = [];
  for (const [, href, params] of header.matchAll(/<([^>]*)>((?:[^",]|"(?:[^"\\]|\\.)*")*)/g)) {
    const attributes = new Map();
    for (const [, name, quoted, token] of params.matchAll(
      /;\s*([^\s=;]+)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^;\s]+))/g,
    ))
      attributes.set(name.toLowerCase(), quoted ?? token);
    const type = attributes.get("type")?.split(";")[0].trim().toLowerCase();
    if (
      !attributes.has("anchor") &&
      attributes.get("rel")?.toLowerCase().split(/\s+/).includes("service-desc") &&
      (!type ||
        [
          "application/openapi+json",
          "application/vnd.oai.openapi+json",
          "application/json",
        ].includes(type))
    )
      links.push(href);
  }
  return links;
}

// A scope may publish concrete member paths or share the Core path templates.
// Resolve local references only. Never fetch a provider-selected schema URL.
export async function reflectionContract(doc) {
  requireThat(
    object(doc) && /^3\.\d+\.\d+$/.test(doc.openapi) && object(doc.paths),
    "Expected an OpenAPI 3 description with paths",
  );
  const { default: Ajv } = await import("ajv/dist/2020.js");
  const ajv = new Ajv({ strict: false, validateFormats: false, ownProperties: true });
  const validators = new Map();
  function resolve(value) {
    const seen = new Set();
    while (value?.$ref) {
      const ref = value.$ref;
      requireThat(
        typeof ref === "string" && ref.startsWith("#/") && !seen.has(ref),
        "Invalid OpenAPI reference",
      );
      seen.add(ref);
      value = ref
        .slice(2)
        .split("/")
        .reduce((node, key) => {
          const name = key.replaceAll("~1", "/").replaceAll("~0", "~");
          return node && Object.hasOwn(node, name) ? node[name] : undefined;
        }, doc);
    }
    return value;
  }
  function binding(path, method) {
    const entry =
      doc.paths[path] ??
      Object.entries(doc.paths).find(
        ([template]) =>
          template.replace(/\{[^}]+\}/g, "{}") === (method === "get" ? "/{}" : "/{}/-/call"),
      )?.[1];
    const operation = resolve(entry)?.[method];
    requireThat(object(operation), `Missing OpenAPI ${method} ${path}`);
    return operation;
  }
  function check(message, sample, label) {
    const schema = resolve(message)?.content?.["application/json"]?.schema;
    requireThat(
      object(schema) && Object.keys(schema).length > 0,
      `Missing JSON schema for ${label}`,
    );
    if (!validators.has(schema)) {
      try {
        validators.set(schema, ajv.compile({ components: doc.components, allOf: [schema] }));
      } catch {
        throw new Violation(`Unusable OpenAPI schema for ${label}`);
      }
    }
    const validate = validators.get(schema);
    requireThat(validate(sample), `OpenAPI rejects reflected ${label}`);
    requireThat(!validate({}), `OpenAPI admits an empty ${label}`);
  }
  const success = (op) => op.responses?.["200"] ?? op.responses?.["2XX"] ?? op.responses?.default;
  function show(rep) {
    const path = `/${rep.id.id.split("/").map(encodeURIComponent).join("/")}`;
    check(success(binding(path, "get")), rep, path);
    return path;
  }
  return {
    show,
    inventory(page) {
      const op = resolve(doc.paths["/-/enumerate"])?.get;
      requireThat(object(op), "Missing OpenAPI GET /-/enumerate");
      check(success(op), page, "enumeration page");
    },
    call(path, request, reply, streamed) {
      const op = binding(path, "post");
      check(op.requestBody, request, `${path} Request`);
      if (streamed) {
        requireThat(
          object(resolve(success(op))?.content?.["application/jsonl"]),
          `Missing JSON Lines response for ${path}`,
        );
      } else check(success(op), reply, `${path} Reply`);
    },
    member(rep) {
      const path = show(rep);
      if (rep.type !== "operation") return;
      const call = binding(`${path}/-/call`, "post");
      // A signature with no required parameters admits an empty arguments vector.
      // Never invoke an installed operation solely to check its description.
      if (!(rep.body.signature?.parameters ?? []).some((p) => p.required !== false))
        check(
          call.requestBody,
          { arguments: [], idempotencyKey: "contract-check" },
          `${path} Request`,
        );
      else
        requireThat(
          resolve(call.requestBody)?.content?.["application/json"]?.schema,
          `Missing Request schema for ${path}`,
        );
      requireThat(
        resolve(success(call))?.content?.["application/json"]?.schema,
        `Missing Reply schema for ${path}`,
      );
    },
  };
}
