# QVBS submission helper

A local web form that guides you through adding a model to the Quantitative Verification Benchmark Set. You fill in the form in your browser. The helper writes `model.json` and runs the same checks and computations as the maintainers. At the end it gives you a `.zip` to submit. It runs on your own machine and sends nothing anywhere.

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

Put your model files in a folder of their own: the JANI files and the original model, e.g. the PRISM files. Start the helper in that folder:

```
docker run --rm -p 127.0.0.1:8080:8080 -v "$PWD:/work" ghcr.io/ahartmanns/qvbs-submit
```

Then open http://localhost:8080.

- On Linux, add `--user "$(id -u):$(id -g)"` so that the files the helper writes belong to you.
- On Windows, write `-v "${PWD}:/work"` in PowerShell and `-v "%cd%:/work"` in the Command Prompt.
- The memory limit of the computations is the container's own. To set one, add e.g. `--memory 8g`.

The work is saved in the folder as you go: `model.json` and, after step 7, `results/`. Stopping and restarting the helper in the same folder continues where you left off.

Without Docker, steps 1–5, 8 and 9 also work with Python 3 and `pip install -r qvbs/scripts/requirements.txt`:

```
python qvbs/scripts/submit_server.py --work path/to/model-folder
```

Steps 6 and 7 need Storm and therefore the image. Without it, leave them to the maintainers.

## Steps

1. **Files**: add the model files. *Fill in from the files* reads the JANI files: model type, required JANI features, open constants and properties with their types.
2. **Model**: id, name, authors, description, references, licence and groups.
3. **Parameters and instances**: describe the parameters, and list the parameter valuations to include.
4. **Properties**: check the types and describe each property.
5. **Check**: `build_catalogue.py` and `validate.py --deep` on a private copy, as the maintainers run them. With Storm, also the out-of-bounds check (`check_bounds.py`). It also warns when a multi-objective front lies below the single-objective optima of its objectives (see `known-issues.md`, `wlan-mec`).
6. **Characteristics**: states, transitions, end components and more (`compute_characteristics.py`).
7. **Reference results**: exact (Gold) or sound (Silver) values with Storm (`compute_references.py`). They are proposals: the maintainers may recompute them on their server.
8. **Preview**: the model page as it will appear on the website.
9. **Export**: a `.zip` with `model.json` and the files it names, under `qvbs/models/<id>/`.

The **model.json** page edits the whole file, for what the form does not cover (conversion details, property files, parametric queries, objectives, links to large files).

## Submitting

The helper does not submit anything. Open a pull request with the unpacked `.zip`, or email the `.zip` to the maintainers, as described in `contributing.html`. In either case, confirm that you may release the model under CC-BY 4.0.

## For maintainers

- Server: `scripts/submit_server.py`. Page: `submit/index.html`, `submit.js`, `submit.css`, on top of the website's `site/style.css`.
- The scripts run on a staging copy: a QVBS root of its own with only the new model, so they see the model exactly as they would in the repository.
- In the image, `QVBS_STORM_DIRECT=1` makes the scripts run Storm directly instead of through `docker run` (`qvbs_common.direct_command`), and `QVBS_IMAGE` names the image in run files.
- Tests: `SubmitHelperTest` in `scripts/tests/test_scripts.py`.
- Publishing: `python qvbs/scripts/publish_submit_image.py` builds the image and tags it `ghcr.io/ahartmanns/qvbs-submit:<VERSION>` and `:latest`; with `--push` it builds for linux/amd64 (which Docker on Apple silicon also runs) and pushes both tags, after `docker login ghcr.io`. A native arm64 image is optional (`--platforms`, see the script). The image contains the scripts, schemas, website and `groups.json` of its commit, so publish it again with each version and when contributors need a change to those files. After the first push, make the package public on GitHub.
