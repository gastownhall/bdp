"""Offline installed-reader controls for the combined fixture. No provider I/O."""
from copy import deepcopy

from package_documents import require, value_key


def verify_installation(expected, package_address, inventory, get):
    """Compare a complete authorized capture to the verified local installation.

    expected is the trusted set of whole rows, including placement and revisions.
    inventory contains only the declared installation's advertised members.
    get takes a local ResourceRef and returns the whole observed representation.
    """
    package, = [r for r in expected if r["type"] == "Package"]
    definition, = [r for r in expected if r["type"] == "PackageDefinition"]
    require(package_address == {"id": package["id"]["id"]}, "installation address")
    require(value_key(get(package_address)) == value_key(package), "installed Package")
    binding = package["body"]
    require(binding["definition"] == definition["id"], "Package definition")
    require(definition["body"]["packageAuthority"] == binding["packageAuthority"], "definition authority")
    trusted = {r["body"]["memberName"]: r for r in expected if "memberName" in r["body"]}
    require(trusted.keys() == binding["members"].keys(), "installed names")
    seen = set()
    for row in inventory:
        body = row["body"]
        name = body["memberName"]
        require(name in trusted and name not in seen, "unexpected member")
        seen.add(name)
        address = binding["members"][name]
        require(address == {"id": row["id"]["id"]}, "local binding")
        require(body["packageAuthority"] == binding["packageAuthority"], "member authority")
        ref = body.get("definition")
        require(ref == binding["definition"], "member definition")
        require(value_key(get(address)) == value_key(row), "inventory vs point")
        require(value_key(row) == value_key(trusted[name]), "unexpected descriptor")
        require(value_key(get(ref)) == value_key(definition), "observed definition")
    require(seen == trusted.keys(), "incomplete inventory")


def exercise_installation(rows):
    expected = deepcopy(rows)
    package, = [r for r in expected if r["type"] == "Package"]
    definition, = [r for r in expected if r["type"] == "PackageDefinition"]
    members = [r for r in expected if "memberName" in r["body"]]
    # Deliberately unrelated addresses, supplied by installation evidence.
    package["id"] = {"id": "local/17"}
    first = members[0]
    first["id"] = {"id": "actions/42"}
    package["body"]["members"][first["body"]["memberName"]] = dict(first["id"])
    for ref in ({"id": "docs/7"}, {"id": "docs/7", "rev": "r2"}):
        definition["id"] = ref
        for row in [package, *members]:
            row["body"]["definition"] = dict(ref)
        points = {r["id"]["id"]: deepcopy(r) for r in expected}
        reads = []

        def get(address):
            reads.append(address)
            return points[address["id"]]

        def check(inventory):
            verify_installation(expected, package["id"], inventory, get)

        check(deepcopy(members))
        require([r for r in reads if r["id"] == ref["id"]] == [ref] * len(members),
                "follow the observed revision")

        def reject(inventory, reason):
            try:
                check(inventory)
            except ValueError as exc:
                require(str(exc) == reason, str(exc))
                return
            raise ValueError("accepted " + reason)

        reject(members[1:], "incomplete inventory")
        reject(members + [first], "unexpected member")
        for wrong in (None, {**ref, "scope": "https://other.example/"}, {"id": "docs/7", "rev": "r1"}):
            bad = deepcopy(members)
            body = bad[0]["body"]
            if wrong is None:
                del body["definition"]
            else:
                body["definition"] = wrong
            reads.clear()
            reject(bad, "member definition")
            require(reads == [package["id"]], "followed an invalid link")
        bad = deepcopy(members)
        bad[0]["id"] = {"id": "guessed/path"}
        reject(bad, "local binding")
        bad = deepcopy(members)
        bad[0]["body"]["packageAuthority"] = "urn:other"
        reject(bad, "member authority")
        del points["actions/42"]["body"]["definition"]
        reject(members, "inventory vs point")
        points["actions/42"] = first
        points["docs/7"]["body"]["document"] += "!"
        reject(members, "observed definition")
        points["docs/7"] = deepcopy(definition)
        points["docs/7"]["id"]["rev"] = "old"
        reject(members, "observed definition")
        points["docs/7"] = definition
        points["local/17"]["body"]["members"].clear()
        reject(members, "installed Package")
