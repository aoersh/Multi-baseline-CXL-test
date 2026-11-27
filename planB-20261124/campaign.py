#!/usr/bin/env python3
"""Campaign driver: link rate x device x workload, repeated independently.

One invocation == one session (one boot). Each session runs `--blocks` blocks.
Within a block every (device, rate) cell is visited once, in randomized order,
with a forced retrain before each visit. Cells carry a local-DRAM reference so
that system-state drift between sessions can be normalised out.

Micro cells : multichase K=1 idle, K=8 at 0/1/2/4/8 load threads (MLC stream).
App cells   : GAPBS pr/cc/bfs idle and under 4-thread load; Redis GET
              (p1 and p16) on a server whose whole dataset is on the device.

Run as root:  sudo python3 -I campaign.py --blocks 1 --out runs/<name>
"""
import argparse, json, os, random, re, signal, subprocess, sys, time, socket
from pathlib import Path

PLANA = Path('/home/hjy/tools/experiments/cxl-tail-20261109/planA-20261113')
MC, MLC = PLANA / 'multichase', Path('/home/hjy/projects/HotPageScheduling/third_party/intel-mlc/Linux/mlc')
GAPBS = Path('/home/hjy/tools/src-planB/gapbs')
GRAPH = Path('/home/hjy/tools/src-planB/graphs/kron26.sg')
REDIS = Path('/home/hjy/tools/src-planB/redis/src')
LUA = Path(__file__).resolve().parent / 'fill.lua'
BW = Path(__file__).resolve().parent / 'bw'

LNKCTL, LNKCTL2, RETRAIN, HASD = 'CAP_EXP+10.w', 'CAP_EXP+30.w', 0x20, 0x0400
RATES = [('gen5', 5, 32.0), ('gen4', 4, 16.0), ('gen3', 3, 8.0)]
MINGT = 8.0                      # never train below Gen3 (Gen2 rebooted the box)
DEVICES = [
    dict(name='mem0', port='0000:32:02.0', ep='0000:33:00.0', node=2,
         probe=0, pool=list(range(1, 16)) + [32],
         dpref_cpu=0, dpref_node=0),
    dict(name='mem1', port='0000:b3:02.0', ep='0000:b4:00.0', node=3,
         probe=16, pool=list(range(17, 32)) + [48],
         dpref_cpu=16, dpref_node=1),
]
LOADS = [0, 1, 2, 4, 8]
APP_LOADS = [0, 4]
VHOST = 'cxl-pmu'
RUNDIR = None
ORIG = {}
DRY = False

def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw).stdout.strip()

def log(msg):
    line = f'{time.strftime("%H:%M:%S")} {msg}'
    print(line, flush=True)
    with open(RUNDIR / 'session.log', 'a') as f:
        f.write(line + '\n')

def read_reg(bdf, reg):
    out = sh(['setpci', '-s', bdf, reg])
    return int(out, 16) if out else None

def write_reg(bdf, reg, val):
    subprocess.run(['setpci', '-s', bdf, f'{reg}={val:04x}'], check=True)

def speed(bdf):
    try:
        return float(open(f'/sys/bus/pci/devices/{bdf}/current_link_speed').read().split()[0])
    except OSError:
        return 0.0

def both_speed(d):
    return min(speed(d['port']), speed(d['ep']))

def width(bdf):
    try:
        return int(open(f'/sys/bus/pci/devices/{bdf}/current_link_width').read())
    except OSError:
        return 0

def both_width(d):
    return min(width(d['port']), width(d['ep']))

def force_rate(d, enc, gt, timeout=25):
    if DRY:
        log(f'DRY skip retrain {d["name"]} -> {gt} GT/s (currently {both_speed(d)})')
        return True
    if gt < MINGT:
        raise SystemExit('refusing to train below Gen3')
    lc2 = (ORIG[d['port']][1] & ~0x000F) | enc | HASD
    write_reg(d['port'], LNKCTL2, lc2)
    write_reg(d['port'], LNKCTL, ORIG[d['port']][0] | RETRAIN)
    for attempt in range(3):
        t = time.time() + timeout
        while time.time() < t:
            cur = both_speed(d)
            if (cur >= 31.9) if gt == 32.0 else (abs(cur - gt) < 0.1):
                time.sleep(0.5)                  # let the link settle
                break
            time.sleep(0.25)
        else:
            log(f'FATAL {d["name"]} did not reach {gt} GT/s: {both_speed(d)}')
        w = both_width(d)
        if w >= ORIG.get('width', {}).get(d['name'], 1):
            return True
        log(f'WARN {d["name"]} trained {gt} GT/s but only x{w} wide; retraining (attempt {attempt+1})')
        write_reg(d['port'], LNKCTL, ORIG[d['port']][0] | RETRAIN)
        time.sleep(3)
    log(f'FATAL {d["name"]} stuck at x{both_width(d)} at {gt} GT/s')

