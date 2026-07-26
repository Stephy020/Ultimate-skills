# Fidelity QA

Phase 5, and it is a loop. The build is not done when it looks close - it is done when the audit is clean and the side-by-sides match at every breakpoint.

## The cycle

```bash
B=~/.claude/skills/gstack/browse/dist/browse
S=<path-to-this-skill>

# serve the build, then:
$B goto http://localhost:3000
$B wait --networkidle
$B js "window.scrollTo(0, document.body.scrollHeight)" && $B wait --networkidle
$B js "window.scrollTo(0, 0)"
$B eval ./capture/extract_tokens.js > capture/build-tokens.json

python $S/scripts/fidelity_audit.py capture/ref-tokens-full.json capture/build-tokens.json
```

Fix what it reports, re-run, repeat. Exit when it is clean *and* the manual gates below pass.

## Reading the audit

`fidelity_audit.py` compares the two measured design systems and reports drift by category. Exit code `0` clean, `1` drift found, `2` usage error.

| Category | What drift means | Usual cause |
|---|---|---|
| `fonts` | A family in one and not the other | Substitution not recorded, or the webfont failed to load and you are auditing the fallback |
| `type-scale` | Sizes present in the reference that the build never uses | A heading level got collapsed, or `clamp()` arguments were approximated |
| `weights` | Extra or missing weights | Using every weight the family ships |
| `tracking` | Letter-spacing missing at display sizes | The most common single miss - display type left at 0 |
| `line-height` | Body or display leading differs by more than 0.12 | Leading changes perceived density more than font-size does |
| `palette` | Colors in the build that map to nothing in the reference | An invented color, or a raw hex outside the token file |
| `radii` | Extra radius values | Component built without referencing the ladder |
| `borders` | Widths or colors that do not match | Default framework border color left in |
| `shadows` | Shadow where the reference has a border, or vice versa | The `shadow-2xl` reflex |
| `spacing` | Values off the scale | Ad-hoc padding |
| `motion` | Durations or easings that do not appear in the reference | CSS default `ease`, or everything at 300ms |
| `breakpoints` | Different media-query set | Framework defaults instead of the reference's |
| `containers` | Content rail is a different width, or unconstrained | Container max-width never set from the report |
| `media` | Missing dimensions, alt, lazy/priority, srcset, or a broken video policy | Judged against the standard, not against the reference |

Two notes on how the comparison works, because they change how you read the output:

- **Color is compared in OKLCH**, so a hex reference and an `oklch()` build compare correctly and "the same color written two ways" counts as one color. Near-neutrals are matched on lightness and chroma with hue weighted down - a hue reading off a chroma of 0.005 is noise.
- **`--palette-mode structural`** is the mode to use when Phase 2 chose a derived palette. It allows the hue to differ while still requiring the same lightness steps, the same accent chroma, and no more hue families than the reference had. A clean run in `structural` and a dirty run in `exact` is the expected result for a rehued build - that is the check working, not failing.

Drift is not automatically a bug. Three legitimate reasons to accept it, each of which must be written down in the report:

1. **Recorded substitution** - a licensed font replaced with a free match.
2. **Deliberate fix** - the reference fails WCAG contrast and the build does not.
3. **Content difference** - the reference has nine sections and the user needs six.

Anything else is a real miss. `--ignore <category>` suppresses a category once you have written the reason down; do not reach for it to make the output green.

## Side-by-side comparison

Automated auditing catches values. Only looking catches proportion, rhythm, and hierarchy.

```bash
for w in 375 768 1280 1440; do
  h=$([ $w -lt 500 ] && echo 812 || echo 900)
  $B viewport ${w}x${h}
  $B goto "<reference-url>"    && $B screenshot capture/cmp-ref-$w.png
  $B goto http://localhost:3000 && $B screenshot capture/cmp-build-$w.png
done
```

Read every pair with the Read tool and walk this list. Compare at full-page, then zoom into the hero and one card.

- [ ] **Section order and count** match, and each section occupies a similar share of the page height
- [ ] **Vertical rhythm** - the gap between sections is the same, and it is the same value throughout
- [ ] **Container width and gutters** match; content starts and ends at the same x-position
- [ ] **Type hierarchy** - the size *relationship* between H1, H2, body, and caption is the same, not just the absolute numbers
- [ ] **Line length** in prose is within a few characters (45-75 is the healthy band)
- [ ] **Headline line-breaks** fall in comparable places
- [ ] **Color weight** - the same amount of the page is accent-colored, the same amount is dark
- [ ] **Borders vs. shadows** used the same way for the same components
- [ ] **Radius** consistent, and concentric where nested
- [ ] **Image crops** identical: same aspect, same subject position, same radius, same treatment
- [ ] **Density** - a card in the build has the same padding-to-content ratio as the reference's
- [ ] **Whitespace above and below the fold** - what is visible at first paint is the same content
- [ ] **Nav treatment** - same items, same alignment, same CTA emphasis
- [ ] **Footer** - same column count and grouping

