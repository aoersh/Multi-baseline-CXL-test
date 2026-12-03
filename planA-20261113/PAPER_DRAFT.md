# Silent Link Degradation in CXL Memory: Idle-Latency Evaluation Misstates Its Cost

---

## Abstract

CXL memory devices are evaluated with idle-latency microbenchmarks, and link
decisions are made on the resulting numbers. We found two CXL devices of
identical model, firmware and adjacent serial numbers, on one dual-socket
Granite Rapids server, whose PCIe links trained at 16 and 32 GT/s. Both
advertise 32 GT/s, the system requests it, and no AER error is logged: the
degradation is invisible to every health check except a comparison of negotiated
against advertised speed, and it cleared on a reboot.

Measured with a dependency-chain probe at K = 8 in-flight loads, the slower
device costs 18.5% more per access when idle. The gap grows with load: the first
competing thread doubles it to 38.6%, and eight competing threads reach 82.9%
(SD 4.4), reproduced across devices at a fixed rate at 83.5% and 84.9%. Idle
latency therefore ranks the two configurations correctly and understates the
cost by a factor of 4.3 to 4.5.

We establish the cause rather than infer it. Forcing one device to retrain at
the other's rate, on unchanged hardware, attributes 73-88% of the idle gap and
99% of the loaded gap to the link. Two instruments agree the part delivers
22.1 GB/s at Gen5 against 12.5 at Gen4, so the device is not at a service
limit. The effect is 28 times the difference in serialisation time and
scales as 1/rate: the link is paid per access, not per byte.

Bandwidth, measured directly rather than assumed, explains neither the magnitude
nor the application. PageRank slows 1.40× at Gen4 and 2.28× at Gen3, BFS 1.36×
and 2.38×, connected components 1.17× and 1.95×, and a pipelined Redis GET
loses 10% of throughput; each matches the probe read at its own concurrency
rather than at idle, while a bandwidth-only model over-predicts them all.

The practical result is cheap: compare negotiated link speed against advertised
capability after every maintenance cycle, and do not price a link on idle
latency.

---

## 1. Introduction

A CXL memory device is a memory tier without cores of its own. This makes the
usual notion of locality ambiguous: a device can be *link-local* (attached to
the same socket) while being *compute-remote* (no core resides there). It also
makes link configuration unusually consequential, because every access to the
device traverses that link and nothing else amortises it.

Link-width and link-speed decisions are supported with characterisation
numbers. The de facto standard tool, Intel MLC, reports latency under
`--idle_latency`: a single dependency chain, no competing load. The published
characterisations of real CXL hardware report their latency numbers the same
way [9, 10, 2].

This paper asks a narrow question: **does idle latency predict what a link
configuration will cost once the system is busy?**

Our answer came from an accident of the platform rather than a designed
experiment. Two CXL devices in the same machine negotiated different link
speeds. They share model, firmware revision, serial-number range, driver and
NUMA arrangement, but they are not identical: they are separate parts on
separate root ports, with their own retimers and traces. The accident supplies
the contrast; §4.6 supplies the intervention that turns it into a causal test.

Contributions:

1. **A silent degradation, and a one-line check that finds it (§2.3, §5.2).**
   One of two otherwise identical CXL devices trains at Gen4 while the system
   requests Gen5. Capability is advertised, the target rate is set, and every AER
   field reads zero. Neither error counters nor idle latency reveal it;
   comparing negotiated speed against advertised capability does. The
   degradation is also transient: it cleared on a reboot and can return on the
   next maintenance cycle, so the check belongs in post-maintenance
   verification rather than in provisioning alone.

2. **The cost is load-dependent, and one competing thread is enough (§4.2,
   §4.2.1).** Idle, the gap is 18.5%. The first competing thread doubles it to
   38.6%, and eight competing threads reach 82.9% (SD 4.4) with the K = 8 probe,
   reproduced across devices at one fixed rate at 83.5% and 84.9% (§4.6). How
   large the effect appears depends on how "cost" is defined: 4.3–4.5× as a ratio
   of gaps, 9.8× as a ratio of absolute penalties, 1.54× as a ratio of latency
   ratios. We fix the first as the primary metric and report all three.

3. **The cost belongs to the link and is paid per access (§4.4–§4.6.1).**
   Retraining one device to the other's rate, on unchanged hardware, attributes
   73–88% of the idle gap and 99% of the loaded gap to the link, and devices at
   the same rate agree to within 1.5%. A symmetric DRAM control rules out socket
   asymmetry (−0.8 ns). Two independent instruments agree to within 4% that the
   same part delivers 22.1 GB/s at Gen5 against 12.5 at Gen4, so the device is
   not at a service limit. The effect is 28× the difference in serialisation time
   and scales as 1/rate with a slope near 60 ns per halving, which fixes its unit
   as per access rather than per byte.

4. **What the link costs an application, and how to predict it (§4.6.2,
   §4.6.3).** PageRank 1.40×, BFS 1.36× and connected components 1.17× at Gen4,
   and Redis losing 10% of pipelined throughput with its p99.9 up 1.34× at
   Gen3. Each application matches the probe read at its own concurrency rather
   than at idle, which turns the transfer from an unknown into a bounded
   prediction. Bandwidth cannot supply that prediction: PageRank never exceeds
   45% of the link, and a bandwidth-only model over-predicts the slowdown at
   both rates.

Three supporting controls are folded into these four rather than listed
separately. The concurrency instrument is validated against a null hypothesis up
to K = 8, and six measurement artefacts are quantified with dose-response
evidence (§3). The whole design is repeated across four sessions and two boots
with a fresh retrain per cell, where the slope P stays near 60 ns and the
intercept C absorbs the session (§4.7). The interference decomposition of §4.3
contributes a sign rather than a magnitude, because its ratio did not replicate
across devices.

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
and the experiments in §4 depend on that fact alone. Link-training failure is a
documented class in PCIe system testing [12], so we do not present the
phenomenon as new: what §4 measures is what such a downgrade costs once the
system is busy, and what §5.2 proposes is a check that detects it. The
board-level cause lies below what the operating system exposes and needs the
platform's board documentation.

