"""Walk all current resources under one caller and stable fixture."""

from urllib.parse import urlencode

from .service_cases import require


def walk(read, limit=4):
    records = []
    params = {"limit": limit}
    for _ in range(256):
        status, page = read("-/list?" + urlencode(params))
        require(
            status == 200 and isinstance(page, list) and len(page) <= limit,
            "list window",
        )
        if not page:
            return records
        for row in page:
            ident = row["id"]["id"]
            require(
                ident.encode() > params.get("after", "").encode(), "non-advancing list"
            )
            require(not row.get("retired"), "retired resource listed")
            params["after"] = ident
            records.append(row)
    raise ValueError("fixture exceeded page bound")
