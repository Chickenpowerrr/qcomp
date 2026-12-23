# Analytical results of `raft-election`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## offsets

- `time_max`: `raft-election.3-5-150-3-12-500`, `raft-election.3-25-150-3-12-500`, `raft-election.5-5-150-3-12-500`, `raft-election.5-10-150-3-12-500`, `raft-election.5-15-150-3-12-500`, `raft-election.5-25-150-3-12-500`, `raft-election.5-50-150-3-12-500`
- `time_min`: `raft-election.3-5-150-3-12-500`, `raft-election.3-25-150-3-12-500`, `raft-election.5-5-150-3-12-500`, `raft-election.5-10-150-3-12-500`, `raft-election.5-15-150-3-12-500`, `raft-election.5-25-150-3-12-500`, `raft-election.5-50-150-3-12-500`
- `split_max`: `raft-election.3-5-150-3-12-500`, `raft-election.3-25-150-3-12-500`, `raft-election.5-5-150-3-12-500`, `raft-election.5-10-150-3-12-500`, `raft-election.5-15-150-3-12-500`, `raft-election.5-25-150-3-12-500`, `raft-election.5-50-150-3-12-500`
- `split_min`: `raft-election.3-5-150-3-12-500`, `raft-election.3-25-150-3-12-500`, `raft-election.5-5-150-3-12-500`, `raft-election.5-10-150-3-12-500`, `raft-election.5-15-150-3-12-500`, `raft-election.5-25-150-3-12-500`, `raft-election.5-50-150-3-12-500`
- `within`: `raft-election.3-5-150-3-12-500`, `raft-election.3-25-150-3-12-500`, `raft-election.5-5-150-3-12-500`, `raft-election.5-10-150-3-12-500`, `raft-election.5-15-150-3-12-500`, `raft-election.5-25-150-3-12-500`, `raft-election.5-50-150-3-12-500`

The N-1 servers that are alive have timers uniform on TMIN..TMIN+RAND. Let m be the time of the first timeout of a term. At w=1, DREQ units later, a server is a candidate iff its timer ran out at m, m+1, .., m+DREQ-1 (the ticks with w=0, DREQ, .., 2; the first ones, at m, are the 'first' candidates), all others vote. If the vote is split, candidates have restarted their timers at their own timeout, voters restart theirs at m+DREQ (action split redraws x for !c). So relative to m the next timeouts are a_i+U_i with U_i uniform on TMIN..TMIN+RAND and offsets a_i=min(T_i-m, DREQ): the multiset of offsets in {0..DREQ} is all that matters for the future; at the start all offsets are 0. The time of a term start to the next one is exactly min(a_i+U_i) (jump mn-1, ticks, split 1). Winning adds DREQ+DRESP (two or more ticks, then 1+DRESP). With j first candidates and V voters: win possible iff V+1>=MAJ (j=1) or V>=MAJ-1 (j>=2), split possible iff V+1<MAJ (j=1) or V<=j(MAJ-2) (j>=2). For N=3 never both; for N=5 both only for j=2, V=2. There a split costs at least another TMIN=150 > DREQ+DRESP=15 time units, so the expected time is maximal if such votes are always split and minimal if they are always won; this also gives the extreme split probabilities; a split vote ever occurs iff the first vote is split (otherwise there is a leader), so split_max/min are the probabilities that the first term allows/forces a split. 'within': winning at once at time t+15<=TB gives 1, so always splitting is minimal; if t+15>TB the bound is missed anyway. The distribution of (m, next offsets) is a product count; the expected times solve a linear system over the few offset multisets, 'within' is a finite sum over at most three terms (TMIN=150, TB=500). All exact.

Formula: E(s) = E[M + (win: DREQ+DRESP | split: E(s'))], M=min_i(a_i+U_i), s'_i=min(a_i+U_i-M, DREQ)

Check: own value iteration of the model files: 3-5 all five properties equal; the 5-5 file with TMIN=8, TB=60 (smaller) all five equal

References:

- D. Ongaro, J. Ousterhout, In Search of an Understandable Consensus Algorithm, USENIX ATC 2014
