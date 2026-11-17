#!/usr/bin/env python3
"""Compare two JSON files: identical structure and strings/ints; floats equal within a relative tolerance. usage: compare_json.py A B [--rtol 1e-9]
Used for E2 because float text differs in the last digits between CPython 3.9 and 3.12/3.14 (the values agree to ~1e-15)."""
import json
import math
import sys


def same(a, b, rtol):
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(same(a[k], b[k], rtol) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(same(x, y, rtol) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=rtol, abs_tol=0.0)
    return a == b


if __name__ == "__main__":
    rtol = float(sys.argv[sys.argv.index("--rtol") + 1]) if "--rtol" in sys.argv else 1e-9
    with open(sys.argv[1]) as f1, open(sys.argv[2]) as f2:
        ok = same(json.load(f1), json.load(f2), rtol)
    print("JSON equal within rtol=%g: %s" % (rtol, ok))
    sys.exit(0 if ok else 1)
