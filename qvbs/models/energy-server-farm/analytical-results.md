# Analytical results of `energy-server-farm`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## all-on

- `clear_before_full`: `energy-server-farm.1-100-98-1-false`, `energy-server-farm.5-60-52-0.2-false`, `energy-server-farm.10-100-96-1-true`, `energy-server-farm.20-200-170-0.2-false`, `energy-server-farm.50-500-484-1-true`, `energy-server-farm.100-1000-860-0.2-false`, `energy-server-farm.200-2000-1710-0.2-false`

Optimal is to start the setup of all N servers at the first decision (time 0, phase=1, all off) and never to switch off or interrupt. Proof by coupling: compare any strategy (jobs, on, setup) with this one (jobs*, on*, setup*=N-on*). Setups complete at rate GAMMA*setup; as long as on=on*, setup<=N-on=setup*, so 'on' can be coupled to stay at most on* (switching off only lowers it). Arrivals have the same rate N. Departures have rate 2 min(jobs,on), so whenever jobs=jobs* the starred system has at least the same departure rate, and jobs>=jobs* is preserved. Hence whenever the other strategy empties the system before it is full, so does this one. Under it the state is (jobs, on) and 'on' only grows; decisions take no time. Let h_k(j) be the probability to reach 0 before B jobs with k servers on. h_N is a birth-death chain, and h_k follows from h_{k+1} by a tridiagonal linear system in j, solved by elimination from j=1 upwards. The answer is h_0(START). For N=1 this is the gambler's ruin: from 98 jobs setup and arrival (rate 1 each) race, so 1/2 P98 + 1/4 P99 with P_j=(2^100-2^j)/(2^100-1). Exact fractions for N<=5; doubles otherwise (the elimination is arranged with 1-c_j instead of c_j, so that only positive numbers are added, multiplied and divided and the relative error stays tiny; agreement with the exact value for N=5 to 1e-12).

Formula: (N + 2 min(j,k) + (N-k) GAMMA) h_k(j) = N h_k(j+1) + 2 min(j,k) h_k(j-1) + (N-k) GAMMA h_{k+1}(j), h_k(0)=1, h_k(B)=0

Check: own value iteration of the model file with N=2, B=10, START=7, GAMMA=0.2: 0.172023349, equal
