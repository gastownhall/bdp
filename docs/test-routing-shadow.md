# Test routing

Use Node 24.22.1 and pnpm 11.20.0 with `pnpm install --frozen-lockfile`.
CI runs `pnpm test:routing:shadow` to check every discovered test file against
[the manifest](../scripts/test-routing-manifest.json). Add an explicit assignment
for each new test. The routes supplement the full suites in CI.

- `pnpm test:artifacts:shadow` selects Node and Python artifact checks.
- `pnpm test:current:shadow` selects current tests.
- `pnpm test:legacy:shadow` selects historical client tests. Run `pnpm build` before the client suites. Shared tests run in both client routes.
- The archive contains the 52 [bdptest replay inputs](../apps/bdptest/README.md). No route executes them.

Pass exact paths after `--` to select a subset, for example
`pnpm test:artifacts:shadow -- scripts/check-spec-editorial-test.py`.
Each file needs its usual runtime dependencies. Empty selections and paths outside
the selected route fail. File accounting does not establish provider conformance.
