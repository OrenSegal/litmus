# Release steps (for the maintainer)

litmus is on PyPI as `litmus-ci` (first upload: 0.5.0), and the GitHub Action is not on the Marketplace.
This page lists the steps that only a person with the account can do. The
repository already has the workflows.

```mermaid
flowchart LR
  A["1. Add the pending publisher on PyPI"] --> B["2. Create the GitHub environment pypi"]
  B --> C["3. Merge the release PR"]
  C --> D["4. Push tag v0.5.0"]
  D --> E["release.yml: GitHub Release"]
  D --> F["publish.yml: PyPI upload"]
  E --> G["5. Publish the Action to the Marketplace"]
```

## 1. PyPI pending publisher

Go to <https://pypi.org/manage/account/publishing/>. Under "Add a new pending
publisher", select "GitHub" and enter these values exactly:

| Field | Value |
|---|---|
| PyPI Project Name | `litmus-ci` |
| Owner | `OrenSegal` |
| Repository name | `litmus` |
| Workflow name | `publish.yml` |
| Environment name | `pypi` |

A pending publisher does not reserve the name. Do this step and the first
upload on the same day.

## 2. GitHub environment

In the repository, go to Settings, Environments, New environment. Enter the
name `pypi`. Optional: add yourself as a required reviewer, so that each
upload waits for your approval.

## 3. and 4. Tag the release

1. Merge the release PR into `main`. `litmus.__version__` is `0.5.0`, and the
   tests check that every manifest has the same version.
2. Make sure that the `## 0.5.0` section in `CHANGELOG.md` is correct.
3. Push the tag from `main`:

```bash
git tag v0.5.0
```

```bash
git push origin v0.5.0
```

The tag starts two workflows. `release.yml` makes a GitHub Release with the
wheel and the sdist. `publish.yml` uploads them to PyPI through trusted
publishing. Each workflow stops if the tag and `litmus.__version__` are
different.

4. Check the result in a new virtual environment:

```bash
pipx run --spec litmus-ci litmus demo
```

## 5. GitHub Marketplace listing for the Action

The Action is `action.yml` at the repository root. It has a name,
description, author and branding (icon `check-circle`, color `green`), which
the Marketplace needs.

1. Accept the GitHub Marketplace Developer Agreement (GitHub asks for it on
   the first listing). Two-factor authentication must be on for the account.
2. Open the GitHub Release for `v0.5.0` and select "Edit".
3. Select "Publish this Action to the GitHub Marketplace".
4. Select a primary category: "Testing". Secondary category: "Continuous
   integration".
5. The Marketplace requires a unique action name. If
   `litmus: can your eval fail?` is taken, change `name:` in `action.yml`
   in a new release.
6. Select "Update release".

After the listing, change the `uses:` line in `docs/action.md` and the
README from `OrenSegal/litmus@main` to `OrenSegal/litmus@v0.5.0`.

## Not done here

- No tag was pushed. No package was uploaded. No listing was made.
- The npm package `litmus-skills` and the Gemini extension were removed in
  0.4.0 (see CHANGELOG.md, 0.4.0, "Removed").
