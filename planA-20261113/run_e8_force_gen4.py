#!/usr/bin/env python3
"""E8: force one CXL device to train at a lower link speed, then measure.

The paper's remaining confound is that the two devices differ in link speed
(16 vs 32 GT/s) *and* in physical identity. This experiment removes the second
half by changing the link speed of a single, unchanged device.

Target: the upstream port of mem1 (0000:b3:02.0), currently Gen5. Force it to
Gen4 (16 GT/s), measure, then restore. Same device, same slot, same root port,
same retimers, same traces -- only the negotiated rate differs.

Requires root (PCI config writes). Run via sudo.

  sudo python3 -I run_e8_force_gen4.py --reps 3

Safety:
  - The original Link Control / Link Control 2 values are captured first and
    restored on any exit path, including SIGINT and exceptions.
  - After every write the script polls current_link_speed and aborts the cell
    if the link did not land where expected.
  - Nothing is written to a CXL region or device memory; only two 16-bit PCIe
    capability registers on the upstream port.
"""
import argparse
import csv
import json
import os
import re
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

PORT = '0000:b3:02.0'      # upstream port of mem1 (node3, currently Gen5)
ENDPOINT = '0000:b4:00.0'
MEMNODE = 3
PROBE_CPU = 16
LOAD_CPUS = '17,18,19,20'

# PCIe capability register offsets
LNKCTL = 'CAP_EXP+10.w'
LNKCTL2 = 'CAP_EXP+30.w'

SPEED_16 = 4    # Target Link Speed encoding: 4 = 16.0 GT/s
SPEED_32 = 5    # 5 = 32.0 GT/s
RETRAIN = 0x20  # Link Control bit 5
HASD = 0x0400   # Link Control 2 bit 10: Hardware Autonomous Speed Disable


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


def link_width(bdf):
    try:
        return open(f'/sys/bus/pci/devices/{bdf}/current_link_width').read().strip()
    except OSError:
        return None


def speed_str(v):
    return {1: '2.5 GT/s', 2: '5.0 GT/s', 3: '8.0 GT/s',
            4: '16.0 GT/s', 5: '32.0 GT/s'}.get(v, f'<{v}>')


class LinkController:
    """Force a link to a target speed and guarantee restoration."""

    def __init__(self, port):
        self.port = port
        self.orig_lnkctl = None
        self.orig_lnkctl2 = None
        self.changed = False

    def capture(self):
        self.orig_lnkctl = read_reg(self.port, LNKCTL)
        self.orig_lnkctl2 = read_reg(self.port, LNKCTL2)
        if self.orig_lnkctl is None or self.orig_lnkctl2 is None:
            raise RuntimeError(f'cannot read link registers from {self.port}')
        return self.orig_lnkctl, self.orig_lnkctl2

    def force(self, speed, timeout=15):
        """Write Target Link Speed and retrain. Returns the resulting speed."""
        # Disable hardware-autonomous speed changes so the port does not
        # immediately revert, then set the target rate.
        lc2 = (self.orig_lnkctl2 & ~0x000F) | speed | HASD
        write_reg(self.port, LNKCTL2, lc2)
        self.changed = True
        # Retrain: set bit 5 of Link Control, preserving everything else.
        lc = self.orig_lnkctl | RETRAIN
        write_reg(self.port, LNKCTL, lc)
        return self.wait_for(speed_str(speed), timeout)

    def wait_for(self, want, timeout):
        """Wait until BOTH ends report the target speed.

        A link is only at a speed when both ends agree; checking the upstream
        port alone would report success while the endpoint was still retraining.
        """
        prefix = want.split()[0]
        deadline = time.time() + timeout
        while time.time() < deadline:
            up = link_speed(self.port)
            dn = link_speed(ENDPOINT)
            if up and dn and up.startswith(prefix) and dn.startswith(prefix):
                return up
            time.sleep(0.25)
        return link_speed(self.port)

    def both_ends(self):
        return link_speed(self.port), link_speed(ENDPOINT)

    def restore(self):
        if not self.changed or self.orig_lnkctl2 is None:
            return
        write_reg(self.port, LNKCTL2, self.orig_lnkctl2)
        write_reg(self.port, LNKCTL, self.orig_lnkctl | RETRAIN)
        self.wait_for('32.0', 15)