**The degradation is transient.** After a server reboot triggered by an
unrelated experiment, mem0's link retrained at 32 GT/s without any
intervention. Using local DRAM as a cross-reboot reference to normalise out a
12.6% system-state shift, mem0's post-reboot latency converged to within 1.5%
of the Gen5 prediction (§4.6). This establishes that the downgrade was not a
permanent hardware fault: it appeared silently, persisted across the observation
window, and disappeared on reboot. Any deployment that only checks link speed at
provisioning time will miss re-emergence after a maintenance cycle.

### 2.4 What this enables, and what it does not

The two devices differ in negotiated link speed and in physical identity: they
are separate parts on separate root ports, with their own retimer instances and
board traces. A comparison between them does not isolate the link on its own,
and the rest of the paper is organised around separating the two explanations.
§4.4 shows that the slower device is not at a service limit, §4.5 rules out
socket asymmetry, and §4.6 changes one device's rate while holding its identity
fixed. That intervention, not the accidental contrast, is what turns the
comparison into a link effect. We never compare across machines, and we never
rely on absolute link-speed figures from a datasheet.

---

## 3. Measurement Methodology

Every result in §4 comes from a dependency-chain probe whose concurrency we set
and check. A single chase measures latency at one outstanding load, and real
services run at many, so the paper needs an instrument that holds the number of
in-flight loads at a chosen K. §3.1 to §3.3 describe the two probes we built.
§3.4 shows that K equals the memory-level parallelism for K up to 8, which is
the range in which we take our headline measurements. §3.5 lists the six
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

### 3.5 Six pitfalls that inverted our conclusions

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
The sub-32 population is block-internal reuse; it scales with cache capacity
and is unaffected by the prefetcher flag (`-e` is documented as *leaving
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
matched within 13%), the real gap is 60–83%. The original data set is
discarded and not used in this paper.

**(P5) Little's law on round times.** We initially estimated effective
concurrency as throughput × mean latency, and concluded the in-flight limit was
~10. That is invalid here: the round time is the maximum of K latencies, so
throughput × mean is necessarily below K. §3.4's null-hypothesis test is the
correct instrument; it shows the limit is 8 at K = 8 (ratio 1.06) and that the
shortfall at larger K is batching, not a cap near 10.

**(P6) An access count is not a bandwidth once probes share a core.** Running
more probes than the socket has physical cores means two processes per core,
and from that point the aggregate access count keeps rising while the bytes
moved do not. From sixteen to twenty-four probes the chase probe's access count
rises 14% to 23%, depending on device and rate, yet a streaming reader over the
same region at the same thread counts does not rise at all: at Gen5 it falls
from 22.6 to 21.7 GB/s. The device's own counter records proportionally fewer
bytes per access, which is the same effect seen from the other side. A
saturation sweep that reports accesses per second past the physical-core count
will therefore read a probe artefact as extra capacity. §4.4 keeps every
capacity number inside the physical-core count for this reason.

---

## 4. Evaluation

The evaluation is one argument in four steps. §4.1 and §4.2 show that idle latency understates the cost of the degraded link: the gap is 18.5% at idle and 82.9% under eight competing threads. §4.3 to §4.5 remove the alternative explanations in turn, namely interference domain, device saturation and socket asymmetry. §4.6 forces one device to retrain at the other's link rate and shows that the link, not the device, produces the gap, with a cost that scales as 1/rate and is 28 times what serialisation time predicts. §4.6.2 and §4.6.3 convert that cost into application run time, and §4.7 repeats the whole design across retrains and reboots.

All cells: 4 GiB cold ring, 64 B stride, placement verified via
`/proc/self/numa_maps` (every cell reports zero off-node pages). Repetition
counts differ by experiment and are stated where each is used: three for the
idle matrix (§4.1), the load sweep (§4.2) and the socket control (§4.5), three
for the forced-retrain series (§4.6), and two for the three-rate sweep (§4.6.1).
No result depends on a repetition count that is not stated in its own section.

### 4.1 Idle: the link gap is modest

![Per-access cost against probe concurrency, idle.](figures/fig2-latency-vs-k.svg)

*Figure 1: Per-access cost versus probe concurrency K, no competing load, for
the two CXL devices and local DRAM. The Gen4/Gen5 gap is 18-20% through K = 8, 17.7% at K = 16, then 33% at
K = 32 as the probe leaves its validated range; both CXL curves remain far above
DRAM at every K.*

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
percentage points up to 8 load threads, then diverge: the K=8 plateau is a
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
| 16 | 866.2 | 472.5 | 83.3% | 43,980,238 | 43,255,917 |

Repeat-to-repeat spread, defined as the range of a cell's three repetitions
divided by their mean, is 0.4–3.7% across the twelve cells of this table
(`p20261116-162039`). It describes a single cell's latency, not the gap: the
gap-level spread is larger and is reported in §4.2.1.

The device read counts confirm that the two devices received comparable
traffic, with one row-level qualification. The largest deviation is 12.6% and
it favours mem1, which is the direction that makes the gap a conservative
estimate; at 1, 2, 4 and 8 load threads mem1 sees 7.8%, 8.7%, 12.6% and 9.9%
more traffic respectively. The direction reverses in the two rows that carry
no useful load: at zero threads mem0 sees 0.3% more, and at sixteen threads
mem0 sees 1.6% more. The sixteen-thread row is also the one where the gap
stops growing (83.3% against 82.9% at eight threads), and its read counter is
the one §4.4 documents as under-reading at high concurrency, so we do not rest
the conservative argument on it. The argument applies to the rows from one to
eight threads, which are the rows that carry the load dependence.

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
from the same probe configuration. The idle term is the one quantity in this
paper with two defensible values. The 18.5% comes from the load sweep
(`p20261116-162039`); the idle matrix of §4.1, a different session, gives 19.3%
for the same configuration. Reading the ratio against the second baseline gives
4.30×, so we report the primary metric as **4.3 to 4.5×** and use 4.48× as the
point estimate that pairs with the table above.

