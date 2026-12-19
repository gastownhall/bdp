"""Check declared acyclic fields on a complete local Memory snapshot."""
import argparse
import json
from pathlib import Path


def check(members, rows):
    authority = members[0]["body"]["packageAuthority"]
    types = {m["body"]["memberName"]: m["body"] for m in members
             if m["type"] == "BeadType" and m["body"]["packageAuthority"] == authority}
    graphs = {}
    for name, decl in types.items():
        for field in decl["bodySchema"]["properties"]:
            md = field.get("metadata", {})
            if "extern.bdp.acyclic" in md:
                if (md["extern.bdp.acyclic"] is not True or field["type"]["kind"] != "ref"
                        or field.get("access") == "computed"):
                    raise ValueError(f"invalid graph declaration on {name}.{field['name']}")
                graphs[name, field["name"]] = {}

    def local(ref):
        if (not isinstance(ref, dict) or not isinstance(ref.get("id"), str) or not ref["id"]
                or ref.get("scope") is not None or "rev" in ref):
            raise ValueError("expected local unpinned reference")
        return ref["id"]

    families = {}
    for row in rows:
        owner = local(row["id"])
        if owner in families:
            raise ValueError("duplicate owner")
        name = row["type"]
        if row["authority"] != authority or name not in types or types[name].get("abstract"):
            raise ValueError("expected concrete installed Memory type")
        families[owner] = {name} | {s["type"] for s in types[name]["supertypes"]
                                    if s.get("authority") == authority}

    # Memory forbids direct self-requirement, but permits mutual obligations.
    for row in rows:
        owner = row["id"]["id"]
        if "Constraint" in families[owner]:
            for requirement in row["body"].get("requirements", []):
                if local(requirement) == owner:
                    raise ValueError("Constraint.requirements: self-link")

    for (name, key), edges in graphs.items():
        for row in rows:
            owner = row["id"]["id"]
            if name not in families[owner] or key not in row["body"]:
                continue
            target = local(row["body"][key])
            if name not in families.get(target, set()):
                raise ValueError(f"{name}.{key}: unavailable or incompatible target")
            edges[owner] = target

        # Each owner contributes at most one arc. Finalized tails can be
        # shared by many sources. A repeated node on the active path is a cycle.
        done = set()
        for start in edges:
            active = set()
            cursor = start
            while cursor in edges and cursor not in done:
                if cursor in active:
                    raise ValueError(f"{name}.{key}: cycle")
                active.add(cursor)
                cursor = edges[cursor]
            done.update(active)
    return set(graphs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("rows", type=Path, help="JSON array of local, unversioned representations")
    args = parser.parse_args()
    try:
        checked = check(json.loads((args.snapshot / "memory.members.json").read_text()),
                        json.loads(args.rows.read_text()))
        if checked != {("Memory", "supersededBy"), ("Constraint", "subrequirementOf")}:
            raise ValueError("unexpected graph declarations")
    except (ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"{error}\n")
    print("Memory succession and constraint containment are acyclic")
