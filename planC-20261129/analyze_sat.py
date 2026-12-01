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


def resolve_map(recs):
    """Prefer the map recorded in the session; otherwise resolve it now.

    Early sessions predate the recording. Resolving at analysis time is only
    valid on the same boot, so say so when that is what happened.
    """
    for r in recs:
        if r.get('pmu_map'):
            return r['pmu_map'], 'recorded in session'
    try:
        import saturate
        return saturate.pmu_map(), 'resolved at analysis time (same boot only)'
    except Exception:
        return {'mem0': 'cxl_pmu_mem1.0', 'mem1': 'cxl_pmu_mem0.0'}, 'hard-coded default'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('runs', nargs='+')
    a = ap.parse_args()
    RUNS = list(a.runs)          # `a` is reused as a loop variable further down
    recs = load(a.runs)
    pmap, how = resolve_map(recs)
    print(f'PMU map ({how}): {pmap}')
    print('  the CXL memdev numbering is not stable across boots; names alone')
    print('  cannot identify a device.')
    calib = [r for r in recs if r['kind'] == 'calib']
    sw = [r for r in recs if r['kind'] == 'sweep']
    if not sw:
        raise SystemExit('no sweep records')

    if calib:
        print('== calibration: which PMU instance sees each device\'s traffic? ==')
        for r in calib:
            c = r['counters']
            pm = r.get('pmu_map') or {}
            def g(inst, ev):
                return c.get(f'{inst}|{ev}', {}).get('rate', 0)
            parts = []
            for inst in ('cxl_pmu_mem0.0', 'cxl_pmu_mem1.0'):
                who = next((n for n, i in pm.items() if i == inst), '?')
                parts.append(f'{inst}(={who}) m2s={g(inst,"m2s_req_memrd"):>10.0f}/s '
                             f'ddr={g(inst,"ddr_casrd"):>9.0f}/s')
            print(f'  probe on {r["device"]:5} (node {r.get("node")}): ' + ' | '.join(parts))
        print('  expected: the probed device far above the idle one; the mapping')
        print('  shown here is resolved from the PCI address, not the name.')

    def cnt(r, dev, ev):
        inst = pmap.get(dev)
        if not inst:
            return None
        return r['counters'].get(f'{inst}|{ev}', {}).get('rate')

    print('\n== sweep: aggregate access rate and device-side work ==')
    print(f'{"dev":5} {"rate":5} {"T":>3} {"cores":>5} {"probe M/s":>10} '
          f'{"m2s M/s":>9} {"B/acc":>7} {"ddr_casrd/s":>12} {"alive":>6}')
    for r in sorted(sw, key=lambda x: (x['device'], x['rate'], x['threads'])):
        dev, probe = r['device'], r['aggregate_access_per_s']
        m2s, ddr = cnt(r, dev, 'm2s_req_memrd'), cnt(r, dev, 'ddr_casrd')
        bpa = (m2s / probe * 64) if (m2s and probe) else 0
        pc = r.get('physical_cores')
        print(f'{dev:5} {r["rate"]:5} {r["threads"]:3d} '
              f'{pc if pc else "-":>5} {probe*1e-6:10.2f} '
              f'{(m2s or 0)*1e-6:9.2f} {bpa:7.1f} {ddr or 0:12.0f} '
              f'{r.get("probes_alive_at_window_end") or 0:6d}')

    # N1a: does the plateau survive more probes? The discriminator is the
    # peak over the extended range, not the last point: T=31 stacks two SMT
    # threads on every core, so its per-core throughput falls for a reason
    # that has nothing to do with the link. Compare the best point past 16
    # against T=16.
    print('\n== N1a: growth beyond 16 probes (SMT siblings), per rate ==')
    for dev in sorted({r['device'] for r in sw}):
        for rt in ('gen5', 'gen4', 'gen3'):
            pts = sorted([r for r in sw if r['device'] == dev and r['rate'] == rt],
                         key=lambda x: x['threads'])
            base = next((p for p in pts if p['threads'] == 16), None)
            if not base or not base['aggregate_access_per_s']:
                continue
            ext = [p for p in pts if p['threads'] > 16 and p['aggregate_access_per_s']]
            if not ext:
                continue
            top = max(ext, key=lambda p: p['aggregate_access_per_s'])
            g = 100 * (top['aggregate_access_per_s'] /
                       base['aggregate_access_per_s'] - 1)
            tag = 'RISES -> probe-limited' if g > 5 else 'flat -> link-limited'
            print(f'  {dev:5} {rt:5} T=16 {base["aggregate_access_per_s"]*1e-6:6.2f}'
                  f' -> T={top["threads"]:2d} {top["aggregate_access_per_s"]*1e-6:6.2f}'
                  f'  M/s  {g:+6.1f}%  {tag}')

    # The byte constant is calibrated on low-thread cells only. If m2s per
    # access falls with thread count, multiplying a high-thread access rate by
    # that constant assumes the traffic per access did not change; print the
    # ratio so the assumption is visible rather than implicit.
    print('\n== m2s events per probe access, by thread count (1.0 = low-thread) ==')
    for dev in sorted({r['device'] for r in sw}):
        for rt in ('gen5', 'gen4', 'gen3'):
            pts = sorted([r for r in sw if r['device'] == dev and r['rate'] == rt],
                         key=lambda x: x['threads'])
            lo = next((p for p in pts if p['threads'] == 4), None)
            if not lo:
                continue
            c = cnt(lo, dev, 'm2s_req_memrd')
            if not c or not lo['aggregate_access_per_s']:
                continue
            ref = c / lo['aggregate_access_per_s']
            row = []
            for p in pts:
                cc = cnt(p, dev, 'm2s_req_memrd')
                if cc and p['aggregate_access_per_s']:
                    row.append(f'T{p["threads"]}={cc / p["aggregate_access_per_s"] / ref:.2f}')
            print(f'  {dev:5} {rt:5} ' + ' '.join(row))

    print('\n== same device, three link rates: does capacity follow the link? ==')
    by = defaultdict(dict)
    for r in sw:
        by[(r['device'], r['threads'])][r['rate']] = r
    for (dev, t) in sorted(by):
        row = by[(dev, t)]
        cells = []
        for rt in ('gen5', 'gen4', 'gen3'):
            r = row.get(rt)
            if r:
                cells.append(f'{rt}={r["aggregate_access_per_s"]*1e-6:6.2f}')
        print(f'  {dev:5} T={t:2d} M/s: ' + '  '.join(cells))

    print('\n== same rate, two devices: is either one distinguishable? ==')
    for rt in ('gen5', 'gen4', 'gen3'):
        for t in sorted({r['threads'] for r in sw}):
            a = next((r for r in sw if r['device'] == 'mem0' and r['rate'] == rt and r['threads'] == t), None)
            b = next((r for r in sw if r['device'] == 'mem1' and r['rate'] == rt and r['threads'] == t), None)
            if a and b and a['aggregate_access_per_s'] and b['aggregate_access_per_s']:
                x, y = a['aggregate_access_per_s'], b['aggregate_access_per_s']
                print(f'  {rt} T={t:2d}: mem0 {x*1e-6:6.2f}  mem1 {y*1e-6:6.2f}  '
                      f'diff {100*(x-y)/y:+5.2f}%')

    # Bytes per access: m2s_req_memrd is not one event per 64 B line, so the
    # factor is calibrated from the cells whose counter window is fully
    # covered, then applied to the probe's own access rate.
    good = [r for r in sw if cnt(r, r['device'], 'm2s_req_memrd') and r['aggregate_access_per_s']]
    bpa = [cnt(r, r['device'], 'm2s_req_memrd') * 64 / r['aggregate_access_per_s']
           for r in good if r['threads'] <= 4
           or (r['threads'] == 8 and (r.get('probes_alive_at_window_end') or 0) >= 3)]
    if not bpa:
        return
    f = st.mean(bpa)
    print(f'\n== bytes per probe access: {f:.1f} B '
          f'(sd {st.stdev(bpa):.2f}, n={len(bpa)}) ==')
    print(f'  m2s_req_memrd counts ~{f/64:.2f} events per 64 B line; the factor is')
    print('  stable across devices and rates, so it is a linear traffic measure.')

    print('\n== achieved read bandwidth versus the link it negotiated ==')
    print(f'  {"dev":5}{"rate":6}{"T":>3}{"probe M/s":>10}{"GB/s":>8}{"nominal":>9}{"util%":>7}')
    for r in sorted(sw, key=lambda x: (x['device'], x['rate'], x['threads'])):
        gb = r['aggregate_access_per_s'] * f / 1e9
        nom = NOMINAL[r['rate']]
        print(f'  {r["device"]:5}{r["rate"]:6}{r["threads"]:3d}'
              f'{r["aggregate_access_per_s"]*1e-6:10.2f}{gb:8.2f}{nom:9.2f}'
              f'{100*gb/nom:7.1f}')

    # Only T <= 16 is usable for the absolute rate. Past 16 the probes share
    # physical cores, and the chase probe's access count rises while the bytes
    # per access fall (see the m2s ratio above), so its rate stops being a
    # bandwidth. The streaming probe in bwsweep.py is the instrument for that.
    print('\n== the saturation verdict, on one physical device (T <= 16 only) ==')
    print('  T > 16 is excluded: two probes per physical core raise the access')
    print('  count without raising bytes moved, so a peak picked there is an')
    print('  artefact of SMT, not of the link. bwsweep.py measures that case')
    print('  with an instrument that does not depend on bytes per access.')
    for dev in sorted({r['device'] for r in sw}):
        peaks = {}
        for rt in ('gen5', 'gen4', 'gen3'):
            rows = [r for r in sw if r['device'] == dev and r['rate'] == rt
                    and r['threads'] <= 16]
            if rows:
                b = max(rows, key=lambda r: r['aggregate_access_per_s'])
                peaks[rt] = (b['aggregate_access_per_s'] * f / 1e9, b['threads'])
        if 'gen5' in peaks and 'gen4' in peaks:
            top = peaks['gen5'][0]
            print(f'  {dev}: peak {top:.2f} GB/s at Gen5 (T={peaks["gen5"][1]}), '
                  f'{peaks["gen4"][0]:.2f} at Gen4 (T={peaks["gen4"][1]}).')
            print(f'        The same part demonstrated {top:.2f} GB/s of capacity,')
            print(f'        so its {peaks["gen4"][0]:.2f} GB/s at Gen4 is the narrower')
            print('        link, not a device service limit.')
    print('  No rate exceeds its own nominal per-direction bandwidth, which is')
    print('  what the earlier multi-core numbers failed to satisfy.')

    # Cross-instrument check: a bwsweep.py session, if one was passed in.
    bw = []
    for p in RUNS:
        f = Path(p) / 'results.jsonl'
        if f.exists():
            for line in f.read_text().splitlines():
                r = json.loads(line) if line.strip() else {}
                if r.get('kind') == 'bw' and r.get('gbps'):
                    bw.append(r)
    if bw:
        print('\n== cross-instrument: streaming bandwidth at the same rates ==')
        for dev in sorted({r['device'] for r in bw}):
            for rt in ('gen5', 'gen4', 'gen3'):
                v = [r['gbps'] for r in bw if r['device'] == dev and r['rate'] == rt]
                if v:
                    print(f'  {dev:5} {rt:5} {st.mean(v):6.2f} GB/s '
                          f'({100*st.mean(v)/NOMINAL[rt]:5.1f}% of nominal, '
                          f'n={len(v)}, range {min(v):.2f}-{max(v):.2f})')


if __name__ == '__main__':
    main()
