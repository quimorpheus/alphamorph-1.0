#!/usr/bin/env python3
"""Read-only full verification of the replay ledger (docs/LEDGER-INTEGRITY.md).

    python tools/ledger/verify_ledger.py --data DIR        # verifies DIR/degen.db
    python tools/ledger/verify_ledger.py --db PATH [--json]

Checks every stored row: seq contiguous from 0, prev == previous hash, sha256(prev + body) == hash.
Opens the database with SQLite mode=ro: never writes, never creates tables. Run it against a COPY
(sqlite3 SRC ".backup COPY") when the service is running. Exit 0 = intact, 1 = broken, 2 = no database.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from degenbrain.store import verify_ledger  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--data", help="data directory containing degen.db")
    g.add_argument("--db", help="path to a degen.db (or a copy of it)")
    ap.add_argument("--json", action="store_true", help="print the full JSON result only")
    a = ap.parse_args(argv)
    path = a.db or os.path.join(a.data, "degen.db")
    if not os.path.exists(path):
        print("no database at %s" % path, file=sys.stderr)
        return 2
    r = verify_ledger(path)
    if a.json:
        print(json.dumps(r, indent=2, sort_keys=True))
    else:
        if r["ok"]:
            print("LEDGER OK: %d rows, head %s, %.3fs (load %.3fs, verify %.3fs)"
                  % (r["rows"], r["head"][:16], r["seconds"], r["load_seconds"], r["verify_seconds"]))
        else:
            print("LEDGER BROKEN: seq %s field %s: %s (%d rows)" % (r["seq"], r["field"], r["detail"], r["rows"]))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
