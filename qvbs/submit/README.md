# QVBS submission helper

A local web form that guides you through adding models to the Quantitative Verification Benchmark Set: one, or several at once (e.g. the models of one suite). You fill in the form in your browser. The helper writes `model.json` and runs the same checks and computations as the maintainers. Started in a clone of the repository, it writes the model where it belongs, ready for a pull request; started in an empty folder, it gives you a `.zip` to email. It runs on your own machine and sends nothing anywhere.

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
   docker pull ghcr.io/ahartmanns/qvbs-submit
   ```

   Or build the newest version yourself in the clone; the image is then called `qvbs-submit`:

   ```
   git sparse-checkout add qvbs/schema qvbs/scripts qvbs/site qvbs/submit
   docker build -t qvbs-submit -f qvbs/submit/Dockerfile qvbs
   ```

3. Start it from the top folder of the clone, and open http://localhost:8080. If you built it yourself, write `qvbs-submit` instead of `ghcr.io/ahartmanns/qvbs-submit`.

   ```
   docker run --rm -p 127.0.0.1:8080:8080 -v "$PWD:/work" ghcr.io/ahartmanns/qvbs-submit
   ```

- On Linux, add `--user "$(id -u):$(id -g)"` so that the files the helper writes belong to you.
- On Windows, write `-v "${PWD}:/work"` in PowerShell and `-v "%cd%:/work"` in the Command Prompt.
- The memory limit of the computations is the container's own. To set one, add e.g. `--memory 8g`.
- `git sparse-checkout set` gets the shared files (`groups.json`, …) and the model lists; `new-model` stands for the models you will add, whatever their ids. Their folders are outside the sparse checkout until you add them to it: the helper's last step gives that command (`git sparse-checkout add qvbs/models/<id> …`) with the others. For a regression test of an instance of the benchmark set, also check out that model's folder, e.g. `git sparse-checkout add qvbs/models/haddad-monmege`.

Add a model (*+ New model*: its id), then its files: the JANI files and the original model, e.g. the PRISM files. Add further models the same way; a new model can start from a copy of the people, licence, source, references and groups of another one. The helper writes each model into `qvbs/models/<id>/` of your clone, adds its id to `qvbs/models/index.json`, and adds the groups you propose to `qvbs/groups.json`. It lists what it added in `qvbs/.submit-helper.json` (ignored by Git) and never changes the other models. The work is saved as you go: stopping and restarting the helper in the same folder continues where you left off.

**Without Git** (to email your model instead): pull the image and start it in a new, empty folder. It then keeps one folder per model there, and its last step exports a `.zip`:

```
my-submission/
  new-groups.json         groups you propose (families, suites, ...), shared by the models
  my-model/               one folder per model, named after its id
    model.json            what the form writes
    my-model.jani, ...    the model's files
    results/              reference runs (step 7)
