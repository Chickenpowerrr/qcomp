# Known issues

Open problems of the models, the data and the tools we use. This file is maintained by hand: add an entry when a check or a user finds a problem, and remove it when it is solved (Git keeps the history; until 2026-12-27 solved ones were kept here, see commit `6285e940`). Fixing a model file means a new model version with a `version-history` entry. Decisions and their reasons are in [`design-decisions.md`](design-decisions.md).

An entry marked **QVBS 1.0** was carried over unchanged from `benchmarks/`; one marked **Import** comes from a source imported for QVBS 2.

The raw output of the checks is in `reports/`, e.g. `characteristics-report.md`, `references-report.md` and `bounds-check-report.md`.

## Model errors

### `boxworld` and `zenotravel`: rounded probabilities (QVBS 1.0)

Both were converted from PPDDL with ppddl2jani in 2018, which wrote fractions as rounded decimals. Storm accepts them within its default tolerance, but strict checks (`storm --explchecks`) reject the edges that do not sum to 1.

- `boxworld`: 1/15 is written as 0.0666667 and 13/15 as 0.866667 (`10-5`: 0.8666666), so edges sum to up to 1.0000004. No reference results depend on it.
- `zenotravel`: 1/15 is 0.0666667 and 14/15 is 0.9333333. These edges sum to 1, except one in `zenotravel.10-5-3.jani` with 0.93333333. The reference results were computed on the rounded model.
- Fix: write the fractions as JANI expressions in a new model version, and compute the results of `zenotravel` again. Left as is for now (decided 2026-11-11).

### `pacman-lra`: probability 0.28 written with a rounding error (Import)

The QComp 2023 long-run average copy of `pacman` has the ghost-move probability 0.28 as 0.27999999999999997 (PRISM) in two commands, and 0.2799999999999999 in the JANI files, so those branches do not sum to exactly 1. Its exact results belong to this slightly different model.

- Fix: write 0.28, make it a `pacman.lra.jani` sibling of `pacman` like the other long-run average copies, and compute the results again.

### `hallway-human-game`: probable typo in a move of the robot (Import)

If the robot looks south and slips to the east, `hallway_human.prism` sets `x'=min(y+1,Y_MAX-1)`. The moves in the other directions suggest that `x'=min(x+1,X_MAX-1)` was meant, so the robot can jump to another column. The human's moves north are bounded by `X_MAX` instead of `Y_MAX`, which makes no difference because all instances have square grids.

- Found on 2026-12-23. `save` is true with either version for 5x5 and 10x10 (own calculation).
- Status: kept as is, since this is the version used in QComp 2023. Not reported to the authors.

### `network-virus`: a node counted twice for N = 4 (Import)

