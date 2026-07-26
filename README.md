# Ultimate Skills

Agent skills for [Claude Code](https://claude.com/claude-code). Each directory is a self-contained skill: a `SKILL.md` that defines the workflow, reference files loaded on demand, and scripts the agent runs directly.

## Skills

### `secure-build`

Turns "build me X" into production work. The agent threat-models first, builds, then runs repeated adversarial security passes over its own diff, then strips generic AI-generated UI, then verifies with real command output before shipping.

- Five security lenses (input, access, state/flow, secrets, dependencies), looped until a full pass finds nothing new — minimum three passes
- A 21-section security checklist covering authn/authz, injection, XSS, CSRF, SSRF, uploads, race conditions, crypto, headers, supply chain, cloud config, LLM features, and privacy
- A UI pass that removes gradient headings, emoji icons, decorative badges, filler marketing copy, and template shadows — and enforces WCAG 2.2 AA
- Ship and deploy guidance for Vercel, Cloudflare, Fly, AWS, GCP, Azure, Docker/VPS, with post-deploy verification and rollback

Bundled scripts:

| Script | What it does |
|---|---|
| `scripts/secret_scan.py` | Scans for committed credentials — 27 provider patterns plus entropy-checked generic assignments, with placeholder suppression. No dependencies. |
| `scripts/ui_slop_scan.py` | Flags the mechanical markers of AI-generated UI: gradient text, purple palettes, emoji icons, filler copy, fake social proof, missing alt text, removed focus rings. |

```bash
python secure-build/scripts/secret_scan.py .
python secure-build/scripts/ui_slop_scan.py ./src
```

### `cicd-architect`

Reads a repository and builds its CI/CD without a questionnaire: detects the stack, picks the platform, writes the workflows, validates them, and configures branch protection and Dependabot.

- `scripts/detect_stack.py` identifies languages, package managers, runtime pins, frameworks, monorepo tooling, test/lint/build commands, service dependencies, containers, IaC, existing CI, and the deploy target
- Ten workflow templates: Node, Python, Go, Rust, containers with SBOM and provenance attestation, security scanning, release automation, deploy with preview environments, monorepo affected-builds, Dependabot
- Security-first defaults: least-privilege `permissions`, SHA-pinned actions, OIDC instead of stored cloud keys, environment-gated production deploys
- Covers GitLab CI, CircleCI, Azure Pipelines, Bitbucket, and Jenkins when the repo does not live on GitHub

```bash
python cicd-architect/scripts/detect_stack.py .          # human-readable
python cicd-architect/scripts/detect_stack.py . --json   # machine-readable
```

### `site-replicate`

Rebuilds a site to match a reference URL instead of guessing at it. The agent measures the reference's rendered design system, writes it down as tokens, asks the user for the assets it cannot produce, rebuilds, then diffs its own build against the reference until the drift is gone.

- Measures rather than describes: fonts, type scale, tracking, the color census weighted by painted area, border and radius ladders, shadows, spacing, transition and animation timings, keyframes, breakpoints, container widths
- Catalogues every animation - scroll reveals with stagger, right-to-left marquees, parallax, header-on-scroll, hover magnitudes, text-mask reveals - with the measured duration and easing, and a reduced-motion answer for each
- Two ways to be non-generic on color: exact lift, or a structural match that keeps the reference's lightness steps and accent chroma while rotating hue in OKLCH
- A blocking asset-intake step: every request states the spec, why it is needed, where to put the file, and what it achieves - and never fabricates a photo, testimonial, or statistic to fill a slot
- Draws the line between the design system (replicate) and the brand identity (replace), including webfont licensing

Bundled scripts:

| Script | What it does |
|---|---|
| `scripts/extract_tokens.js` | Runs in the page and emits the measured design system as JSON: tokens, keyframes, `@font-face` sources, and every image and video with its real dimensions and framing. |
| `scripts/fidelity_audit.py` | Diffs reference tokens against build tokens across 14 categories and reports the drift. Parses hex, `rgb()`, `oklab()` and `oklch()`. |

```bash
mkdir -p capture && cp site-replicate/scripts/extract_tokens.js capture/
browse goto https://example.com && browse eval ./capture/extract_tokens.js > ref.json
browse goto http://localhost:3000 && browse eval ./capture/extract_tokens.js > build.json

python site-replicate/scripts/fidelity_audit.py ref.json build.json
python site-replicate/scripts/fidelity_audit.py ref.json build.json --palette-mode structural
```

## Install

Copy a skill into the skills directory:

```bash
# per project
mkdir -p .claude/skills && cp -r secure-build .claude/skills/

# or for every project
cp -r secure-build ~/.claude/skills/
```

Claude Code loads each skill's name and description at startup and reads the rest only when a matching request arrives.

## Scripts

Every Python script uses the standard library only — no install step, and they run the same on Windows, macOS, and Linux. Python 3.8 or later, except `detect_stack.py`, which reads TOML natively on 3.11+ and degrades gracefully below that. `extract_tokens.js` has no dependencies either; it runs in any browser page context.

Exit codes: `0` clean, `1` findings, `2` usage error. All four Python scripts support `--json` for piping into other tools or CI gates.

## Attribution

Commits, pull requests, tags, and release notes produced under these skills are authored by the repository owner. No AI co-author trailers, no tool footers.