The two failures that survive a passing token audit are **density** (correct values, wrong padding-to-content ratio) and **hierarchy** (correct sizes, applied to the wrong levels). Both are only visible by eye.

## Motion verification

Walk the Phase 2 catalogue row by row. For each:

```bash
$B goto http://localhost:3000
$B js "window.scrollTo(0, <y>)" && $B screenshot capture/build-scroll-<y>.png
$B css "<selector>" "transition-duration"
$B css "<selector>" "transition-timing-function"
$B css "<selector>" "animation-duration"
$B hover "<selector>" && $B snapshot -D
```

- [ ] Every catalogued animation exists in the build
- [ ] Duration within ±50ms of the recorded value
- [ ] Easing curve matches (not the CSS default `ease`)
- [ ] Travel distance matches within a few px
- [ ] Stagger interval matches; total stagger under ~400ms
- [ ] Reveals fire at the same scroll position and do not re-trigger on scroll-up
- [ ] Marquee speed matches: measure displacement over 2s in both and compare px/sec
- [ ] Marquee loops seamlessly - no jump at the wrap point
- [ ] Header scroll behavior matches on the way down *and* the way up
- [ ] Hover magnitudes match (a 1px lift vs. a 4px lift is visible)
- [ ] Nothing animates a property other than `transform` / `opacity`

Then with reduced motion emulated:

- [ ] Page is fully readable and usable
- [ ] No content stuck invisible because a reveal never fired
- [ ] Marquee stopped and horizontally scrollable
- [ ] Background video paused, poster showing
- [ ] Parallax off

## Media verification

- [ ] Every image has `width` and `height` (or an `aspect-ratio` box)
- [ ] CLS effectively 0 - reload with throttling and watch for shift
- [ ] LCP image is not lazy-loaded, has `fetchpriority="high"`
- [ ] Everything below the fold is `loading="lazy"`
- [ ] `sizes` reflects the real layout at each breakpoint
- [ ] Modern formats served (AVIF/WebP with fallback)
- [ ] Crops match the reference at every breakpoint, including art-directed swaps
- [ ] Alt text present and meaningful; decorative images have `alt=""`
- [ ] Video: same autoplay/muted/loop/playsinline policy, poster set, under ~3MB, captions where there is speech
- [ ] No asset 404s (`$B network`, `$B console`)

## Fonts

- [ ] Correct family loading - confirm from `document.fonts`, not the declared stack
- [ ] Self-hosted, `woff2`, subset
- [ ] Preloaded with `crossorigin` for above-the-fold faces
- [ ] Metric-matched fallback; block the webfont in DevTools and confirm nothing moves on unblock
- [ ] Only the weights the reference uses
- [ ] Negative tracking on display sizes
- [ ] Rendered hero headline within ~4% of the reference's width at 1440

## Accessibility

The reference is not the standard here. The build must pass regardless.

- [ ] Contrast: 4.5:1 body, 3:1 large text and UI boundaries
- [ ] Keyboard: every interactive element reachable, in a sensible order, with a visible `:focus-visible` ring
- [ ] Semantic landmarks: one `<h1>`, no skipped heading levels, `<nav>`/`<main>`/`<footer>` present
- [ ] Forms: real `<label>`s, errors announced, not color-only
- [ ] `prefers-reduced-motion` honored everywhere
- [ ] Skip link present if the nav is long
- [ ] Zoom to 200% without horizontal scroll or clipped content

Where the reference fails one of these and the build does not, record it as a deliberate deviation. Do not inherit an accessibility bug for fidelity.

## Performance

```bash
$B perf
$B network
```

- [ ] LCP under 2.5s on a throttled connection
- [ ] CLS under 0.1, ideally 0
- [ ] No render-blocking font `@import`
- [ ] Page weight in the same range as the reference (`$B network` on both)
- [ ] No animation library added for what CSS does
- [ ] No console errors

## Cleanliness before shipping

```bash
# no reference-owned assets
grep -rIn --exclude-dir=node_modules --exclude-dir=.git \
  -e '<reference-domain>' -e 'cdn\.<reference>' ./src ./public

# no unfilled slots
grep -rn 'data-asset-slot' ./src

# no leaked secrets (if secure-build is present)
python ../secure-build/scripts/secret_scan.py .

# no generic-AI UI crept in
python ../secure-build/scripts/ui_slop_scan.py ./src
```

`capture/` is in `.gitignore` and contains no committed reference media.

## The final report

State plainly:

1. **Mode** used, and the palette decision with its derivation rule
2. **Audit output** - the actual command output, not a summary of it
3. **Deliberate deviations** - each with a reason (font substitution, contrast fix, section dropped)
4. **Open asset slots** - the list from `references/asset-intake.md`, with specs and paths
5. **What was not matched and why**, if anything

Never round a partial match up to "done". If the hero animation is not implemented, say the hero animation is not implemented.
