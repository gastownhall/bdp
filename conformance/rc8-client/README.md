# RC8 client contrasts

Run `node --test scripts/rc8-client.node-test.mjs` at the repository root.
This suite uses a local decision double and synchronous Draft 2020-12 validation.
It does not start a service, fetch schemas or qualify a client.

Import `cases` and `checkTrace` from `cases.mjs` for a separate client harness.
Each case supplies a mount, selected mode, request, response and expected
outcome. List cases with `includeSystem` supply that explicit Boolean.
Preserve it through the selected binding, including false. Omission uses
the ordinary population. The opt-in result includes both rows in order.
The installed cases use a fixture trust anchor
`urn:example:trusted:core` and a moved address. Supply the signature slice
in an otherwise valid installation. Expose the altered declaration consistently
in inventory and point reads. Generic mode explicitly selects an operation
without relying on Core recognition. For a cut, deliver the JSON bytes and
withhold the HTTP completion boundary.

Record all application attempts in order as `requests` (method, exact path
with query, parsed POST body if present), and every attempted schema fetch
as `retrievals`. Report the observed `outcome` as success, refused or uncertain.
Include the decoded sequence as `value` on success. Set `explicitUncertainty`
only for an actual unknown-outcome indication. Never infer it from a nonzero
exit alone. Call `checkTrace(case, trace)` on those observations. Keep
discovery traffic separate. A missing compatible control blocks grading
the corresponding refusal in an implementation run.

The target-slot examples separately exercise the checked-in Show and
unpinned Update and Delete schemas. Their finite contrasts cannot establish
general schema equivalence. These examples cover neither limits nor the
broader schema retrieval policy. Historical fixtures are unchanged.

## Automatic root reads and JSON precision

The same test command covers bdp-cli §3 on two mounts. In
`root-reads.mjs`, each `rootReads()` case supplies a caller-visible
Operations discovery slice. The authority is trusted, Show permits an
equivalent direct pinned read, and the installed List requires its own
permission context. With no match the intrinsic is authorized and
equivalent unless the case says otherwise. Protocol page-resume requires an absolute HTTP(S) next URL
on the same origin and mount, without userinfo or fragment. Follow the
supplied URL, for example `https://scope.example/v-bdp/-/pages/opaque`.
Record only its path and query in the trace. A malformed next URL stops
before the second GET. A malformed second response stops after that GET. Discovery starts after capabilities and ends before application
dispatch. The failure case returns 403 on that first application GET.

For `checkRoute`, record ordered discovery GETs (method and exact path
including query), then every application attempt (also status). Include
the observed outcome of success, refused before dispatch or failed after
dispatch. Never infer the trace from exit status. These are fixed route
contrasts, not a general discovery parser.

For `checkNumbers` supply the original JSON text of the direct response
(`point` for Show or a singleton array for List) and the corresponding
JSON stdout string in a success result. Use Node 24 with JSON.parse
reviver source support. Do not parse and reserialize either input first.
The fixture checks the entire value against independently fixed numbers,
including equivalent exponent spelling. An explicit numeric precision
limitation without stdout is recorded separately as unsupported.

## Login outcomes

[Manual-only and device-only capture checks](login.md) cover #1212.
The offline example tests the grader. A client claim needs independent
observations from a separately authorized run.
