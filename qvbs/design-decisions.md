# Design decisions

The most important decisions behind QVBS 2 and why we took them, to remember for the paper. [`DESIGN.md`](DESIGN.md) describes how everything works; [`known-issues.md`](known-issues.md) lists what is still open. Dates say when a decision was taken or last changed.

## Goals

- **Easy for tools.** A tool needs one short list of models and one `model.json` per model, with every instance, its files, what a tool must support to read them, and the reference values.
- **Record facts, derive judgements.** We store how a value was obtained, not how much we trust it. Medals, property shapes and similar labels are computed, so we can change the rules without touching the data.
- **Static.** The website is plain files without a build step or server, as in QVBS 1.0, so it is cheap to host and easy to archive.
- **QVBS 1.0 stays online, frozen.** Links and tool integrations keep working. All its models were migrated.

## Models and formats

| Decision | Why |
|---|---|
| Tools read only **JANI** (symbolic) and **UMB** (explicit state). PRISM, PRISM-games, Modest and DRN files are kept as the original sources (2026-11-10). | Two formats are enough to support, and the originals stay available. The first plan, one format per formalism, asked more of tools. |
| New model types: **POMDPs, stochastic games, parametric models** (2026-11-10). POMDPs and games are UMB files, parametric models are JANI with undefined constants. | JANI cannot express POMDPs and games. |
| An **instance** (a model with values for all parameters) has a stable id such as `brp.16-2`, and reference results belong to it, not to a file. | Papers can cite it, and the JANI and UMB files of an instance share their results. |
| Each file lists what it **requires**, e.g. a JANI extension. Extensions go into sibling files with the same model (`*.multi.jani`, `*.lra.jani`). | A tool skips what it does not support, and still reads the basic file. The validator checks that the siblings do not drift apart. |
| **Exact numbers only** (2026-12-22): no probabilities such as e^(−λt). | They would have to be rounded for UMB files and exact results, which gives another model. Models with continuous distributions or dynamics are exempt. |
| UMB files are **exact and compressed with xz**, and at most 100 MB. | Doubles are not enough: in `airportA.7-400-40-2-100` a probability of about 10⁻³¹³ underflows and a transition is lost. xz makes the files about 2.5 times smaller than gzip. |
| Every converted file records its **command, tool version and check**. | Anyone can make the file again and compare. |
| **PTAs** get a UMB file of their digital-clocks MDP, marked as a *translation* (2026-12-09). | UMB has no clocks. A tool that reads the file solves the translation, not the PTA, so it does not count as PTA support. Strict clock comparisons cannot be translated correctly, so those PTAs have none. |
| **Properties of UMB files** (2026-12-27): stored once, in PRISM syntax over labels and rewards; the website makes the Modest text. Labels that a property needs are added to the file. | UMB cannot store properties, and a condition such as `s=5` cannot be asked without a label. Adding a label must leave the rest of the file byte for byte the same. |

## Reference results

| Decision | Why |
|---|---|
| **Medals** from the method: *Platinum* certified by a formally verified checker, *Gold* exact arithmetic or safe rounding, *Silver* sound algorithms in floating point, *Bronze* claimed or derived by the modeller. | Users see at once what guarantee a value has. |
| **Unsound methods get no medal** and count as missing (2026-12-01; Bronze before). | Value iteration with a convergence criterion can stop too early, so its value guarantees nothing. |
| Exact arithmetic and safe rounding are **both Gold** (2026-11-08). | Both guarantee the value or its bounds; the method is shown next to the medal. |
| **Platinum covers the explicit model only.** | The checker proves the value for the model that the tool built. Parsing and building the model are not verified. |
| **One result per property** (2026-12-03): the best medal, then the tightest value, then the newest. | Several values raised the question which one counts. |
| Silver numbers are **intervals** (2026-12-04). | They show what the method guarantees, instead of a value that looks exact. |
| **Only runs that gave a reference result are stored** (2026-11-30); the page that compared run times was removed. | A few old runs from different machines say little about tools. Planned instead: a *frontier* page from new runs of current tools on one machine. |
| A published value that differs from our own calculation **stays the reference result**, as *claimed*. The website makes **no claims about mistakes** in papers (2026-12-23). | We may have misread the paper. The differences are in `known-issues.md`. |

