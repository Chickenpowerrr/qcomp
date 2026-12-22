# Known issues

Problems found in the models of the benchmark set that are not fixed yet. This file is maintained by hand: add an entry when a check or a user finds a problem, and remove it (or move it to "Resolved") when a new model version fixes it. Fixing a model file means a new model version with a `version-history` entry.

Each entry says where the problem comes from:
- **QVBS 1**: the problem was already in the benchmark set before the QVBS 2 rework (`benchmarks/`), and was carried over unchanged.
- **Import**: the problem is in a source that was imported during the rework.

The generated reports have the raw output of the checks: `reports/migration-report.md`, `reports/characteristics-report.md`, `reports/bounds-check-report.md`, `reports/convert-prism-report.md` and the `reports/import-*-report.md` files.

## Model errors

### `boxworld`: probabilities do not sum to 1 (QVBS 1)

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

### `zenotravel`: rounded probabilities, one edge does not sum to 1 (QVBS 1)

Like `boxworld`, converted from PPDDL with ppddl2jani in 2018. The PPDDL source uses the exact probability 1/15 (zooming), which the JANI files write as 0.0666667 (with 0.9333333 for the other branch): those edges sum to 1, but the probability differs from the source by about 3·10⁻⁸. In `zenotravel.10-5-3.jani`, one edge has 0.0666667 and 0.93333333 (an extra digit), which sums to 1.00000003; Storm rejects that file with `--explchecks` ("Probabilities do not sum to one for edge").

- Found by `scripts/check_bounds.py` on 2026-11-11.
- Fix: write `1/15` and `14/15` as JANI expressions in all four files, in a new model version. The reference results were computed on the rounded model.
- Status: not fixed yet.

### `pacman-lra`: probabilities written as 0.27999999999999997 (Import)

The QComp 2023 long-run average copy of `pacman` writes the ghost-move probability 0.28 as `0.27999999999999997` in two commands (`g0` and `g1`, when the ghost is at x=3, y=4 facing direction 2), so those branches sum to 0.99999999999999997 instead of 1; it also renames the label `Crash` to `crash`. Otherwise it is `pacman` plus a reward structure. Its exact long-run average results belong to this slightly different model, so it stays a separate model in the `pacman` family.

- Found when comparing the LRA copies with their base models on 2026-11-30.
- Fix: write 0.28, then add its property to `pacman` like the other LRA copies (a `pacman.lra.jani` sibling) and recompute the results.
- Status: not fixed yet.

## Data inconsistencies

### Models added in the rework have no submitter, and their authors were not checked (Import)