```

(A folder with the files of one model directly in it, as in the first version of the helper, still works: it is shown as the model "(this folder)".)

Without Docker, steps 1–5, 8 and 9 also work with Python 3 and `pip install -r qvbs/scripts/requirements.txt`:

```
python qvbs/scripts/submit_server.py --work path/to/clone   # or a folder of its own
```

Steps 6 and 7 need Storm and therefore the image. Without it, leave them to the maintainers.

## Steps

1. **Files**: add the model files. *Fill in from the files* reads the JANI files (model type, required JANI features, open constants and properties with their types) and adds the UMB files, with the parameter values in their names. It runs by itself when the files change. What the JANI files determine is shown, not edited: a JANI file's `requires` and properties, the model type (a choice only where the JANI type allows several, e.g. `dtmc` or `pdtmc`), the names of parameters and properties from the files, and the property types (a choice only where the JANI property allows several, e.g. `exp-reward`, `exp-time` or `exp-steps`). For each file, say how it was made (*How this file was made*; *Suggest* fills in the usual `storm-conv` or Storm command); for the files the helper made itself (*Convert PRISM to JANI*, *Make UMB files*) it is recorded and shown, not edited. *Make UMB files* exports an instance of a JANI file (the values of its open constants given) as an exact UMB file named after the instance id, or one for each instance without one; it reads the file back to check its numbers of states and transitions and, with a PRISM property file, lists the properties whose exact values on it equal those of the JANI file. The original language is one of the language groups, or another one typed in. A JANI file converted without a property file has no properties: the helper says so and, once the property file is there, converts it again.
2. **Model**: id, name, authors, description, references, licence and groups. Groups are chosen per kind (family, suite, application domain, challenge); *+ New family* (etc.) proposes a new group, which the other models can choose as well. The original language is not chosen here: it follows from the original language of the files in step 1.
3. **Parameters and instances**: describe the parameters, and list the parameter valuations to include. The open parameters are the open constants of the JANI files; only file parameters (hard-coded in each file, e.g. in UMB files) are added by hand. A model without parameters gets its one instance by itself. Instance ids follow from the values; *Fill in from the files* adds an instance for each file that fixes all parameters (e.g. each UMB file) and links the files that fit.
4. **Properties**: check the types and describe each property.
5. **Check**: `update_derived.py` (property shapes, file sizes) and `validate.py --deep` on a private copy, as the maintainers run them. With Storm, also the out-of-bounds check (`check_bounds.py`). It also warns when a multi-objective front lies below the single-objective optima of its objectives (see `known-issues.md`, `wlan-mec`).
6. **Characteristics**: states, transitions, end components and more (`compute_characteristics.py`), shown as a table as on the model page. Characteristics from another tool (e.g. the states PRISM reports, or the number of end components) can be entered by hand: any characteristic of the website that applies to the model type, per instance and tool.
7. **Reference results**: exact (Gold) or sound (Silver) values with Storm (`compute_references.py`). They are proposals: the maintainers may recompute them on their server. Values obtained otherwise (another tool, analytically) can be entered by hand per instance: a number, `true`/`false`, `∞`, a rational `1/4` or an interval `[0.24, 0.26]`, with the method (which decides the medal) and the tool.
8. **Preview**: the model page as it will appear on the website.
9. **Submit** (in a clone): the git commands for your pull request, with your model's paths: a branch, `git add` of exactly the model folders, their model lists (`qvbs/models/index.json`, `qvbs/regression/models/index.json`), `qvbs/regression/tests.json` (with tests) and `qvbs/groups.json` (with new groups), commit and push. Run the check (step 5) last: it also writes the property shapes and file sizes into `model.json`.
   **Export** (in a folder of its own): a `.zip` with `model.json` and the files it names, under `qvbs/models/<id>/`, for this model or for all models, and `qvbs/groups.json` with the new groups the models use. Its `model.json` has the derived fields (property shapes, file sizes) of exactly the exported files. The model list `qvbs/models/index.json` is not in it: add the id there yourself, as the list may have changed since the helper was built.
   The `.zip` can also be downloaded in a clone, to email it instead.

The **model.json** page edits the whole file, for what the form does not cover (property files, parametric queries, objectives, links to large files).

## Regression tests

A new model is a benchmark model or a regression model (`regression/models/<id>`), chosen when it is created. The **Regression tests** page (left, under the models) writes tests: an instance of the helper's models, or in a clone an instance of the benchmark set whose model folder is checked out, a property, challenges, what the test checks, typical wrong answers and where it comes from. The expected value is the instance's exact reference result (step 7). In a clone, the tests go at the end of `qvbs/regression/tests.json`, and the other tests keep their text exactly; in a folder of its own they are kept in `regression.json` and exported as `qvbs/regression/new-tests.json`. The check (step 5) also checks the tests; the helper makes the UMB files (step 1), and the maintainers add the drawing (`export_graphs.py`).

## Submitting

The helper does not submit anything and runs no git command. Commit and push with the commands of step 9 and open a pull request, or email the `.zip` to the maintainers, as described in `contributing.html`. In either case, confirm that you may release the model under CC-BY 4.0.

## For maintainers

- Server: `scripts/submit_server.py`. Page: `submit/index.html`, `submit.js`, `submit.css`, on top of the website's `site/style.css`.
- The scripts run on a staging copy: a QVBS root of its own with only the new model, so they see the model exactly as they would in the repository.
- Clone mode (`/work/qvbs/groups.json` exists) and folder mode: `Workspace` in `submit_server.py`, and DESIGN.md, "Submission helper".
- In the image, `QVBS_STORM_DIRECT=1` makes the scripts run Storm directly instead of through `docker run` (`qvbs_common.direct_command`), and `QVBS_IMAGE` names the image in run files.
- Tests: `SubmitHelperTest` and `SubmitCloneTest` in `scripts/tests/test_scripts.py`.
- Publishing: `python qvbs/scripts/publish_submit_image.py` builds the image and tags it `ghcr.io/ahartmanns/qvbs-submit:<VERSION>` and `:latest`; with `--push` it builds for linux/amd64 (which Docker on Apple silicon also runs) and pushes both tags, after `docker login ghcr.io`. A native arm64 image is optional (`--platforms`, see the script). The image contains the scripts, schemas, website and `groups.json` of its commit, so publish it again with each version and when contributors need a change to those files. After the first push, make the package public on GitHub.