## Describing models

| Decision | Why |
|---|---|
| **Property shapes** are derived from the JANI property: measure, bounds, horizon, query, objectives (2026-12-03, in `model.json` since 2026-12-11). | The type names of QVBS 1.0 do not say what a tool must support. Deriving the shapes found 5 properties with a wrong type. |
| **Characteristics** stay only if they tell a tool developer something about the difficulty that no other one tells (2026-12-18). | We compared the values of 740 entries. For example, the mean distance was removed since its rank correlation with the BFS depth was 0.99. |
| Characteristics cover size, branching, graph structure, end components, rewards, convergence and symbolic size, computed with **one pinned Storm version**. | State counts differ between tools, so each entry names its tool. The website can filter on them, e.g. for instances with end components that value iteration must treat. |
| **One group mechanism**: family, suite, domain, challenge and original language. Competitions are suites (2026-11-30). | Collections and suites could not be told apart. |
| **Families** are one row in the model list. | Variants of a system do not hide the other models. |
| Models that only added a property to another model were **merged** into it, after checking that states and values are the same. | Otherwise the set seems larger than it is. |

## Provenance

| Decision | Why |
|---|---|
| **Authors** are those of the paper that introduced the model, and *First presented in* names that paper, not a repository or a paper that only used the model (2026-12-22). | Imports had often credited the maintainer of a collection. We compared the 65 imported models with their sources and corrected 29. |
| Every model has a **submitter**, who answers questions about it. | The authors did not submit it themselves in many cases. |
| **AI assistance is shown**, separately for writing the model and for preparing the submission, with the AI model used. A person is always the author and submitter (2026-12-22). | Users can judge it for themselves, and a person is responsible. |
| AI-modelled models were **checked by hand**, one by one. | A model written from a paper can differ from what its authors analysed. |
| New models are either **AI-modelled or from an existing collection**: the QComp 2023 categories, the Revised Practitioner's Guide and the multi-objective SMC artifact. Nine models taken one by one from theses, websites and artifacts were removed again (2026-12-28; they are in commit `492e5bf6`), and so was `task-graph-game`, an AI port of an existing model. | We came across those nine while checking the AI-modelled models and did not search for such models systematically, so a handful of them would be hard to justify. Six of them also had an open licence question. |
| Models are **CC-BY 4.0**. Imported ones come from packages under that licence, also if the same file is in a GPL repository: `dice-game` (PRISM-games) and the Gridworlds by Storm (2026-12-28). | Artifacts and tool papers can include them. David Parker is an author of the QComp 2023 paper, and Sebastian Junges of the Practitioner's Guide artifact. |

## Contributing

| Decision | Why |
|---|---|
| **One submission is one model** (2026-12-16), as in QVBS 1.0. | Easier to review. |
| **No combined catalogue in Git** (2026-12-11): the model list and the folders are the data. | Every contribution had to regenerate the 3.8 MB file, so pull requests clashed. |
| A **submission helper** runs on the contributor's machine: a form that converts, checks and computes with the same scripts as the maintainers (2026-12-07). | Before, contributors wrote `model.json` by hand and ran several scripts. |
| The helper **uploads nothing and runs no Git commands**. | Submitting, including the licence statement, stays the contributor's own step. |
| The image with the **Modest Toolset is not published**. | Its licence does not allow redistribution, so the maintainers compute the characteristics of new PTAs. |

## Regression tests

Small tests of correctness are **kept apart from the benchmark set** (2026-12-10). A benchmark asks how fast a tool is, a regression test whether its answer is right. The expected value must be exact or certified. The website does not say which tools fail a test, only which mistake leads to which wrong value.

## Not decided yet

- **Semantics.** Tools disagree on expected rewards when the goal may not be reached, above all in multi-objective properties (Sect. 3.1 of our FM 2026 paper). Fix one semantics, record it per result, or allow several values? `wlan-mec` is the example: see `known-issues.md`, "Semantics".
- **Frontier.** Which tools and configurations, which precision and which limits.
- **Competition sets.** Membership per model, as now, or per instance and property.
