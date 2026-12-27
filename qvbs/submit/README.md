# QVBS submission helper

A local web form that guides you through adding models to the Quantitative Verification Benchmark Set. You can work on several models at once (e.g. the models of one suite), but each is submitted on its own: one submission is one model. You fill in the form in your browser. The helper writes `model.json` and runs the same checks and computations as the maintainers. Started in a clone of the repository, it writes the model where it belongs, ready for a pull request; started in an empty folder, it gives you a `.zip` to email. It runs on your own machine and sends nothing anywhere.

## Start it

You need [Git](https://git-scm.com/downloads) and [Docker](https://docs.docker.com/get-docker/).

1. Fork the repository on GitHub and make a small clone of your fork, without the 2.5 GB of models:

   ```
   git clone --filter=blob:none --sparse https://github.com/<you>/qcomp.git
   cd qcomp
   git sparse-checkout set qvbs/models/new-model qvbs/regression/models/new-model
   ```

2. Download the helper (run it again to update):

   ```
   docker pull chickenpowerrr/qvbs-submit
   ```

   Or build the newest version yourself in the clone; the image is then called `qvbs-submit`:

   ```
   git sparse-checkout add qvbs/schema qvbs/scripts qvbs/site qvbs/submit
   docker build -t qvbs-submit -f qvbs/submit/Dockerfile qvbs
   ```

3. Start it from the top folder of the clone, and open http://localhost:8080. If you built it yourself, write `qvbs-submit` instead of `chickenpowerrr/qvbs-submit`.

   ```
   docker run --rm -p 127.0.0.1:8080:8080 -v "$PWD:/work" chickenpowerrr/qvbs-submit
   ```

- On Linux, add `--user "$(id -u):$(id -g)"` so that the files the helper writes belong to you.
- On Windows, write `-v "${PWD}:/work"` in PowerShell and `-v "%cd%:/work"` in the Command Prompt.
- The memory limit of the computations is the container's own. To set one, add e.g. `--memory 8g`.
- `git sparse-checkout set` gets the shared files (`groups.json`, …) and the model lists; `new-model` stands for the models you will add, whatever their ids. Their folders are outside the sparse checkout until you add them to it: the helper's last step gives that command (`git sparse-checkout add qvbs/models/<id> …`) with the others. For a regression test of an instance of the benchmark set, also check out that model's folder, e.g. `git sparse-checkout add qvbs/models/haddad-monmege`.

Add a model (*+ New model*: its id), then its files: a PRISM model with its property file, or JANI files with the files they were made from. Add further models the same way; a new model can start from a copy of the people, source, references and groups of another one. The helper writes each model into `qvbs/models/<id>/` of your clone. It keeps the groups you propose, the regression tests and the list of its models in `qvbs/.submit-helper.json` (ignored by Git), and never changes the other models. The shared files of the clone (`qvbs/models/index.json`, `qvbs/regression/tests.json`, `qvbs/groups.json`) get a model's entries only when you submit that model (step 6), so that its pull request holds that model alone. The work is saved as you go: stopping and restarting the helper in the same folder continues where you left off.

**Without Git** (to email your model instead): pull the image and start it in a new, empty folder. It then keeps one folder per model there, and its last step exports a `.zip`:

```
my-submission/
  new-groups.json         groups you propose (families, suites, ...), shared by the models
  my-model/               one folder per model, named after its id
    model.json            what the form writes
    my-model.jani, ...    the model's files
    results/              reference runs (step 4)
```

(A folder with the files of one model directly in it, as in the first version of the helper, still works: it is shown as the model "(this folder)".)

Without Docker, steps 1, 2, 5 and 6 also work with Python 3 and `pip install -r qvbs/scripts/requirements.txt`:

```
python qvbs/scripts/submit_server.py --work path/to/clone   # or a folder of its own
```

The computations of steps 3 and 4 need Storm and therefore the image. Without it, leave them to the maintainers.

## Steps

The helper checks the model by itself after each change, with the scripts the maintainers use: `update_derived.py` (property shapes, file sizes) and `validate.py --deep`, on a private copy. The end of each page lists what is still to do in that step, and *Next* opens the next one. A step opens once the steps before it have no errors; you can always go back, and the **model.json** page is always open. Points under *Worth checking* do not stop you.

1. **Files and instances**, on one page.
   *Files*: add the files. A PRISM model with its property file is enough: the helper converts it to JANI by itself, names the JANI file, and records how it was made. With several property files, choose one in the model's row. The files are shown as a tree, each under the file it was made from. When you replace a file, the JANI file made from it is made again. For a file made with another tool, say how it was made (*By a tool*, with a suggested command, or *By hand*); one answer can be used for all similar files.
   *Parameters*: read from the files. You only give the type (in words) and the description. An open constant is set by the tool; a constant with another value in each file is a parameter fixed in each file. The page asks only what the files do not say: the names of values that are only in the file names, or which parameters distinguish files with the same constants (these need not be constants in the files).
   A file with a number that has no exact value, e.g. `pow(2, 0.5)`, cannot be used: it would have to be rounded, which changes the model.
   *Instances*: one row per parameter valuation. Type the values, or choose them where files fix them; the id and the files follow. *Make UMB file* exports an instance as an exact UMB file and reads it back to check its numbers of states and transitions; it also adds the labels and rewards that the properties need (or make all missing ones at once); *Stop* ends an export that takes too long: it has exact numbers, so it is much slower than building the instance for its characteristics (about two minutes for three million states). It works for the model types that Storm exports: DTMCs, CTMCs, MDPs and Markov automata from the JANI file, and POMDPs, stochastic games and interval MDPs from the PRISM file. JANI does not have the last three, so each of their instances needs a UMB file. With a PRISM property file, the UMB file lists the properties that only use its labels and reward structures. Their exact values are compared with those on the JANI file where that takes seconds, and one with another value is left out; Storm does not check these three types. Changing the values of an instance deletes the UMB file the helper made for the old ones.
   *Properties*: read from the files. Describe each one, and choose its type where the file leaves it open. *What it asks* shows its shape (e.g. the objectives of a multi-objective property), derived from the JANI file as `update_derived.py` does; it is never entered by hand.
2. **Model**: name, authors (and whether AI helped to write the model), submitter (and whether AI helped to prepare the submission), description, references and groups. The step lists citations `[n]` without a reference, and references the description does not cite. The version (1) and the licence (CC-BY 4.0, which you agree to by submitting) are the same for every new model; the id is the name of the model's folder, fixed when the model is created. At the end, *Delete this model* (after typing its id) moves the model's folder to the hidden folder `.trash/` (in a clone: `qvbs/.trash/`, ignored by Git), from where it can be moved back by hand. Groups are chosen per kind (family, suite, application domain, challenge); *+ New family* (etc.) proposes a new group, which the other models can choose as well. The original language is not chosen here: it follows from the original language of the files in step 1.
3. **Characteristics**: states, transitions, end components and more (`compute_characteristics.py`), shown as a table as on the model page. Characteristics from another tool (e.g. the states PRISM reports, or the number of end components) can be entered by hand: any characteristic of the website that applies to the model type, per instance and tool. The out-of-bounds check (`check_bounds.py`), also on this page, is optional.
4. **Reference results**: exact (Gold) or sound (Silver) values with Storm (`compute_references.py`). They are proposals: the maintainers may recompute them on their server. Values obtained otherwise (another tool, analytically) can be entered by hand per instance: a number, `true`/`false`, `∞`, a rational `1/4` or an interval `[0.24, 0.26]`, with the method (which decides the medal) and the tool. The page warns when a multi-objective front lies below the single-objective optima of its objectives (see `known-issues.md`, `wlan-mec`).
   The computations of steps 3 and 4 run one at a time on a checked copy of the model, so they start only when it has no errors. Each has a time limit per run (120 s by default: start with small instances; a run over the limit is skipped) and a *Stop* button. Each result is added to `model.json` as soon as it is computed, and stays there when the run is stopped.
5. **Preview**: the model page as it will appear on the website.
6. **Submit** (in a clone): one pull request for this model alone. Start a branch for it from `master` (`git switch -c add-<id> master`), then *Add it to the shared files* writes its id into its model list (`qvbs/models/index.json` or `qvbs/regression/models/index.json`), its regression tests into `qvbs/regression/tests.json` and the new groups it uses into `qvbs/groups.json`, nothing of your other models; then the step gives `git add` of exactly those paths and the model folder, commit and push. Submit your other models the same way, each from its own step 6. The checks have written the property shapes and file sizes into `model.json` by then.
   **Export** (in a folder of its own): a `.zip` with `model.json` and the files it names, under `qvbs/models/<id>/`, for this model (one submission is one model), with `qvbs/groups.json` with the new groups the model uses and `qvbs/regression/new-tests.json` with its regression tests. Its `model.json` has the derived fields (property shapes, file sizes) of exactly the exported files. The model list `qvbs/models/index.json` is not in it: add the id there yourself, as the list may have changed since the helper was built.
   The `.zip` can also be downloaded in a clone, to email it instead.

The **model.json** page edits the whole file, for what the form does not cover (property files, parametric queries, objectives, links to large files).

## Regression tests

A new model is a benchmark model or a regression model (`regression/models/<id>`), chosen when it is created. A regression model has an extra step, **5. Regression tests** (Preview and Export become 6 and 7), for the tests on its instances; deleting the model takes its tests along (into `regression-tests.json` in its folder in `.trash/`), and the last step warns while it has none. A test of an instance of the benchmark set needs no model of its own and is added to `qvbs/regression/tests.json` by hand (see the contributing guide). A test names the instance (one of the model's), a property, challenges, what the test checks, typical wrong answers and where it comes from. The expected value is the instance's exact reference result (step 4). In a clone, the tests go at the end of `qvbs/regression/tests.json`, and the other tests keep their text exactly; in a folder of its own they are kept in `regression.json` and exported as `qvbs/regression/new-tests.json`. What the tests lack is listed in step 5, and does not stop the computations of steps 3 and 4; the helper makes the UMB files (step 1), and the maintainers add the drawing (`export_graphs.py`).

## Submitting

The helper does not submit anything and runs no git command. Commit and push with the commands of step 6 and open a pull request, or email the `.zip` to the maintainers, as described in `contributing.html`. In either case, confirm that you may release the model under CC-BY 4.0.

## For maintainers

- Server: `scripts/submit_server.py`. Page: `submit/index.html`, `submit.js`, `files.js` (step 1), `submit.css`, on top of the website's `site/style.css`.
- The scripts run on a staging copy: a QVBS root of its own with only the new model, so they see the model exactly as they would in the repository.
- Clone mode (`/work/qvbs/groups.json` exists) and folder mode: `Workspace` in `submit_server.py`, and DESIGN.md, "Submission helper".
- In the image, `QVBS_STORM_DIRECT=1` makes the scripts run Storm directly instead of through `docker run` (`qvbs_common.direct_command`), and `QVBS_IMAGE` names the image in run files.
- Tests: `SubmitHelperTest` and `SubmitCloneTest` in `scripts/tests/test_scripts.py`.
- Publishing: `python qvbs/scripts/publish_submit_image.py` builds the image and tags it `chickenpowerrr/qvbs-submit:<VERSION>` and `:latest`; with `--push` it builds for linux/amd64 (which Docker on Apple silicon also runs) and pushes both tags, after `docker login` (Docker Hub). A native arm64 image is optional (`--platforms`, see the script). The image contains the scripts, schemas, website and `groups.json` of its commit, so publish it again with each version and when contributors need a change to those files. The Docker Hub repository must be public, otherwise contributors cannot pull it.