The 65 models that are not in QVBS 1 were added during the QVBS 2 rework, but their `submitter` field named someone from the source the model came from: an author of the model, the maintainer of the collection, or the organiser of the QComp 2023 category. Those people did not submit the models to QVBS. For example, `refuel-pomdp` listed Alexander Bork as submitter (and as its only author), but the model was imported from the QComp 2023 POMDP category (https://github.com/moves-rwth/pomdp-collection) during the rework. The `authors` fields were filled in from the same sources and were wrong in the same way for many models.

| Origin (first `version-history` entry) | Submitter until 2026-12-08 | Models |
|---|---|---|
| Imported from the QComp 2023 POMDP category | Alexander Bork | `grid-avoid-pomdp`, `grid-pomdp`, `refuel-pomdp` |
| Imported from the QComp 2023 stochastic games category | Tobias Meggendorfer | `avoid-game`, `bigmec-game`, `dice-game`, `hallway-human-game`, `investors-game`, `manymecs-game`, `safe-nav-game` |
| Imported from the QComp 2023 LRA category | Kush Grover | `busy-ring`, `cs-nfail`, `investor`, `larger-grid`, `mer-lra`, `pacman-lra`, `sensors`, `virus` |
| Imported from the parametric Markov model collection | Sebastian Junges | `brp-param`, `consensus-param`, `crowds-param`, `csma-param`, `egl-param`, `herman-param`, `hotel-room`, `nand-param`, `routing`, `zeroconf-param` |
| Imported from the multi-objective SMC artifact | Mark van Wijk | `breakable-bottles`, `deep-sea-treasure`, `deep-sea-treasure-probabilistic`, `fruit-tree-2`, `fruit-tree-6`, `puddle-world-barto-big`, `puddle-world-barto-small`, `puddle-world-hansen`, `puddle-world-ring`, `puddle-world-river`, `puddle-world-tiny` |
| "Initial version." | Tim Quatmann | `airport-mdp`, `avoid-mdp`, `bigmec`, `consensus-mec`, `evade-mdp`, `intercept-mdp`, `manymecs`, `mer`, `obstacle-mdp`, `random-grid`, `refuel-mdp` |
| "Initial version." | Sebastian Junges | `airportA`, `airportB`, `evadeI`, `evadeV`, `refuelA`, `refuelB` |
| "Initial version." | Mark van Wijk | `care-home`, `client-server`, `human-uav`, `mars-rover`, `network-virus`, `sensor-network`, `team-formation` |
| "Initial version." | Michaela Klauck | `wlan-mec` |
| no `version-history` | "?" | `sensor` (authors "?" too) |

The 78 models from QVBS 1 keep the submitter and authors recorded in QVBS 1. Files added to them during the rework (for example `*.multi.jani` siblings and UMB files) do not record who added them.

- Found by the maintainers on 2026-12-07.
- Done on 2026-12-08: the submitter of all 65 models is now `null` ("unclaimed"). The model page says "No one yet" and links to "Claiming a model" on the contributing page, where the person who made a model or maintains its collection can become its submitter. Searching the overview for "unclaimed" lists these models.
- Done on 2026-12-10: the 11 models from the multi-objective SMC artifact name Mark van Wijk as submitter again; the 28 imported from QComp 2023 (POMDP, stochastic games, LRA) and the parametric Markov model collection name Claude Opus 5.5, which imported them; the 18 from the Practitioner's Guide and the 8 "Initial version." models added to `benchmarks/` on master in November 2025 (`care-home`, `client-server`, `human-uav`, `mars-rover`, `network-virus`, `sensor-network`, `team-formation`, `wlan-mec`) stay unclaimed.
- Done on 2026-12-11: the contributing page no longer has a "Claiming a model" section, and the model page no longer links to it; an unclaimed model just says "No one yet".
- Done on 2026-12-22: the 28 models that named Claude Opus 5.5 as submitter now name Mark van Wijk, with Claude Opus 5.5 in `ai-assistance` (`submission`). The 7 regression models and the 11 regression tests were changed in the same way.
- Done on 2026-12-22: the authors of `sensor` ("?" before) are those of the paper in its `source`, as for `sensor-network`, which has the same PRISM model; its submitter is Mark van Wijk.
- Done on 2026-12-22: the authors of all 65 models were compared with the model files, the papers they cite and the collections they come from, and corrected in 29 models. Most had named the maintainer of the collection or the organiser of the category. The rule is as for `sensor`: the authors are those of the paper that introduced the model. Descriptions, parameters and properties were filled in as well, which `ai-assistance` (`submission`) states. This only changed metadata, so the model versions are the same.
- `cs-nfail`, `mer-lra`, `sensors` and `client-server` are the files of the CAV 2012 artifact of Komuravelli et al. (http://www.cs.cmu.edu/~akomurav/projects/agar/AGAR.html), up to reward structures, comments and an open constant. The Mars rover case study first appeared in a paper by Feng, Kwiatkowska and Parker (FASE 2011): they are the authors of `mer`, but are not listed for `mer-lra`, whose description cites them.
- Done on 2026-12-22: the 25 models that were still unclaimed name Mark van Wijk as submitter, with Claude Opus 5.6 in `ai-assistance` (`submission`). No model is unclaimed any more.
- Done on 2026-12-22: the `source` of these models is the paper that introduced the model instead of a GitHub repository, a Zenodo artifact or a paper that only used it; the old links are in `references`. The parametric models have the same `source` as the model they are based on. The gridworlds (`avoid-mdp`, `evade-mdp`, `intercept-mdp`, `obstacle-mdp`, `refuel-mdp`, `refuel-pomdp`) come from "Enforcing Almost-Sure Reachability in POMDPs" (CAV 2021), so their authors are those of that paper.
- `dice-game` was added to PRISM-games by David Parker on 2012-03-20 (commit a25d5e09) and is therefore listed as its author. No paper presents it, so its `source` is the file in the PRISM-games repository.
- Still open: `random-grid` was listed as coming from gridworld-by-storm, but it is not in the current version of that repository, so its author is not confirmed. Its `source` is the revised practitioner's guide, whose artifact has the model; the text of that paper was not accessible to check. The authors of `busy-ring` and `larger-grid` are those of the Mungojerrie tool paper, since the example files name nobody. The last two parameters of the Premise models (`airportA`, `airportB`, `evadeI`, `evadeV`, `refuelA`, `refuelB`) are explained from the file names only.
- Status: submitters set; authors and sources checked, with the open points above.

### State counts of QVBS 1 that differ from Storm 2.0 (QVBS 1)

For 29 instances, the state count recorded in QVBS 1 (tool "Storm") differs from the number of states Storm 2.0.0 builds from the same JANI file with `--buildfull`. The largest differences:

| Instance | Storm 2.0.0 | QVBS 1 |
|---|---|---|
| `hecs.false-1-1` | 5,155,917 | 42,773 |
| `tireworld.25` | 819,150 | 196,560 |
| `tireworld.35` | 18,350,010 | 9,174,970 |
| `flexible-manufacturing.9-1` | 107,670 | 315,887 |
| `dpm.6-6-5` | 12,353,145 | 10,537,989 |
| `crowds.6-15` | 2,464,168 | 2,341,309 |

The others are in `blocksworld`, `cdrive`, `crowds`, `dpm`, `elevators`, `exploding-blocksworld` and `ftwc`; the full list is in `reports/characteristics-report.md` ("State counts that differ from earlier Storm entries").

- The cause has not been investigated. Possible causes: QVBS 1 counted states of a model built for a specific property (Storm then cuts the state space), built from the original PRISM file instead of the JANI file, or used an older Storm with different semantics. An instance with a 100× difference (`hecs.false-1-1`) may also have wrong parameter values in QVBS 1.
- Both counts are kept as separate `characteristics` entries of the instance: the QVBS 1 entry (tool "Storm", no version) and the computed entry (stormpy 2.0.0).

### PTA state counts depend on the digital-clocks translation (QVBS 1)

Since 2026-12-09 the characteristics of a PTA are those of its digital-clocks MDP, made by `moconv` (Modest Toolset v3.1.315) and built by Storm 2.0.0 (DESIGN.md, "Characteristics"). Its state counts differ from the ones QVBS 1 recorded for mcsta, which explored the digital-clocks semantics itself:

| Instance | `moconv` + Storm 2.0.0 | QVBS 1, mcsta | QVBS 1, Storm |
|---|---|---|---|
| `zeroconf-pta.*` (3) | 519 | 498 | |
| `firewire_abst-pta.30-*` (5) | 7,691 | 6,020 | |
| `firewire_abst-pta.360-*` (5) | 9,341 | 7,670 | |
| `brp-pta.16-2-1-64` | 3,987 | 3,959 | 3,987 |

- The cause has not been investigated. Possible causes: the translation adds variables (`moconv` adds `global_time_reward` and `time`), or mcsta reduces the state space while exploring (e.g. by merging states or leaving out ones with only urgent steps).
- All counts are kept as separate `characteristics` entries, so neither is lost; the computed entry says which translation it describes.

### `wlan-large`: JANI type differs from the model type (QVBS 1)

`wlan-large.jani` (and its sibling `wlan-large.multi.jani`) declare the JANI type `sta`, while QVBS 1 lists the model as a `pta`. The model has formalism `pta` in QVBS 2. Either the JANI type should be `pta`, or the model uses something that a PTA does not allow.

### `csma_abst-pta`: version-history entry without a version (QVBS 1)

The `version-history` entry of 2021-02-17 has no version number. The migration set it to 2.

### `repudiation_malicious`: unknown CPU (QVBS 1)

The runs `PRISM.20.deadline.2020-02-29.json` and `PRISM.20.eventually.2020-02-29.json` use the CPU "Intel Core i7-920", which is not in `cpu-data.json`, so their times cannot be compared with other runs.

### `wlan-mec`: multi-objective fronts below the single-objective minima (Import)

The multi-objective property `multi_pos` (from the FM 2026 artifact, https://doi.org/10.5281/zenodo.18604532) asks for the tradeoff between `cost_min` and `time_min`: both minimise an expected reward until both stations have sent (`F ((s1 = 12) & (s2 = 12))`). The reference values are:

| Instance | `cost_min` | `time_min` | `multi_pos` |
|---|---|---|---|
| `wlan-mec.1-0` | 7625 (certified) | 1325 (certified) | (7625, 1325), exact |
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
- To decide: which semantics the property means. Under the infinite semantics (the one of `cost_min` and `time_min`) the front is (7625, 1325), and mcsta would reject the property, because the goal might not be reached; under the cumulative semantics it is (0, 0). Also open: whether `wlan-mec.1` should get the `mecs` module like the other files.
- `wlan-mec.2-0` has no stored reference result for `cost_min` and `time_min` yet: `python qvbs/scripts/compute_references.py --instances wlan-mec.2-0 --properties cost_min,time_min` computes them (exact).
- Status: not resolved; the exact results are kept as reference results for now. Part of the broader question in "Semantics of expected rewards and multi-objective queries" below.

## Open questions

### Semantics of expected rewards and multi-objective queries (to discuss)

The benchmark set gives one reference value per property, but tools and papers do not agree on what some properties mean. At some point the maintainers should discuss what QVBS does about this: for example, fix one semantics per property type and document it, record the semantics a reference result was computed under, or allow several reference values for one property, one per semantics.

Our FM 2026 paper (A. Hartmanns, T. Quatmann, M. van Wijk: Tools and Algorithms for Sound Multi-Objective Probabilistic Model Checking, FM 2026, LNCS 16556, pp. 189–210, https://doi.org/10.1007/978-3-032-26204-2_10; artifact https://doi.org/10.5281/zenodo.18604532) discusses these differences in Sect. 3.1:

- **Reachability rewards (single objective).** Under the *cumulative* semantics, a path collects reward until it reaches the goal, and a path that never reaches the goal collects its total reward. Under the *infinite* semantics, a path that never reaches the goal gets reward ∞. Most tools, including mcsta and Storm, use the infinite semantics for single-objective properties.
- **Reachability rewards in multi-objective properties.** Multi-objective algorithms typically need all values to be finite, so the infinite semantics does not work there. mcsta keeps the infinite semantics but rejects reachability rewards whose goal might not be reached; Storm uses the cumulative semantics, so a property φ and multi(φ) can have different values. The paper's introduction notes that QComp 2023 found inconsistent results between multi-objective tools, and that besides bugs these came from tools using different semantics when infinite rewards are involved.
- **Infinite total rewards in multi-objective properties.** The paper lists five options from the literature: (1) reject the model if some strategy gives an infinite reward for some property (PRISM, EPMC, mcsta); (2) reject it only if a strategy that satisfies all constraints does (typical for LP solvers); (3) only consider strategies with finite rewards for all properties (Storm, with a warning); (4) only consider strategies that are not infinitely good; (5) consider all strategies. Options 3 and 4 can give different results than option 5 (the paper's Table 1).
- Consequences: reference values can only be compared with a tool's result under the same semantics; cross-validation and the "disagreement" check in `scripts/compute_references.py` may report differences that are really differences in semantics; and the property descriptions (and perhaps the property types) should say which semantics is meant.
- Status: to discuss; nothing is changed yet.

## Tool problems

Problems of the tools used to compute reference results, which leave properties without a result.

### Storm 2.0.0 crashes on `fruit-tree-6` Pareto queries in exact mode

Storm with `--exact` (as run by `scripts/compute_references.py --multi-objective`) on `fruit-tree-6.jani`, property `pareto`, terminates with "An unexpected exception occurred and caused Storm to terminate. The message of this exception is: boost::bad_any_cast: failed conversion using boost::any_cast" (exit code 2), for `fruit-tree-6.7` and `fruit-tree-6.14`.

- Found in the `--multi-objective` server run of 2026-12-04 (`reports/references-failures.json`, variant `exact`).
- The cause has not been investigated (no smaller reproduction yet); it may be worth reporting to the Storm developers.
- Status: the two properties keep only their claimed (Bronze) front; they have no exact result.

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

### `sms`: Boolean parameter written as "1false"/"1true" (QVBS 1, fixed 2026-12-01)

For the instances with A = 10, 11 and 12, QVBS 1 gave the Boolean parameter R as the strings "1false" and "1true" (the JANI files and their names were right). R is now false/true, and the instance ids changed from `sms.10-1false` to `sms.10-false` and so on (model version 2).

### `repudiation_malicious`: wrong reference value for `eventually` (QVBS 1, fixed 2026-11-30)

QVBS 1 recorded [0.001072402434, 0.001072402634] for `eventually` at T=20. The PRISM run it comes from (`PRISM.20.eventually.2020-02-29.json`) computed [0.10565798458017008, 0.10565798500782994] (the final bounds in its log), which also matches the comment in the PRISM property file (0.105658) and is just above the time-bounded value for T=20, as it must be. The reference result now has the bounds from the log.

### Tool runs linked to the wrong reference results, or to none (QVBS 1, fixed 2026-11-30)

The migration linked each reference result to the first run of the same tool, so 6 results pointed to a run that did not compute them (`cluster` ×2, `majority`, `mapk_cascade`, `speed-ind`, `tireworld`), with that run's command and date. Seven runs could not be linked to a single instance because they leave a time bound unset. All reference results are now linked by value: the 6 point to the run whose output is the value, and the runs without a time bound (`dpm` 4-4, 4-6, 4-8 and `erlang` 5000-100) are the reference runs of the instances whose values they computed. Runs that computed no reference result, including the other unlinked ones, were removed (only reference runs are stored).