The K = 16 probe gives 6.16× at sixteen load threads, pairing its own idle gap
(20.4%) with its own loaded gap (125.7%); that figure has a ±27 point interval
on three repetitions and illustrates the trend without carrying the result.
Probe configurations are never mixed: dividing the K = 16 loaded gap by the
K = 8 idle gap would give 6.79×, which is not a valid ratio.

**(ii) Ratio of absolute penalties** — how much more time per access is lost,
in nanoseconds:

| Load | mem0 − mem1 (ns) | vs idle |
|---:|---:|---:|
| 0 | 14.0 | 1.00× |
| 8 | 137.1 | **9.8×** |

This is the correct metric for a throughput-oriented decision: it is the extra
time each access pays. Both terms come from the same K = 8 throughput metric,
so the difference is a per-access cost, not a difference of single-access
latencies; §3.3 explains why that distinction matters. It is larger than (i)
because both devices get slower under load, so the *relative* gap grows more
slowly than the *absolute* one.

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

**The headline is the 8-thread gap: 82.9%.** The three repetitions at eight
competing threads give 80.2%, 88.0% and 80.6% (SD 4.4), a 95% t-interval of
about ±11 points. The spread sits in the Gen5 device: its loaded latency ranges
over 3.5% across repetitions while the Gen4 device's ranges over 1.7%, so the
dispersion is in the faster device's response to a fixed load rather than in
the link term. Two further checks bound the same quantity without an interval.
At a fixed rate and a fixed load the forced-retrain campaign compares the two
devices directly: mem0 at Gen4 against mem1 at Gen5 gives 83.5%, and the
reverse pairing 84.9% (cross-device table, §4.6). Within one device at a fixed
load the
Gen4-over-Gen5 ratio is 1.82 for mem0 and 1.86 for mem1, ranging 1.77 to 1.95
across the three sessions. At 16 threads, with the K = 16 probe, the
repetitions give 126.6%, 114.6% and 136.4% (mean 125.7%, SD 10.9), and the same
interval spans ±27 points. We therefore quote 82.9% as the result and show
125.7% as an illustration of where the trend goes.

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

A second view holds K fixed at three values and varies the load (E1b). Every
loaded cell in this table uses four competing threads, pinned to CPUs 1–4 on
socket 0 and 17–20 on socket 1 so that the load stays on the device's own
socket:

| K | load threads | idle gap | loaded gap | amplification |
|---:|---:|---:|---:|---:|
| 1 | 4 | 19.8% | 59.7% | 3.0× |
| 8 | 4 | 19.3% | 68.5% | 3.6× |
| 32 | 4 | 33.1% | 64.2% | 1.9× |

Idle gaps come from `p20261113-193614`; loaded gaps from `p20261116-152618`,
three repetitions each. The K = 8 loaded value of 68.5% is lower than the
82.9% of the main sweep because this table varies K at a *fixed four-thread
load*, while the main sweep holds K = 8 and raises the load to eight threads.

The amplification is 2–4× regardless of K, which is what makes the effect a
property of the *link* rather than of our probe configuration.

**Interpretation.** At idle, access latency is dominated by device service
time; the link has slack, so halving its bandwidth costs little. Under load the
link becomes part of the bottleneck and the halving materialises. This is not a
reversal of any physical law: it is the expected consequence of a narrower
pipe. What is not expected is that the standard evaluation method cannot see
it. Idle latency ranks the two configurations correctly but reports the
smallest of the three cost measures: **4.5× less than the ratio of gaps at
eight threads (3.9 to 5.1× once the spread measured on that gap is carried
through), 9.8× less than the ratio of absolute per-access penalties, and 1.54×
less than the ratio of latency ratios.** The misstatement begins at the first
competing thread, not at some higher concurrency.

### 4.3 Interference domain, not NUMA distance

![Same-device competition versus cross-socket access, K=1.](figures/fig3-interference.svg)

*Figure 3: Interference decomposition. Moving the competing load onto the device
under test costs 812 ns with a local probe and 656 ns with a cross-socket probe;
moving the probe to the other socket costs 102 ns.*

Our earliest experiments showed local accesses degrading more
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
gap would stand. It is settled here, and the answer is the link.

**Two independent tests, because the chase probe cannot answer it alone.** A
pointer-chase probe is bounded by the core's load queue, so a plateau in its
aggregate access rate admits two readings: the link delivers no more, or the
probe cannot ask for more. One test runs the dependency-chain probe of §3 as 1
to 16 concurrent processes of K = 8 on the device's own socket. Each device
carries a device-scoped CXL performance-monitoring unit that counts every
request reaching it from any CPU, so a separate reader measures that device
over the same window. The other test runs a streaming reader over a 4 GiB
region bound to the device's node, which has no per-core limit on outstanding
loads and reports bytes per second directly. The two share no assumption: the first estimates traffic from
an access count times a calibrated bytes-per-access constant, the second counts
bytes.

Attribution is verified before any number is used. With a probe bound to one
device only, that device's counter reads about 1.5 M requests/s while the idle
device reads 30–250/s, a separation near 5 × 10⁴. The CXL device numbering, and
with it the PMU instance name, changes between boots; every cell records the
mapping resolved from the PCI address, and no name is ever used as identity.

**Result.** Both parts, each retrained to every rate in turn:

| Rate | Nominal, ×8 | Streaming mem0 | mem1 | Chase T=16 mem0 | mem1 | Share of nominal |
|---|---:|---:|---:|---:|---:|---:|
| Gen5 | 31.50 GB/s | 22.12 | 22.27 | 21.42 | 21.46 | 70.2% |
| Gen4 | 15.75 | 12.53 | 12.54 | 12.13 | 12.13 | 79.6% |
| Gen3 | 7.90 | 6.53 | 6.54 | 6.50 | 6.50 | 82.7% |

Streaming values are means of six runs per cell (three thread counts, two
repetitions); chase values are the sixteen-probe point at 140.4 B per access.

