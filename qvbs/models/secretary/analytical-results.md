# Analytical results of `secretary`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## threshold

- `p_best`: `secretary.10`, `secretary.30`, `secretary.100`, `secretary.300`, `secretary.1000`, `secretary.3000`, `secretary.10000`

Model: candidate i has relative rank j. After [reject] (l.33) the ranks 1,2,... are offered in turn and rank j is taken with probability 1/(i+1-j) (l.36-37), so P(rank j) = prod_{k<j}(1-1/(i+1-k)) * 1/(i+1-j) = 1/i: the relative rank is uniform on 1..i and independent of the past, as in the classical problem. For i=N only [accept] is enabled, so the last candidate must be accepted; the search always ends. Accepting a candidate with j=1 at i gives the best one with probability i/N (l.29), with j>1 never (l.30). This is the classical secretary problem with full recall excluded. The problem is monotone: stopping at a record i is at least as good as stopping at the next record iff i/N >= sum_{k=i+1..N} (i/((k-1)k))(k/N) = (i/N) sum_{t=i}^{N-1} 1/t, i.e. iff sum_{t=i}^{N-1} 1/t <= 1; this set of i is closed upwards, so by the one-stage-look-ahead theorem the optimal strategy rejects the first s candidates and accepts the first later record, where s is the largest index with sum_{t=s}^{N-1} 1/t > 1. Candidate k>s is chosen and is the best with probability (1/N)(s/(k-1)). (If no record appears the last candidate is accepted, which is not the best.) The threshold is confirmed and the sum evaluated in exact arithmetic.

Formula: p_best = (s/N) sum_{t=s}^{N-1} 1/t, s = max{ i : sum_{t=i}^{N-1} 1/t > 1 }

Check: independent value iteration of the model file for N=10: 0.3986904762, equal

References:

- J.P. Gilbert, F. Mosteller, Recognizing the maximum of a sequence, JASA 61 (1966) 35-73
- T.S. Ferguson, Who solved the secretary problem?, Statist. Sci. 4 (1989) 282-289

## backward-induction

- `exp_rank`: `secretary.10`, `secretary.30`, `secretary.100`, `secretary.300`, `secretary.1000`, `secretary.3000`, `secretary.10000`

Model: candidate i has relative rank j. After [reject] (l.33) the ranks 1,2,... are offered in turn and rank j is taken with probability 1/(i+1-j) (l.36-37), so P(rank j) = prod_{k<j}(1-1/(i+1-k)) * 1/(i+1-j) = 1/i: the relative rank is uniform on 1..i and independent of the past, as in the classical problem. For i=N only [accept] is enabled, so the last candidate must be accepted; the search always ends. Accepting pays j(N+1)/(i+1) (l.45), the expected absolute rank given relative rank j among i. Because the relative ranks are independent, the optimal expected rank c_i after rejecting candidate i does not depend on the ranks seen, and optimality (finite horizon) gives c_{N-1} = (1/N) sum_j j = (N+1)/2 and c_{i-1} = (1/i) sum_{j=1..i} min(j(N+1)/(i+1), c_i): accept iff j <= s_i = floor(c_i (i+1)/(N+1)). Closing the sum, c_{i-1} = (1/i)[ (N+1)/(i+1) s_i(s_i+1)/2 + (i-s_i) c_i ]. At i=1 the choice is between (N+1)/2 and c_1. This is the recursion of Lindley (1961) and Chow et al. (1964). It is evaluated in exact integer arithmetic (N>=3000: the exact fraction is only converted to the nearest double at the end).

Formula: exp_rank = min((N+1)/2, c_1), c_{N-1}=(N+1)/2, c_{i-1} = (1/i)[ (N+1)/(i+1) s(s+1)/2 + (i-s) c_i ], s = min(i, floor(c_i (i+1)/(N+1)))

Check: independent value iteration of the model file for N=10: 2.5579365080, equal; the values increase towards the known limit 3.8695

References:

- Y.S. Chow, S. Moriguti, H. Robbins, S.M. Samuels, Optimal selection based on relative rank, Israel J. Math. 2 (1964) 81-90
- D.V. Lindley, Dynamic programming and decision theory, Appl. Statist. 10 (1961) 39-51
