---
name: secure-build
description: Build features, apps, websites, and APIs to a production standard - threat-model first, implement, then run repeated adversarial security passes and a UI de-generification pass before anything is called done. Use whenever the request is to build, add, implement, scaffold, redesign, or extend a feature, app, website, landing page, component, dashboard, or API; to harden, audit, or security-review code; to make something "production ready"; to strip generic AI-looking UI (gradient hero text, emoji badges, purple-to-pink headings, filler marketing copy); or to commit, push to GitHub, and deploy the result.
---

# Secure Build

Build it, then attack it, then de-genericize it, then prove it works. A feature is not done when it renders - it is done when a hostile reviewer, a security auditor, and a senior designer would all sign off.

## The loop

Phases run in order. Phases 3 and 4 are loops, not steps. Never skip to Phase 6 because the feature "works".

```
0 Recon ─ 1 Threat model ─ 2 Build ─┬─ 3 Security passes (loop until clean) ─┐
                                    └─ 4 UI passes (loop until clean) ───────┤
                                                                             │
                              6 Ship + deploy ── 5 Verify with evidence ─────┘
```

### Phase 0 - Recon (never skip, even for a "small" change)

Before writing a line:

- Detect stack, framework versions, package manager, test runner, lint/format config, CI, deploy target.
- Read the auth layer, the data access layer, and one existing feature end to end. Match its idioms - imports, error handling, naming, file layout, comment density.
- Find the existing security primitives before inventing new ones: auth middleware, permission helpers, validation schemas, sanitizers, rate limiters, logger, error types.
- Locate `.env`/`.env.example`, secret loading, and confirm nothing secret is already committed (`scripts/secret_scan.py`).

Anti-pattern: introducing a second auth pattern, a second validation library, or a second design system because the existing one was not read.

### Phase 1 - Threat model (5 minutes, always)

Answer in writing before building. Load `references/threat-model.md` for the method.

1. **Assets** - what data/capability does this touch that an attacker would want?
2. **Actors** - anonymous, authenticated user, other tenant's user, admin, insider, automated bot, compromised dependency.
3. **Trust boundaries** - every point where data crosses from less-trusted to more-trusted (browser->server, server->DB, server->third party, webhook->server, LLM output->code/DOM/shell).
4. **Abuse cases** - for each feature verb, write the malicious version. "User uploads avatar" -> "user uploads 4GB SVG containing script, named `../../../etc/passwd`, 500 times per second".
5. **Blast radius** - if this endpoint is fully compromised, what is reachable?

Output a short table of `threat -> control -> where implemented`. Every row must map to real code by the end of Phase 3.

### Phase 2 - Build

- Secure defaults first: deny by default, allowlist not denylist, parameterized queries, validated input at the boundary, typed output.
- Write the authorization check in the same commit as the endpoint, never "later".
- No secrets, tokens, connection strings, or real PII in code, tests, fixtures, logs, or comments.
- Prefer the platform primitive over hand-rolled crypto/auth/session/rate-limit code.
- Use `references/secure-patterns.md` for correct per-stack implementations (Node/Express, Next.js, Python, SQL, auth, uploads, webhooks, CORS, CSP).

### Phase 3 - Adversarial security passes (LOOP)

Run passes over the changed code. **Each pass uses a different lens**, and a pass that produces any finding is followed by a fix and a fresh pass. Exit only when a full pass over all lenses yields zero new findings, with a minimum of three passes.

| Pass | Lens | Question driving the read |
|---|---|---|
| 1 | Input | Where does untrusted data enter, and what is it interpolated into? (SQL, HTML, shell, path, template, URL, log, LLM prompt) |
| 2 | Access | For every read/write: is the caller authenticated, authorized *for this specific object*, and scoped to their tenant? |
| 3 | State & flow | Race conditions, replay, idempotency, order-of-operations, negative/overflow values, business-logic bypass (skipping payment, self-approval, negative quantity) |
| 4 | Secrets & exposure | Keys, tokens, PII in logs/errors/responses/client bundles/git history; verbose stack traces; over-fetching APIs |
| 5 | Dependency & config | New deps (typosquat, unmaintained, CVEs), lockfile integrity, headers, CORS, cookies, TLS, framework defaults left on (debug mode, admin panels, source maps) |

Method for each pass:
1. Read the diff line by line **as the attacker**, not as the author. Ask "what input makes this line do something else?"
2. For each finding record `severity | file:line | attack | fix`. Load `references/security-checklist.md` and walk it - it is the authoritative list, organized by layer.
3. Fix, then re-read the fix (fixes introduce bugs).
4. Run the automated tools in `references/verification.md` (secret scan, dependency audit, SAST) - tools catch what reading misses, reading catches what tools miss. Both are required.

Never mark a finding "won't fix" silently. Either fix it, or state the accepted risk and why, in the final report.

