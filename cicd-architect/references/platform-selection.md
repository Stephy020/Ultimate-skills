# Platform selection

Default: **the CI that lives where the code lives.** Cross-host CI adds token management, webhook fragility, and a second permission model for no benefit in most repos.

## Contents

- [Decision table](#decision-table)
- [Comparison](#comparison)
- [When to use something else](#when-to-use-something-else)
- [Runner choice](#runner-choice)
- [Cost control](#cost-control)
- [Migration](#migration)

## Decision table

| Situation | Platform |
|---|---|
| Repo on GitHub (any size) | **GitHub Actions** |
| Repo on GitLab | GitLab CI/CD |
| Repo on Bitbucket | Bitbucket Pipelines |
| Repo in Azure DevOps | Azure Pipelines |
| Existing Jenkins with org shared libraries and no mandate to move | Keep Jenkins; add a GitHub Actions PR check only if it does not duplicate |
| Monorepo with heavy build graph, >20 min builds, many teams | GitHub Actions + Turborepo/Nx remote cache, or Buildkite if self-hosted control is required |
| Deploy is the whole pipeline (static site on Vercel/Netlify/Cloudflare) | Platform's own git integration for deploys **plus** Actions for tests; gate the deploy on CI |
| Compliance requires builds inside a private network | Self-hosted runners on the existing platform, not a new platform |
| Open-source library needing multi-OS/multi-version matrices | GitHub Actions (free for public repos, best matrix ergonomics) |

Do not run two CI systems on the same repo doing the same work. If one exists and works, extend it.

## Comparison

| | GitHub Actions | GitLab CI | CircleCI | Buildkite | Jenkins |
|---|---|---|---|---|---|
| Config | `.github/workflows/*.yml` | `.gitlab-ci.yml` | `.circleci/config.yml` | `.buildkite/pipeline.yml` | `Jenkinsfile` |
| Hosted runners | Linux/Windows/macOS/ARM | Linux/Windows/macOS | Linux/Windows/macOS/ARM | agents are yours | yours |
| Free tier | Unlimited for public repos; monthly minutes for private | Monthly minutes | Monthly credits | Free tier, you pay compute | Self-hosted only |
| Secrets scoping | Repo/org/environment | Project/group, protected/masked | Contexts | Agent-level | Credentials plugin |
| OIDC to clouds | Yes, first-class | Yes | Yes | Yes | Plugin |
| Reusable logic | Reusable workflows + composite actions | `include:` + `extends:` | Orbs | Plugins | Shared libraries |
| Matrix | Native, expressive | `parallel: matrix` | `matrix` in workflows | Native | Declarative `matrix` |
| Marketplace risk | Large - third-party actions run in your context; pin SHAs | Moderate | Orbs are versioned | Low | High (plugin sprawl) |
| Best at | Everything GitHub-native | GitLab-native DevOps incl. registry/environments | Fast caching, good UX | Hybrid/self-hosted at scale | Legacy/complex/on-prem |

## When to use something else

- **Vercel/Netlify/Cloudflare git integration** handles build+deploy well for frontends. Keep it, but do not let it be the only quality gate - it does not run your tests as a required check. Configure branch protection to require the Actions CI job, and let the platform deploy on merge.
- **Buildkite** when builds must run on your own infrastructure at scale with a hosted control plane.
- **Dagger / Earthly / Make** when the same pipeline must run identically locally and in CI - wrap them in whatever CI the repo already uses; they are not a CI platform replacement.
- **Nix / Bazel** repos: let the build tool own correctness, CI just invokes it with a cache.

## Runner choice

| Runner | When | Cost note |
|---|---|---|
| `ubuntu-latest` | Default for everything | 1x |
| `ubuntu-24.04`/pinned | When toolchain drift breaks builds | 1x, more stable |
| `ubuntu-latest-arm`/`ubuntu-24.04-arm` | ARM images, cheaper for many workloads | Often faster/cheaper |
| `windows-latest` | Windows-specific code/tests only | 2x |
| `macos-latest` | iOS/macOS builds and Safari tests only | 10x - keep jobs short, never in a matrix by default |
| Larger runners | Long builds where cores actually help | Bills by size; measure before adopting |
| Self-hosted | Private network access, GPUs, special hardware | Never run self-hosted runners on `pull_request` from public forks - untrusted code executes on your machine |

Pin `runs-on` to a specific version for release-critical jobs; `-latest` moves and will break a build eventually.

## Cost control

- `concurrency` with `cancel-in-progress` on PR workflows - stop paying for superseded runs.
- Path filters so docs-only PRs do not run the full suite.
- Cache aggressively; a cold `npm ci` on every job is the most common waste.
- Do not matrix an application across runtimes it does not ship on.
- Split fast checks (lint/typecheck, ~1 min) from slow ones (e2e) so failures come back early.
- Schedule expensive scans (full CodeQL, DAST, dependency review over the whole tree) nightly, not per push.
- macOS/Windows jobs only where genuinely needed.
- `actions/cache` on `~/.cache` for browsers, and `--with-deps` only when the runner image lacks them.
- Watch minutes: `gh api /repos/{owner}/{repo}/actions/runs --jq '[.workflow_runs[].run_duration_ms]|add/60000'`.

## Migration

**Travis / AppVeyor -> GitHub Actions**: straightforward; `script:` becomes `run:`, `matrix` maps directly. Travis is effectively dead for OSS - migrate.

**CircleCI -> GitHub Actions**: orbs become actions or plain `run:` steps; `workflows.jobs.requires` becomes `needs:`; contexts become environment secrets; `save_cache`/`restore_cache` becomes `actions/cache`.

**Jenkins -> GitHub Actions**: stages become jobs, shared libraries become reusable workflows or composite actions, credentials become secrets/OIDC. Migrate incrementally - run both, move one stage at a time, keep Jenkins as the source of truth until the Actions pipeline has been green for a full release cycle.

**GitLab CI -> GitHub Actions**: `stages` become `needs` chains, `rules:` become `if:` conditions, `services:` map directly, artifacts map to `actions/upload-artifact`, `.gitlab-ci.yml` `extends` becomes reusable workflows.

Migration checklist regardless of direction:

- [ ] Every job in the old pipeline has an equivalent or a documented reason for dropping it
- [ ] Secrets recreated in the new platform (values from the source of truth, not copied from logs)
- [ ] Branch protection updated to require the new check names
- [ ] Deploy credentials switched to OIDC where the target supports it
- [ ] Old pipeline disabled only after the new one has been green on main
- [ ] Badges, docs, and CONTRIBUTING updated
