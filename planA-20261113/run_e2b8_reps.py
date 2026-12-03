#!/usr/bin/env python3
"""Extend the 8-thread gap measurement of §4.2 from n=3 to n=N.

The platform's natural Gen4 degradation cleared on the reboot of 2026-12-03, so
both devices now train at Gen5 and the accidental 16-vs-32 GT/s contrast of the
original E2b run no longer exists. This script restores the paper's measurement
condition by forcing mem0's upstream port to Gen4 for the duration, runs the
same cell the paper reports (K = 8 probe, eight competing MLC threads on the
device's own socket) N times per device, and restores both links on exit.

It measures latency only: the device read counts that the original §4.2 table
reports are already established for that design, and this run adds repetitions
of the gap, not a new load-matching argument.

Preconditions:
  - CXL memory online for nodes 2 and 3 (this boot has memhp_default_state=offline):
        sudo daxctl online-memory dax0.0
        sudo daxctl online-memory dax9.0
    The script checks and refuses if either node has no memory.
  - run as root (setpci + governor/uncore pinning).

Usage:
    sudo python3 -I run_e2b8_reps.py --reps 6 --out runs/e2b8-$(date +%Y%m%d-%H%M)
    ./analyze_e2b8.py runs/e2b8-*
"""
import argparse, csv, json, os, re, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))                    # -I does not prepend the script dir
sys.path.insert(0, str(ROOT.parent / 'planB-20261124'))
import campaign as C                     # retrain, knobs, device map
import run_e2b_scaling as E              # start_load / stop / parse / DEVICES

OUT = None
LOAD_THREADS = 8


def node_has_memory(node):
    p = Path(f'/sys/devices/system/node/node{node}/meminfo')
    if not p.exists():
        return 0
    for line in p.read_text().splitlines():
        if 'MemTotal' in line:
            return int(line.split()[3]) * 1024        # kB -> bytes
    return 0


def log(msg):
    line = f'{time.strftime("%H:%M:%S")} {msg}'
    print(line, flush=True)
    with open(OUT / 'e2b8.log', 'a') as f:
        f.write(line + '\n')


def cell(dev_name, cpu, node, pool, rep):
    """One K=8, eight-load-thread measurement, multichase timed directly."""
    cpus = pool[:LOAD_THREADS]
    tag = f'e2b8-{dev_name}-load8-r{rep}'
    d = OUT / tag
    d.mkdir(exist_ok=True)
    lp = lf = None
    try:
        lp, lf = E.start_load(node, cpus, d)
        p = subprocess.run(
            ['numactl', f'--physcpubind={cpu}', f'--membind={node}',
             str(E.MC), '--size-mb', '4096', '--stride', '64', '--k', '8',
             '--samples', '943718', '--label', str(d / 'mc')],
            capture_output=True, text=True, timeout=1200)
        (d / 'stdout.txt').write_text(p.stdout + p.stderr)
    finally:
        E.stop(lp, lf)
    summ, _ = E.parse(p.stdout)
    return {
        'cell': tag, 'device': dev_name, 'node': node, 'load_threads': LOAD_THREADS,
        'rep': rep, 'k': 8,
        'ns_per_access': float(summ.get('ns_per_access', 'nan')),
        'mean_round_ns': float(summ.get('mean_round_ns', 'nan')),
        'accesses_per_second': float(summ.get('accesses_per_second', 'nan')),
    }


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument('--reps', type=int, default=6)
    ap.add_argument('--out', required=True)
    ap.add_argument('--force-mem0-gen4', action='store_true', default=True,
                    help='restore the paper condition (mem0 at Gen4); default on')
    ap.add_argument('--no-force', dest='force_mem0_gen4', action='store_false')
    a = ap.parse_args()

    if os.geteuid() != 0:
        sys.exit('must run as root (setpci + knobs)')
    for n in (2, 3):
        mb = node_has_memory(n)
        if mb < 8 * 2**30:
            sys.exit(f'node {n} has {mb/2**30:.1f} GiB; online the CXL memory first:\n'
                     '  sudo daxctl online-memory dax0.0   # -> node 2\n'
                     '  sudo daxctl online-memory dax9.0   # -> node 3')

    OUT = Path(a.out).resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    C.RUNDIR = OUT
    (OUT / 'params.json').write_text(json.dumps({'args': vars(a)}, indent=1))

    def bye(*_):
        try:
            C.restore_all()
        finally:
            sys.exit(1)
    signal.signal(signal.SIGTERM, bye)

    try:
        C.set_knobs()
        mem0 = next(d for d in C.DEVICES if d['name'] == 'mem0')
        if a.force_mem0_gen4:
            C.force_rate(mem0, 4, 16.0)              # upstream port -> Gen4
            time.sleep(1)
            log(f'mem0 forced: {C.both_speed(mem0):.1f} GT/s x{C.both_width(mem0)}')
        log('links: ' + json.dumps({d['name']: [C.both_speed(d), C.both_width(d)]
                                    for d in C.DEVICES}))
        rows = []
        for rep in range(1, a.reps + 1):
            for name, cpu, node, pool in E.DEVICES:
                rec = cell(name, cpu, node, pool, rep)
                rows.append(rec)
                log(f"{rec['cell']:24s} {rec['ns_per_access']:8.1f} ns/acc")
        with (OUT / 'results.csv').open('w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=sorted({k for r in rows for k in r}))
            w.writeheader()
            w.writerows(rows)
        log(f'wrote {OUT / "results.csv"} ({len(rows)} rows)')
    finally:
        C.restore_all()
        log('links restored: ' + json.dumps(
            {d['name']: [C.both_speed(d), C.both_width(d)] for d in C.DEVICES}))


if __name__ == '__main__':
    main()
