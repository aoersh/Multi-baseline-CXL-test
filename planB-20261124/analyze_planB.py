#!/usr/bin/env python3
"""Aggregate one or more sessions of campaign.py output.

Every reported mean carries a 95% percentile interval from a cluster bootstrap
over cells (a cell = one forced-retrain visit), so the interval reflects the
variability that matters: retraining the link and re-running, not repeated
samples inside one link state.
"""
import argparse, json, math, random, statistics as st, sys
from collections import defaultdict
from pathlib import Path

B = 10000

def load(sessions, include_dry=False):
    recs = []
    for s in sessions:
        p = Path(s) / 'results.jsonl'
        for line in p.read_text().splitlines():
            r = json.loads(line)
            r['_session'] = Path(s).name
            if (include_dry or not r.get('dry')) and r['kind'] in ('micro', 'dramref', 'app', 'redis'):
                recs.append(r)
    return recs

def boot_ci(vals, stat=st.mean, b=B, seed=7):
    if len(vals) < 2:
        return (None, None)
    rng = random.Random(seed)
    n = len(vals)
    s = sorted(stat([vals[rng.randrange(n)] for _ in range(n)]) for _ in range(b))
    return s[int(0.025 * b)], s[int(0.975 * b) - 1]

def fmt(m, lo, hi, n, unit=''):
    if m is None:
        return f'n=0'
    if lo is None:
        return f'{m:.2f}{unit} (n={n})'
    return f'{m:.2f}{unit} [{lo:.2f}, {hi:.2f}] (n={n})'

