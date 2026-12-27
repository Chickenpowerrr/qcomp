# Known issues

Problems found in the models of the benchmark set that are not fixed yet. This file is maintained by hand: add an entry when a check or a user finds a problem, and remove it (or move it to "Resolved") when a new model version fixes it. Fixing a model file means a new model version with a `version-history` entry.

Each entry says where the problem comes from:
- **QVBS 1.0**: the problem was already in the benchmark set before the QVBS 2 rework (`benchmarks/`), and was carried over unchanged.
- **Import**: the problem is in a source that was imported during the rework.
- **AI-generated**: the problem is in one of the models written by Claude that are being added since 2026-12-22.

The generated reports have the raw output of the checks: `reports/migration-report.md`, `reports/characteristics-report.md`, `reports/bounds-check-report.md`, `reports/convert-prism-report.md` and the `reports/import-*-report.md` files.

## Model errors

### `boxworld`: probabilities do not sum to 1 (QVBS 1.0)

The PPDDL source sends a truck to a wrong city with probability 0.2, split evenly over 3 cities (1/15 each), and to the right city with probability 0.8. The JANI files (converted with ppddl2jani in 2018) use rounded decimals instead of these fractions:

| File | 1/15 written as | 13/15 written as | Sum of an edge |
|---|---|---|---|
| `boxworld.10-5.jani` | 0.0666667 | 0.8666666 | 1 or 1.0000001 |
| `boxworld.10-10.jani`, `15-10`, `15-15`, `20-20` | 0.0666667 | 0.866667 | 1.0000001 or 1.0000004 |

Storm accepts the files within its default tolerance, but rejects them with `--explchecks` ("Probabilities do not sum to one for edge"). Tools with exact arithmetic or a strict check reject them too.

