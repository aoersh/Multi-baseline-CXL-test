# Appendix B: provenance ledger

Every absolute number in the paper, with the run that produced it and the value
recomputed from that run's raw output. `--` marks a number reported only in a table.

| Section | Quantity | Manuscript | Recomputed | Source | n |
|---|---|---:|---:|---|---:|
| §2.3 | mem0 post-reboot, normalised to the local-DRAM reference | 431.0 vs 424.7 predicted (1.5%) | 431.0 | `E9 natural experiment` | 1 |
| §4.1 | idle n0-local K=1 | -- | 172.7 | `p20261113-193614` | 3 |
| §4.1 | idle n0-local K=2 | -- | 105.8 | `p20261113-193614` | 3 |
| §4.1 | idle n0-local K=4 | -- | 61.1 | `p20261113-193614` | 3 |
| §4.1 | idle n0-local K=8 | -- | 38.4 | `p20261113-193614` | 3 |
| §4.1 | idle n0-local K=16 | -- | 26.3 | `p20261113-193614` | 3 |
| §4.1 | idle n0-local K=32 | -- | 20.8 | `p20261113-193614` | 3 |
| §4.1 | idle n1-cross K=1 | -- | 568.7 | `p20261113-193614` | 3 |
| §4.1 | idle n1-cross K=2 | -- | 321.5 | `p20261113-193614` | 3 |
| §4.1 | idle n1-cross K=4 | -- | 185.7 | `p20261113-193614` | 3 |
| §4.1 | idle n1-cross K=8 | -- | 110.2 | `p20261113-193614` | 3 |
| §4.1 | idle n1-cross K=16 | -- | 71.9 | `p20261113-193614` | 3 |
| §4.1 | idle n1-cross K=32 | -- | 56.6 | `p20261113-193614` | 3 |
| §4.1 | idle n2-local K=1 | -- | 481.6 | `p20261113-193614` | 3 |
| §4.1 | idle n2-local K=2 | -- | 266.2 | `p20261113-193614` | 3 |
| §4.1 | idle n2-local K=4 | -- | 150.5 | `p20261113-193614` | 3 |
| §4.1 | idle n2-local K=8 | -- | 90.8 | `p20261113-193614` | 3 |
| §4.1 | idle n2-local K=16 | -- | 60.5 | `p20261113-193614` | 3 |
| §4.1 | idle n2-local K=32 | -- | 46.3 | `p20261113-193614` | 3 |
| §4.1 | idle n3-local K=1 | -- | 401.9 | `p20261113-193614` | 3 |
| §4.1 | idle n3-local K=2 | -- | 222.8 | `p20261113-193614` | 3 |
| §4.1 | idle n3-local K=4 | -- | 127.2 | `p20261113-193614` | 3 |
| §4.1 | idle n3-local K=8 | -- | 76.1 | `p20261113-193614` | 3 |
| §4.1 | idle n3-local K=16 | -- | 51.5 | `p20261113-193614` | 3 |
| §4.1 | idle n3-local K=32 | -- | 34.8 | `p20261113-193614` | 3 |
| §4.1 | idle n2-cross K=1 | -- | 930.3 | `p20261113-193614` | 3 |
| §4.1 | idle n2-cross K=2 | -- | 522.9 | `p20261113-193614` | 3 |
| §4.1 | idle n2-cross K=4 | -- | 298.4 | `p20261113-193614` | 3 |
| §4.1 | idle n2-cross K=8 | -- | 175.1 | `p20261113-193614` | 3 |
| §4.1 | idle n2-cross K=16 | -- | 113.8 | `p20261113-193614` | 3 |
| §4.1 | idle n2-cross K=32 | -- | 88.7 | `p20261113-193614` | 3 |
| §4.1 | idle n3-cross K=1 | -- | 910.2 | `p20261113-193614` | 3 |
| §4.1 | idle n3-cross K=2 | -- | 510.8 | `p20261113-193614` | 3 |
| §4.1 | idle n3-cross K=4 | -- | 289.3 | `p20261113-193614` | 3 |
| §4.1 | idle n3-cross K=8 | -- | 167.4 | `p20261113-193614` | 3 |
| §4.1 | idle n3-cross K=16 | -- | 112.3 | `p20261113-193614` | 3 |
| §4.1 | idle n3-cross K=32 | -- | 88.1 | `p20261113-193614` | 3 |
| §4.1 | idle gap K=1 (n2 vs n3) | 19.8% | 19.8% | `p20261113-193614` | 3 |
| §4.1 | idle gap K=8 (n2 vs n3) | 19.3% | 19.3% | `p20261113-193614` | 3 |
| §4.1 | CXL/DRAM at K=1 | 2.79x | 2.79x | `p20261113-193614` | 3 |
| §4.1 | CXL/DRAM at K=32 | 2.22x | 2.22x | `p20261113-193614` | 3 |
| §4.2 | load 0: mem0 / mem1 / gap | -- | 89.5 / 75.5 / 18.5% | `p20261116-162039` | 3 |
| §4.2 | load 1: mem0 / mem1 / gap | -- | 115.8 / 83.6 / 38.6% | `p20261116-162039` | 3 |
| §4.2 | load 2: mem0 / mem1 / gap | -- | 184.5 / 113.3 / 62.8% | `p20261116-162039` | 3 |
| §4.2 | load 4: mem0 / mem1 / gap | -- | 243.2 / 143.3 / 69.7% | `p20261116-162039` | 3 |
| §4.2 | load 8: mem0 / mem1 / gap | -- | 302.4 / 165.3 / 82.9% | `p20261116-162039` | 3 |
| §4.2 | load 16: mem0 / mem1 / gap | -- | 866.2 / 472.5 / 83.3% | `p20261116-162039` | 3 |
| §4.2 | headline gap at 8 threads | 82.9% | 82.9% | `p20261116-162039` | 3 |
| §4.2 | the three 8-thread repetitions | 80.2 / 88.0 / 80.6 (SD 4.4) | 80.2 / 88.0 / 80.6 | `p20261116-162039` | 3 |
| §4.2 | 95% t-interval on the 8-thread gap | about +/-11 points | +/-10.9 points | `p20261116-162039` | 3 |
| §4.2 | K=16 gap at 16 threads | 125.7% | 125.7% | `p20261117-181603` | 3 |
| §4.2 | E1b loaded gap K=1 (4 load threads on cpus 1-4 / 17-20) | -- | 59.7% | `p20261116-152618` | 6 |
| §4.2 | E1b loaded gap K=8 (4 load threads on cpus 1-4 / 17-20) | -- | 68.5% | `p20261116-152618` | 6 |
| §4.2 | E1b loaded gap K=32 (4 load threads on cpus 1-4 / 17-20) | -- | 64.2% | `p20261116-152618` | 6 |
| §4.3 | node2 2x2: local/load0, local/load2, cross/load0, cross/load2 | -- | 779.9 / 1592.0 / 881.9 / 1537.4 | `p20261113-200454` | 3 |
| §4.4 | chase peak access rate Gen5/Gen4/Gen3 (T<=16) | 152.96 / 86.49 / 46.25 M/s | 152.96 / 86.49 / 46.21 | `sat2-20261130-1349` | 30 |
| §4.5 | CPU0->node0 K=1 / K=8 | -- | 178.7 / 38.4 | `e5-20261120-150555` | 3 |
| §4.5 | CPU16->node1 K=1 / K=8 | -- | 177.9 / 38.4 | `e5-20261120-150555` | 3 |
| §4.5 | CPU0->node1 K=1 / K=8 | -- | 572.7 / 109.9 | `e5-20261120-150555` | 3 |
| §4.5 | CPU16->node0 K=1 / K=8 | -- | 581.7 / 112.0 | `e5-20261120-150555` | 3 |
| §4.6 | mem1 Gen5 / mem1 forced Gen4 / mem0 Gen4, K=1 idle | 406.2 / 463.1 / 481.6 | 406.2 / 463.1 / 481.6 | `e8-20261123-153904 + p20261113-193614` | 3 |
| §4.6 | no-drift recheck Gen5 before/after | 406.2 -> 405.5 | 406.2 -> 405.5 | `e8-20261123-153904` | 3 |
| §4.6 | loaded K=1: mem1 Gen5 / forced Gen4 / mem0 Gen4 | 988.5 / 1587.1 / 1592.1 | 988.5 / 1587.1 / 1592.1 | `e8-20261123-153904` | 3 |
| §4.6.1 | Gen5 / Gen4 / Gen3 K=1 idle | 403.8 / 463.1 / 594.2 | 403.8 / 463.1 / 594.2 | `e9-20261123-172157` | 2 |
| §4.7 | mem1 gen5 K=1 idle | -- | 353.5 | `planB s1,s2,s4` | 4 |
| §4.7 | mem1 gen4 K=1 idle | -- | 409.2 | `planB s1,s2,s4` | 4 |
| §4.7 | mem1 gen3 K=1 idle | -- | 529.8 | `planB s1,s2,s4` | 4 |
| §4.7 | mem0 gen5 K=1 idle | -- | 371.2 | `planB s1,s2,s4` | 4 |
| §4.7 | mem0 gen4 K=1 idle | -- | 423.4 | `planB s1,s2,s4` | 4 |
| §4.7 | mem0 gen3 K=1 idle | -- | 551.2 | `planB s1,s2,s4` | 4 |
| §4.6 | cross-device pairing: mem0@Gen4 / mem1@Gen5 (K=8, 8 threads) | -- | 336.0 / 183.1 ns | `planB s1,s2,s4` | 4 |
| §4.6 | cross-device pairing: mem1@Gen4 / mem0@Gen5 (K=8, 8 threads) | -- | 340.4 / 184.2 ns | `planB s1,s2,s4` | 4 |
| §4.6.2 | pr load 0 gen4/gen5 | 1.40 | 1.40 [1.39, 1.41] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | pr load 0 gen3/gen5 | 2.28 | 2.28 [2.25, 2.30] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | bfs load 0 gen4/gen5 | 1.36 | 1.36 [1.35, 1.36] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | bfs load 0 gen3/gen5 | 2.38 | 2.38 [2.36, 2.41] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | cc load 0 gen4/gen5 | 1.17 | 1.17 [1.16, 1.18] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | cc load 0 gen3/gen5 | 1.95 | 1.95 [1.94, 1.96] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | pr load 4 gen4/gen5 | 1.62 | 1.62 [1.62, 1.63] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | pr load 4 gen3/gen5 | 3.07 | 3.07 [3.05, 3.08] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | bfs load 4 gen4/gen5 | 1.48 | 1.48 [1.47, 1.48] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | bfs load 4 gen3/gen5 | 2.55 | 2.55 [2.55, 2.56] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | cc load 4 gen4/gen5 | 1.54 | 1.54 [1.53, 1.54] n=6 | `planB s1,s2,s4` | 6 |
| §4.6.2 | cc load 4 gen3/gen5 | 2.75 | 2.75 [2.73, 2.79] n=6 | `planB s1,s2,s4` | 6 |
| §4.4 | sat2-20261130-1349 (chase): mem0 gen5 | -- | 21.48 GB/s | `sat2-20261130-1349` | 1 |
| §4.4 | sat2-20261130-1349 (chase): mem0 gen4 | -- | 12.14 GB/s | `sat2-20261130-1349` | 1 |
| §4.4 | sat2-20261130-1349 (chase): mem0 gen3 | -- | 6.49 GB/s | `sat2-20261130-1349` | 1 |
| §4.4 | sat2-20261130-1349 (chase): mem1 gen5 | -- | 21.46 GB/s | `sat2-20261130-1349` | 1 |
| §4.4 | sat2-20261130-1349 (chase): mem1 gen4 | -- | 12.13 GB/s | `sat2-20261130-1349` | 1 |
| §4.4 | sat2-20261130-1349 (chase): mem1 gen3 | -- | 6.49 GB/s | `sat2-20261130-1349` | 1 |
| §4.4 | n1b (streaming): mem0 gen5 | -- | 22.12 GB/s | `n1b-20261201-1528` | 6 |
| §4.4 | n1b (streaming): mem0 gen4 | -- | 12.53 GB/s | `n1b-20261201-1528` | 6 |
| §4.4 | n1b (streaming): mem0 gen3 | -- | 6.53 GB/s | `n1b-20261201-1528` | 6 |
| §4.4 | n1b (streaming): mem1 gen5 | -- | 22.27 GB/s | `n1b-20261201-1528` | 6 |
| §4.4 | n1b (streaming): mem1 gen4 | -- | 12.54 GB/s | `n1b-20261201-1528` | 6 |
| §4.4 | n1b (streaming): mem1 gen3 | -- | 6.54 GB/s | `n1b-20261201-1528` | 6 |

