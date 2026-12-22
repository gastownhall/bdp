# authn 0.1.0 (draft)

[Source](src/authn.lumen.md) · [Manifest](manifest.json) · [Pilot cases](conformance/index.json)

## Synthetic provider replay

From the BDP root, use a Python 3.11+ environment with h2 4.4.1 and an
explicitly trusted copy of the bdp-rs 02bc076 standalone test fixture.

```sh
python3 scripts/check-extensions.py
python3 -I scripts/check-authn-child.py --fixture /absolute/path/to/authn-fixture.py
```

The [inventory](generated/child-inventory.json) is derived from the Lumen
signatures. The optional Unix check compares it with the live provider on
both private channels. It checks mismatched inventories, a failed fixture
save, two synthetic accounts, restart, private authorization, resource
isolation, identity, logout, quiet diagnostics and child exit. It supplies
no ambient credentials and deletes the temporary fixture state on exit.
It tests a provider directly. It cannot qualify a product client, issuer
consent, pending login cancellation or network service interoperability.

## Negative client checks

Use the same Python environment with a trusted CLI under test.

```sh
python3 -I scripts/check-authn-refusals.py --bdp /absolute/path/to/bdp
python3 -I scripts/check-authn-refusals.py --bd /absolute/path/to/bd
```

This separate fixture installs a synthetic device provider into the
disposable client home using the respective test adapter. No provider
installation format is part of the contract. The fixture injects a
duplicate operation, a malformed completion without an account, a denial
and a pending challenge without a controlling terminal. It checks exact
provider call order, a single cancellation on the pending path, child exit,
redaction and the absence of a selected provider after failure. The loopback
server supplies anonymous discovery only. This exercises unattended refusal,
not a human grant or a mid-batch user interrupt. The runner exits nonzero
on a failed scenario and removes temporary state on exit.
