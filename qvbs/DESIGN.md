# QVBS 2 design

Status: phase 1 (data model, schemas, migration). Version `2.0.0-dev`.

QVBS 1 (`benchmarks/`) stays online unchanged as a frozen archive, so existing links and tool integrations keep working. QVBS 2 lives in `qvbs/`.

## Goals

- **Easy for tools.** A tool author reads one file, `catalogue.json`, and finds every instance, which files realise it, what a tool must support to read them, and the best known reference result per property.
- **No lock-out.** Model files that need a format or extension (UMB, multi-objective JANI, …) say so in `requires`. Tools skip what they don't support instead of failing on it.
- **Record facts, derive judgements.** Reference results store *how* they were obtained. Confidence medals are computed from that, so the medal scale can change without touching the data.
- **Build-free.** Everything is static files. Scripts are run locally by maintainers and their output is committed. There is no CI or build step.
- **Rich but simple grouping.** One typed group mechanism covers families, suites (including competitions), domains, challenges and languages.

## Layout

```
qvbs/
  VERSION                 release version of the benchmark set
  DESIGN.md               this document
  index.html, contributing.html, site/   the website
  catalogue.json          GENERATED: everything tools and the website need
  cpu-data.json           Passmark ratings of the CPUs named in reference runs (from QVBS 1)
  groups.json             all groups (families, suites, ...)
  reports/                GENERATED reports of the scripts (characteristics, reference results, checks, imports)
  known-issues.md         problems found in models that are not fixed yet (maintained by hand)
  schema/                 JSON Schemas (2020-12) for all files
  models/<id>/
    model.json            metadata, files, instances, reference results
    *.jani, *.umb, ...    model files; original-language files
    results/              reference runs (*.json): the tool runs that computed reference results, and their logs
  scripts/                Python 3 scripts (only dependency: jsonschema; the Storm scripts use Docker)
  submit/                 the submission helper's page, Dockerfile and README (server: scripts/submit_server.py)
```

The one-time import scripts named in this document (`migrate_v1.py`, `import_*.py` except `import_reachcert.py`, `drn_to_umb.py`, `prop_worker.py`) were removed once the imports were done; commit `bbcad9c` has them (e.g. `git show bbcad9c:qvbs/scripts/import_lra.py`). Their reports are in `reports/`.

## Concepts

A **model** (`models/<id>/model.json`) is one benchmark: a system with metadata, parameters and properties. Its `formalism` is one of the JANI model types (`dtmc ctmc mdp ctmdp ma pta sta ha pha sha`) or `pomdp`, `tsg` (turn-based stochastic games), `imdp` (interval MDPs), `pdtmc` and `pmdp` (parametric DTMCs and MDPs). The names follow the UMB specification where it has one (`tsg`, `imdp`); parametric models, which UMB does not cover, get a `p` in front of the base type in the same way.

Its `submitter` is the person who answers questions about the model and reviews updates to it. It is `null` for the 65 models added during the rework from other collections, competitions and artifacts: none of them was submitted by a person who maintains it. The model page shows "No one yet" with a link to "Claiming a model" in `contributing.html`, the catalogue marks these models with `"unclaimed": true`, and searching the overview for "unclaimed" lists them. New models always need a submitter (the submission helper requires one).

Tools read only two formats: **JANI** for symbolic models and **UMB** for explicit-state models. Everything else (PRISM, PRISM-games, Modest, DRN, …) is a *source*: it is kept in the model folder and listed in the `original` of the JANI or UMB file made from it, with a `conversion` record. Formalisms that JANI cannot express (POMDPs, games) come as UMB files, one per instance. Parametric models are JANI files whose symbolic parameters are undefined constants.

A **file** entry describes one file that realises (part of) the model:

| field | meaning |
|---|---|
| `file` *or* `link` | a file in the model folder, or `{url, sha256?, size?, description?}` for a file hosted elsewhere (e.g. Zenodo) |
| `format` | `jani`, `umb` or `other` |
| `compression` | `gzip` if the file must be unpacked first |
| `requires` | what a tool must support: `jani`, `jani:<feature>` for each entry of the JANI `features` array, `umb`, … |
| `properties` | which of the model's properties the file contains |
| `property-files` | `[{file, language}]`: separate property files, for UMB files (which have no properties). `language` is `prism`, `modest` or `jani`. Several languages may be given for the same properties; a tool needs to read only one. |
| `file-parameter-values` | parameters hard-coded in this file |
| `derived-from` | the file this one was generated from |
| `original`, `conversion` | the original-language files and how this file was converted from them. `conversion` has the `tool` and `version`, the exact `command` line (run in the model's folder), its `inputs` (files of the model's folder), the `environment` it ran in (e.g. a Docker image), and the `check` command whose output was compared to verify the result. The website shows these with the *How generated* button next to the file. |

An **instance** is one fully parameterised model: `{id, parameters, files, characteristics, reference-results}`.
- Its id is `<model>.<value>-<value>-…`, with values in parameter declaration order (the QVBS 1 file-naming convention), e.g. `brp.16-2`. Ids are stable and can be cited in papers.
- An instance lists every file that realises it. A JANI file with open parameters serves many instances; a UMB file serves exactly one.
- Reference results belong to the instance, not to a file, so a JANI instance and its UMB export share them.

A **reference run** (`results/*.json`) records the tool execution that computed reference results: tool, system, command, time, memory, outputs. The format is unchanged from QVBS 1 (`schema/run.schema.json`). `model.json` → `runs` maps each run to its instance, and each reference result names its run in `run`. Only reference runs are stored: `validate.py` rejects a run that no reference result names. Runs that only measured performance (most QVBS 1 runs) were removed on 2026-11-30; they remain in the Git history and in the frozen QVBS 1.

## Several files per model

