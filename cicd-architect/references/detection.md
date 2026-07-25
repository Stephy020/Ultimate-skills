# Stack detection

`scripts/detect_stack.py` does the mechanical pass. This file is for confirming and filling gaps: what each marker file means, and where the real commands live.

## Contents

- [Marker files](#marker-files)
- [Finding the real commands](#finding-the-real-commands)
- [Runtime version pins](#runtime-version-pins)
- [Monorepo signals](#monorepo-signals)
- [Test service dependencies](#test-service-dependencies)
- [Deploy target signals](#deploy-target-signals)
- [Existing CI](#existing-ci)
- [Questions worth asking the user](#questions-worth-asking-the-user)

## Marker files

| File | Means | CI implications |
|---|---|---|
| `package.json` + `pnpm-lock.yaml` | pnpm project | `pnpm/action-setup` before `setup-node`, cache `pnpm store` |
| `package.json` + `yarn.lock` | yarn (check `.yarnrc.yml` for berry) | Berry: `yarn install --immutable`, cache `.yarn/cache` |
| `package.json` + `bun.lockb`/`bun.lock` | bun | `oven-sh/setup-bun`, `bun install --frozen-lockfile` |
| `package.json` only, no lockfile | reproducibility problem | Flag it; `npm install` in CI is non-deterministic |
| `tsconfig.json` | TypeScript | Add a typecheck job (`tsc --noEmit`) even if the build does it |
| `pyproject.toml` + `uv.lock` | uv | `astral-sh/setup-uv`, `uv sync --frozen` |
| `pyproject.toml` + `poetry.lock` | poetry | `poetry install --no-interaction`, cache `~/.cache/pypoetry` |
| `requirements.txt` | pip | Pin with hashes if security matters; cache `~/.cache/pip` |
| `tox.ini`/`noxfile.py` | multi-env test matrix | Let tox/nox own the matrix, do not duplicate it |
| `go.mod` | Go modules | `go test ./... -race`, cache is built into `setup-go` |
| `Cargo.toml` | Rust | `Swatinem/rust-cache`, clippy with `-D warnings` |
| `pom.xml` / `build.gradle[.kts]` | Maven / Gradle | `setup-java` with `cache: maven|gradle` |
| `Gemfile` | Bundler | `ruby/setup-ruby` with `bundler-cache: true` |
| `composer.json` | PHP | `shivammathur/setup-php`, cache `~/.composer/cache` |
| `*.csproj`/`*.sln` | .NET | `actions/setup-dotnet`, `dotnet restore` cache via lock files |
| `mix.exs` | Elixir | `erlef/setup-beam`, cache `deps` and `_build` |
| `pubspec.yaml` | Dart/Flutter | `subosito/flutter-action` |
| `Package.swift`/`*.xcodeproj` | Swift/iOS | macOS runner (10x cost) - keep those jobs minimal |
| `Dockerfile` | container build | buildx + registry cache + Trivy scan + SBOM |
| `docker-compose.yml` | local services | Mirror them as CI service containers |
| `*.tf` | Terraform | fmt/validate/plan on PR, apply gated by environment |
| `Chart.yaml` | Helm | `helm lint`, `helm template` diff |
| `.pre-commit-config.yaml` | pre-commit hooks | Run `pre-commit run --all-files` as the lint job |

## Finding the real commands

Never guess. In priority order:

1. `package.json` `scripts` - the project's own vocabulary
2. `Makefile` / `justfile` / `Taskfile.yml` targets
3. `pyproject.toml` `[tool.*]` sections, `tox.ini` envlist, `noxfile.py`
4. `CONTRIBUTING.md` / `README.md` "Development" section
5. Existing CI config from any platform - it encodes what actually works
6. `.pre-commit-config.yaml` hooks

Copy them verbatim. If the project runs `pnpm vitest run --coverage`, the workflow runs exactly that, not `npm test`.

Watch for commands that only work locally: interactive prompts, watch mode (`vitest` without `run`, `jest --watch`), commands needing a `.env`, or a browser opening. CI needs the non-interactive variant (`CI=true` is set automatically by GitHub Actions and most runners).

## Runtime version pins

Use, in order: `.tool-versions` (asdf/mise) > `.nvmrc`/`.python-version`/`.ruby-version` > manifest field (`engines.node`, `requires-python`, `go` directive, `rust-toolchain.toml`) > latest LTS.

Put the version in one place and reference it, so it does not drift:

```yaml
env:
  NODE_VERSION: "22"
# or read the file directly:
- uses: actions/setup-node@v4
  with:
    node-version-file: .nvmrc
    cache: npm
```

Matrix on versions only when the project supports multiple (a library). An application ships one runtime - test that one and save the minutes.

## Monorepo signals

| Signal | Tool | Strategy |
|---|---|---|
| `turbo.json` | Turborepo | `turbo run build test --filter=...[origin/main]`, remote cache |
| `nx.json` | Nx | `nx affected -t lint test build --base=origin/main` |
| `pnpm-workspace.yaml` | pnpm workspaces | `pnpm -r` or filter by changed package |
| `lerna.json` | Lerna | usually legacy - check if Nx/Turbo replaced it |
| `go.work` | Go workspace | build/test each module |
| `Cargo.toml` `[workspace]` | Cargo workspace | `cargo test --workspace` |
| `apps/` + `packages/` layout | convention | path-filtered jobs |

For path filters, use `dorny/paths-filter` or `on.push.paths`. Critical trap: a required status check that is skipped by a path filter never reports and blocks the PR forever. Use a always-running aggregator job that depends on the conditional jobs and succeeds when they are skipped.

## Test service dependencies

Look in `docker-compose.yml`, `.env.example`, test setup files, and CI configs. Map each to a service container:

| Need | Service image | Health check |
|---|---|---|
| Postgres | `postgres:16-alpine` | `pg_isready -U postgres` |
| MySQL | `mysql:8` | `mysqladmin ping` |
| Redis | `redis:7-alpine` | `redis-cli ping` |
| MongoDB | `mongo:7` | `mongosh --eval "db.runCommand('ping')"` |
| Elasticsearch | `elasticsearch:8.x` | `curl localhost:9200/_cluster/health` |
| RabbitMQ | `rabbitmq:3-management` | `rabbitmq-diagnostics ping` |
| Kafka | `bitnami/kafka` | port check |
| S3 | `minio/minio` or localstack | `curl /minio/health/live` |
| Browsers | not a service | `npx playwright install --with-deps chromium` |
| Mail | `mailhog`/`mailpit` | port check |

Also detect migrations that must run before tests (`prisma migrate deploy`, `alembic upgrade head`, `rails db:schema:load`, `dbmate up`).

## Deploy target signals

| File | Target |
|---|---|
| `vercel.json`, `vercel.ts`, `.vercel/` | Vercel |
| `netlify.toml` | Netlify |
| `fly.toml` | Fly.io |
| `wrangler.toml`/`wrangler.jsonc` | Cloudflare Workers/Pages |
| `render.yaml` | Render |
| `railway.json`/`railway.toml` | Railway |
| `Procfile` | Heroku-style buildpack platform |
| `app.yaml` | Google App Engine |
| `apprunner.yaml` | AWS App Runner |
| `amplify.yml` | AWS Amplify |
| `serverless.yml` | Serverless Framework (AWS/other) |
| `template.yaml` with `AWSTemplateFormatVersion`/`Transform` | AWS SAM |
| `cdk.json` | AWS CDK |
| `k8s/`, `kustomization.yaml`, `Chart.yaml` | Kubernetes |
| `firebase.json` | Firebase Hosting |
| `.do/app.yaml` | DigitalOcean App Platform |
| none, but a `Dockerfile` | publish an image to GHCR, deploy target TBD |

Also check the git remote and any deploy badges in the README - they often reveal the real target.

## Existing CI

Read it before replacing it. It encodes tribal knowledge: flaky test retries, required env vars, special install steps, self-hosted runner labels, and which checks are required by branch protection.

Migration priority: `.travis.yml` and CircleCI free-tier repos usually should move to GitHub Actions. A working GitLab CI on a GitLab-hosted repo should stay on GitLab CI. Jenkins with org-wide shared libraries is a bigger decision than this skill should make alone - ask.

When extending existing GitHub Actions workflows: check `gh api repos/{owner}/{repo}/branches/main/protection` for required check names before renaming any job, or merges will block.

## Questions worth asking the user

Only these, and only when the answer cannot be inferred:

- Cloud account/project ids, region, and whether an OIDC role already exists
- Whether production deploys should be automatic on merge, or gated by approval
- Whether preview environments per PR are wanted (they cost money and can leak data)
- The package registry to publish to, and whether the package should be public
- Self-hosted runner requirements (compliance, GPUs, VPN access to internal services)

Everything else: infer it, do it, and report what was chosen.
