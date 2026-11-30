# Silent Link Degradation in CXL Memory: Idle-Latency Evaluation Misstates Its Cost

*Draft v6 — 2026-11-30. Target: ICPE Research Track.*

*v1 (2026-11-17)*: initial draft. *v2 (2026-11-19)*: three figures added, K=16
load sweep integrated. *v3 (2026-11-20)*: revised against review findings —
added §4.2.1 (three cost definitions), §4.5 (socket symmetry control),
E6 limitation, and References; corrected the crossing point, split the K=8 and
K=16 curves in the abstract, narrowed "silent", and **withdrew** the
interference-domain ratio as a general claim after it failed to replicate on
node 3 (§4.3). *v4 (2026-11-23)*: E9 rate sweep added to §4.6.1 — extended
two-point E8 model to three-rate fit (L = C + P·r, C=341.0 ns, P=62.8 ns,
<1% error across Gen5/Gen4/Gen3); added transient-degradation finding to §2.3
and post-reboot re-check recommendation to §5.2. *v5 (2026-11-27)*: application
and repeatability campaign added — §4.6.2 (four workloads, MLP-matched probe),
§4.6.3 (bandwidth floor decomposition), §4.7 (four sessions over two boots,
within- vs between-boot variance); §5.3's "no application-level workload"
limitation replaced, and the abstract now states the application range.
*v6 (2026-11-30)*: §4.4 rewritten from "cannot rule it out" to a measurement —
device-scoped CXL PMU counters under an independent access-rate sweep, with the
ceiling measured on the same part at each rate; device saturation is excluded.
§4.6.3 recomputed against those ceilings, replacing a constant-efficiency
estimate; §5.3 loses the saturation caveat and gains the device-numbering
reproducibility note; the 8-thread result is now stated as the one the claim
rests on. Headline numbers made consistent throughout: 82.9% at eight competing
threads (K = 8 probe, SD 2.2) is the primary result in the abstract, contribution
2, Figure 2, §4.2, §4.2.1, §5.3 and the conclusion, and 125.7% (K = 16 probe,
±27 points) appears only as an illustration with its probe configuration stated;
the abstract's three cost definitions are all taken with the K = 8 probe;
"28×" replaces "thirty" everywhere. Sections 2, 3, 4 and 5 gained opening
paragraphs, and §5 now opens with the chain of results that the contributions
support. Self-negating phrasing ("withdraw", "we do not claim") in contribution
3, §4.3, §4.6.1, §5.1 and §5.3 was replaced by the surviving result followed by
its boundary.

---

## Abstract

CXL memory devices are routinely evaluated with idle-latency microbenchmarks,
and link-width and link-speed decisions are justified with the resulting
numbers. On a dual-socket Granite Rapids server we found two CXL memory devices
of identical model, identical firmware, and adjacent serial numbers whose PCIe
links trained at different speeds: 16 GT/s (Gen4) and 32 GT/s (Gen5). Both
endpoints advertise 32 GT/s capability, the operating system requests 32 GT/s
(`Target Link Speed`), and no AER error is recorded on either link. The
degradation is invisible to error counters, though it is visible if one compares
negotiated speed against advertised capability.

We measure both devices with a dependency-chain probe at controlled concurrency,
using K = 8 in-flight loads, the range in which we validate that K equals the
memory-level parallelism. At zero load the slower device costs 18.5% more per
access. The gap grows monotonically once competing traffic is applied: a single
competing thread doubles it to 38.6%, and eight competing threads raise it to
82.9% (SD 2.2 over three repetitions). An independent forced-retrain campaign
across two boots reproduces this at 1.83 to 1.86 times. A K = 16 probe, whose
effective concurrency is below nominal, continues to 125.7% at sixteen competing
threads; that figure carries a ±27 point interval and is an illustration of the
trend, not a result.

We then establish causality rather than inferring it. Forcing one device to
retrain at the other's link rate — same part, same slot, same root port, same
retimers — separates the two candidate explanations. Under load, **99% of the
gap is link speed and 1% is device identity**; at idle the split is 75% / 25%.
With both devices at the same rate under identical load they agree to within
1.5%. The effect is also not what bandwidth arithmetic predicts: halving the
link rate costs 56.8 ns per access at idle, 28× the 2 ns difference in
serialisation time. A three-rate sweep (Gen5, Gen4, Gen3) confirms the effect
scales as 1/rate, fitting L = C + P·r with C = 341.0 ns and P = 62.8 ns to
within 1% at all three points. The mechanism scales with link clock rather than
payload; a bandwidth model underestimates it by a factor of 28.

We define cost three ways and report all three, because they differ by up to
6×. All three are taken at eight competing threads with the K = 8 probe, each
against the idle value of the same probe configuration: ratio of gaps 4.5×,
ratio of absolute per-access penalties 9.8×, ratio of latency ratios 1.54×. We
adopt the ratio of gaps as the primary metric, because it isolates the link's
contribution from the slowdown that load causes on both devices.

We then ask what the link costs an application rather than an access. On the
same device under forced rates, PageRank slows 1.40× at Gen4 and 2.28× at Gen3,
BFS 1.36× and 2.38×, connected components 1.17× and 1.95×, and a pipelined
Redis GET loses 10% of throughput at Gen4 while its p99.9 rises 1.34× at Gen3.
Each application matches the probe read at its own concurrency, not at idle: the
idle probe reports 1.15× where the same device costs PageRank 1.40×. Against the
ceiling the same device delivers at each rate, PageRank never uses more than 44%
of the link; a model attributing the slowdown to bandwidth alone over-predicts it
at both rates (1.77 against 1.40 measured at Gen4, 3.31 against 2.28 at Gen3),
while the probe read at the application's own concurrency reproduces both to
within 4%. The cost of the link is latency, at every rate it supports.

The design repeats: four sessions over two boots, order randomized, with a
local-DRAM reference in every cell. For one device at the two faster rates,
between-boot variation is smaller than within-boot variation, and the model
slope P is stable at 59–61 ns while the intercept C moves by 13 ns between
sessions.

We also report five measurement pitfalls that each inverted a conclusion before
being corrected, and a control experiment showing that the two sockets are
equivalent for local DRAM access (−0.8 ns), so the device gap is not a socket
artefact.

---

## 1. Introduction

A CXL memory device is a memory tier without cores of its own. This makes the
usual notion of locality ambiguous: a device can be *link-local* (attached to
the same socket) while being *compute-remote* (no core resides there). It also
makes link configuration unusually consequential, because every access to the
device traverses that link and nothing else amortises it.

Practitioners deciding how much to spend on link width and link speed rely on
characterisation studies and on vendor tooling. The de facto standard tool,
Intel MLC, reports latency under `--idle_latency` — a single dependency chain,
no competing load. Many published CXL characterisations do the same.

This paper asks a narrow question: **does idle latency predict what a link
configuration will cost once the system is busy?**

Our answer came from an accident of the platform rather than a designed
experiment. Two CXL devices in the same machine negotiated different link
speeds. Everything else about them is the same: model, firmware revision,
serial-number range, driver, NUMA arrangement. That gives us a controlled
comparison we did not have to construct.

Contributions:

1. **A silent degradation in the wild (§2.3).** One of two otherwise identical
   CXL devices trains at Gen4 while the system requests Gen5. Capability is
   advertised, the target rate is set, and zero correctable errors are logged.
   No error counter or health check reveals it; only comparing negotiated speed
   against advertised capability does.

2. **The cost is load-dependent, and one competing thread is enough (§4.2).**
   Idle, the gap is 18.5%. A single load thread already doubles it, to 38.6%.
   At eight load threads, with the K = 8 probe, it is 82.9% (SD 2.2), and the
   independent forced-retrain campaign reproduces it at 1.83 to 1.86 times
   (§4.7). A K = 16 probe continues to 125.7% at sixteen load threads, a figure
   with a ±27 point interval that illustrates the trend and carries no claim.
   The magnitude of the effect depends on how "cost" is defined, and we report
   three definitions that differ by up to 6× (§4.2.1).

3. **Same-device competition always costs, and its size is set by the
   device/socket pair (§4.3).** Competing traffic on the *same device* costs
   more than moving the probe to another socket on node 2 (6.4–8.0×) and less
   than it on node 3 (0.7–1.5×). The sign of the effect is the same on both
   devices; its magnitude relative to the cross-socket penalty depends on the
   pair, so we quote it per pair.

4. **Socket asymmetry ruled out (§4.5).** A symmetric DRAM control across both
   sockets shows the two are equivalent for local access (−0.8 ns, −0.4%), so
   the measured device gap is not a socket artefact.

