"""EIM job supervisor (docs/RESOURCE-POLICY.md §4.2-4.3 + RESOURCE-POLICY-ADDENDUM-1). Linux, systemd user session.

    python3 tools/eim_job.py --job ID --ledger L.jsonl --stage DIR --publish DIR --ceiling-cpu-s 1200 \
        --allowance-cpu-s 800 [--quota 100] [--mem-mb 1024] [--tasks 64] -- COMMAND ...

Three separate things:
- infrastructure protection (hard): one transient service, CPUQuota, MemoryMax (no swap), TasksMax and
  RuntimeMaxSec = ceiling / quota, so CPU <= ceiling + TimeoutStopSec*quota even if this supervisor dies;
- tight cumulative stop (best effort, fail closed): polls the unit's CPUUsageNSec every second and kills the whole
  control group at ceiling - reserve (reserve = poll interval x quota);
- administrative allowance: reported only (ALLOWANCE_EXCEEDED), never a reason to discard output.
Ledger: append-only JSON lines (O_APPEND + flock + fsync). RESERVED (charged = ceiling) before start; FINAL after the
unit is inactive (cgroup empty) with the measured CPU. An unknown state never counts as 0: without a FINAL line the
RESERVED charge stands. Output is written to --stage; it is renamed to --publish only for COMPLETED_WITHIN_CEILING,
otherwise left in place (quarantined, never published).
"""
import argparse
import fcntl
import json
import os
import subprocess
import sys
import time


def ledger(path, rec):
    rec = dict(rec, t=round(time.time(), 3))
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        os.write(fd, (json.dumps(rec, sort_keys=True) + "\n").encode())
        os.fsync(fd)
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def show(unit):
    r = subprocess.run(["systemctl", "--user", "show", unit, "-p", "ActiveState,SubState,Result,CPUUsageNSec,ExecMainStatus,MemoryPeak,TasksCurrent,NRestarts"],
                       capture_output=True, text=True)
    d = dict(l.split("=", 1) for l in r.stdout.strip().splitlines() if "=" in l)
    return d


def cpu_s(d):
    v = d.get("CPUUsageNSec", "")
    return int(v) / 1e9 if v.isdigit() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--stage", required=True)
    ap.add_argument("--publish", required=True)
    ap.add_argument("--ceiling-cpu-s", type=float, required=True)
    ap.add_argument("--allowance-cpu-s", type=float, required=True)
    ap.add_argument("--quota", type=int, default=100)
    ap.add_argument("--mem-mb", type=int, default=1024)
    ap.add_argument("--tasks", type=int, default=64)
    ap.add_argument("--poll", type=float, default=1.0)
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    unit = "eimjob-%s.service" % a.job
    if os.path.exists(a.publish):
        sys.exit("publish target exists: refusing (run ids are never reused)")
    os.makedirs(a.stage, exist_ok=False)
    runtime = int(a.ceiling_cpu_s * 100 / a.quota)
    reserve = a.poll * a.quota / 100.0
    props = ["CPUAccounting=yes", "MemoryAccounting=yes", "TasksAccounting=yes", "CPUQuota=%d%%" % a.quota, "MemoryMax=%dM" % a.mem_mb,
             "MemorySwapMax=0", "TasksMax=%d" % a.tasks, "RemainAfterExit=yes", "RuntimeMaxSec=%d" % runtime, "KillMode=control-group", "TimeoutStopSec=5"]
    ledger(a.ledger, {"job": a.job, "state": "RESERVED", "charged_cpu_s": a.ceiling_cpu_s, "unit": unit, "props": props, "cmd": cmd})
    log = open(os.path.join(a.stage, "job.log"), "ab")
    start = ["systemd-run", "--user", "--unit", unit, "--working-directory", os.getcwd(), "--setenv", "EIM_JOB=" + a.job]
    for k in ("EIM_CF2_DIR", "EIM_CHAMPIONS_REL", "EIM_EXPECTED_SOURCES", "EIM_SRC_ROOT", "PATH", "HOME"):
        if k in os.environ:
            start += ["--setenv", "%s=%s" % (k, os.environ[k])]
    for p in props:
        start += ["-p", p]
    r = subprocess.run(start + ["--", "/bin/sh", "-c", 'exec "$@" >>"%s/job.log" 2>&1' % a.stage, "sh"] + cmd, capture_output=True, text=True)
    if r.returncode != 0:
        ledger(a.ledger, {"job": a.job, "state": "FINAL", "disposition": "NOT_STARTED", "cpu_s": 0.0, "detail": r.stderr[-300:]})
        sys.exit("unit did not start: " + r.stderr[-300:])
    t0, killed, monitor_error, peak = time.time(), None, None, 0.0
    while True:
        time.sleep(a.poll)
        try:
            d = show(unit)
            c = cpu_s(d)
            if c is None and d.get("ActiveState") in ("active", "activating"):
                raise RuntimeError("CPUUsageNSec unreadable while active")
            peak = max(peak, c or 0.0)
            done = d.get("ActiveState") in ("inactive", "failed") or d.get("SubState") == "exited"
            if not done and c is not None and c >= a.ceiling_cpu_s - reserve:
                killed = "CUMULATIVE_CPU_STOP"
                subprocess.run(["systemctl", "--user", "kill", "--signal=SIGKILL", unit])
            if done:
                break
        except Exception as e:                     # monitor failure fails closed: stop the job
            monitor_error = repr(e)[:200]
            subprocess.run(["systemctl", "--user", "kill", "--signal=SIGKILL", unit])
            time.sleep(1)
            d = show(unit)
            if d.get("ActiveState") in ("inactive", "failed"):
                break
    d = show(unit)                                 # read accounting while the (exited) unit is still loaded
    c = cpu_s(d)
    wall = round(time.time() - t0, 1)
    contained = d.get("TasksCurrent", "0") in ("0", "", "[not set]")
    subprocess.run(["systemctl", "--user", "stop", unit], capture_output=True)
    ok = (d.get("Result") == "success" and d.get("ExecMainStatus") == "0" and c is not None and c <= a.ceiling_cpu_s
          and not killed and not monitor_error and contained)
    if ok:
        disp = "COMPLETED_WITHIN_CEILING"
    elif not contained:
        disp = "CONTAINMENT_NOT_CONFIRMED"
    elif c is None:
        disp = "UNKNOWN_CHARGED_AT_CEILING"
    elif killed:
        disp = killed
    elif monitor_error:
        disp = "MONITOR_FAILURE"
    else:
        disp = "STOPPED_" + (d.get("Result") or "unknown").upper() + "_EXIT_" + str(d.get("ExecMainStatus"))
    final = {"job": a.job, "state": "FINAL", "disposition": disp, "cpu_s": round(c, 3) if c is not None else None,
             "charged_cpu_s": round(c, 3) if (c is not None and contained) else a.ceiling_cpu_s, "wall_s": wall,
             "result": d.get("Result"), "exit_status": d.get("ExecMainStatus"), "memory_peak_bytes": d.get("MemoryPeak"),
             "allowance_cpu_s": a.allowance_cpu_s, "allowance_exceeded": bool(c is not None and c > a.allowance_cpu_s),
             "ceiling_cpu_s": a.ceiling_cpu_s, "monitor_error": monitor_error}
    ledger(a.ledger, final)
    subprocess.run(["systemctl", "--user", "reset-failed", unit], capture_output=True)
    if ok:
        os.rename(a.stage, a.publish)
        final["published"] = a.publish
    print(json.dumps(final, indent=1))
    sys.exit(0 if ok else 3)


if __name__ == "__main__":
    main()
