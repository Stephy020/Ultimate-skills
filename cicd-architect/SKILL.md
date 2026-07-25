---
name: cicd-architect
description: Detect a repository's stack and generate its complete CI/CD setup autonomously - pipeline choice, workflow files, caching, matrices, security gates, release automation, and deploy jobs - without asking the user to configure anything. Use when the request is to add, fix, speed up, secure, or audit CI/CD; to "set up GitHub Actions", pipelines, build/test automation, automated deploys, preview environments, or releases; when a repo has no CI; when builds are slow, flaky, or leaking secrets; or when migrating between CI platforms (Jenkins/CircleCI/Travis/GitLab -> GitHub Actions).
---

# CI/CD Architect

Read the repo, decide the pipeline, write it, validate it, and wire up the repository settings. The user should end up with working CI/CD without answering a questionnaire. Ask only about things that cost money, touch production, or cannot be inferred (cloud account ids, deploy targets, whether production deploys should be automatic).

## The loop

```
1 Detect ─ 2 Choose platform ─ 3 Design pipeline ─ 4 Generate ─ 5 Validate ─ 6 Configure repo ─ 7 Report
```

### Phase 1 - Detect

Run the bundled scanner first; it is faster and more complete than reading by hand:

```bash
python cicd-architect/scripts/detect_stack.py .            # human summary
python cicd-architect/scripts/detect_stack.py . --json     # machine readable
```

It reports: languages, package managers, runtime versions, frameworks, monorepo tooling, test/lint/build commands, containers, IaC, databases/services needed by tests, existing CI, and the likely deploy target.

Then confirm by hand what the scanner cannot know (read `references/detection.md` for the full signature table):

- The **real** commands: read `package.json` scripts, `Makefile`, `justfile`, `tox.ini`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `composer.json`, CONTRIBUTING.md. Never invent `npm test` if the project uses `pnpm vitest run`.
- Runtime version pins: `.nvmrc`, `.node-version`, `engines`, `.python-version`, `go.mod` toolchain, `rust-toolchain.toml`, `.tool-versions`, `.ruby-version`.
- Whether tests need services (Postgres/Redis/MySQL/Kafka), fixtures, or browsers (Playwright/Cypress).
- Where it deploys today: `vercel.json`/`vercel.ts`, `netlify.toml`, `fly.toml`, `wrangler.toml`, `Procfile`, `Dockerfile`, `k8s/`, `terraform/`, `serverless.yml`, `app.yaml`.
- Existing CI to migrate or extend: `.github/workflows/`, `.gitlab-ci.yml`, `.circleci/`, `Jenkinsfile`, `azure-pipelines.yml`, `bitbucket-pipelines.yml`, `.travis.yml`.

If CI already exists, **extend and fix it** rather than replacing it - unless it targets a platform the repo has left behind.

### Phase 2 - Choose the platform

Default to **GitHub Actions** when the remote is GitHub. Otherwise match the host: GitLab repo -> GitLab CI, Bitbucket -> Bitbucket Pipelines, Azure DevOps -> Azure Pipelines. Read `references/platform-selection.md` for the decision table, cost/limits comparison, and migration notes. Do not introduce a second CI platform alongside an existing working one.

### Phase 3 - Design the pipeline

Every pipeline gets these stages, in this order, with fast feedback first:

```
lint+format ─┐
typecheck ───┼─ (parallel) ─ test ─ build ─ security ─ [package] ─ [deploy preview] ─ [deploy prod]
             └─ commit hygiene
```

Non-negotiable properties of every generated pipeline:

| Property | Requirement |
|---|---|
| Triggers | `pull_request` + `push` to the default branch. Never build the same commit twice (use `pull_request` only, plus push to main) |
| Concurrency | `concurrency: {group: ${{ github.workflow }}-${{ github.ref }}, cancel-in-progress: true}` on PR workflows; **never** cancel-in-progress on deploy/release workflows |
| Permissions | Top-level `permissions: contents: read`; widen per job only where needed |
| Action pinning | Third-party actions pinned to a full commit SHA with a version comment; official `actions/*` at minimum a major tag, SHA preferred |
| Caching | Dependency cache keyed on the lockfile hash for every ecosystem present |
| Timeouts | `timeout-minutes` on every job (10-20 typical) so a hang does not burn an hour |
| Matrix | Only where it buys something: supported runtime versions, OS targets for a published library. Not for an app that ships one runtime |
| Secrets | Never in the workflow file; environment-scoped secrets; OIDC instead of static cloud keys |
| Failure output | Upload test reports/screenshots/coverage as artifacts on failure |
| Path filters | Skip irrelevant work in monorepos, but never skip a job that is a required status check (it will hang forever - use a "skipped-but-successful" job instead) |

Then add what the repo needs: containers, releases, preview environments, scheduled scans, docs deploys.

### Phase 4 - Generate

Start from `assets/workflows/` and adapt - do not write YAML from memory:

