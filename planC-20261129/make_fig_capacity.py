#!/usr/bin/env python3
"""Figure: achieved read bandwidth against probe count, two instruments.

§4.4 rests on the claim that the Gen5 plateau is the link and not the probe.
This figure is the evidence: the chase probe's access count keeps rising past
the socket's physical-core count while a streaming reader over the same region
does not, so the rise is an artefact of two probes sharing a core rather than
extra capacity.

Solid lines are the chase probe, plotted as share of the nominal per-direction
rate (access rate times the calibrated 140.4 B/access). Points at 24 and 31
probes sit past the sixteen physical cores and are marked hollow because the
access count there does not track bytes. Dashed short lines, at 8, 16 and 24
threads, are the streaming reader, which counts bytes directly.

Usage: python3 -I make_fig_capacity.py [out.svg]
"""
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / 'planA-20261113'))
from make_figures import Svg, BLUE, ORANGE, AQUA, INK, INK2, MUTED  # noqa: E402

NOMINAL = {'gen5': 31.5, 'gen4': 15.75, 'gen3': 7.9}
COLOR = {'gen4': BLUE, 'gen5': ORANGE, 'gen3': AQUA}   # match Figure 1
BYTES_PER_ACCESS = 140.4          # §4.4, calibrated on the 1–4 probe cells
CORES = 16                        # physical cores per socket on this platform


def load_jsonl(path):
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def chase_by_thread():
    """(rate, threads) -> share of nominal, averaged over both devices."""
    acc = defaultdict(list)
    for d in sorted(ROOT.glob('runs/n1a-*')):
        for r in load_jsonl(d / 'results.jsonl'):
            if r.get('kind') == 'sweep' and r.get('aggregate_access_per_s'):
                acc[(r['rate'], r['threads'])].append(
                    r['aggregate_access_per_s'] * BYTES_PER_ACCESS / 1e9)
    return {k: 100 * st.mean(v) / NOMINAL[k[0]] for k, v in acc.items()}


def streaming_by_thread():
    """(rate, threads) -> share of nominal, averaged over both devices."""
    out = defaultdict(list)
    for d in sorted(ROOT.glob('runs/n1b-*')):
        for r in load_jsonl(d / 'results.jsonl'):
            if r.get('kind') == 'bw' and r.get('gbps'):
                out[(r['rate'], r['threads'])].append(r['gbps'])
    return {k: 100 * st.mean(v) / NOMINAL[k[0]] for k, v in out.items()}


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'figures' / 'fig7-capacity.svg'
    out.parent.mkdir(parents=True, exist_ok=True)
    chase = chase_by_thread()
    stream = streaming_by_thread()

    s = Svg(660, 340, pad_l=70, pad_r=150, pad_t=34, pad_b=58)
    x0, x1 = 0, 32
    y0, y1 = 0, 110
    s.axes(x0, x1, y0, y1, [0, 4, 8, 12, 16, 20, 24, 28, 32],
           [0, 20, 40, 60, 80, 100],
           'Concurrent probes (chase) or threads (streaming)',
           'Achieved read bandwidth, % of nominal', yfmt='{:.0f}%')

    # physical-core boundary
    Xc = s.px(CORES, x0, x1)
    s.add(f'<line x1="{Xc:.1f}" y1="{s.pt}" x2="{Xc:.1f}" y2="{s.h-s.pb}" '
          f'stroke="{MUTED}" stroke-width="1" stroke-dasharray="3 3"/>')
    s.text(Xc + 6, s.pt + 12, 'last physical core', size=10, color=INK2)

    for rt in ('gen5', 'gen4', 'gen3'):
        pts = [(s.px(t, x0, x1), s.py(chase[(rt, t)], y0, y1))
               for t in sorted(t for (r, t) in chase if r == rt)]
        s.polyline(pts, COLOR[rt], width=2)
        # hollow markers past the physical-core count: access count, not bytes
        for t in sorted(t for (r, t) in chase if r == rt and t > CORES):
            X, Y = s.px(t, x0, x1), s.py(chase[(rt, t)], y0, y1)
            s.add(f'<circle cx="{X:.1f}" cy="{Y:.1f}" r="4.5" fill="#ffffff" '
                  f'stroke="{COLOR[rt]}" stroke-width="2"/>')
        pts = [(s.px(t, x0, x1), s.py(stream[(rt, t)], y0, y1))
               for t in sorted(t for (r, t) in stream if r == rt)]
        s.polyline(pts, COLOR[rt], width=2, dash='5 3')
        X, Y = pts[-1]
        s.text(X + 8, Y + 4, f'{rt.replace("gen", "Gen")}', size=11, color=COLOR[rt])

    s.legend([('solid: chase probe', INK2, None),
              ('dashed: streaming reader', INK2, '5 3')],
             s.pl + 4, s.pt - 10)
    s.text(s.w - s.pr - 4, s.pt - 10 + 4, 'colour = link rate', size=10,
           color=INK2, anchor='end')
    s.save(out)
    print(out, out.stat().st_size, 'bytes')
    for rt in ('gen5', 'gen4', 'gen3'):
        print(rt, 'chase', {t: round(chase[(rt, t)], 1) for t in (1, 8, 16, 24, 31)},
              'stream', {t: round(stream[(rt, t)], 1) for t in (8, 16, 24)})


if __name__ == '__main__':
    main()
