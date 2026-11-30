"""ACRA-2 study-local supervisor and isolation (NOT shared infrastructure; cpu_budget_guard.py is unchanged).

supervise(cmd, record_path, rss_cap_mb): runs cmd in its own session, polls the AGGREGATE RSS of the whole process
tree (ps; works on the Linux VPS and macOS), kills the tree at the cap and ITSELF writes the stage record
(status COMPLETE | FAILED, exit code, cause rss_cap | exit | signal, peak tree RSS, wall, child CPU) atomically
(tmp + rename). A killed worker therefore always leaves a recorded failure, never a silent loss (D8 lesson).

install_guard(allowed_roots): procedural leakage guard for registered-style stages: a sys.addaudithook refuses
open() of paths outside the allowed roots (plus the Python installation) and a meta-path finder refuses importing
other studies' packages (cb1, cf2, acra). Same-user trusted code: a procedural safeguard, not isolation.
"""
import json
import os
import resource
import signal
import subprocess
import sys
import time

FORBIDDEN_MODULES = ("cb1", "cf2", "acra")


def _tree_rss_kb(root_pid):
    try:
        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,rss="], capture_output=True, text=True).stdout
    except OSError:
        return 0
    kids, rss = {}, {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) != 3:
            continue
        pid, ppid, r = (int(x) for x in parts)
        kids.setdefault(ppid, []).append(pid)
        rss[pid] = r
    tot, stack, seen = 0, [root_pid], set()
    while stack:
        p = stack.pop()
        if p in seen:
            continue
        seen.add(p)
        tot += rss.get(p, 0)
        stack.extend(kids.get(p, []))
    return tot


def write_atomic(path, obj):
    tmp = "%s.tmp.%d" % (path, os.getpid())
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def supervise(cmd, record_path, rss_cap_mb, poll_s=0.5, env=None, cwd=None):
    t0 = time.time()
    c0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    proc = subprocess.Popen(cmd, start_new_session=True, env=env, cwd=cwd)
    peak, cause = 0, "exit"
    while proc.poll() is None:
        kb = _tree_rss_kb(proc.pid)
        peak = max(peak, kb)
        if kb > rss_cap_mb * 1024:
            cause = "rss_cap"
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            break
        time.sleep(poll_s)
    rc = proc.returncode
    c1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    if cause == "exit" and rc is not None and rc < 0:
        cause = "signal"
    rec = {"cmd": cmd, "status": "COMPLETE" if (rc == 0 and cause == "exit") else "FAILED", "returncode": rc,
           "cause": cause, "peak_tree_rss_mb": round(peak / 1024, 1), "rss_cap_mb": rss_cap_mb,
           "wall_s": round(time.time() - t0, 2),
           "child_cpu_s": round((c1.ru_utime - c0.ru_utime) + (c1.ru_stime - c0.ru_stime), 2)}
    write_atomic(record_path, rec)
    return rec


class _Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in FORBIDDEN_MODULES:
            raise ImportError("ACRA-2 isolation: import of %r refused" % name)
        return None


def install_guard(allowed_roots):
    roots = [os.path.realpath(r) for r in allowed_roots]
    roots += [os.path.realpath(p) for p in {sys.prefix, sys.base_prefix, sys.exec_prefix}]
    roots += [os.path.realpath(os.path.dirname(os.__file__)), "/dev", "/proc", "/tmp", "/private/tmp",
              "/private/var/folders", "/var/folders"]
    sys.meta_path.insert(0, _Block())

    def hook(event, args):
        if event != "open" or not args:
            return
        p = args[0]
        if isinstance(p, int):
            return
        if isinstance(p, bytes):
            p = p.decode(errors="replace")
        rp = os.path.realpath(str(p))
        if not any(rp == r or rp.startswith(r + os.sep) for r in roots):
            raise PermissionError("ACRA-2 isolation: open(%r) outside allowed roots" % rp)
    sys.addaudithook(hook)
