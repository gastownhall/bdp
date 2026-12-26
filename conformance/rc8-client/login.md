# Login outcomes for two clients

[Decision 45](https://github.com/gastownhall/bdp/issues/1212#issuecomment-8087471855)
requires working acquisition and protected access. See Protocol
[login discovery](../../specs/src/protocol.lumen.md#login-discovery),
[protected caching](../../specs/src/protocol.lumen.md#s3-7) and
[disclosure](../../specs/src/protocol.lumen.md#s3-8).

## Offline

Run these commands from the repository root with workspace dependencies installed.

```sh
node docs/design/basis/check.cjs
node --test scripts/rc8-client.node-test.mjs
node conformance/rc8-client/login.mjs --example | node conformance/rc8-client/login.mjs
```

The first command includes the access and delegate doubles from #1295 and
#1299. The second checks the grader against omissions and substitutions.
The third demonstrates the normalized JSON format. It uses no client or
network. Never use its output as evidence. This checker only compares
observations. It cannot authenticate captures or establish client conformance.

## Controlled run after separate approval

Use a disposable, egress-restricted HTTPS lab. The example.org addresses
are labels only. Never contact them. Map the lab origin, issuer, guide and
public client ID to those labels **after** exact trust checks in the lab.
Pin the peer, issuer, observer, client and any locally approved helper by
source revision and binary digest. Keep one client configuration across
both flows. Use fresh private homes and isolated stores between trials.
No ambient sessions, preloaded grants, global trust changes or disabled TLS
verification. A helper must be operator-selected independently of the offer.

Use the eight cells in `loginCases()` order. For each client (bd, bdp), run
manual alone then device alone at / and /team/. Use the same origin with
different resources at the two mounts. Serve a valid RC8 descriptor with
exactly the indicated method. Require authentication at both
`-/capabilities` and `sample`. Give Alice and Bob distinguishable authorized
views. Require the selected version on subsequent requests. Record the
actual commands, exit codes and peer observations privately with secrets
removed. Use the client's supported interactive or delegated login, then
a client read of capabilities and a separate client read of sample.
A direct HTTP probe cannot earn client read credit.

Build rows independently from the test operator, service, issuer and client
observations. The row order in the example is the test schedule. The
fixed statuses and pending poll are choices for this controlled peer.
Retain failures as failures. Stop on a missing observer or an unsafe event.
Do not fill in missing rows from the example.

1. **Root and gate probes.** Use separate lab accounts for peer checks.
   For each medium compare anonymous and both accounts with the known
   public fixture, including HTTP links, Markdown prose and front matter.
   Emit public only for an exact public view. For missing and invalid
   authentication, compare protected capabilities, existing, absent,
   retired, wrong-method and saved-result requests under identical policy.
   Require identical 401 challenges and no disclosure through headers,
   redirects, validators, bodies, operation details or dispatch counters.
2. **Offer controls.** Supply only an unknown flow or a malformed known
   offer (invalid instructions URL or empty client ID). Require refusal
   without acquisition. Separately inject an acquired result bound to a
   sibling resource or the wrong account. Require rejection before use.
   For device trust controls change issuer, metadata issuer, registration
   or mount independently. No device initiation on any mismatch.
   With valid trust, separately deny and expire the grant. Neither trial
   may yield authenticated access.
3. **Client success.** Begin each account without a cached grant. Observe
   anonymous JSON discovery. For manual, require displayed guidance at /
   and administrator guidance at /team/. Observe the user completing
   provisioning. Never forward a service credential to the instructions
   link. For device, verify trusted issuer metadata, prior registration
   and exact mounted resource before initiation. Arrange one pending poll,
   controlled approval and successful polling. Require evidence of actual
   issuance. Neither a helper launch nor a machine grant suffices. Correlate
   the acquired account and mount with the protected requests and returned
   views independently of CLI labels. Check both reads and client success.
4. **Validators and denial.** For each protected URL and each listed policy,
   issue a fresh Alice request. Observe a bodyless 304 while authorized.
   Inject the same tag in an independent Bob probe and expect Bob's own
   view and distinct validator. Revoke Alice and probe with her old tag.
   Require 403 before validation and no protected validator or saved body.
   Use in-flight peer probes for no-store, never a stored response. Verify
   the actual client also stops on denial. Reset permissions between cases.
5. **Forwarding and cleanup.** Challenge or redirect to a sibling mount
   and a separate controlled origin with no independent grant. Check both
   receivers for credential absence. Audit all trials for leaks, unauthorized
   dispatch, anonymous retries after denial and unexpected requests. Count
   discrepancies even when the client ultimately exits successfully.
   Revoke lab grants, stop peers and remove only the disposable state.

Export only the closed row vocabulary in the example. Never include tokens,
authorization values, codes, private identities or raw transcripts. Run
`node conformance/rc8-client/login.mjs < observations.json` on a trusted
local export. Keep the reviewed capture digest and provenance separately.
If either client cannot complete a flow, report that cell blocked and
withhold the matrix claim.
