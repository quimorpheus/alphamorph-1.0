#!/bin/bash
# Supervisor tests (RESOURCE-POLICY §4.6 subset; synthetic burners only, a few CPU-seconds each). Usage: test_eim_job.sh WORKDIR
set -u
W=$1; mkdir -p $W; cd $W; rm -rf t*-stage t*-pub led*.jsonl
J=$(dirname $0)/eim_job.py; PY=python3; M=eimtestmarker$$
res() { echo "$1 => $2"; }
last() { tail -1 $1 | python3 -c "import json,sys;d=json.load(sys.stdin);print(d.get('disposition'),d.get('cpu_s'),d.get('charged_cpu_s'),d.get('state'))"; }
survivors() { pgrep -f "$M" | wc -l | tr -d ' '; }
# T1 normal job: published, measured CPU
$PY $J --job t1$$ --ledger led.jsonl --stage t1-stage --publish t1-pub --ceiling-cpu-s 30 --allowance-cpu-s 20 -- $PY -c "s=sum(range(3*10**7)); open('out.txt','w').write(str(s))" >/dev/null; rc=$?
res T1 "rc=$rc published=$([ -d t1-pub ] && echo yes || echo no) $(last led.jsonl)"
# T2 runaway single process: cumulative stop at ceiling - reserve
$PY $J --job t2$$ --ledger led.jsonl --stage t2-stage --publish t2-pub --ceiling-cpu-s 4 --allowance-cpu-s 2 -- $PY -c "
import time
while True: pass  # $M" >/dev/null; rc=$?
res T2 "rc=$rc published=$([ -d t2-pub ] && echo yes || echo no) $(last led.jsonl) survivors=$(survivors)"
# T3 several busy children + one that double-forks with setsid: all counted, all killed
$PY $J --job t3$$ --ledger led.jsonl --stage t3-stage --publish t3-pub --ceiling-cpu-s 4 --allowance-cpu-s 2 -- /bin/sh -c "
python3 -c 'while True: pass  # $M' & python3 -c 'while True: pass  # $M' & setsid sh -c \"nohup python3 -c 'while True: pass  # $M' >/dev/null 2>&1 &\"; wait" >/dev/null; rc=$?
sleep 1; res T3 "rc=$rc published=$([ -d t3-pub ] && echo yes || echo no) $(last led.jsonl) survivors=$(survivors)"
# T4 supervisor killed mid-job: RuntimeMaxSec (= ceiling/quota) still stops the unit; ledger keeps the RESERVED charge
$PY $J --job t4$$ --ledger led4.jsonl --stage t4-stage --publish t4-pub --ceiling-cpu-s 5 --allowance-cpu-s 2 -- $PY -c "
while True: pass  # $M" >/dev/null & SUP=$!; sleep 2; kill -9 $SUP; sleep 7
U=eimjob-t4$$.service; cpu=$(systemctl --user show $U -p CPUUsageNSec --value); st=$(systemctl --user show $U -p Result --value)
res T4 "unit result=$st cpu_s=$(python3 -c "print(round(int('$cpu' or 0)/1e9,2))") ledger_last_state=$(last led4.jsonl) published=$([ -d t4-pub ] && echo yes || echo no) survivors=$(survivors)"
systemctl --user stop $U >/dev/null 2>&1; systemctl --user reset-failed $U >/dev/null 2>&1
# T5 memory above MemoryMax: killed by the kernel, not published
$PY $J --job t5$$ --ledger led.jsonl --stage t5-stage --publish t5-pub --ceiling-cpu-s 20 --allowance-cpu-s 10 --mem-mb 64 -- $PY -c "x=bytearray(300*1024*1024); x[::4096]=b'1'*len(x[::4096])" >/dev/null; rc=$?
res T5 "rc=$rc published=$([ -d t5-pub ] && echo yes || echo no) $(last led.jsonl)"
# T6 two concurrent jobs: no ledger line lost
$PY $J --job t6a$$ --ledger led6.jsonl --stage t6a-stage --publish t6a-pub --ceiling-cpu-s 20 --allowance-cpu-s 10 -- $PY -c "sum(range(10**7))" >/dev/null &
$PY $J --job t6b$$ --ledger led6.jsonl --stage t6b-stage --publish t6b-pub --ceiling-cpu-s 20 --allowance-cpu-s 10 -- $PY -c "sum(range(10**7))" >/dev/null; wait
res T6 "ledger lines=$(wc -l < led6.jsonl) (expect 4) finals=$(grep -c FINAL led6.jsonl)"
# T7 job that fails (exit 2): not published, disposition names it
$PY $J --job t7$$ --ledger led.jsonl --stage t7-stage --publish t7-pub --ceiling-cpu-s 20 --allowance-cpu-s 10 -- $PY -c "import sys; sys.exit(2)" >/dev/null; rc=$?
res T7 "rc=$rc published=$([ -d t7-pub ] && echo yes || echo no) $(last led.jsonl)"
pkill -f "$M" 2>/dev/null; true
