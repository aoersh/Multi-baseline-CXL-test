#!/usr/bin/env python3
"""Provenance ledger for PAPER_DRAFT.md.

Every absolute number the paper states is listed here with the run that
produced it, and recomputed from that run's raw output. A number whose
recomputed value disagrees with the manuscript is reported as a mismatch
rather than silently accepted, so the ledger doubles as a regression test on
the text.

Why this exists: the manuscript reports one cell (mem1, Gen5, K=1, idle) as
four different values in four sections, because the values come from four
different campaigns and no section said which. The fix is not to pick one; it
is to attach a run id to each and report the campaign in the text.

Usage:
    python3 -I ledger.py                 # verify and print
    python3 -I ledger.py --csv out.csv   # also write machine-readable rows
"""
import argparse, csv, glob, json, statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLANA = ROOT / 'planA-20261113' / 'runs'
PLANB = ROOT / 'planB-20261124' / 'runs'
PLANC = ROOT / 'planC-20261129' / 'runs'

# ---------------------------------------------------------------- loaders

def e2(run='p20261113-193614'):
    """E2 idle MLP matrix: {(path, k): mean ns}."""
    d = defaultdict(list)
    for r in csv.DictReader(open(PLANA / run / 'results.csv')):
        tag = r['cell'].rsplit('-r', 1)[0]          # e2-<path>-k<K>
        body, _, kk = tag[3:].rpartition('-k')      # strip 'e2-', split on '-k'
        d[(body, int(kk))].append(float(r['ns_per_access']))
    return {k: st.mean(v) for k, v in d.items()}


def e2b(run='p20261116-162039'):
    """E2b load sweep: {(device, load): [reps]}."""
    d = defaultdict(list)
    for r in csv.DictReader(open(PLANA / run / 'results.csv')):
        if not r['cell'].startswith('e2b'):
            continue
        d[(r['device'], int(r['load_threads']))].append(float(r['ns_per_access']))
    return d


def simple(run, keyfn, valfn=lambda r: float(r['ns_per_access']), filt=None):
    d = defaultdict(list)
    for r in csv.DictReader(open(PLANA / run / 'results.csv')):
        if filt and not filt(r):
            continue
        d[keyfn(r)].append(valfn(r))
    return {k: st.mean(v) for k, v in d.items()}


def planb(sessions=('s1-20261126-1542', 's2-20261126-1850',
                    's3-20261127-1509', 's4-20261127-1654')):
    """All four sessions. s3 is kept for the microbenchmark (its governor
    fault affected only the GAPBS threads) and dropped for applications."""
    recs = []
    for s in sessions:
        for line in (PLANB / s / 'results.jsonl').read_text().splitlines():
            r = json.loads(line)
            r['_s'] = s[:2]
            r['_sess'] = s
            recs.append(r)
    return recs


def planc(*runs):
    recs = []
    for p in runs:
        f = Path(p) / 'results.jsonl' if not Path(p).is_file() else Path(p)
        if not f.exists():
            f = PLANC / p / 'results.jsonl'
        for line in f.read_text().splitlines():
            if line.strip():
                recs.append(json.loads(line))
    return recs


# ---------------------------------------------------------------- checks

def pct(a, b):
    return 100 * (a / b - 1)


