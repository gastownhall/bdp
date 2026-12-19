// Runs the provider kit against the Rust reference server, so the kit and a real server check each
// other on every change.
//
// The server does not pass everything yet, so this is a ratchet: conformance/kit-baseline.json lists
// the obligations that pass. The run fails if one of them stops passing, and also if a new one
// starts, so the gain is recorded. `--update` rewrites the list.
//
//   cargo build -p bdp-ref   (in conformance/)
//   node scripts/kit-against-subject.mjs [--update]
import { execFile, spawn } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const path = (relative) => fileURLToPath(new URL(`../${relative}`, import.meta.url));
const server = path("conformance/target/debug/bdp-ref");
const kit = path("scripts/current-provider-kit.mjs");
const baselineFile = path("conformance/kit-baseline.json");
const profiles = {
  "read-only": ["--allow-refusal-probes"],
  // The reference installs reflect. The default test fixture calls search instead.
  "read-write": ["--allow-writes", "--subject", path("conformance/kit-subject.json")],
};

// A fresh server for each profile: the read-write run changes what it serves. Port 0 lets the server
// pick, and it prints the address it bound.
async function serve() {
  const child = spawn(server, [], {
    env: { ...process.env, BDP_REF_ADDR: "127.0.0.1:0" },
    stdio: ["ignore", "pipe", "pipe"],
  });
  let output = "";
  const url = await new Promise((resolve, reject) => {
    const read = (chunk) => {
      output += chunk;
      const found = /http:\/\/127\.0\.0\.1:\d+(?=\s)/.exec(output);
      if (found) resolve(`${found[0]}/`);
    };
    child.stdout.on("data", read);
    child.stderr.on("data", read);
    child.once("error", reject);
    child.once("exit", () => reject(new Error(`bdp-ref exited: ${output}`)));
  });
  return { url, stop: () => child.kill() };
}

async function passing(profile, flags) {
  const { url, stop } = await serve();
  try {
    const stdout = await new Promise((resolve, reject) =>
      execFile(
        process.execPath,
        [kit, "--spec", "v0.2", "--profile", profile, "--scope", url, ...flags],
        { maxBuffer: 64 * 1024 * 1024 },
        // The kit exits non-zero while anything fails; its report is what is read.
        (error, out) => (out ? resolve(out) : reject(error)),
      ),
    );
    const { obligations } = JSON.parse(stdout);
    const errors = obligations.filter((o) => o.state === "harness-error");
    if (errors.length)
      throw new Error(`${profile} checker failed on ${errors.map((o) => o.id).join(", ")}`);
    return obligations
      .filter((o) => o.state === "pass")
      .map((o) => o.id)
      .sort();
  } finally {
    stop();
  }
}

const actual = {};
for (const [profile, flags] of Object.entries(profiles))
  actual[profile] = await passing(profile, flags);

if (process.argv.includes("--update")) {
  writeFileSync(baselineFile, `${JSON.stringify(actual, null, 2)}\n`);
} else {
  const expected = JSON.parse(readFileSync(baselineFile, "utf8"));
  for (const profile of Object.keys(profiles)) {
    const lost = expected[profile].filter((id) => !actual[profile].includes(id));
    const gained = actual[profile].filter((id) => !expected[profile].includes(id));
    if (lost.length) console.error(`${profile}: no longer passing: ${lost.join(", ")}`);
    if (gained.length)
      console.error(`${profile}: newly passing, record with --update: ${gained.join(", ")}`);
    if (lost.length || gained.length) process.exitCode = 1;
  }
}
for (const [profile, ids] of Object.entries(actual))
  console.log(`${profile}: ${ids.length} obligations pass`);
