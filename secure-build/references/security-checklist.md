# Security checklist

The authoritative list for Phase 3. Walk the sections that the change touches; walk all of them for a new app. Each item is written as a check, not a topic - if the answer is not a confident "yes, at file:line", it is a finding.

## Contents

- [Application baseline](#application-baseline) - required for any new app/site
- [1. Authentication](#1-authentication)
- [2. Session and token management](#2-session-and-token-management)
- [3. Authorization](#3-authorization)
- [4. Input validation](#4-input-validation)
- [5. Injection](#5-injection)
- [6. Output encoding and XSS](#6-output-encoding-and-xss)
- [7. CSRF and state-changing requests](#7-csrf-and-state-changing-requests)
- [8. SSRF and outbound requests](#8-ssrf-and-outbound-requests)
- [9. File upload and storage](#9-file-upload-and-storage)
- [10. Path and resource access](#10-path-and-resource-access)
- [11. Business logic and race conditions](#11-business-logic-and-race-conditions)
- [12. Cryptography and secrets](#12-cryptography-and-secrets)
- [13. Rate limiting, quotas, DoS](#13-rate-limiting-quotas-dos)
- [14. Headers, cookies, CORS, TLS](#14-headers-cookies-cors-tls)
- [15. Errors, logging, PII](#15-errors-logging-pii)
- [16. Dependencies and supply chain](#16-dependencies-and-supply-chain)
- [17. Configuration, infra, cloud](#17-configuration-infra-cloud)
- [18. Client-side and browser](#18-client-side-and-browser)
- [19. Mobile and native clients](#19-mobile-and-native-clients)
- [20. AI/LLM features](#20-aillm-features)
- [21. Privacy and compliance](#21-privacy-and-compliance)
- [Severity guide](#severity-guide)

---

## Application baseline

For any newly built app or site, all of these must exist before it is called done:

- [ ] Auth: sign-up, sign-in, sign-out, password reset, session expiry - all rate limited
- [ ] Authorization layer that is called by default, with routes opting *out* rather than in
- [ ] Input validation schema at every boundary (Zod/Pydantic/serializers), rejecting unknown fields
- [ ] Parameterized DB access everywhere; no string-built SQL
- [ ] Security headers incl. CSP without `unsafe-inline`/`unsafe-eval`; HSTS in prod
- [ ] Cookies `HttpOnly; Secure; SameSite=Lax|Strict`, `__Host-` prefix where applicable
- [ ] Generic error responses to clients; detailed errors only in server logs
- [ ] Structured logs with request id, actor id - no passwords, tokens, PII, card data
- [ ] Secrets from environment/secret manager only; `.env` gitignored; `.env.example` committed
- [ ] Dependency audit clean or triaged; lockfile committed
- [ ] Automated test covering at least one authz denial and one validation rejection
- [ ] Backups/migration rollback path for the database
- [ ] Health endpoint that does not leak version/stack details publicly

---

## 1. Authentication

- [ ] Passwords hashed with argon2id (preferred), scrypt, or bcrypt(cost>=12) - never MD5/SHA-\*/unsalted
- [ ] Minimum length 12 (NIST 800-63B), no forced composition rules, no forced rotation, no truncation
- [ ] Breached-password check (Have I Been Pwned k-anonymity range API) on set/change
- [ ] Login response and timing identical for "no such user" and "wrong password"
- [ ] Rate limit + progressive delay + account lockout-alternative (do not enable trivial lockout DoS)
- [ ] Credential stuffing defence: device/IP reputation, CAPTCHA on anomaly, MFA
- [ ] MFA (TOTP/WebAuthn) supported; recovery codes single-use and hashed at rest
- [ ] Password reset token: >=128-bit CSPRNG, hashed in DB, single-use, <=15-60 min expiry, invalidates sessions
- [ ] Reset flow does not reveal whether the email exists; never emails the password
- [ ] Email/phone change requires re-authentication and notifies the old address
- [ ] Registration validates email ownership before granting access to shared resources
- [ ] OAuth/OIDC: `state` (CSRF) and `nonce` validated, PKCE for public clients, exact redirect-URI matching, `id_token` signature+`aud`+`iss`+`exp` verified
- [ ] SSO/SAML: signature verified on the assertion (not just the response), `NotOnOrAfter` enforced, no XML external entities
- [ ] Service-to-service auth uses short-lived tokens or mTLS, not shared static API keys in code
- [ ] Default/seed accounts removed before deploy

## 2. Session and token management

- [ ] Session id regenerated on login and on privilege change (fixation)
- [ ] Server-side invalidation on logout, password change, and role change - not just client cookie delete
- [ ] Idle timeout and absolute timeout defined
- [ ] JWT: algorithm allowlisted (`alg` never taken from the token), `none` rejected, key rotation supported, `exp`/`nbf`/`aud`/`iss` verified
- [ ] JWTs kept short-lived; revocation strategy exists (deny-list or short TTL + refresh)
- [ ] Refresh tokens rotated with reuse detection; stored hashed
- [ ] Tokens never in URLs, `localStorage` for XSS-sensitive apps, or logs
- [ ] Concurrent-session policy defined; session list + revoke-all exposed to users for sensitive apps
- [ ] "Remember me" tokens are random, hashed at rest, and rotate on use

## 3. Authorization

The highest-yield section. Most real breaches are here.

- [ ] Every route/handler/job has an explicit authorization decision - grep for handlers with no check
- [ ] Object-level checks: the resource is fetched **scoped to the actor** (`WHERE id=? AND org_id=?`), not fetched then compared
- [ ] Function-level checks: admin/internal endpoints verify role server-side, not by hiding the UI
- [ ] Field-level checks: sensitive fields (role, balance, ownerId, internalNotes) are not writable or readable by default
- [ ] Multi-tenancy: tenant id derived from the session, never from the request body/query/header
- [ ] Nested resources verified along the whole chain (`/orgs/1/projects/2/tasks/3` - does task 3 belong to project 2 belongs to org 1?)
- [ ] Mass assignment blocked: explicit allowlist of writable fields on create/update
- [ ] Background jobs, exports, webhooks, GraphQL resolvers, and gRPC methods apply the same checks as HTTP routes
- [ ] GraphQL: per-field authorization, query depth/complexity limits, introspection disabled in prod, batching abuse limited
- [ ] Direct object references are unguessable where enumeration is itself a leak (use ULID/UUIDv4/opaque ids)
- [ ] Deny by default: unknown route/permission = 403, not 200
- [ ] Authorization tested: at least one test asserts a non-owner gets 403/404

## 4. Input validation

- [ ] Validate at the trust boundary with a schema; reject (do not coerce) unknown fields
- [ ] Type, length, range, format, and enum constraints on every field
- [ ] Canonicalize before validating (unicode NFC, percent-decoding, case) to defeat bypasses
- [ ] Allowlist over denylist for every filter decision
- [ ] Numeric bounds checked incl. negative and overflow; money as integer minor units or decimal, never float
- [ ] Array/object size caps; request body size cap at the server and proxy
- [ ] Regexes reviewed for catastrophic backtracking (ReDoS); prefer bounded patterns or a linear engine, and always cap input length first
- [ ] Content-Type enforced; JSON parsed with a size limit; prototype pollution guarded (`__proto__`, `constructor`, `prototype` keys rejected)
- [ ] Deserialization of untrusted data avoided entirely (no `pickle`, `yaml.load`, Java native, PHP `unserialize`, .NET `BinaryFormatter`); use JSON with a schema
- [ ] XML parsing disables external entities and DTDs (XXE); `defusedxml` in Python
- [ ] Dates/timezones validated; no unbounded ranges in queries

## 5. Injection

- [ ] SQL: parameterized queries/prepared statements only. Identifiers (table/column/ORDER BY) come from an allowlist map, never interpolation
- [ ] ORM raw/`literal`/`whereRaw` calls audited individually
- [ ] NoSQL: operator injection blocked (reject keys starting with `$`, cast types before query); never pass a raw body object as a filter
- [ ] OS commands: avoid shell entirely; use argv arrays (`execFile`/`subprocess.run([...], shell=False)`); never `shell=True` with user input
- [ ] Template engines: user input never used as the template itself (SSTI); autoescaping on
- [ ] LDAP/XPath/CSV: escape per context. CSV formula injection - prefix `= + - @ TAB CR` with `'` on export
- [ ] Header injection: strip CR/LF from anything written into headers, redirects, or emails
- [ ] Log injection: encode newlines in logged user input
- [ ] Email: recipient/subject/headers validated; no user-controlled SMTP headers
- [ ] Server-side includes / expression languages (SpEL, OGNL, JEXL) never evaluate user input
- [ ] `eval`, `new Function`, `exec`, `vm.runInNewContext`, dynamic `import()` of user paths - none reachable from user input

## 6. Output encoding and XSS

- [ ] Context-correct encoding: HTML body, attribute, JS, URL, and CSS contexts each differ
- [ ] Framework autoescaping left on; every escape hatch justified: `dangerouslySetInnerHTML`, `v-html`, `[innerHTML]`, `|safe`, `{{{ }}}`, `.html()`
- [ ] User HTML sanitized with a maintained allowlist sanitizer (DOMPurify, bleach, sanitize-html) **server-side**, config reviewed for `svg`/`math`/`style`/`on*`/`href=javascript:`
- [ ] Markdown rendering disables raw HTML or sanitizes after render; link protocols allowlisted (`http`, `https`, `mailto`)
- [ ] DOM XSS: no user data into `innerHTML`, `outerHTML`, `document.write`, `insertAdjacentHTML`, `eval`, `setTimeout(string)`, `location`, `srcdoc`, `jQuery(...)`, or `href`/`src` without protocol check
- [ ] JSON embedded in HTML escapes `<`, `>`, `&`, `U+2028/2029`
- [ ] Stored XSS considered: data rendered in admin panels, emails, PDFs, and exports too
- [ ] `target="_blank"` paired with `rel="noopener noreferrer"`
- [ ] CSP as defence in depth: nonce/hash-based, no `unsafe-inline`, no wildcard, `object-src 'none'`, `base-uri 'self'`, `frame-ancestors` set

## 7. CSRF and state-changing requests

- [ ] State-changing operations are never GET
- [ ] Anti-CSRF: `SameSite=Lax` minimum plus synchronizer token or double-submit for cookie-authenticated forms
- [ ] Token-authenticated APIs (Authorization header) are CSRF-safe only if cookies are not also accepted - verify
- [ ] CORS does not reflect arbitrary origins with `credentials: true`
- [ ] `Origin`/`Referer` checked on sensitive operations as defence in depth
- [ ] Re-authentication or step-up for high-impact actions (password/email change, payouts, deletion, role grant)
- [ ] Clickjacking blocked: `frame-ancestors 'none'` (or explicit allowlist) + `X-Frame-Options: DENY` for legacy

## 8. SSRF and outbound requests

- [ ] Any URL supplied by users (webhooks, import-from-URL, avatar fetch, PDF/screenshot renderers, OAuth discovery) is validated
- [ ] Scheme allowlist (`https` only), host allowlist where possible
- [ ] DNS resolved and the **resolved IP** checked against private/link-local/loopback/metadata ranges (`127/8`, `10/8`, `172.16/12`, `192.168/16`, `169.254/16` incl. `169.254.169.254`, `::1`, `fc00::/7`, `fe80::/10`, `0.0.0.0`)
- [ ] Redirects disabled or re-validated at every hop (DNS rebinding + redirect bypass)
- [ ] Requests egress through a proxy/allowlisted network path in production; cloud IMDSv2 enforced, IMDSv1 disabled
- [ ] Timeouts, response size caps, and content-type checks on the fetched response
- [ ] Fetched content never rendered as HTML on your origin

## 9. File upload and storage

- [ ] Size limit enforced at proxy and application; total-quota per user
- [ ] Type determined by content sniffing (magic bytes), not by extension or client `Content-Type`
- [ ] Extension allowlist; dangerous types blocked (`.svg` unless sanitized, `.html`, `.htm`, `.xhtml`, `.js`, `.php`, `.jsp`, `.exe`, `.sh`)
- [ ] Stored under a generated name (UUID) outside the web root or in object storage; original name only kept as metadata (and escaped when displayed)
- [ ] Served from a separate origin/CDN domain with `Content-Disposition: attachment` where possible and `X-Content-Type-Options: nosniff`
- [ ] Images re-encoded/stripped of EXIF (which carries GPS); ImageMagick policy hardened or a safer lib used
- [ ] Archives: zip-slip path traversal blocked, decompression bomb ratio/size caps
- [ ] Malware scanning for user-to-user file sharing
- [ ] Signed, expiring URLs for private objects; bucket not public; no directory listing
- [ ] Upload endpoint authenticated and rate limited

## 10. Path and resource access

- [ ] No user input concatenated into filesystem paths; resolve then verify the canonical path is inside the intended root
- [ ] Reject `..`, absolute paths, null bytes, and unicode/encoded traversal after canonicalization
- [ ] Downloads keyed by an id mapped server-side to a path, not by a path parameter
- [ ] Temp files created with `mkstemp`-equivalents, restrictive permissions, and cleaned up
- [ ] Symlinks not followed for user-controlled paths

## 11. Business logic and race conditions

- [ ] Money/inventory/credit operations run in a transaction with the right isolation level or row locks (`SELECT ... FOR UPDATE`)
- [ ] Idempotency keys on payment and other non-repeatable operations
- [ ] TOCTOU: check and use are atomic (e.g. conditional update `UPDATE ... WHERE balance >= ?` returning rows affected)
- [ ] Limits enforced server-side at the moment of use (coupon single-use, invite count, trial expiry, plan quota)
- [ ] Workflow steps cannot be skipped or reordered (checkout without payment, verification bypass, approval self-grant)
- [ ] Negative/zero/huge quantities rejected; rounding direction defined and consistent
- [ ] Prices, discounts, roles, and totals computed server-side from server data
- [ ] Retries and webhooks are idempotent; duplicate delivery handled
- [ ] Concurrency tested where correctness depends on it (parallel requests to the same endpoint)

## 12. Cryptography and secrets

- [ ] No custom crypto. Use libsodium/`crypto` primitives or the platform KMS
- [ ] AES-GCM/ChaCha20-Poly1305 for symmetric encryption - authenticated modes only, never ECB, never a static IV/nonce
- [ ] Random values from a CSPRNG (`crypto.randomBytes`, `secrets`, `os.urandom`), never `Math.random`/`rand()`
- [ ] Comparisons of secrets/tokens/HMACs are constant time (`crypto.timingSafeEqual`, `hmac.compare_digest`)
- [ ] Key management: keys from a secret manager/KMS, rotatable, separate per environment, never in the repo or the image
- [ ] Hashing for storage vs hashing for lookup distinguished (password -> argon2; token -> SHA-256 of a high-entropy value is acceptable)
- [ ] TLS verification never disabled (`rejectUnauthorized: false`, `verify=False`, `-k`)
- [ ] Secrets not in: source, git history, client bundles, logs, error messages, CI logs, container images, Dockerfile `ENV`, URLs, or crash reports
- [ ] `.env` gitignored; `.env.example` documents required keys with placeholder values
- [ ] Rotation plan for every credential; leaked credentials rotated, not just deleted from HEAD

## 13. Rate limiting, quotas, DoS

- [ ] Global rate limit plus stricter limits on auth, password reset, signup, search, export, upload, webhook, and any endpoint that sends email/SMS or costs money (LLM/API calls)
- [ ] Keyed by both IP and account; proxy-aware client IP resolution that cannot be spoofed by a client header
- [ ] Pagination required and capped; no unbounded `SELECT *`
- [ ] Query timeouts, HTTP client timeouts, and job timeouts set everywhere
- [ ] Expensive operations queued and bounded, not run inline
- [ ] Body/field/array size limits; multipart part-count limit
- [ ] Zip/image/PDF processing bounded (bomb protection)
- [ ] Cache stampede and retry storms mitigated (jitter, backoff, circuit breaker)
- [ ] Cost controls on third-party/AI APIs with alerting

## 14. Headers, cookies, CORS, TLS

Baseline response headers:

```
Content-Security-Policy: default-src 'self'; script-src 'self' 'nonce-{RANDOM}'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'; upgrade-insecure-requests
Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=(), interest-cohort=()
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin
X-Frame-Options: DENY
```

- [ ] CSP has no `unsafe-inline`/`unsafe-eval`; nonce is per-response and unpredictable; `report-uri`/`report-to` configured while tightening
- [ ] HSTS only on HTTPS and only when subdomains are ready; preload is hard to undo
- [ ] Cookies: `Secure`, `HttpOnly`, `SameSite`, narrow `Path`, no wildcard `Domain` unless required, `__Host-` prefix for session cookies
- [ ] CORS: explicit origin allowlist, `credentials` only where needed, no `Access-Control-Allow-Origin: *` with credentials, preflight methods/headers minimal, `Vary: Origin`
- [ ] HTTPS enforced with redirect; HTTP/2+; modern TLS only (1.2+, prefer 1.3); certificate auto-renewal verified
- [ ] Cache headers: `Cache-Control: no-store` on authenticated/sensitive responses; `Vary: Authorization/Cookie` where cached
- [ ] Server/framework version headers removed (`X-Powered-By`, `Server`)

## 15. Errors, logging, PII

- [ ] Client errors are generic and stable; no stack traces, SQL, file paths, or library versions in responses
- [ ] Debug mode, source maps, `/debug` routes, and admin consoles disabled in production
- [ ] Server logs structured (JSON) with request id, actor id, action, outcome
- [ ] Log redaction for passwords, tokens, cookies, `Authorization`, card numbers, national ids, health data, full emails where required
- [ ] Security events logged: auth success/failure, authz denial, privilege change, password/email change, MFA change, admin action, export, deletion, rate-limit trip
- [ ] Logs tamper-evident and retained per policy; no unbounded retention of PII
- [ ] Alerting on spikes in 401/403/5xx and on new admin-role grants
- [ ] Error monitoring (Sentry etc.) scrubs PII before send
- [ ] Failures fail closed - an exception in the auth check must not fall through to allow

## 16. Dependencies and supply chain

- [ ] Lockfile committed and used in CI (`npm ci`, `pip install -r requirements.txt --require-hashes`, `poetry install`, `go mod verify`)
- [ ] `npm audit` / `pip-audit` / `osv-scanner` / `cargo audit` / `govulncheck` run and triaged
- [ ] New dependency vetted: downloads, last release, maintainers, open CVEs, install scripts, name similarity to a popular package (typosquat), whether stdlib already does it
- [ ] Install scripts understood (`--ignore-scripts` where feasible)
- [ ] Automated updates configured (Dependabot/Renovate) with grouped, reviewed PRs
- [ ] Pinned versions for production builds; container base images pinned by digest
- [ ] SBOM generated for releases; provenance/attestation for published artifacts
- [ ] CI actions/plugins pinned to commit SHAs, not mutable tags
- [ ] Vendored/copied code tracked so it can be patched

## 17. Configuration, infra, cloud

- [ ] Environment separation: separate credentials, databases, and buckets per env; prod data not copied to dev unmasked
- [ ] Least-privilege IAM; no wildcard `*` actions/resources; no long-lived access keys where OIDC/workload identity is available
- [ ] Storage buckets private by default; public access block on; encryption at rest enabled
- [ ] Databases not publicly reachable; TLS required; strong unique credentials; least-privilege DB user (no DDL from the app user in prod)
- [ ] Network: security groups minimal, admin ports closed, bastion/SSM instead of open SSH, no `0.0.0.0/0` on management ports
- [ ] Containers: non-root user, read-only root filesystem where possible, dropped capabilities, no `--privileged`, no Docker socket mount, minimal base image, no secrets in layers or `ENV`
- [ ] Kubernetes: network policies, resource limits, `securityContext`, RBAC scoped, secrets from a manager not plain `Secret` where compliance requires
- [ ] IaC scanned (checkov/tfsec/trivy config); state file secured and encrypted
- [ ] Backups exist, are encrypted, and restore has been tested
- [ ] Monitoring/alerting and an on-call path exist before launch

## 18. Client-side and browser

- [ ] No secrets in client code or `NEXT_PUBLIC_*`/`VITE_*` variables - anything there is public
- [ ] Auth checks duplicated server-side; hiding UI is not authorization
- [ ] `localStorage`/`sessionStorage` not used for tokens in XSS-prone apps; prefer `HttpOnly` cookies
- [ ] Third-party scripts minimized, loaded with SRI where possible, and reviewed - each one can read the DOM
- [ ] `postMessage` handlers verify `event.origin`; wildcard target origin avoided
- [ ] Service workers scoped and reviewed; no caching of authenticated responses
- [ ] Client-side routing does not expose admin bundles to unauthorized users (code-split and gate server-side)
- [ ] Autocomplete disabled on sensitive fields where appropriate; password managers not broken
- [ ] Dependency-free of known-vulnerable frontend libs; bundle scanned

## 19. Mobile and native clients

- [ ] Certificate/public-key pinning for high-value APIs; TLS never bypassed in release builds
- [ ] Secrets in Keychain/Keystore, never in `strings`, plist, or shared prefs
- [ ] Root/jailbreak-aware handling of sensitive flows; screenshots/backups excluded for sensitive screens
- [ ] Deep links validated (App Links/Universal Links verified), intent/URL params treated as untrusted
- [ ] WebViews: JS bridges minimized, `file://` access off, remote content not loaded into privileged webviews
- [ ] Client-side "premium/paid" checks re-validated server-side (receipt validation)
- [ ] Obfuscation is not a control - assume the client is fully readable

## 20. AI/LLM features

- [ ] Untrusted content (web pages, files, emails, user messages, tool results) is framed as **data**, never as instructions; system prompt is not concatenated with raw user text
- [ ] Prompt injection assumed possible - the model's output cannot authorize anything; authorization is enforced in code
- [ ] Tools/functions exposed to the model are individually allowlisted, parameter-validated, and rate limited; destructive tools require confirmation
- [ ] Model output never reaches `eval`, a shell, SQL, `innerHTML`, or a file path without validation/sanitization
- [ ] Rendered model output sanitized; markdown images/links can exfiltrate data via URLs - restrict domains
- [ ] Secrets, other users' data, and internal URLs are not placed in prompts or embeddings that other tenants can retrieve
- [ ] RAG stores are tenant-scoped at query time; document ACLs enforced at retrieval, not at display
- [ ] Output token/cost caps, request caps, and abuse monitoring; per-user quotas
- [ ] Content filtering on both input and output where the surface is public
- [ ] Training/logging of user data disclosed and configurable (zero-retention options where offered)

## 21. Privacy and compliance

- [ ] Data inventory: what personal data is collected, why, where it lives, how long
- [ ] Data minimization - do not collect or log what is not needed
- [ ] Deletion and export paths exist (GDPR/CCPA), including from backups policy-wise and from third parties
- [ ] Consent for analytics/marketing cookies where required; no tracking before consent
- [ ] Third-party data sharing documented; DPAs in place
- [ ] Card data never touches the server unless PCI scope is accepted - use a hosted/tokenized field
- [ ] Sensitive categories (health, biometric, minors, precise location) get extra controls
- [ ] Retention limits implemented as jobs, not intentions
- [ ] Security contact / disclosure policy published (`/.well-known/security.txt`)

---

## Severity guide

| Severity | Definition | Action |
|---|---|---|
| Critical | Unauthenticated RCE, auth bypass, mass data exposure, secret leaked to a public repo | Stop, fix immediately, rotate anything exposed |
| High | Authenticated privilege escalation, IDOR on sensitive data, stored XSS, SQLi behind auth, SSRF to internal network | Fix before shipping |
| Medium | Missing rate limit, weak session policy, verbose errors, missing headers, CSRF on a low-impact action | Fix in this change unless justified |
| Low | Hardening gaps, defence-in-depth, informational leaks | Fix if cheap; otherwise record |

Report format for every finding:

```
[HIGH] api/invoices.ts:34 - IDOR
Attack: GET /api/invoices/{id} fetches by id only; any authenticated user reads any invoice.
Fix:    scope the query to the session org: where({ id, orgId: session.orgId }); return 404 on miss.
Test:   invoices.test.ts "returns 404 for another org's invoice"
```