**The plateau is the link, not the probe.** The streaming reader reaches
22.6 GB/s with eight threads and does not rise at sixteen or twenty-four
(22.03 and 21.68 GB/s at Gen5), so the ceiling is present with half the
machine's cores idle. The chase probe agrees to within 4% at sixteen probes.
Had the plateau been a probe limit, the two instruments would have disagreed at
exactly the point where the chase probe's concurrency runs out.

**Why the chase probe appears to rise past sixteen probes.** Extending the
chase sweep to 24 and 31 processes requires putting two probes on a physical
core, which raises the probe's access count by 14% to 23% at all three rates.
Bytes do not rise with it: the device counter records proportionally fewer
bytes per access, and the streaming reader, run at the same thread counts, is
flat. An access count is therefore not a bandwidth once probes share cores, and
we use no chase point above sixteen for capacity. This is the same class of
artefact as the six in §3.5, and it is listed there as P6.

![Achieved read bandwidth against probe count, two instruments.](figures/fig7-capacity.svg)

*Figure 4: Achieved read bandwidth as a share of the nominal per-direction
rate, from two instruments. The chase probe (solid) rises steeply from sixteen to twenty-four probes, where
probes begin to share physical cores, then falls at thirty-one; the streaming
reader (dashed) is flat from eight threads. Hollow points are access counts
rather than bytes and carry no capacity claim; colour is the link rate.*

**Capacity follows the link; the device does not constrain it.** The same part
delivers 22.1 GB/s at Gen5 and 12.5 at Gen4. The Gen4 figure is not a service
limit, because the same part exceeded it at Gen5. The plateaus scale with the
negotiated rate, to 0.566 of the Gen5 value at Gen4 and 0.295 at Gen3. Those
ratios sit above the nominal rate ratios of 0.5 and 0.25, which is what a fixed
per-access cost that does not scale with the link predicts: the slower the
link, the larger the fraction of it consumed. The residual 30% at Gen5 is close
to the protocol overhead of 64-byte reads, whose headers and framing account for
roughly that fraction of the line rate; we offer that as the most likely
explanation, not as a measured decomposition.

**At any one rate the two devices are indistinguishable.** The streaming
reader puts them within 0.7% at every rate (22.12 against 22.27, 12.53 against
12.54, 6.53 against 6.54), and the chase probe within 0.2% at sixteen probes
across all six (rate, device) cells. Whatever physical difference survives
between the two parts, throughput is not it.

**No point exceeds its own nominal rate.** 22.12 against 31.5, 12.53 against
15.75, 6.53 against 7.9. The check the earlier attempt failed, a throughput
figure above the physical ceiling of the link supposedly being measured, now
passes in every cell of both instruments.

**What the absolutes rest on.** The streaming reader needs no conversion: it
counts bytes. The chase-based figures apply a measured constant of 140.4 B per
access, calibrated on the cells at one to four probes where the device counters
are complete. We keep that constant only as a cross-check, because the capacity
claim no longer depends on it.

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

One session supplies the three quantities the decomposition needs:

| Quantity | Measurement | Session |
|---|---:|---|
| mem1 at Gen5 | 406.2 ns | `e8-20261123-153904` |
| mem1 forced to Gen4 | 463.1 ns | `e8-20261123-153904` |
| mem0 at Gen4 (other device) | 481.6 ns | `p20261113-193614` |

(K = 1, idle, 4 GiB cold ring; n = 3 per row)

In that session the link term is +56.9 ns and the device term +18.5 ns, a
75/25 split. The third row is from an earlier session, so this split is not a
within-session contrast: it compares mem0 as it stood in E2 with mem1 as it
stood in E8. The decomposition is therefore repeated independently inside each
of the four campaign sessions, where all three quantities come from one boot
and one retrain block:

| Session | mem1 Gen5 | mem1 Gen4 | mem0 Gen4 | Link | Device | Link share |
|---|---:|---:|---:|---:|---:|---:|
| s1 | 358.1 | 407.8 | 425.9 | +49.7 | +18.1 | 73% |
| s2 | 349.5 | 409.6 | 428.9 | +60.2 | +19.3 | 76% |
| s3 | 348.0 | 408.9 | 417.0 | +60.9 | +8.1 | 88% |
| s4 | 358.4 | 410.4 | 421.7 | +52.0 | +11.4 | 82% |

The link term is +50 to +61 ns and the device term +8 to +19 ns, so the link
accounts for **73% to 88%** of the idle gap. The device term is the less stable
of the two and is the one that moves with session state; the range above is the
honest bound on it, and it is why we quote the idle split as a range rather
than as the single 75% the first session happens to give.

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

**Cross-device reproduction under forced rates.** The campaign of §4.7 puts both
devices at every rate under the same eight-thread load, so the same gap can be
measured from a design that holds load and concurrency fixed and varies only
which device is at which rate:

| K = 8, 8 load threads | mem0 | mem1 |
|---|---:|---:|
| Gen4 | 336.0 ns | 340.4 ns |
| Gen5 | 184.2 ns | 183.1 ns |

The gap is mem0 at Gen4 over mem1 at Gen5, 336.0 / 183.1 = 83.5%, and the
reverse pairing 340.4 / 184.2 = 84.9%. Both reproduce the 82.9% of §4.2 from a
pairing that does not depend on the accidental contrast, and they are the two
numbers quoted in the abstract, contribution 2, §4.2.1 and §7.

### 4.6.1 The cost is per access, not per transfer time

The causal effect is established, but the obvious explanation for it is wrong.

Gen4 ×8 and Gen5 ×8 differ by ~2.03 ns in the serialisation time of a 64-byte
line (4.06 ns versus 2.03 ns at 15.75 and 31.5 GB/s). The forced-retrain pair
of §4.6 measures that step at **56.9 ns (406.2 → 463.1), 28× larger**; the
three-rate sweep below re-measures the same step in a later session at 59.3 ns
(403.8 → 463.1), 29×, and the 2.4 ns between the two sessions is the drift §4.7
documents. Either way the factor is the first and strongest evidence about the
mechanism: whatever the link spends its time on, it is not moving the payload.

