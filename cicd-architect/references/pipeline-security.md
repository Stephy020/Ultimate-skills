# Pipeline security

CI has write access to the repo, the registry, and production. It is the highest-value target in the stack and the least-reviewed code in the repo.

## Contents

- [Threat model](#threat-model)
- [Token and permission hygiene](#token-and-permission-hygiene)
- [Supply chain](#supply-chain)
- [Secrets](#secrets)
- [Security gates to add](#security-gates-to-add)
- [Gate policy](#gate-policy)
- [Artifact integrity](#artifact-integrity)
- [Repository settings](#repository-settings)
- [Incident response](#incident-response)

## Threat model

| Attacker | Path | Control |
|---|---|---|
| Malicious PR from a fork | `pull_request_target`, script injection, cache poisoning | `pull_request` only, no untrusted checkout with privileges, env-passed inputs |
| Compromised third-party action | Mutable tag repointed to malicious code | SHA pinning, minimal action usage, `step-security/harden-runner` |
| Compromised dependency | `postinstall` script exfiltrates `GITHUB_TOKEN` and env | `--ignore-scripts` where possible, egress filtering, least-privilege token |
| Insider / stolen credential | Pushes directly to main, or edits a workflow | Branch protection, required reviews incl. on `.github/**` via CODEOWNERS, signed commits |
| Log scraping | Secret printed by a build tool | No echoing, masked secrets, restricted log access on private repos |
| Cache poisoning | Attacker writes a poisoned cache on a PR branch consumed by main | Never cache executables built from untrusted code; key caches by lockfile hash |
| Registry takeover | Publish token leaked | OIDC/trusted publishing, environment-scoped secrets, provenance attestation |

## Token and permission hygiene

```yaml
permissions:
  contents: read          # default for everything

jobs:
  release:
    permissions:
      contents: write     # only the job that needs it
      id-token: write     # OIDC
      packages: write     # GHCR push
```

- Set the org/repo default workflow token to read-only:
  `gh api -X PUT repos/{owner}/{repo}/actions/permissions/workflow -f default_workflow_permissions=read`
- Restrict which actions can run at all:
  `gh api -X PUT repos/{owner}/{repo}/actions/permissions -f allowed_actions=selected` then set `github_owned_allowed`, `verified_allowed`, and an explicit patterns list.
- `persist-credentials: false` on checkout unless the job pushes.
- Prefer a GitHub App token (`actions/create-github-app-token`) over a personal PAT when cross-repo access is needed - scoped, short-lived, and not tied to a person.
- Never grant `write` on `pull_request` triggers from forks.

## Supply chain

```yaml
- uses: step-security/harden-runner@v2      # egress audit/block, tamper detection
  with:
    egress-policy: audit                    # start audit, then move to block with an allowlist

- uses: actions/dependency-review-action@v4 # blocks PRs introducing vulnerable/badly-licensed deps
  with:
    fail-on-severity: high
    deny-licenses: AGPL-3.0, GPL-3.0
```

Practices:

- Pin all third-party actions to SHAs; enable Dependabot for the `github-actions` ecosystem so pins stay current.
- Commit lockfiles; install with the frozen variant everywhere.
- Pin container base images by digest (`FROM node:22-alpine@sha256:...`).
- Generate an SBOM per release and attach it to the release/image.
- Attest build provenance (`actions/attest-build-provenance@v2`) for published artifacts and images - SLSA level 3 style guarantees with one step.
- Verify checksums/signatures for any binary downloaded in a workflow; never `curl | bash` an unpinned URL.
- Review `.github/**` changes as code: add `.github/ @org/security` to CODEOWNERS.

## Secrets

- Repository secrets for CI-only values; **environment secrets** for anything that touches production.
- Nothing secret in workflow files, `env:` defaults, artifacts, logs, or PR comments.
- Rotate on any exposure, and on schedule for long-lived credentials.
- Use OIDC instead of static keys for AWS/GCP/Azure/HashiCorp Vault/npm/PyPI wherever available.
- Fork PRs do not receive secrets - design jobs so the unprivileged path still gives useful feedback.
- Mask dynamically derived secrets explicitly: `echo "::add-mask::$VALUE"`.
- Keep a `.env.example` so CI can validate that every required variable is declared.

## Security gates to add

| Gate | Tool | Trigger |
|---|---|---|
| Secret scanning | GitHub secret scanning + push protection; `gitleaks` in CI | every push/PR |
| SAST | CodeQL (`github/codeql-action`) for supported languages; Semgrep otherwise | PR + weekly full scan |
| Dependency (SCA) | `dependency-review-action` on PR; `osv-scanner`/`npm audit`/`pip-audit`/`govulncheck`/`cargo audit` | PR + daily schedule |
| Container scan | `aquasecurity/trivy-action` (vuln + misconfig + secret) | on image build |
| IaC scan | `checkov`, `tfsec`, or `trivy config` | PR touching infra |
| License compliance | `dependency-review-action` deny-list, or `license-checker` | PR |
| DAST | OWASP ZAP baseline against a preview/staging URL | nightly or pre-release |
| Container runtime policy | admission policy / Kyverno | deploy time |
| SBOM | `anchore/sbom-action` (Syft) | on release |
| Signing | `sigstore/cosign-installer` + keyless sign | on publish |

Upload SARIF so findings appear in the Security tab and annotate PRs:

```yaml
- uses: github/codeql-action/upload-sarif@v3
  with: { sarif_file: results.sarif }
```

Requires `permissions: security-events: write`.

## Gate policy

Blocking vs advisory matters more than tool count - a pipeline that always fails gets bypassed.

| Finding | Policy |
|---|---|
| Verified leaked secret | Block, always |
| Critical/High vuln in a runtime dependency | Block |
| High vuln in a dev-only dependency | Warn, fix within a sprint |
| Medium/Low | Warn; batch weekly |
| New SAST finding introduced by the PR | Block |
| Pre-existing SAST findings | Baseline them; do not block unrelated PRs |
| IaC misconfig on a production path | Block |
| License violation | Block |
| DAST findings | Advisory on nightly; triage before release |

Give every gate an owner and a documented exception path (`allowlist` file with an expiry date and a reason). Silent long-lived suppressions are how gates rot.

## Artifact integrity

```yaml
permissions:
  contents: read
  packages: write
  id-token: write
  attestations: write

steps:
  - uses: docker/build-push-action@v6
    id: build
    with: { push: true, tags: ghcr.io/${{ github.repository }}:${{ github.sha }} }

  - uses: actions/attest-build-provenance@v2
    with:
      subject-name: ghcr.io/${{ github.repository }}
      subject-digest: ${{ steps.build.outputs.digest }}
      push-to-registry: true
```

Consumers verify with `gh attestation verify oci://ghcr.io/org/app:tag --owner org` or `cosign verify`. Publish npm with `--provenance`, PyPI via trusted publishing - both produce verifiable links from artifact to source commit and workflow.

## Repository settings

```bash
# read-only default token
gh api -X PUT repos/{owner}/{repo}/actions/permissions/workflow \
  -f default_workflow_permissions=read -F can_approve_pull_request_reviews=false

# branch protection with required checks and reviews
gh api -X PUT repos/{owner}/{repo}/branches/main/protection \
  -f "required_status_checks[strict]=true" -F "required_status_checks[contexts][]=ci" \
  -F "enforce_admins=true" \
  -F "required_pull_request_reviews[required_approving_review_count]=1" \
  -F "required_pull_request_reviews[dismiss_stale_reviews]=true" \
  -F "required_conversation_resolution=true" -F "restrictions=null"

# secret scanning + push protection
gh api -X PATCH repos/{owner}/{repo} \
  -f security_and_analysis='{"secret_scanning":{"status":"enabled"},"secret_scanning_push_protection":{"status":"enabled"}}'

# Dependabot alerts + security updates
gh api -X PUT repos/{owner}/{repo}/vulnerability-alerts
gh api -X PUT repos/{owner}/{repo}/automated-security-fixes

# fork PR workflows require approval from a maintainer
gh api -X PUT repos/{owner}/{repo}/actions/permissions/access -f access_level=none
```

Also: require signed commits on protected branches for high-assurance repos, add `CODEOWNERS` covering `.github/`, and enable "require approval for all outside collaborators" on workflow runs.

## Incident response

If CI is suspected compromised:

1. Disable Actions for the repo (`gh api -X PUT repos/{o}/{r}/actions/permissions -F enabled=false`).
2. Revoke and rotate every secret the workflow could read, including cloud roles and registry tokens.
3. Review recent runs for injected steps: `gh run list --limit 100`, and diff `.github/` history.
4. Check registries for artifacts published in the window; unpublish/yank and re-publish signed builds.
5. Audit the cloud side for role assumptions from the OIDC provider during the window.
6. Re-enable with pinned actions, read-only default permissions, and harden-runner in block mode.