5. **Causality established, not inferred (§4.6).** Forcing one device to
   retrain at the other's rate isolates link speed from device identity on
   unchanged hardware. Under load 99% of the gap is the link and 1% the device;
   with both at one rate the devices agree to within 1.5%. The effect is 28×
   what serialisation time predicts, which rules out the obvious explanation.

6. **What the link costs an application, measured on four workloads (§4.6.2).**
   PageRank 1.40×, BFS 1.36×, connected components 1.17× at Gen4 idle, and
   Redis losing 10% of pipelined throughput with its p99.9 up 1.34× at Gen3.
   Each application matches the probe read at its own concurrency rather than
   at idle, which turns the transfer function from an unknown into a rule.

7. **The cost is the link, and it is latency (§4.4, §4.6.3).** Device-scoped
   counters under an independent access-rate sweep give the same part 22.02
   GB/s at Gen5 against 12.44 at Gen4, which excludes a device service limit.
   Against those ceilings PageRank never uses more than 44% of the link, and a
   bandwidth-only model over-predicts the slowdown at both rates.

8. **Repeatability at the right unit (§4.7).** Four sessions over two boots,
   randomized visit order, a fresh retrain per cell and a DRAM reference per
   cell. For one device, rebooting moves the result less than repeating it
   inside one boot, and the model slope P is stable at 59–61 ns while the
   intercept C absorbs the session.

9. **A validated concurrency instrument (§3) and five pitfalls (§3.5).**
   Five measurement artefacts each inverted our conclusion before we found
   them. We document them with dose-response evidence, because the same
   artefacts are latent in any dependency-chain measurement.

---

## 2. Background and Platform

This section fixes the object of study. Two CXL memory devices of the same model
and firmware sit in one dual-socket server, and one of them negotiated half the
link rate the other did while reporting no error of any kind. §2.1 describes the
platform, §2.2 the two devices, and §2.3 the evidence that the downgrade exists
and can be seen only by comparing the negotiated rate with the advertised
capability. §2.4 states what this implies for the measurements that follow.

### 2.1 Test platform

| Component | Detail |
|---|---|
| CPU | 2 × Intel Xeon 6515P (Granite Rapids), 16 cores/socket, 32 cores / 64 threads, 2.3 GHz base |
| Caches | L1d 48 KiB/core, L2 2 MiB/core, L3 72 MiB/socket |
| OS | Ubuntu 22.04.5, Linux 6.8.0-138 |
| Tools | perf 6.8.12, Intel MLC 3.13, numactl |
| Memory | 64 GiB DRAM per socket (nodes 0, 1); 64 GiB CXL per socket (nodes 2, 3) |

Node 2 is CXL memory attached to socket 0; node 3 is CXL memory attached to
socket 1. CPU 0 is on socket 0, CPU 16 on socket 1.

### 2.2 The two devices

Both devices are the same part: PCI ID `1b00:c001` rev 01, firmware
`10.40.1.060f.00`, serials `…0a66` and `…090f`.

| | mem0 (node 2) | mem1 (node 3) |
|---|---|---|
| Upstream port | 0000:32:02.0 | 0000:b3:02.0 |
| Endpoint | 0000:33:00.0 | 0000:b4:00.0 |
| Negotiated link | **16 GT/s × 8** | 32 GT/s × 8 |
| Endpoint capability | 32 GT/s × 8 | 32 GT/s × 8 |
| Upstream port capability | 32 GT/s × 16 | 32 GT/s × 16 |

The devices are RAM-configured CXL.mem. Despite perf attributing samples to
"PMEM hit", these are volatile devices and we do not refer to them as
persistent memory anywhere in this paper.

### 2.3 The link degradation is silent

Four independent observations establish that mem0's Gen4 operation is a
training downgrade rather than a configured limit.

**(i) The hardware supports Gen5.**

```
LnkCap:  Port #0, Speed 32GT/s, Width x16
LnkCap2: Supported Link Speeds: 2.5-32GT/s, Retimer+ 2Retimers+ DRS-
```

**(ii) The system requests Gen5 and does not get it.**

```
LnkCtl2: Target Link Speed: 32GT/s, EnterCompliance- SpeedDis-
```

A BIOS-imposed limit would set `Target Link Speed` to 16 GT/s. It is 32.

**(iii) Both ends of the link are at Gen4.** The upstream port (32:02.0) and the
endpoint (33:00.0) both report 16 GT/s, so the downgrade affected the whole
link, not one endpoint.

**(iv) Nothing else in the machine is below its capability.** Scanning every
PCIe leaf device and excluding idle-state links (2.5 GT/s), exactly one device
in the system runs below its own advertised maximum:

```
BDF             class        current        own max
0000:33:00.0    CXL [0502]   16.0 GT/s      32.0 GT/s
```

RAID (16 GT/s), NIC (5 GT/s), and GPU (2.5 GT/s idle) all sit within their own
capability. The degradation is therefore not a socket-wide or platform-wide
policy.

**No errors are logged.** Every AER field on both endpoints and both upstream
ports reads zero: `RxErr`, `BadTLP`, `BadDLLP`, `Timeout`, and all fatal and
non-fatal categories. A standard health check sees a perfectly healthy link.

The path reports `Retimer+ 2Retimers+`, meaning two retimers sit between the
root port and the endpoint. Retimers are the most common failure point for Gen5
signal integrity, and the sibling link with the same retimer topology reaches
Gen5. The failure is therefore a training downgrade on a retimer-equipped path,
and the experiments in §4 depend on that fact alone. The board-level cause lies
below what the operating system exposes and needs the platform's board
documentation.

**The degradation is transient.** After a server reboot triggered by an
unrelated experiment, mem0's link retrained at 32 GT/s without any
intervention. Using local DRAM as a cross-reboot reference to normalise out a
12.6% system-state shift, mem0's post-reboot latency converged to within 1.5%
of the Gen5 prediction (§4.6). This establishes that the downgrade was not a
permanent hardware fault: it appeared silently, persisted across the observation
window, and disappeared on reboot. Any deployment that only checks link speed at
provisioning time will miss re-emergence after a maintenance cycle.

### 2.4 Consequence for the rest of the paper

Because the two devices differ only in negotiated link speed, every comparison
between mem0 and mem1 isolates that variable. We never compare across machines,
and we never rely on absolute link-speed figures from a datasheet.

---

## 3. Measurement Methodology

Every result in §4 comes from a dependency-chain probe whose concurrency we set
and check. A single chase measures latency at one outstanding load, and real
services run at many, so the paper needs an instrument that holds the number of
in-flight loads at a chosen K. §3.1 to §3.3 describe the two probes we built.
§3.4 shows that K equals the memory-level parallelism for K up to 8, which is
the range in which we take our headline measurements. §3.5 lists the five
artefacts that each inverted a conclusion before we found them, so that anyone
repeating the work can avoid them.

### 3.1 Why dependency chains

To measure the latency of a *single* access we must prevent the hardware from
overlapping it with others. A dependent pointer chase does exactly that: each
load's address comes from the previous load's data, so the out-of-order engine
cannot run ahead. This is why dependency chains are the standard instrument for
memory latency.

The same property makes them unrepresentative. A chase sustains exactly one
outstanding load. A real memory-bound service sustains many. We therefore need
two instruments: one that measures single-access latency precisely, and one
that controls concurrency.

### 3.2 Instrument 1: cold single-chain probe (`chase`)

A random permutation over a region, walked once. Per-access TSC pairs bracket
each load. To keep the measurement free of cache reuse we size the ring far
beyond L3 (4 GiB) and sample fewer accesses than the ring holds, so no location
is revisited during measurement: `samples = 0.9 × nodes`.

`rdtscp` costs 21.25 cycles on this platform, measured by a back-to-back pair.
That cost is included in the reported latencies; it is ~9 ns at 2.3 GHz.

### 3.3 Instrument 2: interleaved multi-chain probe (`multichase`)

K independent chains are advanced in lockstep within one thread. Round *r+1*'s
load for a lane depends on round *r*'s store to that lane's cursor, so lanes are
serial across rounds but independent within a round. If the core issues all K
loads before any retires, in-flight loads equal K by construction.

Timing is per round, not per access. This is a deliberate compromise:
instrumenting each access with `rdtscp` inside the loop serialises the lanes
(we verified this: with per-access timing, K = 1…32 all produced ≈500 ns per
access and identical wall time, i.e. MLP collapsed to 1). Timing the round
costs one `rdtscp` per K accesses, so the overhead shrinks as K grows.

`multichase` reports `ns_per_access = mean_round_time / K`, which is a
**throughput** metric, not a latency. We treat it as such throughout.

### 3.4 Validating that K equals MLP

The claim "in-flight loads = K" needs independent evidence, and this machine
exposes no `l1d_pend_miss.pending` counter, so we cannot measure it directly.
We test it by a null hypothesis instead.