The scaling then tests whether the effect is compatible with a per-access cost
that follows the link clock. We swept the upstream port through three rates
(Gen5, Gen4, Gen3) using the same `setpci` retrain method as §4.6, measuring
at K = 1 idle each time. Defining r = 32 / (rate in GT/s), so r = 1 at Gen5,
2 at Gen4, 4 at Gen3, the data fit a linear model:

**L = C + P · r**,     C = 341 ns,   P = 63 ns

| Rate  | GT/s | r | Measured (ns) | Model (ns) | Error |
|-------|-----:|--:|-----:|-----:|------:|
| Gen5  |   32 | 1 | 403.8 | 404 | 0.0% |
| Gen4  |   16 | 2 | 463.1 | 467 | −0.8% |
| Gen3  |    8 | 4 | 594.2 | 593 | +0.2% |

All three points lie within 1% of a two-parameter line through three points.
That is a consistency check, not a validation: with one degree of freedom left
the residuals are small almost by construction. What carries weight is that
the three points are monotonic in 1/rate and that no threshold behaviour is
visible. C = 341 ns is the intercept of this session; the four-session repeat
in §4.7 puts C between 287 and 315 ns, which is why C is quoted to the nearest
nanosecond here and treated as a session property there. P = 63 ns is the added
cost per halving of the rate, and the four-session fit puts P between 56 and
65 ns.

A fixed number of link-clock periods per access predicts exactly this scaling.
So does a cost that is fixed per byte, because the bytes per access are fixed
too. What rules the per-byte reading out is the magnitude, 56.9 ns against a
2.03 ns difference in transfer time, not the scaling. The comparison does not
depend on the line size we chose: the saturation sweep puts the traffic at 140 B
per access (§4.4), and at that granularity the transfer-time difference is
4.5 ns, still 13× smaller than the measured effect. The data therefore fix the
cost's unit, per access rather than per byte. They do not separate pipeline
depth, credit round-trip and PHY latency, which all belong to that unit and
which would take vendor counters this platform does not expose.

Under load the effect becomes super-linear: at K = 1 loaded, Gen3 access time
is 3.38× Gen5's, far above the 1.47× the idle model predicts from the same
intercept (though still below the 4× nominal rate ratio), so queueing turns a
1.47× per-access cost into a 3.38× one.

This matters for how the result should be used. The effect is real and
attributable, but a model that predicts it from bandwidth arithmetic alone will
underestimate it by more than an order of magnitude.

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
| Redis GET, pipeline 16, p99.9 | 1.11 [1.11, 1.12] | 1.34 [1.12, 1.56] |

Intervals are 95% percentile intervals from a cluster bootstrap over cells,
where a cell is one forced-retrain visit: one session, one device, one block.
Each ratio is formed within a cell, with Gen4 and Gen5 measured back to back on
the same device in the same session, so session-level drift in the absolute
times cancels in the ratio instead of inflating it. As a check, recomputing
each ratio from the three session means and taking a t-interval over the three
sessions gives bounds within two percentage points of those above for every row
except the tail latency. The session means themselves agree to within 0.8% of
each other for every row but that one; the widest is connected components under
four threads at Gen3, whose three sessions give 2.777, 2.737 and 2.748. The
ratios are therefore stable across boots, not an artefact of pooling cells. The exception is the Redis p99.9 at Gen3, whose three session
means are 1.44, 1.27 and 1.30: a tail metric is set by rare, session-dependent
events, so we report its session interval rather than the pooled one.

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

![Figure 5: Application slowdown at the two degraded rates, with 95% intervals.
The dashed lines are the probe read at K = 1 idle (1.15) and at K = 8 with one
competing thread (1.35); at idle each application sits on the line for its own
concurrency, and the correspondence loosens under external load. The 95%
intervals are at most 0.01 wide, narrower than the plot markers, and are given
numerically in the table above.](figures/fig4-app-transfer.svg)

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
| Gen5 | 22.12 GB/s | 6.67 GB/s | 30% | 12.6 s |
| Gen4 | 12.53 GB/s | 4.77 GB/s | 38% | 17.7 s |
| Gen3 | 6.53 GB/s | 2.93 GB/s | 45% | 28.7 s |

![Figure 6: PageRank wall time split into the bandwidth floor, the time the
link must spend moving edge payload at its measured ceiling, and the remainder.
The floor is under a third of the measured time at Gen5 and a little over 40%
at Gen3.](figures/fig5-bandwidth-floor.svg)

**PageRank never saturates the link.** It runs at less than half of the measured
ceiling at every rate. The share grows as the link narrows, which is the
signature of a fixed latency component gaining weight, not of approaching a
throughput wall; a bandwidth-bound workload would sit near 100%.

**Bandwidth alone over-predicts the slowdown.** A model attributing the whole
effect to bandwidth predicts the time ratio as the ratio of ceilings: 1.77 at
Gen4 and 3.39 at Gen3. Measured, the ratios are 1.40 and 2.28. The model
over-predicts by 26% and 49%.

**Latency alone reproduces both.** Reading the probe at PageRank's own
concurrency (§4.6.2) predicts 1.35 at Gen4 and 2.38 at Gen3, against 1.40 and
2.28 measured, within 5% in both directions. At this application level the
per-access cost is the whole story.

**The bandwidth floor is weak, not absent.** At Gen3 the floor is
84.2 / 6.53 = 12.9 s, close to the 12.6 s the same workload takes at Gen5. It
therefore bounds the Gen3/Gen5 ratio at about 1.0, which is not a constraint on
the 2.28 the workload actually shows. An earlier draft put that floor at 16.2 s
by assuming a constant link efficiency across rates; the measured ceilings
replace the assumption and make the bandwidth component smaller, not larger.

