# Analytical results of `ble-discovery`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## miss-recursion

- `latency_max`: `ble-discovery.0-64-16-10-1-5`, `ble-discovery.16-64-16-25-1-8`, `ble-discovery.16-256-32-40-1-10`, `ble-discovery.0-4096-512-160-1-1`, `ble-discovery.16-1024-128-160-1-20`, `ble-discovery.16-4096-512-160-1-22`, `ble-discovery.16-4096-512-1600-1-10`, `ble-discovery.16-12288-512-1600-1-10`
- `missed_max`: `ble-discovery.0-64-16-10-1-5`, `ble-discovery.16-64-16-25-1-8`, `ble-discovery.16-256-32-40-1-10`, `ble-discovery.0-4096-512-160-1-1`, `ble-discovery.16-1024-128-160-1-20`, `ble-discovery.16-4096-512-160-1-22`, `ble-discovery.16-4096-512-1600-1-10`, `ble-discovery.16-12288-512-1600-1-10`

The scanner repeats a cycle of length TS: receptive for phases 0..DS-DA, then not until TS. The first packet may be sent at any time in [0,TS], so at any phase; afterwards the only choices are the orders of simultaneous steps. A packet at phase DS-DA or TS (=0) can be missed (the scanner step after, or before, comes first) or received, so the scheduler can miss exactly at the phases in the closed set [DS-DA,TS]. Missing is never worse for either property: after a reception nothing more is earned. Fractional phases do not help: all durations are integers, so all packets have the same fractional part, and if phase x is in the closed set with integer end points, so is its integer part. After a missed packet the next one follows TA+d later, d uniform on 0..DELAY and independent (the invariants force the times), and the latency reward 0.625 runs in ad=1 and ad=3, i.e. during these gaps only. With M_k(x)= probability that the first k packets are all missed if the first has phase x: M_1 = 1 on the closed set, 0 elsewhere, and the recursion below; missed_max = max_x M_K(x); the expected latency is the sum over k>=1 of P(first k missed) times the mean gap, as gap k is independent of the first k misses. DELAY=0 is an exact finite count (the sum ends since the packets reach the window); for DELAY=16 the sum is taken until M_k<1e-18 in doubles (positive terms), missed_max is exact for TS<=1024, and equal to 1 where a phase exists from which the first K packets are missed for all delays (checked with truth values).

Formula: M_k(x) = [x in miss set] mean_d M_{k-1}((x+TA+d) mod TS); latency_max = 0.625 (TA+DELAY/2) max_x sum_{k>=1} M_k(x)

Check: own value iteration with integer clocks on the model files: 0-64-16-10-1-5 and 16-64-16-25-1-8, both properties equal