| Template | Use for |
|---|---|
| `node-ci.yml` | Node/TS: pnpm/npm/yarn/bun, lint, typecheck, test, build, matrix |
| `python-ci.yml` | Python: uv/poetry/pip, ruff, mypy, pytest with a Postgres service |
| `go-ci.yml` | Go: build, vet, race tests, golangci-lint, govulncheck |
| `rust-ci.yml` | Rust: fmt, clippy, test, cargo-audit |
| `docker-publish.yml` | Multi-arch build, cache, SBOM, sign, push to GHCR with attestation |
| `security.yml` | CodeQL, dependency review, secret scan, Trivy, SBOM upload |
| `release-please.yml` | Automated versioning, changelog, tags, GitHub Releases |
| `deploy.yml` | Preview on PR + production on main, with environments and approval |
| `monorepo-turbo.yml` | Turborepo/Nx affected-only builds with remote cache |
| `dependabot.yml` | Dependency updates grouped by ecosystem (goes in `.github/`, not `workflows/`) |

Write files to `.github/workflows/`. Keep each workflow single-purpose and named for what it does (`ci.yml`, `security.yml`, `release.yml`, `deploy.yml`). Read `references/github-actions.md` while adapting - it covers caching per ecosystem, service containers, reusable workflows, OIDC, environments, and the traps.

Also generate, when applicable: `.github/dependabot.yml`, `CODEOWNERS`, a PR template, and `.github/workflows/stale.yml` only if the repo is large enough to need it.

### Phase 5 - Validate before claiming it works

```bash
# syntax + action-level lint (best available)
npx --yes @action-validator/cli .github/workflows/ci.yml   # or:
actionlint                                                  # if installed
python -c "import yaml,sys,glob;[yaml.safe_load(open(f,encoding='utf-8')) for f in glob.glob('.github/workflows/*.yml')];print('yaml ok')"

# run the pipeline's own commands locally, exactly as CI will
npm ci && npm run lint && npm run typecheck && npm test && npm run build

# then in the repo
gh workflow list
gh workflow run ci.yml --ref <branch>     # workflow_dispatch must be enabled
gh run watch                              # or: gh run list --limit 5
gh run view <id> --log-failed
```

A pipeline that has never executed is not done. Push a branch, watch the run, fix failures, iterate until green. Read the actual failing log rather than guessing.

### Phase 6 - Configure the repository

Automate what the workflows depend on (read `references/pipeline-security.md` for the hardening rationale):

```bash
# required checks + review before merge
gh api -X PUT repos/{owner}/{repo}/branches/main/protection \
  -f "required_status_checks[strict]=true" -F "required_status_checks[contexts][]=ci" \
  -F "enforce_admins=true" -F "required_pull_request_reviews[required_approving_review_count]=1" \
  -F "restrictions=null"

gh api -X PATCH repos/{owner}/{repo} -F delete_branch_on_merge=true -F allow_auto_merge=true
gh api -X PUT repos/{owner}/{repo}/actions/permissions/workflow \
  -f default_workflow_permissions=read -F can_approve_pull_request_reviews=false

gh api -X PATCH repos/{owner}/{repo} \
  -f security_and_analysis='{"secret_scanning":{"status":"enabled"},"secret_scanning_push_protection":{"status":"enabled"}}'

# environments with approval for production
gh api -X PUT repos/{owner}/{repo}/environments/production \
  -F "reviewers[][type]=User" -F "reviewers[][id]=<user-id>"

gh secret set STRIPE_SECRET_KEY --env production      # never commit secrets
gh variable set NODE_VERSION --body "22"
```

List every secret/variable the pipeline needs and tell the user exactly which ones they must set, with the command. Never invent placeholder secret values.

### Phase 7 - Report

State: platform chosen and why, files created, what each workflow does, secrets the user must set (with commands), the run URL proving it passed, and anything deliberately left out.

## Attribution

Commits, PRs, tags, and release notes generated by this skill are authored by the repository owner. Never add `Co-Authored-By: Claude`, "Generated with Claude Code", or any other AI/tool trailer or footer, and strip them if present. Configure release automation (release-please, semantic-release, changesets) to use the repo owner's or a bot's identity, never an AI attribution.

## Definition of done

- [ ] Stack detected from real files, commands copied from the project's own scripts
- [ ] Workflows generated for: CI, security, and (where applicable) release, deploy, containers
- [ ] Least-privilege `permissions`, pinned actions, concurrency, timeouts, caching on every job
- [ ] No secret values in any file; OIDC used where a cloud provider is involved
- [ ] YAML validated and the pipeline actually executed green on a real run
- [ ] Branch protection, required checks, and Dependabot configured
- [ ] Required secrets/variables listed with the exact commands to set them
- [ ] Report delivered with the run URL

## Bundled resources

| File | Read when |
|---|---|
| `references/detection.md` | Phase 1 - file signature -> stack/command table for every major ecosystem |
| `references/platform-selection.md` | Phase 2 - platform decision table, limits, costs, migration paths |
| `references/github-actions.md` | Phase 3/4 - caching, services, matrices, reusable workflows, OIDC, traps |
| `references/pipeline-security.md` | Phase 4/6 - supply chain hardening, SAST/DAST/SCA gates, secrets, SLSA |
| `references/release-automation.md` | Phase 4 - versioning, changelogs, publishing to npm/PyPI/crates/GHCR |
| `references/deploy-targets.md` | Phase 4 - deploy jobs per platform, preview envs, canary, rollback |
| `references/other-platforms.md` | Phase 2/4 - GitLab CI, CircleCI, Azure Pipelines, Jenkins, Bitbucket |
| `assets/workflows/*.yml` | Phase 4 - starting templates; copy and adapt, do not write from memory |
| `scripts/detect_stack.py` | Phase 1 - always run first |