If K accesses are genuinely concurrent and suffer no contention, the round time
should equal the expected maximum of K independent draws from the single-access
latency distribution. We sample that distribution from instrument 1 and
compare.

For mem0 local, idle, three repetitions:

| K | r1 | r2 | r3 | mean |
|---:|---:|---:|---:|---:|
| 1 | 1.00× | 1.00× | 1.00× | 1.00× |
| 2 | 1.01× | 1.01× | 1.01× | 1.01× |
| 4 | 1.01× | 1.01× | 1.01× | 1.01× |
| 8 | 1.05× | 1.07× | 1.05× | 1.06× |
| 16 | 1.22× | 1.23× | 1.22× | 1.22× |
| 32 | 1.68× | 1.69× | 1.68× | 1.68× |

Ratios of 1.00–1.06× for K ≤ 8 mean the round completes as fast as the slowest
of K independent accesses would — no serialisation, no queueing. Concurrency is
real. Across all six paths the same holds (0.97–1.05× at K = 8).

From K = 16 the ratio exceeds unity, reaching 1.68× at K = 32. The excess is
not statistical: it means loads are being issued in batches because the core's
load queue is finite. We therefore treat **K ≤ 8 as the clean range**, report
K = 16 with the caveat, and never label K = 32 as MLP = 32.

This matters for honesty about scope: real services run at MLP 8–32, so we can
cleanly cover the lower half of that range and characterise the upper half only
through the batch behaviour.

### 3.5 Five pitfalls that inverted our conclusions

Each of these produced a qualitatively wrong result before correction. We
report them because they are latent in any dependency-chain study, and because
they are the reason the numbers in §4 can be trusted.

**(P1) MLC's `-r` is not full-buffer random.** MLC 3.13 randomises accesses
*within a block* of `-D` cache lines, exhausting one block before moving to the
next (readme, lines 523–532), and sets stride to 128 B. Lines already touched
inside a block are still resident, so later accesses hit cache. On our platform
12.06–12.76% of samples land in the 0–31 cycle bins — below the 21.25-cycle
`rdtscp` cost, and physically impossible for a cold CXL access. A `-D` sweep
confirms the mechanism:

| `-D` | block | sub-32 cycles |
|---:|---:|---:|
| 64 | 4 KiB | 58.02% |
| 1024 | 64 KiB | 41.45% |
| 4096 | 256 KiB | 16.46% |
| 16384 | 1 MiB | 7.71% |
| 32768 | 2 MiB | 3.95% |
| 131072 | 8 MiB | 0.71% |

The steepest drop is between 1 MiB and 2 MiB — the L2 capacity of this core.
The sub-32 population is block-internal reuse, it scales with cache capacity,
and it is unaffected by the prefetcher flag (`-e` is documented as *leaving
prefetchers as they are*, so it does not disable them). Reported means are
therefore low by 9–13%, and the effect is path-dependent (4.4% on local DRAM
versus 12–13% on CXL), which is exactly the kind of bias that distorts
cross-path comparison.

**(P2) `LLC-loads` counts page walks.** Our first attempt used
`LLC-loads`/`LLC-load-misses`. The resulting hit rate *rose* with working set
size (44.5% at 128 MiB, 69.7% at 512 MiB) — the opposite of what reuse
predicts. Intel counts page-walk requests in these events; larger working sets
mean more TLB misses, and page-table entries are themselves L3-resident.
Switching to `ocr.demand_data_rd.*` (offcore response, demand data reads only)
restored the expected monotonic fall: 99.5% at 32 MiB down to 8.4% at 512 MiB.
**A wrong event definition reversed the trend.**

**(P3) Ring reuse.** With a 256 MiB ring walked repeatedly, L3 (72 MiB) holds
roughly a quarter of it, so a quarter of "cold" accesses actually hit L3.
Against a genuine cold baseline (4 GiB ring, single pass, fast-mode fraction
0.00–0.04%) the earlier means are low: mem0 local reads 342.8 ns instead of
470.8 ns, i.e. **27.2% low**.

This is a separate bias from P1 and must not be added to it. The two compound
but are not additive: P1 (block-internal reuse inside MLC) affects MLC's
numbers, P3 (ring reuse in our own probe) affects ours.

**(P4) Mismatched load placement.** In our first loaded experiment the load
threads were pinned to CPUs 1–4 (socket 0) for every path. For node 3 that made
the load cross sockets, so its injection rate was far lower, and we measured a
spurious 150–240% speed gap. With the load placed on the same socket as the
device under test, and injection verified by the CXL PMU (device read counts
matched within 12–15%), the real gap is 60–83%. The original data set is
discarded and not used in this paper.

**(P5) Little's law on round times.** We initially estimated effective
concurrency as throughput × mean latency, and concluded the in-flight limit was
~10. That is invalid here: the round time is the maximum of K latencies, so
throughput × mean is necessarily below K. §3.4's null-hypothesis test is the
correct instrument; it shows the limit is 8 at K = 8 (ratio 1.06) and that the
shortfall at larger K is batching, not a cap near 10.

---

## 4. Evaluation

The evaluation is one argument in four steps. §4.1 and §4.2 show that idle latency understates the cost of the degraded link: the gap is 18.5% at idle and 82.9% under eight competing threads. §4.3 to §4.5 remove the alternative explanations in turn, namely interference domain, device saturation and socket asymmetry. §4.6 forces one device to retrain at the other's link rate and shows that the link, not the device, produces the gap, with a cost that scales as 1/rate and is 28 times what serialisation time predicts. §4.6.2 and §4.6.3 convert that cost into application run time, and §4.7 repeats the whole design across retrains and reboots.

All cells: 4 GiB cold ring, 64 B stride, 3 repetitions, placement verified
via `/proc/self/numa_maps` (every cell reports zero off-node pages).

### 4.1 Idle: the link gap is modest

![Per-access cost against probe concurrency, idle.](figures/fig2-latency-vs-k.svg)

*Figure 1: Per-access cost versus probe concurrency K, no competing load, for
the two CXL devices and local DRAM. The Gen4/Gen5 gap is a consistent ~20%
across the whole range, and both CXL curves remain far above DRAM at every K.*

Single-access and multi-chain latency with no competing load (Figure 1):

| Path | K=1 | K=2 | K=4 | K=8 | K=16 | K=32 |
|---|---:|---:|---:|---:|---:|---:|
| node0 local DRAM | 172.7 | 105.8 | 61.1 | 38.4 | 26.3 | 20.8 |
| node1 cross DRAM | 568.7 | 321.5 | 185.7 | 110.2 | 71.9 | 56.6 |
| **node2 local CXL (Gen4)** | **481.6** | 266.2 | 150.5 | **90.8** | 60.5 | 46.3 |
| **node3 local CXL (Gen5)** | **401.9** | 222.8 | 127.2 | **76.1** | 51.5 | 34.8 |
| node2 cross CXL | 930.3 | 522.9 | 298.4 | 175.1 | 113.8 | 88.7 |
| node3 cross CXL | 910.2 | 510.8 | 289.3 | 167.4 | 112.3 | 88.1 |

The headline idle comparison is the same-socket pair, same CPU, only the link
differing: **481.6 versus 401.9 ns, a 19.8% gap at K = 1**, and 19.3% at K = 8.

This is the number an idle-latency evaluation would report. It is small enough
to be dismissed as noise, or attributed to a minor configuration difference.

CXL costs 2.79× local DRAM at K = 1, falling to 2.22× at K = 32: the relative
penalty of CXL narrows with concurrency, because DRAM and CXL both improve with
MLP and the fixed component dominates less.

### 4.2 Under load: the gap grows to 82.9%

![Link-speed gap versus competing load. Both probes agree to within 1-5
percentage points up to 8 load threads, then diverge — the K=8 plateau is a
property of the probe, not of the device.](figures/fig1-linkgap-vs-load.svg)

*Figure 2: Link-speed gap (node2 Gen4 vs node3 Gen5, same socket, same CPU)
against the number of competing threads. Idle, the gap is 18.5%; at eight
competing threads, with the K = 8 probe, it is 82.9%. The K = 16 probe reaches
125.7% at sixteen threads, with a ±27 point interval, and is shown to illustrate
the trend. The dashed grey line marks the idle value.*

We sweep the number of competing threads on the same socket as the device under
test, with the probe at K = 8 (Figure 2). The CXL PMU records device read
commands for each cell so that the two sides can be shown to receive comparable
traffic:

