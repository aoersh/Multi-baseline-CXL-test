#!/usr/bin/env python3
"""Is the Gen4 device slow because the link is narrow, or because the device
is at its service limit?

The paper's §4.4 currently says this cannot be answered, because the only
multi-core bandwidth numbers available were unreliable. The CXL PMU closes
that gap: it is a device-scoped counter covering traffic on that device from
every CPU, so aggregate access rate (measured by the probe) and device-side
work (measured by the counter) become independent quantities.

Three steps:
  calibrate  attribution (does mem0's counter move when only mem1 is used?),
             granularity (counts per 64 B access), and window scoping.
  sweep      for each negotiated rate and thread count, measure probe access
             rate and device counters over the same window.
  report     link-limited and device-limited predict different shapes; print
             the discriminating quantities.

Run as root:  sudo python3 -I saturate.py --stage all --out runs/sat-<stamp>
"""
import argparse, json, os, re, signal, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLANB = ROOT.parent / 'planB-20261124'
sys.path.insert(0, str(PLANB))
import campaign as C            # retrain, knobs, device map

MC = C.MC
READER = ROOT / 'cxlcount'
SAMPLE_N = 200_000_000          # at the slowest per-probe rate seen (T=16,
                                # ~9.5 M/s) this is 21 s, so every probe is
                                # still running through warm-up + window. At
                                # 60M the 16-thread probes ended inside the
                                # window and the counters under-read by 40%.
WARMUP_S = 2.0
WINDOW_S = 2.5
THREADS = [1, 2, 4, 8, 16]
# Probe CPUs available on the device's own socket. campaign.py's pool stops at
# the 16 hardware threads the kernel gave it (15 physical cores plus one SMT
# sibling of the probe CPU); a socket has 32, so extending the pool with the
# remaining siblings lets T go past 16. The first 16 entries are byte-identical
# to campaign.py's pool, so every T <= 16 cell is unchanged and only the new
# points carry SMT sharing. Beyond 16, probes share physical cores, so the
# discriminator is aggregate access rate and ddr_casrd/s, not per-probe rate.
POOL = {
    'mem0': list(range(1, 16)) + [32] + list(range(33, 48)),   # 1-15, 32, 33-47
    'mem1': list(range(17, 32)) + list(range(48, 64)),         # 17-31, 48-63
}
SIBLING_MOD = 32                 # sibling pairs are c and c+32 on this box
DEVNAMES = ['mem1', 'mem0']
OUT = None
PMUMAP = {}


def probe_cpus(dev, nthreads):
    pool = POOL[dev['name']]
    if nthreads > len(pool):
        raise SystemExit(f'{dev["name"]}: {nthreads} probes requested, '
                         f'pool has {len(pool)}')
    return pool[:nthreads]


def physical_cores(cpus):
    return len({c % SIBLING_MOD for c in cpus})


def log(m):
    line = f'{time.strftime("%H:%M:%S")} {m}'
    print(line, flush=True)
    with open(OUT / 'sat.log', 'a') as f:
        f.write(line + '\n')


def emit(rec):
    rec['ts'] = time.time()
    with open(OUT / 'results.jsonl', 'a') as f:
        f.write(json.dumps(rec) + '\n')


def read_counters(secs=WINDOW_S):
    p = subprocess.run([str(READER), str(secs)], capture_output=True, text=True)
    out = {}
    for line in p.stdout.splitlines():
        f = line.split()
        if len(f) == 4:
            out[(f[0], f[1])] = {'count': int(f[2]), 'rate': float(f[3])}
    if not out:
        log(f'FATAL counter reader returned nothing: {p.stderr.strip()}')
    return out