**Three models, ordered.** A constant-share model, which assumes PageRank takes
the same fraction of the ceiling at every rate, predicts 3.39; the measured
share rises from 30% to 45%, so that model is an upper bound on what bandwidth
could explain. Reading the probe at PageRank's own concurrency predicts 2.38.
The measurement is 2.28, and the floor is 1.0. The only model built on
bandwidth overshoots the measurement, while the reading built on per-access
latency lands within 5% of it.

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

![Figure 7: Standard deviation of per-access cost within a boot (blue) and
between boots (orange), K = 1 idle. For mem1 the between-boot value falls below
the within-boot value at Gen5 and Gen4; mem0 at Gen3 is the one pair that
reverses strongly.](figures/fig6-repeatability.svg)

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
| E9 (earlier session) | 341 ns | 63 ns |
| mem0, four fits | 307.4 ns [303.1, 312.4] | 60.5 ns [57.3, 63.5] |
| mem1, four fits | 293.2 ns [287.5, 298.8] | 59.0 ns [57.0, 61.0] |

The slope P is 60.5 ns for mem0 and 59.0 ns for mem1 across four fits each,
with the individual fits spanning 56 to 65 ns; E9's 63 ns sits inside the mem0
interval. The intercept C is not stable: it differs by 14 ns between devices
and by 13 ns across the sessions measured on this harness, with E9's 341 ns a
further 34 ns above that range. C absorbs whatever system state changes. **P
is the transportable quantity; C is a property of the session.** Normalising
each session by its own local-DRAM reference does not remove C's variation,
because C is a device-path intercept and the DRAM reference measures a
different path: the DRAM reference is what makes the sessions comparable, not
what fixes the intercept.

**One session was discarded.** The third session was taken with the CPU
governor pinned on the probe cores only, so the eight GAPBS threads ran with
six cores still on `powersave` and the two sockets settled at 3.3 and 3.8 GHz.
Its microbenchmark and Redis results were unaffected — both are dominated by
the pinned core — but its application results were not, and they were dropped.
The fix, pinning every CPU and verifying link width per cell, is now in the
harness. It is the same class of error as the six in §3.5, and like them it
inverted a conclusion before it was found.

---

## 5. Discussion

The results of §4 form one chain, and each link of it is measured. A CXL link can train below its advertised rate without any error being logged, and only the negotiated rate, compared with the advertised capability, shows it (§2.3). The standard check, idle latency, reports 18.5% for that degradation, but the same device costs 82.9% once eight threads compete for it (§4.2). The cost belongs to the link and not to the device: the same part sustains 22.1 GB/s at Gen5 and 12.5 GB/s at Gen4 under two independent instruments, and two devices at one rate are indistinguishable (§4.4, §4.6). It is paid per access, because it is 28 times what serialisation time predicts and follows 1/rate with a slope near 60 ns per halving (§4.6.1, §4.7). It reaches applications at the size the probe shows when the probe is read at the application's own concurrency: PageRank slows 1.40 times at Gen4 against 1.15 times on the idle probe, and never uses more than 45% of the link (§4.6.2, §4.6.3). The three subsections below follow from this chain: what to do when choosing a link, what to monitor, and where the evidence stops.

### 5.1 For procurement and configuration

If a link decision is made on idle latency, the measured deficit of the degraded
link is 18.5%, plausibly inside the noise band of a vendor's own
characterisation, and easy to dismiss.

Under the three cost definitions of §4.2.1 the same measurement becomes 4.3–4.5×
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
rates match, the two devices agree to 1.5% under load in §4.6 and to 0.7% at
every rate in §4.4.

**Root cause of the downgrade is unknown.** We established that it is a
training downgrade (capability advertised, target set, actual lower, no errors)
on a path with two retimers, and that no other device in the machine is
affected. Narrowing further requires board documentation or a physical
intervention that would destroy the comparison we rely on.

**Absolute bandwidth is now measured, not converted.** §4.4 reports bytes per
second directly, from a streaming reader that needs no conversion. The chase
figures shown alongside it apply a constant of 140.4 B per access, calibrated on
the cells at one to four probes where the device counters are complete; we keep
that constant as a cross-check only. Above sixteen probes the device request
counter under-reads badly and the chase probe's access count stops tracking
bytes, which is why no chase point above sixteen is used for capacity. The
cross-rate and cross-device ratios, which carry the argument, hold under both
instruments.

**The claim rests on the range where the instrument is validated.** Concurrency
equals K up to K = 8 (§3.4), and the 82.9% gap at eight competing threads (SD
4.4, 95% interval about ±11 points) is measured inside that range and
reproduced across devices at one fixed rate, at 83.5% and 84.9% (§4.6). Beyond
it, the K = 16 probe has an effective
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
The MLP-matching procedure in §4.6.2 is how to obtain it: measure the probe at the
concurrency the service actually runs at, and at idle it recovers the
application's response to within five percentage points in all three of our
graph workloads.

**One platform, and which quantities we expect to survive it.** Every number
here comes from one dual-socket Granite Rapids server, one CXL part model, one
retimer topology and one BIOS. The quantities do not all travel equally, and it
is worth saying which are which. We expect the following to transfer: the
direction and load dependence of the effect, the rule that an application
tracks the probe at its own concurrency, the cost's unit (per access rather than
per byte), and the slope P, which should scale with the nominal rate ratio
rather than with absolute nanoseconds. We expect the following to be
board-specific: the absolute latencies, the intercept C, the 28× ratio to
serialisation time, the 70% ceiling at Gen5, and the 45% link share of
PageRank. A second platform would test two things that this one cannot: whether
P scales with the nominal rate ratio, and whether the loaded-gap amplification
survives a different retimer topology. We report the transferable layer as a
claim and the board-specific layer as a measurement on this board.

**Redis is measured over a Unix socket on one machine.** Its single-request
path is dominated by scheduling and loopback rather than by memory access, so
its 1.06× p99 is a lower bound on what a network-attached deployment would see.
The pipelined result (0.90× throughput, 1.34× p99.9 at Gen3) is the
representative one.

---

## 6. Related Work

