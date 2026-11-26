"""AM-0014 comparator: exact leaf-by-leaf comparison of two JSON documents. Pure json, no degenbrain import.

    diff_paths(a, b, allow=("/item", "/base", "/port")) -> sorted list of differing JSON paths

A path differs on type mismatch, a missing/extra key, a list length difference, or an unequal leaf (floats compared exactly as
stored; bool and int are different types). A path is allowed only if it equals an allow entry EXACTLY (no prefix wildcard):
"/port" allows the key "/port" itself, not "/port/x". A key present on one side only is reported at its own path.

CLI: python compare.py <port_report.json> <reference.json>  -> prints the count and the first 40 paths; exit 1 if non-empty.
"""
import json
import sys

DEFAULT_ALLOW = ("/item", "/base", "/port")


def _walk(x, y, path, out):
    if type(x) is not type(y):
        out.append(path or "/")
    elif isinstance(x, dict):
        for k in sorted(set(x) | set(y)):
            p = path + "/" + str(k)
            if k not in x or k not in y:
                out.append(p)
            else:
                _walk(x[k], y[k], p, out)
    elif isinstance(x, list):
        if len(x) != len(y):
            out.append(path + "[len]")
        for i, (p, q) in enumerate(zip(x, y)):
            _walk(p, q, "%s[%d]" % (path, i), out)
    elif x != y:
        out.append(path or "/")


def diff_paths(a, b, allow=DEFAULT_ALLOW):
    out = []
    _walk(a, b, "", out)
    allowed = set(allow)
    return sorted(p for p in out if p not in allowed)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    with open(argv[0]) as f:
        a = json.load(f)
    with open(argv[1]) as f:
        b = json.load(f)
    d = diff_paths(a, b)
    print("differing paths outside the allow-list %s: %d" % (list(DEFAULT_ALLOW), len(d)))
    for p in d[:40]:
        print("  " + p)
    return 1 if d else 0


if __name__ == "__main__":
    sys.exit(main())