**Multi-objective and other extensions.** Multi-objective properties go into a sibling file, e.g. `foo.multi.jani` with `derived-from: "foo.jani"` and `requires: ["jani", "jani:multi-objective-properties"]`. Tools without the extension keep using `foo.jani`.
- `validate.py` checks that the *model part* of the two JANI files is identical: everything except `properties`, `features` and `metadata`. The copies cannot drift apart. The derived file may also add transient variables (reward structures that only its extra properties use) with their values in locations: they do not change the state space, so the original properties keep their values.
- **Long-run averages** are core JANI (`Smin`/`Smax`), but a PRISM state reward is converted with the feature `state-exit-rewards`. So where a long-run average property needs a new reward structure, it goes into a sibling `foo.lra.jani` (`derived-from: "foo.jani"`, requiring `jani:state-exit-rewards`) that holds the original properties too. The QComp 2023 LRA copies of `ij`, `pnueli-zuck`, `rabin` and `zeroconf` were merged into their models this way, and the one of `eajs`, whose reward already existed, as a property of `eajs.2.jani` (2026-11-30). Each merge was checked with Storm (exact): the same state space and the same values for all original properties, and the QComp 2023 long-run average values. `mer-lra` (a generalised model with more users and other probabilities) and `pacman-lra` (slightly different probabilities, see `known-issues.md`) stay separate models.
- Multi-objective properties are declared in `model.json` with type `multi-objective` (or `pareto`) and an `objectives` list naming the single-objective properties they combine.
- In the JANI file they use the format Storm reads and writes. The file declares the feature `multi-objective-properties`. The property is a filter over the initial states whose value is `{"op": "Multi", "type": "tradeoff", "properties": [{"exp": <Pmax/Pmin/Emax/Emin/Smax/Smin expression>, "opt": "max"|"min"}, …]}`. An objective is either optimised (`opt`) or a constraint: a comparison with a bound, e.g. `{"exp": {"op": "≥", "left": <Pmax expression>, "right": 1}}`. With two or more optimised objectives the property asks for a Pareto front, with one for that objective's optimum under the constraints (numerical query), with none whether the constraints can be met (achievability). See "Property shapes".
- Reference results are Pareto curves (`{"points": [[…], …]}`, one coordinate per objective in the order of `objectives`), numbers for numerical queries and Booleans for achievability queries.
- The multi-objective properties come from the benchmark set of *Tools and Algorithms for Sound Multi-Objective Probabilistic Model Checking* (FM 2026, https://doi.org/10.5281/zenodo.18604532), imported by `import_fm26.py` (report: `reports/import-fm26-report.md`).
  - For many existing models, the artifact re-converted the model with extra reward structures that its properties use. There, the `.multi.jani` file is the artifact's file, without `derived-from`, and its note says the model part differs.
  - Reference results are the results of Storm's most precise sound run in the paper's logs: Pareto points, or true/false and numbers for achievability and numerical queries. They are Silver, with the run's precision.

**UMB / explicit-state models.** These are added only where useful, not for every model.
- *Alongside JANI*: a UMB export of selected instances. It is a file entry with `format: "umb"`, `derived-from` the JANI file, a `conversion` record and `file-parameter-values` fixing all parameters, listed in the `files` of its one instance.
  - `compute_characteristics.py --umb` exports them for every analysed instance that is built from a plain JANI file and has no UMB file yet: `storm --jani … --exact --buildfull --exportbuild <instance id>.umb --compression xz`. They have exact values and are compressed with xz, which the UMB specification allows next to gzip and makes the files about 2.5 times smaller than gzip. Each file is read back and kept only if Storm reads the same numbers of states and branches as the characteristics, and if it is smaller than 100 MB (`--umb-max-size`), GitHub's limit per file. Files that are not kept are listed in `reports/characteristics-report.md`.
  - They contain only the model (with its rewards and atomic propositions, i.e. labels), not the properties: the JANI properties refer to model variables, and Storm can only check properties over labels on a UMB file. Their `properties` list is empty, so tools see that the reference results cannot be checked on them.
  - Parametric models and Markov automata are not exported. The Storm command line reduces a Markov automaton before exporting it (e.g. `cabinets.2-2-false`: 198,660 states built, 35,723 in the UMB file), so the file would not be the model the characteristics describe.
- *Translations*: a UMB file of an instance translated into another formalism, because UMB cannot represent the model itself. So far these are the digital-clocks MDPs of PTAs (since 2026-12-09), `<instance id>.dc.umb`, made by `compute_characteristics.py` (see "Characteristics").
  - The file entry is like a UMB export (`derived-from` the JANI file, a `conversion` record, `file-parameter-values` fixing all parameters, empty `properties`) and has `"translation": {"method": "digital-clocks", "formalism": "mdp"}`. `catalogue.json` copies the field.
  - It is not the model: a tool that reads it solves the translation, not the PTA. So the website leaves translations out of the Formats & extensions filter and the presets (PRISM, which selects PTAs and UMB, does not count them as PTA support), and offers them as "MDP ⤓", not "UMB ⤓".
  - `validate.py` requires the `translation` field on every UMB file of a timed model (PTA, STA, hybrid models), and rejects a translation into the model's own formalism or without `derived-from`.
- *UMB only*: a model with no JANI file at all (e.g. extracted from an industrial tool or learned from data). Parameters are usually empty, with one instance per file.
  - Properties are defined in `property-files` over the labels and rewards stored in the UMB file.
  - Provide them in as many languages as practical, at least PRISM and Modest property syntax where possible, each defining the same property names. Tools pick a language they support.
  - `validate.py` rejects a UMB file that lists properties but has no property file.
- *DRN originals*: DRN is Storm's own explicit-state format, so it is treated like PRISM or Modest source files. Tools read the UMB file; the DRN file, kept as `<instance>.drn.gz`, is listed in the UMB file's `original` (language `DRN`), just as `brp.prism` is the original of `brp.jani`.
  - The UMB files have exact rational values. They are converted with `storm --explicit-drn <drn> --exact --exportbuild <umb>` (`drn_to_umb.py`). Each is checked by reading it back with `--exact`: the model information and the exact value of the property must match the DRN file.
  - stormpy 2.0.0 can only write doubles to UMB, and doubles are not enough. In `airportA.7-400-40-2-100`, a probability of about 10⁻³¹³ underflows, a transition is lost and the UMB file is invalid.
  - Example: the six Premise models (`airportA`, …).
- *External hosting*: large files can be a `link`, preferably to Zenodo. `sha256` and `size` are optional but recommended. QVBS scripts never upload anything; maintainers create the external record themselves. `validate.py --check-links` checks that links respond.

## Parametric models, POMDPs and games

**Parametric models** (`pdtmc`, `pmdp`) are JANI files (types `dtmc` and `mdp`) converted from the collection's PRISM files with `storm-conv`.
- Their branch probabilities contain *symbolic* parameters (`kind: "symbolic"`): undefined JANI constants that stay symbols. Open parameters fix the instance (e.g. `N`), as elsewhere; symbolic ones are never set in an instance. `validate.py --deep` checks that every symbolic parameter is an undefined constant of the JANI file.
- A property has a `query` saying what is asked about the symbolic parameters:
  - `solution-function`: the value as a rational function of the parameters.
  - `feasibility`: is there a parameter valuation that meets `threshold` (for pMDPs: the optimal value within the region)?
  - `verification`: does `threshold` hold for all valuations in `region`?
  - `region` maps parameters to `[lower, upper]`; `graph-preserving: true` means only valuations that keep the graph structure count.
- A solution function result is `{"function": "<rational function>"}`. A feasibility result can carry a `witness` valuation.
- Imported by `import_param.py` from the parametric Markov model collection (https://doi.org/10.5281/zenodo.10646479), with results from storm-pars 2.0.0. The queries follow the collection's benchmark runner. Report: `reports/import-param-report.md`.
- Each JANI file is checked with storm-pars on every instance: the same model as the PRISM file (states, choices, branches, rewards, labels), and for pDTMCs the same solution functions. `drone-weather` failed this check (the JANI translation reaches 8 extra states) and was left out.

**POMDPs** (`pomdp`) are exact UMB files, one per instance, exported from the PRISM files (with their `observables` block) by `storm --buildfull --exact --buildchoicelab --exportbuild`. UMB stores the observations; choice labels are kept because storm-pomdp needs them. Optimal values are generally not computable, so reference results are sound bounds `{lower, upper}` (Silver): from storm-pomdp's belief exploration and from the tightest bounds in the QComp 2023 logs (`import_pomdp.py`, https://doi.org/10.5281/zenodo.8215346). The POMDP collection itself has no license yet and was not imported.

**Turn-based stochastic games** (`tsg`, as in the UMB specification; PRISM-games and Storm call them SMGs) are exact UMB files, one per instance, exported from the PRISM-games files. Each state belongs to one player; turn-based games without probabilities (UMB's TG) and concurrent games are not in the set. UMB stores each state's player and the player names, so the rPATL property files (PRISM syntax, e.g. `<<P1>> Pmax=? [F "p1win"]`) still apply.
- Each property has a `coalition`: the players of the rPATL `<<…>>` operator.
- Imported by `import_games.py` from QComp 2023 (https://doi.org/10.5281/zenodo.7831409). Reference results are the competition's tool results: PET (sound, precision 10⁻⁶, Silver), PRISM-games interval iteration (Silver) and value iteration (unsound: no medal). Report: `reports/import-games-report.md`.
- The UMB files are checked structurally only (read back: same states, choices, labels and players). Storm 2.0.0 cannot check these game properties, so no values were compared.

The conversions are done by `scripts/convert_prism.py` (worker `prism_convert.py`), which the three import scripts called; report: `reports/convert-prism-report.md`. Every `conversion` record of these files (and of the DRN-to-UMB files of the Practitioner's Guide) has the command exactly as it was run, with its inputs, the Docker image `movesrwth/stormpy:2.0.0` and the check command. Rerunning the recorded command reproduces the stored UMB file: for three samples (DRN, PRISM POMDP and PRISM-games) all model data was byte-identical, only the creation date in `index.json` differs. Large UMB files (up to about 30 MB, gzip-compressed by Storm) are candidates for external hosting.

## Property shapes

The `type` of a property is one string from the QVBS 1 vocabulary: `prob-reach`, `exp-reward-time-bounded`, `multi-objective`, …. It is too coarse to say what a tool must support. It does not say whether a reward is accumulated until a target or over the whole run, whether a property is compared to a bound, what a multi-objective property asks for, or what its objectives are.

So `build_catalogue.py` gives every property in `catalogue.json` (`models[].properties[]`) a **shape**, derived by `scripts/property_shapes.py` from the property's JANI expression (in the smallest local JANI file that has it). Nothing is typed in by hand, so the shape cannot drift from the files. The fields:

| Field | Values |
|---|---|
| `measure` | `probability`, `expectation`, `long-run`, `ltl`, `multi-objective` |
| `opt` | `min` or `max`; left out for Markov chains, where there is no choice |
| `bounds` | `time`, `step`, `reward`: bounds on the path (probabilities) or on the accumulation (expectations) |
| `horizon` | expectations: `reach` (reachability reward: until a target), `total` (total reward: no target), `cumulative` (cumulative reward: up to a bound), `instant` (instantaneous reward: at an instant) |
| `query` | `value`; `threshold` with a `bound` such as `≥ 7/25`; for multi-objective properties `pareto`, `numerical` or `achievability`; for parametric properties the `query.kind` of model.json (`solution-function`, `feasibility`, `verification`) |
| `objectives` | multi-objective properties: the shape of each objective (measure, opt, bounds, horizon); one with a `bound` is a constraint |
| `source` | `jani`, or `type` for the 17 properties without a JANI file (UMB-only POMDPs, games and MDPs): their shape comes from the type and has no `opt` |

`property_shapes.py` also writes `reports/property-shapes-report.md`, with the number of properties per shape and the **disagreements**: where the shape contradicts the type, the objectives listed in model.json, or the kind of the reference results. The first run (2026-12-03) found 5: `hill-toggle` (`Switching`, `RareEvent`) and `p53` (`RareEvent1–3`) had type `prob-reach-step-bounded` and descriptions saying "steps", but their PRISM and JANI properties are time-bounded (CTMCs, `F<=t`). Read as step bounds, three of them could never hold: each reaction changes a count by 1, and e.g. p53 starts at 70, so it cannot exceed 120 within 5 steps. Version 2 of both models (2026-12-03) has type `prob-reach-time-bounded` and descriptions in time; now there are none. The multi-objective properties all agree with their reference results: 53 ask for a Pareto front, 4 for a number (`client-server` and `network-virus` `quant`, `firewire` `multi_pos`, `wlan-large` `MultiPos`) and 4 for achievability (`qual1`/`qual2` of `client-server` and `network-virus`). The 78 objectives that model.json only describes in words (e.g. "Smax objective") have a shape too, from the JANI file.

The type stays: tools and QVBS 1 use it, and the shape refines it. The website's Property types filter (see "Website") is built on the shapes.

## Reference results and medals

Each reference result records facts:

```json
{
	"property": "p1",
	"value": {"num": "1503…", "den": "3552…", "approx": 0.000423},
	"method": "exact",
	"precision": {"absolute": 1e-6},
	"tool": {"name": "Storm", "version": "1.2.4", "variant": ["exact"], "command": "…"},
	"date": "2018-10-03",
	"run": "results/Storm.exact.16-2.2018-10-03.json"
}
```

`value` can be one of:
- a number or boolean;
- `"∞"` or `"-∞"`;
- an exact rational `{num, den, approx}`, with num/den as **decimal strings** so that no JSON parser loses precision;
- an interval `{lower, upper}`;
- a Pareto curve `{points: [[…], …]}`.

A result can also have a `certificate` (see "Platinum: certified values" below).

`method` is one of `exact`, `interval-safe-rounding`, `interval-float`, `iterative-unsound`, `simulation`, `analytical`, `claimed`, `unknown`.

The **medal** is derived (`qvbs_common.medal_of`):

| medal | when |
|---|---|
| **Platinum** | a `certificate` accepted by a formally verified checker (`"verified": true`), whatever the method. It proves the value for the explicit model the tool built; the model building is unverified code (see "Platinum: certified values"). |
| **Gold** | `exact` arithmetic, or `interval-safe-rounding` (sound with outward rounding). Both share Gold; the method is shown next to the medal. An `exact` result with a `precision` was computed in exact arithmetic but is only an approximation up to that precision, like Storm's multi-objective numbers and Pareto fronts. |
| **Silver** | `interval-float`: sound algorithm (interval iteration, sound VI, …) in floating point without safe rounding. A number is an interval `{lower, upper}`: the bounds the method guarantees, or the value ± its absolute precision, clipped to [0, 1] for probabilities (until 2026-12-04, 478 Silver numbers were stored as a value with a precision; they were converted). True/false and Pareto fronts cannot be intervals and keep the value with its `precision`. |
| **Bronze** | `analytical` or `claimed`: the modeller's claim based on how the model was built |
| none (shown as a red **Missing** badge) | `iterative-unsound` (value iteration with a convergence criterion), `simulation` or `unknown`: the value is kept and shown in the instance details, but the property counts as having no reference result. Properties without any reference result are counted as Missing too. |

Until 2026-12-01, unsound methods were Bronze and claims had a separate "Claimed" badge outside the medal scale. Claims became Bronze because the website should only vouch for values with some guarantee; the 9 unsound values of that time (storm-pars feasibility witnesses, `resource-gathering`, `sms`) now count as missing.

Each property of an instance has **at most one reference result** (`validate.py` checks this), with one run behind it. Of several candidates the best one is kept (`qvbs_common.best_result`): the higher medal, then the tighter value (the smaller interval or precision, else exact; a value without either counts as loose), then the newer one. Until 2026-12-03 a property could have several results, and the catalogue had a `cross-validated` flag for results of different tools that agreed; the 24 properties with two results (QComp 2023 games and POMDPs) kept the best one.

A result with `needs-review` was classified automatically and should be checked by a maintainer.

### Computing reference results

`scripts/compute_references.py` computes reference results with the Storm command line of the pinned image `qvbs-characteristics:2` (Storm 2.0.0):
- **What:** for each instance, the properties of its local JANI files that have no reference result yet that is at least as good as the one the run gives. By default these are exact values, `storm --exact`, method `exact`, Gold. With `--sound` they are sound floating-point values, `storm --sound --precision 1e-6 --absolute`, method `interval-float`, Silver; a number is stored as the interval value ± 10⁻⁶ that the absolute precision guarantees (within [0, 1] for probabilities; `qvbs_common.sound_interval`), true/false and Pareto fronts keep the value with the precision. The sound run is meant for what Storm cannot check exactly, such as time bounds and steady-state properties of CTMCs. An absolute precision of 10⁻⁶ says little about very small values (rare events); there, exact values are needed.
- **Symbolic:** with `--symbolic` they are exact values computed with Storm's symbolic engine, `storm --engine dd --ddlib sylvan --exact`: method `exact` (Gold), tool variant `["exact", "dd"]`. It is meant for instances whose state space is too large to build explicitly but small as a BDD. In a test on 2026-12-04, egl.20-8 (6.6·10¹⁴ states) took 38 s and philosophers-mdp.10 (4.3·10⁸ states) 8 s; beb, bluetooth, consensus and csma built quickly but were not solved within 170 s and 3 GB.
  - Only DTMCs and MDPs, without multi-objective and reward-bounded properties and without long-run averages of MDPs: Storm 2.0.0's dd engine checks none of these (the symbolic run of 2026-12 said so for 8 reward-bounded and 2 long-run reward properties, e.g. after building mars-rover.2-500 for 258 s).
  - No state limit unless `--max-states` is given (explicit runs skip instances known to have more than 10⁸ states).
  - Sylvan gets three quarters of `--memory` (its default is 4 GB) and one thread per core.
  - There is no sound symbolic variant: on MDPs, Storm's dd engine replaces sound methods by plain value iteration ("Selected method is not supported for this solver, switching to value iteration").
- **Skipped:** models that Storm cannot check from JANI (PTAs, STAs, hybrid models, POMDPs and parametric models). Also not run (`UNSUPPORTED` in the script), because Storm only reports them as unsupported after building the model, which can take until the time or memory limit: time-bounded and instantaneous properties of CTMCs and MAs with `--exact` (174 runs of 2026-12 said unsupported, none gave a value; many more reached the limits while building), the dd engine's unsupported properties above, and files that need `nondet-selection`, which Storm cannot read. For a full rerun (`--older-than`) this leaves out 460 of 1595 exact runs, 46 of 613 symbolic and 6 of 1012 sound ones.
- **Multi-objective properties** (since 2026-12-03; before, they were skipped):
  - They are checked with `--multiobjective:precision 1e-6 abs` in both variants, as in the FM 2026 runs. `--multi-objective` selects only them: all Pareto fronts computed by Storm so far are Silver (149, from FM 2026 and 20 earlier `--sound` runs), and a run with `--exact --multi-objective` tries to make them and the other multi-objective results Gold (245 properties on 2026-12-04).
  - The website plots a two-dimensional front with the bound the precision gives: the points are achievable and the true front lies at most the absolute precision beyond them, so it lies between the points and the points moved by the precision in each optimised direction (a dashed line and a shaded band). It needs the objectives' directions; with a precision of 10⁻⁶ the band is mostly within a pixel, which the caption says.
  - Achievability queries give true or false. Numerical queries give a number. Trade-off queries give a Pareto front: the points of Storm's "N Pareto optimal points found:" list, one coordinate per objective, as floats.
  - Numbers and fronts are approximations up to that precision, also with `--exact`. With `--exact` they are computed in exact arithmetic: the points are exactly achievable and the front is within 10⁻⁶ of the true one. They get method `exact` (Gold) with the precision; achievability results get no precision. Storm does not finish with precision 0, even for a model with 272 states.
  - With `--exact`, Storm 2.0.0 cannot check long-run averages or time bounds in Markov automata in multi-objective queries ("Scheduler extraction is not yet implemented for LP based LRA method"). Those properties fail and are left to `--sound`.
  - A new front is compared with the earlier one (`qvbs_common.fronts_agree`): for weight vectors over the objectives (minimised ones negated), the largest weighted sums of the two fronts may differ by at most the sum of their precisions. A larger difference is reported as a disagreement.
- **Runs:** each property of an instance gets a Storm run of its own, so `--timeout` and `--memory` are limits per property; building the state space counts towards them. With `--benchexec`, which is the intended use, BenchExec runs it on cores of its own, limits it and measures time and memory (see "Resources and BenchExec" below).
- **Storage:**
  - A run that computed a value is stored as a reference run in the model's `results/` folder: `Storm.<exact|sound|exact-dd>[.<sibling>].<parameter values>.<property>.<date>.json` in the QVBS 1 format, with Storm's log beside it.
  - The run records the machine as seen in the container: CPU, RAM, and the OS of the image and the host kernel. The submitter comes from the Git configuration, or from `--submitter`.
  - Its values go into the instance's `reference-results` with note `compute_references.py`, and the run goes into `runs`.
  - A new value replaces the property's earlier reference result, whatever its source, unless that one is better (see above). A run is deleted once no result names it.
- **Disagreements and failures:**
  - A value that disagrees with the result it replaces (exact rationals must be equal; otherwise within either precision, at least 10⁻⁶ relative) is listed in `reports/references-report.md`.
  - Properties that failed are listed in `reports/references-failures.json`, per variant: unsupported by the engine, errors (with the line of Storm's output that says why), timeouts and out-of-memory kills. Storm stopping itself for lack of memory counts as out of memory too, e.g. `out of memory (limit 32g): BDD table full` when Sylvan's node table, capped by `--sylvan:maxmem`, cannot grow (blocksworld.14 and .18 in the symbolic run of 2026-12). They are skipped next time unless `--retry-failed` is given, or the instance is named with `--instances`. Timeouts and out-of-memory kills are retried by a run with a larger `--timeout` or `--memory` than they had, so a short test run does not block the real one.
- **Resuming:** each run is saved when it ends. `--older-than D` redoes all properties whose result of this script, or whose failure, is dated before D, including properties that have an equally good reference result from elsewhere. Started with the day a run begins, the same command resumes it.
- **CPU ratings:** a new CPU should be added to `cpu-data.json` with its Passmark ratings (`validate.py` warns until then).

```
python qvbs/scripts/compute_references.py --models brp --dry-run           # what would be computed
python qvbs/scripts/compute_references.py --benchexec --timeout 3600 --memory 32g        # exact values (Gold)
python qvbs/scripts/compute_references.py --sound --benchexec --timeout 3600 --memory 32g  # then sound ones (Silver)
python qvbs/scripts/compute_references.py --symbolic --benchexec --timeout 3600 --memory 32g  # exact, BDDs (Gold)
python qvbs/scripts/compute_references.py --older-than 2026-12-10 --benchexec  # everything again with this Storm, resumable
```

### Platinum: certified values

A result is **Platinum** if a formally verified checker accepted a certificate for its value: its `certificate` has `"checker": {"verified": true}`. **What Platinum proves, and what it does not:** the checker proves the value correct for the *explicit model that the model checker built*. Building that model from the JANI or PRISM file (parsing, the semantics of the modelling language, the target and reward states), exporting it and the certificate, and reading the initial state's value are done by unverified code. A mistake there would affect the other medals in the same way, but Platinum does not exclude it.

`certificate` records the checker (`name`, `version`, `url`, `verified`), the certificate's `format`, and the certificate itself (`file` in the model folder or `link`), or else a `log` link to where the checker's verdict is recorded.

**Since 2026-12-03:** 244 Platinum results from the artifact of *Fixed Point Certificates for Reachability and Expected Rewards in MDPs* (Chatterjee, Quatmann, Schäffeler, Weininger, Winkler, Zilken, TACAS 2025, https://doi.org/10.5281/zenodo.14626585, CC-BY 4.0), imported by `scripts/import_reachcert.py` (report: `reports/import-reachcert-report.md`):
- The artifact ran a modified Storm 1.9.0 with `--exact --certificate` on 447 instances and properties of QComp (MDPs, MAs and PTAs; unbounded reachability probabilities and expected rewards), exported the built model and the certificate, and checked the certificate with the checker `Cert`, whose soundness is proved in Isabelle/HOL and whose code is generated from the proof.
- Imported is the value of each certificate that `Cert` accepted: of exact policy iteration (`ex-pi`, an exact value, 220 results) if there is one, else of rounded interval iteration (`fp-roundii 0.05`, an interval rounded outward to floats, 24 results). The value is from Storm's log of the same run; `Cert` only reports whether the certificate is valid.
- The artifact contains the logs of Storm and `Cert`, not the certificates or the exported models, so the check cannot be repeated from QVBS. `certificate.log` names the log in the archive. The artifact's Storm sources can create them again.
- Storm read the PRISM file in 320 of the 447 runs and the JANI file in the others. The PTAs were checked as digital-clocks translations made for the artifact (`converted_*.jani`, not part of QVBS). Both are model building that Platinum does not cover.
- 218 results replaced a Gold result, with which every value agreed; 26 properties had no reference result. 43 reference runs that no result named any more were removed, as for any replaced result. `Cert` accepted no certificate for 203 of the 447: Storm or `Cert` ran out of time or memory, or `Cert` rejected the certificate (19, all of rounded interval iteration).

Before (until 2026-12-02), `scripts/certify.py` ran Storm 2.0.0 with `--exact --certificate` and `Cert` itself, which gave 61 results Platinum. It needed a separate Docker image and a lot of code to convert models and certificates into the checker's formats, so it was removed; the script, its worker and `Dockerfile.cert` are in commit `8517b18`.

## Groups

`groups.json` defines **kinds** and **groups**. A group id is `<kind>:<name>`, and a group may have a `parent` of the same kind; membership in a group implies membership in its ancestors. A model lists its groups in `model.json` → `groups`; the catalogue adds the ancestors.

| kind | for | examples |
|---|---|---|
| `family` | variants of one system; the model list shows each family as one row that expands to its members | `family:firewire` (5 models), `family:zeroconf` |
| `suite` | where a model comes from or what it is part of: benchmark suites, competitions, papers' benchmark sets | `suite:prism` ⊃ `suite:prism-benchmark-suite`, `suite:prism-case-studies`; `suite:ippc` ⊃ `suite:ippc-2006`, `suite:ippc-2008`; `suite:qcomp` ⊃ `suite:qcomp-2019`, `suite:qcomp-2020`, `suite:qcomp-2023` (⊃ its five categories; `suite:qcomp-2023-parametric` was `suite:parametric-markov-models` until 2026-12-03); `suite:practitioners-set-2024`; `suite:qvbs-1`: the 78 models of QVBS 1 (since 2026-12-03; not for new models) |
| `domain` | application area | `domain:protocol`, `domain:planning`, `domain:biology` |
| `challenge` | what makes it hard | `challenge:rare-event`, `challenge:infinite-state` |
| `language` | original modelling language | `language:prism` ⊃ `language:prism-ma`, `language:prism-inf`, `language:prism-games`; `language:modest` |

New kinds and groups can be added without changing any schema. The website shows each kind as a filter, except families, which group the rows of the model list instead. In a filter, the subgroups of a group (`parent`) are folded under it and shown with its +N button, or when one of them is selected.

Until 2026-11-30 there was a separate kind `collection` for competition and paper sets (QComp 2019 and 2020, the Practitioner's set 2024, the FM 2026 and QEST+FORMATS 2026 sets). It was merged into `suite`, because the two could not be told apart (e.g. `suite:qcomp-2023-multi` was already a suite); the groups keep their names with the prefix `suite:`.

## Characteristics

`instances[].characteristics` is a list, one entry per tool, because counts legitimately differ between tools. For example, mcsta and Storm count Markov-automaton states differently: `erlang.10-10-5` has 29 vs 67 states.

Fields: `states`, `choices`, `branches`, `mean-choices`, `mean-branching`, `initial-states`, `markovian-states`, `sccs`, `max-scc-size`, `bsccs`, `nontrivial-bsccs`, `cyclic-sccs`, `states-in-cyclic-sccs`, `mecs`, `max-mec-size`, `states-in-mecs`, `nontrivial-mecs`, `states-in-nontrivial-mecs`, `exitable-mecs`, `states-in-exitable-mecs`, `min-nonzero-probability`, `max-branching`, `distinct-probabilities`, `mean-branching-entropy`, `max-branching-entropy`, `max-self-loop-probability`, `rewards`, `min-nonzero-reward`, `max-reward`, `reward-ratio`, `reward-ranges`, `rate-ratio`, `bfs-depth`, `mean-distance`, `max-choices`, `nondeterministic-states`, `second-eigenvalue`, `transient-spectral-radius`, `relaxation-time`, `mixing-time`, `observations`, `max-observation-size`, `players`, `parameters`, `parametric-branches`, plus `tool`, `version`, `date`, `note`.

**Computed characteristics.** `scripts/compute_characteristics.py` computes all fields with one pinned Storm version: the Docker image `qvbs-characteristics:2`, which is `movesrwth/stormpy:2.0.0` plus numpy 2.3.4, scipy 1.16.3 and BenchExec 3.37 (`scripts/Dockerfile.characteristics`; build it once with `docker build -t qvbs-characteristics:2 -f qvbs/scripts/Dockerfile.characteristics qvbs/scripts`). `check_bounds.py` uses the same image. It runs `scripts/characteristics_worker.py` in the container once per instance, several at a time, with a time and memory limit. It covers DTMCs, CTMCs, MDPs, MAs, parametric models (built with symbolic parameters), POMDPs, games and, through their digital-clocks MDPs, PTAs.
- **The Modest Toolset** in the image (since 2026-12-09) provides `moconv` for the PTA translation. Its licence (https://www.modestchecker.net/license.html) allows non-commercial academic use but no redistribution, so the Dockerfile downloads the pinned version (v3.1.315-g5c27830737, linux-x64) from the Modest website while the image is built and checks its SHA-256, and the image must not be published. The website keeps only the current release: when it no longer offers the pinned one, pin the new one in the Dockerfile and in `MODEST_VERSION` (`compute_characteristics.py`), and note that the translations made with the old one keep their recorded version. The submission helper's image (`submit/Dockerfile`), which is published, cannot include it either: the helper reports that the Modest Toolset is missing, and the maintainers compute the characteristics of new PTAs.
- Results are added as one entry per instance with `"note": "compute_characteristics.py"`, next to the QVBS 1 state counts, which are kept for comparison.
- Meaning of the fields:
  - The counts follow the UMB terminology: a state has choices and a choice has branches, its probabilistic successors.
  - `choices`: matrix rows, for nondeterministic models only.
  - `branches`: non-zero matrix entries, over all choices (Storm prints this number as "Transitions"). Until 2026-12-03 this field was called `transitions`, and `parametric-branches` was `parametric-transitions`.
  - SCCs are computed on the state graph.
  - Bottom SCCs are given for Markov chains; maximal end components (`mecs`, `max-mec-size`, `states-in-mecs`) for MDPs and MAs.
  - `nontrivial-bsccs`: bottom SCCs with at least 2 states. `cyclic-sccs`, `states-in-cyclic-sccs`: SCCs that the model can leave and that contain a cycle (at least 2 states or a self-loop); cycles outside bottom components are what slow down value iteration (all model types).
  - `nontrivial-mecs`, `states-in-nontrivial-mecs`: MECs with at least 2 states. `exitable-mecs`, `states-in-exitable-mecs`: MECs that some choice leaves (a state of the MEC has a choice outside it; every choice that stays inside belongs to the MEC), so a scheduler can stay forever or leave. Value iteration and interval iteration have to treat exactly these (e.g. by collapsing them); MECs that cannot be left behave like bottom SCCs. The overview's structure filter "Exitable end components" uses this field (and `max-mec-size > 1` for instances analysed before it existed).
  - Probabilities are per choice; CTMC rates are normalised by the exit rate.
  - `rate-ratio`: largest exit rate divided by the smallest (Markovian states only).
  - Rewards, named as in UMB (PRISM: reward structures; Storm: reward models): `rewards` is the number of rewards in the built model. `reward-ranges` lists each one with the smallest and largest non-zero magnitude of its state, choice and branch rewards, their ratio, and whether any reward is negative. The summary fields are the smallest non-zero magnitude (`min-nonzero-reward`) and the largest magnitude (`max-reward`) over all rewards, and the largest ratio within one reward (`reward-ratio`; ratios across rewards would mix units). Rewards that depend on a parameter are left out. The model page shows the per-reward table. Until 2026-12-03 `rewards` was called `reward-models` and `reward-ranges` `reward-structures`. The website labels `rewards` "Reward structures", the term most users know (since 2026-12-08).
  - `mean-branching-entropy`, `max-branching-entropy`: the Shannon entropy −Σ p·log₂ p in bits of each choice's successor distribution (CTMC: of the embedded DTMC), averaged over all choices, and the largest. 0 means deterministic steps.
  - `max-self-loop-probability`: the largest self-loop probability below 1 (CTMC: of the embedded DTMC), 0 if there is none. Close to 1, value iteration makes little progress per step.
  - `bfs-depth`: the longest shortest path from an initial state. `mean-distance`: the mean shortest-path distance from the initial states over all states. In studies of convergence speed on random graphs and small Markov chains, distances (diameter, radius, average distance) and the second eigenvalue predicted the number of iterations, while the number of states hardly did (Huynh 2022, https://purl.utwente.nl/essays/91521; Doychev 2023, https://purl.utwente.nl/essays/94341). The diameter itself is not computed: it needs a search from every state.
  - `max-choices`, `nondeterministic-states`: the most choices of one state, and the number of states with more than one choice (nondeterministic models).
  - `mean-choices` (choices / states, nondeterministic models) and `mean-branching` (branches / choices; Markov chains: branches / states), next to `max-choices` and `max-branching`. They are derived from the size counts (`size_means` in `qvbs_common.py`), so they exist wherever the counts do; they were added to the stored entries from those counts on 2026-12-08, without recomputing.
  - `relaxation-time` (DTMC, CTMC): 1 / (1 − λ₂), in steps, where λ₂ is the largest eigenvalue modulus below 1 of the transition matrix; for CTMCs of the uniformised chain `P = I + Q/q`, with `q` the largest exit rate. The eigenvalue 1 occurs once per bottom SCC, so all its copies are removed first, as are the other roots of unity of periodic bottom SCCs. Large means the transient distribution converges slowly, from any start. It is the standard estimate of the mixing time: t_mix(ε) lies between (t_rel − 1)·ln(1/2ε) and t_rel·ln(1/(ε·π_min)). Until 2026-11-30 λ₂ itself was stored as `second-eigenvalue`; the relaxation time holds the same information in steps and is easier to compare with `mixing-time`. λ₂ is computed per block of the matrix: the spectrum of `P` is the union of the spectra of the bottom SCCs and of the transient block; a bottom SCC with period `d` (found from its graph) has exactly `d` eigenvalues of modulus 1, and the transient block has none. So it is the maximum of the transient spectral radius and each bottom SCC's (`d`+1)-th largest eigenvalue modulus, and 0 (relaxation time 1) if there is no such eigenvalue (e.g. a chain whose bottom SCCs are absorbing states and whose transient states are acyclic).
  - `transient-spectral-radius` (DTMC, CTMC): the spectral radius of the same matrix restricted to the states outside bottom SCCs. Value iteration for reachability shrinks its error by roughly this factor per iteration, so about `ln ε / ln ρ` iterations are needed for precision ε. It is 0 when the transient states are acyclic (value iteration is then exact after `bfs-depth` steps).
  - `mixing-time` (DTMC, CTMC): the number of steps (CTMC: of the uniformised chain) until the distribution from the initial states (uniform over them) is within total variation distance ε = 10⁻⁶ of its limit, measured as in Doychev 2023 but with a smaller ε. The limit is computed per bottom SCC: the probability of reaching it (a sparse linear system over the transient states) times its stationary distribution. It is left out above 200,000 states (`--mixing-limit`), when the iteration exceeds 10⁶ steps or 2·10⁹ matrix entries, when the whole computation (the linear systems included) takes more than 300 s (`--mixing-budget`), or when a periodic bottom SCC is reached (the distribution then oscillates).
  - Periods of bottom SCCs are determined on the uniformised chain, including the self-loops that uniformisation adds (until 2026-11-30 they were taken from the CTMC's rate graph, which could make an aperiodic uniformised block look periodic and remove too many eigenvalues; CTMC values were recomputed).
  - The spectral fields are computed with scipy (dense eigenvalues for blocks up to 1,500 states, ARPACK above), up to 500,000 states (`--spectral-limit` of the worker). They are left out if ARPACK does not converge, if the computation takes more than 600 s (`--spectral-budget`), or if λ₂ or the spectral radius is within 10⁻¹² of 1: floating point cannot tell it apart from 1. Example: for `haddad-monmege` the exact λ₂ is 1 − (2/3)·2⁻ᴺ, which is computed for N = 20 (relaxation time 1.57·10⁶) but left out for N = 100 and 300. Both computations run in a child process that the worker stops when its budget runs out: a direct sparse solve or ARPACK cannot be interrupted otherwise, and before 2026-12-03 they made 9 instances (e.g. `philosophers.12-1`, with 39,201 transient states in one SCC) exceed the 3600 s limit of the whole run.
  - `observations`, `max-observation-size` (POMDP): the number of observations and the largest number of states sharing one.
  - `players` (games): the number of players.
  - `parameters`, `parametric-branches` (parametric models): the parameters occurring in the built model, and the branches whose probability depends on one. Probability characteristics and end components are not computed for parametric models.
- Graph analyses are skipped above 2 million states; the basic counts are always given.
- **PTAs** have no finite state space: their clocks take real values. Each PTA instance is translated into its digital-clocks MDP, in which clocks take integer values up to their largest constant, and the characteristics are those of that MDP, marked with `"translation": "digital-clocks"` in the entry.
  - Steps, in one container: `modest moconv <file>.jani -E <parameters> --digital-clocks -O <instance id>.dc.jani` (the MDP in JANI, not kept), `storm --jani <instance id>.dc.jani --exact --buildfull --exportbuild <instance id>.dc.umb --compression xz`, and reading the UMB file back, which must give the numbers of states and branches that Storm built. The worker then analyses the UMB file. The file is kept as a translation (see "Several files per model") if it is smaller than `--umb-max-size`; an instance whose translation is stored is analysed from the stored file.
  - Digital clocks are correct only for closed, diagonal-free PTAs: clock constraints without strict comparisons (and without clock differences). `moconv` refuses the others ("Open clock constraints are not allowed"; it then exits with 0 and writes no file, so the script checks for the file), and these instances have no characteristics: `csma-pta`, `csma_abst-pta`, `repudiation_honest` and `repudiation_malicious`. The reason is in `reports/characteristics-failures.json` and the report.
  - The translation keeps time-bounded properties: `moconv` adds a reward `global_time_reward` for the elapsed time and turns the time bound into a bound on it, and a reward `time`. Both are counted in `rewards`. The UMB file holds only the model, like the other exports.
  - The counts depend on the translation: Storm's build of the `moconv` translation has 519 states for `zeroconf-pta` and 7,691 and 9,341 for `firewire_abst-pta`, where QVBS 1 recorded 498, 6,020 and 7,670 from mcsta's own digital-clocks exploration; for `brp-pta.16-2-1-64` it has 3,987 states, as QVBS 1 recorded for Storm (mcsta: 3,959). The earlier counts are kept next to the new entry.
- STAs, hybrid models and other formalisms that neither the Storm builder nor a translation covers are skipped.
- `reports/characteristics-report.md` lists skipped, failed and timed-out instances, and state counts that differ from earlier Storm counts.
- The fields are computed in groups, listed with their fields in `CHARACTERISTIC_GROUPS` (`scripts/qvbs_common.py`): `size` (always), `rewards`, `branches`, `components`, `convergence` (DTMC, CTMC), `mecs` (nondeterministic models) and `distances`. A run normally skips instances that already have an entry, so new models and instances are picked up without recomputing the rest. To redo part of the work:
  - `--only convergence` recomputes only that group on instances that already have an entry, and keeps their other fields. Use it after fixing or extending a group; add `--models`/`--instances` to limit it further.
  - `--missing mixing-time` selects only the instances whose entry lacks the field where its group applies (by formalism and the graph limit), and recomputes that group. Use it after adding a characteristic. It also selects instances where the field is left out on purpose (e.g. a periodic chain has no mixing time), so it is not meant for every run.
  - `--only` and `--missing` leave instances without an entry alone; a plain run computes those in full, and `--recompute` recomputes everything. The `size` group is part of every run; if the state count changed (a changed model), the script warns, and the instance should be recomputed in full.
  - `--older-than 2026-12-02` recomputes every instance whose entry, or recorded failure, is dated before that day. Given the day a run starts, it does the same as `--recompute --retry-failed`, but the same command, run again after an interruption, continues where the run stopped: what is already done has that day's date.

Typical use:

```
python qvbs/scripts/compute_characteristics.py --models brp            # new model
python qvbs/scripts/compute_characteristics.py --models brp --recompute  # changed model
python qvbs/scripts/compute_characteristics.py --only convergence      # after a fix in the convergence group
python qvbs/scripts/compute_characteristics.py --missing max-branching-entropy   # after adding a characteristic
python qvbs/scripts/compute_characteristics.py --jobs 4 --memory 3500m  # everything not yet computed
python qvbs/scripts/compute_characteristics.py --instances x --jobs 1 --memory 12g --timeout 3600 --recompute
python qvbs/scripts/compute_characteristics.py --benchexec --cores 2 --timeout 3600 --memory 32g   # on the server, measured
python qvbs/scripts/compute_characteristics.py --older-than 2026-12-02 --umb --benchexec   # everything again, resumable, with UMB files
```

**Resources and BenchExec.** `compute_characteristics.py`, `compute_references.py` and `check_bounds.py` share the options `--jobs`, `--timeout` and `--memory`. By default each run is a Docker container with a memory limit and a wall-time limit (`timeout`), and parallel runs share all cores. With `--benchexec`, each run is limited and measured by [BenchExec](https://github.com/sosy-lab/benchexec) inside its container (`scripts/measure.py`, BenchExec's `RunExecutor`):
- each run gets `--cores` physical cores of its own (default 1), with all their hardware threads, so parallel runs never share a physical core; `--jobs` is lowered to the number of such core sets;
- `--timeout` is a limit on CPU time (wall time: 30 s more), `--memory` a limit without swap; BenchExec stops the run and all its child processes at the first limit and says which one it was;
- the CPU time, wall time and peak memory are measured (printed for each instance; where BenchExec cannot measure the peak memory, Storm's own measure is shown, marked "(Storm)", or "memory not measured" without one; and "the system swapped" is added when BenchExec saw the machine swap during the run, which makes its times unreliable). At the start a script warns if `--jobs` × `--memory` is more than the machine's memory, since the runs together can then make it swap; the server run of 2026-12 with 8 × 32 GB did. As BenchExec documents, peak memory includes the page cache the run fills, so the first run in a fresh Docker setup can show more.

BenchExec needs Linux cgroups v2 and a privileged container (`docker run --privileged --cap-drop=all`), which `qvbs_common.run_in_docker()` adds; only use it with the QVBS images. It works in Docker Desktop for testing, but measurements are meant for the server. The core sets follow the CPU topology that Docker sees (`thread_siblings_list`).

The website shows the computed characteristics in three places:
- **Instances view** (`qvbs/?view=instances`): one row per instance with selectable statistic columns (default: states, choices, branches and largest SCC; the Columns menu adds the others), sortable, with min/max filters for every statistic. Values like `1e4`, `10^6` and `50k` are accepted; filters and columns are kept in the URL, e.g. `?view=instances&min.max-mec-size=2&max.states=1e6`.
  - "What do the characteristics mean?" opens a panel that explains every characteristic, grouped as in the column menu, with the model types it applies to and what "—" and "n/a" mean (`charsHelpHtml` in `site/app.js`, from the same `STAT_FIELDS` list as the columns and tooltips; that list and the number formatting are in `site/characteristics.js`, which the submission helper uses too).
  - Characteristics that only make sense for some model types are offered only for those types: choices and MECs for nondeterministic models, BSCCs for Markov chains, the rate ratio for continuous-time models, Markovian states for MAs.
  - With model types selected, the column menu, the range filters and the columns show only the characteristics that apply. A filter that stops applying is dropped. In mixed tables, cells of characteristics that do not apply say "n/a".
- **Model page**: a Structure table, plus a grouped characteristics grid (Size, Components, Probabilities, Convergence, Shape) when an instance is expanded. Eigenvalue values close to 1 are shown as `1 − d`.
- **Models view**: "Structure" filters for non-trivial end components, small probabilities (below 10⁻⁴), stiffness (rate ratio above 10⁴) and large SCCs (over 10⁴ states).

## For tool authors

```python
import json
cat = json.load(open("qvbs/catalogue.json", encoding="utf-8"))
for inst in cat["instances"]:
    for f in inst["files"]:
        if set(f["requires"]) <= {"jani", "jani:derived-operators"}:   # what my tool supports
            for p in inst["properties"]:
                ref = p.get("reference")          # may be absent
                # run on f["path"], setting inst.get("open-parameters", {}), and compare with ref["value"]
            break
```

Paths in the catalogue are relative to `qvbs/`. Where `file` and `path` are absent, `url` points to an external file.

Every local file entry has its `size` in bytes, and every model entry has `file-sizes`, the sizes of all files in its folder (the website shows them next to each download link). They are the sizes as stored in the repository: `build_catalogue.py` counts CRLF as LF in text files, because Git stores text files with LF line endings and may check them out with CRLF on Windows.

## Website

`qvbs/index.html` with `site/app.js` and `site/style.css` is plain HTML, CSS and JavaScript, with no libraries and no build step.
- **Overview.** The page reads `catalogue.json` and shows the models.
  - Filters: free-text search, model type, property type (over the property shapes), medal, and every group kind (OR within a kind, AND across kinds), each with live counts.
  - The table is sortable.
  - Filters and sorting are kept in the query string, so a filtered view can be linked, e.g. `qvbs/?g=suite:qcomp-2020`.
- **Model page.** `qvbs/#<model id>` opens a model, using the same anchors as QVBS 1. It loads that model's `model.json` and shows:
  - description, parameters, properties and files;
  - every instance with its best reference values and medals; clicking an instance shows all its reference results, files and characteristics;
  - **Build JANI** (`site/jani-download.js`), next to every instance that has a JANI file (on the model page and in the overview's Instances view): a dialog that makes one ready-to-run JANI file for one instance, in the browser, so the site stays static. The model page calls the repository files "Stored files" and points to Build JANI, so the two are not confused.
    - Three numbered steps: (1) the instance (switchable) and "Fill in the parameter values" (on by default), (2) the properties, grouped by type; properties the tool cannot read stay visible with the extension they need and an "allow" link; a pre-selection from the overview's Property types filter is shown as such, with "Select all", (3) "Your tool supports": the JANI extensions, remembered per browser (`localStorage`, key `qvbs.tool-support`) for all models. Model pages show "Your tool: … · change", which opens the same setting; it can take its formats and extensions from a tool preset. The overview is filtered with the Tool presets instead (below), which also cover model types and property kinds.
    - A live result card: the file name, the stored file it is made from (with a link to download that unchanged), what differs ("keeps 2 of 3 properties; removes p4", "sets N=16, MAX=2"), properties left out because of the tool setting, and what the file requires.
    - The dialog's settings are kept in the URL (`#brp?build=brp.16-2&props=p1,p2&fill=0&ext=derived-operators`), so a link opens the same dialog and builds the same file; "Copy link to these settings" copies it. Extensions from a link apply to that dialog only and are not saved ("Use my tool's settings" switches back). "add … to my tool" next to an unavailable property adds the extension to Your tool for all models, with an Undo.
    - Your tool also has the format UMB.
    - Opened instance details are in the URL too (`#csma?inst=csma.3-4`); the instance table of a model page sorts by instance or number of states.
    - How the file is made: from ONE stored file, the one with the fewest requirements that contains every chosen property (extension files such as `*.multi.jani` repeat their base file's properties). Unchosen properties are removed and open constants get a `value`; nothing else changes, and model parts of different files are never mixed (the FM 2026 `*.multi.jani` files encode some models differently from their base files). Number literals are copied as written by a small JSON parser that keeps them as text, because exact model checkers read decimals as rationals and a double cannot hold all of them. gzip-compressed files are unpacked in the browser (`DecompressionStream`). Unchanged parts are identical after a round trip (checked on files up to 40 MB, about 4 s);
  - the reference runs with the properties each one computed, loaded only when that section is opened.
- **For tool authors** (`qvbs/tools.html`, in the header): how to run a tool on the set: a quick-start script, the catalogue structure, the `requires` vocabulary, the shapes of reference values and the medals, Build JANI and its link format, stable ids and links, and the schemas.
- **Contributing** (`qvbs/contributing.html`). The rules from QVBS 1, updated for the new format: model.json, files and `requires`, extension and UMB files, medals, reference runs, and the scripts to run.
- **Presets** (`site/presets.js`), shortcuts at the top of the filters: a saved selection of model types, property types and formats & extensions, e.g. what one tool supports or what several tools to be benchmarked have in common. A built-in preset lists what a tool supports: model types, property kinds (chips of the Property types filter) and formats and JANI extensions (the `requires` vocabulary). Choosing it selects exactly those chips in Model type, Property types and Formats & extensions, both in *Only these* mode (a preset lists `jani` plus the extensions the tool reads; that becomes the JANI chip if it reads every extension in the set, else those extension sub-chips, or *No extensions*); the other filters stay. The overview then shows what the tool can check: a model of a supported type with a file the tool can read and a property of only supported kinds. The selection can be changed like any other, e.g. to add PTAs when a preset is outdated; "Back to Storm" restores it (shown when the selection has changed since choosing it), and choosing an active preset clears the three filters. A preset chip is highlighted when the three filters are exactly its selection, and its count is the number of matches if it were chosen. The presets are ordered by the number of properties of instances in the whole set their selection covers (ignoring the other filters; Storm 2178, mcsta 2053, PRISM-games 227, PRISM 203 of 2364), built-in and custom presets separately.
  - Built-in presets are in `presets.json` (`schema/presets.schema.json`, checked by `validate.py`), each with `basis` (where the information comes from), `checked` (date) and `notes` (limits a flat list cannot express), for maintainers and tool authors; the chip's tooltip only names the tool and its version. Storm (2026-12-04) is based on the documentation and the reference runs in this set: it selects everything except PTAs (only after conversion with digital clocks), stochastic games and `nondet-selection`. mcsta (2026-12-04, provided by the maintainers) selects DTMCs, CTMCs, MDPs, MAs and PTAs; all probabilities, reachability rewards, long-run averages and multi-objective queries over unbounded probabilities and reachability and total rewards; JANI with its extensions (including some no file of the set needs yet) and UMB. PRISM (4.11, 2026-12-04, from the PRISM manual) reads UMB (with the PRISM property files), not JANI; the PRISM originals that many JANI files were converted from are not counted, since the filters only know JANI and UMB; it selects DTMCs, CTMCs, MDPs, PTAs, POMDPs and parametric DTMCs and MDPs; unbounded, step- and time-bounded probabilities, all expected rewards, long-run averages, LTL, and multi-objective queries over unbounded and step-bounded probabilities and total and cumulative rewards; its notes give the limits per model type (e.g. no long-run averages for MDPs). PRISM-games (3.2.4, 2026-12-04, from its website) is PRISM with stochastic games, so it adds the turn-based games (UMB files only, like PRISM). `validate.py` accepts any extension of the JANI specification in a preset, so only typos are reported.
  - Custom presets (listed first, under *Custom*) are snapshots of the three filters with their modes, e.g. the common ground of the tools in a comparison, made with "Save as a preset…" (shown when the selection is not a preset), stored per browser (`localStorage`, key `qvbs.presets`). The pencil next to one renames it, replaces it with the current selection or deletes it; after changes, "Update <name>" saves them into the preset chosen last. To share a view, share the page's link: the filters are in the query string.
- **Formats & extensions filter.** Chips for the file formats (JANI, UMB); JANI has a "+N" toggle with a row of *Extensions* sub-chips, like the measures of Property types: *No extensions* (`jani:none`) and the JANI extensions found in `requires` (e.g. `multi-objective-properties`), each with a tooltip saying what it is. JANI and its sub-chips exclude each other: JANI takes every JANI file, and selecting an extension replaces it (and the other way round). Until 2026-12-04 the extensions were chips of their own, so in *Only these* mode JANI alone meant "JANI files without extensions" (6 models).
- **Filter modes.** Three filters have a switch, kept in the URL as `<filter>mode=only`:
  - **Formats & extensions** (`reqmode`). A file fits if its format is selected, or, for JANI files when extensions are selected: *Uses any*, the file uses one of them (or none, for *No extensions*), e.g. `?req=jani:multi-objective-properties`; *Only these*, the file needs nothing beyond them. Tick the extensions a tool supports to see what it can read, e.g. `?req=umb,jani:derived-operators,jani:functions&reqmode=only`. Older links that select JANI together with extensions (`?req=jani,jani:derived-operators&reqmode=only`) are read as the extensions alone, which keeps their meaning.
  - **Property types** (`propmode`), over the property shapes. The chips are the measures: Probability, Expected reward, Long-run average, Multi-objective. Each has a "+N" toggle that opens rows of sub-chips narrowing it down: Probability by *Bound* (Unbounded, Time-bounded, Step-bounded, Reward-bounded), Expected reward by *Reward* (Reachability, Total, Cumulative, Instantaneous), Multi-objective by *Query* (Pareto, Numerical, Achievability) and by *Objectives* (Probability, Expected reward, Long-run average, each with the same sub-rows). The names are those common in the literature; the tooltips explain them. Values: `P`, `P:time`, `E:total`, `MO:pareto`, `MO:E:total`; the old values `Pb`, `Eb` and `Ei` in links still work.
    - A selected measure takes all its properties. Otherwise each row with selected chips must fit, and rows combine with *and*, e.g. `?prop=MO:pareto,MO:E:total`: Pareto queries with a total-reward objective.
    - *Has any*: models with a property that fits; within a row, the property has a selected value (an objective of a selected kind). *Only these*: models with a property of only the selected kinds; within a row, all the property's values are selected (all objectives fit), like a file that needs only the selected formats. Tick what a tool supports, e.g. `?prop=P,E:reach,MO:pareto,MO:P,MO:E:reach&propmode=only`. (Until 2026-12-04 *Only these* asked that all of a model's properties fit, which hid models from a tool as soon as one property, e.g. in a `*.multi.jani` file, was not supported.)
    - In *Has any* mode a sub-chip's count is the number of models with a property of that kind within the other selected rows of the same measure.
  - **Reference results** (`medalmode`). The medals form a scale (Platinum, Gold, Silver, Bronze, Missing), so the filter selects a range of it, with chips that work like picking dates: a first click selects one medal, a click on another stretches the range to it, clicking an end of the range shrinks it, a medal inside the range starts over from that one, and clicking the only selected medal clears the filter. A range over all medals is no filter. A chip's count is the result of clicking it; no chip is disabled. The switch says how many properties must be in the range: *Some property* (`uses`): a property (of an instance) has a best result in the range; *Every property* (`only`): all best results are in it. E.g. Platinum to Gold for every property, `?medal=platinum,gold&medalmode=only`, gives the reliable benchmarks (31 models); Bronze to Missing for some property, `?medal=bronze,none`, shows where better results are needed. The URL keeps the medals of the range; older links with gaps (e.g. Gold and Bronze) take the range they span. Until 2026-12-04 the medals were separate chips with *Has any* / *Only these*, where a chip with no matches on its own (Bronze in *Only these*) was disabled until another chip was chosen; a version with *At least* / *At most* dropdowns was tried and not kept.
  - In *Only these* mode a chip's count is the number of matches if that chip were added. Model type is not given a switch, since a model has exactly one; groups and structure keep OR within a filter.
- **Display.** A theme button in the header cycles between System (follow the operating system), Dark and Light (`site/theme.js`). The choice is remembered per browser. On narrow screens the model table turns into cards.

Browsers do not allow `fetch` from `file://`, so view the site over HTTP. From the repository root:

```
python -m http.server 8731
```

Then open `http://localhost:8731/qvbs/`.

## Maintainer workflow

Install the dependency once: `pip install -r qvbs/scripts/requirements.txt`. Then:

```
python qvbs/scripts/build_catalogue.py          # after every change to groups.json or a model.json
python qvbs/scripts/validate.py                 # before committing; --deep also opens all JANI files (~1 min)
python qvbs/scripts/compute_references.py --models <id> --benchexec   # reference results, needs Docker
python -m unittest discover -s qvbs/scripts/tests
```

Problems found in models (wrong probabilities, out-of-bounds updates, inconsistent data), including those inherited from QVBS 1, are listed in `known-issues.md` until a new model version fixes them. `python qvbs/scripts/check_bounds.py` builds every JANI instance with `storm --explchecks` to find such problems.

To add a model, create `qvbs/models/<id>/` containing the files and a `model.json`. Copy the structure from a similar model; the schema in `schema/model.schema.json` documents every field. Then rebuild the catalogue and validate.

## Migration from QVBS 1

`python qvbs/scripts/migrate_v1.py --force` regenerated `qvbs/models`, `groups.json`, `reports/migration-report.md` and `catalogue.json` from `benchmarks/`. It never modifies `benchmarks/`, and running it twice gives identical output. **The migration is now finished:** `qvbs/models` contains data that did not come from QVBS 1 (computed statistics), so the script refused to run again, and it was removed (commit `bbcad9c` has it). Edit `qvbs/models` directly.

Main changes:
- Model folders are `models/<id>` instead of `<type>/<id>`; the type is the `formalism` field.
- Authors and submitter are `{name, email}` objects.
- `part-of` and the free-text `original` became groups (`original.language` is kept for display).
- `files[].open-parameter-values` became `instances`. Files without open parameters became one instance each, even when QVBS 1 had no data for them (171 instances).
- Reference values moved into `instances[].reference-results`. Num/den are now strings, and the v1 note (e.g. `Storm/exact`) is kept in `note`.
- 638 of 673 reference results were linked to the run that produced them, adding tool version, command and date.
- Run files are copied unchanged. `runs` in `model.json` records each run's instance; 7 runs are ambiguous because they leave a time bound unset.
- On 2026-11-30 reference results were linked again, by value: a run is the reference run of a result if its output is that value (same tool). This corrected 6 links (the migration took the first run of the same tool, not the one that gave the value) and linked 30 more results, to runs with other tool options or runs without a time bound. The 378 runs that computed no reference result were removed, leaving 289.

QVBS 1 notes were mapped to methods as follows:

| QVBS 1 note | method | medal |
|---|---|---|
| contains `vi` (only `Storm/exact/vi`: value iteration in exact arithmetic) | iterative-unsound | none (Bronze until 2026-12-01) |
| contains `exact` (e.g. `Storm/exact`, `Storm/dd/exact`) | exact | Gold |
| contains `sound` (e.g. `Storm/sound`) | interval-float | Silver |
| anything else, with an interval value (Storm, mcsta, PRISM, Storm-dft) | interval-float | Silver |
| anything else (plain `Storm`, …) | iterative-unsound | none (Bronze until 2026-12-01) |

These rules were agreed by the maintainers, so no migrated result carries `needs-review`. `reports/migration-report.md` lists how many results each rule produced.

Family, domain and challenge groups were seeded from hand-written tables in the script. The maintainers confirmed all of them, including the `workstation-cluster` (cluster, ftwc) and `muller-c-element` (majority, speed-ind) families.

## Frontier (planned)

The frontier page will show which models state-of-the-art probabilistic model checkers can analyse within given time and memory limits: up to what size, for which model and property types, and where no tool works at all. Nothing of this is built yet.

**Why new runs are needed.** The stored reference runs cannot show this. They date from 2018–2020 (e.g. Storm 1.2.4, mcsta 3.0), ran on different machines, mostly use slow exact configurations chosen to obtain a value, cover only some instances, and record no failures. The frontier needs every instance run by every current tool on one machine under one set of limits, with timeouts, out-of-memory kills and errors recorded.

**Campaigns.** The runs are made in *campaigns* with [BenchExec](https://github.com/sosy-lab/benchexec), which isolates runs (cgroups, one core set per run), enforces the limits and measures CPU time, wall time and peak memory reliably.
- **Tools:** current releases of the main tools (e.g. Storm, PRISM, the Modest Toolset, PET), each pinned as a Docker image like the Storm image used for characteristics. Each tool gets one configuration, ideally chosen with its authors, with a fixed precision requirement (e.g. sound results with relative error 1e-3, or a tool's default if it has no sound mode; to be decided).
- **Inputs:** generated from `catalogue.json`. `requires` tells which files a tool can read; a tool is run on every instance that has such a file, once per property (or once per instance with all its properties, if the tool reports per-property times).
- **Limits:** one campaign uses only the highest limit level. The lower levels are derived afterwards: a run solved within the higher limit counts as solved at a lower level if its CPU time and peak memory fit. (Tools may use more memory when more is allowed, e.g. a larger Java heap, so this slightly favours tools at the lower levels; the campaign notes record it.)
- **Correctness:** every value is compared with the instance's reference results (`values_agree`, at the campaign's precision). A value that contradicts a reference result counts as wrong, not solved, and is listed on the page so the tool authors and maintainers can look at it. A value for a property without a reference result counts as solved but unconfirmed.
- **Tool integration:** BenchExec needs a small *tool-info module* per tool (a Python class naming the executable and building the command line; see BenchExec's `doc/tool-integration.md`). Modules that BenchExec does not ship are kept in `scripts/frontier/`, together with the code that reads each tool's value from its output.
- **Where:** on the maintainers' larger server. With about 1000 instances, a few tools and a 2-hour limit, a campaign can take thousands of CPU hours in the worst case, so runs go in parallel on separate cores.

**Data.** Campaigns are kept apart from the models, since they are not reference results:

```
qvbs/frontier/<campaign id>/          e.g. 2027-01
  campaign.json                       machine (CPU, RAM, OS), BenchExec version, limit levels, tools (name, version, Docker image, options)
  runs.json                           one row per instance, tool and property: status (solved, timeout, memout, error,
                                      unsupported, wrong), CPU time, wall time, peak memory, value
  logs/                               the tool outputs (compressed), or a link to an archive if too large
  benchexec/                          BenchExec's own result XML, from which runs.json is generated
```

`runs.json` gets its own schema; `validate.py` checks that its instances and properties exist. A script turns BenchExec's XML into `runs.json`, and `build_catalogue.py` adds a summary per instance (fastest tool per limit level) to the catalogue, so the overview can also filter by "solved within the limit".

**The page** (`qvbs/frontier.html`) reads the newest campaign, with a choice of limit level and of older campaigns:
- **Frontier per model type:** for each model type (DTMC, MDP, MA, PTA, …) and property type, a log-log plot of state count against the time of the best tool per instance, with the time limit as a line and unsolved instances drawn at the limit, one colour per tool or for the best of all tools.
- **Per family:** the largest instance solved within the limit, e.g. "brp is solved up to N=…, MAX=…", since this is how papers describe model sizes.
- **Coverage:** a table of model type × property type with the share of instances solved and by which tools, which also shows the types that no tool supports (e.g. POMDPs, games, many PTA properties).
- **Per instance:** status, time and memory of each tool, linked to the model page; wrong values are highlighted.

## Submission helper

A local tool that guides a contributor through submitting a new model (proposed by a co-author on 2026-12-07). Today a contributor writes `model.json` by hand, installs Storm and runs several scripts following `contributing.html`. The helper puts this behind a browser form: the contributor fills in the form, and the checks, characteristics and reference results run automatically. A first version is built (2026-12-07): `scripts/submit_server.py`, the page in `submit/` (`index.html`, `submit.js`, `submit.css`), the image `submit/Dockerfile`, and instructions for contributors in `submit/README.md`; `contributing.html` points to it.

**How it is used.** The helper is a Docker image (`qvbs-submit`) started on the contributor's own machine, with their model folder mounted:

```
docker pull ghcr.io/ahartmanns/qvbs-submit
docker run --rm -p 127.0.0.1:8080:8080 -v "$PWD/my-model:/work" ghcr.io/ahartmanns/qvbs-submit
```

The maintainers publish the image on the GitHub container registry with `scripts/publish_submit_image.py` (tags `<VERSION>` and `latest`, for linux/amd64, which Docker on Apple silicon runs emulated; a native arm64 image is optional and untested; the script only builds unless given `--push`, refuses uncommitted files and does not overwrite a published version). The image contains the scripts, schemas, website and `groups.json` of its commit, so it is published again with each version and whenever contributors need a change to those files, e.g. a new group. Contributors who want the newest state build the image from a sparse clone instead (`contributing.html`).

The contributor opens `http://localhost:8080`. Everything the helper writes goes to `/work`, so the work survives a restart and can be continued later. `/work` is a *workspace*: one subfolder per new model (named after its id, with its files and `model.json`), so that several models can be submitted together, e.g. from one suite, and `new-groups.json` with the groups the contributor proposes, shared by these models. A workspace with model files directly in it is one model (the layout of the first version).

**Principles.**
- **Everything stays local.** The helper uploads nothing, sends no email and opens no pull request. It produces the submission (a `.zip`, see step 9), and submitting it stays the contributor's own step, as described in `contributing.html`, including the licence statement.
- **No new tech stack.** A small Python server from the standard library (`http.server`) and static HTML with plain JavaScript in the style of the site: no npm, no build step, like the website.
- **One source of truth.** The form takes its rules (enums such as the model types and parameter kinds, patterns such as ids, dates and property types) and most help texts from `schema/model.schema.json`; the full checks are `validate.py`'s, not written a second time. The form covers the common fields; a *model.json* page edits the whole file for the rest (property files, parametric queries, objectives, links).
- **Reuse the maintainer scripts.** Every check and computation is done by the existing scripts, run on a temporary QVBS root that contains the new model, so a contribution is checked exactly as the maintainers would check it.

**Steps** (one page each, with a summary of what is done and what is missing):

| Step | The contributor | Done by |
|---|---|---|
| 1. Files | adds JANI, UMB or PRISM files and the original model | PRISM to JANI or UMB: `storm-conv` and `convert_prism.py` |
| 2. Metadata | fills in name, authors, submitter, description, references, licence and groups | form generated from the schema; groups chosen per kind from `groups.json`, or proposed as new groups; the original language follows from the files (step 1) |
| 3. Parameters and instances | lists the parameter valuations to include | open constants read from the files |
| 4. Properties | checks the detected property types and writes a description per property | `property_shapes.py` |
| 5. Checks | sees errors and warnings next to the field they concern | `validate.py --deep`, `check_bounds.py` |
| 6. Characteristics | starts the computation, with a time and memory limit | `compute_characteristics.py` |
| 7. Reference results | starts exact (Gold) runs, then sound (Silver) runs for what remains, and follows them live | `compute_references.py` |
| 8. Preview | sees the model page as it will appear on the site | the site (`index.html`, `app.js`) over a catalogue built with `build_catalogue.py --root` |
| 9. Export | downloads a `.zip` with `model.json` and the files it names, under `qvbs/models/<id>/` | new |

Step 1's *Fill in from the files* reads the JANI files (model type, `requires` from the JANI features, open constants as parameters, properties with a type derived from their shape, `property_shapes.py`) and the original files next to them, adds the UMB files (derived from the JANI file whose name is their prefix, with the parameter values read from their names `<id>.<value>-<value>….umb`), and only adds what is missing. Each file has a form for how it was made (`conversion`), with a suggestion for PRISM to JANI (`storm-conv`), Modest to JANI (`moconv`) and JANI to UMB (`storm --exportbuild`) that the contributor checks and completes. The original language is set per file only; the model's `original` and its `language:` group follow from it (a new language gets a new group). The free-text `challenge` field is not in the form: challenges are groups, and their explanation goes in `notes`. A new group (`<kind>:<slug of its name>`) is stored in the workspace's `new-groups.json`, added to `groups.json` on the staging copy, and exported in `qvbs/groups.json` when an exported model uses it. A new model can start from a copy of another one's people, licence, source, references and groups. The checks stage all models of the workspace and report the selected one's errors, with a count for the others. Step 6 shows the computed characteristics with the website's table (`site/characteristics.js`, shared by the website and the helper), and steps 6 and 7 also take characteristics (sizes) and reference results entered by hand; values computed with Storm stay read-only there. In step 3 instance ids are always derived from the model id and the parameter values, and *Fill in from the files* adds an instance for every file that fixes all parameters (a UMB file, or a file with only file parameters) and links each instance to the files that fit it. The scripts run on a *staging copy*: a temporary QVBS root with the schemas, scripts, website and `groups.json` and only the new model, so they see it exactly as in the repository. Steps 6 and 7 copy the characteristics, reference results and reference runs back into the draft per instance, keeping edits made in the meantime.

**Running Storm inside the helper.** The scripts start Storm with `docker run` (`qvbs_common.run_in_docker`, `run_measured`). The helper image is built on the same Storm image (`movesrwth/stormpy:2.0.0` plus numpy, scipy and jsonschema) and contains Storm itself. It sets `QVBS_STORM_DIRECT=1`, with which `qvbs_common.docker()` runs the command of a `docker run` line directly (`direct_command`: options and image dropped, container paths of the volumes replaced by the host paths; the wall-time limit stays, the memory limit is the helper container's own), and `QVBS_IMAGE`, which names the image in run files and reports. Mounting the host's Docker socket into the helper is avoided, because it would give the helper full control over the host. BenchExec needs a privileged container; without it, runs are measured as by `measure.py` and the run files say so.

**Reference results from contributors.** A contributor's machine is usually smaller than the maintainers' server, so long runs are cut off at a visible limit the contributor chooses. The computed results are proposals: they keep tool, version, command and date like all reference results, and the maintainers may rerun them on the server. The helper also warns about results that look inconsistent, for example a multi-objective front that lies below the single-objective optima of its objectives (see `known-issues.md`, `wlan-mec`, and "Semantics of expected rewards and multi-objective queries").

**Risks.**
- The image is large (Storm), and on Apple Silicon it runs under emulation, which makes steps 6 and 7 slow; the helper should still work for steps 1–5, 8 and 9 there.
- It is one more component that must follow every schema change; generating the form from the schema keeps this small, and the helper gets tests like the other scripts.
- Contributors may trust a computed value that holds only under one semantics; the warnings and the maintainers' review remain necessary.

## Roadmap

1. **Phase 1 (this)**: data model, schemas, migration, catalogue, validator.
2. **Phase 2: characteristics (done).** See "Computed characteristics" above. Instances that are too large for a normal run are listed in `reports/characteristics-report.md` and can be retried with more memory and time. UMB exports are added for selected models only (stormpy can write them with `stormpy.io.export_to_umb`).
3. **Phase 3: website (done).** See "Website" below. One item remains: a banner on QVBS 1 pointing to QVBS 2, to add once QVBS 2 is released.
4. **Phase 4: content (in progress).**
   - **Done:** 19 MDP models from the Revised Practitioner's Guide artifact (https://doi.org/10.5281/zenodo.14500423, CC-BY 4.0), imported by `import_pguide.py`.
     - 13 come with JANI files; 6 are explicit-state only, with an exact UMB file per instance converted from the original DRN file.
     - Reference values are the paper's exact Storm results.
     - New groups: `suite:practitioners-guide` (with the gridworld and Premise sub-suites and, since 2026-12-03, `suite:practitioners-set-2024`, so that all models of the paper are in one suite), families `airport`/`evade`/`refuel`/`consensus`, `challenge:end-components`, `language:drn`.
     - Details and metadata still to complete: `reports/import-pguide-report.md`. The artifact's copies of existing models are older than QVBS 1, so there was nothing to apply (`reports/practitioners-guide-changes.md`).
   - **Done:** the FM 2026 multi-objective benchmark set (`import_fm26.py`). It has 7 new models (the QComp 2023 multi-objective models) and multi-objective properties for 25 existing MDP, MA and PTA models, with 159 sound Storm reference results. PTA instances have no reference result yet: Storm cannot check them, and the mcsta logs give half-spaces rather than points.
   - **Done:** 11 multi-objective reinforcement-learning environments (breakable bottles, deep sea treasure and its probabilistic variant, fruit tree with 2 and 6 objectives, six racetrack puddle worlds).
     - Imported by `import_mosmc.py` from the artifact of *Multi-Objective Statistical Model Checking using Lightweight Strategy Sampling* (https://doi.org/10.5281/zenodo.19660159).
     - The JANI Pareto properties follow the Modest models. The paper's reference fronts are "claimed" reference results; Storm reproduces them on the small instances.
     - Report: `reports/import-mosmc-report.md`. It notes that the artifact's PRISM property files for the puddle worlds do not match the Modest models.
   - **Done:** the QComp 2023 long-run average benchmarks (`import_lra.py`, https://doi.org/10.5281/zenodo.8219191).
     - Long-run average properties for existing models whose PRISM files are identical: consensus, csma, firewire, wlan.
     - New models: busy-ring, cs-nfail, investor, larger-grid, sensors, virus.
     - `<model>-lra` copies of eajs, ij, mer, pacman, pnueli-zuck, rabin and zeroconf, whose PRISM files were modified to add the reward structures.
     - Reference values are computed with `storm --exact` (Gold). Report: `reports/import-lra-report.md`.
   - **Done:** parametric models, POMDPs and stochastic games, see "Parametric models, POMDPs and games" above.
     - 10 parametric models (6 pDTMCs, 4 pMDPs; `drone-weather` was left out, see above) with solution-function, feasibility and verification queries.
     - 3 QComp 2023 POMDPs with sound bounds.
     - 8 QComp 2023 stochastic games. `task_graph` was left out: its constants have no values in the package.
   - **Done:** all PRISM-only models converted to JANI (parametric) or UMB (POMDPs, games), see above.
   - **Hybrid models** (JANI `ha`/`pha`/`sha`): not imported by the maintainers. The owners of such models (e.g. the ARCH-COMP stochastic-models minimal examples, or the QEST 2025 Simulink-to-SHA models) will be asked to submit them, so that they stay responsible for maintaining them. The schema already supports these formalisms.
   - Curated subsets (e.g. core, quick, hard) as suites.
   - Zenodo releases with DOIs per version.
5. **Phase 5: frontier (planned).** BenchExec campaigns of current tools on the larger server and the frontier page, see "Frontier (planned)" above. First steps: choose the tools, their configurations and the limit levels with the tool authors; write the missing tool-info modules; a small trial campaign on a few families to fix the `runs.json` format before the full run.
6. **Phase 6: submission helper (first version done, 2026-12-07).** A local Docker image with a browser form for contributors, see "Submission helper" above; all nine steps work, tested with a small model in the image. The image is not published yet: the maintainers do this with `publish_submit_image.py --push` and make the package public. Still open: export as a Git branch, conversion of PRISM files inside the helper, updates to existing models, and feedback from a first real contributor.

## Decisions

Taken on 2026-11-08:
- **Exact vs. safe rounding:** both are Gold; there is no separate level for exact arithmetic.
- **Formats tools read:** only JANI and UMB. PRISM, PRISM-games, Modest and DRN are source formats, recorded as `original` (2026-11-10; replaces the earlier "canonical format per formalism" rule).
- **UMB-only properties:** `property-files` in several languages, at least PRISM and Modest property syntax; a tool needs to read only one.
- **Checksums:** `sha256` on external links is optional.
- **Competition sets:** QComp sets are suites, assigned per model.
- **Parametric models:** JANI with undefined constants as symbolic parameters; a `query` field on the property; solution functions as `{"function": …}` values (2026-11-10).
- **POMDPs:** exact UMB files per instance; reference results are sound intervals (2026-11-10).
- **DRN:** a source format like PRISM and Modest, recorded as the `original` of an exact UMB file; not a format tools read (2026-11-10).
- **Stochastic games:** exact UMB files per instance; a `coalition` field on the property (2026-11-10).
- **Migrated v1 results:** classified by the rules under "Migration from QVBS 1", with no remaining review flags.
- **Tool runs** (2026-11-30): only reference runs are stored. The run comparison page (`results.html`, run times of QVBS 1 runs, optionally CPU-scaled) was removed, because comparing a few old runs from different machines says little. A frontier page based on BenchExec campaigns will take its place.

## Open questions

- Frontier: which tools and which configuration per tool (default, or tuned by the authors); the precision a value must meet; the limit levels (e.g. 60 s / 4 GB, 15 min / 16 GB, 2 h / 64 GB); how often campaigns are repeated; whether timings of tools that need a conversion first (e.g. from JANI) include it.
- Should membership in competition suites (`suite:qcomp-*`) become per instance and property (QComp used specific ones) rather than per model?
- Submission helper: should it also support updates to an existing model and new results for one, or only new models (as now)? Should the export also be a Git branch (now only a `.zip`)? Are the default limits right (600 s and 8 GB per run for steps 6 and 7, 300 s and 4 GB for the bounds check)?
- `wlan-large.jani` has JANI type `sta` while the model is classified `pta`. The validator accepts more general JANI types with a warning.