**Real-device characterisation.** Three studies measure genuine CXL hardware and
between them define the protocol we criticise. *Demystifying CXL Memory with
Genuine CXL-Ready Systems and Devices* (MICRO'23) gives the first comprehensive
evaluation of real CXL devices, with microbenchmarks and the CPU-CXL interplay.
*Performance Characterization of CXL Memory and Its Use Cases* (IPDPS'25)
characterises three expansion cards and their application impact. Melody
(ASPLOS'25) is the largest: 265 workloads across four type-3 devices under seven
latency configurations spanning 140–410 ns on five platforms.

All three report latency at whatever rate the device happened to negotiate, and
none treats negotiated rate as a variable. Our question is orthogonal to theirs:
not how fast CXL is, but what a configuration costs when the rate is not the one
assumed. Melody's seven levels are not a link-rate sweep either; they are a
spectrum assembled from four measured devices (214, 239, 271 and 394 ns) and
three NUMA-emulated points (140 and 190 ns on SKX2S, the latter by reducing
uncore frequency, and 410 ns on SKX8S). Their variation comes from vendor memory
controller scheduling, row-buffer and thermal policy, and DDR4 versus DDR5
choices, not from the link. Melody's 31 traffic-generating threads inject load
but do not define those levels. A spectrum built that way would not surface a
link-training downgrade, because link speed is not among its axes.

**Link training as a failure class.** The PCIe test literature documents
intermittent link-training failures, signal-integrity problems and their
performance consequences as a known class (ITC'25). We do not claim the
phenomenon is new. What contributions 1 and 3 add is a measurement of what such
a downgrade costs once the system is busy, and a one-line check that detects it.

**PMU-based CXL.mem profiling.** PathFinder (SIGCOMM'25) builds a CXL.mem
profiler from existing hardware PMUs, with path construction, stall-cycle
breakdown and an interference analyser, applied to seven case studies. Sections
4.3 and 4.4 use the same device-scoped counters, and we do not present the
method as new: the contribution there is using them to separate a link limit
from a device service limit, which is a different question from path
attribution.

**Load-dependent profiling.** That average idle latency does not characterise
performance under contention is not our claim to make. What a load sweep alone
cannot supply is attribution: a change in the gap under load is consistent with
a link effect, a device effect or a queueing effect, and separating them takes
the intervention of §4.6.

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
Our result is not in conflict: we study a *mis-tuned* device, which is precisely
the case where CXL's contribution becomes visible and where the standard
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
is 82.9% (SD 4.4), and a cross-device pairing at one fixed rate reproduces it
at 83.5% and 84.9%. A K = 16 probe continues upward to 125.7% at sixteen
threads, but that figure carries a ±27 point interval and we rest nothing on it.

The gap is the link, not the devices. Forcing one device to retrain at the
other's rate, with the same hardware and only the negotiated speed changed,
attributes 73 to 88% of the idle gap and 99% of the loaded gap to the link. Put
both devices at the same rate and they agree to within 1.5%.

The method used to make link configuration decisions, idle latency, ranks the
two correctly but reports the smallest of the three available cost figures: 4.3
to 4.5 times less than the ratio of gaps, 9.8 times less than the ratio of
absolute per-access penalties. It is not wrong about the direction. It is wrong
about the size, and it is wrong in the regime that matters.

And the size is not predictable from bandwidth. Halving the link rate costs 28
times the difference in serialisation time. Whatever the link clock governs,
whether pipeline depth, credit round-trip or PHY latency, a bandwidth model
will understate it by more than an order of magnitude.

The cheap response is not another benchmark. It is to compare negotiated link
speed against advertised capability after every maintenance cycle, and to
measure a candidate link under the load it will actually carry.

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

**[9] [U]** *Demystifying CXL memory with genuine CXL-ready systems and
devices.* MICRO 2023. DOI 10.1145/3613424.3614256. First comprehensive
evaluation of real CXL devices, with microbenchmarks and the CPU-CXL interplay.
*Author list to be confirmed from the published version.*

**[10] [U]** *Performance characterization of CXL memory and its use cases.*
IPDPS 2025. DOI 10.1109/ipdps64566.2025.00097. Characterises three genuine CXL
expansion cards and their application impact. *Author list to be confirmed.*

**[11] [U]** *Understanding and profiling CXL.mem using hardware performance
monitoring units* (PathFinder). SIGCOMM 2025. DOI 10.1145/3718958.3750479.
Builds a CXL.mem profiler from existing PMUs, with path construction,
stall-cycle breakdown and an interference analyzer. *Author list to be
confirmed.*

**[12] [U]** *Why is rigorous PCIe LTSSM testing a key to robust and reliable
systems?* ITC 2025. DOI 10.1109/itc58126.2025.00066. Data-centre case study of
link training state machine testing, covering intermittent link-training
failures, signal-integrity issues and the resulting performance degradation.
*Author list to be confirmed.*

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
streaming bandwidth probe (`bw.c`); all build without root.

**Artifact.** The measurement harness, the analysis scripts, the per-run
summaries that every number in §4 is derived from, and the raw per-access
sample for each run (`mc.lat.bin`, one uint32 per round) are available from the
authors on request, and will be deposited in a public archive on acceptance.
The full raw sample set is 2.1 GB; the harness regenerates it with the commands
above. Appendix B records which run supplies each number, so a reader can check
any single cell against the matching artifact.

## Appendix B: Data provenance

Every number in §4 is derived from `mc.lat.bin` (one uint32 per round, TSC
cycles) via `rebuild_results.py`, with
`ns_per_access = mean_round_cycles / 2.3 / K`. The E1 data set
(`runs/p20261113-195247`) is excluded as described in P4.

The table below records, for each quantity the paper states in prose, the run
that produced it and the value recomputed from that run's raw output. It exists
because one cell — mem1 at Gen5, K = 1, idle — is quoted in four sections and
comes from four different campaigns; without a ledger a reader cannot tell which
session a given absolute latency belongs to. A number that recurs across
sections is expected to differ slightly between them, and the run id says why.

| Section | Quantity | Value | Run | n |
|---|---|---|---:|---:|
| §2.3 | mem1 Gen5 K=1 idle, post-reboot natural experiment | 403.8 ns | `e9-20261123-172157` | 2 |
| §4.1 | idle gap K=1 (n2 vs n3) | 19.8% | `p20261113-193614` | 3 |
| §4.1 | idle gap K=8 (n2 vs n3) | 19.3% | `p20261113-193614` | 3 |
| §4.1 | CXL/DRAM at K=1 | 2.79× | `p20261113-193614` | 3 |
| §4.1 | CXL/DRAM at K=32 | 2.22× | `p20261113-193614` | 3 |
| §4.2 | load 0: mem0 / mem1 / gap | 89.5 / 75.5 / 18.5% | `p20261116-162039` | 3 |
| §4.2 | load 1: mem0 / mem1 / gap | 115.8 / 83.6 / 38.6% | `p20261116-162039` | 3 |
| §4.2 | load 2: mem0 / mem1 / gap | 184.5 / 113.3 / 62.8% | `p20261116-162039` | 3 |
| §4.2 | load 4: mem0 / mem1 / gap | 243.2 / 143.3 / 69.7% | `p20261116-162039` | 3 |
| §4.2 | load 8: mem0 / mem1 / gap | 302.4 / 165.3 / 82.9% | `p20261116-162039` | 3 |
| §4.2 | load 16: mem0 / mem1 / gap | 866.2 / 472.5 / 83.3% | `p20261116-162039` | 3 |
| §4.2 | three 8-thread repetitions | 80.2 / 88.0 / 80.6% | `p20261116-162039` | 3 |
| §4.2 | 95% t-interval on the 8-thread gap | ±10.9 points | `p20261116-162039` | 3 |
| §4.2 | K=16 gap at 16 threads | 125.7% | `p20261117-181603` | 3 |
| §4.2 | E1b loaded gap, K=1 / K=8 / K=32 (4 load threads) | 59.7 / 68.5 / 64.2% | `p20261116-152618` | 3 |
| §4.3 | node 2 2×2: local/idle, local/same-device, cross/idle, cross/same-device | 779.9 / 1592.0 / 881.9 / 1537.4 ns | `p20261113-200454` | 3 |
| §4.4 | chase peak rate Gen5/Gen4/Gen3, T ≤ 16 | 152.96 / 86.49 / 46.21 M/s | `sat2-20261130-1349` | 30 |
| §4.4 | streaming Gen5/Gen4/Gen3, mem0 | 22.12 / 12.53 / 6.53 GB/s | `n1b-20261201-1528` | 6 |
| §4.4 | streaming Gen5/Gen4/Gen3, mem1 | 22.27 / 12.54 / 6.54 GB/s | `n1b-20261201-1528` | 6 |
| §4.5 | CPU0→node0 K=1 / K=8 | 178.7 / 38.4 ns | `e5-20261120-150555` | 3 |
| §4.5 | CPU16→node1 K=1 / K=8 | 177.9 / 38.4 ns | `e5-20261120-150555` | 3 |
| §4.5 | CPU0→node1 K=1 / K=8 | 572.7 / 109.9 ns | `e5-20261120-150555` | 3 |
| §4.5 | CPU16→node0 K=1 / K=8 | 581.7 / 112.0 ns | `e5-20261120-150555` | 3 |
| §4.6 | mem1 Gen5 / mem1 forced Gen4 / mem0 Gen4, K=1 idle | 406.2 / 463.1 / 481.6 ns | `e8-20261123-153904` + `p20261113-193614` | 3 |
| §4.6 | no-drift recheck, Gen5 before → after | 406.2 → 405.5 ns | `e8-20261123-153904` | 3 |
| §4.6 | loaded K=1: mem1 Gen5 / forced Gen4 / mem0 Gen4 | 988.5 / 1587.1 / 1592.1 ns | `e8-20261123-153904` | 3 |
| §4.6.1 | Gen5 / Gen4 / Gen3, K=1 idle | 403.8 / 463.1 / 594.2 ns | `e9-20261123-172157` | 2 |
| §4.6.2 | PageRank, idle / 4-thread load, Gen4/Gen5 | 1.40 / 1.62 | planB s1,s2,s4 | 6 |
| §4.6.2 | PageRank, idle / 4-thread load, Gen3/Gen5 | 2.28 / 3.07 | planB s1,s2,s4 | 6 |
| §4.6.2 | BFS, idle / 4-thread load, Gen4/Gen5 | 1.36 / 1.48 | planB s1,s2,s4 | 6 |
| §4.6.2 | BFS, idle / 4-thread load, Gen3/Gen5 | 2.38 / 2.55 | planB s1,s2,s4 | 6 |
| §4.6.2 | connected components, idle / 4-thread load, Gen4/Gen5 | 1.17 / 1.54 | planB s1,s2,s4 | 6 |
| §4.6.2 | connected components, idle / 4-thread load, Gen3/Gen5 | 1.95 / 2.75 | planB s1,s2,s4 | 6 |
| §4.7 | mem1 Gen5 / Gen4 / Gen3, K=1 idle | 353.5 / 409.2 / 529.8 ns | planB s1–s4 | 4 |
| §4.7 | mem0 Gen5 / Gen4 / Gen3, K=1 idle | 371.2 / 423.4 / 551.2 ns | planB s1–s4 | 4 |

Repetition counts and session membership: `p20261113-193614`, `p20261116-162039`,
`p20261116-152618`, `p20261117-181603`, `p20261113-200454` and
`e5-20261120-150555` are three repetitions per cell; `e8-20261123-153904` is
three; `e9-20261123-172157` is two; the planB campaign is four sessions over two
boots, with the application cells of s3 dropped (§4.7) and the microbenchmark
cells of s3 kept. The rate labels are the negotiated rates, read back from both
ends of the link in every cell; the CXL memdev numbering changes between boots,
so every cell records the device-to-PMU mapping resolved from the PCI address.
