# Analytical results of `quantum-repeater-waiting`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## links-fixed

- `links_used`: `quantum-repeater-waiting.fixed-3-12`, `quantum-repeater-waiting.fixed-4-8`, `quantum-repeater-waiting.fixed-8-19`, `quantum-repeater-waiting.fixed-12-36`, `quantum-repeater-waiting.fixed-16-120`

Model: a time step starts in a state with k=1, f=0, no swap possible (reward 1 of 'time' there, l.67-69 of the N=3 file); the attempts of segments 1..N follow in order (each empty segment succeeds with probability p independently), then swaps [swap] and losses [lose] happen without 'time' reward. 'links' adds p for every attempt, i.e. in expectation 1 for every segment that gets entangled. Fixed scheme: a part of k segments consists of parts of ceil(k/2) and floor(k/2) segments and is swapped as soon as both are complete (can<i>); a failed swap empties exactly this part (lost<k>), which starts afresh in the next step. Other parts are not affected, so the two halves of a part evolve independently and T_k = sum of a geometric number (success probability a) of independent copies of max(T_ceil, T_floor), T_1 geometric(p). Let L_k be the expected number of segments that are entangled until a part of k is complete. Each round needs both halves to be completed once, and the number of rounds is geometric with mean 1/a (Wald), so L_1=1 and L_k=(L_ceil(k/2)+L_floor(k/2))/a, independent of p.

Formula: links_used = L_N, L_1 = 1, L_k = (L_ceil(k/2) + L_floor(k/2))/a

Check: independent value iteration of the model files fixed-3, fixed-4, dynamic-3 at p=0.5, a=0.3 (time and links), equal

References:

- E. Shchukin, F. Schmidt, P. van Loock, Waiting time in quantum repeaters with probabilistic entanglement swapping, https://doi.org/10.1103/PhysRevA.100.032322

## chain-fixed-3

- `waiting_time`: `quantum-repeater-waiting.fixed-3-12`

Model: a time step starts in a state with k=1, f=0, no swap possible (reward 1 of 'time' there, l.67-69 of the N=3 file); the attempts of segments 1..N follow in order (each empty segment succeeds with probability p independently), then swaps [swap] and losses [lose] happen without 'time' reward. 'links' adds p for every attempt, i.e. in expectation 1 for every segment that gets entangled. Fixed scheme: a part of k segments consists of parts of ceil(k/2) and floor(k/2) segments and is swapped as soon as both are complete (can<i>); a failed swap empties exactly this part (lost<k>), which starts afresh in the next step. Other parts are not affected, so the two halves of a part evolve independently and T_k = sum of a geometric number (success probability a) of independent copies of max(T_ceil, T_floor), T_1 geometric(p). For N=3 the state at the start of a step is (progress of the pair 1-2: 0, 1 or D=joined; segment 3: 0 or 1). A pair goes 0->1 with 2p(1-p), 0->D with p^2 a, 0->0 otherwise; 1->D with p a, 1->0 with p(1-a), 1->1 with 1-p; D stays. When (D,1) is reached the last swap completes with a and otherwise gives (0,0). The 5 linear first-step equations E(x)=1+sum P(x,y)E(y) are solved by Cramer's rule with polynomials in p and a; common factors are divided out.

Formula: E(0,0) of the 5-state chain (0|1|D) x (0|1) without (D,1)

Check: independent value iteration of the model files fixed-3, fixed-4, dynamic-3 at p=0.5, a=0.3 (time and links), equal

References:

- E. Shchukin, F. Schmidt, P. van Loock, Waiting time in quantum repeaters with probabilistic entanglement swapping, https://doi.org/10.1103/PhysRevA.100.032322

## fixed-monotone

- `fast_enough`: `quantum-repeater-waiting.fixed-3-12`, `quantum-repeater-waiting.fixed-4-8`, `quantum-repeater-waiting.fixed-8-19`, `quantum-repeater-waiting.fixed-12-36`, `quantum-repeater-waiting.fixed-16-120`
- `always_fast`: `quantum-repeater-waiting.fixed-3-12`, `quantum-repeater-waiting.fixed-4-8`, `quantum-repeater-waiting.fixed-8-19`, `quantum-repeater-waiting.fixed-12-36`, `quantum-repeater-waiting.fixed-16-120`

