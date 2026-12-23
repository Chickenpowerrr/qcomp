# Changes to existing models in the Practitioner's Guide artifact

Comparison of `benchmarks/` (QVBS 1.0) with the copy in the artifact's `reproduce.zip` (https://doi.org/10.5281/zenodo.14500423),
ignoring line endings and the `results/` folders. **None of these changes have been applied to QVBS 2.**

**Conclusion: there is nothing to apply.** The artifact contains an *older* copy of the existing models, not fixes:
- `ftwc`, `polling-system`, `reentrant-queues`, `pacman` and `brp-pta` are at a lower version in the artifact (2018) than in QVBS 1.0 (2020–2022).
- The `index.json` differences in `cluster`, `leader_sync`, `oscillators`, `consensus`, `firewire`, `firewire_abst` and `wlan` are things QVBS 1.0 already corrected: Boolean results as strings instead of JSON booleans (fixed in QVBS 1.0 on 2022-08-31), swapped interval bounds in `cluster`, and the `firewire_abst` property comment (fixed 2022-08-31).
- `zeroconf`/`zeroconf_dl` refer to result files with the old capitalisation (`True` instead of `true`), which QVBS 1.0 renamed.
- The only new files are `converted_*.jani`: PTAs and MAs converted to MDPs for the paper's experiments. They could be added later as derived files if wanted.

## ctmc/cluster

- `index.json`: `/files[0]/open-parameter-values[5]/results[0]`

## dtmc/leader_sync

- `index.json`: `/files[0]/open-parameter-values[0]/results[0]`; `/files[1]/open-parameter-values[0]/results[0]`; `/files[2]/open-parameter-values[0]/results[0]`; `/files[3]/open-parameter-values[0]/results[0]`; `/files[4]/open-parameter-values[0]/results[0]`; `/files[5]/open-parameter-values[0]/results[0]`; `/files[6]/open-parameter-values[0]/results[0]`; `/files[7]/open-parameter-values[0]/results[0]`; … (9 differences)

## dtmc/oscillators

- `index.json`: `/files[0]/open-parameter-values[0]/results[0]`; `/files[0]/open-parameter-values[0]/results[1]`

## ma/ftwc

- `ftwc.jani`: `/properties (5 → 6 entries)`
- `index.json`: `/date: "2022-09-01" → "2018-10-24"`; `/version: 4 → 3`; `/version-history (4 → 3 entries)`

## ma/polling-system

- `index.json`: `/date: "2022-09-01" → "2018-10-24"`; `/version: 4 → 3`; `/version-history (4 → 3 entries)`
- `polling-system.jani`: `/properties (5 → 6 entries)`

## ma/reentrant-queues

- `index.json`: `/date: "2022-09-01" → "2018-10-24"`; `/version: 4 → 3`; `/version-history (4 → 3 entries)`
- `reentrant-queues.jani`: `/properties (5 → 6 entries)`

## mdp/consensus

- `index.json`: `/files[0]/open-parameter-values[0]/results[0]`; `/files[0]/open-parameter-values[1]/results[0]`; `/files[0]/open-parameter-values[2]/results[0]`; `/files[0]/open-parameter-values[3]/results[0]`; `/files[1]/open-parameter-values[0]/results[0]`; `/files[1]/open-parameter-values[1]/results[0]`

## mdp/firewire

- `index.json`: `/files[0]/open-parameter-values[0]/results[0]`

## mdp/firewire_abst

- `firewire_abst.props`: 2 changed lines
  ```diff
  -// Minimum expected rounds to elect a leader
  +// Maximum expected rounds to elect a leader
  ```
- `index.json`: `/files[0]/open-parameter-values[0]/results[0]`; `/files[0]/open-parameter-values[1]/results[0]`; `/properties[1]/description: "The minimum expected rounds to elect a leader." → "The maximum expected rounds to elect a leader."`

## mdp/pacman

