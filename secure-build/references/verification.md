# Verification

Nothing is "done" on assertion. Every claim in the final report maps to a command that was run and its output. Prefer the project's own scripts (`package.json` scripts, `Makefile`, `justfile`, `tox.ini`) over generic commands.

## Contents

- [Order of operations](#order-of-operations)
- [Build, types, tests, lint](#build-types-tests-lint)
- [Security scanners](#security-scanners)
- [Manual attack verification](#manual-attack-verification)
- [Accessibility](#accessibility)
- [Performance](#performance)
- [Tests worth writing](#tests-worth-writing)
- [Reporting](#reporting)

## Order of operations

Cheap and fast first, so failures surface early:

```
format/lint -> typecheck -> unit tests -> build -> secret scan -> dep audit -> SAST -> e2e/manual -> a11y -> perf
```

## Build, types, tests, lint

| Ecosystem | Typecheck / build | Test | Lint |
|---|---|---|---|
| Node/TS | `npx tsc --noEmit`, `npm run build` | `npm test`, `npx vitest run`, `npx jest --ci` | `npx eslint . --max-warnings=0`, `npx prettier --check .` |
| Next.js | `npx next build` | `npx playwright test` | `npx next lint` |
| Python | `mypy .` / `pyright` | `pytest -q --cov` | `ruff check .`, `ruff format --check .` |
| Go | `go build ./...`, `go vet ./...` | `go test ./... -race -cover` | `golangci-lint run` |
| Rust | `cargo check --all-targets` | `cargo test` | `cargo clippy -- -D warnings`, `cargo fmt --check` |
| Java | `mvn -q verify` / `gradle build` | `mvn test` | `spotbugs`, `checkstyle` |
| PHP | `composer validate` | `phpunit` | `phpstan analyse`, `php-cs-fixer --dry-run` |
| Ruby | `bundle exec rake` | `rspec` | `rubocop` |
| .NET | `dotnet build -warnaserror` | `dotnet test` | `dotnet format --verify-no-changes` |

Run tests with the race detector / concurrency flags where available - race conditions are a security class, not just a flake source.

## Security scanners

Tools do not replace the manual passes; they catch the mechanical subset. Run what is installable; skip loudly rather than silently.

**Secrets**

```bash
python secure-build/scripts/secret_scan.py .          # bundled, no install needed
gitleaks detect --no-banner --redact                  # if available
trufflehog filesystem . --only-verified               # verified-only, low noise
```

Also scan history before making a repo public: `gitleaks detect --log-opts="--all"`.

**Dependencies**

```bash
npm audit --omit=dev            # or: pnpm audit / yarn npm audit
osv-scanner scan source -r .    # multi-ecosystem, works on lockfiles
pip-audit                       # Python
govulncheck ./...               # Go, reachability-aware
cargo audit                     # Rust
bundle audit                    # Ruby
```

**SAST**

```bash
semgrep --config=auto --error                       # broad, fast
semgrep --config=p/owasp-top-ten --config=p/secrets
bandit -r . -ll                                     # Python
gosec ./...                                         # Go
npx eslint . --plugin security                      # JS, light
codeql database create ...                          # CI-grade, see cicd-architect
```

**Containers / IaC**

```bash
trivy fs --scanners vuln,secret,misconfig .
trivy image --severity HIGH,CRITICAL myimage:tag
hadolint Dockerfile
checkov -d .            # or: tfsec .
```

**Live HTTP surface**

```bash
curl -sSI https://staging.example.com | grep -iE 'content-security-policy|strict-transport|x-content-type|referrer-policy|permissions-policy|x-frame'
# headers graded: https://securityheaders.com, https://observatory.mozilla.org
nuclei -u https://staging.example.com -severity high,critical   # only against systems you own
```

Triage rule: a vulnerability in a dev-only dependency that is not reachable at runtime is recorded, not blocking. Anything reachable from user input is blocking.

## Manual attack verification

Automated tools do not find authorization bugs. Do these by hand for every new endpoint:

```bash
# 1. unauthenticated
curl -i https://app.local/api/invoices/123

# 2. authenticated as the WRONG user (expect 403/404, never 200)
curl -i -H "Cookie: session=$USER_B" https://app.local/api/invoices/123

# 3. mass assignment
curl -i -X PATCH -H "Cookie: session=$USER_B" -H 'content-type: application/json' \
  -d '{"name":"x","role":"admin","orgId":"other"}' https://app.local/api/me

# 4. injection probes
curl -i "https://app.local/api/search?q=%27%20OR%201%3D1--"
curl -i "https://app.local/api/search?q=<img src=x onerror=alert(1)>"

# 5. rate limit (expect 429 before 100)
for i in $(seq 1 100); do curl -s -o /dev/null -w '%{http_code} ' -X POST -d '{"email":"a@b.c","password":"x"}' https://app.local/api/login; done

# 6. oversized payload (expect 413)
head -c 20000000 /dev/urandom | curl -i -X POST --data-binary @- https://app.local/api/upload
```

Windows/PowerShell equivalents use `curl.exe` explicitly (PowerShell aliases `curl` to `Invoke-WebRequest`).

Then verify in the browser: stored XSS by rendering the injected value on every surface that displays it (list, detail, admin, export, email).

## Accessibility

```bash
npx @axe-core/cli http://localhost:3000 --exit          # automated subset (~30-40% of issues)
npx lighthouse http://localhost:3000 --only-categories=accessibility --quiet
npx pa11y http://localhost:3000
```

Manual, always:
- Tab through the primary flow with no mouse. Everything reachable, focus always visible, no traps.
- Zoom to 200%, viewport 320px - no horizontal scroll, nothing clipped.
- One screen-reader pass (NVDA/VoiceOver) on the primary flow.
- Check contrast on text, icons, borders, focus rings, disabled states, and both themes.

## Performance

```bash
npx lighthouse http://localhost:3000 --preset=desktop --quiet --chrome-flags="--headless"
npx unlighthouse --site http://localhost:3000        # whole-site crawl
npx next build                                        # read the route size table
npx source-map-explorer 'dist/**/*.js'                # what is actually shipped
```

Budgets: LCP < 2.5s, INP < 200ms, CLS < 0.1, initial JS < 200KB gzip for a content site. If a budget is missed, name the cause (largest bundle, unoptimized image, blocking font) rather than reporting the score alone.

## Tests worth writing

Prioritize tests that encode a threat, not tests that restate the implementation:

```ts
it("returns 404 when the invoice belongs to another org", async () => {
  const res = await app.request(`/api/invoices/${otherOrgInvoice.id}`, { headers: userA });
  expect(res.status).toBe(404);
});

it("ignores role in the update payload", async () => {
  await app.request("/api/me", { method: "PATCH", headers: userA, body: JSON.stringify({ role: "admin" }) });
  expect((await getUser(userA.id)).role).toBe("member");
});

it("rate limits login after 5 attempts", async () => { /* ... */ });

it("rejects an upload whose magic bytes are not an image", async () => { /* ... */ });

it("stores the password as an argon2 hash, not plaintext", async () => { /* ... */ });
```

Cover: one authz denial per resource, one validation rejection per endpoint, one rate-limit trip, one tampered-token rejection, one webhook-signature rejection, and a concurrency test wherever a balance/quota exists.

## Reporting

Final report format:

```
Built:      <what changed, in one line per area>
Verified:   tsc clean | 43 tests pass | eslint 0 warnings | next build ok
Security:   4 passes; findings fixed: 3 HIGH (IDOR x2, missing rate limit), 2 MED
            scanners: secret_scan clean, npm audit 0 high, semgrep 0 blocking
Accepted:   <risk> because <reason>, tracked at <where>
UI:         slop scan clean, axe 0 violations, contrast AA verified, states 1-5 implemented
Not done:   <anything skipped, and why>
```

Never write "should be secure" or "should work". Write what was run and what it printed.
