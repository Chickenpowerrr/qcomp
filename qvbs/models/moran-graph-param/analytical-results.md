# Analytical results of `moran-graph-param`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## complete

- `fixation`: `moran-graph-param.complete-4`
- `steps`: `moran-graph-param.complete-4`

Model: [place] puts one mutant at a uniformly random vertex, then each [step] chooses vertex i with probability w_i/fit (w=r for a mutant, 1 for a resident, fit=r m+N-m) and copies its type to a uniformly random neighbour j; only [step] is rewarded and it is disabled at m=0 and m=N. On the complete graph (no self-replacement, N-1 neighbours each) only the number m of mutants matters: up(m)=(r m/fit)(N-m)/(N-1), down(m)=((N-m)/fit) m/(N-1). So m is a birth-death chain with down/up=1/r in every state. Hence h_{m+1}-h_m=(1/r)(h_m-h_{m-1}) for the hitting probability of N, which gives fixation=1/sum_{k=0}^{N-1} r^-k = r^(N-1)/(1+r+..+r^(N-1)). For the expected number of steps E_m, up(m)(E_{m+1}-E_m)-down(m)(E_m-E_{m-1})=-1 with E_0=E_N=0 gives E_1 = fixation * sum_{k=1}^{N-1} sum_{l=1}^{k} r^-(k-l)/up(l). Carried out with rational functions in r.

Formula: fixation = r^(N-1)/(1+r+...+r^(N-1)); steps = fixation * sum_{k=1}^{N-1} sum_{l=1}^{k} r^(l-k)/up(l)

Check: independent value iteration of the model files at r=1.4 (all instances listed here), equal

References:

- E. Lieberman, C. Hauert, M.A. Nowak, Evolutionary dynamics on graphs, Nature 433 (2005) 312-316, https://doi.org/10.1038/nature03204

## star

- `fixation`: `moran-graph-param.star-5`, `moran-graph-param.star-6`, `moran-graph-param.star-8`
- `steps`: `moran-graph-param.star-5`, `moran-graph-param.star-6`, `moran-graph-param.star-8`

Model: [place] puts one mutant at a uniformly random vertex, then each [step] chooses vertex i with probability w_i/fit (w=r for a mutant, 1 for a resident, fit=r m+N-m) and copies its type to a uniformly random neighbour j; only [step] is rewarded and it is disabled at m=0 and m=N. On the star with n=N-1 leaves the leaves are exchangeable, so the state is (type of the centre, number k of mutant leaves). Centre resident, k>=1: the centre reproduces with probability 1/fit and hits a mutant leaf with k/n; a mutant leaf reproduces with probability r k/fit and always replaces the centre; resident leaves change nothing. So the next change is to (resident,k-1) with probability (k/n)/(k/n+r k)=1/(1+n r), otherwise to (mutant,k), after fit/(k(1/n+r)) steps on average (fit with m=k). Centre mutant, k<=n-1: the centre hits a resident leaf with probability (r/fit)(n-k)/n, a resident leaf replaces the centre with probability (n-k)/fit; so the next change is to (mutant,k+1) with probability r/(r+n), otherwise to (resident,k), after fit/((n-k)(r/n+1)) steps on average (fit with m=k+1). Absorbing: (resident,0) and (mutant,n). This gives a two-line chain whose equations are solved by a forward recursion in k with the one unknown B_0, fixed by the value at (mutant,n). The start is (mutant,0) with probability 1/N and (resident,1) with probability n/N. Carried out with rational functions in r (all denominators are positive for r>0).

Formula: A_k = a_k + A_{k-1}/(1+nr) + (nr/(1+nr)) B_k, B_k = b_k + (r/(r+n)) B_{k+1} + (n/(r+n)) A_k; result = B_0/N + (n/N) A_1, with a_k=b_k=0, A_0=0, B_n=1 for fixation and a_k, b_k the holding times, A_0=B_n=0 for steps

Check: independent value iteration of the model files at r=1.4 (all instances listed here), equal

References:

- E. Lieberman, C. Hauert, M.A. Nowak, Evolutionary dynamics on graphs, Nature 433 (2005) 312-316, https://doi.org/10.1038/nature03204
- M. Broom, J. Rychtar, An analysis of the fixation probability of a mutant on special classes of non-directed graphs, Proc. R. Soc. A 464 (2008) 2609-2627, https://doi.org/10.1098/rspa.2008.0058

## cycle

- `fixation`: `moran-graph-param.cycle-8`
- `steps`: `moran-graph-param.cycle-8`

Model: [place] puts one mutant at a uniformly random vertex, then each [step] chooses vertex i with probability w_i/fit (w=r for a mutant, 1 for a resident, fit=r m+N-m) and copies its type to a uniformly random neighbour j; only [step] is rewarded and it is disabled at m=0 and m=N. On the cycle the mutants always form one block (induction: only a border vertex can change type). For 1<=m<=N-1 the border gives up(m)=r/fit and down(m)=1/fit: for m>=2 the two end mutants each hit their one resident neighbour with probability 1/2, for m=1 the single mutant always does, and symmetrically for the residents. So m is a birth-death chain with down/up=1/r in every state. Hence h_{m+1}-h_m=(1/r)(h_m-h_{m-1}) for the hitting probability of N, which gives fixation=1/sum_{k=0}^{N-1} r^-k = r^(N-1)/(1+r+..+r^(N-1)). For the expected number of steps E_m, up(m)(E_{m+1}-E_m)-down(m)(E_m-E_{m-1})=-1 with E_0=E_N=0 gives E_1 = fixation * sum_{k=1}^{N-1} sum_{l=1}^{k} r^-(k-l)/up(l). Carried out with rational functions in r.

Formula: fixation = r^(N-1)/(1+r+...+r^(N-1)); steps = fixation * sum_{k=1}^{N-1} sum_{l=1}^{k} r^(l-k)/up(l)

Check: independent value iteration of the model files at r=1.4 (all instances listed here), equal

References:

- E. Lieberman, C. Hauert, M.A. Nowak, Evolutionary dynamics on graphs, Nature 433 (2005) 312-316, https://doi.org/10.1038/nature03204