def pmu_map():
    """Device name -> PMU event-source name, resolved from the PCI address.

    The CXL memdev numbering, and therefore the PMU instance name, is not
    stable across boots. On one boot the kernel's mem0 was the node-2 device;
    on another it was the node-3 device. Keying on the instance name silently
    attributes one device's traffic to the other, which is exactly the error
    this experiment exists to avoid. Resolve through the PCI address that the
    pmu_memX.Y device hangs under, and record the result in every session.
    """
    out = {}
    for p in Path('/sys/bus/cxl/devices').glob('pmu_mem*'):
        try:
            pci = str(p.resolve()).split('/')[-2]
        except OSError:
            continue
        for d in C.DEVICES:
            if pci == d['ep']:
                out[d['name']] = p.name.replace('pmu_', 'cxl_pmu_')
    return out


def run_probes(dev, nthreads, tag, samples=SAMPLE_N):
    """Start nthreads independent K=8 probes bound to the device's socket."""
    cpus = probe_cpus(dev, nthreads)
    procs = []
    for c in cpus:
        d = OUT / 'micro' / f'{tag}-cpu{c}'
        d.mkdir(parents=True, exist_ok=True)
        fh = open(d / 'stdout.txt', 'w')
        procs.append((subprocess.Popen(
            ['numactl', f'--physcpubind={c}', f'--membind={dev["node"]}',
             str(MC), '--size-mb', '1024', '--stride', '64', '--k', '8',
             '--samples', str(samples), '--label', str(d / 'mc')],
            stdout=fh, stderr=subprocess.STDOUT), fh, d))
    return procs


def stop_probes(procs):
    """Collect only this cell's probes; an earlier cell's output must not be
    counted twice.

    liveness must be sampled for every probe *before* any of them is waited
    on: wait() blocks until that probe exits, so polling inside the same loop
    reports 1 for any cell whose probes finish in launch order.
    """
    rates, lat = [], []
    alive = sum(1 for p, _, _ in procs if p.poll() is None)
    for p, fh, d in procs:
        try:
            p.wait(timeout=180)
        except subprocess.TimeoutExpired:
            p.kill()
        fh.close()
    for _, _, d in procs:
        t = (d / 'stdout.txt').read_text()
        m = re.search(r'accesses_per_second ([\d.]+)', t)
        n = re.search(r'ns_per_access ([\d.]+)', t)
        if m:
            rates.append(float(m.group(1)))
        if n:
            lat.append(float(n.group(1)))
    return rates, lat, alive


def cell(dev, rate_label, nthreads):
    """One measurement: T probes running, counters read over the same window."""
    tag = f'{dev["name"]}-{rate_label}-t{nthreads}'
    cpus = probe_cpus(dev, nthreads)
    procs = run_probes(dev, nthreads, tag)
    time.sleep(WARMUP_S)
    counters = read_counters(WINDOW_S)
    rates, lat, alive = stop_probes(procs)
    agg = sum(rates) if rates else 0.0
    rec = {'kind': 'sweep', 'device': dev['name'], 'node': dev['node'],
           'rate': rate_label, 'threads': nthreads, 'tag': tag,
           'cpus': cpus, 'physical_cores': physical_cores(cpus),
           'probe_rates': rates, 'aggregate_access_per_s': agg,
           'probes_alive_at_window_end': alive,
           'ns_per_access': sum(lat) / len(lat) if lat else None,
           'counters': {f'{k[0]}|{k[1]}': v for k, v in counters.items()},
           'window_s': WINDOW_S, 'samples_per_thread': SAMPLE_N}
    if alive == 0:
        log(f'WARN {tag}: no probe was still running when the window closed')
    pm = PMUMAP
    rec['pmu_map'] = pm
    for name in ('mem0', 'mem1'):
        inst = pm.get(name)
        if not inst:
            continue
        rd = counters.get((inst, 'm2s_req_memrd'), {}).get('rate')
        cas = counters.get((inst, 'ddr_casrd'), {}).get('rate')
        if rd is not None:
            rec[f'{name}_req_per_s'] = rd
            rec[f'{name}_line_gbps'] = rd * 64 / 1e9
        if cas is not None:
            rec[f'{name}_ddr_casrd_per_s'] = cas
    emit(rec)
    log(f'{rec["device"]:5} {rate_label:5} T={nthreads:2d} '
        f'probe={agg*1e-6:.2f} M/s '
        f'm2s_mem0={rec.get("mem0_line_gbps", 0):.2f} GB/s '
        f'm2s_mem1={rec.get("mem1_line_gbps", 0):.2f} GB/s')
    return rec