def cellkey(r):
    return (r['_session'], r.get('device'), r.get('rate'), r.get('block'), r.get('rep'))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('sessions', nargs='+')
    ap.add_argument('--app', default='pr')
    ap.add_argument('--include-dry', action='store_true')
    ap.add_argument('--skip', default='',
                    help='comma-separated session-name substrings to drop, e.g. s3-')
    a = ap.parse_args()
    recs = load(a.sessions, a.include_dry)
    for pat in [x for x in a.skip.split(',') if x]:
        dropped = {r['_session'] for r in recs if pat in r['_session']}
        recs = [r for r in recs if pat not in r['_session']]
        if dropped:
            print(f'skipped {sorted(dropped)}')
    if not recs:
        sys.exit('no records (dry runs are excluded on purpose)')
    print(f'sessions: {sorted({r["_session"] for r in recs})}')
    print(f'records: {len(recs)}  cells: {len({cellkey(r) for r in recs})}')

    # ---- micro, normalised by the cell's own DRAM reference ----
    dram = {cellkey(r): r['ns_per_access'] for r in recs if r['kind'] == 'dramref'}
    ratios = defaultdict(list)
    raw = defaultdict(list)
    for r in recs:
        if r['kind'] != 'micro' or not r['ns_per_access']:
            continue
        k = (r['device'], r['rate'], r['k'], r['load_threads'])
        raw[k].append(r['ns_per_access'])
        d = dram.get(cellkey(r))
        if d:
            ratios[k].append(r['ns_per_access'] / d)
    print('\n== micro: ns/access [95% CI] and normalised by same-cell DRAM reference ==')
    print(f'{"device":6} {"rate":5} {"K":>3} {"load":>4}  {"ns/acc":>34}  {"xDRAM":>24}')
    for k in sorted(ratios, key=lambda x: (x[0], x[1], x[2], x[3])):
        v, nv = ratios[k], raw[k]
        m, lo, hi = st.mean(nv), *boot_ci(nv)
        nm, nlo, nhi = st.mean(v), *boot_ci(v)
        print(f'{k[0]:6} {k[1]:5} {k[2]:3d} {k[3]:4d}  {fmt(m,lo,hi,len(nv)):>34}  {fmt(nm,nlo,nhi,len(v),""):>24}')

    # ---- rate ratios, paired within (session, device, block) ----
    # A "visit" is one forced-retrain cell; all three rates of a block are
    # different visits, so ratios are formed across visits inside a block.
    def visit(r):
        return (r['_session'], r.get('device'), r.get('block'))

    micro_val = defaultdict(dict)          # (visit, k, load) -> {rate: ns}
    for r in recs:
        if r['kind'] == 'micro' and r['ns_per_access']:
            micro_val[(visit(r), r['k'], r['load_threads'])][r['rate']] = r['ns_per_access']

    print('\n== micro: rate ratios across visits, paired within block ==')
    agg = defaultdict(list)
    for (v, k, ln), d in micro_val.items():
        for num in ('gen4', 'gen3'):
            if num in d and 'gen5' in d:
                agg[(v[1], k, ln, f'{num}/gen5')].append(d[num] / d['gen5'])
    for key in sorted(agg):
        v = agg[key]
        m, lo, hi = st.mean(v), *boot_ci(v)
        print(f'{key[0]:6} K={key[1]:2d} load={key[2]:2d} {key[3]:9} {fmt(m,lo,hi,len(v),"x")}')

    # ---- the linear model L = C + P*r, bootstrapped over (session, device, block) ----
    print('\n== model L = C + P*r (r = 32/GT-s), K=1 idle, per device/block ==')
    R = {'gen5': 1, 'gen4': 2, 'gen3': 4}
    fits = defaultdict(list)
    blocks = {(v[0], v[1], v[2]) for (v, k, ln) in micro_val
              if k == 1 and ln == 0}
    for blk in blocks:
        d = micro_val.get(((blk[0], blk[1], blk[2]), 1, 0), {})
        pts = [(R[rt], d[rt]) for rt in ('gen5', 'gen4', 'gen3') if rt in d]
        if len(pts) < 2:
            continue
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        mx, my = st.mean(xs), st.mean(ys)
        P = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x in xs)
        fits[blk[1]].append((my - P * mx, P, blk))
    for dev in sorted(fits):
        for i, name in ((0, 'C'), (1, 'P')):
            v = [f[i] for f in fits[dev]]
            m, lo, hi = st.mean(v), *boot_ci(v)
            print(f'{dev:6} {name} = {fmt(m,lo,hi,len(v)," ns")}')
        for f in fits[dev]:
            C, P, blk = f
            res = {rt: f'{100*(C + P*R[rt] - micro_val[(blk, 1, 0)][rt]) / micro_val[(blk, 1, 0)][rt]:+.1f}%'
                   for rt in ('gen5', 'gen4', 'gen3') if rt in micro_val.get((blk, 1, 0), {})}
            print(f'         block {blk[2]}: C={C:.1f} P={P:.1f} residual {res}')

    # ---- applications ----
    print('\n== apps: metric vs same-block Gen5, paired across visits ==')
    rows = defaultdict(list)          # (label, pair) -> [ratio]
    appmap = defaultdict(dict)        # visit -> {(app, load, rate): mean}
    for r in recs:
        if r['kind'] == 'app' and r['mean']:
            appmap[visit(r)][(r['app'], r.get('load_threads') or 0, r['rate'])] = r['mean']
    for vst, d in appmap.items():
        for (app, ld, rt) in list(d):
            for num in ('gen4', 'gen3'):
                if rt == 'gen5' and (app, ld, num) in d:
                    rows[(f'{app} l{ld}', f'{num}/gen5')].append(d[(app, ld, num)] / d[(app, ld, 'gen5')])
    redmap = defaultdict(dict)        # (visit, sub_rep) -> {(pipe, metric, rate): value}
    for r in recs:
        if r['kind'] == 'redis' and r['rps']:
            for metric in ('rps', 'p99', 'p999'):
                if r.get(metric):
                    redmap[(visit(r), r.get('sub_rep'))][(r['pipe'], metric, r['rate'])] = r[metric]
    for ck, d in redmap.items():
        for (pipe, metric, rt) in list(d):
            for num in ('gen4', 'gen3'):
                if rt == 'gen5' and (pipe, metric, num) in d:
                    rows[(f'redis p{pipe} {metric}', f'{num}/gen5')].append(d[(pipe, metric, num)] / d[(pipe, metric, 'gen5')])
    for (label, pair) in sorted(rows):
        v = rows[(label, pair)]
        m, lo, hi = st.mean(v), *boot_ci(v)
        print(f'{label:18} {pair:9} {fmt(m,lo,hi,len(v),"x")}')

    # ---- bandwidth per rate ----
    bwv = defaultdict(list)
    for r in recs:
        if r['kind'] == 'bw' and r.get('gbps'):
            bwv[(r['device'], r['rate'])].append(r['gbps'])
    if bwv:
        print('\n== achievable streaming read bandwidth (GB/s, 8 threads) ==')
        for k in sorted(bwv):
            v = bwv[k]
            m, lo, hi = st.mean(v), *boot_ci(v)
            print(f'{k[0]:6} {k[1]:5} {fmt(m,lo,hi,len(v),"")}')

    # ---- dispersion: within a link state vs between cells ----
    print('\n== variance split (relative SD), K=1 idle, per device/rate ==')
    for dev in sorted({r['device'] for r in recs}):
        for rate in ('gen5', 'gen4', 'gen3'):
            v = [r['ns_per_access'] for r in recs
                 if r['kind'] == 'micro' and r['device'] == dev and r['rate'] == rate
                 and r['k'] == 1 and r['load_threads'] == 0 and r['ns_per_access']]
            if len(v) > 1:
                print(f'{dev:6} {rate:5} mean={st.mean(v):.2f} ns  between-cell CV={100*st.stdev(v)/st.mean(v):.2f}%  n={len(v)}')

    # ---- repeatability: split by boot ----
    print('\n== repeatability: within-boot vs between-boot (K=1 idle) ==')
    print(f'{"device":6} {"rate":5}  {"per-boot means":>28}  {"within SD":>9} {"between SD":>10}')
    by = defaultdict(lambda: defaultdict(list))
    for r in recs:
        if r['kind'] == 'micro' and r['k'] == 1 and r['load_threads'] == 0 and r['ns_per_access']:
            by[(r['device'], r['rate'])][r.get('boot_id', '?')].append(r['ns_per_access'])
    for k in sorted(by):
        boots = by[k]
        means = [st.mean(v) for v in boots.values()]
        within = [st.stdev(v) * (len(v) - 1) for v in boots.values() if len(v) > 1]
        dof = sum(len(v) - 1 for v in boots.values())
        pooled = (sum(within) / dof) ** 0.5 if dof else float('nan')
        between = st.stdev(means) if len(means) > 1 else float('nan')
        print(f'{k[0]:6} {k[1]:5}  {" ".join(f"{m:.1f}" for m in means):>28}  {pooled:9.2f} {between:10.2f}')

if __name__ == '__main__':
    main()
