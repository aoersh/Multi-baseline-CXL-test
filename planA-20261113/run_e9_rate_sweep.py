#!/usr/bin/env python3
"""E9: sweep the CXL link rate over five levels to identify the mechanism.

E8 established the causal effect and pinned a model:

    L = C + P * r          r = 1 at Gen5, 2 at Gen4
    Gen5:  C +   P = 406.2 ns
    Gen4:  C + 2*P = 463.1 ns
    => P = 56.9 ns, C = 349.3 ns

P is the component that scales with link rate. Serialisation time for a 64 B
line differs by only 2.03 ns between Gen4 and Gen5, so P is ~28x larger than a
payload-transfer explanation allows. This experiment asks what P actually is.

If P is a fixed number of link-clock periods (flit-based pipeline, credit
round-trip, PHY latency), latency should scale as 1/rate:

    Gen3 (8 GT/s,  r=4):  349.3 + 4*56.9  =  576.9 ns
    Gen2 (5 GT/s,  r=8):  349.3 + 8*56.9  =  804.5 ns
    Gen1 (2.5 GT/s, r=16): 349.3 + 16*56.9 = 1259.7 ns

If instead the excess saturates or steps, P is not flit-time cumulative and the
mechanism is elsewhere (e.g. a PHY mode change at a particular rate).

Device PMU counters are collected alongside each cell, so that per-access event
counts (requests, completions, DDR commands) can be compared across rates:
if the device does identical work at every rate, the excess is link-side.

Run as root:  sudo python3 -I run_e9_rate_sweep.py --reps 2
"""
import argparse
import csv
import json
import os
import signal
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MC = ROOT / 'multichase'
MLC = Path('/home/hjy/projects/HotPageScheduling/third_party/intel-mlc/Linux/mlc')
TSC_GHZ = 2.3

PORT = '0000:b3:02.0'
ENDPOINT = '0000:b4:00.0'
MEMNODE = 3
PROBE_CPU = 16
LOAD_CPUS = '17,18,19,20'

LNKCTL = 'CAP_EXP+10.w'
LNKCTL2 = 'CAP_EXP+30.w'
RETRAIN = 0x20
HASD = 0x0400

# (label, Target Link Speed encoding, GT/s, predicted ns from the model)
SPEEDS = [
    ('gen5', 5, 32.0, 406.2),
    ('gen4', 4, 16.0, 463.1),
    ('gen3', 3, 8.0, 576.9),
    ('gen2', 2, 5.0, 804.5),
    ('gen1', 1, 2.5, 1259.7),
]

PMU = ('cxl_pmu_mem1.0/clock_ticks/,cxl_pmu_mem1.0/ddr_casrd/,'
       'cxl_pmu_mem1.0/m2s_req_memrd/,cxl_pmu_mem1.0/s2m_ndr_cmp/')


def sh(cmd, check=False):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f'{" ".join(cmd)}: {p.stderr.strip()}')
    return p.stdout.strip()


def read_reg(bdf, reg):
    out = sh(['setpci', '-s', bdf, reg])
    return int(out, 16) if out else None


def write_reg(bdf, reg, value):
    sh(['setpci', '-s', bdf, f'{reg}={value:04x}'], check=True)


def link_speed(bdf):
    try:
        return open(f'/sys/bus/pci/devices/{bdf}/current_link_speed').read().strip()
    except OSError:
        return None


def node_present():
    return os.path.exists(f'/sys/devices/system/node/node{MEMNODE}/meminfo')