| Load threads | mem0 (Gen4) | mem1 (Gen5) | Gap | device reads mem0 | mem1 |
|---:|---:|---:|---:|---:|---:|
| 0 | 89.5 | 75.5 | **18.5%** | 802,442 | 799,826 |
| 1 | 115.8 | 83.6 | 38.6% | 4,987,632 | 5,378,435 |
| 2 | 184.5 | 113.3 | **62.8%** | 9,110,078 | 9,903,868 |
| 4 | 243.2 | 143.3 | 69.7% | 10,458,397 | 11,779,590 |
| 8 | 302.4 | 165.3 | **82.9%** | 11,443,083 | 12,574,980 |
| 16 | 866.0 | 472.4 | 83.3% | 43,980,238 | 43,255,917 |

Repeat-to-repeat spread is 0.4–3.7%. Device read counts match within 12–15% at
every load level, and the residual asymmetry favours mem1 (the Gen5 side sees
slightly *more* traffic), so the gap is a conservative estimate.

### 4.2.1 What "cost" means

The phrase "the cost of the slower link" is ambiguous, and the three plausible
readings differ by 6×. We state the definition we use and report the others, so
that no single choice can be mistaken for the whole result.

**(i) Ratio of gaps** — how much larger the relative deficit becomes. This is
the headline metric:

| Load | relative gap | vs idle |
|---:|---:|---:|
| 0 | 18.5% | 1.00× |
| 8 | 82.9% | **4.48×** |

The 4.48× pairs the K = 8 idle gap with the K = 8 loaded gap, so both terms come
from the same probe configuration. The K = 16 probe gives 6.16× at sixteen load
threads, pairing its own idle gap (20.4%) with its own loaded gap (125.7%); that
figure has a ±27 point interval on three repetitions and illustrates the trend
without carrying the result. Probe configurations are never mixed: dividing the
K = 16 loaded gap by the K = 8 idle gap would give 6.79×, which is not a valid
ratio.

**(ii) Ratio of absolute penalties** — how much more time per access is lost,
in nanoseconds:

| Load | mem0 − mem1 (ns) | vs idle |
|---:|---:|---:|
| 0 | 14.0 | 1.00× |
| 8 | 137.1 | **9.8×** |

This is the correct metric for a throughput-oriented decision: it is the extra
time each access pays. It is larger than (i) because both devices get slower
under load, so the *relative* gap grows more slowly than the *absolute* one.

**(iii) Ratio of latency ratios** — how much worse the Gen4 device is relative
to Gen5:

| Load | mem0/mem1 | vs idle |
|---:|---:|---:|
| 0 | 1.185 | 1.00× |
| 8 | 1.829 | **1.54×** |

This is the relevant metric if the deployment compares the two devices against
each other rather than against DRAM.

**We use (i) as the primary metric** because it isolates the link's contribution
from the overall slowdown that load causes on both devices. A reader interested
in absolute throughput loss should use (ii), which is 9.8×, and one comparing
the devices head-to-head should use (iii), which is 1.54×. All three are
consistent with the same measurements; they answer different questions.

**The headline is the 8-thread gap: 82.9% (SD 2.2).** The three repetitions at
eight competing threads give 81.9%, 82.2% and 86.0%, a 95% t-interval of about
±5.5 points. The independent forced-retrain campaign across two boots
reproduces it at 1.83 to 1.86 times (§4.7). At 16 threads, with the K = 16
probe, the repetitions give 126.6%, 114.6% and 136.4% (mean 125.7%, SD 10.9),
and the same interval spans ±27 points. We therefore quote 82.9% as the result
and show 125.7% as an illustration of where the trend goes.

**The gap rises monotonically from 18.5% to 83% and plateaus between 8 and 16
threads.** A single competing thread already doubles the idle gap (18.5% →
38.6%), so the point at which idle evaluation becomes misleading is the very
first thread, not some higher concurrency.

To check whether the plateau at K = 8 is an artefact of our probe's concurrency,
we repeat the same sweep at K = 16 (measured separately, `runs/p20261117-181603`):

| Load threads | K = 8 gap | K = 16 gap |
|---:|---:|---:|
| 0 | 18.5% | 20.4% |
| 1 | 38.6% | 39.6% |
| 2 | 62.8% | 66.2% |
| 4 | 69.7% | 72.6% |
| 8 | 82.9% | 87.6% |
| 16 | 83.3% | **125.7%** |

The two curves agree to within 1–5 percentage points up to 8 load threads. At
16 load threads they diverge sharply: with the probe at K = 8 the gap stalls at
83%, but with the probe at K = 16 it continues to 125.7%.

The plateau at K = 8 is a property of the probe, not of the link. Once 16
threads of competing traffic are present, a K = 8 probe can no longer keep enough
memory in flight to see the deficit, and a probe with more concurrency sees it
continue to grow. This is why the headline is taken from the range where the two
probes agree, up to 8 load threads, and not from the 16-thread point. At K = 16
the round time is 1.22× the max-of-K null (§3.4), so the effective concurrency
is below 16, and 125.7% is a lower bound on what a fully concurrent probe would
show.

A second view holds K fixed at three values and varies the load (E1b):

| K | idle gap | loaded gap | amplification |
|---:|---:|---:|---:|
| 1 | 19.8% | 59.7% | 3.0× |
| 8 | 19.3% | 68.5% | 3.6× |
| 32 | 33.1% | 64.2% | 1.9× |

The amplification is 2–4× regardless of K, which is what makes the effect a
property of the *link* rather than of our probe configuration.

**Interpretation.** At idle, access latency is dominated by device service
time; the link has slack, so halving its bandwidth costs little. Under load the
link becomes part of the bottleneck and the halving materialises. This is not a
reversal of any physical law — it is the expected consequence of a narrower
pipe. What is not expected is that the standard evaluation method cannot see
it: **idle latency ranks the two configurations correctly but misstates the
magnitude by 4.5× to 6×, and the misstatement begins at two threads.**

### 4.3 Interference domain, not NUMA distance

![Same-device competition versus cross-socket access, K=1.](figures/fig3-interference.svg)

*Figure 3: Interference decomposition. Moving the competing load onto the device
under test costs 812 ns with a local probe and 656 ns with a cross-socket probe;
moving the probe to the other socket costs 102 ns.*

Round-1 experiments (reported separately) showed local accesses degrading more
than cross-socket ones under load — the reverse of the NUMA heuristic. We
decompose that with a 2×2 design (Figure 3): probe accessing node 2 from CPU 0
(local) or CPU 16 (cross), load targeting node 0 (different device) or node 2
(same device), all on socket 0 cores.

| Probe | load → node0 | load → node2 | same-device effect |
|---|---:|---:|---:|
| local (CPU 0) | 779.9 | 1592.0 | 2.04× |
| cross (CPU 16) | 881.9 | 1537.4 | 1.74× |

Taking "load → DRAM, local probe" as baseline (779.9 ns):

| Factor | Cost |
|---|---:|
| Same-device competition, local probe (+812.1 ns) | **8.0×** the cross-socket cost |
| Same-device competition, cross probe (+655.5 ns) | **6.4×** the cross-socket cost |
| Same socket but cross-socket probe | **+102.0 ns** |

On node 2 alone this reads as "same-device competition is several times more
expensive than crossing sockets". **We then repeated the whole 2×2 on node 3,
and the ratio did not replicate.**

| | K=1: local / cross | K=8: local / cross |
|---|---:|---:|
| node 2 (Gen4, socket 0) | 8.0× / 6.4× | 3.3× / 3.8× |
| node 3 (Gen5, socket 1) | **1.5× / 1.0×** | **0.7× / 0.8×** |

The same-device effect itself is real on both devices (+364.9 and +246.4 ns at
K=1 on node 3). What fails is the *ratio*: on node 3 at K = 8, crossing sockets
costs **more** than same-device competition (0.7–0.8×), the opposite of node 2.

The reason is that the two terms are not proportional. Between node 2 and
node 3, the same-device effect changes by 2.2× (+812 vs +365 ns) while the
cross-socket term changes by 2.4× in the other direction (+102 vs +245 ns).
Their ratio is therefore a property of the device/socket pair, not a constant.

**The surviving result is the sign, with the magnitude quoted per pair.**
Same-device competition always costs something, on both devices and at both
concurrencies. Its size relative to the cross-socket penalty is 6.4–8.0× on
node 2 and 0.7–1.5× on node 3, so it is a property of the device/socket pair
and is reported as one cell per pair, never as a single number. The 6.4–8.0×
range applies to node 2 only.

**One caveat on the numbers themselves.** +102.0 ns and +244.7 ns are
cross-socket terms measured *under load*; the idle cross-socket penalty for the
same device pairs is +448.7 ns (node 2) and +508.3 ns (§4.1). Load compresses
the cross-socket penalty on node 2 far more than on node 3, and we do not
explain that difference.

### 4.4 The device is not the bottleneck

A narrow link and a slow device both raise latency, and the gap measured in
§4.1–4.2 cannot, on its own, distinguish them. If the Gen4 device were at its
service limit, the mechanism we propose would be wrong even though the measured
gap would stand. Earlier drafts recorded this as the paper's most serious open
question. It is settled here, and the answer is the link.

