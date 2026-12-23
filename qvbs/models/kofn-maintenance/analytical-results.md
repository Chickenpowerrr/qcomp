# Analytical results of `kofn-maintenance`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## component-4

- `works`: `kofn-maintenance.4-1-0`

Instance N=4, K=1, B=0 (no limit on repairs; costs do not matter). Component 4 has q4=1: under 'repair' its rows are (1-d4,d4,0) from every state, so it never fails if it is repaired in every step (at the start it has no or major damage, never failure). So at least one component works at the end, and the mission ends with probability 1 (0.2 per step).

Formula: works = 1

Check: value iteration of the model file: 0.9999999999997

## always-repair

- `allwork`: `kofn-maintenance.4-1-0`

Instance N=4, K=1, B=0: repairs are not limited and the property ignores costs. In every step each component gets one action, and its transition does not depend on the other components. Inspect has the same transition as nothing. Order the damage 0<1<2 (2=failed). The rows of 'repair' are (1-d,d,0), (q(1-d), qd+(1-q)(1-f), (1-q)f), (q(1-d), qd, 1-q): stochastically increasing in the state, and row by row stochastically at most those of 'nothing' ((1-d,d,0), (0,1-f,f), (0,0,1)). So by coupling, whatever another strategy does and observes, always repairing every component gives in every step a damage of each component that is at most as large; 'all work' at the end is decreasing in the damage. Under this strategy the components are independent 3-state chains started in (0.6, 0.4, 0), and the mission ends after n>=1 steps with probability 0.2*0.8^(n-1), independently (action read of the last component). The series is summed in doubles until the remainder vanishes (positive terms, relative error about 1e-14).

Formula: allwork = sum_n 0.2*0.8^(n-1) prod_i (1-P_i^n(failed))

Check: value iteration of the model file with all states visible (an upper bound that is attained by the blind strategy): 0.9901266897664, equal