- `index.json`: `/date: "2020-10-26" → "2018-10-26"`; `/version: 2 → 1`; `/version-history (2 → 1 entries)`
- `pacman.jani`: `/automata[1]/edges[105]/destinations[0]`; `/automata[2]/edges[105]/destinations[0]`
- `pacman.nm`: 4 changed lines
  ```diff
  -  [g0] (xG0=3 & yG0=4 & dG0=2 & yG0<yP & xG0=xP ) -> 0.28: (yG0'=yG0+1) & (dG0'=1) + 0.43: (xG0'=xG0-1) & (dG0'=2) + 0.29: (yG0'=yG0-1) & (dG0'=3);  // ghost i
  +  [g0] (xG0=3 & yG0=4 & dG0=2 & yG0<yP & xG0=xP ) -> 0.27999999999999997: (yG0'=yG0+1) & (dG0'=1) + 0.43: (xG0'=xG0-1) & (dG0'=2) + 0.29: (yG0'=yG0-1) & (dG0'=
  -  [g1] (xG1=3 & yG1=4 & dG1=2 & yG1<yP & xG1=xP ) -> 0.28: (yG1'=yG1+1) & (dG1'=1) + 0.43: (xG1'=xG1-1) & (dG1'=2) + 0.29: (yG1'=yG1-1) & (dG1'=3);  // ghost i
  +  [g1] (xG1=3 & yG1=4 & dG1=2 & yG1<yP & xG1=xP ) -> 0.27999999999999997: (yG1'=yG1+1) & (dG1'=1) + 0.43: (xG1'=xG1-1) & (dG1'=2) + 0.29: (yG1'=yG1-1) & (dG1'=
  ```

## mdp/wlan

- `index.json`: `/files[0]/open-parameter-values[0]/results[4]`; `/files[1]/open-parameter-values[0]/results[4]`; `/files[2]/open-parameter-values[0]/results[4]`; `/files[3]/open-parameter-values[0]/results[4]`; `/files[4]/open-parameter-values[0]/results[4]`; `/files[5]/open-parameter-values[0]/results[4]`; `/files[6]/open-parameter-values[0]/results[4]`

## mdp/zeroconf

- `index.json`: `/results[0]: "results/Storm.20-2-true.2018-10-12.json" → "results/Storm.20-2-True.2018-10-12.json"`; `/results[1]: "results/Storm.20-4-true.2018-10-12.json" → "results/Storm.20-4-True.2018-10-12.json"`; `/results[2]: "results/Storm.20-6-true.2018-10-12.json" → "results/Storm.20-6-True.2018-10-12.json"`; `/results[3]: "results/Storm.20-8-true.2018-10-12.json" → "results/Storm.20-8-True.2018-10-12.json"`; `/results[4]: "results/Storm.1000-2-true.2018-10-12.json" → "results/Storm.1000-2-True.2018-10-12.json"`; `/results[5]: "results/Storm.1000-4-true.2018-10-12.json" → "results/Storm.1000-4-True.2018-10-12.json"`; `/results[6]: "results/Storm.1000-6-true.2018-10-12.json" → "results/Storm.1000-6-True.2018-10-12.json"`; `/results[7]: "results/Storm.1000-8-true.2018-10-12.json" → "results/Storm.1000-8-True.2018-10-12.json"`

## mdp/zeroconf_dl

- `index.json`: `/results[0]: "results/Storm.1000-1-true-10.2018-10-12.json" → "results/Storm.1000-1-True-10.2018-10-12.json"`; `/results[1]: "results/Storm.1000-1-true-20.2018-10-12.json" → "results/Storm.1000-1-True-20.2018-10-12.json"`; `/results[2]: "results/Storm.1000-1-true-30.2018-10-12.json" → "results/Storm.1000-1-True-30.2018-10-12.json"`; `/results[3]: "results/Storm.1000-1-true-40.2018-10-12.json" → "results/Storm.1000-1-True-40.2018-10-12.json"`; `/results[4]: "results/Storm.1000-1-true-50.2018-10-12.json" → "results/Storm.1000-1-True-50.2018-10-12.json"`

## pta/brp-pta

- `brp-pta.jani`: `/properties (14 → 20 entries)`
- `index.json`: `/date: "2022-08-31" → "2018-06-04"`; `/files[0]/open-parameter-values[0]/results (14 → 20 entries)`; `/files[0]/open-parameter-values[1]/results (10 → 16 entries)`; `/version: 2 → 1`; `/version-history (2 → 1 entries)`

## pta/csma-pta

