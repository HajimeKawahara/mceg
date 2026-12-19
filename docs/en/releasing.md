# Releasing MCEG

Package versions and contract schema versions are separate. Keep existing Git
tags immutable and match each release tag to the version in `pyproject.toml`.

## One-time PyPI setup

In the PyPI account that will own MCEG, add a pending publisher at
[Publishing](https://pypi.org/manage/account/publishing/):

| Field | Value |
| --- | --- |
| PyPI project name | `mceg` |
| GitHub owner | `HajimeKawahara` |
| Repository | `mceg` |
| Workflow filename | `release.yml` |
| Environment | `pypi` |

The first successful upload creates the project. Later releases use the same
publisher. No PyPI API token or GitHub secret is needed. See PyPI's
[Trusted Publishing guide](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).

## Publish a release

1. Branch from `develop`. Update the package version, changelog and
   current-version documentation. Rerun the
   [self-checks](https://github.com/HajimeKawahara/mceg/blob/main/mceg/README.md)
   that pin `pyproject.toml` and record the new results.
2. Install `.[test,docs,symbolic]`, `build` and `twine` in a virtual environment. Run
   `python -m pytest -q` and `./update_doc.sh -W --keep-going` with Graphviz
   installed. For the viewer, run `npm ci`, `npm test` and `npm run build` in
   `viewer/`. Run the Viewer browser tests with Chromium installed and test the
   independent Gateway with `python -m pytest -q ai-gateway/tests` after
   installing `./ai-gateway[test]`.
3. Run `python -m build` and `python -m twine check --strict dist/*`. Verify the
   wheel in a clean environment outside the checkout.
4. Merge the preparation PR into `develop`, then open a release PR from
   `develop` to `main`. After CI passes, merge with a merge commit. Wait for
   CI on `main` and push a new `v<version>` tag on that tested merge commit.
   Fast-forward `develop` to the merge commit if it has no new work.
5. The `Publish to PyPI` workflow checks the tag, runs Core tests and builds the
   distributions. It builds the static Viewer and independent Gateway, creates
   the GitHub release and attaches both packages, `mceg-viewer.zip` and
   `SHA256SUMS`. Core is then published to PyPI using the `pypi` environment;
   the Gateway is distributed as a GitHub release asset. Publishing a GitHub
   release manually also triggers the workflow. Check the workflow result and
   install the exact Core version from PyPI to verify it. Install the Gateway
   wheel separately and check `mceg-viewer --version`.

If the publisher was not configured before the workflow ran, configure it and
rerun the failed publish job. Keep the original tag and build artifacts.
