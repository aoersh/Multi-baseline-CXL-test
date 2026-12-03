#!/usr/bin/env python3
"""Analyse the 8-thread repetition run from run_e2b8_reps.py.

Reports the per-repetition gap, its mean and SD, and a 95% t-interval, then
compares it against the three repetitions the paper currently reports
(80.2 / 88.0 / 80.6, SD 4.4, +/-11 points) so the extension is visible as an
extension rather than a replacement.

Usage: ./analyze_e2b8.py runs/e2b8-*
"""
import csv, statistics as st, sys
from pathlib import Path

T = {2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447,
     7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228}       # two-sided 95%, df = n-1

BASELINE = [80.2, 88.0, 80.6]                          # paper's n=3


def load(runs):
    rows = []
    for r in runs:
        f = Path(r) / 'results.csv'
        for row in csv.DictReader(open(f)):
            if row.get('load_threads') not in (None, '', '8'):
                continue                      # original E2b mixes loads; keep 8 only
            rows.append(row)
    return rows


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    rows = load(sys.argv[1:])
    by = {}
    for r in rows:
        by.setdefault(int(r['rep']), {})[r['device']] = float(r['ns_per_access'])

    gaps, m0, m1 = [], [], []
    print(f'{"rep":>3}  {"mem0@Gen4":>10}  {"mem1@Gen5":>10}  {"gap":>8}')
    for rep in sorted(by):
        d = by[rep]
        if 'n2' not in d or 'n3' not in d:
            continue
        a, b = d['n2'], d['n3']
        g = 100 * (a / b - 1)
        gaps.append(g); m0.append(a); m1.append(b)
        print(f'{rep:3d}  {a:10.1f}  {b:10.1f}  {g:7.1f}%')

    n = len(gaps)
    if n < 2:
        sys.exit('need at least two complete repetitions')
    mean, sd = st.mean(gaps), st.stdev(gaps)
    t = T.get(n - 1, 2.571)             # df = n - 1
    hw = t * sd / n ** 0.5
    print(f'\nmean gap {mean:.1f}%  SD {sd:.1f}  n={n}  '
          f'95% t-interval [{mean-hw:.1f}, {mean+hw:.1f}]  (+/-{hw:.1f} points)')
    print(f'mem0 mean {st.mean(m0):.1f} ns   mem1 mean {st.mean(m1):.1f} ns')

    print(f'\nbaseline (paper, n=3): mean {st.mean(BASELINE):.1f}%  '
          f'SD {st.stdev(BASELINE):.1f}  +/-11 points')
    diff = mean - st.mean(BASELINE)
    print(f'extension minus baseline: {diff:+.1f} points')
    print('\nIf the extension is reported, replace the three values and the SD in '
          '§4.2.1 and the ledger with these, and state n explicitly.')


if __name__ == '__main__':
    main()