Model: a time step starts in a state with k=1, f=0, no swap possible (reward 1 of 'time' there, l.67-69 of the N=3 file); the attempts of segments 1..N follow in order (each empty segment succeeds with probability p independently), then swaps [swap] and losses [lose] happen without 'time' reward. 'links' adds p for every attempt, i.e. in expectation 1 for every segment that gets entangled. Fixed scheme: a part of k segments consists of parts of ceil(k/2) and floor(k/2) segments and is swapped as soon as both are complete (can<i>); a failed swap empties exactly this part (lost<k>), which starts afresh in the next step. Other parts are not affected, so the two halves of a part evolve independently and T_k = sum of a geometric number (success probability a) of independent copies of max(T_ceil, T_floor), T_1 geometric(p). By induction T_k is stochastically decreasing in p and a (T_1 is; the maximum of independent variables is monotone, and a geometric sum with larger success probability has fewer terms). So over [0.1,0.5]^2 the waiting time is smallest at (0.5,0.5) and over [0.6,0.9]^2 it is largest at (0.6,0.6): fast_enough holds iff E T_N(0.5,0.5)<=B and always_fast iff E T_N(0.6,0.6)<=B. The value is computed from the distributions: F_max(n)=F_ceil(n)F_floor(n), P(T_k=n)=a P(max=n)+(1-a) sum_j P(max=j)P(T_k=n-j), E T_N = (1/a) sum_n P(max>n), summed up to a horizon H; since a fresh start is the worst state, P(T_k>H+j)<=P(T_k>H)P(T_k>j), so the neglected tail is at most (1/a)[P(T_ceil>H)E T_ceil + P(T_floor>H)E T_floor]. Both bounds lie on the same side of B with a margin of more than 1e-6.

Formula: E T_N = (1/a) sum_{n>=0} [1 - F_ceil(n) F_floor(n)] at (0.5,0.5) resp. (0.6,0.6)

Check: agrees with the closed forms for N=3 and N=4

References:

- E. Shchukin, F. Schmidt, P. van Loock, Waiting time in quantum repeaters with probabilistic entanglement swapping, https://doi.org/10.1103/PhysRevA.100.032322

## chain-dynamic-3

- `waiting_time`: `quantum-repeater-waiting.dynamic-3-8`
- `links_used`: `quantum-repeater-waiting.dynamic-3-8`

Model: a time step starts in a state with k=1, f=0, no swap possible (reward 1 of 'time' there, l.67-69 of the N=3 file); the attempts of segments 1..N follow in order (each empty segment succeeds with probability p independently), then swaps [swap] and losses [lose] happen without 'time' reward. 'links' adds p for every attempt, i.e. in expectation 1 for every segment that gets entangled. Dynamic scheme, N=3. States at the start of a step: Z nothing entangled, E one end segment, M the middle segment, O both end segments, J two neighbours joined and the third empty (segments 1 and 3 play the same role; see below). If only two neighbours are ready they are swapped: a -> J, 1-a -> Z. If all three are ready, swap 1-2 comes first (try2 needs !can1): with 1-a segments 1,2 are lost and segment 3 stays (state E); with a the second swap follows: a completes, 1-a loses all (lost1 = f=1 | (f=2 & s1)). From J, when the third segment arrives, the swap completes with a and otherwise all is lost (lost3 = (f=1 & s2) | f=2). One end ready behaves the same for segment 1 and segment 3: the outcomes of the next step lead to the same states with the same probabilities. With 1-a after three ready segments the state is E in both cases. The 5 linear first-step equations (reward 1 per step, or p times the number of empty segments for 'links_used') are solved by Cramer's rule with polynomials in p and a; common factors are divided out.

Formula: E(Z) of the chain on {Z,E,M,O,J}

Check: independent value iteration of the model files fixed-3, fixed-4, dynamic-3 at p=0.5, a=0.3 (time and links), equal

References:

- E. Shchukin, F. Schmidt, P. van Loock, Waiting time in quantum repeaters with probabilistic entanglement swapping, https://doi.org/10.1103/PhysRevA.100.032322

