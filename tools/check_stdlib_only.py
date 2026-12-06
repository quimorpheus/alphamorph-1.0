#!/usr/bin/env python3
"""Static check: every module under degenbrain/, experiments/ and tools/ imports only the standard library or this package, and none imports a
network module (urllib.parse is allowed: string quoting only); inside degenbrain/ also no process-spawning or ctypes module. Exit 0 when clean.  usage: python tools/check_stdlib_only.py"""
import ast
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
FORBIDDEN = {"socket", "ssl", "urllib.request", "urllib.error", "urllib.robotparser", "http", "ftplib", "smtplib", "xmlrpc", "asyncio", "requests", "web3", "eth_account", "coincurve"}
# additionally forbidden inside the library itself (tools/ and tests/ may call subprocess, e.g. tools/verify_release.py runs ssh-keygen):
LIBRARY_ONLY = {"subprocess", "ctypes", "multiprocessing"}
def _is_std(name):
    """Standard-library test: sys.stdlib_module_names (3.10+), else the module's origin lies under the stdlib directory and not in site-packages."""
    if hasattr(sys, "stdlib_module_names"):
        return name in sys.stdlib_module_names
    import importlib.util
    import sysconfig
    if name in sys.builtin_module_names:
        return True
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError):
        return False
    origin = getattr(spec, "origin", None) or ""
    return bool(spec) and (origin in ("built-in", "frozen") or (origin.startswith(sysconfig.get_paths()["stdlib"]) and "site-packages" not in origin))


LOCAL = {"degenbrain", "tests", "tools", "experiments"}
# Explicit exceptions (path -> modules). The engine acceptance script imports socket only to DISABLE networking
# (connect/connect_ex/create_connection/getaddrinfo raise) and pre-imports ssl and http.client so that the guard can
# be installed after them; it opens no connection. tests/test_engine_export.py imports socket for the same purpose
# (to prove that the engine with the null model port makes no connection attempt).
GUARD_ONLY = {"experiments/E7_interventions/engine_acceptance.py": {"socket", "ssl", "http.client"},
              "tests/test_engine_export.py": {"socket"}}
# r8: the E8 and E9 study folders are flat script directories whose modules import each other by name (each file puts its
# own folder on sys.path). A top-level name that is a .py file of that folder counts as local, for the files of the folder
# and for the tests that put the folder on sys.path; nothing else changes.
SIBLING_DIRS = {"experiments/E8_memory_port": ("experiments/E8_memory_port/", "tests/test_e8_"),
                "experiments/E9_evaluator_contract": ("experiments/E9_evaluator_contract/", "tests/test_e9_")}
# r9: the E10 and E11 study folders work the same way, and also hold local packages (sub-folders with an __init__.py:
# E10 evaluator/ and searchable/, E11 cf2/). Their names count as local for the files of the folder and for the tests
# that put the folder on sys.path; E11's design probe probe/diagnose_am0032.py puts the E10 folder on sys.path, and
# tools/e11_heldout_recompute.py puts the E11 folder on sys.path.
SIBLING_DIRS.update({
    "experiments/E10_controlled_environment": ("experiments/E10_controlled_environment/", "tests/test_e10_",
                                               "experiments/E11_architectural_self_improvement/probe/diagnose_am0032.py"),
    "experiments/E11_architectural_self_improvement": ("experiments/E11_architectural_self_improvement/", "tests/test_e11_",
                                                       "tools/e11_heldout_recompute.py",
                                                       # r10: E12 (AM-0054) imports the E11 cf2 package
                                                       "experiments/E12_resource_allocation_registered/", "tests/test_e12_",
                                                       "tools/e12_archival_reproduction.py")})
# r10: E12 holds cb1/ and acra.py; E13 holds cb2/ under acra2/ (its tests and tools put acra2/ on sys.path).
SIBLING_DIRS.update({
    "experiments/E12_resource_allocation_registered": ("experiments/E12_resource_allocation_registered/", "tests/test_e12_",
                                                       "tools/e12_archival_reproduction.py"),
    "experiments/E13_economic_perception_exploratory/acra2": ("experiments/E13_economic_perception_exploratory/",)})
# r11.1: E14 imports its own package eim (under code/), the E11 package cf2 (eim/c2.py and eim/planted.py load it from
# the E11 folder) and the test helper v51_cases (not shipped in r11; see the E14 ERRATA.md). Exactly these names count as
# local, for exactly these paths; network and third-party modules stay forbidden there as everywhere else.
# r11.2: two of the E14 modules that r11 omitted, eim/c2_replay.py and eim/stateschema.py, also load cf2.
E14 = "experiments/E14_eim_behavioural_integrity/code/"
STUDY_LOCAL = {"eim": (E14,), "cf2": (E14 + "eim/c2.py", E14 + "eim/planted.py", E14 + "eim/c2_replay.py", E14 + "eim/stateschema.py"),
               "v51_cases": (E14 + "tests/test_eim_c2v52.py",)}


def _siblings(rel):
    out = set()
    for d, prefixes in SIBLING_DIRS.items():
        if rel.startswith(prefixes) and os.path.isdir(os.path.join(ROOT, d)):
            out |= {f[:-3] for f in os.listdir(os.path.join(ROOT, d)) if f.endswith(".py")}
            out |= {f for f in os.listdir(os.path.join(ROOT, d)) if os.path.isfile(os.path.join(ROOT, d, f, "__init__.py"))}
    return out


def scan():
    bad = []
    for top in ("degenbrain", "experiments", "tools", "tests"):
        for dp, dn, fn in os.walk(os.path.join(ROOT, top)):
            for f in fn:
                if not f.endswith(".py"):
                    continue
                p = os.path.join(dp, f)
                with open(p) as fh:
                    tree = ast.parse(fh.read())
                rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
                local = LOCAL | _siblings(rel) | {m for m, paths in STUDY_LOCAL.items() if rel.startswith(paths)}
                for n in ast.walk(tree):
                    names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) and not n.level else []
                    for x in names:
                        if x in GUARD_ONLY.get(rel, ()):
                            continue
                        t = x.split(".")[0]
                        banned = FORBIDDEN | (LIBRARY_ONLY if top == "degenbrain" else set())
                        if any(x == f or x.startswith(f + ".") for f in banned) or (t and t not in local and not _is_std(t)):
                            bad.append((os.path.relpath(p, ROOT), x))
    return sorted(set(bad))


if __name__ == "__main__":
    bad = scan()
    for b in bad:
        print("NOT ALLOWED: %s imports %s" % b)
    print("stdlib-only check: %s" % ("FAIL" if bad else "OK"))
    sys.exit(1 if bad else 0)
