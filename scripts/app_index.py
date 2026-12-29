"""Project a catalog snapshot onto the metadata needed for offline search."""

import gzip
import json

FIELDS = "name repo path description category license stars pushed score revision scripts requirements".split()


def compact(data):
    rows = [
        {key: row[key] for key in FIELDS}
        for row in data["skills"]
        if row["status"] == "ranked" and row["id"] == row["representative"]
    ]
    return {"date": data["summary"]["generated"][:10], "rows": rows}


def compress(index):
    payload = json.dumps(index, ensure_ascii=False, separators=(",", ":")).encode()
    return gzip.compress(payload, compresslevel=6, mtime=0)
