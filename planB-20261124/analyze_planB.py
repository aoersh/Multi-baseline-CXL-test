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
    a = ap.parse_args()
    recs = load(a.sessions, a.include_dry)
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

    # ---- rate ratios per cell (paired within a cell, then bootstrapped) ----
    percell = defaultdict(dict)
    for r in recs:
        if r['kind'] == 'micro' and r['ns_per_access']:
            percell[(cellkey(r), r['k'], r['load_threads'])][r['rate']] = r['ns_per_access']
    print('\n== micro: rate ratios within a cell (Gen4/Gen5, Gen3/Gen5) ==')
    agg = defaultdict(list)
    for (ck, kk, ln), d in percell.items():
        dev = ck[1]
        for num, den in (('gen4', 'gen5'), ('gen3', 'gen5')):
            if num in d and den in d:
                agg[(dev, kk, ln, f'{num}/{den}')].append(d[num] / d[den])
    for k in sorted(agg):
        v = agg[k]
        m, lo, hi = st.mean(v), *boot_ci(v)
        print(f'{k[0]:6} K={k[1]:2d} load={k[2]:2d} {k[3]:9} {fmt(m,lo,hi,len(v),"x")}')

    # ---- the linear model L = C + P*r, bootstrapped over cells ----
    print('\n== model L = C + P*r (r = 32/GT-s), K=1 idle, fit within each cell ==')
    R = {'gen5': 1, 'gen4': 2, 'gen3': 4}
    fits = []
    for ck in {cellkey(r) for r in recs if r['kind'] == 'micro'}:
        pts = [(R[r['rate']], r['ns_per_access']) for r in recs
               if r['kind'] == 'micro' and r['k'] == 1 and r['load_threads'] == 0
               and cellkey(r) == ck and r['rate'] in R]
        if len(pts) < 2:
            continue
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        mx, my = st.mean(xs), st.mean(ys)
        sxx = sum((x - mx) ** 2 for x in xs)
        P = sum((x - mx) * (y - my) for x, y in pts) / sxx
        fits.append((ck, my - P * mx, P))
    for dev in sorted({c[1] for c, _, _ in fits}):
        for i, name in ((1, 'C'), (2, 'P')):
            v = [f[i] for f in fits if f[0][1] == dev]
            m, lo, hi = st.mean(v), *boot_ci(v)
            print(f'{dev:6} {name} = {fmt(m,lo,hi,len(v)," ns")}')

    # ---- applications ----
    print(f'\n== apps: resolution time, x vs same-session Gen5 for the same app+load ==')
    appv = defaultdict(lambda: defaultdict(dict))
    for r in recs:
        if r['kind'] == 'app' and r['mean']:
            appv[(r['app'], r.get('load_threads'))][(cellkey(r)[0], r['device'], cellkey(r)[3])][r['rate']] = r['mean']
        if r['kind'] == 'redis' and r['rps']:
            appv[(f'redis-p{r["pipe"]}', 'rps')][(cellkey(r)[0], r['device'], cellkey(r)[3])][r['rate']] = r['rps']
            if r['p99']:
                appv[(f'redis-p{r["pipe"]}', 'p99')][(cellkey(r)[0], r['device'], cellkey(r)[3])][r['rate']] = r['p99']
    for k in sorted(appv, key=str):
        for dev in sorted({ck[1] for ck in appv[k]}):
            for num in ('gen4', 'gen3'):
                v = [d[num] / d['gen5'] for ck, d in appv[k].items()
                     if ck[1] == dev and num in d and 'gen5' in d]
                if v:
                    m, lo, hi = st.mean(v), *boot_ci(v)
                    print(f'{str(k):18} {dev:5} {num}/gen5 {fmt(m,lo,hi,len(v),"x")}')

    # ---- dispersion: within a link state vs between cells ----
    print('\n== variance split (relative SD), K=1 idle, per device/rate ==')
    for dev in sorted({r['device'] for r in recs}):
        for rate in ('gen5', 'gen4', 'gen3'):
            v = [r['ns_per_access'] for r in recs
                 if r['kind'] == 'micro' and r['device'] == dev and r['rate'] == rate
                 and r['k'] == 1 and r['load_threads'] == 0 and r['ns_per_access']]
            if len(v) > 1:
                print(f'{dev:6} {rate:5} mean={st.mean(v):.2f} ns  between-cell CV={100*st.stdev(v)/st.mean(v):.2f}%  n={len(v)}')

if __name__ == '__main__':
    main()
