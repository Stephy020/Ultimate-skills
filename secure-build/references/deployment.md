# Deployment

Get it live, hardened, observable, and reversible. Read the section for the chosen target; the [pre-deploy](#pre-deploy-gate) and [post-deploy](#post-deploy-verification) gates apply to all of them.

## Contents

- [Choosing a target](#choosing-a-target)
- [Pre-deploy gate](#pre-deploy-gate)
- [Environment variables and secrets](#environment-variables-and-secrets)
- [Database migrations](#database-migrations)
- [Vercel](#vercel)
- [Cloudflare](#cloudflare)
- [Netlify](#netlify)
- [Fly.io / Railway / Render](#flyio--railway--render)
- [Docker and VPS](#docker-and-vps)
- [AWS](#aws)
- [GCP / Azure](#gcp--azure)
- [Static sites](#static-sites)
- [Post-deploy verification](#post-deploy-verification)
- [Rollback](#rollback)
- [Observability](#observability)
- [Domains, DNS, TLS, email](#domains-dns-tls-email)

## Choosing a target

| Situation | Target |
|---|---|
| Next.js / React / Svelte / Nuxt / Astro app, wants zero ops | Vercel |
| Static site or SPA, global edge, free tier, workers/D1/R2 | Cloudflare Pages + Workers |
| Long-running server, websockets, background workers, any language | Fly.io / Railway / Render |
| Containerized service, team already on AWS | ECS Fargate or App Runner |
| Needs a managed Postgres alongside | Neon / Supabase / RDS / Railway PG |
| Full control, cheap, ops acceptable | VPS + Docker Compose + Caddy |
| Enterprise/compliance, existing k8s | EKS/GKE/AKS with the org's platform |

Do not introduce Kubernetes for a single service. Do not put a stateful server on a serverless-only platform.

## Pre-deploy gate

- [ ] All Phase 5 verification green
- [ ] `.env` not committed; secret scan clean on the full history if the repo is or will be public
- [ ] Production env vars set in the platform (not in the repo), distinct from dev values
- [ ] Debug mode off, source maps not publicly served (or uploaded to the error tracker only)
- [ ] Migrations reviewed for backwards compatibility and a rollback path
- [ ] Health endpoint exists and returns quickly without leaking version details
- [ ] Error tracking and logging configured with PII scrubbing
- [ ] Rate limiting active in production config, not just dev
- [ ] Custom domain + TLS plan; HSTS decided (start with a short `max-age`)
- [ ] Backup/restore verified for anything stateful
- [ ] Rollback command known and tested

## Environment variables and secrets

Rules that apply everywhere:

- Three environments minimum (dev / preview-staging / production) with separate credentials and separate databases.
- Preview deployments must never point at the production database or send real emails/charges.
- Client-exposed prefixes (`NEXT_PUBLIC_`, `VITE_`, `PUBLIC_`, `REACT_APP_`) are public. Audit every one before deploy.
- Rotate any credential that has ever appeared in a log, a screenshot, a chat, or a git object.
- Prefer OIDC/workload identity over long-lived cloud keys (see the `cicd-architect` skill).
- Keep `.env.example` in sync with the real key list; validate at boot and crash on missing values.

```bash
# Vercel
vercel env add DATABASE_URL production
vercel env pull .env.local            # local dev, gitignored

# Fly
fly secrets set DATABASE_URL=... SESSION_SECRET=...

# Cloudflare
npx wrangler secret put SESSION_SECRET

# AWS
aws secretsmanager create-secret --name prod/app/session --secret-string "$(openssl rand -base64 48)"
```

## Database migrations

- Expand/contract for anything with downtime sensitivity: add nullable column -> backfill -> switch reads -> switch writes -> drop old column in a later release. Never rename in one step under load.
- Migrations run as a separate step before the new code goes live, and must be safe with the *old* code still running.
- Long-lived locks kill production: use `CREATE INDEX CONCURRENTLY`, set `lock_timeout`/`statement_timeout`, batch backfills.
- Take a backup/snapshot immediately before destructive changes; know the restore command.
- Never run an untested `DROP`/`TRUNCATE`/mass `UPDATE` against production; test on a restored copy first.

## Vercel

```bash
npm i -g vercel && vercel login
vercel link
vercel                 # preview deploy
vercel --prod          # production (ask before running)
vercel logs <url>
vercel rollback        # or promote a previous deployment in the dashboard
```

Notes for current Vercel:
- Fluid Compute is the default; Node.js runs everywhere including middleware. Do not reach for edge-only runtimes.
- Default function timeout is 300s; configure per function as needed.
- `vercel.ts` (with `@vercel/config`) is the current recommended project configuration; `vercel.json` still works.
- Vercel Postgres/KV are gone - provision Neon/Upstash/etc. through the Marketplace.
- Set headers/CSP in `next.config.js` headers or `vercel.ts` `headers` with `routes.*` helpers.
- Preview deployments are public by default unless deployment protection is enabled - enable it for anything with real data.
- Use Rolling Releases for gradual production rollout on critical apps.

## Cloudflare

```bash
npx wrangler login
npx wrangler deploy                       # Workers
npx wrangler pages deploy ./dist          # Pages
npx wrangler tail                         # live logs
npx wrangler rollback <version-id>
```

- Bindings (`D1`, `KV`, `R2`, `Queues`, `Durable Objects`) are declared in `wrangler.toml`; secrets via `wrangler secret put`, never in the toml.
- Workers have CPU-time limits - keep request handlers short and move heavy work to Queues.
- Add security headers in a `_headers` file (Pages) or in the Worker response.
- Turn on WAF, Bot Fight Mode, and rate limiting rules for public endpoints.

## Netlify

```bash
npx netlify-cli deploy --build            # preview
npx netlify-cli deploy --build --prod
```

Headers/redirects in `netlify.toml` or `_headers`/`_redirects`. Functions are AWS Lambda under the hood - mind the 10s default timeout and cold starts.

## Fly.io / Railway / Render

```bash
fly launch --no-deploy && fly deploy      # reads fly.toml, builds the Dockerfile
fly secrets set KEY=value
fly scale count 2 --region ord
fly releases; fly deploy --image <previous>   # rollback
fly postgres create && fly postgres attach
```

- Set `[[services]] force_https = true`, health checks, and a `min_machines_running` for latency-sensitive apps.
- Railway/Render: connect the repo, set env vars in the dashboard, enable auto-deploy from `main` only after CI passes (use a deploy hook triggered by CI rather than raw push-to-deploy).
- Add a health check path so bad deploys fail fast instead of serving 500s.

## Docker and VPS

Hardened Dockerfile shape:

```dockerfile
FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build && npm prune --omit=dev

FROM node:22-alpine
RUN addgroup -S app && adduser -S app -G app
WORKDIR /app
COPY --from=build --chown=app:app /app/node_modules ./node_modules
COPY --from=build --chown=app:app /app/dist ./dist
USER app
ENV NODE_ENV=production
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://localhost:3000/healthz || exit 1
CMD ["node", "dist/server.js"]
```

- Multi-stage, non-root user, pinned base image (prefer digest), `.dockerignore` covering `.env`, `.git`, `node_modules`, secrets.
- No secrets in `ENV` or build args that persist in layers; mount at runtime.
- `docker run --read-only --cap-drop=ALL --security-opt=no-new-privileges` where the app allows.
- Scan before push: `trivy image --severity HIGH,CRITICAL myapp:tag`.

VPS baseline: unattended-upgrades, UFW allowing only 22/80/443, SSH key-only with root login disabled and fail2ban, Caddy or nginx terminating TLS with auto-renewal, app bound to `127.0.0.1` behind the proxy, systemd or Compose restart policies, off-box encrypted backups with a tested restore.

## AWS

- **Static/SPA**: S3 (private, no public bucket) + CloudFront with OAC, `Response Headers Policy` for security headers, ACM cert, invalidation on deploy.
- **Containers**: ECR + ECS Fargate behind an ALB; task role scoped to exactly the resources needed; secrets from Secrets Manager/SSM injected as `secrets`, not `environment`; logs to CloudWatch.
- **Serverless**: Lambda + API Gateway/Function URLs; per-function IAM role; reserved concurrency to bound cost; no VPC unless needed (cold starts).
- **Deploys from CI**: GitHub OIDC role assumption, never long-lived access keys (see `cicd-architect/references/pipeline-security.md`).
- Enable: CloudTrail, GuardDuty, S3 public access block at account level, default EBS/S3 encryption, MFA on root, budget alarms.

## GCP / Azure

- **Cloud Run**: `gcloud run deploy --no-allow-unauthenticated` unless truly public; secrets from Secret Manager; min instances for latency; Workload Identity Federation for CI.
- **Azure Container Apps / App Service**: managed identity for resource access, Key Vault references for secrets, `httpsOnly`, `minTlsVersion 1.2`.

## Static sites

Even a static site needs: security headers (`_headers`, `netlify.toml`, `Response Headers Policy`, or Worker), no source maps in production, no API keys in the bundle, a 404 page, correct cache headers (immutable hashed assets, short TTL on HTML), sitemap/robots correctness, and an analytics choice that respects consent laws.

## Post-deploy verification

Run against the real production URL, immediately:

```bash
curl -sSI https://example.com | head -40                    # status, headers, TLS redirect
curl -sS https://example.com/healthz                        # health
curl -sSI http://example.com | grep -i location             # HTTP -> HTTPS redirect
curl -sS https://example.com/.env                           # expect 404, not content
curl -sSI https://example.com/api/admin                     # expect 401/403/404
```

Then: load the primary flow in a browser, sign up/sign in, perform one write, check the error tracker for new events, check logs for stack traces, verify no console errors, confirm analytics/monitoring is receiving data, and confirm the previous version can be restored.

Check the security headers grade (securityheaders.com / Mozilla Observatory) and the TLS grade (SSL Labs) once for a new domain.

## Rollback

Know the command before deploying:

| Platform | Rollback |
|---|---|
| Vercel | `vercel rollback` or promote a previous deployment |
| Fly | `fly releases` then `fly deploy --image <previous-image>` |
| Cloudflare | `wrangler rollback <version-id>` |
| ECS | update the service to the previous task definition revision |
| k8s | `kubectl rollout undo deployment/<name>` |
| Docker Compose | re-pin the previous image tag and `docker compose up -d` |
| Netlify/Render | publish the previous deploy from the dashboard/API |

Migrations do not roll back with the code. If the release included a destructive migration, the rollback plan is a restore, and that must be stated before deploying.

## Domains, DNS, TLS, email

- DNS with a low TTL during cutover, raised after it settles.
- CAA record limiting which CAs may issue; DNSSEC where supported.
- HSTS: start `max-age=300`, raise to 63072000 with `includeSubDomains` once confident; `preload` is effectively permanent.
- Redirect apex/www consistently; pick one canonical host.
- Email: SPF, DKIM, and DMARC (`p=none` -> `quarantine` -> `reject`) before sending production mail, or messages land in spam and the domain becomes spoofable.
- `/.well-known/security.txt` with a contact for vulnerability reports.
- Monitor certificate expiry and domain expiry with an alert, not a calendar note.
