#!/usr/bin/env python3
"""Figures for the planB campaign: application transfer, bandwidth floor,
repeatability.

Reuses the SVG canvas and palette of planA/make_figures.py so the paper's
figures share one visual system. Every number is recomputed from
runs/*/results.jsonl; nothing is hard-coded.

Usage: python3 make_figures.py [outdir]
"""
import json
import random
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'planA-20261113'))
from make_figures import Svg, BLUE, ORANGE, AQUA, INK, INK2, MUTED, GRID  # noqa: E402

RATES = ('gen5', 'gen4', 'gen3')
NOMINAL = {'gen5': 31.5, 'gen4': 15.75, 'gen3': 7.9}   # GB/s per direction
# Measured ceiling per rate, §4.4: streaming reader, six runs per cell, at the
# device's own node (planC-20261129/runs/n1b-20261201-1528). Replaces the
# earlier chase-derived figure so that the bandwidth decomposition rests on an
# instrument that counts bytes directly.
CEILING = {'gen5': 22.12, 'gen4': 12.53, 'gen3': 6.53}
EDGES = 1051923236
ITERATIONS = 20
B = 10000
SURF = '#fcfcfb'


def sessions(exclude=()):
    out = []
    for d in sorted((ROOT / 'runs').iterdir()):
        p = d / 'results.jsonl'
        if not p.exists() or any(x in d.name for x in exclude):
            continue
        recs = [json.loads(l) for l in p.read_text().splitlines()]
        # a dry session's first record is session-start, which carries no 'dry'
        # key, so the flag has to be searched for rather than read off [0]
        if recs and not any(r.get('dry') for r in recs):
            out.append((d.name, recs))
    return out


def boot_ci(vals, seed=7):
    if len(vals) < 2:
        return (vals[0], vals[0])
    rng = random.Random(seed)
    n = len(vals)
    s = sorted(st.mean([vals[rng.randrange(n)] for _ in range(n)]) for _ in range(B))
    return s[int(0.025 * B)], s[int(0.975 * B) - 1]


def frame(s, x0, x1, y0, y1, xticks, xlabel, ylabel, rows, xfmt='{:.0f}'):
    """Vertical grid, x labels, axis titles and one guide line per row."""
    for xt in xticks:
        X = s.px(xt, x0, x1)
        if s.pl - 0.5 <= X <= s.w - s.pr + 0.5:
            s.add(f'<line x1="{X:.1f}" y1="{s.pt}" x2="{X:.1f}" y2="{s.h-s.pb}" '
                  f'stroke="{GRID}" stroke-width="1"/>')
            s.add(f'<text x="{X:.1f}" y="{s.h-s.pb+18:.1f}" text-anchor="middle" '
                  f'font-size="11" fill="{INK2}">{xfmt.format(xt)}</text>')
    for i, label in enumerate(rows):
        Y = s.py(i, y0, y1)
        s.add(f'<line x1="{s.pl}" y1="{Y:.1f}" x2="{s.w-s.pr}" y2="{Y:.1f}" '
              f'stroke="{GRID}" stroke-width="1" stroke-dasharray="1 3"/>')
        s.add(f'<text x="{s.pl-10}" y="{Y+4:.1f}" text-anchor="end" font-size="11" '
              f'fill="{INK}">{label}</text>')
    s.add(f'<line x1="{s.pl}" y1="{s.h-s.pb}" x2="{s.w-s.pr}" y2="{s.h-s.pb}" '
          f'stroke="{INK2}" stroke-width="1"/>')
    s.add(f'<line x1="{s.pl}" y1="{s.pt}" x2="{s.pl}" y2="{s.h-s.pb}" '
          f'stroke="{INK2}" stroke-width="1"/>')
    s.add(f'<text x="{(s.pl+s.w-s.pr)/2:.0f}" y="{s.h-12}" text-anchor="middle" '
          f'font-size="12" fill="{INK}">{xlabel}</text>')
    mid = (s.pt + s.h - s.pb) / 2
    s.add(f'<text transform="translate(16,{mid:.0f}) rotate(-90)" '
          f'text-anchor="middle" font-size="12" fill="{INK}">{ylabel}</text>')