**Full-app requests** (build me an app/site from scratch) additionally require: auth flows, session/cookie config, security headers + CSP, rate limiting on every mutating and auth endpoint, generic error responses, structured logging without PII, and dependency audit clean. See the "Application baseline" section of `references/security-checklist.md`.

### Phase 4 - UI de-generification passes (LOOP, any user-visible surface)

Generic AI-generated UI is recognizable and it makes the product look untrustworthy. Load `references/ui-craft.md` and run it. Summary of what gets removed on sight:

- Gradient text headings, purple/indigo->pink gradients, gradient buttons and gradient blob backgrounds
- Emoji as icons or bullet points, emoji in headings, "✨/🚀/🔥" anywhere in product chrome
- Decorative pill badges ("AI-Powered", "New!", "Blazing Fast") that carry no information
- Filler copy: "Seamlessly...", "Unlock the power of...", "Take your X to the next level", "Effortlessly", "revolutionize", "elevate"
- Three-column feature grids of icon + 3-word title + two lines of nothing
- Uniform card grids with identical shadow/radius/padding and no hierarchy
- Centered everything, equal-weight everything, no typographic scale
- `shadow-2xl`, `rounded-3xl`, glassmorphism blur stacks used as decoration
- Fake social proof, fake logos, fake testimonials, fake metrics

Replace with: real content, a deliberate type scale, one restrained accent color, asymmetric layouts with a clear focal point, real states (loading/empty/error/dense), and motion that is fast and functional. Run `scripts/ui_slop_scan.py` on the UI directory - it flags the mechanical offenders - then do the judgment pass by eye. Loop until the scan is clean and the surface would pass as human-designed.

Accessibility is part of this pass, not optional: WCAG 2.2 AA contrast, keyboard reachability, focus visibility, labels, semantic landmarks, respected `prefers-reduced-motion`.

### Phase 5 - Verify with evidence

No claim without command output. Load `references/verification.md`. At minimum:

- Typecheck / build passes
- Tests pass, including tests written for the abuse cases from Phase 1 (authz denial, invalid input, rate limit, tampered token)
- Lint/format clean
- Secret scan clean, dependency audit clean or triaged
- The feature exercised for real (curl the endpoint, load the page, click the flow)

If something fails and is out of scope, say so explicitly with the output - never round a failure up to success.

### Phase 6 - Ship and deploy

Load `references/shipping.md` (git/GitHub) and `references/deployment.md` (platform-specific).

Ship order: secret-scan -> `.gitignore` sanity -> branch -> atomic commits -> push -> PR with the security summary in the body. Never commit to the default branch directly, never force-push shared branches, never commit `.env`.

**Attribution: commits and PRs are authored by the repository owner only.** Never add `Co-Authored-By: Claude`, "Generated with Claude Code", or any other AI/tool trailer or footer to a commit message, PR body, tag, or release note - strip them if present. Confirm `git config user.name`/`user.email` are the human author's before the first commit.

Deploy order: env vars set in the platform (not in the repo) -> migrations with a rollback path -> deploy -> smoke test the live URL -> verify security headers on the live response -> confirm rollback command works.

Ask before: creating a public repo, deploying to production, running destructive migrations, or rotating live credentials.

## Definition of done

Do not report completion until every line is true and evidenced:

- [ ] Threat table written; every threat maps to a control in code
- [ ] Three or more security passes; last pass produced zero new findings
- [ ] `references/security-checklist.md` walked for the layers this change touches
- [ ] Authorization verified per object, not just per route
- [ ] Automated scans run: secrets, dependencies, SAST where available
- [ ] UI pass clean: `scripts/ui_slop_scan.py` clean + judgment pass done + WCAG 2.2 AA
- [ ] Build, typecheck, tests, lint all green with output shown
- [ ] Feature exercised end to end for real
- [ ] Committed, pushed, PR body documents threats/controls/accepted risks
- [ ] Deployed and smoke-tested, or deployment steps handed over explicitly

## Bundled resources

| File | Read when |
|---|---|
| `references/threat-model.md` | Phase 1 - STRIDE prompts, abuse-case templates, trust boundary map |
| `references/security-checklist.md` | Phase 3 - the full checklist by layer; the authoritative list |
| `references/secure-patterns.md` | Phase 2/3 - correct code per stack: SQL, auth, sessions, uploads, CORS, CSP, webhooks, LLM |
| `references/ui-craft.md` | Phase 4 - the banned-pattern catalogue and what to do instead |
| `references/verification.md` | Phase 5 - exact commands per ecosystem for tests, scanners, a11y, perf |
| `references/deployment.md` | Phase 6 - per-platform deploy + hardening (Vercel, Cloudflare, AWS, Fly, Docker/VPS...) |
| `references/shipping.md` | Phase 6 - git hygiene, GitHub repo creation, PR content, branch protection |
| `scripts/secret_scan.py` | Phase 0 and before every commit |
| `scripts/ui_slop_scan.py` | Phase 4, on directories containing UI code |