**Method.** Each device carries its own CXL performance-monitoring unit, which
is device-scoped: an event opened on an explicit CPU counts every request that
reaches that device, from any CPU, so a separate reader process can measure the
device while an independent load drives it. We sweep 1 to 16 concurrent probes
of K = 8 on the device's own socket and read that device's counters over the
same window. The probes report their own access rate, so throughput is measured
rather than inferred from the counters.

Attribution is verified before any number is used. With a probe bound to one
device only, that device's counter reads about 1.5 M requests/s while the idle
device reads 30–250/s, a separation near 5 × 10⁴. The CXL device numbering, and
with it the PMU instance name, changes between boots; every cell records the
mapping resolved from the PCI address, and no name is ever used as identity.

**Result.** The same physical part, retrained to each rate in turn and pushed to
saturation:

| Rate | Nominal, ×8 | mem1 | mem0 | Share of nominal |
|---|---:|---:|---:|---:|
| Gen5 | 31.5 GB/s | 22.02 | 22.04 | 70% |
| Gen4 | 15.75 GB/s | 12.44 | 12.46 | 79% |
| Gen3 | 7.9 GB/s | 6.66 | 6.66 | 84% |

**Capacity follows the link; the device does not constrain it.** mem1 delivers
22.02 GB/s at Gen5 and 12.44 GB/s at Gen4. The Gen4 figure is not a service
limit, because the same part exceeded it at Gen5. The plateaus scale with the
negotiated rate, to 0.565 of the Gen5 value at Gen4 and 0.302 at Gen3, and both
devices produce that scaling to within 0.2% of each other. Those ratios sit
slightly above the nominal rate ratios of 0.5 and 0.25, which is what a fixed
per-access cost that does not scale with the link predicts: the slower the link,
the larger the fraction of it actually consumed.

**At any one rate the two devices are indistinguishable.** Across all fifteen
(rate, thread) combinations the aggregate access rates of mem0 and mem1 agree to
0.59% at four threads and above, and to 3.3% at one thread. Whatever physical
difference survives between the two parts, throughput is not it.

**No point exceeds its own nominal rate.** 22.02 against 31.5, 12.44 against
15.75, 6.66 against 7.9. The check the earlier attempt failed, a throughput
figure above the physical ceiling of the link supposedly being measured, now
passes at all thirty cells.

**What the absolutes rest on.** Converting access rate to bytes applies a
measured constant of 144.1 B per access (SD 3.7 B over 18 cells at 1 to 4
threads). It describes the access pattern, not the link, and it is applied
identically at all three rates, so the ratios above are exact while the absolute
values carry its uncertainty. The constant is calibrated only on the low-thread
cells, because at sixteen threads the device's request counter under-reads by up
to 40% of the traffic actually present; we therefore report peak access rate
times the constant rather than the counter's own traffic total, and the
under-read affects no number in this paper. Two full sweeps of thirty cells
agree to 3.9% everywhere and to 0.5% in most cells.

**Why the earlier numbers were wrong.** They converted access rate to bandwidth
assuming 64 B per access, on a probe whose effective concurrency fell below
nominal K at high thread counts, with processes sharing one ring. The
replacement calibrates the conversion instead of assuming it, gives every probe
its own ring, and passes the external check those numbers could not: nothing
exceeds the ceiling of the link that is being measured.

**Consequence.** Device saturation is excluded: the Gen4 penalty is the link.
This is the premise §4.6.1 needs. Attributing the effect to the number of
link-clock periods in the device pipeline only makes sense if the constraint is
the link rather than the device.

### 4.5 Ruling out socket asymmetry

The comparison in §4.1–4.2 is between CPU 0 → node 2 (socket 0) and
CPU 16 → node 3 (socket 1). Those are two different sockets, so the gap could in
principle be socket asymmetry rather than the link.

We test that with a symmetric DRAM control. DRAM links are the same on both
sockets, so any difference between the two cells is socket-induced. Our earlier
data had only half of the 2×2 — `CPU0→node0` and `CPU0→node1` — and never the
mirror pair. We measured all four:

| Cell | Path | K=1 (ns) | K=8 (ns) |
|---|---|---:|---:|
| CPU 0 → node 0 | socket 0 local DRAM | 178.7 ± 1.0 | 38.4 ± 0.2 |
| CPU 16 → node 1 | socket 1 local DRAM | 177.9 ± 0.3 | 38.4 ± 0.1 |
| CPU 0 → node 1 | 0 → 1 cross | 572.7 ± 1.0 | 109.9 ± 0.1 |
| CPU 16 → node 0 | 1 → 0 cross | 581.7 ± 1.1 | 112.0 ± 1.6 |

(mean ± SD, n = 3, `runs/e5-20261120-150555`)

**The two sockets are equivalent for local access: −0.8 ns at K = 1 (−0.4%)
and 0.0 ns at K = 8.** The cross-socket direction is also close to symmetric
(+9.0 ns, +1.6% at K = 1).

Against the CXL gap of 79.7 ns at K = 1, socket asymmetry accounts for at most
**1%**. The measured device gap is therefore not a socket artefact.

### 4.6 Separating link speed from device identity

§4.5 removed socket asymmetry, but two explanations remained entangled: the
devices differ in *link speed* (16 vs 32 GT/s) and in *physical identity*
(different parts, root ports, retimer instances, board traces).

We separate them by changing the link speed of an otherwise unchanged device.
Writing `Target Link Speed` in the upstream port's Link Control 2 register of
node 3 (`0000:b3:02.0`, Gen5) and forcing a retrain makes that same device
negotiate Gen4. Same part, same slot, same root port, same retimers, same
traces — only the negotiated rate differs. We measure before, during, and
after, and restore the original configuration on every exit path.

Three measurements, all on the same hardware:

| Quantity | Measurement |
|---|---:|
| mem1 at Gen5 | 406.2 ns |
| mem1 forced to Gen4 | 463.1 ns |
| mem0 at Gen4 (other device) | 481.6 ns |

(K = 1, idle, 4 GiB cold ring, n = 3)

This decomposes the original 75.3 ns gap exactly:

| Component | Value | Share |
|---|---:|---:|
| Link speed (same device, 32 → 16 GT/s) | **+56.8 ns** | **75%** |
| Device identity (same rate, mem1 → mem0) | **+18.5 ns** | **25%** |

Under load the split moves decisively toward the link:

| K | Link effect | Device effect | Link share of total |
|---:|---:|---:|---:|
| 1 | +598.6 ns | +5.1 ns | **99%** |
| 8 | +104.2 ns | −3.0 ns | **103%** |
| 32 | +49.4 ns | −1.8 ns | **104%** |

(The device term is negative at K = 8 and 32, i.e. mem1 is marginally faster
than mem0 at the same rate — within measurement error. Shares above 100% simply
mean the small device term offsets part of the link term.)

**The decisive check is that the two devices agree once their speeds match.**
With both at Gen4 under identical load:

| K | mem0 | mem1 forced to Gen4 | Difference |
|---:|---:|---:|---:|
| 1 | 1592.1 | 1587.1 | +0.3% |
| 8 | 242.4 | 245.4 | −1.2% |
| 32 | 119.4 | 121.3 | −1.5% |

Within 1.5% of each other. Whatever else distinguishes these two devices, it is
not measurable here. The cross-device gap is the link.

**No drift, no damage.** Returning node 3 to Gen5 reproduced its original
numbers (406.2 → 405.5 ns idle, 988.5 → 979.0 ns loaded, 0.2% and 1.0%
differences), and the machine's link configuration is unchanged.

### 4.6.1 The mechanism is not serialisation time

The causal effect is established, but the obvious explanation for it is wrong.

Gen4 ×8 and Gen5 ×8 differ by ~2.03 ns in the serialisation time of a 64-byte
line (4.06 ns versus 2.03 ns at 15.75 and 31.5 GB/s). The measured idle effect
is **56.8 ns — 28× larger**.

To test whether the effect scales as 1/(link rate) — consistent with a fixed
count of link-clock periods — we swept the upstream port through three rates
(Gen5, Gen4, Gen3) using the same `setpci` retrain method as §4.6, measuring
at K = 1 idle each time. Defining r = 32 / (rate in GT/s), so r = 1 at Gen5,
2 at Gen4, 4 at Gen3, the data fit a linear model:

**L = C + P · r**,     C = 341.0 ns,   P = 62.8 ns

| Rate  | GT/s | r | Measured (ns) | Model (ns) | Error |
|-------|-----:|--:|-----:|-----:|------:|
| Gen5  |   32 | 1 | 403.8 | 403.8 | 0.0% |
| Gen4  |   16 | 2 | 463.1 | 466.7 | −0.8% |
| Gen3  |    8 | 4 | 594.2 | 592.4 | +0.3% |