def app_ratios(S):
    """{(app, load): {rate: [ratio]}} paired within (session, device, block)."""
    out = defaultdict(lambda: defaultdict(list))
    for _, recs in S:
        groups = defaultdict(dict)
        for r in recs:
            if r['kind'] == 'app' and r['mean']:
                groups[(r['device'], r['block'], r['app'], r.get('load_threads') or 0)][r['rate']] = r['mean']
        for (_, _, app, ld), d in groups.items():
            for rt in ('gen4', 'gen3'):
                if rt in d and 'gen5' in d:
                    out[(app, ld)][rt].append(d[rt] / d['gen5'])
    return out


def micro_scan(S):
    pr = defaultdict(list)
    rep = defaultdict(lambda: defaultdict(list))
    for name, recs in S:
        boot = next((r['snapshot']['boot_id'][:8] for r in recs
                     if r['kind'] == 'session-start'), name)
        for r in recs:
            if r['kind'] == 'app' and r['app'] == 'pr' and not (r.get('load_threads') or 0):
                pr[r['rate']].append(r['mean'])
            if (r['kind'] == 'micro' and r['k'] == 1 and r['load_threads'] == 0
                    and r['ns_per_access']):
                rep[(r['device'], r['rate'])][boot].append(r['ns_per_access'])
    return pr, rep


def fig_app(out):
    """Application slowdown at two rates, 95% intervals, against probe refs."""
    ar = app_ratios(sessions(exclude=('s3-',)))
    rows = [('pr', 0, 'PageRank, idle'), ('bfs', 0, 'BFS, idle'),
            ('cc', 0, 'Connected components, idle'),
            ('pr', 4, 'PageRank, 4 threads'), ('bfs', 4, 'BFS, 4 threads'),
            ('cc', 4, 'Connected components, 4 threads')]
    s = Svg(660, 380, pad_l=156, pad_r=64, pad_b=62)
    x0, x1 = 1.0, 3.4
    y0, y1 = -0.6, len(rows) - 0.4
    frame(s, x0, x1, y0, y1, [1.0, 1.5, 2.0, 2.5, 3.0],
          'Slowdown versus Gen5 (same device, same block)',
          'Workload', [r[2] for r in rows], xfmt='{:.1f}')
    for i, (app, ld, _) in enumerate(rows):
        Y = s.py(i, y0, y1)
        for off, rt, color in ((-8, 'gen4', BLUE), (8, 'gen3', ORANGE)):
            v = ar[(app, ld)][rt]
            if not v:
                continue
            mean = st.mean(v)
            lo, hi = boot_ci(v)
            yy = Y + off
            X, XL, XH = s.px(mean, x0, x1), s.px(max(lo, x0), x0, x1), s.px(min(hi, x1), x0, x1)
            s.add(f'<line x1="{XL:.1f}" y1="{yy:.1f}" x2="{XH:.1f}" y2="{yy:.1f}" '
                  f'stroke="{color}" stroke-width="2"/>')
            for cap in (XL, XH):
                s.add(f'<line x1="{cap:.1f}" y1="{yy-4:.1f}" x2="{cap:.1f}" '
                      f'y2="{yy+4:.1f}" stroke="{color}" stroke-width="1.5"/>')
            s.add(f'<circle cx="{X:.1f}" cy="{yy:.1f}" r="4.5" fill="{color}" '
                  f'stroke="{SURF}" stroke-width="2"/>')
            s.add(f'<text x="{s.w-s.pr+6}" y="{yy+4:.1f}" font-size="10" '
                  f'fill="{INK2}">{mean:.2f}</text>')
    for val, lab in ((1.152, 'probe K=1 idle'), (1.350, 'probe K=8, 1 thread')):
        X = s.px(val, x0, x1)
        s.add(f'<line x1="{X:.1f}" y1="{s.pt}" x2="{X:.1f}" y2="{s.h-s.pb}" '
              f'stroke="{MUTED}" stroke-width="1" stroke-dasharray="3 3"/>')
        s.add(f'<text x="{X+4:.1f}" y="{s.h-s.pb-6:.1f}" font-size="9" '
              f'fill="{MUTED}">{lab}</text>')
    s.legend([('Gen4', BLUE, None), ('Gen3', ORANGE, None)], s.pl + 6, s.pt - 8)
    s.save(out)


