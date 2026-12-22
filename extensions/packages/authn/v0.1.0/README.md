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