def restore_link(d):
    if DRY:
        return True
    write_reg(d['port'], LNKCTL2, ORIG[d['port']][1])
    write_reg(d['port'], LNKCTL, ORIG[d['port']][0] | RETRAIN)
    t = time.time() + 25
    while time.time() < t:
        if both_speed(d) >= 31.9:
            return True
        time.sleep(0.25)
    log(f'WARN {d["name"]} restore failed, at {both_speed(d)} GT/s')
    return False

def snapshot():
    snap = {'boot_id': open('/proc/sys/kernel/random/boot_id').read().strip(),
            'time': time.strftime('%Y-%m-%dT%H:%M:%S'),
            'uptime_s': float(open('/proc/uptime').read().split()[0])}
    for k in ('numa_balancing',):
        snap[k] = open(f'/proc/sys/kernel/{k}').read().strip()
    for c in (0, 16):
        try:
            snap[f'cpu{c}_governor'] = open(f'/sys/devices/system/cpu/cpu{c}/cpufreq/scaling_governor').read().strip()
            snap[f'cpu{c}_mhz'] = int(open(f'/sys/devices/system/cpu/cpu{c}/cpufreq/scaling_cur_freq').read()) // 1000
        except OSError:
            pass
    unc = {}
    for p in Path('/sys/devices/system/cpu/intel_uncore_frequency').glob('*'):
        try:
            unc[p.name] = (int((p / 'min_freq_khz').read_text()) // 1000,
                           int((p / 'max_freq_khz').read_text()) // 1000)
        except OSError:
            pass
    snap['uncore_mhz'] = unc
    try:
        snap['no_turbo'] = open('/sys/devices/system/cpu/intel_pstate/no_turbo').read().strip()
    except OSError:
        pass
    snap['links'] = {d['name']: {'port': speed(d['port']), 'ep': speed(d['ep'])} for d in DEVICES}
    snap['loadavg'] = open('/proc/loadavg').read().split()[:3]
    return snap

def set_knobs():
    """Pin frequency so that session-to-session drift is not the variable."""
    if DRY:
        log('DRY skip knobs')
        return
    for d in DEVICES:
        ORIG[d['port']] = (read_reg(d['port'], LNKCTL), read_reg(d['port'], LNKCTL2))
        if ORIG[d['port']][0] is None:
            raise SystemExit(f'cannot read link registers of {d["port"]}')
    ORIG['numa_balancing'] = open('/proc/sys/kernel/numa_balancing').read().strip()
    open('/proc/sys/kernel/numa_balancing', 'w').write('0')
    ORIG['gov'] = {}
    for p in sorted(Path('/sys/devices/system/cpu').glob('cpu[0-9]*/cpufreq/scaling_governor')):
        try:
            ORIG['gov'][p.parts[-3]] = p.read_text().strip()
            p.write_text('performance')
        except OSError:
            pass
    ORIG['width'] = {d['name']: both_width(d) for d in DEVICES}
    p = Path('/sys/devices/system/cpu/intel_pstate/no_turbo')
    if p.exists():
        ORIG['no_turbo'] = p.read_text().strip()
        p.write_text('1')
    ORIG['uncore'] = {}
    for p in Path('/sys/devices/system/cpu/intel_uncore_frequency').glob('*'):
        try:
            mn, mx = p / 'min_freq_khz', p / 'max_freq_khz'
            ORIG['uncore'][p.name] = (int(mn.read_text()), int(mx.read_text()))
            mx.write_text(str(ORIG['uncore'][p.name][1]))   # raise ceiling first
            mn.write_text(str(ORIG['uncore'][p.name][1]))   # then pin floor to it
        except OSError:
            pass
    log('knobs pinned; ' + json.dumps(snapshot()['uncore_mhz']))

def restore_all():
    if DRY:
        log('DRY skip restore; links ' + json.dumps(snapshot()['links']))
        return
    for d in DEVICES:
        try:
            if d['port'] in ORIG:
                restore_link(d)
        except Exception as e:
            log(f'WARN restore {d["name"]}: {e}')
    try:
        if 'numa_balancing' in ORIG:
            open('/proc/sys/kernel/numa_balancing', 'w').write(ORIG['numa_balancing'])
        for cpu, gov in ORIG.get('gov', {}).items():
            try:
                Path(f'/sys/devices/system/cpu/{cpu}/cpufreq/scaling_governor').write_text(gov)
            except OSError:
                pass
        if 'no_turbo' in ORIG:
            Path('/sys/devices/system/cpu/intel_pstate/no_turbo').write_text(ORIG['no_turbo'])
        for name, (mn, mx) in ORIG.get('uncore', {}).items():
            base = Path('/sys/devices/system/cpu/intel_uncore_frequency') / name
            (base / 'min_freq_khz').write_text(str(mn))
            (base / 'max_freq_khz').write_text(str(mx))
    except Exception as e:
        log(f'WARN restore knobs: {e}')
    log('restored: ' + json.dumps(snapshot()['links']))

# ---------------- record ----------------
def emit(rec):
    rec['ts'] = time.time()
    with open(RUNDIR / 'results.jsonl', 'a') as f:
        f.write(json.dumps(rec) + '\n')

# ---------------- load ----------------
class Load:
    def __init__(self, cpus, node):
        self.cpus, self.node, self.p, self.fh = cpus, node, None, None
    def __enter__(self):
        if not self.cpus:
            return self
        cfg = RUNDIR / f'load-{self.node}-{len(self.cpus)}.cfg'
        cfg.write_text(f'{",".join(map(str, self.cpus))} R seq 256m dram {self.node}\n')
        self.fh = open(cfg.with_suffix('.txt'), 'a')
        self.p = subprocess.Popen([str(MLC), '--loaded_latency', '-T', '-e',
                                   f'-o{cfg}', '-d0', '-t600'],
                                  stdout=self.fh, stderr=subprocess.STDOUT,
                                  preexec_fn=os.setsid)
        time.sleep(4.0 + 0.5 * len(self.cpus))
        return self
    def __exit__(self, *exc):
        if self.p:
            try:
                os.killpg(os.getpgid(self.p.pid), signal.SIGTERM)
                self.p.wait(timeout=10)
            except Exception:
                pass
        if self.fh:
            self.fh.close()

# ---------------- workloads ----------------
def micro(d, k, load_cpus, tag):
    dpath = RUNDIR / 'micro' / tag
    dpath.mkdir(parents=True, exist_ok=True)
    with Load(load_cpus, d['node']):
        p = subprocess.run(['numactl', f'--physcpubind={d["probe"]}',
                            f'--membind={d["node"]}', str(MC), '--size-mb', '4096',
                            '--stride', '64', '--k', str(k), '--samples', '943718',
                            '--label', str(dpath / 'mc')],
                           capture_output=True, text=True, timeout=900)
    (dpath / 'stdout.txt').write_text(p.stdout + p.stderr)
    m = re.search(r'ns_per_access ([\d.]+)', p.stdout.split('# summary')[-1]) if '# summary' in p.stdout else None
    rec = {'kind': 'micro', 'device': d['name'], 'k': k, 'load_threads': len(load_cpus),
           'ns_per_access': float(m.group(1)) if m else None,
           'numa_maps': re.findall(r'numa_maps:[^\n]*', p.stdout)}
    if not m:
        log(f'WARN no ns_per_access in {tag}')
    return rec

def bwprobe(d, tag):
    """Achievable streaming read bandwidth at this negotiated rate.

    The latency probe cannot see a narrow or degraded link. PR and BFS move
    far more bytes per unit compute than the chase probe does, so this is the
    control that separates the latency and bandwidth components of an
    application slowdown.
    """
    cpus = ','.join(str(c) for c in d['pool'][:8])
    p = subprocess.run(['numactl', f'--physcpubind={cpus}', f'--membind={d["node"]}',
                        str(BW), '4', '8'], capture_output=True, text=True, timeout=600)
    m = re.search(r'BWRESULT gb=(\d+) seconds=([\d.]+) gbps=([\d.]+)', p.stdout)
    if not m:
        log(f'WARN bandwidth probe produced no result in {tag}')
        return None
    return {'kind': 'bw', 'device': d['name'], 'gb': int(m.group(1)),
            'seconds': float(m.group(2)), 'gbps': float(m.group(3))}

def gapbs(d, app, args, threads, tag):
    env = dict(os.environ, OMP_NUM_THREADS=str(threads), OMP_PROC_BIND='true',
               OMP_PLACES='{' + '},{'.join(map(str, [d['probe'] + i for i in range(threads)])) + '}')
    cpu = ','.join(str(d['probe'] + i) for i in range(threads))
    p = subprocess.run(['numactl', f'--physcpubind={cpu}', f'--membind={d["node"]}',
                        str(GAPBS / app)] + args + ['-f', str(GRAPH)],
                       capture_output=True, text=True, env=env, timeout=3600)
    (RUNDIR / 'apps' / f'{tag}.txt').parent.mkdir(exist_ok=True)
    (RUNDIR / 'apps' / f'{tag}.txt').write_text(p.stdout + p.stderr)
    trials = [float(x) for x in re.findall(r'^Trial Time:\s+([\d.]+)', p.stdout, re.M)]
    return {'kind': 'app', 'app': app, 'device': d['name'], 'threads': threads,
            'trials': trials,
            'mean': sum(trials) / len(trials) if trials else None}

def redis_start(d):
    sock = RUNDIR / f'redis-{d["name"]}.sock'
    srv = subprocess.Popen(['numactl', f'--physcpubind={d["probe"]}', f'--membind={d["node"]}',
                            str(REDIS / 'redis-server'), '--port', '0', '--unixsocket', str(sock),
                            '--save', '', '--appendonly', 'no', '--logfile', str(RUNDIR / f'redis-{d["name"]}.log')])
    time.sleep(1.5)
    t0 = time.time()
    for c in range(20):
        subprocess.run([str(REDIS / 'redis-cli'), '-s', str(sock), 'EVAL', LUA.read_text(), '0',
                        str(c * 1000000), str((c + 1) * 1000000), '1024'], check=True,
                       capture_output=True)
    log(f'redis {d["name"]} filled in {time.time()-t0:.0f}s, used '
        + sh([str(REDIS / 'redis-cli'), '-s', str(sock), 'info', 'memory']).split('used_memory_human:')[1].split()[0])
    return srv, sock

def redis_bench(d, sock, pipe, tag, clients=50, threads=4, n=3000000):
    cl_cpu = ','.join(str(c) for c in d['pool'][7:7 + threads])
    p = subprocess.run(['numactl', f'--physcpubind={cl_cpu}', '--membind=0' if d['node'] == 2 else '--membind=1',
                        str(REDIS / 'redis-benchmark'), '-s', str(sock), '-c', str(clients),
                        '--threads', str(threads), '-n', str(n), '-r', '20000000', '-d', '1024',
                        '-P', str(pipe), '-t', 'get'], capture_output=True, text=True, timeout=1800)
    (RUNDIR / 'apps' / f'{tag}.txt').parent.mkdir(exist_ok=True)
    (RUNDIR / 'apps' / f'{tag}.txt').write_text(p.stdout + p.stderr)
    txt = p.stdout
    def pct(q):
        m = re.search(rf'^\s*{q}%\s*<=\s*([\d.]+) milliseconds', txt, re.M)
        return float(m.group(1)) if m else None
    m = re.search(r'([\d.]+) requests completed in ([\d.]+) seconds', txt)
    info = sh([str(REDIS / 'redis-cli'), '-s', str(sock), 'info', 'stats'])
    def istat(k):
        mm = re.search(rf'^{k}:(\d+)', info, re.M)
        return int(mm.group(1)) if mm else None
    hits, misses = istat('keyspace_hits'), istat('keyspace_misses')
    return {'kind': 'redis', 'device': d['name'], 'pipe': pipe,
            'rps': float(m.group(1)) / float(m.group(2)) if m else None,
            'p50': pct('50.000'), 'p99': pct('99.219') or pct('99.000'),
            'p999': pct('99.902'), 'p9999': pct('99.990') or pct('99.988'),
            'hits': hits, 'misses': misses,
            'hit_rate': hits / (hits + misses) if hits is not None and (hits + misses) else None}

# ---------------- cells ----------------
def cell(d, rate_label, enc, gt, block, rep, do_apps):
    tag = f'b{block}-{d["name"]}-{rate_label}-r{rep}'
    force_rate(d, enc, gt)
    t0 = time.time()
    base = {'block': block, 'rep': rep, 'dry': DRY, 'rate': rate_label, 'gt': gt,
            'constructed_gt': gt, 'observed_gt': both_speed(d),
            'observed_width': both_width(d), 'width_at_start': ORIG.get('width', {}).get(d['name']),
            'gov_sample': [open(f'/sys/devices/system/cpu/cpu{c}/cpufreq/scaling_governor').read().strip()
                           for c in (d['probe'], d['probe'] + 3) if Path(f'/sys/devices/system/cpu/cpu{c}/cpufreq/scaling_governor').exists()],
            'device': d['name'], 'node': d['node'], 'tag': tag,
            'session': RUNDIR.name, 'boot_id': snapshot()['boot_id']}
    recs = []
    # DRAM reference: same probe CPU, on its own socket's local memory
    r = micro(dict(d, node=d['dpref_node'], probe=d['dpref_cpu']),
              1, [], tag + '-dramref'); r['kind'] = 'dramref'
    recs.append(r)
    # idle + loaded micro
    recs.append(micro(d, 1, [], tag + '-k1-l0'))
    for nl in LOADS[1:]:
        recs.append(micro(d, 8, d['pool'][:nl], f'{tag}-k8-l{nl}'))
    b = bwprobe(d, tag + '-bw')
    if b:
        recs.append(b)
    if do_apps:
        for app, a in (('pr', ['-i', '20', '-t', '1e-4', '-n', '4']), ('cc', ['-n', '8']), ('bfs', ['-n', '16'])):
            with Load([], d['node']):
                r = gapbs(d, app, a, 8, f'{tag}-{app}-l0'); recs.append(r)
            with Load(d['pool'][8:12], d['node']):
                r = gapbs(d, app, a, 8, f'{tag}-{app}-l4'); r['load_threads'] = 4; recs.append(r)
        for pipe in (1, 16):
            for k in range(3):
                r = redis_bench(d, RUNDIR / f'redis-{d["name"]}.sock', pipe, f'{tag}-redis-p{pipe}-{k}')
                r['sub_rep'] = k
                recs.append(r)
    for r in recs:
        r.update({k: v for k, v in base.items() if k not in r})
        emit(r)
    log(f'{tag} {gt:.0f}GT/s ok in {time.time()-t0:.0f}s')

def main():
    global RUNDIR
    ap = argparse.ArgumentParser()
    ap.add_argument('--blocks', type=int, default=1)
    ap.add_argument('--out', required=True)
    ap.add_argument('--apps', choices=['1', '0'], default='1')
    ap.add_argument('--devices', default='mem0,mem1')
    ap.add_argument('--rates', default='gen5,gen4,gen3')
    ap.add_argument('--seed', type=int, default=None)
    ap.add_argument('--dry', action='store_true', help='do not touch PCIe or system knobs (non-root pipeline test)')
    a = ap.parse_args()
    global DRY
    DRY = a.dry
    if os.geteuid() != 0 and not DRY:
        sys.exit('must run as root')
    RUNDIR = Path(a.out).resolve(); RUNDIR.mkdir(parents=True, exist_ok=True)
    want = {kv: (enc, gt) for kv, enc, gt in RATES}
    rates = [(k, *want[k]) for k in a.rates.split(',')]
    devs = [d for d in DEVICES if d['name'] in a.devices.split(',')]
    (RUNDIR / 'params.json').write_text(json.dumps({'args': vars(a), 'rates': rates,
                                                    'devices': [d['name'] for d in devs]}, indent=1))
    for s in ('micro', 'apps'):
        (RUNDIR / s).mkdir(exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: (restore_all(), sys.exit(1)))
    try:
        set_knobs()
        emit({'kind': 'session-start', 'snapshot': snapshot()})
        servers = {}
        if a.apps == '1':
            for d in devs:
                servers[d['name']] = redis_start(d)
        rng = random.Random(a.seed)
        for block in range(a.blocks):
            cells = [(d, r) for d in devs for r in rates]
            rng.shuffle(cells)
            for rep, (d, (label, enc, gt)) in enumerate(cells):
                cell(d, label, enc, gt, block, rep, a.apps == '1')
        emit({'kind': 'session-end', 'snapshot': snapshot()})
    finally:
        for d, (srv, sock) in list((locals().get('servers') or {}).items()):
            subprocess.run([str(REDIS / 'redis-cli'), '-s', str(sock), 'shutdown', 'nosave'],
                           capture_output=True)
        restore_all()

if __name__ == '__main__':
    main()
