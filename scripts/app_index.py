"""Project a catalog snapshot onto the metadata needed for offline search."""

import gzip
import json
import value
from common import index_license_fields

FIELDS = "name repo path description category license header_license license_review stars pushed score revision scripts requirements value value_reasons translation_of".split()


def compact(data):
    # Project older pinned snapshots through the same export rules.
    if data["skills"] and "value" not in data["skills"][0]:
        value.annotate(data["skills"])
    rows = []
    for row in data["skills"]:
        if row["status"] != "ranked" or row["id"] != row["representative"]:
            continue
        if "header_license" not in row:
            row = {**row, **index_license_fields(row["license"], row.get("declared_license") or None)}
        rows.append({key: row[key] for key in FIELDS})
    return {"date": data["summary"]["generated"][:10], "rows": rows}


def compress(index):
    payload = json.dumps(index, ensure_ascii=False, separators=(",", ":")).encode()
    return gzip.compress(payload, compresslevel=6, mtime=0)