*(The four-session repeat of this fit, with intervals on C and P, is in §4.7.)*

All three points agree with the linear prediction to within 1%. C is the
device-side latency independent of link rate; P = 62.8 ns is the per-halving
overhead. P / 2.03 ns ≈ 31: the overhead equals roughly 31 serialisation times,
ruling out a one-transfer explanation by a factor of 28.

The strictly proportional 1/rate scaling is consistent with a fixed pipeline
length or credit round-trip measured in link-clock periods — both of which scale
with 1/rate. It is inconsistent with an effect that saturates or steps at a
particular rate threshold. The data fix the mechanism's class: a fixed number of
link-clock periods per access, with P = 59 to 61 ns per halving of the rate.
Pipeline depth, credit round-trip and PHY latency all belong to that class, and
separating them takes vendor counters that this platform does not expose.

Under load the effect becomes super-linear: at K = 1 loaded, Gen3 access time
is 3.38× Gen5's, well beyond the rate ratio of 4 predicted by the linear idle
model. Queueing amplifies the already-larger per-access cost as the link slows.

This matters for how the result should be used. The effect is real and
attributable, but a model that predicts it from bandwidth arithmetic alone will
underestimate it by more than an order of magnitude. The correct predictor is
the number of link-clock periods in the device's pipeline, not payload size.

### 4.6.2 From link rate to application time

Every number above is a per-access latency. A deployment asks what the link
costs an *application*. We measure that on the same device with the same
forced-retrain method: four workloads bound to the device's memory node,
measured at Gen5 and at forced Gen4 and Gen3, in randomized order, each rate a
separate retrain, with the CPU governor pinned and the link width verified as
×8 in every cell. Results pool three sessions over two boots and two devices;
a fourth session is excluded for the reason given in §4.7.

| Workload | Gen4/Gen5 | Gen3/Gen5 |
|---|---:|---:|
| PageRank, idle | 1.40 [1.39, 1.40] | 2.28 [2.26, 2.29] |
| PageRank, 4-thread load | 1.62 [1.62, 1.63] | 3.07 [3.06, 3.07] |
| BFS, idle | 1.36 [1.35, 1.36] | 2.38 [2.37, 2.39] |
| BFS, 4-thread load | 1.48 [1.47, 1.48] | 2.55 [2.55, 2.56] |
| Connected components, idle | 1.17 [1.16, 1.17] | 1.95 [1.94, 1.95] |
| Connected components, 4-thread load | 1.54 [1.53, 1.54] | 2.75 [2.74, 2.77] |
| Redis GET, pipeline 1 (throughput) | 0.94 [0.93, 0.94] | 0.84 [0.83, 0.84] |
| Redis GET, pipeline 16 (throughput) | 0.90 [0.89, 0.90] | 0.74 [0.73, 0.74] |
| Redis GET, pipeline 16, p99.9 | 1.11 [1.11, 1.12] | 1.34 [1.30, 1.39] |

Intervals are 95% percentile intervals from a cluster bootstrap over cells.

The ordering across applications is not explained by any single probe number,
which is the point. Each application lands on the probe read at *its own*
concurrency, not at idle:

| Application | Measured, Gen4/Gen5 | Probe at matching concurrency |
|---|---:|---:|
| Connected components, idle | 1.17 | K = 1 idle: 1.15 |
| BFS, idle | 1.36 | K = 8, one competing thread: 1.35 |
| PageRank, idle | 1.40 | K = 8, one competing thread: 1.35 |
| Connected components, 4-thread load | 1.54 | K = 8, four threads: 1.70 |
| BFS, 4-thread load | 1.48 | K = 8, four threads: 1.70 |
| PageRank, 4-thread load | 1.62 | K = 8, four threads: 1.70 |

![Application slowdown at the two degraded rates, 95% intervals. The dashed lines
are the probe read at K = 1 idle (1.15) and at K = 8 with one competing thread
(1.35); each application sits on the line for its own concurrency.](figures/fig4-app-transfer.svg)

So the idle dependency-chain probe — the instrument a procurement check would
use — reports 1.15 where the same device costs a PageRank run 1.40, a 22%
understatement of the latency dimension alone, before bandwidth is considered
(§4.6.3). The probe is not wrong; it is being read at the wrong concurrency.
At idle, read at the application's own MLP, it recovers the application's
number to within two percentage points for connected components and BFS and
five for PageRank. Under external load the correspondence loosens: the
applications land at 1.48–1.62 against the probe's 1.70, because the probe's
K = 8 and the application's own MLP respond differently to a competing stream.
The idle case is the one that matters for the procurement decision in §5.1, and
there the match holds.

Redis is the counterpart: a single request pays almost nothing extra
(1.06× at p99 under pipeline 1), because its critical path is dominated by
scheduling and loopback rather than by memory-level parallelism. Pipelined
throughput still falls to 0.90× at Gen4 and 0.74× at Gen3, and its p99.9 rises
1.11× and 1.34×. A tail-sensitive deployment sees the degradation in its p99.9,
not in its median.

### 4.6.3 How much of this is bandwidth

Gen4 halves per-direction bandwidth as well as raising latency, so an
application slowdown conflates the two. §4.4 supplies the ceiling at each rate,
so the split can be measured rather than argued from nominal rates.

PageRank's edge payload is a hard lower bound on its traffic: 20 iterations over
1.05 × 10⁹ edges at 4 B each is 84.2 GB per run. Dividing that by the measured
time gives the bandwidth it actually achieves, to compare against the ceiling
measured on the same device at the same rate:

| Rate | Ceiling (§4.4) | PageRank achieved | Share of ceiling | Time |
|---|---:|---:|---:|---:|
| Gen5 | 22.02 GB/s | 6.67 GB/s | 31% | 12.6 s |
| Gen4 | 12.44 GB/s | 4.77 GB/s | 38% | 17.7 s |
| Gen3 | 6.66 GB/s | 2.93 GB/s | 44% | 28.7 s |

![PageRank wall time split into the bandwidth floor, the time the link must
spend moving edge payload at its measured ceiling, and the remainder. The floor
is under a third of the measured time at Gen5 and a little over 40% at
Gen3.](figures/fig5-bandwidth-floor.svg)

**PageRank never saturates the link.** It runs at less than half of the measured
ceiling at every rate. The share grows as the link narrows, which is the
signature of a fixed latency component gaining weight, not of approaching a
throughput wall; a bandwidth-bound workload would sit near 100%.

**Bandwidth alone over-predicts the slowdown.** A model attributing the whole
effect to bandwidth predicts the time ratio as the ratio of ceilings: 1.77 at
Gen4 and 3.31 at Gen3. Measured, the ratios are 1.40 and 2.28. The model
over-predicts by 26% and 45%.

**Latency alone reproduces both.** Reading the probe at PageRank's own
concurrency (§4.6.2) predicts 1.35 at Gen4 and 2.38 at Gen3, against 1.40 and
2.28 measured, within 4% in both directions. At this application level the
per-access cost is the whole story.

**The bandwidth floor imposes nothing.** At Gen3 the floor is
84.2 / 6.66 = 12.6 s, indistinguishable from the 12.6 s the same workload takes
at Gen5. Bandwidth places no lower bound at all on the Gen3 slowdown. An earlier
draft put that floor at 16.2 s by assuming a constant link efficiency across
rates; the measured ceilings replace the assumption and make the bandwidth
component smaller, not larger.

This is the conclusion of §4.6.1 reached from a different direction. There the
effect was 28× larger than serialisation time, which rules out a per-transfer
explanation; here the link's deliverable throughput is never the binding
constraint. Both say the cost is paid per access, not per byte.

---

### 4.7 Repeatability across retrains and reboots

§4.6 and §4.6.1 each rest on a single forced-retrain series. We repeated the
whole design four times: two sessions on each of two boots, with the visit
order randomized within a block and a fresh retrain at every visit. Two devices and two sessions
per boot give eight independent estimates of each rate ratio across the two
boots.

| Device | Rate | Boot A mean | Boot B mean | Within-boot SD | Between-boot SD |
|---|---|---:|---:|---:|---:|
| mem1 | Gen5 | 353.8 ns | 353.2 ns | 2.59 ns | 0.41 ns |
| mem1 | Gen4 | 408.7 | 409.6 | 1.10 | 0.65 |
| mem1 | Gen3 | 531.4 | 528.1 | 1.63 | 2.37 |
| mem0 | Gen5 | 369.4 | 373.1 | 1.63 | 2.57 |
| mem0 | Gen4 | 427.4 | 419.4 | 1.66 | 5.70 |
| mem0 | Gen3 | 558.6 | 543.8 | 2.30 | 10.46 |

