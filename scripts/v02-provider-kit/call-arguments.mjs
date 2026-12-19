import { randomUUID } from "node:crypto";
import { stringifyJson } from "./transport.mjs";

// Core #call-named-arguments. The envelope must be rejected before binding to
// any signature, even one with no parameters. Keep duplicates on the wire.
export function* malformedCalls(args) {
  for (const [what, value] of [
    ["missing arguments", undefined],
    ["null arguments", null],
    ["scalar arguments", false],
    ["empty array arguments", []],
    ["legacy arguments", Object.entries(args).map(([name, value]) => ({ name, value }))],
  ]) {
    yield [what, { arguments: value, idempotencyKey: randomUUID() }];
  }
  const name = Object.keys(args).find((key) => /^[a-zA-Z]/.test(key)) ?? "arg";
  const key = JSON.stringify(name);
  const escaped = key.replace(/^"([a-zA-Z])/, (_, c) => `"\\u00${c.charCodeAt(0).toString(16)}`);
  const value = stringifyJson(args[name] ?? null);
  const members = stringifyJson({ ...args, [name]: args[name] ?? null }).slice(1);
  for (const duplicate of [key, escaped]) {
    yield [
      duplicate === key ? "duplicate argument" : "escaped duplicate argument",
      `{"arguments":{${duplicate}:${value},${members},"idempotencyKey":"${randomUUID()}"}`,
    ];
  }
}
