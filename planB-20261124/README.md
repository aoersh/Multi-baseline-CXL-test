# Plan B: repeatability of the Gen3/4/5 effect, and application-level workloads

Companion to `PAPER_DRAFT.md` §4.6 / §4.6.1 and to the "no application-level
workload" limitation in §5.3.

## What this adds

1. **Repeatability with the right unit of repetition.** The earlier data
   (E8, E9) repeated *runs* inside one link-training state. Here each cell is
   one forced-retrain visit, and the campaign repeats whole blocks with a
   randomized rate order. Uncertainty is reported as a cluster bootstrap over
   cells, not over samples.
2. **Application-level workloads.** GAPBS `pr`/`cc`/`bfs` (scale-26 Kronecker,
   67M vertices) and Redis GET (20M x 1 KiB keys) serve as the real-application
   transfer. Both are bound to the CXL device node; the micro workload runs in
   the same cell so that application slowdown and micro latency gap can be
   compared directly.
3. **A same-cell DRAM reference** so that session-to-session system drift (the
   12.6% shift seen in E9) can be normalized out before comparing sessions.

## Constraints discovered on this box

- The 16 GT/s state no longer occurs naturally: after the E9 reboot both
  devices train at 32 GT/s. Every Gen3/4/5 point is therefore produced by
  forcing `Target Link Speed` on the upstream port and retraining.
- Forcing **below Gen3 crashed the machine** during E9. `campaign.py` refuses
  any rate below 8 GT/s.
- `setpci` and the frequency knobs need root. Campaign runs must be started by
  the user.
- `numa_balancing` was on and is turned off for the duration of a session, then
  restored. Uncapped turbo is also turned off and uncore frequency is pinned
  (floor = ceiling); all original values are logged in the session snapshot and
  restored on exit, including on SIGTERM.
- The governor is pinned to `performance` on **every** CPU. Writing it to the
  probe CPU alone is not enough: GAPBS runs 8 threads and Redis clients run 4,
  so the other cores stay on `powersave` and drift between boots. Measured on
  2026-11-27: socket 0 sat at 3.3 GHz while socket 1 reached 3.8 GHz, a 30%
  difference in GAPBS runtime with identical memory placement.
- Every cell records `observed_width` against `width_at_start`. A link can
  train at half width at the requested speed, which latency probes do not show
  but bandwidth-bound applications do; `force_rate` retrains up to three times
  rather than accept a narrow link.

## Layout

| Path | What |
|---|---|
| `campaign.py` | the driver; one invocation = one session on one boot |
| `fill.lua` | Redis dataset loader (exact `key:%012llu` format of `redis-benchmark -r`) |
| `analyze_planB.py` | aggregation, bootstrap CIs, DRAM-normalized ratios, L = C + P*r |
| `/home/hjy/tools/src-planB/` | GAPBS, Redis 7.2.6, 9 GB `kron26.sg` (not in git) |

## Workload cells per (device, rate)

- `dramref`: `multichase` K=1 on the socket-local DRAM, same probe CPU
- `micro`: K=1 idle; K=8 at 1/2/4/8 MLC load threads on the same socket
- `apps`: `pr`, `cc`, `bfs` at 8 threads, idle and under 4-thread MLC load
- `redis`: GET at pipeline 1 and 16, 3 runs each, p50/p99/p99.9/p99.99 + hit rate

Device/CPU map (from `run_e2b_scaling.py`):

| Device | Port (retrained) | Endpoint | Node | Probe | Pool |
|---|---|---|---|---|---|
| mem0 | `0000:32:02.0` | `0000:33:00.0` | 2 | 0 | 1-15,32 |
| mem1 | `0000:b3:02.0` | `0000:b4:00.0` | 3 | 16 | 17-31,48 |

One cell ≈ 400 s with applications, so one block (2 devices x 3 rates) ≈ 40 min.

## Running

Non-root pipeline test (no PCIe access, no knob changes):

    ./campaign.py --dry --devices mem1 --rates gen5 --out runs/dry-check

The real campaign, one block per session. Run one per boot, three boots:

    sudo python3 -I campaign.py --blocks 1 --seed 1 --out runs/s1-$(date +%Y%m%d-%H%M)
    sudo python3 -I campaign.py --blocks 1 --seed 2 --out runs/s2-$(date +%Y%m%d-%H%M)
    sudo python3 -I campaign.py --blocks 1 --seed 3 --out runs/s3-$(date +%Y%m%d-%H%M)

Within-session variance, one boot with four blocks (≈2.7 h):

    sudo python3 -I campaign.py --blocks 4 --seed 4 --out runs/s4-$(date +%Y%m%d-%H%M)

Micro-only fallback if time is short (no Redis fill, no GAPBS):

    sudo python3 -I campaign.py --blocks 3 --apps 0 --seed 5 --out runs/s5-$(date +%Y%m%d-%H%M)

Analysis over all sessions:

    ./analyze_planB.py runs/s1-* runs/s2-* runs/s3-* runs/s4-*

## What the output answers

- Gen4/Gen5 and Gen3/Gen5 ratios with 95% intervals, paired within a cell.
- C and P from L = C + P*r with intervals, per device.
- Application slowdown vs. micro latency gap, same cell, so the transfer
  function §5.3 currently declines to claim can be stated with a number.
- Redis p99/p99.9 ratios, which is the tail claim the paper is named for.