## bernstein-dynamic-3

- `fast_enough`: `quantum-repeater-waiting.dynamic-3-8`
- `always_fast`: `quantum-repeater-waiting.dynamic-3-8`

Model: a time step starts in a state with k=1, f=0, no swap possible (reward 1 of 'time' there, l.67-69 of the N=3 file); the attempts of segments 1..N follow in order (each empty segment succeeds with probability p independently), then swaps [swap] and losses [lose] happen without 'time' reward. 'links' adds p for every attempt, i.e. in expectation 1 for every segment that gets entangled. Dynamic scheme, N=3. States at the start of a step: Z nothing entangled, E one end segment, M the middle segment, O both end segments, J two neighbours joined and the third empty (segments 1 and 3 play the same role; see below). If only two neighbours are ready they are swapped: a -> J, 1-a -> Z. If all three are ready, swap 1-2 comes first (try2 needs !can1): with 1-a segments 1,2 are lost and segment 3 stays (state E); with a the second swap follows: a completes, 1-a loses all (lost1 = f=1 | (f=2 & s1)). From J, when the third segment arrives, the swap completes with a and otherwise all is lost (lost3 = (f=1 & s2) | f=2). One end ready behaves the same for segment 1 and segment 3: the outcomes of the next step lead to the same states with the same probabilities. With 1-a after three ready segments the state is E in both cases. With the function num/den of 'chain-dynamic-3', E(Z)<=B is equivalent to B den - num >= 0 where den > 0. always_fast: B den - num and den are rewritten exactly in the Bernstein basis of the square [0.6,0.9]^2; all Bernstein coefficients are positive, so both are positive on the whole square and the bound always holds. fast_enough: num - B den and den are treated in the same way on each cell of the 4x4 subdivision of [0.1,0.5]^2; all coefficients are positive, so E(Z)>B in the whole region and no feasible point exists (the value at p=a=1/2 is 10.29).

Formula: B den - num > 0, den > 0 on [0.6,0.9]^2; num - B den > 0, den > 0 on [0.1,0.5]^2

Check: independent value iteration of the model files fixed-3, fixed-4, dynamic-3 at p=0.5, a=0.3 (time and links), equal

References:

- E. Shchukin, F. Schmidt, P. van Loock, Waiting time in quantum repeaters with probabilistic entanglement swapping, https://doi.org/10.1103/PhysRevA.100.032322

## chain-fixed-4

- `waiting_time`: `quantum-repeater-waiting.fixed-4-8`

Model: a time step starts in a state with k=1, f=0, no swap possible (reward 1 of 'time' there, l.67-69 of the N=3 file); the attempts of segments 1..N follow in order (each empty segment succeeds with probability p independently), then swaps [swap] and losses [lose] happen without 'time' reward. 'links' adds p for every attempt, i.e. in expectation 1 for every segment that gets entangled. Fixed scheme: a part of k segments consists of parts of ceil(k/2) and floor(k/2) segments and is swapped as soon as both are complete (can<i>); a failed swap empties exactly this part (lost<k>), which starts afresh in the next step. Other parts are not affected, so the two halves of a part evolve independently and T_k = sum of a geometric number (success probability a) of independent copies of max(T_ceil, T_floor), T_1 geometric(p). For N=4 the state at the start of a step is the unordered pair of progresses (0, 1 or D) of the two halves, each of which moves independently as follows: 0->1 with 2p(1-p), 0->D with p^2 a, 0->0 otherwise; 1->D with p a, 1->0 with p(1-a), 1->1 with 1-p; D stays. When (D,D) is reached the last swap completes with a and otherwise gives (0,0). The 5 linear first-step equations are solved by Cramer's rule with polynomials in p and a; common factors are divided out.

Formula: E(0,0) of the 5-state chain of unordered pairs from {0,1,D} without (D,D)

Check: independent value iteration of the model files fixed-3, fixed-4, dynamic-3 at p=0.5, a=0.3 (time and links), equal

References:

- E. Shchukin, F. Schmidt, P. van Loock, Waiting time in quantum repeaters with probabilistic entanglement swapping, https://doi.org/10.1103/PhysRevA.100.032322
