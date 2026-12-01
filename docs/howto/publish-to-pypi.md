# Publish to PyPI

Maintainers publish **`nomad-file-parser`** from
**`FAIRmat-NFDI/nomad-file-parser`** using `.github/workflows/publish.yml`.
This is a leaf in the simulation-parser release cascade: its runtime
requirements are independent of `nomad-simulations` and `nomad-nmr-schema`.
NOMAD is only needed by the development extra and the NOMAD integration tests.

## Register the PyPI publisher

Sign in to your PyPI account with a verified email and two-factor authentication.
For the first upload, open
[account publishing settings](https://pypi.org/manage/account/publishing/),
choose the GitHub form for a pending publisher, and fill in:

| Field | Value |
| --- | --- |
| PyPI project name | `nomad-file-parser` |
| Owner | `FAIRmat-NFDI` |
| Repository name | `nomad-file-parser` |
| Workflow name | `publish.yml` |
| Environment name | `pypi` |

Enter only the workflow filename, without `.github/workflows/`. Save the form
and verify the entry appears in the pending-publisher list. The first
successful workflow upload creates the project and activates this publisher.
Registering a pending publisher does not reserve the project name.

If the project already exists when doing this, a PyPI project owner should
add the same publisher through the project's **Publishing** settings instead.
PyPI project collaborators are managed separately from CI publishing access.

## Configure GitHub

In **Settings → Environments**, create **`pypi`**. Configure required reviewers
and release-tag restrictions according to the maintainers' policy, for example
tags matching `v*`. No PyPI API token or GitHub secret is needed.

Merge the publishing changes into `develop`. The workflow builds a wheel and
source distribution, validates their metadata and README, rejects direct URL
dependencies, and checks release-tag consistency. It installs each artifact
in a separate job using public PyPI and verifies the parser imports. Only the
publishing job has `id-token: write`. Dependabot checks pinned actions weekly.

## Validate and publish

1. Run the existing test suite for the exact release commit, including the
   mapping and file-parser tests. Packaging checks supplement those tests.
2. Use **Actions → Build and Publish Python Package → Run workflow** on the
   candidate branch. Manual runs validate the artifacts without uploading.
3. Create and publish a GitHub release at the validated commit with an unused
   PEP 440 version tag, for example `v0.1.0rc1` for an initial candidate. The
   version is an example, not a selected release number. `setuptools-scm`
   derives the package version from the tag.
4. Approve the `pypi` deployment if required. The workflow uploads the artifacts
   it checked. GitHub prereleases also upload to real PyPI, so the tag must
   contain the intended prerelease version. Drafts do not upload.
5. Verify the files and provenance on the
   [PyPI project](https://pypi.org/project/nomad-file-parser/), then confirm an
   installation of that exact version in a fresh environment.

After the release is available, the simulation-parser package can replace its
Git dependency on this repository with a tested version requirement. Complete
the other upstream schema releases before publishing the simulation parsers.
Each repository is released independently; these workflows do not create
downstream releases automatically.

## References

- [PyPI: create a project with a pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
- [PyPI: add a publisher to an existing project](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)
