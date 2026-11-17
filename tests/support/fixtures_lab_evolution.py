"""Shared test fixtures (moved verbatim from tests/test_lab_evolution.py so that no test module imports another test module)."""
import json
import sqlite3


def write_db(stream, path):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE observations(id INTEGER PRIMARY KEY, block INTEGER, ts INTEGER, kind TEXT, token TEXT, "
               "payload TEXT)")
    db.executemany("INSERT INTO observations VALUES (?,?,?,?,?,?)",
                   [(o.id, o.block, o.ts, o.kind, o.token, json.dumps(o.p)) for o in stream])
    db.commit()
    db.close()
