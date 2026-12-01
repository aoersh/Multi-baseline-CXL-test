# Plan C, item 1: rule out device saturation (§4.4)

`PAPER_DRAFT.md` §4.4 currently says the decisive experiment is absent. The
reviewer's objection is that the Gen4 device may be slower because it is at its
service limit, not because the link is narrow. This directory supplies that
experiment.

## What makes it possible

`cxl_pmu_mem0.0` and `cxl_pmu_mem1.0` are device-scoped uncore PMUs
(`cpumask=0`, types 193 and 192) exposing `m2s_req_memrd`, `ddr_casrd`,
`ddr_caswr`, `s2m_ndr_cmp` and `clock_ticks` per device. Because they are
device-scoped, a separate reader process measures traffic on the device while a
multi-threaded load runs, which is what the earlier single-process bandwidth
attempts could not do.

Why the earlier attempt failed: `perf stat` around a whole `multichase`
process also counts the several seconds of ring initialisation. In the E9 data
943 718 probe accesses were accompanied by 214 871 358 `m2s_req_memrd` events.
Counters are now read only inside the timed loop (`multichase --pmu`) or by a
reader started after warm-up, so initialisation cannot leak in.

## Tools

| File | Role |
|---|---|
| `cxlcount.c` | opens all device counters, sleeps N seconds, prints counts and rates |
| `saturate.py` | calibration + rate/thread sweep; imports `planB-20261124/campaign.py` for retrain and knob handling |
| `analyze_sat.py` | turns the sweep into the discriminating quantities |
| `../planA-20261113/multichase.c` | now takes `--pmu`, which reads the counters inside the measure window (off by default) |

## The test

* **Calibration.** Run a probe bound to mem1 only and confirm mem0's counters
  stay near zero, and the converse. This is what makes "per-device" mean
  per-device. Also fixes counts per access, so counters can be converted to
  bytes without assuming 64 B.
* **Sweep.** For each negotiated rate (Gen5, Gen4, Gen3) and each device, run
  1/2/4/8/16 independent K=8 probes on the device's socket and read both
  devices' counters over the same window.
* **Discriminator.** Link-limited means `m2s_req_memrd/s` plateaus at the
  link's deliverable line rate, which differs between Gen5 and Gen4, while
  `ddr_casrd/s` stays below any ceiling. Device-limited means `ddr_casrd/s`
  plateaus at the *same* value at every rate. The probe's own aggregate rate is
  an independent check on the counter-derived rate.

## Running

    sudo python3 -I saturate.py --stage all --out runs/sat-$(date +%Y%m%d-%H%M)
    ./analyze_sat.py runs/sat-*

Smoke test without root (counters will report `no counters opened`):

    python3 -I saturate.py --stage sweep --dry --threads 1,2 --out runs/dry

One full sweep is 2 devices x 3 rates x 5 thread counts = 30 cells at roughly
12 s each, about 7 minutes, plus retrain time.

## N1: is the Gen5 plateau the link or the probe?

`sat2-20261130-1349` leaves one question open: at Gen5 the chase probe reaches
70% of nominal, but its aggregate rate still rose 19% from T=8 to T=16 while
Gen4 and Gen3 were flat. Two additions close it.

**N1a, same instrument, more probes.** The pool now continues past the 16
hardware threads campaign.py used (15 physical cores plus one sibling of the
probe CPU) into the socket's remaining SMT siblings, 31 in total. The first 16
entries are unchanged, so every T <= 16 cell reproduces. Beyond 16 the probes
share physical cores, so the discriminator is aggregate access rate and
`ddr_casrd/s`, not per-probe rate; each record now carries `cpus` and
`physical_cores`.

    sudo python3 -I saturate.py --stage sweep --threads 1,2,4,8,16,24,31 \
         --out runs/n1a-$(date +%Y%m%d-%H%M)

**N1b, an independent instrument.** `bwsweep.py` drives a streaming reader
(`planB-20261124/bw.c`, OpenMP, no load-queue limit) at each forced rate and
reports GB/s against both the nominal rate and the chase probe's ceiling. It
also fixes a unit error in `bw.c`, which reported GiB/s labelled GB/s: the
buffer is `gb * 2^30` bytes, so the printed figure was 7.4% high.

    sudo python3 -I bwsweep.py --out runs/n1b-$(date +%Y%m%d-%H%M)

Decision rule: if Gen5 rises with threads while Gen4/Gen3 stay flat, the Gen5
ceiling was probe-limited and §4.4 must report it as a lower bound; if all
three are flat, the ratio argument stands unchanged. Threshold to watch: at
more than 24.9 GB/s the Gen4/Gen5 ratio falls below the nominal 0.5, and at
more than 26.6 GB/s the Gen3/Gen5 ratio falls below 0.25, so §4.4's "slightly
above nominal" sentence no longer holds.

## Constraints

Root is required twice: `setpci` for the retrain, and `perf_event_paranoid=4`
for the counters. Rates below Gen3 are refused; Gen2 crashed the machine in E9.

`bwsweep.py` allocates `--gb` per run on the device's node; 31 probes at 1 GiB
each need about 31 GiB of the target node, so check `numactl -H` first when
running the T=31 point on node 2.
