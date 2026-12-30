# OpenAPI client interoperability

This advisory target uses the pinned Lumen compiler and Hey API 0.99.0 to
generate a Fetch SDK. TypeScript compiles the generated client and its
consumer in strict mode. The target leaves the generated files untouched.

## Reproduce

From the repository root use Node 24 and Python 3.11. Set exactly one of
`LUMEN_ARCHIVE` and `LUMEN_CHECKOUT` to an absolute path for the
[reviewed compiler](../../scripts/lumen-toolchain/pin.json).
See the [bundle instructions](../v3/COMBINED.md#reproduction-by-maintainers).

```sh
python3.11 -m venv /tmp/bdp-openapi-venv
. /tmp/bdp-openapi-venv/bin/activate
python -m pip install PyYAML==6.0.5 jsonschema==4.25.1
npm ci --prefix conformance/openapi-interop --ignore-scripts --no-audit --no-fund
npm run test:openapi-interop -- --fixture --negative
```

Each profile runs at the root and at `/v-bdp/` on ephemeral loopback ports.
The static peer serves one Operation and one BeadType from the public
combined inventory. Both SDKs read the same data. Each sends four GETs
using the generated server URL, covering ordinary and inclusive List,
Operations and Types. The runner checks the exact request sequence,
RC8.1.3 headers, media, membership and response schemas. The generated
document hashes vary with the port.

For an existing anonymous disposable loopback service, use the combined
profile with its actual port and mount. This requires a visible installation
and small unpaginated JSON inventories. Keep the snapshot stable across
requests. Each inventory must have unique IDs and match the revision
values or omissions in inclusive List.

```sh
npm run test:openapi-interop -- --base http://127.0.0.1:8080/v-bdp/ --negative
```

## Raw and assisted paths

Show and Revisions use in-memory Request capture only. The raw SDK encodes
`a/b` as `a%2Fb` and an explicit trailing slash on a per-call base creates
a double slash. The tests retain both observations so a generator change
prompts review. Neither path goes to a listener.

The [segment adapter](segments.ts) implements [Protocol §3.1](../../specs/src/protocol.lumen.md#s3-1)
for these two operations and the two allowed loopback mounts. It validates
the decoded ID, appends individually escaped parent segments to a per-call
base and leaves the last segment for the SDK. A literal `%2F` becomes
`%252F`. The shared base stays unchanged. These checks establish assisted
URL construction only.

An in-memory List request also checks ascending ID order, the exclusive
boundary `notes/2` encoded as `notes%2F2`, and a limit of two. It verifies
the generated request only. Testing actual order, window boundaries and
the advertised result ceiling requires a provider.

The negative run rejects the previous wire selector, a stale manifest, wrong authority, independent
Invoke endpoint, stale version header, malformed List resource and rebuilt
SDK with a stale List route.

## Installed List URL checks

The synthetic binding places Core List at `actions/42`. The [structured
query probe](structured.ts) captures generated Requests in memory at
the root and under `/blog`. Hey API 0.99.0 rejects the nested arguments
before fetch with its default serializer. A per-call serializer reproduces
the four published window URLs and preserves literal plus and percent
characters. The separate Protocol example tests form encoding only.

OpenAPI parameters alone cannot enforce alternative query forms. The
fixture checks for mixed inputs, sensitive values and unsafe numbers
before building a URL. Its numeric subset is safe integers. It does not
implement lossless arbitrary JSON numbers or exercise a running Call
handler. The four loopback reads per profile and mount remain intrinsic.

The export check also captures Requests in memory. It distinguishes an
omitted `dataOnly` from explicit false and true. It does not transfer
records or evaluate admission, authorization or preflight.
