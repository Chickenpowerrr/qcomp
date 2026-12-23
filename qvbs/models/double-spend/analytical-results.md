# Analytical results of `double-spend`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## path-counting

- `success`: `double-spend.2-6-6-12-10`, `double-spend.6-20-20-120-38`, `double-spend.6-50-50-200-110`, `double-spend.12-100-100-1200-220`
- `duration`: `double-spend.2-6-6-12-10`, `double-spend.6-20-20-120-38`, `double-spend.6-50-50-200-110`, `double-spend.12-100-100-1200-220`

Model: h honest and a secret blocks, start (0,1) (l.43-44). Every [block] is the attacker's with probability q (a+1) or honest (h+1) (l.49). The race ends with success when h>=n and a>h (l.38), and with failure when h-a>=D, or a>=maxA and a<=h (l.40). If a=maxA is reached with h<maxA, then either h>=n (success at once) or h<n and only honest blocks follow (l.51), and as maxA>n success comes surely at h=n, with n+maxA-1 blocks in total. So the race is a monotone lattice path, a path from (0,1) to (h,a) has probability q^(a-1)(1-q)^h (deterministic steps not counted), and it ends after h+a-1 blocks ([finish] has no 'blocks' reward). Let N(h,a) be the number of paths that reach (h,a) without ending earlier: N(0,1)=1, N(h,a)=N(h-1,a)[(h-1,a) not final]+N(h,a-1)[(h,a-1) not final]. Summing over the final points gives polynomials in q, expanded with exact integer coefficients.

Formula: sum over the end points e=(h,a) of N(e) q^(a-1) (1-q)^y(e) c(e), y = number of random honest blocks, c = 1 on success ends / number of blocks / 5v+25a on failure ends

Check: independent value iteration of the model file for the instance 2-6-6-12-10 at q=0.35, equal

References:

- M. Rosenfeld, Analysis of hashrate-based double-spending, arXiv:1402.2009

## safe_payment-holds

- `safe_payment`: `double-spend.2-6-6-12-10`, `double-spend.6-50-50-200-110`, `double-spend.24-200-200-4000-600`, `double-spend.100-1000-1000-1000000-3500`

Model: h honest and a secret blocks, start (0,1) (l.43-44). Every [block] is the attacker's with probability q (a+1) or honest (h+1) (l.49). The race ends with success when h>=n and a>h (l.38), and with failure when h-a>=D, or a>=maxA and a<=h (l.40). If a=maxA is reached with h<maxA, then either h>=n (success at once) or h<n and only honest blocks follow (l.51), and as maxA>n success comes surely at h=n, with n+maxA-1 blocks in total. So the race is a monotone lattice path, a path from (0,1) to (h,a) has probability q^(a-1)(1-q)^h (deterministic steps not counted), and it ends after h+a-1 blocks ([finish] has no 'blocks' reward). Let N(h,a) be the number of paths that reach (h,a) without ending earlier: N(0,1)=1, N(h,a)=N(h-1,a)[(h-1,a) not final]+N(h,a-1)[(h,a-1) not final]. The expected loss is sum over the failure ends of N q^(a-1)(1-q)^h (5v+25a) (l.63-66; [finish] is taken in the final state, before a is reset by its update), and 'duration' is the same sum with h+a-1. To cover the whole region: f(q)=E_q[X] with X the loss (0 <= X <= 5v+25 maxA) resp. the number of blocks (0 <= X <= T, T=2 maxA+D). Differentiating the path probabilities, f'(q)=E_q[(X-c) Z] for any constant c, Z=(number of attacker blocks)/q-(number of random honest blocks)/(1-q); Z is a stopped martingale with E Z^2 = E[number of random blocks]/(q(1-q)) <= T/(q(1-q)). With c the middle of the range of X, |f'(q)| <= (range/2) sqrt(T/(q(1-q))) =: L on the region. The script evaluates f at q_0=lower end and q_{k+1}=q_k+0.999 margin(q_k)/L up to the upper end; the margin is positive at each point, so by the Lipschitz bound the inequality holds on the whole interval.

Formula: sum over the end points e=(h,a) of N(e) q^(a-1) (1-q)^y(e) c(e), y = number of random honest blocks, c = 1 on success ends / number of blocks / 5v+25a on failure ends

Check: independent value iteration of the model file for the instance 2-6-6-12-10 at q=0.35, equal

References:

- M. Rosenfeld, Analysis of hashrate-based double-spending, arXiv:1402.2009

## decided_quickly-holds

- `decided_quickly`: `double-spend.2-6-6-12-10`, `double-spend.6-50-50-200-110`, `double-spend.24-200-200-4000-600`, `double-spend.100-1000-1000-1000000-3500`

