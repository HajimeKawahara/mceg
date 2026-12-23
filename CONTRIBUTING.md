# Contributing to MCEG

Start a short-lived branch from **`develop`** and open a pull request back to
**`develop`**. GitHub defaults to `main`, so check the base branch before submitting.
If you use a fork, replace `origin` below with the remote for the upstream
repository and push your branch to your fork.

```bash
git fetch origin
git switch -c fix/short-description origin/develop
```

Keep the change focused. Explain the problem, add a regression test for a bug
fix and update examples or documentation when behavior changes. Include the
checks you ran in the PR. Ask a maintainer to review it and wait for CI to pass.

## Keep scientific judgment external

For each new feature, identify who supplies the criteria and who decides the
outcome. MCEG can record a judgment, check its references and evaluate
declared conditions. Keep provider rules, algorithms that assign scientific
support, model choices and research plans in the project that owns them.
See the [design decision](mceg/README.md#review-a-design-choice).

Test with a synthetic record. Changing a model ID alone should leave checks
unchanged. Changing a declared condition can change membership or readiness
while preserving the original Assessments and Decisions.

## Run the checks

From the repository root, use Python 3.10 or newer and install Graphviz
(`dot`) for the HTML tests and documentation.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test,docs,symbolic]'
python -m pytest -q -rs
./update_doc.sh -W --keep-going
```

Core CI runs on pull requests and pushes to `develop` and `main`. It tests two
Python and Pydantic combinations and builds the docs with warnings as errors.
Changes to the [Viewer](viewer/README.md#build-and-test), the
[Gateway](ai-gateway/README.md#development-checks) or their workflow also run
browser tests and package checks. No AI service or API key is needed.

When changing files tracked by [MCEG's own records](mceg/README.md), preserve
historical evidence and record fresh results for changed inputs.

## Releases

Maintainers prepare the version and changelog on `develop`, then open a release
PR from `develop` to **`main`**. Follow the [release guide](docs/en/releasing.md)
to tag the tested merge and publish the packages.