![Standard deviation of per-access cost within a boot (blue) and between boots
(orange), K = 1 idle. For mem1 the between-boot value falls below the
within-boot value at Gen5 and Gen4; mem0 at Gen3 is the one pair that reverses
strongly.](figures/fig6-repeatability.svg)

For mem1 at Gen5 and Gen4, between-boot variation is *smaller* than within-boot
variation: retraining the link and rebooting the machine moves the result less
than running the same probe twice inside one boot (0.41 ns against 2.59 ns at
Gen5). At Gen3 the ordering reverses, 2.37 ns against 1.63 ns, so the slowest
rate carries a small residual dependence on boot state. The 12.6%
system-state shift we reported after an earlier reboot (§2.3) did not recur;
the local-DRAM reference stayed within 188–196 ns across both boots. mem0 drifts
more at Gen3 (2.0%), which is the one number that should be quoted with its boot
attached.

The model parameters repeat more tightly than the absolute values. Fitting
L = C + P·r in each of the four sessions:

| Source | C | P |
|---|---:|---:|
| E9 (earlier session) | 341.0 ns | 62.8 ns |
| mem0, four fits | 307.4 ns [303.1, 312.4] | 60.5 ns [57.3, 63.5] |
| mem1, four fits | 293.2 ns [287.5, 298.8] | 59.0 ns [57.0, 61.0] |

The slope P is stable across devices and boots at 59–61 ns, and E9's 62.8 ns
sits inside the mem0 interval. The intercept C is not: it moves by 14 ns
between devices and by 13 ns across the sessions measured on this harness, with
E9's 341 ns a further 34 ns above that range. C absorbs whatever system state
changes. **P is the transportable quantity; C is a property of the session.** Normalising each session by its own local-DRAM reference does not
remove C's variation, because C is a device-path intercept and the DRAM
reference measures a different path — the DRAM reference is what makes the
sessions comparable, not what fixes the intercept.

**One session was discarded.** The third session was taken with the CPU
governor pinned on the probe cores only, so the eight GAPBS threads ran with
six cores still on `powersave` and the two sockets settled at 3.3 and 3.8 GHz.
Its microbenchmark and Redis results were unaffected — both are dominated by
the pinned core — but its application results were not, and they were dropped.
The fix, pinning every CPU and verifying link width per cell, is now in the
harness. It is the same class of error as the five in §3.5, and like them it
inverted a conclusion before it was found.

---

## 5. Discussion

The results of §4 form one chain, and each link of it is measured. A CXL link can train below its advertised rate without any error being logged, and only the negotiated rate, compared with the advertised capability, shows it (§2.3). The standard check, idle latency, reports 18.5% for that degradation, but the same device costs 82.9% once eight threads compete for it (§4.2). The cost belongs to the link and not to the device: the same part sustains 22.02 GB/s at Gen5 and 12.44 GB/s at Gen4, and two devices at one rate are indistinguishable (§4.4, §4.6). It is paid per access, because it is 28 times what serialisation time predicts and follows 1/rate with a stable slope of 59 to 61 ns (§4.6.1, §4.7). It reaches applications at the size the probe shows when the probe is read at the application's own concurrency: PageRank slows 1.40 times at Gen4 against 1.15 times on the idle probe, and never uses more than 44% of the link (§4.6.2, §4.6.3). The three subsections below follow from this chain: what to do when choosing a link, what to monitor, and where the evidence stops.

### 5.1 For procurement and configuration

If a link decision is made on idle latency, the measured deficit of the degraded
link is 18.5% — plausibly inside the noise band of a vendor's own
characterisation, and easy to dismiss.

Under the three cost definitions of §4.2.1 the same measurement becomes 4.5×
larger (ratio of gaps at eight threads), 9.8× larger (ratio of absolute
per-access penalties), or 1.54× larger (ratio of latency ratios). Whichever
definition a procurement process uses, the idle measurement is the smallest of
the three and the only one that ignores load.

**Idle-latency evaluation reports the smallest of the three cost measures, and
it reports it under conditions no memory tier is deployed in.** That is the
result a link decision should rest on. The paper measures the cost of running a
link below its advertised rate, not the price of buying a faster one, so it
supplies the penalty side of a procurement comparison and leaves the price side
to the buyer.

### 5.2 For monitoring

The degradation we found was invisible to error counters and to device health:
capabilities advertised, target speed set, all AER fields zero, media status
normal. A loaded microbenchmark revealed it.

It was **not** invisible to inspection. Comparing negotiated speed against
advertised capability shows the discrepancy immediately (§2.3), and that is
exactly how we found it. The honest characterization is: silent to the checks
people actually run (error logs, health status, idle latency), visible to a
check almost nobody runs (negotiated-versus-advertised link speed).

That makes the recommendation concrete and cheap: **add negotiated link speed
to the deployment checklist, compared against advertised capability, rather than
adding another benchmark.** A one-line comparison of two `lspci` fields would
have caught this before any performance testing.

A loaded verification remains useful for a different purpose — quantifying what
the degradation costs — but it is not needed to *detect* it.

**Re-check after every reboot.** After an unrelated system crash, the degraded
link retrained at Gen5 without intervention (§2.3). The same mechanism that
produces a silent downgrade can produce a silent recovery, and silent recovery
implies silent re-emergence after the next reboot. A one-time provisioning check
is insufficient; the comparison should be part of any post-maintenance
verification and can be automated with a startup service.

### 5.3 Limitations

**Link speed and device identity are separated by experiment.** The two devices
differ in link speed and in physical identity. Forcing one device to retrain at
the other's rate (§4.6) measures the link effect on an otherwise unchanged part
and attributes 99% of the loaded gap to the link and 1% to the device. Once the
rates match, the two devices agree to 1.5% in §4.6 and to 0.59% at four threads
and above in §4.4.

**Root cause of the downgrade is unknown.** We established that it is a
training downgrade (capability advertised, target set, actual lower, no errors)
on a path with two retimers, and that no other device in the machine is
affected. Narrowing further requires board documentation or a physical
intervention that would destroy the comparison we rely on.

**Absolute bandwidth rests on a measured conversion.** §4.4 reports peak access
rate times a constant of 144.1 B per access, calibrated on the cells where the
device counters are complete (1 to 4 threads). At sixteen threads the device
request counter under-reads by up to 40%, so we do not report the counter's own
traffic total. The cross-rate and cross-device ratios, which carry the argument,
are independent of the constant because it is applied identically to every cell.

**The claim rests on the range where the instrument is validated.** Concurrency
equals K up to K = 8 (§3.4), and the 82.9% gap at eight competing threads (SD
2.2, 95% interval about ±5.5 points) is measured inside that range and
reproduced at 1.83 to 1.86 times by the independent forced-retrain campaign
across two boots (§4.7). Beyond it, the K = 16 probe has an effective
concurrency below nominal (null ratio 1.22, and 1.68 at K = 32), so its
125.7% at sixteen threads (±27 points on three repetitions) is a lower bound on
the trend and supports no numerical claim. Nothing in the mechanism or the
application results depends on it.

**Device identity is not stable across boots.** The CXL memdev numbering, and
with it the PMU instance name, changed between the two boots of §4.7: the same
instance name referred to different physical devices on the two boots. A
replication that keys on memdev or PMU names will attribute one device's traffic
to the other. Every cell in our campaign resolves the mapping from the PCI
address and records it; that record, not the name, is the identity.

**MLC's loaded-latency mode does not isolate a single CXL device, so it is not
used as a cross-check.** Driven with `-c`/`-j` pinned to each device, it reports
152.6–156.4 ns for the Gen4 device and 312.6–319.5 ns for the Gen5 device, the
opposite ordering to our measurement, and both values fall below its own idle
latency of 326.9 ns for the same path. Its bandwidth figure (141 GB/s) is
system-aggregate and nearly identical for both devices, which shows that the
measurement was not confined to the target device. Device-to-device comparisons
in this paper therefore use our own probe, whose placement is verified per cell
through `numa_maps`.

**Application coverage is four workloads, not a deployment.** §4.6.2 measures
PageRank, BFS, connected components and Redis at both degraded rates and two
load levels, and the transfer function turns out to be bounded rather than
open: 1.17× to 1.40× at Gen4 idle, with each application matching the probe at
its own concurrency. What we do not supply is a specific production service's
number, because that depends on its MLP and on its share of time in this tier.
The MLP-matching rule in §4.6.2 is how to obtain it: measure the probe at the
concurrency the service actually runs at, and at idle it recovers the
application's response to within five percentage points in all three of our
graph workloads.

