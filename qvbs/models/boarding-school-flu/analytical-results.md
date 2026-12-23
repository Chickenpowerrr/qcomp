# Analytical results of `boarding-school-flu`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## final-size

- `attack`: `boarding-school-flu.20-7-5-14`, `boarding-school-flu.30-10-7-14`, `boarding-school-flu.45-15-11-14`, `boarding-school-flu.80-26-19-14`, `boarding-school-flu.150-49-35-14`, `boarding-school-flu.230-75-54-14`, `boarding-school-flu.763-249-180-14`
- `minor`: `boarding-school-flu.20-7-5-14`, `boarding-school-flu.30-10-7-14`, `boarding-school-flu.45-15-11-14`, `boarding-school-flu.80-26-19-14`, `boarding-school-flu.150-49-35-14`, `boarding-school-flu.230-75-54-14`, `boarding-school-flu.763-249-180-14`

The guards i<S0+1, b<S0+1, c<S0+1 never block: at most S0+1 boys are ever infected or infectious. Bed and convalescence have no influence on infections, and over (e+i=0) depends only on e and i. The number of infections does not depend on the timing: each infectious boy infects a given susceptible at rate beta/N during an exponential time with mean TI. Rather than the order in time, follow a=e+i: exposed boys always become infectious, so the final number of infections has the same law if they become infectious at once (final size of an epidemic does not depend on the latent period: the infectious periods and the infection pressure they exert are the same random variables). Without exposed stage, from (s,a) the next event is an infection with probability rho s/(rho s+1), rho=beta TI/N, otherwise a recovery. The walk goes to (s-1,a+1) or (s,a-1) and stops at a=0. The law of the final s is a finite sum of positive terms (exact fractions for N<=80, doubles for larger N, tested against the exact ones). attack = E[S0-s] (the reward counts the action infect, not the first boy); minor = P(S0-s<=5).

Formula: from (s,a): (s-1,a+1) with rho s/(rho s+1), (s,a-1) with 1/(rho s+1); start (S0,1)

Check: own value iteration of the model file, instance 20-7-5-14: equal

References:

- F. Ball, A unified approach to the distribution of total size and total area under the trajectory of infectives in epidemic models, Adv. Appl. Prob. 18 (1986) 289-310

## duration

- `duration`: `boarding-school-flu.20-7-5-14`, `boarding-school-flu.30-10-7-14`, `boarding-school-flu.45-15-11-14`, `boarding-school-flu.80-26-19-14`, `boarding-school-flu.150-49-35-14`, `boarding-school-flu.230-75-54-14`, `boarding-school-flu.763-249-180-14`

The guards i<S0+1, b<S0+1, c<S0+1 never block: at most S0+1 boys are ever infected or infectious. Bed and convalescence have no influence on infections, and over (e+i=0) depends only on e and i. The state (s,e,i) changes by infection (rate beta s i/N; the boy is exposed with probability 1-pnoE, else infectious), e->i (rate e/TE) and recovery of an infectious boy (rate i/TI). These steps never return to an earlier state, so the mean time to e+i=0 is a finite recursion with positive terms: first s, then e+i, then e in increasing order. Evaluated in doubles (no subtractions, relative error far below 1e-10).

Formula: D(s,e,i) = [1 + beta s i/N ((1-pnoE) D(s-1,e+1,i) + pnoE D(s-1,e,i+1)) + e/TE D(s,e-1,i+1) + i/TI D(s,e,i-1)] / (beta s i/N + e/TE + i/TI), D(s,0,0)=0

Check: own value iteration of the model file, instance 20-7-5-14: equal
