# Analytical results of `invasive-monitoring`

Derived from the model file by Claude Opus 5.6 on 2026-12-23, and confirmed by a second, independent derivation. Line numbers (l.) refer to the PRISM files.

## treat-always

- `mindamage`: `invasive-monitoring.1-5-4`, `invasive-monitoring.1-20-0`, `invasive-monitoring.1-20-4`
- `maxclean`: `invasive-monitoring.1-5-4`, `invasive-monitoring.1-20-0`, `invasive-monitoring.1-20-4`

K=1. Monitoring only changes the impression, not the level. The next level under treatment, rows (0.9,0.1,0), (0.8,0.2,0), (0.6,0.4,0), is stochastically increasing in the level and row by row stochastically smaller than without treatment, rows (0.8,0.2,0), (0,0.8,0.2), (0,0,1). By coupling, treating every year gives at every time the smallest level, whatever is observed; the damage reward (10 per level at the time of the decision, the same for all actions) and the event 'level 0 when the programme ends' only depend on the level monotonically, and costs do not count for these properties. The programme ends right after each decision with probability 0.05, with allfree evaluated before the level changes, or at t=T. So with b_t the level distribution (b_0=(0.4,0.2,0.4)) the sums below are finite and exact.

Formula: mindamage = sum_{t<T} 0.95^t 10 E[level_t]; maxclean = sum_{t<T} 0.95^t 0.05 b_t(0) + 0.95^T b_T(0)

Check: own value iteration of the file with visible states, 1-5-4: 15.2688462525 and 0.8576701358, equal