## Notes

- **§2.3 — mem0 post-reboot, normalised to the local-DRAM reference**: not in the sweep csv: e9-20261123-172157 holds the forced-device series; the post-reboot mem0 measurement is in the E9 natural-experiment record
- **§4.1 — idle gap K=8 (n2 vs n3)**: the 19.3% the manuscript cites in 4.1; the abstract's 18.5% is a different run
- **§4.2 — the three 8-thread repetitions**: paper now quotes the committed run: recomputed SD 4.4, range 7.8 points
- **§4.2 — 95% t-interval on the 8-thread gap**: an earlier draft carried an SD of 2.2 and a +/-5.5 point interval from a pre-correction data set; both are now replaced by the measured values
- **§4.2 — E1b loaded gap K=1 (4 load threads on cpus 1-4 / 17-20)**: load level is 4 threads; the manuscript table omits it
- **§4.2 — E1b loaded gap K=8 (4 load threads on cpus 1-4 / 17-20)**: load level is 4 threads; the manuscript table omits it
- **§4.2 — E1b loaded gap K=32 (4 load threads on cpus 1-4 / 17-20)**: load level is 4 threads; the manuscript table omits it
- **§4.4 — chase peak access rate Gen5/Gen4/Gen3 (T<=16)**: T>16 excluded: SMT raises accesses, not bytes
- **§4.6 — mem1 Gen5 / mem1 forced Gen4 / mem0 Gen4, K=1 idle**: mem0 figure comes from E2, not E8; this is the "original gap" the manuscript cites
- **§4.6 — loaded K=1: mem1 Gen5 / forced Gen4 / mem0 Gen4**: mem0 figure from E1b
- **§4.6.1 — Gen5 / Gen4 / Gen3 K=1 idle**: n=2 per point
- **§4.7 — mem1 gen5 K=1 idle**: pooled over four sessions; only the application cells of s3 are dropped
- **§4.7 — mem1 gen4 K=1 idle**: pooled over four sessions; only the application cells of s3 are dropped
- **§4.7 — mem1 gen3 K=1 idle**: pooled over four sessions; only the application cells of s3 are dropped
- **§4.7 — mem0 gen5 K=1 idle**: pooled over four sessions; only the application cells of s3 are dropped
- **§4.7 — mem0 gen4 K=1 idle**: pooled over four sessions; only the application cells of s3 are dropped
- **§4.7 — mem0 gen3 K=1 idle**: pooled over four sessions; only the application cells of s3 are dropped
- **§4.6 — cross-device pairing: mem0@Gen4 / mem1@Gen5 (K=8, 8 threads)**: ratio 1.835 = 83.5%
- **§4.6 — cross-device pairing: mem1@Gen4 / mem0@Gen5 (K=8, 8 threads)**: ratio 1.849 = 84.9%
- **§4.6.2 — pr load 0 gen4/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — pr load 0 gen3/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — bfs load 0 gen4/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — bfs load 0 gen3/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — cc load 0 gen4/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — cc load 0 gen3/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — pr load 4 gen4/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — pr load 4 gen3/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — bfs load 4 gen4/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — bfs load 4 gen3/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — cc load 4 gen4/gen5**: range is across sessions/blocks, not a CI
- **§4.6.2 — cc load 4 gen3/gen5**: range is across sessions/blocks, not a CI