def calibrate():
    """Attribution, granularity and window scoping, on the current link state."""
    log('calibration: attribution and granularity (256 MB ring, 2 M accesses)')
    for dev in C.DEVICES:
        d = OUT / 'calib' / dev['name']
        d.mkdir(parents=True, exist_ok=True)
        # multiprocess reader alongside a single-thread probe
        p = subprocess.Popen(['numactl', f'--physcpubind={dev["probe"]}',
                              f'--membind={dev["node"]}', str(MC),
                              '--size-mb', '256', '--stride', '64', '--k', '1',
                              '--samples', '2000000', '--label', str(d / 'mc')],
                             stdout=open(d / 'stdout.txt', 'w'),
                             stderr=subprocess.STDOUT)
        time.sleep(0.5)
        counters = read_counters(2.0)
        p.wait(timeout=120)
        txt = (d / 'stdout.txt').read_text()
        acc = re.search(r'total_accesses (\d+)', txt)
        acc = int(acc.group(1)) if acc else 0
        rec = {'kind': 'calib', 'device': dev['name'], 'node': dev['node'],
               'accesses': acc, 'pmu_map': PMUMAP,
               'counters': {f'{k[0]}|{k[1]}': v for k, v in counters.items()}}
        emit(rec)
        log(f'  probe on {dev["name"]} (node {dev["node"]}); counters:')
        for inst, ev in [('cxl_pmu_mem0.0', 'm2s_req_memrd'),
                         ('cxl_pmu_mem1.0', 'm2s_req_memrd')]:
            rd = counters.get((inst, ev), {}).get('rate') or 0
            who = next((n for n, i in PMUMAP.items() if i == inst), '?')
            log(f'     {inst} (= {who}): {rd:>12.0f}/s')


def sweep():
    """Thread sweep per (device, rate)."""
    rng = random_order()
    for dev_name in DEVNAMES:
        dev = next(d for d in C.DEVICES if d['name'] == dev_name)
        for label, enc, gt in rng:
            C.force_rate(dev, enc, gt)
            time.sleep(1)
            for t in THREADS:
                cell(dev, label, t)


def random_order():
    import random
    r = list(C.RATES)
    random.shuffle(r)
    return r


def main():
    global OUT, THREADS, PMUMAP, DEVNAMES
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', choices=['calibrate', 'sweep', 'all'], default='all')
    ap.add_argument('--out', required=True)
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--threads', default=','.join(map(str, THREADS)))
    ap.add_argument('--devices', default=','.join(DEVNAMES))
    a = ap.parse_args()
    THREADS = [int(x) for x in a.threads.split(',')]
    DEVNAMES = [x for x in a.devices.split(',') if x]
    OUT = Path(a.out).resolve()
    (OUT / 'micro').mkdir(parents=True, exist_ok=True)
    C.RUNDIR = OUT          # campaign's log() writes into RUNDIR
    PMUMAP = pmu_map()
    log('PMU instance -> device, resolved from PCI address: '
        + json.dumps(PMUMAP, sort_keys=True))
    if len(PMUMAP) != len(C.DEVICES):
        log('FATAL could not resolve every PMU instance; counters would be '
            'attributed to the wrong device')
    if a.dry:
        C.DRY = True
    elif os.geteuid() != 0:
        sys.exit('must run as root (setpci + perf counters)')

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
        if a.stage in ('calibrate', 'all'):
            calibrate()
        if a.stage in ('sweep', 'all'):
            sweep()
        emit({'kind': 'end', 'snapshot': C.snapshot()})
    finally:
        C.restore_all()


if __name__ == '__main__':
    main()
