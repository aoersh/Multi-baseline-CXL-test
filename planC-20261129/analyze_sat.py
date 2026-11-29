#!/usr/bin/env python3
"""Discriminate link-limited from device-limited from the saturation sweep.

Both hypotheses predict that latency rises with load. They differ in what
saturates:

  link-limited    m2s_req_memrd/s plateaus at the link's deliverable line
                  rate, which differs between Gen5 and Gen4, while the
                  device-side DDR read rate stays below any ceiling.
  device-limited  ddr_casrd/s plateaus, and the plateau is the same at every
                  negotiated rate, because the device is the constraint.

The probe's aggregate access rate is reported alongside as an independent
check: it must agree with the counter-derived rate if the counters are scoped
correctly.
"""
import argparse, json, statistics as st
from collections import defaultdict
from pathlib import Path

NOMINAL = {'gen5': 31.5, 'gen4': 15.75, 'gen3': 7.9}   # GB/s, per direction, x8
LINE = 64


def load(paths):
    recs = []
    for p in paths:
        for line in (Path(p) / 'results.jsonl').read_text().splitlines():
            r = json.loads(line)
            if r['kind'] in ('sweep', 'calib'):
                recs.append(r)
    return recs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+')
    a = ap.parse_args()
    recs = load(a.runs)
    calib = [r for r in recs if r['kind'] == 'calib']
    sw = [r for r in recs if r['kind'] == 'sweep']
    if not sw:
        raise SystemExit('no sweep records')

    if calib:
        print('== calibration: attribution (does the other device move?) ==')
        for r in calib:
            c = r['counters']
            def g(dev, ev):
                return c.get(f'cxl_pmu_{dev}.0|{ev}', {}).get('rate', 0)
            print(f'  probe on {r["device"]}: '
                  f'mem0 m2s={g("mem0","m2s_req_memrd"):>12.0f}/s ddr_casrd={g("mem0","ddr_casrd"):>10.0f}/s | '
                  f'mem1 m2s={g("mem1","m2s_req_memrd"):>12.0f}/s ddr_casrd={g("mem1","ddr_casrd"):>10.0f}/s')

    print('\n== sweep: aggregate access rate and device-side work ==')
    print(f'{"dev":5} {"rate":5} {"T":>3} {"probe M/s":>10} {"link GB/s":>10} '
          f'{"util%":>6} {"ddr_casrd/s":>13} {"probe/counter":>14}')
    for r in sorted(sw, key=lambda x: (x['device'], x['rate'], x['threads'])):
        dev = r['device']
        link = r.get(f'{dev}_line_gbps')
        ddr = r.get(f'{dev}_ddr_casrd_per_s')
        probe_lines = r['aggregate_access_per_s'] / 1e6
        util = 100 * link / NOMINAL[r['rate']] if link else float('nan')
        ratio = (probe_lines / (r.get(f'{dev}_req_per_s', 0) / 1e6)
                 if r.get(f'{dev}_req_per_s') else float('nan'))
        print(f'{dev:5} {r["rate"]:5} {r["threads"]:3d} {probe_lines:10.2f} '
              f'{link if link else 0:10.2f} {util:6.1f} '
              f'{ddr if ddr else 0:13.0f} {ratio:14.2f}')

    print('\n== the discriminator: does the same load produce the same device work? ==')
    by = defaultdict(dict)
    for r in sw:
        by[(r['device'], r['threads'])][r['rate']] = r
    for (dev, t) in sorted(by):
        row = by[(dev, t)]
        cells = []
        for rt in ('gen5', 'gen4', 'gen3'):
            r = row.get(rt)
            if not r:
                continue
            cells.append(f'{rt}: link={r.get(f"{dev}_line_gbps", 0):.1f}GB/s '
                         f'ddr={r.get(f"{dev}_ddr_casrd_per_s", 0)/1e6:.0f}M/s '
                         f'lat={r.get("ns_per_access") or 0:.0f}ns')
        print(f'  {dev:5} T={t:2d}  ' + '  '.join(cells))

    print('\n== link ceiling check ==')
    print('  A link-limited device cannot exceed its negotiated line rate;')
    print('  a device-limited one shows the same ddr rate at every link rate.')
    for dev in sorted({r['device'] for r in sw}):
        top = max((r for r in sw if r['device'] == dev),
                  key=lambda r: r.get(f'{dev}_line_gbps', 0))
        print(f'  {dev}: max observed link {top.get(f"{dev}_line_gbps", 0):.2f} GB/s '
              f'at {top["rate"]} T={top["threads"]}; '
              f'ddr {top.get(f"{dev}_ddr_casrd_per_s", 0)/1e6:.1f} M/s')


if __name__ == '__main__':
    main()
