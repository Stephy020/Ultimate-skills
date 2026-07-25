# Shipping to GitHub

Git and GitHub hygiene for the ship phase. The rule that matters most: **scan for secrets before the first commit**, because git history is forever and a public push means immediate rotation.

## Contents

- [Commit attribution](#commit-attribution)
- [Before the first commit](#before-the-first-commit)
- [Creating the repository](#creating-the-repository)
- [Branching and commits](#branching-and-commits)
- [Pull requests](#pull-requests)
- [Repository hardening](#repository-hardening)
- [If a secret was pushed](#if-a-secret-was-pushed)
- [Release tagging](#release-tagging)

## Commit attribution

Everything committed, tagged, or opened as a PR is authored **by the repository owner**. The agent is a tool, not a contributor.

Never add, and strip if present:

- `Co-Authored-By: Claude ...` or any other AI co-author trailer
- `Generated with Claude Code`, `🤖 Generated with ...`, or any tool footer in commit messages or PR bodies
- `Assisted-by:` / `AI-Generated:` trailers
- Any mention of the assistant in the commit subject, body, PR title, PR body, release notes, or changelog

Verify author identity before the first commit, and fix it if it is wrong:

```bash
git config user.name          # must be the human author
git config user.email         # must be the human author's email

# set per repo (preferred over --global when the machine is shared):
git config user.name  "Full Name"
git config user.email "author@example.com"
```

If a commit was already made with the wrong author or a tool trailer:

```bash
git commit --amend --author="Full Name <author@example.com>" -m "<clean message>"   # last commit, unpushed
git log -1 --format='%an <%ae>%n%b'                                                # verify
```

For a range of unpushed commits, rewrite with `git rebase --onto` or `git filter-repo --mailmap`; on a shared branch, ask before rewriting history.

The commit message describes the change, not who or what wrote it.

## Before the first commit

```bash
python secure-build/scripts/secret_scan.py .
git status --porcelain              # nothing unexpected staged
cat .gitignore                      # .env, node_modules, dist, .DS_Store, *.pem, *.key, coverage
```

`.gitignore` starting point (extend per stack):

```gitignore
.env
.env.*
!.env.example
node_modules/
dist/
build/
.next/
out/
coverage/
*.log
*.pem
*.key
*.p12
*.keystore
.DS_Store
.idea/
.vscode/*
!.vscode/extensions.json
__pycache__/
.venv/
venv/
*.sqlite
*.db
.terraform/
*.tfstate
*.tfstate.*
.secrets/
```

Commit `.env.example` with placeholder values so the required keys are documented.

## Creating the repository

Ask before creating anything public or pushing an existing codebase to a new remote.

```bash
gh auth status
gh repo create <owner>/<name> --private --source=. --remote=origin --description "..."
# public only when the user has said so explicitly:
gh repo create <owner>/<name> --public --source=. --remote=origin
git push -u origin main
```

If the repo already exists remotely:

```bash
git remote add origin https://github.com/<owner>/<name>.git
git branch -M main
git push -u origin main
```

Include in a new repo: `README.md` (what it is, how to run it, env vars needed), `LICENSE` if the user wants one, `.gitignore`, `.env.example`, and CI (generate it with the `cicd-architect` skill).

## Branching and commits

- Never commit directly to `main` on a shared repo; branch as `feat/<slug>`, `fix/<slug>`, `chore/<slug>`.
- Atomic commits: one logical change each, buildable at every commit.
- Conventional Commits, because release automation depends on them:

```
feat(invoices): add per-org scoping to invoice reads
fix(auth): regenerate session id on login to prevent fixation
chore(deps): bump next to 15.4.2
docs(readme): document required env vars
refactor(api): extract validation schemas
test(auth): cover rate limit on login
perf(list): paginate invoice query
BREAKING CHANGE: <describe> (in the body, triggers a major bump)
```

- Subject in imperative mood, <= 72 chars, no trailing period.
- Body explains *why*, not what the diff already shows. Reference the threat being closed for security fixes.
- Never `git push --force` to a shared branch; `--force-with-lease` on your own branch only.
- Never commit generated artifacts, `node_modules`, build output, or large binaries (use Git LFS if unavoidable).

## Pull requests

```bash
gh pr create --fill --base main --head feat/<slug>
gh pr view --web
```

PR body template for work done under this skill:

```markdown
## What
<one paragraph>

## Threat model
| Threat | Control | Where |
|---|---|---|
| Cross-tenant invoice read | org scoping in the repository layer | repo/invoices.ts:42 |

## Security passes
4 passes. Fixed: 2 HIGH (IDOR, missing rate limit), 1 MED (verbose error).
Scanners: secret_scan clean, `npm audit` 0 high, `semgrep --config=auto` 0 blocking.

## Accepted risks
<risk> - <why acceptable> - <tracking link>

## Verification
`tsc --noEmit` clean | 43 tests pass | `next build` ok | axe 0 violations

## UI
Slop scan clean. States implemented: loading/empty/error/dense. Contrast AA verified in both themes.

## Deploy notes
Migration `0007_add_org_id` runs before deploy. Rollback: restore snapshot `pre-0007`.
```

Keep PRs small enough to review. If the diff exceeds ~400 lines of logic, split it.

## Repository hardening

```bash
gh api -X PUT repos/{owner}/{repo}/branches/main/protection \
  -f "required_status_checks[strict]=true" \
  -F "required_status_checks[contexts][]=ci" \
  -F "enforce_admins=true" \
  -F "required_pull_request_reviews[required_approving_review_count]=1" \
  -F "restrictions=null"

gh api -X PATCH repos/{owner}/{repo} -F allow_auto_merge=true -F delete_branch_on_merge=true
gh api -X PUT repos/{owner}/{repo}/vulnerability-alerts       # Dependabot alerts
gh api -X PATCH repos/{owner}/{repo} -f security_and_analysis='{"secret_scanning":{"status":"enabled"},"secret_scanning_push_protection":{"status":"enabled"}}'
```

Also add: `CODEOWNERS`, `SECURITY.md` with a disclosure contact, Dependabot/Renovate config, and the CI workflows from the `cicd-architect` skill. Set the default `GITHUB_TOKEN` workflow permissions to read-only at the repo/org level.

For public repos, confirm before flipping visibility: history scan clean, no internal hostnames/IPs, no customer data in fixtures, no proprietary content, license chosen.

## If a secret was pushed

Treat it as compromised the moment it hits the remote - scrapers find public keys within minutes.

1. **Rotate the credential first.** Revoke the old one at the provider. This is the only step that actually fixes it.
2. Remove from history if required: `git filter-repo --invert-paths --path .env` (preferred) or BFG. Coordinate - it rewrites hashes for everyone.
3. Force-push the cleaned history, then ask GitHub Support to purge cached views if the repo was public.
4. Audit the provider's access logs for use of the key between exposure and rotation.
5. Add the pattern to the secret scanner and enable push protection so it cannot recur.

## Release tagging

```bash
git tag -a v1.2.0 -m "v1.2.0"
git push origin v1.2.0
gh release create v1.2.0 --generate-notes
```

Prefer automated releases driven by Conventional Commits (release-please, changesets, semantic-release) - see `cicd-architect/references/release-automation.md`. Publish artifacts with provenance/attestation where the ecosystem supports it.
