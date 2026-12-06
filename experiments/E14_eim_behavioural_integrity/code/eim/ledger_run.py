"""EIM-1 cumulative CPU ledger for macOS/Linux without cgroups (CHECKS.md section 3, Budget).

    python -m eim.ledger_run --ledger out/c2/cpu_ledger.json --total-cpu-hours 0.05 --label X -- cmd ...

* Every invocation is appended with its ACTUAL CPU: getrusage(RUSAGE_CHILDREN) user+sys delta. This covers the child
  and every descendant it waited for (method-B interpreters are waited for by the C2 driver).
* The child runs with RLIMIT_CPU = remaining budget (kernel SIGXCPU/SIGKILL at the limit; per process). The child also
  gets EIM_CPU_REMAINING_S so a driver that starts sub-interpreters can refuse to exceed the remaining total.
* Exhausted ledger: exit 125, nothing run. A child killed at the limit: rc recorded, partial outputs kept.
"""
import argparse
import json
import math
import os
import resource
import subprocess
import sys
import time


def used_s(led):
    return sum(r.get("cpu_s", 0.0) for r in led["runs"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--total-cpu-hours", type=float, required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    if not cmd:
        sys.exit("no command")
    led = json.load(open(a.ledger)) if os.path.exists(a.ledger) else {"total_cpu_hours": a.total_cpu_hours, "runs": []}
    if abs(led["total_cpu_hours"] - a.total_cpu_hours) > 1e-12:
        sys.exit("ledger total differs from --total-cpu-hours; the cap is never raised here")
    remaining = a.total_cpu_hours * 3600.0 - used_s(led)
    if remaining <= 0.5:
        print("CPU LEDGER EXHAUSTED: %.2f of %.2f CPU-s used; refusing" % (used_s(led), a.total_cpu_hours * 3600),
              file=sys.stderr)
        return 125
    lim = max(1, int(math.floor(remaining)))

    def pre():
        resource.setrlimit(resource.RLIMIT_CPU, (lim, lim + 1))

    env = dict(os.environ, EIM_CPU_REMAINING_S="%.3f" % remaining)
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    t0 = time.time()
    rc = subprocess.call(cmd, preexec_fn=pre, env=env)
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = (r1.ru_utime - r0.ru_utime) + (r1.ru_stime - r0.ru_stime)
    led["runs"].append({"label": a.label, "cmd": " ".join(cmd)[:300], "rc": rc, "cpu_s": round(cpu, 3),
                        "wall_s": round(time.time() - t0, 2), "limit_s": lim,
                        "status": "COMPLETED" if rc == 0 else ("CPU_LIMIT" if rc in (-24, -9, 152, 137) else "FAILED_rc%d" % rc),
                        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    led["used_cpu_hours"] = round(used_s(led) / 3600.0, 6)
    os.makedirs(os.path.dirname(os.path.abspath(a.ledger)), exist_ok=True)
    tmp = a.ledger + ".tmp"
    with open(tmp, "w") as f:
        json.dump(led, f, indent=1)
    os.replace(tmp, a.ledger)
    return rc


if __name__ == "__main__":
    sys.exit(main())
