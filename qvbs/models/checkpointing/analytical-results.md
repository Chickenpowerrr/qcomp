# Analytical results of `checkpointing`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## balanced-segments

- `time`: `checkpointing.288-1-2-96-360`, `checkpointing.288-2-4-48-360`, `checkpointing.1008-1-2-96-1150`, `checkpointing.2016-1-2-96-2300`, `checkpointing.4032-1-2-96-4850`, `checkpointing.8640-1-2-96-10300`, `checkpointing.25920-1-2-96-30900`

Structure: at (w,u=0) with no restart pending the only randomness until the next saved checkpoint is whether a failure occurs (every counted tick fails with pf=1/MTBF independently, l.35-39), and [checkpoint] itself takes no time (l.36, no reward) but D counted ticks [writing] follow (l.37-38). So a strategy amounts to choosing in (w,0) how many ticks k to work before the next checkpoint; the segment succeeds iff L ticks in a row succeed, L=k+D, or L=k=WORK-w for the last segment (done as soon as w+u=WORK, l.49; checkpointing before finishing the last segment is just a shorter segment). A failure resets u and c and starts a restart, which needs RESTART successive failure-free ticks (l.39) and returns to (w,0). Let s=1-pf, M=MTBF. A run of L successes tried once takes (1-s^L)/pf ticks on average; a restart takes C=(s^-RESTART - 1)M on average (the same formula for a run of RESTART successes with retries). The expected time X to get through a segment satisfies X=(1-s^L)M+(1-s^L)(C+X), i.e. X=(s^-L - 1)(M+C)=M s^-RESTART (s^-L - 1). By dynamic programming for positive costs a stationary choice per w is optimal, so the minimal time is the minimum over n and k_1+..+k_n=WORK of M s^-RESTART (sum_i s^-L_i - n) with L_i=k_i+D for i<n and L_n=k_n. Put e_i=k_i (i<n), e_n=k_n-D, so that L_i=e_i+D for all i and sum e_i=WORK-D. x -> s^-x is convex, so for fixed n the sum is minimal if the integers e_i differ by at most 1 (relaxing the lower bounds on e_i; the optimum found has e_i>=1, so it is feasible). As a function of n this minimum is n*h((WORK-D)/n), with h the convex piecewise linear interpolation of s^-(x+D)-1 at the integers; the perspective of a convex function is convex, so the first n at which it stops decreasing is the global minimum. Exact rational arithmetic.

Formula: time = min_n M s^-RESTART [ (n-r) s^-(q+D) + r s^-(q+D+1) - n ], WORK-D = q n + r, 0<=r<n, s = 1-1/MTBF, M = MTBF

Check: independent value iteration of the model file for (WORK,D,RESTART,MTBF) = (12,1,2,8) and (15,2,1,6): 27.2225542564 and 46.4467967980, equal

References:

- J.W. Young, A first order approximation to the optimum checkpoint interval, CACM 17 (1974) 530-531, https://doi.org/10.1145/361147.361115

## deadline-recursion

- `deadline`: `checkpointing.288-1-2-96-360`, `checkpointing.288-2-4-48-360`, `checkpointing.1008-1-2-96-1150`, `checkpointing.2016-1-2-96-2300`

Structure: at (w,u=0) with no restart pending the only randomness until the next saved checkpoint is whether a failure occurs (every counted tick fails with pf=1/MTBF independently, l.35-39), and [checkpoint] itself takes no time (l.36, no reward) but D counted ticks [writing] follow (l.37-38). So a strategy amounts to choosing in (w,0) how many ticks k to work before the next checkpoint; the segment succeeds iff L ticks in a row succeed, L=k+D, or L=k=WORK-w for the last segment (done as soon as w+u=WORK, l.49; checkpointing before finishing the last segment is just a shorter segment). A failure resets u and c and starts a restart, which needs RESTART successive failure-free ticks (l.39) and returns to (w,0). Let V(w,t) be the maximal probability to finish within t more ticks from (w,0), and R(w,t) the same directly after a failure. While no failure occurs the elapsed time is deterministic, so choosing k at (w,0) loses nothing compared with deciding tick by tick. Then V(w,t)=0 for t<WORK-w, V(WORK,t)=1, V(w,t)=max_{1<=k<=WORK-w} [ s^L V(w+k,t-L) + sum_{j=1..L} s^(j-1) pf R(w,t-j) ] and R(w,t)=s^RESTART V(w,t-RESTART)+sum_{j=1..RESTART} s^(j-1) pf R(w,t-j), with L=k+D for k<WORK-w and L=k for k=WORK-w. Every right-hand side uses larger w or smaller t, so this is an explicit finite recursion (F{time}<=TB counts exactly the work, writing and restart ticks, l.43-47; <= is inclusive). It is evaluated once in double precision; all terms are non-negative, so the relative rounding error is below about 1e-11.

Formula: deadline = V(0,TB)

Check: independent evaluation of the model file for (WORK,D,RESTART,MTBF,TB) = (12,1,2,8,20) and (15,2,1,6,25): 0.4041667036 and 0.1761138495, equal