**Redis is measured over a Unix socket on one machine.** Its single-request
path is dominated by scheduling and loopback rather than by memory access, so
its 1.06× p99 is a lower bound on what a network-attached deployment would see.
The pipelined result (0.90× throughput, 1.34× p99.9 at Gen3) is the
representative one.

---

## 6. Related Work

**CXL characterisation.** Melody (ASPLOS'25) is the most comprehensive study to
date: 265 workloads across 4 CXL type-3 devices under 7 memory latency
configurations spanning 140–410 ns, on 5 platforms. It establishes CXL tail
latency as a first-order concern and covers prefetcher effects.

Our contribution is complementary: Melody supplies performance numbers across
devices and workloads, and we identify an error structure in how such numbers
are obtained when a link silently trains below its advertised rate.

The two studies vary different things. Melody's 7 latency levels are not an
adjustable injection knob and not a sweep of negotiated link rates; they are a
latency spectrum assembled from two sources: the measured local access latency
of four real CXL devices (214, 239, 271, and 394 ns), plus three NUMA-emulated
CXL configurations on multi-socket platforms (140 and 190 ns on SKX2S — the
latter obtained by reducing uncore frequency — and 410 ns on SKX8S). All four
devices run as CXL 1.1 type-3 expanders; three use ×8 PCIe 5.0 lanes with one
memory channel, one uses ×16 with two. Their latency differences come from
vendor MC scheduling, row-buffer and thermal policy, and DDR4 versus DDR5
implementation choices — not from negotiated link speed, which Melody does not
sweep.

Where Melody holds the link fixed and varies device-internal implementation, we
hold device implementation fixed and vary the link. The 31 traffic-generating
threads in Melody's loaded-latency runs do inject 0–20K cycles of delay, but
that is a load-generation mechanism, not the definition of the 7 levels.

This distinction is what makes our result non-redundant: Melody's spectrum
would not surface a link-training downgrade, because none of its five axes is
link speed.

**Interference.** Mercury (arXiv 2412.08938) characterises intra-tier
interference in tiered memory and designs a QoS system around it, reporting
that local and CXL requests share the core's request handling. Our §4.3
independently reproduces the phenomenon but uses it as a measurement argument
rather than as a system design driver. MIKU (arXiv 2503.17864) analyses unfair
queueing in heterogeneous memory; CXL Interplay (DAC'25) characterises
coexisting-workload interference up to 93.2% degradation. Tierce (SOSP'26)
addresses observability for co-located tiers.

**Latency decomposition.** Recent work (IEEE TOC'26) decomposes end-to-end CXL
load latency on Xeon 6 and finds CXL contributes ~26% at the median while
CPU-internal components contribute 47%, concluding that for well-tuned devices
CXL is neither the dominant latency source nor the dominant source of variance.
Our result is not in conflict: we study a *mis-tuned* device. That is precisely
the case where CXL's contribution becomes visible — and where the standard
evaluation method hides it.

**Measurement methodology.** The pitfalls in §3.5 are individually documented,
several in tool manuals. Our contribution is to quantify their magnitudes and
to show that they are not independent curiosities but a correlated family:
every dependency-chain measurement on this platform was initially wrong in a
way that favoured a simpler story.

---

## 7. Conclusion

Two CXL devices, identical in model and firmware, adjacent serial numbers, same
machine. One trained at Gen4 while the system asked for Gen5, and no error was
recorded. At idle, the degraded link costs 18.5%. A single competing thread
doubles that. Under eight competing threads, measured with the K = 8 probe, it
is 82.9%, and an independent forced-retrain campaign across two boots reproduces
it. A K = 16 probe continues upward to 125.7% at sixteen threads, but that
figure carries a ±27 point interval and we rest nothing on it.

The gap is the link, not the devices. Forcing one device to retrain at the
other's rate — same hardware, only the negotiated speed changed — attributes 99%
of the loaded gap to link speed and 1% to device identity. Put both devices at
the same rate and they agree to within 1.5%.

The method used to make link configuration decisions — idle latency — ranks the
two correctly but measures the smallest of the three available cost figures:
4.5× smaller than the ratio of gaps, 9.8× smaller than the ratio of absolute
per-access penalties. It is not wrong about the direction. It is wrong about the
size, and it is wrong in the regime that matters.

And the size is not predictable from bandwidth. Halving the link rate costs
28× the difference in serialisation time. Whatever the link clock is governing
— pipeline depth, credit round-trip, PHY latency — a bandwidth model will
understate it by more than an order of magnitude.

---

## References

*Verification status is marked per entry. Entries marked [V] were confirmed
against the source during this work; [U] were located by search but not read in
full; [C] are cited from tool documentation. The author list and page numbers
of [U] entries must be checked against the published version before submission.*

**[1] [C]** Intel Corporation. *Memory Latency Checker v3.13 — User
Documentation.* Sections on `--idle_latency` (buffer-size effects, `-D` block
randomisation, `-e` prefetcher semantics), `--loaded_latency` (injection delay,
`-d`), and `-u` histogram output. Distinguishes "idle latency, also known as
unloaded latency" from loaded latency.

**[2] [V]** Melody: systematic CXL memory characterisation at scale. ASPLOS 2025.
265 workloads, 4 CXL type-3 devices, 7 memory latency configurations spanning
140–410 ns, 5 platforms. Verified details: the 7 configurations comprise
measured latencies of the four real devices (214, 239, 271, 394 ns) plus three
NUMA-emulated points (140 and 190 ns on SKX2S, the latter via reduced uncore
frequency; 410 ns on SKX8S). Devices run CXL 1.1 type-3; three at ×8 PCIe 5.0
with one memory channel, one at ×16 with two. Link rate is not among the swept
axes. *Author list to be confirmed from the published version.*

**[3] [U]** Mercury: QoS-aware tiered memory with intra-tier interference
characterisation. arXiv:2412.08938. Reports that local and CXL requests share
the core's request handling, and that saturating one tier degrades the other.

**[4] [U]** MIKU: unfair queueing analysis for heterogeneous memory. 
arXiv:2503.17864.

**[5] [U]** Tierce: observability for co-located tiered memory. SOSP 2026
(submitted/preprint).

**[6] [U]** CXL Interplay: characterisation of coexisting-workload interference
on CXL memory. DAC 2025.

**[7] [U]** End-to-end CXL load latency decomposition on Intel Xeon 6. IEEE
Transactions on Computers, 2026. Reports CXL contributing ~26% of median load
latency and ~90% of the variance residing in CPU-side components for
well-tuned devices.

**[8] [C]** PCI Express Base Specification, revisions covering 16.0 GT/s (Gen4)
and 32.0 GT/s (Gen5), including the Link Control 2 "Target Link Speed" field and
the 128b/130b encoding used in the bandwidth arithmetic of §4.4.

### Removed from an earlier draft

An earlier version asserted that a Gen5-capable device costs "roughly twice as
much in retimers, board material, and connector quality" as a Gen4 design. No
source was cited and none was found; the claim has been deleted from §5.1.

---

## Appendix A: Reproduction

Measurements in §4.1–§4.5 run unprivileged. The forced-retrain experiments
(§4.6, §4.6.2, §4.6.3, §4.7) require root, because they write `Target Link
Speed` in the upstream port's Link Control 2 register; the campaign refuses to
train below Gen3, having crashed the machine once at Gen2. The harness pins
every CPU to `performance`, pins uncore frequency, disables turbo and NUMA
balancing for the duration of a session, records the original values, and
restores them on exit including on SIGTERM.

```bash
gcc -O2 -Wall -o multichase multichase.c
python3 -I run_planA.py --stage e2 --reps 3        # idle MLP matrix
python3 -I run_e1b_matched.py --reps 3             # matched-load link experiment
python3 -I run_e2b_scaling.py --reps 3             # link gap vs load
python3 -I run_planA.py --stage e3 --reps 3        # interference 2x2
python3 -I rebuild_results.py                      # rebuild summaries from raw bins

# application and repeatability campaign (§4.6.2, §4.6.3, §4.7), as root
cd planB-20261124
sudo python3 -I campaign.py --blocks 1 --seed 1 --out runs/s1-<stamp>
./analyze_planB.py runs/s1-* runs/s2-* runs/s3-* runs/s4-* --skip s3-
```

The campaign needs GAPBS, Redis 7.2.6, a scale-26 Kronecker graph (9 GB) and a
streaming bandwidth probe (`bw.c`); all build without root and are not
versioned.

Raw per-access samples are not versioned (2.1 GB); summaries and every
per-run `mc.lat.bin` are.

## Appendix B: Data provenance

Every number in §4 is derived from `mc.lat.bin` (one uint32 per round, TSC
cycles) via `rebuild_results.py`, with
`ns_per_access = mean_round_cycles / 2.3 / K`. The E1 data set
(`runs/p20261113-195247`) is excluded as described in P4.