- `csma-pta.jani`: `/automata[2]/edges[11]/guard/exp`; `/automata[2]/edges[14]/guard/exp`; `/automata[2]/edges[18]/guard/exp`; `/automata[2]/locations[0]/time-progress/exp`; `/automata[3]/edges[11]/guard/exp`; `/automata[3]/edges[14]/guard/exp`; `/automata[3]/edges[18]/guard/exp`; `/automata[3]/locations[0]/time-progress/exp`; … (12 differences)
- `index.json`: `/date: "2021-02-17" → "2018-10-11"`; `/files[0]/conversion/version: "1.6.4 (dev)" → "1.2.4 (dev)"`; `/version: 2 → 1`; `/version-history (2 → 1 entries)`

## pta/csma_abst-pta

- `csma_abst-pta.jani`: `/automata[1]/edges[5]/guard/exp`; `/automata[1]/edges[10]/guard/exp`; `/automata[1]/locations[0]/time-progress/exp`; `/automata[2]/edges[5]/guard/exp`; `/automata[2]/edges[10]/guard/exp`; `/automata[2]/locations[0]/time-progress/exp`
- `index.json`: `/date: "2021-02-17" → "2018-10-11"`; `/files[0]/conversion/version: "1.6.4 (dev)" → "1.2.4 (dev)"`; `/version: 2 → 1`; `/version-history (2 → 1 entries)`

## pta/wlan-large

- `index.json`: `/date: "2022-09-01" → "2018-07-31"`; `/version: 2 → 1`; `/version-history (2 → 1 entries)`
- `wlan-large.jani`: `/properties (9 → 10 entries)`

## Files only in the artifact

Mostly `converted_*.jani` files (PTAs/MAs converted to MDPs for the paper's experiments).

- `ma/polling-system/converted_polling-system.JOB_TYPES=3,C=3,TIME_BOUND=5.jani`
- `ma/reentrant-queues/converted_reentrant-queues.JOB_TYPES=3,C_LEFT=3,C_RIGHT=3,TIME_BOUND=5.jani`
- `pta/brp-pta/converted_brp-pta.N=16,MAX=2,TD=1,TIME_BOUND=64.jani`
- `pta/brp-pta/converted_brp-pta.N=64,MAX=12,TD=32,TIME_BOUND=256.jani`
- `pta/firewire-pta/converted_firewire-pta.delay=30,T=2500.jani`
- `pta/firewire-pta/converted_firewire-pta.delay=30,T=5000.jani`
- `pta/firewire-pta/converted_firewire-pta.delay=30,T=7500.jani`
- `pta/firewire-pta/converted_firewire-pta.delay=360,T=2500.jani`
- `pta/firewire-pta/converted_firewire-pta.delay=360,T=5000.jani`
- `pta/firewire-pta/converted_firewire-pta.delay=360,T=7500.jani`
- `pta/firewire-pta/converted_firewire-pta.jani`
- `pta/firewire_abst-pta/converted_firewire_abst-pta.delay=30,T=10000.jani`
- `pta/firewire_abst-pta/converted_firewire_abst-pta.delay=30,T=15000.jani`
- `pta/firewire_abst-pta/converted_firewire_abst-pta.delay=30,T=50.jani`
- `pta/firewire_abst-pta/converted_firewire_abst-pta.delay=30,T=500.jani`
- `pta/firewire_abst-pta/converted_firewire_abst-pta.delay=30,T=5000.jani`
- `pta/firewire_abst-pta/converted_firewire_abst-pta.delay=360,T=10000.jani`
- `pta/firewire_abst-pta/converted_firewire_abst-pta.delay=360,T=15000.jani`
- `pta/firewire_abst-pta/converted_firewire_abst-pta.delay=360,T=50.jani`
- `pta/firewire_abst-pta/converted_firewire_abst-pta.delay=360,T=500.jani`
- `pta/firewire_abst-pta/converted_firewire_abst-pta.delay=360,T=5000.jani`
- `pta/wlan-large/converted_wlan-large.K=2.jani`
- `pta/wlan-large/converted_wlan-large.jani`
- `pta/zeroconf-pta/converted_zeroconf-pta.T=100.jani`
- `pta/zeroconf-pta/converted_zeroconf-pta.T=150.jani`
- `pta/zeroconf-pta/converted_zeroconf-pta.T=200.jani`
- `pta/zeroconf-pta/converted_zeroconf-pta.jani`