class LinkController:
    def __init__(self, port):
        self.port = port
        self.orig_lnkctl = None
        self.orig_lnkctl2 = None

    def capture(self):
        self.orig_lnkctl = read_reg(self.port, LNKCTL)
        self.orig_lnkctl2 = read_reg(self.port, LNKCTL2)
        if self.orig_lnkctl is None or self.orig_lnkctl2 is None:
            raise RuntimeError(f'cannot read link registers from {self.port}')
        return self.orig_lnkctl, self.orig_lnkctl2

    def _wait_both(self, want_gt, timeout):
        """A link is only at a rate when both ends agree."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            up, dn = link_speed(self.port), link_speed(ENDPOINT)
            if up and dn and up.startswith(want_gt) and dn.startswith(want_gt):
                return True
            time.sleep(0.25)
        return False

    def force(self, enc, gt, timeout=20):
        lc2 = (self.orig_lnkctl2 & ~0x000F) | enc | HASD
        write_reg(self.port, LNKCTL2, lc2)
        write_reg(self.port, LNKCTL, self.orig_lnkctl | RETRAIN)
        ok = self._wait_both(f'{gt:.1f}', timeout)
        return ok, link_speed(self.port), link_speed(ENDPOINT)

    def restore(self):
        write_reg(self.port, LNKCTL2, self.orig_lnkctl2)
        write_reg(self.port, LNKCTL, self.orig_lnkctl | RETRAIN)
        self._wait_both('32.0', 20)


def parse_pmu(text):
    names = {'clock_ticks': 'clock_ticks', 'ddr_casrd': 'ddr_casrd',
             'm2s_req_memrd': 'm2s_req_memrd', 's2m_ndr_cmp': 's2m_ndr_cmp'}
    out = {}
    for line in text.splitlines():
        f = line.split()
        if len(f) < 2:
            continue
        raw = f[0].replace(',', '')
        if not raw.isdigit():
            continue
        for key, name in names.items():
            if f[1].endswith(f'{key}/'):
                out[name] = int(raw)
    return out


def run_cell(d, k, loaded):
    lp = lf = None
    try:
        if loaded:
            cfg = d / 'load.cfg'
            cfg.write_text(f'{LOAD_CPUS} R seq 256m dram {MEMNODE}\n')
            lf = (d / 'load.txt').open('w')
            lp = subprocess.Popen([str(MLC), '--loaded_latency', '-T', '-e',
                                   f'-o{cfg}', '-d0', '-t90'],
                                  stdout=lf, stderr=subprocess.STDOUT,
                                  preexec_fn=os.setsid)
            time.sleep(4.0)
        p = subprocess.run(['perf', 'stat', '-e', PMU, '--',
                            'numactl', f'--physcpubind={PROBE_CPU}',
                            f'--membind={MEMNODE}', str(MC),
                            '--size-mb', '4096', '--stride', '64',
                            '--k', str(k), '--samples', '943718',
                            '--label', str(d / 'mc')],
                           capture_output=True, text=True, timeout=900)
        (d / 'stdout.txt').write_text(p.stdout + p.stderr)
    finally:
        if lp:
            try:
                os.killpg(os.getpgid(lp.pid), signal.SIGTERM)
                lp.wait(timeout=8)
            except Exception:
                try:
                    os.killpg(os.getpgid(lp.pid), signal.SIGKILL)
                except Exception:
                    pass
        if lf:
            lf.close()


def stats(d):
    f = d / 'mc.lat.bin'
    if not f.exists():
        return None
    b = f.read_bytes()
    n = len(b) // 4
    r = struct.unpack(f'<{n}I', b[:n * 4])
    return sum(r) / n


def main():
    if os.geteuid() != 0:
        print('must run as root: sudo python3 -I run_e9_rate_sweep.py', file=sys.stderr)
        return 1

    ap = argparse.ArgumentParser()
    ap.add_argument('--reps', type=int, default=2)
    ap.add_argument('--ks', type=int, nargs='+', default=[1, 8, 32])
    a = ap.parse_args()

    outdir = ROOT / 'runs' / time.strftime('e9-%Y%m%d-%H%M%S')
    outdir.mkdir(parents=True, exist_ok=False)
    (outdir / 'meta.json').write_text(json.dumps({
        'start': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'reps': a.reps,
        'ks': a.ks, 'speeds': [{'label': l, 'gt': g, 'predicted_ns': p}
                               for l, _, g, p in SPEEDS],
        'purpose': 'link-rate sweep to identify the mechanism behind P',
    }, indent=2) + '\n')

    ctl = LinkController(PORT)
    orig_lc, orig_lc2 = ctl.capture()
    print(f'{PORT}: LnkCtl=0x{orig_lc:04x} LnkCtl2=0x{orig_lc2:04x} '
          f'current={link_speed(PORT)}')
    (outdir / 'link-original.txt').write_text(
        f'LnkCtl=0x{orig_lc:04x} LnkCtl2=0x{orig_lc2:04x}\n'
        f'port={link_speed(PORT)} endpoint={link_speed(ENDPOINT)}\n')

    rows = []
    try:
        for label, enc, gt, predicted in SPEEDS:
            ok, up, dn = ctl.force(enc, gt)
            print(f'\n[{label}] target {gt} GT/s -> port={up} endpoint={dn} '
                  f'{"" if ok else "(TRAIN FAILED)"}')
            if not ok:
                rows.append({'phase': label, 'target_gt': gt, 'trained': False,
                             'predicted_ns': predicted})
                ctl.restore()
                continue
            if not node_present():
                print(f'  node{MEMNODE} disappeared, restoring')
                rows.append({'phase': label, 'target_gt': gt, 'trained': True,
                             'node_present': False, 'predicted_ns': predicted})
                ctl.restore()
                continue
            for rep in range(1, a.reps + 1):
                for loaded in (False, True):
                    for k in a.ks:
                        tag = f'{label}-{"load" if loaded else "idle"}-k{k}-r{rep}'
                        d = outdir / tag
                        d.mkdir(exist_ok=True)
                        # Re-check the link has not drifted mid-phase.
                        cur = link_speed(PORT)
                        if not cur or not cur.startswith(f'{gt:.1f}'):
                            print(f'  {tag}: link drifted to {cur}, skipping')
                            continue
                        run_cell(d, k, loaded)
                        c = stats(d)
                        if c is None:
                            continue
                        text = (d / 'stdout.txt').read_text()
                        pmu = parse_pmu(text)
                        rec = {'cell': tag, 'phase': label, 'target_gt': gt,
                               'link_speed': cur, 'loaded': loaded, 'k': k,
                               'rep': rep, 'trained': True,
                               'node_present': True,
                               'ns_per_access': c / TSC_GHZ / k,
                               'predicted_ns': predicted,
                               **pmu}
                        rows.append(rec)
                        print(f"  {tag:26s} {rec['ns_per_access']:8.1f} ns/acc "
                              f"(model {predicted:7.1f})", flush=True)
    finally:
        ctl.restore()
        print(f'\nrestored -> port={link_speed(PORT)} '
              f'endpoint={link_speed(ENDPOINT)}')
        (outdir / 'link-restored.txt').write_text(
            f'port={link_speed(PORT)} endpoint={link_speed(ENDPOINT)}\n'
            f'node{MEMNODE} present={node_present()}\n')
        with (outdir / 'results.csv').open('w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=sorted({k for r in rows for k in r}))
            w.writeheader()
            w.writerows(rows)
        print(f'results: {outdir}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