def run_case(d, k, loaded):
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
        p = subprocess.run(['numactl', f'--physcpubind={PROBE_CPU}',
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
        print('must run as root: sudo python3 -I run_e8_force_gen4.py', file=sys.stderr)
        return 1

    ap = argparse.ArgumentParser()
    ap.add_argument('--reps', type=int, default=3)
    ap.add_argument('--ks', type=int, nargs='+', default=[1, 8, 32])
    a = ap.parse_args()

    outdir = ROOT / 'runs' / time.strftime('e8-%Y%m%d-%H%M%S')
    outdir.mkdir(parents=True, exist_ok=False)

    ctl = LinkController(PORT)
    orig_lc, orig_lc2 = ctl.capture()
    print(f'port {PORT}')
    print(f'  Link Control   = 0x{orig_lc:04x}')
    print(f'  Link Control 2 = 0x{orig_lc2:04x} '
          f'(target {speed_str(orig_lc2 & 0xF)})')
    print(f'  current        = {link_speed(PORT)} x{link_width(PORT)}')
    print(f'  endpoint       = {link_speed(ENDPOINT)} x{link_width(ENDPOINT)}')

    (outdir / 'link-before.txt').write_text(
        f'{PORT} {link_speed(PORT)} x{link_width(PORT)}\n'
        f'{ENDPOINT} {link_speed(ENDPOINT)} x{link_width(ENDPOINT)}\n'
        f'LnkCtl=0x{orig_lc:04x} LnkCtl2=0x{orig_lc2:04x}\n')

    rows = []
    try:
        for phase, target in (('gen5-before', SPEED_32),
                              ('gen4-forced', SPEED_16),
                              ('gen5-after', SPEED_32)):
            if phase == 'gen5-before':
                got = link_speed(PORT)
            else:
                got = ctl.force(target)
                print(f'  forced -> {got}')
            want = '32.0' if target == SPEED_32 else '16.0'
            if not got or not got.startswith(want):
                print(f'  ABORT: link did not reach {want}, got {got}')
                break
            for rep in range(1, a.reps + 1):
                for loaded in (False, True):
                    for k in a.ks:
                        tag = f'{phase}-{"load" if loaded else "idle"}-k{k}-r{rep}'
                        d = outdir / tag
                        d.mkdir(exist_ok=True)
                        now = link_speed(PORT)
                        if not now or not now.startswith(want):
                            print(f'  {tag}: link drifted to {now}, skipping')
                            continue
                        run_case(d, k, loaded)
                        c = stats(d)
                        if c is None:
                            continue
                        rec = {'cell': tag, 'phase': phase,
                               'link_speed': now, 'loaded': loaded, 'k': k,
                               'rep': rep,
                               'ns_per_access': c / TSC_GHZ / k}
                        rows.append(rec)
                        print(f"  {tag:34s} {rec['ns_per_access']:8.1f} ns/acc",
                              flush=True)
    finally:
        ctl.restore()
        after = link_speed(PORT)
        print(f'  restored -> {after} x{link_width(PORT)}')
        (outdir / 'link-after.txt').write_text(
            f'{PORT} {after} x{link_width(PORT)}\n'
            f'{ENDPOINT} {link_speed(ENDPOINT)} x{link_width(ENDPOINT)}\n')
        with (outdir / 'results.csv').open('w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=sorted({k for r in rows for k in r}))
            w.writeheader()
            w.writerows(rows)
        print(f'results: {outdir}')

    return 0


if __name__ == '__main__':
    sys.exit(main())