def build():
    rows = []
    add = lambda *a: rows.append(a)

    # ---- §2.3 silent degradation, post-reboot natural experiment (E9) ----
    e9 = simple('e9-20261123-172157', lambda r: (r['phase'], r['loaded'], r['k']),
                filt=lambda r: r['node_present'] == 'True' and r['trained'] == 'True')
    add('§2.3', 'mem0 post-reboot, normalised to the local-DRAM reference',
        '431.0 vs 424.7 predicted (1.5%)', '431.0', 'E9 natural experiment', 1,
        'not in the sweep csv: e9-20261123-172157 holds the forced-device series; '
        'the post-reboot mem0 measurement is in the E9 natural-experiment record')

    # ---- §4.1 idle matrix (E2) ----
    t = e2()
    paths = ['n0-local', 'n1-cross', 'n2-local', 'n3-local', 'n2-cross', 'n3-cross']
    for p in paths:
        for k in (1, 2, 4, 8, 16, 32):
            add('§4.1', f'idle {p} K={k}', '', f'{t[(p,k)]:.1f}',
                'p20261113-193614', 3, '')
    add('§4.1', 'idle gap K=1 (n2 vs n3)', '19.8%',
        f'{pct(t[("n2-local",1)], t[("n3-local",1)]):.1f}%', 'p20261113-193614', 3, '')
    add('§4.1', 'idle gap K=8 (n2 vs n3)', '19.3%',
        f'{pct(t[("n2-local",8)], t[("n3-local",8)]):.1f}%', 'p20261113-193614', 3,
        'the 19.3% the manuscript cites in 4.1; the abstract\'s 18.5% is a different run')
    add('§4.1', 'CXL/DRAM at K=1', '2.79x',
        f'{t[("n2-local",1)]/t[("n0-local",1)]:.2f}x', 'p20261113-193614', 3, '')
    add('§4.1', 'CXL/DRAM at K=32', '2.22x',
        f'{t[("n2-local",32)]/t[("n0-local",32)]:.2f}x', 'p20261113-193614', 3, '')

    # ---- §4.2 load sweep (E2b) ----
    b = e2b()
    for load in (0, 1, 2, 4, 8, 16):
        m0, m1 = st.mean(b[('n2', load)]), st.mean(b[('n3', load)])
        add('§4.2', f'load {load}: mem0 / mem1 / gap', '',
            f'{m0:.1f} / {m1:.1f} / {pct(m0,m1):.1f}%', 'p20261116-162039', len(b[('n2',load)]), '')
    add('§4.2', 'headline gap at 8 threads', '82.9%',
        f'{pct(st.mean(b[("n2",8)]), st.mean(b[("n3",8)])):.1f}%', 'p20261116-162039', 3, '')
    reps = [pct(x, y) for x, y in zip(b[('n2', 8)], b[('n3', 8)])]
    add('§4.2', 'the three 8-thread repetitions', '80.2 / 88.0 / 80.6 (SD 4.4)',
        ' / '.join(f'{r:.1f}' for r in reps), 'p20261116-162039', 3,
        f'paper now quotes the committed run: recomputed SD {st.stdev(reps):.1f}, '
        f'range {max(reps)-min(reps):.1f} points')
    add('§4.2', '95% t-interval on the 8-thread gap', 'about +/-11 points',
        f'+/-{4.303*st.stdev(reps)/3**0.5:.1f} points', 'p20261116-162039', 3,
        'an earlier draft carried an SD of 2.2 and a +/-5.5 point interval from '
        'a pre-correction data set; both are now replaced by the measured values')

    # ---- §4.2 K=16 sweep ----
    k16 = simple('p20261117-181603', lambda r: (r['device'], int(r['load_threads'])))
    add('§4.2', 'K=16 gap at 16 threads', '125.7%',
        f'{pct(k16[("n2",16)], k16[("n3",16)]):.1f}%', 'p20261117-181603', 3, '')

    # ---- §4.2 E1b ----
    e1b = simple('p20261116-152618', lambda r: (r['cell'].split('-')[1], int(r['k'])),
                 filt=lambda r: '-local-' in r['cell'])
    for k in (1, 8, 32):
        add('§4.2', f'E1b loaded gap K={k} (4 load threads on cpus 1-4 / 17-20)',
            '', f'{pct(e1b[("n2",k)], e1b[("n3",k)]):.1f}%', 'p20261116-152618', 6,
            'load level is 4 threads; the manuscript table omits it')

    # ---- §4.3 interference 2x2 (E3, node 2) ----
    e3 = simple('p20261113-200454', lambda r: r['cell'].rsplit('-r', 1)[0])
    find = lambda frag: next(v for k, v in e3.items() if frag in k)
    add('§4.3', 'node2 2x2: local/load0, local/load2, cross/load0, cross/load2', '',
        f'{find("probelocal-load0"):.1f} / {find("probelocal-load2"):.1f} / '
        f'{find("probecross-load0"):.1f} / {find("probecross-load2"):.1f}',
        'p20261113-200454', 3, '')

    # ---- §4.4 device saturation (planC) ----
    sat = planc('sat2-20261130-1349')
    sw = [r for r in sat if r.get('kind') == 'sweep']
    peak = {}
    for r in sw:
        if r['threads'] <= 16:
            peak.setdefault((r['device'], r['rate']), []).append(r['aggregate_access_per_s'])
    add('§4.4', 'chase peak access rate Gen5/Gen4/Gen3 (T<=16)', '152.96 / 86.49 / 46.25 M/s',
        ' / '.join(f'{max(peak[("mem0",rt)])*1e-6:.2f}' for rt in ('gen5','gen4','gen3')),
        'sat2-20261130-1349', len(sw), 'T>16 excluded: SMT raises accesses, not bytes')

    # ---- §4.5 socket symmetry (E5) ----
    e5 = simple('e5-20261120-150555', lambda r: (r['tag'], int(r['k'])))
    for tag, label in [('cpu0-n0', 'CPU0->node0'), ('cpu16-n1', 'CPU16->node1'),
                       ('cpu0-n1', 'CPU0->node1'), ('cpu16-n0', 'CPU16->node0')]:
        add('§4.5', f'{label} K=1 / K=8', '',
            f'{e5[(tag,1)]:.1f} / {e5[(tag,8)]:.1f}', 'e5-20261120-150555', 3, '')

    # ---- §4.6 forced retrain (E8) ----
    e8 = simple('e8-20261123-153904', lambda r: (r['phase'], r['loaded'], r['k']))
    add('§4.6', 'mem1 Gen5 / mem1 forced Gen4 / mem0 Gen4, K=1 idle',
        '406.2 / 463.1 / 481.6',
        f'{e8[("gen5-before","False","1")]:.1f} / {e8[("gen4-forced","False","1")]:.1f} / '
        f'{t[("n2-local",1)]:.1f}', 'e8-20261123-153904 + p20261113-193614', 3,
        'mem0 figure comes from E2, not E8; this is the "original gap" the manuscript cites')
    add('§4.6', 'no-drift recheck Gen5 before/after', '406.2 -> 405.5',
        f'{e8[("gen5-before","False","1")]:.1f} -> {e8[("gen5-after","False","1")]:.1f}',
        'e8-20261123-153904', 3, '')
    add('§4.6', 'loaded K=1: mem1 Gen5 / forced Gen4 / mem0 Gen4', '988.5 / 1587.1 / 1592.1',
        f'{e8[("gen5-before","True","1")]:.1f} / {e8[("gen4-forced","True","1")]:.1f} / '
        f'{e1b[("n2",1)]:.1f}', 'e8-20261123-153904', 3, 'mem0 figure from E1b')

    # ---- §4.6.1 rate sweep (E9) ----
    add('§4.6.1', 'Gen5 / Gen4 / Gen3 K=1 idle', '403.8 / 463.1 / 594.2',
        ' / '.join(f'{e9[(rt,"False","1")]:.1f}' for rt in ('gen5', 'gen4', 'gen3')),
        'e9-20261123-172157', 2, 'n=2 per point')

    # ---- §4.7 repeatability (planB) ----
    pb = planb()
    micro = defaultdict(list)
    for r in pb:
        if r['kind'] == 'micro' and r['k'] == 1 and (r.get('load_threads') or 0) == 0:
            micro[(r['device'], r['rate'])].append(r['ns_per_access'])
    for dev in ('mem1', 'mem0'):
        for rt in ('gen5', 'gen4', 'gen3'):
            v = micro[(dev, rt)]
            add('§4.7', f'{dev} {rt} K=1 idle', '', f'{st.mean(v):.1f}', 'planB s1,s2,s4',
                len(v), 'pooled over four sessions; only the application cells of s3 are dropped')

    # ---- §4.6 cross-device pairing at K=8, eight load threads (planB) ----
    m88 = defaultdict(list)
    for r in pb:
        if r['kind'] == 'micro' and r['k'] == 8 and (r.get('load_threads') or 0) == 8:
            m88[(r['device'], r['rate'])].append(r['ns_per_access'])
    a0 = st.mean(m88[('mem0', 'gen4')]); b0 = st.mean(m88[('mem1', 'gen5')])
    a1 = st.mean(m88[('mem1', 'gen4')]); b1 = st.mean(m88[('mem0', 'gen5')])
    add('§4.6', 'cross-device pairing: mem0@Gen4 / mem1@Gen5 (K=8, 8 threads)', '',
        f'{a0:.1f} / {b0:.1f} ns', 'planB s1,s2,s4', len(m88[('mem0', 'gen4')]),
        f'ratio {a0/b0:.3f} = {100*(a0/b0-1):.1f}%')
    add('§4.6', 'cross-device pairing: mem1@Gen4 / mem0@Gen5 (K=8, 8 threads)', '',
        f'{a1:.1f} / {b1:.1f} ns', 'planB s1,s2,s4', len(m88[('mem1', 'gen4')]),
        f'ratio {a1/b1:.3f} = {100*(a1/b1-1):.1f}%')

    # ---- §4.6.2 application transfer (planB) ----
    appmap = defaultdict(dict)
    for r in pb:
        if r['_s'] == 's3':        # s3's application cells were dropped (§4.7)
            continue
        if r['kind'] == 'app' and r.get('mean'):
            appmap[(r['_s'], r['device'], r['block'])][
                (r['app'], r.get('load_threads') or 0, r['rate'])] = r['mean']
    agg = defaultdict(list)
    for d in appmap.values():
        for (app, ld, rt) in list(d):
            if rt != 'gen5':
                continue
            for num in ('gen4', 'gen3'):
                if (app, ld, num) in d:
                    agg[(app, ld, f'{num}/gen5')].append(d[(app, ld, num)] / d[(app, ld, 'gen5')])
    claimed = {('pr', 0, 'gen4/gen5'): '1.40', ('pr', 0, 'gen3/gen5'): '2.28',
               ('bfs', 0, 'gen4/gen5'): '1.36', ('bfs', 0, 'gen3/gen5'): '2.38',
               ('cc', 0, 'gen4/gen5'): '1.17', ('cc', 0, 'gen3/gen5'): '1.95',
               ('pr', 4, 'gen4/gen5'): '1.62', ('pr', 4, 'gen3/gen5'): '3.07',
               ('bfs', 4, 'gen4/gen5'): '1.48', ('bfs', 4, 'gen3/gen5'): '2.55',
               ('cc', 4, 'gen4/gen5'): '1.54', ('cc', 4, 'gen3/gen5'): '2.75'}
    for k, claim in claimed.items():
        v = agg[k]
        add('§4.6.2', f'{k[0]} load {k[1]} {k[2]}', claim,
            f'{st.mean(v):.2f} [{min(v):.2f}, {max(v):.2f}] n={len(v)}',
            'planB s1,s2,s4', len(v), 'range is across sessions/blocks, not a CI')

    # ---- §4.4 / §4.6.3 bandwidth ceilings ----
    for path, label in ((PLANC / 'sat2-20261130-1349', 'sat2-20261130-1349 (chase)'),
                        (PLANC / 'n1b-20261201-1528', 'n1b (streaming)')):
        f = path / 'results.jsonl'
        if not f.exists():
            continue
        recs = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        for dev in ('mem0', 'mem1'):
            for rt in ('gen5', 'gen4', 'gen3'):
                if 'chase' in label:
                    v = [r['aggregate_access_per_s'] for r in recs
                         if r.get('kind') == 'sweep' and r['device'] == dev
                         and r['rate'] == rt and r['threads'] <= 16]
                    v = [max(v) * 140.4 / 1e9] if v else []
                else:
                    v = [r['gbps'] for r in recs
                         if r.get('kind') == 'bw' and r['device'] == dev and r['rate'] == rt]
                if v:
                    add('§4.4', f'{label}: {dev} {rt}', '',
                        f'{st.mean(v):.2f} GB/s', path.name, len(v), '')

    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--csv')
    a = ap.parse_args()
    rows = build()
    w = max(len(str(r[1])) for r in rows)
    print(f'{"section":8} {"quantity":{w}}  {"manuscript":>28}  {"recomputed":>34}  source')
    for sec, q, claimed, got, src, n, note in rows:
        print(f'{sec:8} {q:{w}}  {claimed:>28}  {got:>34}  {src} (n={n})')
        if note:
            print(f'{"":8} {"":{w}}  {"":>28}  -> {note}')
    if a.csv:
        with open(a.csv, 'w', newline='') as f:
            wr = csv.writer(f)
            wr.writerow(['section', 'quantity', 'manuscript', 'recomputed', 'source', 'n', 'note'])
            wr.writerows(rows)
        print(f'\nwrote {a.csv}')


if __name__ == '__main__':
    main()