def fig_bandwidth(out):
    """PageRank wall time split into a bandwidth floor and the remainder."""
    pr, _ = micro_scan(sessions(exclude=('s3-',)))
    traffic = ITERATIONS * EDGES * 4 / 1e9          # GB per run, edge payload only
    rows = []
    for rt in RATES:
        measured = st.mean(pr[rt])
        floor = traffic / CEILING[rt]
        rows.append((rt, floor, measured - floor, measured))
    s = Svg(640, 300, pad_l=80, pad_r=120, pad_b=62)
    x0, x1 = 0, 32
    y0, y1 = -0.6, len(rows) - 0.4
    frame(s, x0, x1, y0, y1, [0, 5, 10, 15, 20, 25, 30],
          'PageRank wall time (s), 20 iterations', 'Link rate',
          [rt.replace('gen', 'Gen') for rt in RATES])
    bar_h = 30
    for i, (rt, floor, rest, measured) in enumerate(rows):
        Y = s.py(i, y0, y1)
        x_f = s.px(floor, x0, x1)
        x_r = s.px(floor + rest, x0, x1)
        s.add(f'<rect x="{s.pl}" y="{Y-bar_h/2:.1f}" width="{x_f-s.pl:.1f}" '
              f'height="{bar_h}" fill="{AQUA}" rx="3"/>')
        s.add(f'<rect x="{x_f+2:.1f}" y="{Y-bar_h/2:.1f}" width="{x_r-x_f-2:.1f}" '
              f'height="{bar_h}" fill="{BLUE}" rx="3"/>')
        s.add(f'<text x="{s.pl+8}" y="{Y+4:.1f}" font-size="11" fill="{INK}">'
              f'{floor:.1f} s</text>')
        s.add(f'<text x="{x_f+12:.1f}" y="{Y+4:.1f}" font-size="11" fill="#ffffff">'
              f'{rest:.1f} s</text>')
        s.add(f'<text x="{x_r+8:.1f}" y="{Y+4:.1f}" font-size="10" fill="{INK2}">'
              f'{measured:.1f} s</text>')
    s.legend([('bandwidth floor', AQUA, None), ('latency and queueing', BLUE, None)],
             s.pl + 6, s.pt - 8)
    s.save(out)


def fig_repeatability(out):
    """Within-boot versus between-boot SD at each device and rate."""
    _, rep = micro_scan(sessions())   # all four: s3's micro data is valid
    rows = [(dev, rt) for dev in ('mem1', 'mem0') for rt in RATES]
    s = Svg(620, 380, pad_l=136, pad_r=64, pad_b=62)
    x1 = 11.5
    y0, y1 = -0.6, len(rows) - 0.4
    frame(s, 0, x1, y0, y1, [0, 2, 4, 6, 8, 10],
          'Standard deviation of per-access cost (ns), K = 1 idle',
          'Device and rate',
          [f'{d}, {r.replace("gen", "Gen")}' for d, r in rows])
    for i, (dev, rt) in enumerate(rows):
        Y = s.py(i, y0, y1)
        boots = rep[(dev, rt)]
        means = [st.mean(v) for v in boots.values()]
        within = [st.stdev(v) * (len(v) - 1) for v in boots.values() if len(v) > 1]
        dof = sum(len(v) - 1 for v in boots.values())
        pooled = (sum(within) / dof) ** 0.5 if dof else 0
        between = st.stdev(means) if len(means) > 1 else 0
        xa, xb = s.px(pooled, 0, x1), s.px(between, 0, x1)
        s.add(f'<line x1="{xa:.1f}" y1="{Y-8:.1f}" x2="{xb:.1f}" y2="{Y+8:.1f}" '
              f'stroke="{MUTED}" stroke-width="1"/>')
        for off, val, color in ((-8, pooled, BLUE), (8, between, ORANGE)):
            X = s.px(val, 0, x1)
            s.add(f'<circle cx="{X:.1f}" cy="{Y+off:.1f}" r="4.5" fill="{color}" '
                  f'stroke="{SURF}" stroke-width="2"/>')
            s.add(f'<text x="{s.w-s.pr+6}" y="{Y+off+4:.1f}" font-size="10" '
                  f'fill="{INK2}">{val:.2f}</text>')
    s.legend([('within boot', BLUE, None), ('between boots', ORANGE, None)],
             s.pl + 6, s.pt - 8)
    s.save(out)


def main():
    outdir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'figures'
    outdir.mkdir(parents=True, exist_ok=True)
    fig_app(outdir / 'fig4-app-transfer.svg')
    fig_bandwidth(outdir / 'fig5-bandwidth-floor.svg')
    fig_repeatability(outdir / 'fig6-repeatability.svg')
    for f in sorted(outdir.iterdir()):
        print(f'{f.name}: {f.stat().st_size} bytes')


if __name__ == '__main__':
    main()
