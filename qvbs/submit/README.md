# QVBS submission helper

A local web form that guides you through adding models to the Quantitative Verification Benchmark Set: one, or several at once (e.g. the models of one suite). You fill in the form in your browser. The helper writes `model.json` and runs the same checks and computations as the maintainers. At the end it gives you a `.zip` to submit. It runs on your own machine and sends nothing anywhere.

## Start it

You need [Docker](https://docs.docker.com/get-docker/). Download the helper (run it again to update):

```
docker pull ghcr.io/ahartmanns/qvbs-submit
```

Or build it yourself from the repository with Git. The clone below downloads only the scripts and the website, not the models (a few MB instead of several GB); then use `qvbs-submit` as the image name below:

```
git clone --depth 1 --filter=blob:none --sparse https://github.com/ahartmanns/qcomp.git
cd qcomp
git sparse-checkout set qvbs/schema qvbs/scripts qvbs/site qvbs/submit
docker build -t qvbs-submit -f qvbs/submit/Dockerfile qvbs
```

In a full clone, only the last command is needed. The same instructions are on the website's Contributing page.

Make a new, empty folder for your submission, outside the clone of the repository, and start the helper in that folder:

```
docker run --rm -p 127.0.0.1:8080:8080 -v "$PWD:/work" ghcr.io/ahartmanns/qvbs-submit
```

Then open http://localhost:8080.

- On Linux, add `--user "$(id -u):$(id -g)"` so that the files the helper writes belong to you.
- On Windows, write `-v "${PWD}:/work"` in PowerShell and `-v "%cd%:/work"` in the Command Prompt.
- The memory limit of the computations is the container's own. To set one, add e.g. `--memory 8g`.

Add a model (*+ New model*: its id), then its files: the JANI files and the original model, e.g. the PRISM files. Add further models the same way; a new model can start from a copy of the people, licence, source, references and groups of another one. The folder then looks like this:

```
my-submission/
  new-groups.json         groups you propose (families, suites, ...), shared by the models
  my-model/               one folder per model, named after its id
    model.json            what the form writes
    my-model.jani, ...    the model's files
    results/              reference runs (step 7)
  my-other-model/
```

The work is saved as you go. Stopping and restarting the helper in the same folder continues where you left off. (A folder with the files of one model directly in it, as in the first version of the helper, still works: it is shown as the model "(this folder)".)

Without Docker, steps 1–5, 8 and 9 also work with Python 3 and `pip install -r qvbs/scripts/requirements.txt`:

```
python qvbs/scripts/submit_server.py --work path/to/model-folder
```

Steps 6 and 7 need Storm and therefore the image. Without it, leave them to the maintainers.

## Steps

1. **Files**: add the model files. *Fill in from the files* reads the JANI files (model type, required JANI features, open constants and properties with their types) and adds the UMB files, with the parameter values in their names. For each file, say how it was made (*How this file was made*; *Suggest* fills in the usual `storm-conv` or Storm command).
2. **Model**: id, name, authors, description, references, licence and groups. Groups are chosen per kind (family, suite, application domain, challenge); *+ New family* (etc.) proposes a new group, which the other models can choose as well. The original language is not chosen here: it follows from the original language of the files in step 1.
3. **Parameters and instances**: describe the parameters, and list the parameter valuations to include. Instance ids follow from the values; *Fill in from the files* adds an instance for each file that fixes all parameters (e.g. each UMB file) and links the files that fit.
4. **Properties**: check the types and describe each property.
5. **Check**: `update_derived.py` (property shapes, file sizes) and `validate.py --deep` on a private copy, as the maintainers run them. With Storm, also the out-of-bounds check (`check_bounds.py`). It also warns when a multi-objective front lies below the single-objective optima of its objectives (see `known-issues.md`, `wlan-mec`).
6. **Characteristics**: states, transitions, end components and more (`compute_characteristics.py`), shown as a table as on the model page. Sizes from another tool (e.g. the states PRISM reports) can be entered by hand.
7. **Reference results**: exact (Gold) or sound (Silver) values with Storm (`compute_references.py`). They are proposals: the maintainers may recompute them on their server. Values obtained otherwise (another tool, analytically) can be entered by hand per instance: a number, `true`/`false`, `∞`, a rational `1/4` or an interval `[0.24, 0.26]`, with the method (which decides the medal) and the tool.
8. **Preview**: the model page as it will appear on the website.
9. **Export**: a `.zip` with `model.json` and the files it names, under `qvbs/models/<id>/`, for this model or for all models, and `qvbs/groups.json` with the new groups the models use. Its `model.json` has the derived fields (property shapes, file sizes) of exactly the exported files. The model list `qvbs/models/index.json` is not in it: add the id there yourself, as the list may have changed since the helper was built.

The **model.json** page edits the whole file, for what the form does not cover (property files, parametric queries, objectives, links to large files).

## Submitting

The helper does not submit anything. Open a pull request with the unpacked `.zip`, or email the `.zip` to the maintainers, as described in `contributing.html`. In either case, confirm that you may release the model under CC-BY 4.0.

## For maintainers

- Server: `scripts/submit_server.py`. Page: `submit/index.html`, `submit.js`, `submit.css`, on top of the website's `site/style.css`.
- The scripts run on a staging copy: a QVBS root of its own with only the new model, so they see the model exactly as they would in the repository.
- In the image, `QVBS_STORM_DIRECT=1` makes the scripts run Storm directly instead of through `docker run` (`qvbs_common.direct_command`), and `QVBS_IMAGE` names the image in run files.
- Tests: `SubmitHelperTest` in `scripts/tests/test_scripts.py`.
- Publishing: `python qvbs/scripts/publish_submit_image.py` builds the image and tags it `ghcr.io/ahartmanns/qvbs-submit:<VERSION>` and `:latest`; with `--push` it builds for linux/amd64 (which Docker on Apple silicon also runs) and pushes both tags, after `docker login ghcr.io`. A native arm64 image is optional (`--platforms`, see the script). The image contains the scripts, schemas, website and `groups.json` of its commit, so publish it again with each version and when contributors need a change to those files. After the first push, make the package public on GitHub.
