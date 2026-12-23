# Analytical results of `spectrum-access`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## belief

- `throughput`: `spectrum-access.2-3-2`, `spectrum-access.3-5-3`, `spectrum-access.3-10-6`
- `quota`: `spectrum-access.2-3-2`, `spectrum-access.3-5-3`, `spectrum-access.3-10-6`
- `lastslot`: `spectrum-access.2-3-2`, `spectrum-access.3-5-3`, `spectrum-access.3-10-6`

The channels are independent Markov chains and beta=1-alpha for all of them, so every channel starts idle with probability 1/2 (stationary). In a slot one channel is sensed; an acknowledgement (probability (1-EPS) if idle, never if busy) shows that it was idle, no acknowledgement changes the probability w that it was idle to w EPS/(w EPS+1-w) (Bayes); the other channels give no information. So the conditional law of the channels is always a product, described by one probability per channel, which moves to w beta+(1-w) alpha between slots. ack and good are observed and add nothing else. The value of k slots to go is a function of these N probabilities (and, for quota, of the number of successes still needed) and satisfies the recursion below; only finitely many probabilities occur (they depend on the slots since the last acknowledgement of the channel in which it was sensed). Evaluated exactly for T<=5 and in doubles for T=10 (finite recursion of averages and maxima, rounding error about 1e-15).

Formula: V_k(w) = max_i [w_i(1-EPS)(r + V_{k-1}(hit_i)) + (1-w_i(1-EPS)) V_{k-1}(miss_i)], r=1 for throughput, 0 otherwise; lastslot: V_1 = max_i w_i(1-EPS); quota: V=1 once Q successes are reached

Check: own exact belief expansion of the model file, 2-3-2, all three properties: equal

References:

- Q. Zhao, L. Tong, A. Swami, Y. Chen, Decentralized cognitive MAC for opportunistic spectrum access in ad hoc networks: a POMDP framework, IEEE JSAC 25 (2007)
