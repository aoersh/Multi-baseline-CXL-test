#!/usr/bin/env python3
"""N1b: streaming read bandwidth at each negotiated link rate.

Independent of the pointer-chase probe. The chase probe is bounded by the
core's load queue, so a plateau in its aggregate access rate cannot by itself
separate "the link delivers no more" from "the probe cannot ask for more".
A streaming reader has no such limit, so the two instruments disagree exactly
when the chase plateau is an instrument artefact.

For each device and negotiated rate this forces the rate with campaign.py's
retrain path, verifies the link width, and runs `bw` (planB-20261124/bw.c) at
several thread counts. Records the rate label the link actually trained to,
so a failed retrain is visible in the data rather than inferred.

Run as root (setpci retrain):
    sudo python3 -I bwsweep.py --out runs/n1b-$(date +%Y%m%d-%H%M)

Smoke test, current link state, no PCIe write:
    python3 -I bwsweep.py --dry --rates gen5 --devices mem1 --gb 1 \
        --threads 8 --out runs/dry-bw
"""
import argparse, json, os, re, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'planB-20261124'))
import campaign as C

BW = ROOT.parent / 'planB-20261124' / 'bw'

# Same supersets as saturate.py: the first 16 entries reproduce campaign.py's
# pool, the rest add the socket's SMT siblings.
POOL = {
    'mem0': list(range(1, 16)) + [32] + list(range(33, 48)),
    'mem1': list(range(17, 32)) + list(range(48, 64)),
}
SIBLING_MOD = 32
NOMINAL = {'gen5': 31.5, 'gen4': 15.75, 'gen3': 7.9}      # GB/s, x8, per direction
# What the K=8 chase sweep measured at 16 probes (planC sat2-20261130-1349).
PROBE_CEILING = {'gen5': 22.02, 'gen4': 12.44, 'gen3': 6.66}

OUT = None


def log(msg):
    line = f'{time.strftime("%H:%M:%S")} {msg}'
    print(line, flush=True)
    with open(OUT / 'bw.log', 'a') as f:
        f.write(line + '\n')


def emit(rec):
    rec['ts'] = time.time()
    with open(OUT / 'results.jsonl', 'a') as f:
        f.write(json.dumps(rec) + '\n')


def run_bw(dev, nt, gb):
    cpus = POOL[dev['name']][:nt]
    env = dict(os.environ, OMP_NUM_THREADS=str(nt), OMP_PROC_BIND='true')
    p = subprocess.run(['numactl', f'--physcpubind={",".join(map(str, cpus))}',
                        f'--membind={dev["node"]}', str(BW), str(gb), str(nt)],
                       capture_output=True, text=True, timeout=900, env=env)
    m = re.search(r'BWRESULT gb=(\d+) seconds=([\d.]+) gbps=([\d.]+)', p.stdout)
    if not m:
        log(f'WARN {dev["name"]} T={nt}: no BWRESULT '
            f'stdout={p.stdout[-160:]!r} stderr={p.stderr[-160:]!r}')
        return None
    return {'gb': int(m.group(1)), 'seconds': float(m.group(2)),
            'gbps': float(m.group(3))}


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--devices', default='mem0,mem1')
    ap.add_argument('--rates', default='gen5,gen4,gen3')
    ap.add_argument('--threads', default='8,16,24')
    ap.add_argument('--gb', type=int, default=4)
    ap.add_argument('--reps', type=int, default=2,
                    help='repeats per (device, rate, threads) cell')
    ap.add_argument('--dry', action='store_true',
                    help='no PCIe write, no knob change; measures the current '
                         'link state only')
    a = ap.parse_args()

    C.DRY = a.dry
    if os.geteuid() != 0 and not a.dry:
        sys.exit('must run as root (setpci retrain)')
    if not BW.exists():
        sys.exit(f'{BW} missing: gcc -O2 -fopenmp -o {BW} {ROOT.parent / "planB-20261124/bw.c"}')

    OUT = Path(a.out).resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    C.RUNDIR = OUT                      # campaign.log() writes into RUNDIR
    (OUT / 'params.json').write_text(json.dumps({'args': vars(a),
                                                 'pool': POOL}, indent=1))

    want = {k: (enc, gt) for k, enc, gt in C.RATES}
    devs = [d for d in C.DEVICES if d['name'] in a.devices.split(',')]
    rates = a.rates.split(',')
    threads = [int(x) for x in a.threads.split(',')]

    def bye(*_):
        try:
            C.restore_all()
        finally:
            sys.exit(1)
    signal.signal(signal.SIGTERM, bye)

    try:
        if not a.dry:
            C.set_knobs()
        emit({'kind': 'start', 'snapshot': C.snapshot()})
        for d in devs:
            for label in rates:
                enc, gt = want[label]
                C.force_rate(d, enc, gt)
                time.sleep(1)
                trained, width = C.both_speed(d), C.both_width(d)
                log(f'{d["name"]} -> {label}: link {trained:.1f} GT/s x{width}')
                for nt in threads:
                    for rep in range(a.reps):
                        r = run_bw(d, nt, a.gb)
                        rec = {'kind': 'bw', 'device': d['name'],
                               'node': d['node'], 'rate': label, 'rep': rep,
                               'threads': nt,
                               'physical_cores': len({c % SIBLING_MOD
                                                      for c in POOL[d['name']][:nt]}),
                               'link_gt': trained, 'width': width,
                               'nominal_gbps': NOMINAL[label],
                               'probe_ceiling_gbps': PROBE_CEILING[label]}
                        if r:
                            rec.update(r)
                            rec['share_of_nominal'] = r['gbps'] / NOMINAL[label]
                            rec['ratio_to_probe_ceiling'] = r['gbps'] / PROBE_CEILING[label]
                        emit(rec)
                        if r:
                            log(f'  T={nt:2d} core={rec["physical_cores"]:2d} '
                                f'r{rep} {r["gbps"]:6.2f} GB/s  '
                                f'{100 * rec["share_of_nominal"]:3.0f}% nominal  '
                                f'{rec["ratio_to_probe_ceiling"]:.2f}x probe')
                        else:
                            log(f'  T={nt:2d} r{rep} FAILED')
        emit({'kind': 'end', 'snapshot': C.snapshot()})
    finally:
        C.restore_all()


if __name__ == '__main__':
    main()