- Found by `scripts/check_bounds.py` on 2026-11-11.
- Fix: replace the decimals by the JANI expressions `1/15` and `13/15` (`{"op": "/", "left": 1, "right": 15}`), in a new model version. No reference results or reference runs depend on the current values.
- Status: left as is for now (maintainers' decision, 2026-11-11).

### `drone-weather`: out-of-bounds updates (Import, not imported)

From the parametric collection (author Sebastian Junges). The weather updates `x' = x - 2` and `y' = y - 2` can leave the declared range `[0..15]`. Storm does not report this by default: it wraps -1 to 15 in its bit-packed state and corrupts the neighbouring variable `c`. Because the PRISM and JANI variable layouts differ, the JANI build reaches 8 more states than the PRISM build. `storm --explchecks` reports: "The update pc0w0x0y0z1eff4 : (x' = (x - 2)) leads to an out-of-bounds value (-1) for the variable 'x'".

- Status: not imported. A likely fix is widening the ranges to `[-1..MAXX+1]`; the author should confirm what the model intends.

### `zenotravel`: rounded probabilities, one edge does not sum to 1 (QVBS 1.0)

Like `boxworld`, converted from PPDDL with ppddl2jani in 2018. The PPDDL source uses the exact probability 1/15 (zooming), which the JANI files write as 0.0666667 (with 0.9333333 for the other branch): those edges sum to 1, but the probability differs from the source by about 3·10⁻⁸. In `zenotravel.10-5-3.jani`, one edge has 0.0666667 and 0.93333333 (an extra digit), which sums to 1.00000003; Storm rejects that file with `--explchecks` ("Probabilities do not sum to one for edge").

- Found by `scripts/check_bounds.py` on 2026-11-11.
- Fix: write `1/15` and `14/15` as JANI expressions in all four files, in a new model version. The reference results were computed on the rounded model.
- Status: not fixed yet.

### `pacman-lra`: probabilities written as 0.27999999999999997 (Import)

The QComp 2023 long-run average copy of `pacman` writes the ghost-move probability 0.28 as `0.27999999999999997` in two commands (`g0` and `g1`, when the ghost is at x=3, y=4 facing direction 2), so those branches sum to 0.99999999999999997 instead of 1; it also renames the label `Crash` to `crash`. Otherwise it is `pacman` plus a reward structure. Its exact long-run average results belong to this slightly different model, so it stays a separate model in the `pacman` family.

- Found when comparing the LRA copies with their base models on 2026-11-30.
- Fix: write 0.28, then add its property to `pacman` like the other LRA copies (a `pacman.lra.jani` sibling) and recompute the results.
- Status: not fixed yet.

### `hallway-human-game`: probable typo in a move of the robot (Import)

If the robot looks south and slips to the east, `hallway_human.prism` sets `x'=min(y+1,Y_MAX-1)`. The moves in the other directions suggest that `x'=min(x+1,X_MAX-1)` was meant, so the robot can jump to another column. The human's moves north are bounded by `X_MAX` instead of `Y_MAX`, which makes no difference because all instances have square grids.

- Found on 2026-12-23. `save` is true with either version for 5x5 and 10x10 (own calculation).
- Status: kept as is, since this is the version used in QComp 2023. Not reported to the authors.

### `network-virus`: a node counted twice for N = 4 (Import)

In `network-virus.4.prism`, the line `s34=2 : 1` appears twice in the reward structure `withvirus`. The node in row 3 and column 4 therefore counts as two infected nodes. The file in the QComp 2023 repository (https://github.com/tquatmann/qcomp23-multi/tree/main/models/vir) has the same double line, so it was not introduced by our import. The file is kept as published. `network-virus.4` has no reference results; those of `network-virus.2` and `network-virus.3` are not affected.

## Data inconsistencies

### Models added in the rework have no submitter, and their authors were not checked (Import)

The 65 models that are not in QVBS 1.0 were added during the QVBS 2 rework, but their `submitter` field named someone from the source the model came from: an author of the model, the maintainer of the collection, or the organiser of the QComp 2023 category. Those people did not submit the models to QVBS. For example, `refuel-pomdp` listed Alexander Bork as submitter (and as its only author), but the model was imported from the QComp 2023 POMDP category (https://github.com/moves-rwth/pomdp-collection) during the rework. The `authors` fields were filled in from the same sources and were wrong in the same way for many models.

| Origin (first `version-history` entry) | Submitter until 2026-12-08 | Models |
|---|---|---|
| Imported from the QComp 2023 POMDP category | Alexander Bork | `grid-avoid-pomdp`, `grid-pomdp`, `refuel-pomdp` |
| Imported from the QComp 2023 stochastic games category | Tobias Meggendorfer | `avoid-game`, `bigmec-game`, `dice-game`, `hallway-human-game`, `investors-game`, `manymecs-game`, `safe-nav-game` |
| Imported from the QComp 2023 LRA category | Kush Grover | `busy-ring`, `investor`, `larger-grid`, `mer-lra`, `pacman-lra`, `sensors`, `virus` |
| Imported from the parametric Markov model collection | Sebastian Junges | `brp-param`, `consensus-param`, `crowds-param`, `csma-param`, `egl-param`, `herman-param`, `hotel-room`, `nand-param`, `routing`, `zeroconf-param` |
| Imported from the multi-objective SMC artifact | Mark van Wijk | `breakable-bottles`, `deep-sea-treasure`, `deep-sea-treasure-probabilistic`, `fruit-tree-2`, `fruit-tree-6`, `puddle-world-barto-big`, `puddle-world-barto-small`, `puddle-world-hansen`, `puddle-world-ring`, `puddle-world-river`, `puddle-world-tiny` |
| "Initial version." | Tim Quatmann | `airport-mdp`, `avoid-mdp`, `bigmec`, `consensus-mec`, `evade-mdp`, `intercept-mdp`, `manymecs`, `mer`, `obstacle-mdp`, `random-grid`, `refuel-mdp` |
| "Initial version." | Sebastian Junges | `airportA`, `airportB`, `evadeI`, `evadeV`, `refuelA`, `refuelB` |
| "Initial version." | Mark van Wijk | `care-home`, `client-server`, `human-uav`, `mars-rover`, `network-virus`, `sensor-network`, `team-formation` |
| "Initial version." | Michaela Klauck | `wlan-mec` |
| no `version-history` | "?" | `sensor` (authors "?" too) |

The 78 models from QVBS 1.0 keep the submitter and authors recorded in QVBS 1.0. Files added to them during the rework (for example `*.multi.jani` siblings and UMB files) do not record who added them.

- Found by the maintainers on 2026-12-07.
- Done on 2026-12-08: the submitter of all 65 models is now `null` ("unclaimed"). The model page says "No one yet" and links to "Claiming a model" on the contributing page, where the person who made a model or maintains its collection can become its submitter. Searching the overview for "unclaimed" lists these models.
- Done on 2026-12-10: the 11 models from the multi-objective SMC artifact name Mark van Wijk as submitter again; the 28 imported from QComp 2023 (POMDP, stochastic games, LRA) and the parametric Markov model collection name Claude Opus 5.5, which imported them; the 18 from the Practitioner's Guide and the 8 "Initial version." models added to `benchmarks/` on master in November 2025 (`care-home`, `client-server`, `human-uav`, `mars-rover`, `network-virus`, `sensor-network`, `team-formation`, `wlan-mec`) stay unclaimed.
- Done on 2026-12-11: the contributing page no longer has a "Claiming a model" section, and the model page no longer links to it; an unclaimed model just says "No one yet".
- Done on 2026-12-22: the 28 models that named Claude Opus 5.5 as submitter now name Mark van Wijk, with Claude Opus 5.5 in `ai-assistance` (`submission`). The 7 regression models and the 11 regression tests were changed in the same way.
- Done on 2026-12-22: the authors of `sensor` ("?" before) are those of the paper in its `source`, as for `sensor-network`, which has the same PRISM model; its submitter is Mark van Wijk.
- Done on 2026-12-22: the authors of all 65 models were compared with the model files, the papers they cite and the collections they come from, and corrected in 29 models. Most had named the maintainer of the collection or the organiser of the category. The rule is as for `sensor`: the authors are those of the paper that introduced the model. Descriptions, parameters and properties were filled in as well, which `ai-assistance` (`submission`) states. This only changed metadata, so the model versions are the same.
- `mer-lra`, `sensors` and `client-server` (which includes the former `cs-nfail`) are the files of the CAV 2012 artifact of Komuravelli et al. (http://www.cs.cmu.edu/~akomurav/projects/agar/AGAR.html), up to reward structures, comments and an open constant. The Mars rover case study first appeared in a paper by Feng, Kwiatkowska and Parker (FASE 2011): they are the authors of `mer`, but are not listed for `mer-lra`, whose description cites them.
- Done on 2026-12-22: the 25 models that were still unclaimed name Mark van Wijk as submitter, with Claude Opus 5.6 in `ai-assistance` (`submission`). No model is unclaimed any more.
- Done on 2026-12-22: the `source` of these models is the paper that introduced the model instead of a GitHub repository, a Zenodo artifact or a paper that only used it; the old links are in `references`. The parametric models have the same `source` as the model they are based on. The gridworlds (`avoid-mdp`, `evade-mdp`, `intercept-mdp`, `obstacle-mdp`, `refuel-mdp`) come from "Enforcing Almost-Sure Reachability in POMDPs" (CAV 2021), so their authors are those of that paper. `refuel-pomdp` comes from "Verification of Indefinite-Horizon POMDPs" (ATVA 2020), whose artifact (https://doi.org/10.5281/zenodo.3924577) has the same PRISM file.
- `dice-game` was added to PRISM-games by David Parker on 2012-03-20 (commit a25d5e09) and is therefore listed as its author. No paper presents it, so its `source` is the file in the PRISM-games repository.
- Done on 2026-12-23: the version history of 15 models from the Practitioner's Guide artifact (`airport-mdp`, `bigmec`, `consensus-mec`, `manymecs`, `mer`, `evade-mdp`, `intercept-mdp`, `obstacle-mdp`, `refuel-mdp`, `airportA`, `airportB`, `evadeI`, `evadeV`, `refuelA`, `refuelB`) had the date (2022 or 2024) and the text "Initial version." of the artifact, as if they had been in QVBS then. Version 1 now has the date of the import, 2026-11-30, and says where the model was imported from.
- Still open: `random-grid` was listed as coming from gridworld-by-storm, but it is not in the current version of that repository, so its author is not confirmed. Its `source` is the revised practitioner's guide, whose artifact has the model; the text of that paper was not accessible to check. The authors of `busy-ring` and `larger-grid` are those of the Mungojerrie tool paper, since the example files name nobody. The last two parameters of the Premise models (`airportA`, `airportB`, `evadeI`, `evadeV`, `refuelA`, `refuelB`) are explained from the file names, which fit how the tool numbers its runs. The horizon of the risk in `evadeI`, `evadeV`, `refuelA` and `refuelB` is 12 steps in the experiments of the paper; it is not documented for these larger instances, so the models say "soon".
- Status: submitters set; authors and sources checked, with the open points above.

### State counts of QVBS 1.0 that differ from Storm 2.0 (QVBS 1.0)

For 29 instances, the state count recorded in QVBS 1.0 (tool "Storm") differs from the number of states Storm 2.0.0 builds from the same JANI file with `--buildfull`. The largest differences:

| Instance | Storm 2.0.0 | QVBS 1.0 |
|---|---|---|
| `hecs.false-1-1` | 5,155,917 | 42,773 |
| `tireworld.25` | 819,150 | 196,560 |
| `tireworld.35` | 18,350,010 | 9,174,970 |
| `flexible-manufacturing.9-1` | 107,670 | 315,887 |
| `dpm.6-6-5` | 12,353,145 | 10,537,989 |
| `crowds.6-15` | 2,464,168 | 2,341,309 |

The others are in `blocksworld`, `cdrive`, `crowds`, `dpm`, `elevators`, `exploding-blocksworld` and `ftwc`; the full list is in `reports/characteristics-report.md` ("State counts that differ from earlier Storm entries").

- The cause has not been investigated. Possible causes: QVBS 1.0 counted states of a model built for a specific property (Storm then cuts the state space), built from the original PRISM file instead of the JANI file, or used an older Storm with different semantics. An instance with a 100× difference (`hecs.false-1-1`) may also have wrong parameter values in QVBS 1.0.
- Both counts are kept as separate `characteristics` entries of the instance: the QVBS 1.0 entry (tool "Storm", no version) and the computed entry (stormpy 2.0.0).

### PTA state counts depend on the digital-clocks translation (QVBS 1.0)

Since 2026-12-09 the characteristics of a PTA are those of its digital-clocks MDP, made by `moconv` (Modest Toolset v3.1.315) and built by Storm 2.0.0 (DESIGN.md, "Characteristics"). Its state counts differ from the ones QVBS 1.0 recorded for mcsta, which explored the digital-clocks semantics itself:

| Instance | `moconv` + Storm 2.0.0 | QVBS 1.0, mcsta | QVBS 1.0, Storm |
|---|---|---|---|
| `zeroconf-pta.*` (3) | 519 | 498 | |
| `firewire_abst-pta.30-*` (5) | 7,691 | 6,020 | |
| `firewire_abst-pta.360-*` (5) | 9,341 | 7,670 | |
| `brp-pta.16-2-1-64` | 3,987 | 3,959 | 3,987 |

- The cause has not been investigated. Possible causes: the translation adds variables (`moconv` adds `global_time_reward` and `time`), or mcsta reduces the state space while exploring (e.g. by merging states or leaving out ones with only urgent steps).
- All counts are kept as separate `characteristics` entries, so neither is lost; the computed entry says which translation it describes.

### `wlan-large`: JANI type differs from the model type (QVBS 1.0)

`wlan-large.jani` (and its sibling `wlan-large.multi.jani`) declare the JANI type `sta`, while QVBS 1.0 lists the model as a `pta`. The model has formalism `pta` in QVBS 2. Either the JANI type should be `pta`, or the model uses something that a PTA does not allow.

### `csma_abst-pta`: version-history entry without a version (QVBS 1.0)

The `version-history` entry of 2021-02-17 has no version number. The migration set it to 2.

### Descriptions that cite a reference that is not listed (QVBS 1.0)

Four descriptions cite a number beyond their `references`. The text and the references are the same in QVBS 1.0, so the mistake is not from the migration. Found on 2026-12-22 with the submission helper's new citation check; not corrected, since the intended papers are for the submitters to confirm.

| Model | Cited | Listed | Probably meant |
|---|---|---|---|
| `csma-pta`, `csma_abst-pta` | [3], "the timed automata model given in [3]" | [1], [2] | a paper that is not listed; the source [0] is the IEEE 802.3 standard |
| `firewire_abst-pta` | [3], "probabilistic I/O automata models presented in [3]" | [1], [2] | perhaps the source [0] |
| `eajs` | [2], "quantile computation engines in [1] and [2]" | [1] | perhaps [0] and [1] |

### `repudiation_malicious`: unknown CPU (QVBS 1.0)

The runs `PRISM.20.deadline.2020-02-29.json` and `PRISM.20.eventually.2020-02-29.json` use the CPU "Intel Core i7-920", which is not in `cpu-data.json`, so their times cannot be compared with other runs.

### `wlan-mec`: multi-objective fronts below the single-objective minima (Import)

The multi-objective property `multi_pos` (from the FM 2026 artifact, https://doi.org/10.5281/zenodo.18604532) asks for the tradeoff between `cost_min` and `time_min`: both minimise an expected reward until both stations have sent (`F ((s1 = 12) & (s2 = 12))`). The reference values are:

| Instance | `cost_min` | `time_min` | `multi_pos` |
|---|---|---|---|
| `wlan-mec.1-0` (removed on 2026-12-23) | 7625 (certified) | 1325 (certified) | (7625, 1325), exact |
| `wlan-mec.2-0` | none yet (7625 when checked by hand, see below) | none yet | (0, 0), exact |
| `wlan-mec.3-0` | 7625 | 1325 | (0, 0), exact and sound |
| `wlan-mec.4-0` | 7625 | 1325 | (0, 0), exact and sound |

A point of the Pareto front cannot lie below the single-objective minima if both use the same semantics, so (0, 0) contradicts the exact values 7625 and 1325. The cause is the semantic difference of Sect. 3.1 of the FM 2026 paper (see "Semantics of expected rewards and multi-objective queries" below), together with the dummy module that gives the model its name. The files for MAX_BACKOFF 2 to 6 contain

```
module mecs  // dummy module to introduce mecs
 mecs_circle : [0..MEC_SIZE-1];
 [] true -> 0.5 : (mecs_circle'=(mecs_circle+1) % MEC_SIZE) + 0.5 : (mecs_circle'=0);
endmodule
```

Its unlabelled action is enabled in every state and earns neither `cost` nor `time` (both are only given on `[time]` actions). A strategy that takes it forever stays in a zero-reward end component and never reaches the goal:

- Under the *infinite* semantics, which Storm uses for single-objective reachability rewards, that strategy gets ∞, so the minimum is taken over strategies that reach the goal: 7625 and 1325.
- Under the *cumulative* semantics, which Storm uses in multi-objective properties, it gets 0 for both objectives, so (0, 0) is achievable and dominates every other point.

Checked with Storm 2.0.0 (`--exact`, COL=0) on `wlan-mec.2.prism` on 2026-12-07: `Pmin=? [F s1=12 & s2=12]` is 0, `R{"cost"}min=? [F s1=12 & s2=12]` is 7625, and the multi-objective query gives (0, 0). With the `mecs` module removed, `Pmin` is 1 and the multi-objective query gives (7625, 1325). `wlan-mec.1.prism` has no `mecs` module, which is why `wlan-mec.1-0` gets (7625, 1325). The paper itself does not discuss `wlan-mec`.

This is a difference between the two kinds of query within one tool, not between tools: every result for this model comes from Storm, and no other tool has checked it. The FM 2026 artifact (Storm 1.11.1 (dev), sound) also gives (0, 0) for 3-0 and 4-0. The artifact's (7625, 1325) that was earlier listed for 2-0 was computed on `wlan-mec.1.jani` (see "Resolved" below).

- Found when merging the `--multi-objective` server run on 2026-12-06 (`reports/references-report.md`, "Disagreements").
- To decide: which semantics the property means. Under the infinite semantics (the one of `cost_min` and `time_min`) the front is (7625, 1325), and mcsta would reject the property, because the goal might not be reached; under the cumulative semantics it is (0, 0). Decided on 2026-12-23: `wlan-mec.1` does not get the `mecs` module; it was the same model as `wlan.1`, so its instance and files were removed (model version 2).
- `wlan-mec.2-0` has no stored reference result for `cost_min` and `time_min` yet: `python qvbs/scripts/compute_references.py --instances wlan-mec.2-0 --properties cost_min,time_min` computes them (exact).
- Status: not resolved; the exact results are kept as reference results for now. Part of the broader question in "Semantics of expected rewards and multi-objective queries" below.

## AI-generated models (being added)

53 models (377 instances) written by Claude, which Mark van Wijk adds one at a time with the submission helper from 2026-12-22 on. These issues come from `MERGING.md`, the handover document of their own repository. Remove an entry when it is solved, or when its model is not added.

### Issues of the whole set (AI-generated)

- **No person has checked the models yet.** Claude wrote them and other Claude agents reviewed them; corrections after a review were mostly not reviewed again. Check each model before publishing it under CC-BY 4.0, starting with those marked "Reviewed only once" below.
- **No reference results.** They were left out on purpose, to be computed on the server; a submission needs at least one. Values in the notes are not reference results.
- `compute_references.py` covers 28 of the 53 models. It skips the 6 PTAs, 8 POMDPs, 6 games and 5 parametric models, which need other tools (PET for games, Storm or PRISM for PTAs and POMDP bounds, storm-pars for parametric models). PRISM-games gives no error bounds, so its values are not reference results.
- **69 instances were never built**, so they have no `characteristics`, and the sizes in their notes are estimates. The other instances only have sizes: `compute_characteristics.py` was not run.
- **The UMB files have double values**, not exact ones. Export those of the 14 POMDPs and games again with `--exact` before computing results.
- The `conversion` commands were not run literally: the files were made with the equivalent calls of stormpy 2.0.0, as each `note` says.
- The 6 games, the 5 parametric models, `kofn-maintenance` and `rock-sample` were checked with one tool only; in the other 40 models, at least one property agrees between two tools.
- **`authors` names Claude as the author** (for `task-graph-game` next to the original authors), and `ai-assistance` is not set: the models were made before that field existed. The models already in the set name a person as author and the AI model in `ai-assistance` (`authoring`). To decide.

### Issues per model (AI-generated)

Possible mistakes in the papers are the reading of Claude and have their own section below; the models were kept as they are on purpose. For the 18 models that are not listed, only the issues above are known.

| Model | Issues |
|---|---|
| `admission-control` | The main source could not be read in full; the model relies partly on abstracts, restatements or a second source. mcsta ignores the rewards of `revenue`, and its interval for `income_until_loss` may be wrong (below). |
| `airline-revenue` | Reviewed only once. The fares and the network size are our own, so no value can be compared with a published one. |
| `ambulance-dispatch-priority` | Possible mistake in the paper (below). mcsta ignores the rewards of `utility_rate`. |
| `blackjack` | Reviewed only once. |
| `ble-discovery` | Related to `bluetooth`, but a different model. |
| `boarding-school-flu` | N = 763 has about 3·10¹¹ states: meant to be out of reach of explicit methods. |
| `bold-play` | The main source could not be read in full; the model relies partly on abstracts, restatements or a second source. |
| `call-blending` | The main source could not be read in full; the model relies partly on abstracts, restatements or a second source. |
| `can-bus-faults` | Reviewed only once. Possible mistake in the paper (below). |
| `checkpointing` | The main source could not be read in full; the model relies partly on abstracts, restatements or a second source. Do not use mcsta for `deadline` (reward-bounded). |
| `circadian-clock` | The bounds use `ceil` of a decimal product, which floating-point and exact tools can round differently (OMEGA = 0.07 gave 211 or 210 and was removed). Check this for every new instance. |
| `dns-amplification-game` | Replaced on 2026-12-23 by the model of Deshpande's thesis (Appendix C), completed where the listing leaves out parts. The thesis states no licence: ask the authors before publishing it under CC-BY 4.0. For the attacker's first payoff, the most profitable attack (75 zombies, answered by FTR) is that of Table 8.1 of the thesis. Table 8.2 (second payoff) is only partly reproduced: for `rdf` = 0.99 and `retries` = 2 we also get 100 zombies and RDR, but for `retries` = 6 the defender prefers AGF (thesis: RDR or AGR), and for 0.9 and 2 we get 60 zombies and AGF instead of 25 and FTR. Found on 2026-12-27: without the countermeasure AGF, the model gives the attacks and main defences of both tables in all four cases, so the author's model probably handled AGF differently. The listing leaves that part out; ours follows the equations. |
| `gossip-shuffle` | Replaced on 2026-12-23 by the model of Bakhshi's thesis (Fig. 5.11, for 3 nodes; the others are generated in the same way). The thesis states no licence: ask the authors before publishing it under CC-BY 4.0. |
| `double-spend` | Related to `bitcoin-attack`, but a different model. |
| `dtn-routing` | Replaced on 2026-12-23 by the Modest models of D'Argenio, Fraire and Hartmanns (dataset, CC BY 4.0). Storm 2.0.0 gives wrong results for the reliable models, as it does not take the acknowledgements into account (see "Tool problems"); do not use it for them. This is not mentioned on the website. |
| `energy-server-farm` | Possible mistake in the paper (below). |
| `fishery-pomdp` | Possible mistake in the paper (below). PRISM ran out of memory on the UMB file, but solves the PRISM source. |
| `futile-cycle` | Only has time-bounded properties: compute its results with `--sound`, not `--exact`. |
| `group-testing` | mcsta returned 1 for `budget` (reward-bounded), which is wrong. |
| `honeybee-defence` | The parameters `r_0` to `r_9` are called `r_00` to `r_09` in the authors' file for 15 bees (https://doi.org/10.5281/zenodo.6600766). They were renamed here on 2026-12-23, so that all files use the same names. |
| `kofn-maintenance` | Checked with one tool only. Storm's bounds for N = 4 are far apart; the notes compare them with the published bounds. |
| `lorawan-class-a` | The path-loss source was chosen because it reproduces a published figure, and only a restatement of it was read. |
| `lost-sales` | The main source could not be read in full; the model relies partly on abstracts, restatements or a second source. |
| `pest-network` | Since 2026-12-24 with the probabilities and costs of Table S1 of the paper's supplement; before, they were estimates. Possible mistake in the paper (below). PRISM ran out of memory on the UMB file, but solves the PRISM source. |
| `prostate-surveillance` | Reviewed only once. Possible mistake in the paper (below). |
| `raft-election` | mcsta returned 1 for `within` (reward-bounded), which is wrong. |
| `raid-reliability` | The main source could not be read in full; the model relies partly on abstracts, restatements or a second source. |
| `reed-frost` | Possible mistake in the paper (below). |
| `rock-sample` | Not included: its sensor probabilities have no exact value. The model `samplerocks` of Bork et al. (2020) is used instead. |
| `selfish-mining` | Related to `bitcoin-attack`, but a different model. |
| `task-graph-game` | A port from the PRISM Benchmark Suite (CC-BY 4.0): keep the attribution in the header, the notes and the authors. |
| `tiger-survey` | The main source could not be read in full; the model relies partly on abstracts, restatements or a second source. The bounds are wide: for 2-100, `lastseen`, the gap is over 90 % of the upper bound. |
| `urban-driving-game` | Not included: it uses numbers that have no exact value, and its street map was invented. The models of the authors (PRISM-games repository, `prism-examples/smgs/car`, GPL-2.0) were left out too: some of their rounded probabilities do not add up to 1 (difference at most 0.000002). |
| `wolf-culling` | Possible mistake in the paper (below). |
| `zigbee` | With acknowledgements, the code in the thesis gives slightly other values than its graphs: for frames of 54 time units a success probability of 0.38 instead of about 0.35, and an expected time of 152 ms instead of about 162 ms. The table without acknowledgements and the graph of the collisions agree. |

### Possible mistakes in papers (to check by hand, for our paper)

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
- **`can-bus-faults`**: the paper reports 0.0416, an upper bound; our model gives 0.0174. This need not be a contradiction.
- **DNS amplification attack** (Deshpande et al., https://doi.org/10.1109/EDCC.2014.37): the defences in Table I did not seem to follow from the equations of the paper. This concerns our former model of `dns-amplification-game`; for the present one see the table above.
- **`kanban`**: the throughputs in Table 1 of the cited ICASE report (https://ntrs.nasa.gov/citations/20040110963) for N = 1 to 5 are about 1.43 times ours, while the numbers of tokens agree. Deavours and Sanders (1998) have our values.
- **`task-graph-faulty`**: the energy graphs of the PRISM case study seem to include the third processor (0.76 nJ for a failure probability of 0.25), which the reward structure of the model does not.
- **PRISM case study pages**: on the FireWire page, the table for the short wire is headed "long wire"; the Bluetooth page gives both 5.177 s and 5.1569 s for the same worst case.

## Open questions

### Semantics of expected rewards and multi-objective queries (to discuss)

The benchmark set gives one reference value per property, but tools and papers do not agree on what some properties mean. At some point the maintainers should discuss what QVBS does about this: for example, fix one semantics per property type and document it, record the semantics a reference result was computed under, or allow several reference values for one property, one per semantics.

Our FM 2026 paper (A. Hartmanns, T. Quatmann, M. van Wijk: Tools and Algorithms for Sound Multi-Objective Probabilistic Model Checking, FM 2026, LNCS 16556, pp. 189–210, https://doi.org/10.1007/978-3-032-26204-2_10; artifact https://doi.org/10.5281/zenodo.18604532) discusses these differences in Sect. 3.1:

- **Reachability rewards (single objective).** Under the *cumulative* semantics, a path collects reward until it reaches the goal, and a path that never reaches the goal collects its total reward. Under the *infinite* semantics, a path that never reaches the goal gets reward ∞. Most tools, including mcsta and Storm, use the infinite semantics for single-objective properties.
- **Reachability rewards in multi-objective properties.** Multi-objective algorithms typically need all values to be finite, so the infinite semantics does not work there. mcsta keeps the infinite semantics but rejects reachability rewards whose goal might not be reached; Storm uses the cumulative semantics, so a property φ and multi(φ) can have different values. The paper's introduction notes that QComp 2023 found inconsistent results between multi-objective tools, and that besides bugs these came from tools using different semantics when infinite rewards are involved.
- **Infinite total rewards in multi-objective properties.** The paper lists five options from the literature: (1) reject the model if some strategy gives an infinite reward for some property (PRISM, EPMC, mcsta); (2) reject it only if a strategy that satisfies all constraints does (typical for LP solvers); (3) only consider strategies with finite rewards for all properties (Storm, with a warning); (4) only consider strategies that are not infinitely good; (5) consider all strategies. Options 3 and 4 can give different results than option 5 (the paper's Table 1).
- Consequences: reference values can only be compared with a tool's result under the same semantics; cross-validation and the "disagreement" check in `scripts/compute_references.py` may report differences that are really differences in semantics; and the property descriptions (and perhaps the property types) should say which semantics is meant.
- Status: to discuss; nothing is changed yet.

### Licences to settle before publishing

These models are marked CC-BY 4.0, but their source states another licence or none:

- **No licence stated**: `dns-amplification-game`, `gossip-shuffle` and `zigbee` (PhD theses), `task-graph-faulty` and `task-graph-random` (PRISM website). Ask the authors.
- **GPL-2.0** (PRISM-games repository): `trust-user-centric-game`, `dice-game`. Ask the authors.

Settled (2026-12-23): `airport-mdp`, `avoid-mdp`, `evade-mdp`, `intercept-mdp`, `obstacle-mdp`, `refuel-mdp`, `airportA`, `airportB`, `evadeI`, `evadeV`, `refuelA` and `refuelB` are in the artifact of the Revised Practitioner's Guide (https://doi.org/10.5281/zenodo.14500423), and `refuel-pomdp` is in that of the POMDP category of QComp 2023 (https://doi.org/10.5281/zenodo.8215346). Both artifacts are published as CC-BY 4.0, although the authors' repositories have other licences (GPL-3.0, MIT).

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
- Status: not reported to the Storm developers. `scripts/compute_references.py` gets no Storm results from these two JANI files.

### Storm 2.0.0: variables another automaton sets in the same step (`dtn-routing`)

Found on 2026-12-23. In the reliable models of `dtn-routing`, the receiver sets a transient variable `ack` (assignment index 1) and the sender reads it in the same synchronised step (index 2). Storm 2.0.0 gives 0.50725 for `dtn-routing.example-reliable`, and builds 366 states. The authors' result, mcsta (on the Modest and the JANI file) and our own calculation give 0.505. The calculation gives exactly 0.50725 if the acknowledgement is ignored, so Storm seems not to see the new value of `ack`. The unreliable models have no such variable, and Storm agrees there (0.493 and 0.4375).

- No other JANI file of the set reads a transient variable of another automaton this way (all files with assignment indices were checked).
- `STORM_WRONG` in `scripts/qvbs_common.py` keeps the scripts from computing references and characteristics of these two files with Storm. Remove it when a fixed Storm version is used.
- Not reported to the Storm developers yet.

### storm-conv: model types that JANI does not have

Found on 2026-12-22 with Storm 2.0.0. `storm-conv` converts a PRISM interval MDP without a warning to an ordinary MDP with only the lower bounds of the intervals (`[0.2,0.4]` becomes 1/5), which is another model. POMDPs and stochastic games get the model type `undefined`. The submission helper refuses all three and makes UMB files from the PRISM file instead. The PRISM files in the repository contain no interval models.

### mcsta: rewards and reward bounds (AI-generated)

Found while checking the AI-generated models with mcsta v3.1.316:
- It ignores the transition rewards in Storm's JANI files. Do not use it for the reward properties of those DTMCs, CTMCs and MDPs, nor for MAs with rewards on actions.
- It returned 1 for reward-bounded properties (`group-testing` `budget`, `raft-election` `within`).
- Possible bug: for `admission-control.2-10-0.9`, `income_until_loss`, interval iteration returns [337.321, 337.388], but the exact value is 337.398. Not reported yet.

### mcsta: multi-objective properties on UMB files

Found on 2026-12-27. The website offers the multi-objective properties of UMB files in Modest syntax, `multi(…)`, but mcsta cannot check them on these files yet:
- The development version (`2fd25e824`, debug build) supports `multi(…)` and solves it on a Modest model, but stops with an error on every UMB file tried (`consensus.2-2`, `csma.2-2`). The error comes from `MultiObjectiveInfinity.DeterminePotentiallyInfiniteSubProperties`: if the first objective is a reward, a `KeyNotFoundException` for the name of the reward (in `StateSpace.GetRewardMemory`); if it is a probability, the failed assertion `subProperty.ExpectedRewardKey != null`.
- The released version v3.1.315 does not know `multi`: "Use of undefined function".

So the Modest texts of these properties have not been checked with mcsta on a UMB file. Use the PRISM texts with Storm. Not reported yet.

### Other pitfalls (AI-generated)

- PRISM rejects a whole property file if it does not support one of its properties: give it only the property you need.
- PRISM and PRISM-games can run out of memory on UMB files of POMDPs whose PRISM source they solve. Use the PRISM source, or Storm.
- stormpy 2.0.0 crashed (SIGFPE) on some exact builds of models with rates equal to 0.
- For time-bounded properties of MAs, mcsta is much faster than Storm. Long-run averages were solved with Storm only.

## Instances left out during import

These are not errors in the models, but the instances could not be converted on the maintainers' hardware. They can be added again with a larger time or memory limit.

- `safe-nav-game` variants A, B and C (Import): the exact UMB build took more than 30 minutes each. Only variant D (2,592,845 states) is in the set.
- `investors-game.3-40` (Import): out of memory during the exact UMB build.
- `consensus-param` with 4 and 6 processes (Import): storm-pars does not accept undefined constants outside probabilities and rewards.

## Checks that could not cover everything

`scripts/check_bounds.py` (2026-11-11, limits 300 s and 4 GB per instance) built 594 JANI instances of at most 2 million states with `storm --explchecks`. 389 passed; no instance has an out-of-bounds update. Only `boxworld` and `zenotravel.10-5-3` failed because of a model error (above). Not covered:
- 103 timeouts and 93 out-of-memory kills (reported as "exit code 9" in `reports/bounds-check-report.md`), and the 130 instances known to have more than 2 million states. To repeat on the server.
- `polling-system` and `reentrant-queues`: Storm does not support their `nondet-selection` feature.
- `rectangle-tireworld.30`: its JANI file is gzip-compressed, which Storm cannot read directly.
- PTAs (37 instances): Storm cannot build them.

Characteristics of PTAs (2026-12-09) come from their digital-clocks MDPs. Not covered:
- `csma-pta`, `csma_abst-pta`, `repudiation_honest` and `repudiation_malicious` (15 instances): they have strict clock comparisons ("open clock constraints"), for which digital clocks are not correct, so `moconv` does not translate them.
- `firewire-pta` (6 instances, 4.4 million states and more), `wlan-large.2` (3.3 million) and `brp-pta.64-12-32-256` (57 million): not run yet, for the server. `wlan-large.jani` declares the JANI type `sta` (above), which `moconv` may not translate.

## Resolved

### `wlan-mec`: results of `wlan-mec.1` filed under instance 2-0 (Import, fixed 2026-12-08)

`wlan-mec.1.prism` says `// this means that MAX_BACKOFF IS 2` (the same comment as in `wlan-mec.2.prism`), but sets `MAX_BACKOFF = 1` and has no `mecs` module. The sources named this file's instance "2-0", and the imports filed their results under `wlan-mec.2-0`: the certified `cost_min` and `time_min` of the reachcert artifact (computed with `storm --prism wlan-mec.1.prism`), and the FM 2026 artifact's `multi_pos` front (7625, 1325) (computed with `wlan-mec.1.jani`; replaced on 2026-12-06). This made it look as if the FM 2026 artifact and Storm 2.0.0 disagreed on 2-0. The Practitioner's Guide artifact also listed `wlan-mec.1.jani` with MAX_BACKOFF 2 (`reports/import-pguide-report.md`), so its `cost_min` and `time_min` for 2-0 (replaced by the certified ones on 2-0 on 2026-12-03) probably came from file 1 as well. The certified results now belong to `wlan-mec.1-0` (they replace its Gold results of the same values, and the run `Storm.exact.1-0.2026-12-03.json` that computed them was removed), and `wlan-mec.2-0` has no `cost_min` and `time_min` results until they are computed on its own file. The other files' comments match their `MAX_BACKOFF`.

### `sms`: Boolean parameter written as "1false"/"1true" (QVBS 1.0, fixed 2026-12-01)

For the instances with A = 10, 11 and 12, QVBS 1.0 gave the Boolean parameter R as the strings "1false" and "1true" (the JANI files and their names were right). R is now false/true, and the instance ids changed from `sms.10-1false` to `sms.10-false` and so on (model version 2).

### `repudiation_malicious`: wrong reference value for `eventually` (QVBS 1.0, fixed 2026-11-30)

QVBS 1.0 recorded [0.001072402434, 0.001072402634] for `eventually` at T=20. The PRISM run it comes from (`PRISM.20.eventually.2020-02-29.json`) computed [0.10565798458017008, 0.10565798500782994] (the final bounds in its log), which also matches the comment in the PRISM property file (0.105658) and is just above the time-bounded value for T=20, as it must be. The reference result now has the bounds from the log.

### Tool runs linked to the wrong reference results, or to none (QVBS 1.0, fixed 2026-11-30)

The migration linked each reference result to the first run of the same tool, so 6 results pointed to a run that did not compute them (`cluster` ×2, `majority`, `mapk_cascade`, `speed-ind`, `tireworld`), with that run's command and date. Seven runs could not be linked to a single instance because they leave a time bound unset. All reference results are now linked by value: the 6 point to the run whose output is the value, and the runs without a time bound (`dpm` 4-4, 4-6, 4-8 and `erlang` 5000-100) are the reference runs of the instances whose values they computed. Runs that computed no reference result, including the other unlinked ones, were removed (only reference runs are stored).
