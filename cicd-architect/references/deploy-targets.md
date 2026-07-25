# Deploy jobs by target

Copy-ready deploy jobs. All of them assume CI passed first (`needs: [ci]`) and that production is behind a GitHub environment with required reviewers where appropriate.

## Contents

- [Shape of a deploy pipeline](#shape-of-a-deploy-pipeline)
- [Vercel](#vercel)
- [Cloudflare](#cloudflare)
- [Netlify](#netlify)
- [Fly.io](#flyio)
- [Render / Railway](#render--railway)
- [AWS](#aws)
- [Google Cloud](#google-cloud)
- [Azure](#azure)
- [Kubernetes](#kubernetes)
- [SSH / VPS](#ssh--vps)
- [Static hosting](#static-hosting)
- [Database migrations in CI](#database-migrations-in-ci)
- [Preview environments](#preview-environments)
- [Progressive delivery and rollback](#progressive-delivery-and-rollback)
- [Post-deploy verification](#post-deploy-verification)

## Shape of a deploy pipeline

```yaml
jobs:
  ci: { uses: ./.github/workflows/ci.yml }

  preview:
    needs: ci
    if: github.event_name == 'pull_request'
    environment: { name: preview, url: "${{ steps.deploy.outputs.url }}" }
    # deploy, then comment the URL on the PR

  production:
    needs: ci
    if: github.ref == 'refs/heads/main' && github.event_name == 'push'
    environment: { name: production, url: https://example.com }
    concurrency: { group: deploy-production }   # queue, never cancel
```

Rules: production deploys only from the default branch, only after CI, never with `cancel-in-progress`, always with a smoke test after, always with a documented rollback.

## Vercel

```yaml
- uses: actions/checkout@v4
- run: npm i -g vercel@latest
- run: vercel pull --yes --environment=production --token=${{ secrets.VERCEL_TOKEN }}
- run: vercel build --prod --token=${{ secrets.VERCEL_TOKEN }}
- id: deploy
  run: echo "url=$(vercel deploy --prebuilt --prod --token=${{ secrets.VERCEL_TOKEN }})" >> "$GITHUB_OUTPUT"
env:
  VERCEL_ORG_ID: ${{ secrets.VERCEL_ORG_ID }}
  VERCEL_PROJECT_ID: ${{ secrets.VERCEL_PROJECT_ID }}
```

For preview, drop `--prod`. Notes: prefer `vercel build` in CI + `--prebuilt` so the build is reproducible and testable; enable deployment protection so preview URLs are not public; use Rolling Releases for gradual production rollout. If the Vercel Git integration is already connected, do not add a second deploy path - instead make the integration wait on CI, or disable auto-deploy and let CI own it.

## Cloudflare

```yaml
- uses: cloudflare/wrangler-action@v3
  with:
    apiToken: ${{ secrets.CLOUDFLARE_API_TOKEN }}
    accountId: ${{ secrets.CLOUDFLARE_ACCOUNT_ID }}
    command: deploy                       # Workers
    # command: pages deploy ./dist --project-name=my-site
```

Scope the API token to the specific Workers/Pages project. Secrets go in via `wrangler secret put` (or the dashboard), never in `wrangler.toml`. Roll back with `wrangler rollback <version-id>`.

## Netlify

```yaml
- run: npx netlify-cli@latest deploy --build --prod --site=$NETLIFY_SITE_ID
  env:
    NETLIFY_AUTH_TOKEN: ${{ secrets.NETLIFY_AUTH_TOKEN }}
    NETLIFY_SITE_ID: ${{ secrets.NETLIFY_SITE_ID }}
```

## Fly.io

```yaml
- uses: superfly/flyctl-actions/setup-flyctl@master
- run: flyctl deploy --remote-only --strategy rolling --wait-timeout 300
  env: { FLY_API_TOKEN: ${{ secrets.FLY_API_TOKEN }} }
```

Use a deploy-scoped token (`fly tokens create deploy`), not a personal token. Strategies: `rolling` (default), `bluegreen` (needs health checks), `immediate` (dev only). Rollback: `flyctl releases` then `flyctl deploy --image <previous digest>`.

## Render / Railway

```yaml
# Render: deploy hook (simplest, no CLI)
- run: curl -fsS -X POST "${{ secrets.RENDER_DEPLOY_HOOK }}"

# Railway
- run: npm i -g @railway/cli && railway up --service api --detach
  env: { RAILWAY_TOKEN: ${{ secrets.RAILWAY_TOKEN }} }
```

Turn off the platform's own auto-deploy-on-push when CI owns deploys, otherwise both fire and race.

## AWS

OIDC, never stored keys:

```yaml
permissions: { id-token: write, contents: read }
steps:
  - uses: aws-actions/configure-aws-credentials@v4
    with:
      role-to-assume: arn:aws:iam::123456789012:role/gh-deploy
      aws-region: us-east-1

  # ECS
  - uses: aws-actions/amazon-ecr-login@v2
    id: ecr
  - run: |
      docker build -t $REG/app:$GITHUB_SHA .
      docker push $REG/app:$GITHUB_SHA
    env: { REG: ${{ steps.ecr.outputs.registry }} }
  - uses: aws-actions/amazon-ecs-render-task-definition@v1
    id: taskdef
    with: { task-definition: taskdef.json, container-name: app, image: "${{ steps.ecr.outputs.registry }}/app:${{ github.sha }}" }
  - uses: aws-actions/amazon-ecs-deploy-task-definition@v2
    with: { task-definition: ${{ steps.taskdef.outputs.task-definition }}, service: app, cluster: prod, wait-for-service-stability: true }

  # S3 + CloudFront static
  - run: aws s3 sync ./dist s3://$BUCKET --delete --cache-control "public,max-age=31536000,immutable" --exclude "*.html"
  - run: aws s3 sync ./dist s3://$BUCKET --delete --cache-control "no-cache" --exclude "*" --include "*.html"
  - run: aws cloudfront create-invalidation --distribution-id $DIST --paths "/*"

  # Lambda
  - run: aws lambda update-function-code --function-name api --image-uri $REG/app:$GITHUB_SHA --publish
```

The IAM trust policy must pin `sub` to `repo:owner/repo:environment:production` (or a specific ref), and the role's permission policy should be scoped to the exact cluster/bucket/function.

## Google Cloud

```yaml
permissions: { id-token: write, contents: read }
steps:
  - uses: google-github-actions/auth@v2
    with:
      workload_identity_provider: projects/123/locations/global/workloadIdentityPools/gh/providers/gh
      service_account: deployer@project.iam.gserviceaccount.com
  - uses: google-github-actions/setup-gcloud@v2
  - run: gcloud run deploy api --source . --region us-central1 --no-allow-unauthenticated
  # or from an image:
  - run: gcloud run deploy api --image us-docker.pkg.dev/$P/repo/app:$GITHUB_SHA --region us-central1
```

## Azure

```yaml
permissions: { id-token: write, contents: read }
steps:
  - uses: azure/login@v2
    with:
      client-id: ${{ vars.AZURE_CLIENT_ID }}
      tenant-id: ${{ vars.AZURE_TENANT_ID }}
      subscription-id: ${{ vars.AZURE_SUBSCRIPTION_ID }}
  - uses: azure/webapps-deploy@v3
    with: { app-name: my-app, images: ghcr.io/org/app:${{ github.sha }} }
```

## Kubernetes

```yaml
- uses: azure/setup-kubectl@v4
- run: |
    kubectl set image deployment/api api=ghcr.io/org/app@${{ steps.build.outputs.digest }} -n prod
    kubectl rollout status deployment/api -n prod --timeout=180s
```

Prefer GitOps (Argo CD / Flux): CI builds and pushes the image, then commits the new digest to the manifests repo; the cluster reconciles. That keeps cluster credentials out of CI entirely. Deploy by **digest**, not tag, so the rollout is immutable and reproducible.

## SSH / VPS

```yaml
- uses: webfactory/ssh-agent@v0.9.0
  with: { ssh-private-key: ${{ secrets.DEPLOY_KEY }} }
- run: |
    ssh -o StrictHostKeyChecking=accept-new deploy@$HOST '
      set -euo pipefail
      cd /srv/app
      docker compose pull
      docker compose up -d --wait
      docker image prune -f
    '
```

Use a dedicated deploy user with a restricted key (`command=` in `authorized_keys`), pin the host key rather than blindly accepting, and keep the deploy script in the repo so it is reviewable.

## Static hosting

GitHub Pages:

```yaml
permissions: { pages: write, id-token: write, contents: read }
jobs:
  deploy:
    environment: { name: github-pages, url: "${{ steps.deploy.outputs.page_url }}" }
    steps:
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with: { path: ./dist }
      - id: deploy
        uses: actions/deploy-pages@v4
```

## Database migrations in CI

```yaml
- name: Migrate
  run: npx prisma migrate deploy        # or: alembic upgrade head / rails db:migrate / dbmate up
  env: { DATABASE_URL: ${{ secrets.DATABASE_URL }} }
```

Rules: migrations run as a separate step **before** the new code is live, must be backward compatible with the currently-running version (expand/contract), must not hold long locks, and need a snapshot taken immediately before anything destructive. Never run migrations from a preview environment against production. Gate destructive migrations behind manual approval.

## Preview environments

```yaml
- name: Comment preview URL
  uses: marocchino/sticky-pull-request-comment@v2
  with:
    header: preview
    message: "Preview: ${{ steps.deploy.outputs.url }}"
```

Preview environments need: their own database (seeded, never production data), their own secrets, `X-Robots-Tag: noindex`, access protection if data is real, and automatic teardown on PR close:

```yaml
on:
  pull_request:
    types: [closed]
jobs:
  teardown:
    steps: [ { run: "flyctl apps destroy pr-${{ github.event.number }} --yes" } ]
```

## Progressive delivery and rollback

| Strategy | How | When |
|---|---|---|
| Rolling | Replace instances gradually with health checks | Default |
| Blue-green | Deploy alongside, switch traffic, keep old for fast revert | Stateful or risky releases |
| Canary | 1-5% traffic, watch error rate/latency, then ramp | High-traffic services |
| Feature flags | Ship dark, enable per cohort | Decouples deploy from release - the safest option |

Every deploy job ends with the rollback command in the job summary:

```yaml
- if: always()
  run: echo "Rollback: \`flyctl deploy --image $PREV_IMAGE\`" >> "$GITHUB_STEP_SUMMARY"
```

Automate the revert where possible: if the smoke test fails, run the rollback in the same job rather than leaving a broken production.

## Post-deploy verification

```yaml
- name: Smoke test
  run: |
    set -euo pipefail
    for i in $(seq 1 10); do
      code=$(curl -s -o /dev/null -w '%{http_code}' "$URL/healthz") && [ "$code" = "200" ] && break
      sleep 5
    done
    [ "$code" = "200" ] || { echo "health check failed: $code"; exit 1; }
    curl -sSI "$URL" | grep -qi 'strict-transport-security' || echo "::warning::HSTS header missing"
```

Follow with: a real user-flow check (Playwright smoke spec against the deployed URL), error-tracker check for a spike, and a note in the job summary with the deployed version/digest.