Model: h honest and a secret blocks, start (0,1) (l.43-44). Every [block] is the attacker's with probability q (a+1) or honest (h+1) (l.49). The race ends with success when h>=n and a>h (l.38), and with failure when h-a>=D, or a>=maxA and a<=h (l.40). If a=maxA is reached with h<maxA, then either h>=n (success at once) or h<n and only honest blocks follow (l.51), and as maxA>n success comes surely at h=n, with n+maxA-1 blocks in total. So the race is a monotone lattice path, a path from (0,1) to (h,a) has probability q^(a-1)(1-q)^h (deterministic steps not counted), and it ends after h+a-1 blocks ([finish] has no 'blocks' reward). Let N(h,a) be the number of paths that reach (h,a) without ending earlier: N(0,1)=1, N(h,a)=N(h-1,a)[(h-1,a) not final]+N(h,a-1)[(h,a-1) not final]. The expected loss is sum over the failure ends of N q^(a-1)(1-q)^h (5v+25a) (l.63-66; [finish] is taken in the final state, before a is reset by its update), and 'duration' is the same sum with h+a-1. To cover the whole region: f(q)=E_q[X] with X the loss (0 <= X <= 5v+25 maxA) resp. the number of blocks (0 <= X <= T, T=2 maxA+D). Differentiating the path probabilities, f'(q)=E_q[(X-c) Z] for any constant c, Z=(number of attacker blocks)/q-(number of random honest blocks)/(1-q); Z is a stopped martingale with E Z^2 = E[number of random blocks]/(q(1-q)) <= T/(q(1-q)). With c the middle of the range of X, |f'(q)| <= (range/2) sqrt(T/(q(1-q))) =: L on the region. The script evaluates f at q_0=lower end and q_{k+1}=q_k+0.999 margin(q_k)/L up to the upper end; the margin is positive at each point, so by the Lipschitz bound the inequality holds on the whole interval.

Formula: sum over the end points e=(h,a) of N(e) q^(a-1) (1-q)^y(e) c(e), y = number of random honest blocks, c = 1 on success ends / number of blocks / 5v+25a on failure ends

Check: independent value iteration of the model file for the instance 2-6-6-12-10 at q=0.35, equal

References:

- M. Rosenfeld, Analysis of hashrate-based double-spending, arXiv:1402.2009

## safe_payment-violated

- `safe_payment`: `double-spend.6-20-20-120-38`, `double-spend.12-100-100-1200-220`, `double-spend.24-500-500-15000-1300`

Model: h honest and a secret blocks, start (0,1) (l.43-44). Every [block] is the attacker's with probability q (a+1) or honest (h+1) (l.49). The race ends with success when h>=n and a>h (l.38), and with failure when h-a>=D, or a>=maxA and a<=h (l.40). If a=maxA is reached with h<maxA, then either h>=n (success at once) or h<n and only honest blocks follow (l.51), and as maxA>n success comes surely at h=n, with n+maxA-1 blocks in total. So the race is a monotone lattice path, a path from (0,1) to (h,a) has probability q^(a-1)(1-q)^h (deterministic steps not counted), and it ends after h+a-1 blocks ([finish] has no 'blocks' reward). Let N(h,a) be the number of paths that reach (h,a) without ending earlier: N(0,1)=1, N(h,a)=N(h-1,a)[(h-1,a) not final]+N(h,a-1)[(h,a-1) not final]. The expected loss is sum over the failure ends of N q^(a-1)(1-q)^h (5v+25a) (l.63-66; [finish] is taken in the final state, before a is reset by its update), and 'duration' is the same sum with h+a-1. At the parameter value given as witness, which lies in the region, the sum violates the bound by a margin far above the rounding error of a sum of positive terms in double precision, so the statement does not hold for all q of the region.

Formula: sum over the end points e=(h,a) of N(e) q^(a-1) (1-q)^y(e) c(e), y = number of random honest blocks, c = 1 on success ends / number of blocks / 5v+25a on failure ends

Check: independent value iteration of the model file for the instance 2-6-6-12-10 at q=0.35, equal

References:

- M. Rosenfeld, Analysis of hashrate-based double-spending, arXiv:1402.2009

## decided_quickly-violated

- `decided_quickly`: `double-spend.6-20-20-120-38`, `double-spend.12-100-100-1200-220`, `double-spend.24-500-500-15000-1300`

Model: h honest and a secret blocks, start (0,1) (l.43-44). Every [block] is the attacker's with probability q (a+1) or honest (h+1) (l.49). The race ends with success when h>=n and a>h (l.38), and with failure when h-a>=D, or a>=maxA and a<=h (l.40). If a=maxA is reached with h<maxA, then either h>=n (success at once) or h<n and only honest blocks follow (l.51), and as maxA>n success comes surely at h=n, with n+maxA-1 blocks in total. So the race is a monotone lattice path, a path from (0,1) to (h,a) has probability q^(a-1)(1-q)^h (deterministic steps not counted), and it ends after h+a-1 blocks ([finish] has no 'blocks' reward). Let N(h,a) be the number of paths that reach (h,a) without ending earlier: N(0,1)=1, N(h,a)=N(h-1,a)[(h-1,a) not final]+N(h,a-1)[(h,a-1) not final]. The expected loss is sum over the failure ends of N q^(a-1)(1-q)^h (5v+25a) (l.63-66; [finish] is taken in the final state, before a is reset by its update), and 'duration' is the same sum with h+a-1. At the parameter value given as witness, which lies in the region, the sum violates the bound by a margin far above the rounding error of a sum of positive terms in double precision, so the statement does not hold for all q of the region.

Formula: sum over the end points e=(h,a) of N(e) q^(a-1) (1-q)^y(e) c(e), y = number of random honest blocks, c = 1 on success ends / number of blocks / 5v+25a on failure ends

Check: independent value iteration of the model file for the instance 2-6-6-12-10 at q=0.35, equal

References:

- M. Rosenfeld, Analysis of hashrate-based double-spending, arXiv:1402.2009