In `network-virus.4.prism`, the line `s34=2 : 1` appears twice in the reward structure `withvirus`, so this node counts as two infected nodes. The file in the QComp 2023 repository (https://github.com/tquatmann/qcomp23-multi/tree/main/models/vir) has the same double line. Kept as published; `network-virus.4` has no reference results yet, and the smaller instances are not affected.

### `drone-weather`: out-of-bounds updates (not in the set)

The updates `x' = x - 2` and `y' = y - 2` of this model of the parametric collection can leave the range `[0..15]`. Storm wraps the value and changes a neighbouring variable without a warning, so the JANI build has 8 more states than the PRISM build. Not imported. Widening the ranges to `[-1..MAXX+1]` probably fixes it; the author (Sebastian Junges) should confirm what is meant.

## Data to check

### Authors and parameters of imported models

- `random-grid`: listed as coming from gridworld-by-storm, but not in the current version of that repository, so its author is not confirmed.
- `busy-ring`, `larger-grid`: the authors are those of the Mungojerrie tool paper, since the example files name nobody.
- `airportA`, `airportB`, `evadeI`, `evadeV`, `refuelA`, `refuelB` (Premise): the last two parameters are explained from the file names only. The horizon of the risk is 12 steps in the paper, but not documented for these larger instances, so four of the models say "soon".

### Descriptions that cite a reference that is not listed (QVBS 1.0)

The submitters should say which paper is meant.

| Model | Cited | Listed | Probably meant |
|---|---|---|---|
| `csma-pta`, `csma_abst-pta` | [3], "the timed automata model given in [3]" | [1], [2] | a paper that is not listed; the source [0] is the IEEE 802.3 standard |
| `firewire_abst-pta` | [3], "probabilistic I/O automata models presented in [3]" | [1], [2] | perhaps the source [0] |
| `eajs` | [2], "quantile computation engines in [1] and [2]" | [1] | perhaps [0] and [1] |

### State counts that differ from QVBS 1.0

Both counts are kept as separate `characteristics` entries. The causes have not been investigated.

- **29 instances built by Storm** (list in `reports/characteristics-report.md`). The largest differences:

  | Instance | Storm 2.0.0 | QVBS 1.0 |
  |---|---|---|
  | `hecs.false-1-1` | 5,155,917 | 42,773 |
  | `tireworld.25` | 819,150 | 196,560 |
  | `tireworld.35` | 18,350,010 | 9,174,970 |
  | `flexible-manufacturing.9-1` | 107,670 | 315,887 |
  | `dpm.6-6-5` | 12,353,145 | 10,537,989 |
  | `crowds.6-15` | 2,464,168 | 2,341,309 |

  QVBS 1.0 may have counted a model built for one property, or built from the PRISM file, or used another Storm. `hecs.false-1-1` may also have wrong parameter values there.
- **`rabin.5`**: 27,381,358 states with Storm 2.0.0, 157,464 with mcsta in QVBS 1.0.
- **PTAs**: the `moconv` translation has more states than mcsta's own exploration of the digital clocks: 519 instead of 498 for `zeroconf-pta`, 7,691 instead of 6,020 (30) and 9,341 instead of 7,670 (360) for `firewire_abst-pta`, 3,987 instead of 3,959 for `brp-pta.16-2-1-64`. The translation adds variables, and mcsta may merge or skip states.

### Smaller points (QVBS 1.0)

- `wlan-large.jani` and `wlan-large.multi.jani` declare the JANI type `sta`, while the model is listed as a `pta`.
- Runs of `repudiation_malicious` name the CPU "Intel Core i7-920", which is not in `cpu-data.json`, so their times cannot be compared.

## Semantics

### `wlan-mec`: multi-objective fronts below the single-objective minima (Import)

`multi_pos` (from the FM 2026 artifact, https://doi.org/10.5281/zenodo.18604532) is the tradeoff between `cost_min` and `time_min`, two expected rewards until both stations have sent. For `wlan-mec.3-0` and `4-0` these are exactly 7625 and 1325, but the exact front is (0, 0), also for `2-0`. Under one semantics, a front cannot lie below the single-objective minima.

The cause is the dummy module `mecs`, which gives the model its name: its unlabelled action is always enabled and earns no reward, so a strategy can take it forever and never reach the goal.
- Under the *infinite* semantics, which Storm uses for single-objective reachability rewards, that strategy gets ∞, so the minima are 7625 and 1325.
- Under the *cumulative* semantics, which Storm uses in multi-objective properties, it gets 0 for both objectives, so (0, 0) dominates every other point.

Checked with Storm 2.0.0 (`--exact`) on `wlan-mec.2.prism` on 2026-12-07: without the module, the front is (7625, 1325). No other tool has checked it; mcsta would reject the property, because the goal might not be reached. The FM 2026 paper does not discuss `wlan-mec`.

- To decide: which semantics the property means (next entry). The exact fronts stay reference results until then.
- `wlan-mec.2-0` has no results for `cost_min` and `time_min` yet: `python qvbs/scripts/compute_references.py --instances wlan-mec.2-0 --properties cost_min,time_min`.

### Semantics of expected rewards and multi-objective queries (to discuss)

The benchmark set gives one reference value per property, but tools and papers do not agree on what some properties mean. At some point the maintainers should discuss what QVBS does about this: for example, fix one semantics per property type and document it, record the semantics a reference result was computed under, or allow several reference values for one property, one per semantics.

Our FM 2026 paper (A. Hartmanns, T. Quatmann, M. van Wijk: Tools and Algorithms for Sound Multi-Objective Probabilistic Model Checking, FM 2026, LNCS 16556, pp. 189–210, https://doi.org/10.1007/978-3-032-26204-2_10; artifact https://doi.org/10.5281/zenodo.18604532) discusses these differences in Sect. 3.1:

- **Reachability rewards (single objective).** Under the *cumulative* semantics, a path collects reward until it reaches the goal, and a path that never reaches the goal collects its total reward. Under the *infinite* semantics, a path that never reaches the goal gets reward ∞. Most tools, including mcsta and Storm, use the infinite semantics for single-objective properties.
- **Reachability rewards in multi-objective properties.** Multi-objective algorithms typically need all values to be finite, so the infinite semantics does not work there. mcsta keeps the infinite semantics but rejects reachability rewards whose goal might not be reached; Storm uses the cumulative semantics, so a property φ and multi(φ) can have different values. The paper's introduction notes that QComp 2023 found inconsistent results between multi-objective tools, and that besides bugs these came from tools using different semantics when infinite rewards are involved.
- **Infinite total rewards in multi-objective properties.** The paper lists five options from the literature: (1) reject the model if some strategy gives an infinite reward for some property (PRISM, EPMC, mcsta); (2) reject it only if a strategy that satisfies all constraints does (typical for LP solvers); (3) only consider strategies with finite rewards for all properties (Storm, with a warning); (4) only consider strategies that are not infinitely good; (5) consider all strategies. Options 3 and 4 can give different results than option 5 (the paper's Table 1).
- Consequences: reference values can only be compared with a tool's result under the same semantics; cross-validation and the "disagreement" check in `scripts/compute_references.py` may report differences that are really differences in semantics; and the property descriptions (and perhaps the property types) should say which semantics is meant.
- Status: to discuss; nothing is changed yet.

## Licences to settle before publishing

These models are marked CC-BY 4.0, but their source states another licence or none. Ask the authors.

- **No licence stated**: `dns-amplification-game`, `gossip-shuffle` and `zigbee` (PhD theses), `task-graph-faulty` and `task-graph-random` (PRISM website).
- **GPL-2.0** (PRISM-games repository): `trust-user-centric-game`, `dice-game`.

## AI-modelled models

The models with `authoring` in `ai-assistance`. All have been checked by hand (2026-12-27); these limits remain:

- The main source of `admission-control`, `bold-play`, `call-blending`, `checkpointing`, `lost-sales`, `raid-reliability` and `tiger-survey` could not be read in full. They rely partly on abstracts, restatements or a second source. For the path loss of `lorawan-class-a`, only a restatement of the source was read.
- `can-bus-faults`: the paper reports 0.0416, an upper bound; our model gives 0.0174. This need not be a contradiction.
- `circadian-clock`: its bounds use `ceil` of a decimal product, which floating-point and exact tools can round differently. Check this for every new instance (OMEGA = 0.07 gave 211 or 210 and was left out).
- `boarding-school-flu` with N = 763 has about 3·10¹¹ states: meant to be out of reach of explicit methods.
- The games, the parametric models and `kofn-maintenance` were checked with one tool only.
- Wide bounds: `tiger-survey.2-100` `lastseen` (the gap is over 90 % of the upper bound) and `kofn-maintenance` for N = 4.

## Possible mistakes in papers (to check by hand, for our paper)

Where a published statement does not fit our own calculations. All of this was found by Claude, and nobody has checked it by hand yet: a misreading of the paper on our side is always possible. Only this file records it (decided 2026-12-23): the models' pages, notes and files make no claims about mistakes, and where a published value belongs to one of our instances, it is the reference result (method `claimed`), also if it differs from our calculation.

**Published values that are reference results although we calculate something else.** An exact computation will replace them and then disagree with them:

| Instance and property | Published | Our calculation |
|---|---|---|
| `pig-dice-game.50-6-0` `winFirst` | 0.54615051, announced as exact (https://arxiv.org/abs/1808.06707, Table 1). For target 10, the table has 0.70942388. | 0.54615084 (two ways); for target 10 0.70942432 (exact fractions). The published digits seem right up to the sixth. |
| `csma_abst-pta.1-3000` `deadline_max` | 0.999985 (PRISM Benchmark Suite, comment in `deadline_max.pctl`); the PRISM case study page has 0.999988 | 0.99999048. Both published values look like those of an iteration that stopped too early. |

**Theorems and equations**

- **`energy-server-farm`**: Theorem 5 of Maccio and Down (ITC 27, 2015, https://doi.org/10.1109/ITC.2015.19; also Theorem 5.5 of Maccio's PhD thesis, McMaster University 2017, proof on pp. 157-159) says that it is suboptimal to switch off a server while there are at least as many jobs as servers on.
  - In our model, forbidding such decisions increases the minimal long-run average cost: from 30.0390 to 30.0488 for 3 servers, from 47.5339 to 47.5428 for 5 and from 90.5588 to 90.5699 for 10 (setup rate 1, no interruption of setups). With interruption it is 29.7798 instead of 29.7854 for 3 servers. The largest increase found was 0.063 % (3 servers, setup rate 0.5). There was none for 1 and 2 servers, for 3 servers with setup rate 3, and for 5 servers with idle power 0.3 or 0.01.
  - For 3 servers, the optimal policy switches off a server in the state with 3 servers on and 3 jobs. This fixed policy costs 30.03901 according to PRISM and to Storm in exact arithmetic, and our own value iteration, written separately from the model, gives the same optimum. The numbers do not depend on the bound on the queue.
  - The last step of the proof in the thesis uses that a system with more jobs cannot do as well as one with fewer jobs. In our calculation, 3 servers on with 3 jobs has a lower relative value than with 2 jobs, since an idle server costs power without doing work.
  - To check: whether our model meets all assumptions of the theorem (apart from the bounded queue), and the proof itself.
- **`fishery-pomdp`**: equation 4 of Memarzadeh and Boettiger (open version) is printed as r s (1 - s/K), without the remaining stock s. The maximum sustainable yield r K/4 at K/2 that the paper states, and stocks above K/2 in its Fig. 1, need s + r s (1 - s/K), which the model uses. The authors' code has it too (https://github.com/boettiger-lab/pomdp-intro, appendixA.Rmd), so it is a misprint.
- **`honeybee-defence`**: Eq. (1) of the paper seems to swap the columns for 0 and 2 stings, compared with items (i) to (iv) on the same page. The reference results follow the items.
- **`reed-frost`**: the preprint states a final size of 0.98 for R0 = 3, but the root of its equation (2) is 0.940 (0.98 belongs to R0 = 4), and that equation is printed without a minus sign. Our model has 0.941 for 100 individuals.

**Tables and figures**

- **`ambulance-dispatch-priority`** (Albert, https://doi.org/10.1080/01605682.2022.2139646, read in the preprint https://arxiv.org/abs/2202.09387): for 3 calls per hour, always sending the closest ambulance loses 0.15 % of the utility in Table 4(a) and 0.26 % in Table 4(b), although (b) compares with a more restricted optimum and cannot have a larger loss. We get 0.20 to 0.37 % (depending on how ties are broken) for (a). For 6 to 15 calls per hour, Table 4(a) lies within our ranges. Table 6 of the preprint seems to have the headings of Model U and Model PL exchanged.
- **`invasive-monitoring`** (Haight and Polasky, https://doi.org/10.1016/j.reseneeco.2010.04.005): without monitoring the paper has an expected cost of 142, and with monitoring at cost 4 about 141 (Figs. 4 and 2). In our model a fixed schedule without any observation already costs 135.0, and Storm's lower bounds converge to about 126.2. The paper rounds beliefs to 20 classes and calls its algorithm approximate, which may explain this. The value of 141 is therefore not a reference result. Also, Sect. 4.2 describes monitoring as showing the level at the start of the year, but Eq. (1) uses the level after the yearly change; only the former fits the published 108 (109.25, against 98.7). The 108 for `invasive-monitoring.1-20-0` was a reference result until 2026-12-24, and was removed because our model has 109.25.
- **`prostate-surveillance`** (Li, Denton and Morgan): our model fits Fig. 2 and Table 5, but not the mean numbers of biopsies in Fig. 4. For yearly biopsies from one year after the diagnosis we get 11.6, 7.6, 8.7 and 10.1 for the four centres, the figure has about 10.2, 6.7, 8.1 and 9.0. Fig. 2 itself implies about 12.5, 8.5, 9.6 and 11.0 for biopsies from the diagnosis on, which does not fit Fig. 4 either.
- **`pest-network`** (Chadès et al., https://doi.org/10.1073/pnas.1016846108): the text refers to Table S1 of the supplement for the parameters of Fig. 4, but the plotted beliefs fit other values. With the figure's order of actions and no detections, Table S1 (infection 0.1, natural recovery 0.01) gives 0.68, 0.64 and 0.65 for node 1 at time steps 3 to 5, and 0.24 for the network at step 5. An infection probability of 0.05 and a natural recovery of 0.001 give 0.71, 0.70, 0.71 and 0.27, as in the figure (read by eye). The model uses Table S1.
- **`wolf-culling`** (Marescot et al., https://doi.org/10.1111/2041-210x.12082): the published policy (a threshold of 200 wolves, 50 wolves removed) does not follow from equation 9 taken literally, where the next population must lie in the range. It does follow if only its mean must lie in the range, and that is what the authors' R code does (Appendix S5: `get_utility(nextpop)` with `nextpop` the mean; the code also counts that mean instead of the wolves that stay, and discounts with 0.9). Our model follows equation 9.
- **`dns-amplification-game`** (Deshpande's thesis, Appendix C, whose listing leaves out parts that we completed): for the attacker's first payoff, the most profitable attack (75 zombies, answered by FTR) is that of Table 8.1. Table 8.2 (second payoff) is only partly reproduced: for `rdf` = 0.99 and `retries` = 2 we also get 100 zombies and RDR, but for `retries` = 6 the defender prefers AGF (thesis: RDR or AGR), and for 0.9 and 2 we get 60 zombies and AGF instead of 25 and FTR. Without the countermeasure AGF, the model gives the attacks and main defences of both tables in all four cases, so the author's model probably handled AGF differently; ours follows the equations.
- **DNS amplification attack** (Deshpande et al., https://doi.org/10.1109/EDCC.2014.37, an earlier paper): the defences in Table I did not seem to follow from the equations of the paper.
- **`zigbee`**: with acknowledgements, the code in the thesis gives slightly other values than its graphs: for frames of 54 time units a success probability of 0.38 instead of about 0.35, and an expected time of 152 ms instead of about 162 ms. The table without acknowledgements and the graph of the collisions agree.
- **`kanban`**: the throughputs in Table 1 of the cited ICASE report (https://ntrs.nasa.gov/citations/20040110963) for N = 1 to 5 are about 1.43 times ours, while the numbers of tokens agree. Deavours and Sanders (1998) have our values.
- **`task-graph-faulty`**: the energy graphs of the PRISM case study seem to include the third processor (0.76 nJ for a failure probability of 0.25), which the reward structure of the model does not.
- **PRISM case study pages**: on the FireWire page, the table for the short wire is headed "long wire"; the Bluetooth page gives both 5.177 s and 5.1569 s for the same worst case.

## Tool problems

Problems of the tools used to compute reference results, which leave properties without a result.

### Storm 2.0.0 crashes on `fruit-tree-6` Pareto queries in exact mode

Storm with `--exact` (as run by `scripts/compute_references.py --multi-objective`) on `fruit-tree-6.jani`, property `pareto`, terminates with "An unexpected exception occurred and caused Storm to terminate. The message of this exception is: boost::bad_any_cast: failed conversion using boost::any_cast" (exit code 2), for `fruit-tree-6.7` and `fruit-tree-6.14`.

- Found in the `--multi-objective` server run of 2026-12-04 (`reports/references-failures.json`, variant `exact`).
- The cause has not been investigated (no smaller reproduction yet); it may be worth reporting to the Storm developers.
- Status: the two properties keep only their claimed (Bronze) front; they have no exact result.

### Storm 2.0.0: JANI functions in the rates of a CTMC (`futile-cycle`, `server-farm-setup`)

Found on 2026-12-23. Storm stops on `futile-cycle.jani` and `server-farm-setup.jani` with the internal error "Visitor of jani expression should be of type JaniVisitor" (`FunctionCallExpression.cpp:44`). The PRISM formulas are JANI functions in these files, and most small CTMCs with a function in a rate give the same error (e.g. rate `e` or `2*e`; `3/M*e` works). Functions elsewhere are fine, and so are the functions in the rates of `fms` and `raid-reliability`. The exact cause is not known.

- Both files are valid JANI and stay as they are. Storm can load the PRISM files (with `-pc`), or JANI files converted with `storm-conv --remove-functions`.
- Status: not reported to the Storm developers. `scripts/compute_references.py` and `compute_characteristics.py` get no Storm results from these two JANI files (14 instances).

### Storm 2.0.0: variables another automaton sets in the same step (`dtn-routing`)

Found on 2026-12-23. In the reliable models of `dtn-routing`, the receiver sets a transient variable `ack` (assignment index 1) and the sender reads it in the same synchronised step (index 2). Storm 2.0.0 gives 0.50725 for `dtn-routing.example-reliable`, and builds 366 states. The authors' result, mcsta (on the Modest and the JANI file) and our own calculation give 0.505. The calculation gives exactly 0.50725 if the acknowledgement is ignored, so Storm seems not to see the new value of `ack`. The unreliable models have no such variable, and Storm agrees there (0.493 and 0.4375).

- No other JANI file of the set reads a transient variable of another automaton this way (all files with assignment indices were checked).
- `STORM_WRONG` in `scripts/qvbs_common.py` keeps the scripts from computing references and characteristics of these two files with Storm. Remove it when a fixed Storm version is used.
- Not reported to the Storm developers yet.

### storm-conv: model types that JANI does not have

Found on 2026-12-22 with Storm 2.0.0. `storm-conv` converts a PRISM interval MDP without a warning to an ordinary MDP with only the lower bounds of the intervals (`[0.2,0.4]` becomes 1/5), which is another model. POMDPs and stochastic games get the model type `undefined`. The submission helper refuses all three and makes UMB files from the PRISM file instead. The PRISM files in the repository contain no interval models.

### `Dockerfile.characteristics` cannot be built from scratch any more

Found on 2026-12-27. The Modest website now only offers v3.1.316, and the pinned v3.1.315 gives a 404. Copy an existing image `qvbs-characteristics:2` to the other machine (`docker save`, `docker load`), or pin the new version there and in `MODEST_VERSION` in `compute_characteristics.py`, after checking that it makes the same translations. The image must not be published.

### mcsta: rewards and reward bounds

Found while checking the AI-modelled models with mcsta v3.1.316:
- It ignores the transition rewards in Storm's JANI files. Do not use it for the reward properties of those DTMCs, CTMCs and MDPs (e.g. `revenue` of `admission-control`, `utility_rate` of `ambulance-dispatch-priority`), nor for MAs with rewards on actions.
- It returned 1 for reward-bounded properties, which is wrong (`group-testing` `budget`, `raft-election` `within`). Do not use it for `checkpointing` `deadline` either.
- Possible bug: for `admission-control.2-10-0.9`, `income_until_loss`, interval iteration returns [337.321, 337.388], but the exact value is 337.398. Not reported yet.

### mcsta: multi-objective properties on UMB files

Found on 2026-12-27. The website offers the multi-objective properties of UMB files in Modest syntax, `multi(…)`, but mcsta cannot check them on these files yet:
- The development version (`2fd25e824`, debug build) supports `multi(…)` and solves it on a Modest model, but stops with an error on every UMB file tried (`consensus.2-2`, `csma.2-2`). The error comes from `MultiObjectiveInfinity.DeterminePotentiallyInfiniteSubProperties`: if the first objective is a reward, a `KeyNotFoundException` for the name of the reward (in `StateSpace.GetRewardMemory`); if it is a probability, the failed assertion `subProperty.ExpectedRewardKey != null`.
- The released version v3.1.315 does not know `multi`: "Use of undefined function".

So the Modest texts of these properties have not been checked with mcsta on a UMB file. Use the PRISM texts with Storm. Not reported yet.

### Other pitfalls

- PRISM rejects a whole property file if it does not support one of its properties: give it only the property you need.
- PRISM and PRISM-games can run out of memory on UMB files of POMDPs whose PRISM source they solve (e.g. `fishery-pomdp`, `pest-network`). Use the PRISM source, or Storm.
- PRISM-games gives no error bounds, so its values are not reference results.
- stormpy 2.0.0 crashed (SIGFPE) on some exact builds of models with rates equal to 0.
- For time-bounded properties of MAs, mcsta is much faster than Storm. Long-run averages were solved with Storm only.

## Not computed or checked yet

- **Reference results:** 27 models have none. `compute_references.py` cannot help with PTAs, POMDPs, games and parametric models, which need other tools (PET for games, PRISM or Storm for PTAs and POMDP bounds, storm-pars for parametric models). `futile-cycle` only has time-bounded properties: use `--sound`.
- **Characteristics:** 300 of 1335 instances have no computed ones after the server run of 2026-12-28 (32 GB and 1 hour per instance), mostly for lack of memory; failures are in `reports/characteristics-report.md`. `csma-pta`, `csma_abst-pta`, `repudiation_honest` and `repudiation_malicious` cannot get any: their strict clock comparisons ("open clock constraints") rule out digital clocks.
  - `ble-discovery` with DELAY = 0 (2 instances): Storm refuses the `moconv` translation ("Expected other JANI model type"). `wlan-large.2`: Storm refuses it too ("Distributions are not supported by storm expressions"). Not investigated.
- **Labels:** four large UMB files still lack labels that their properties need: `breakable-bottles.10-1000` and `tandem.4095-1000-0.2` (out of memory), `puddle-world-barto-small.50` (over 1 hour) and `random-grid.200-0.3-0.3` (over 100 MB with labels).
- **Out-of-bounds updates:** `check_bounds.py` (2026-11-11, 300 s and 4 GB per instance) passed 389 of 594 JANI instances and found only the two models above. Not covered: 103 timeouts, 93 out of memory, 130 instances above 2 million states, all PTAs, `polling-system` and `reentrant-queues` (`nondet-selection`), `rectangle-tireworld.30` (gzip), and the models added since.
- **Instances left out** because they could not be converted: `safe-nav-game` A, B and C (exact UMB build over 30 minutes), `investors-game.3-40` (out of memory), and `consensus-param` with 4 and 6 processes (storm-pars does not accept undefined constants outside probabilities and rewards).
