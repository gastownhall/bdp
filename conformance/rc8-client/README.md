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
