# Release automation

Version, changelog, tag, publish - driven by commit history, not by hand.

## Contents

- [Choosing a tool](#choosing-a-tool)
- [Conventional commits](#conventional-commits)
- [release-please](#release-please)
- [changesets](#changesets)
- [semantic-release](#semantic-release)
- [Publishing: npm](#publishing-npm)
- [Publishing: PyPI](#publishing-pypi)
- [Publishing: crates.io, Go, containers](#publishing-cratesio-go-containers)
- [GitHub Releases](#github-releases)
- [Attribution](#attribution)
- [Pre-releases and rollback](#pre-releases-and-rollback)

## Choosing a tool

| Situation | Tool |
|---|---|
| Single package, any language, conventional commits | **release-please** (PR-based, review before release) |
| Monorepo publishing several npm packages with independent versions | **changesets** |
| Single npm package, want fully automatic publish on merge | **semantic-release** |
| App (not a library), no registry publish | release-please for tags + changelog, or just tag on deploy |
| Container-only delivery | Tag by commit SHA + semver on release; no version file needed |
| Calendar versioning / no semver meaning | Simple tag workflow, generate notes from PR titles |

release-please is the safest default: it opens a release PR, so a human sees the version bump and changelog before anything publishes.

## Conventional commits

Release automation reads commit messages. Enforce the format in CI:

```
feat(scope): add X          -> minor
fix(scope): correct Y       -> patch
perf|refactor|docs|test|chore|build|ci: ...  -> no release (configurable)
feat!: drop Node 18         -> major
BREAKING CHANGE: <body>     -> major
```

```yaml
- uses: wagoid/commitlint-github-action@v6      # PR commit linting
# or validate the PR title when squash-merging:
- uses: amannn/action-semantic-pull-request@v5
  env: { GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }} }
```

If the repo squash-merges (most do), the **PR title** becomes the commit - lint that, not individual commits.

## release-please

`.github/workflows/release-please.yml`:

```yaml
name: release-please
on:
  push:
    branches: [main]
permissions:
  contents: write
  pull-requests: write
jobs:
  release:
    runs-on: ubuntu-latest
    steps:
      - uses: googleapis/release-please-action@v4
        id: release
        with:
          release-type: node          # node | python | rust | go | simple | php | java ...
      # publish only when a release was actually created
      - uses: actions/checkout@v4
        if: ${{ steps.release.outputs.release_created }}
      - uses: actions/setup-node@v4
        if: ${{ steps.release.outputs.release_created }}
        with: { node-version: 22, registry-url: https://registry.npmjs.org }
      - run: npm ci && npm publish --provenance --access public
        if: ${{ steps.release.outputs.release_created }}
        env: { NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }} }
```

For monorepos, add `release-please-config.json` + `.release-please-manifest.json` with one entry per package.

Note: commits made by `GITHUB_TOKEN` do not trigger other workflows. If the release tag must start a deploy pipeline, use a GitHub App token (`actions/create-github-app-token`) for release-please.

## changesets

```bash
npx changeset init
npx changeset            # contributor describes the change + bump type -> commits a markdown file
```

```yaml
- uses: changesets/action@v1
  with:
    publish: pnpm release          # script that runs `changeset publish`
    version: pnpm version-packages
  env:
    GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
    NPM_TOKEN: ${{ secrets.NPM_TOKEN }}
```

Best when several packages version independently and humans want to describe changes in prose rather than infer them from commit types.

## semantic-release

Fully automatic: every merge to main that contains a releasable commit publishes immediately. Powerful, but there is no human gate - use it where the test suite is trusted.

```yaml
permissions: { contents: write, issues: write, pull-requests: write, id-token: write }
steps:
  - uses: actions/checkout@v4
    with: { fetch-depth: 0 }        # needs full history for commit analysis
  - run: npx semantic-release
    env: { GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}, NPM_TOKEN: ${{ secrets.NPM_TOKEN }} }
```

## Publishing: npm

```yaml
permissions:
  contents: read
  id-token: write                  # required for provenance
steps:
  - uses: actions/setup-node@v4
    with: { node-version: 22, registry-url: "https://registry.npmjs.org" }
  - run: npm ci
  - run: npm publish --provenance --access public
    env: { NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }} }
```

- Use a granular automation token, scoped to the package, stored as an environment secret.
- `--provenance` links the artifact to the commit and workflow; requires the repo to be public or npm's provenance-eligible setup.
- Verify what ships: `npm pack --dry-run`, and keep `files`/`.npmignore` tight so source, tests, and `.env` never land in the tarball.
- Enable 2FA on the npm account and require it for publishes where the token model allows.

## Publishing: PyPI

Trusted publishing removes the token entirely:

```yaml
jobs:
  publish:
    environment: pypi              # configure the environment on PyPI's side too
    permissions: { id-token: write }
    steps:
      - uses: actions/download-artifact@v4
        with: { name: dist, path: dist/ }
      - uses: pypa/gh-action-pypi-publish@release/v1
```

Configure the publisher on PyPI: project -> Publishing -> add GitHub owner/repo/workflow filename/environment. Build with `python -m build` (or `uv build`) in a separate job and pass `dist/` as an artifact so the publish job touches no source code.

## Publishing: crates.io, Go, containers

```yaml
# crates.io
- run: cargo publish --locked
  env: { CARGO_REGISTRY_TOKEN: ${{ secrets.CARGO_REGISTRY_TOKEN }} }
```

Go modules publish by tag alone - `git tag v1.2.3 && git push --tags`, with the module path matching the repo URL. Tag `v2+` requires the `/v2` path suffix.

Containers: see `assets/workflows/docker-publish.yml` - multi-arch buildx, registry cache, SBOM, provenance attestation, and both `:sha` and semver tags. Always deploy by digest, tag for humans.

## GitHub Releases

```yaml
- uses: softprops/action-gh-release@v2
  with:
    generate_release_notes: true
    files: |
      dist/*.tar.gz
      dist/*.sha256
```

Generate checksums next to binaries and attest provenance. Draft releases for anything needing manual notes; auto-publish otherwise.

## Attribution

Release commits, tags, changelogs, and release notes are authored by the repository owner or a release bot. Configure the identity explicitly and never attribute to an AI assistant:

```yaml
- run: |
    git config user.name  "release-bot"
    git config user.email "release-bot@users.noreply.github.com"
```

Do not add `Co-Authored-By: Claude`, "Generated with Claude Code", or any tool footer to release commits, changelog entries, tags, or release bodies - strip them if a template introduces one.

## Pre-releases and rollback

```bash
# pre-release channels
npm publish --tag next
npm dist-tag add pkg@1.2.3 latest     # promote after soak

git tag v1.3.0-rc.1 && git push --tags
```

Rollback:

- npm: `npm deprecate pkg@1.2.3 "broken, use 1.2.4"` then publish a fix. Unpublish is restricted to 72h and breaks consumers - prefer a forward fix.
- PyPI: yank the release (`--yank`), publish a fix. Deletion is not reversible.
- Containers: re-tag the previous digest as `latest`; never mutate an existing tag's content silently.
- GitHub Release: delete or mark as pre-release, and always follow with a patched version rather than pretending it did not happen.

Every rollback needs a note in the changelog explaining what was wrong - silent yanks confuse downstream users.
