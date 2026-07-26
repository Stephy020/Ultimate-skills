---
name: site-replicate
description: Rebuild a website so it matches a reference site exactly - the same typography, color, borders, radii, shadows, spacing, grid, headers, imagery treatment, video usage, copy voice, and every animation including scroll reveals, marquees and right-to-left motion. Use whenever the request is to build a site "exactly like", "just like", "same look as", "a clone of", "matching", or "inspired by" a URL or a screenshot; to lift or match a color palette, font stack, or layout from an existing site; to reproduce another site's animations or motion; or to redesign something to a reference standard instead of a generic template.
---

# Site Replicate

Measure the reference, then rebuild from the measurements. Never eyeball it. A replica is done when a side-by-side at every breakpoint is indistinguishable in type, color, rhythm, border, radius, shadow, and motion timing - and when the parts that must legally be the user's own have been supplied by the user, not invented.

## The loop

```
0 Scope ─ 1 Capture ─ 2 Inventory ─ 3 Asset intake (BLOCKING) ─ 4 Rebuild ─┐
                                                                            │
                        6 Ship ────────── 5 Fidelity QA (loop until clean) ─┘
```

Phase 5 is a loop. Phase 3 is a gate: do not fake an asset the user was supposed to supply.

### Phase 0 - Scope

Decide, in one short table, what is being copied and what is being replaced. Load `references/originality.md`.

The short version: **the design system is what you replicate, the brand identity is what you replace.** Layout, grid, type scale, color structure, spacing rhythm, border and radius language, component anatomy, motion timing - all of that is craft you reproduce faithfully. Logo, wordmark, brand name, photography of real people, testimonials, customer logos, and body copy belong to whoever made them; they get swapped for the user's own. If the user *is* the site owner, say so once and copy everything.

State the mode out loud before building:

| Mode | Means | Use when |
|---|---|---|
| `system-match` | Same design system, user's own brand, copy, and media | Default. Almost always this. |
| `full-restore` | Everything identical including brand assets | User owns the reference site or has written permission |

Also settle the palette mode here (Phase 2 has the detail): exact lift, or a derived palette that keeps the reference's structure with different hues.

### Phase 1 - Capture

Never work from memory or a description of the page. Get the numbers. Load `references/extraction.md` for the full protocol; the core of it:

```bash
B=~/.claude/skills/gstack/browse/dist/browse   # or the project-local path
mkdir -p capture && cp <skill-dir>/scripts/extract_tokens.js capture/
# `browse eval` only reads scripts under cwd or TMPDIR - hence the copy.

$B goto <reference-url>
$B eval ./capture/extract_tokens.js > ref-tokens.json   # the design system, measured
$B responsive ./capture/ref                                       # 375 / 768 / 1280
$B viewport 1440x900 && $B screenshot ./capture/ref-desktop.png
$B text  > ref-copy.txt                                           # voice, headline syntax, length
$B html  > ref-dom.html                                           # structure, section order, semantics
$B media > ref-media.json                                         # every image/video with real dimensions
$B links > ref-links.txt                                          # IA: what the nav actually points at
```

Then capture what a static dump cannot see, because this is where replicas usually fail:

- **Motion.** Scroll the page in steps and screenshot at each stop. Note what enters, from which direction, how far it travels, how long it takes, whether it staggers, and whether it replays on scroll-up. Hover every interactive element and diff. Record header behavior on scroll (shrink, hide-on-down/show-on-up, background fade-in, border appearing).
- **Type in context.** Headline size at 1440 vs 375, the exact `font-weight` used for each level, `letter-spacing` on display sizes (almost always negative), and `line-height` on body vs display.
- **Borders and edges.** Border width, color, and where borders are used *instead of* shadows. Hairline dividers. Whether cards have a border, a shadow, both, or neither.
- **Media framing.** For every image: aspect ratio, `object-fit`, `object-position`, radius, whether it bleeds off the viewport edge, whether it sits inside a device frame or a mask, and how it re-crops at mobile.
- **Video.** Where video is used and how: muted autoplay background loop, poster-then-play, scroll-scrubbed, in-page product demo, or lightbox. Note the poster frame, the loop point, and the fallback.

Capture at three viewports minimum. A replica that is only correct at 1440 is not a replica.

### Phase 2 - Inventory

Turn the capture into four written artifacts before writing any code.

1. **Token report** - the extracted values collapsed into a system: color roles, type scale, spacing scale, radius ladder, border widths, shadow ladder, motion durations and easings, container widths, breakpoints. Load `references/design-tokens.md`. Round noisy values to the underlying scale; a site with `15.984px` is really running a `16px` base.
2. **Component anatomy** - for each repeated component (nav, hero, card, feature row, pricing tile, footer, form), write its box model: padding, gap, border, radius, background, text sizes, hover state, and how it reflows at each breakpoint.
3. **Motion catalogue** - one row per animation: trigger, property, from/to, duration, easing, delay, stagger, replay behavior. Load `references/motion.md`.
4. **Asset manifest** - every image, video, icon, font, and document the build needs, each marked `have` / `generate` / `ASK USER`. This feeds Phase 3.

On color, decide between two ways to be non-generic. Both are in `references/design-tokens.md`:

- **Exact lift** - use the reference's hex values as-is. Correct for `full-restore`, or when the user says "same colors".
- **Structural match** - keep what actually makes the palette look designed (how many neutrals, how far the accent sits from them in chroma, where the contrast steps land, which surfaces are tinted rather than gray) and rotate the hue in OKLCH. The result reads as the same quality of design without being the same brand.

What is *not* on the menu: inventing a purple-to-pink gradient, using six accent colors, or picking a palette because it "feels modern". If a color is not either lifted from the reference or derived from it by a stated rule, it does not go in the file.

### Phase 3 - Asset intake (BLOCKING)

Anything the manifest marked `ASK USER` gets requested now, before the build, in one message. Load `references/asset-intake.md` for the exact format and the standard request catalogue.

Every request must state four things - never just "please send images":

1. **What** - the exact item, with the dimensions, aspect ratio, format, and count the layout needs (`3 team photos, 800x1000 portrait, JPG or WebP`).
2. **Why** - which section breaks without it and what it currently falls back to.
3. **How to supply** - where to drop the file and what to name it (`public/images/team/<firstname>.jpg`).
4. **What it achieves** - the concrete result (`the About grid stops using gray placeholders and matches the reference's staggered portrait column`).

Offer a licensed or generated stand-in for anything that has one (icons, textures, abstract art, placeholder-but-correctly-sized images), and say plainly which items have no substitute: the logo, real photos of real people, customer logos, testimonials, legal copy, and any licensed font the reference is using.

Then keep building. Put a correctly-sized, correctly-cropped placeholder in every slot so the layout is provably right when the real file lands, and list the open slots in the final report. Blocking means "do not fabricate the asset", not "stop working".

### Phase 4 - Rebuild

Build in this order. Each step depends on the one before it.

1. **Tokens.** Write the token file first (`references/design-tokens.md` has the scaffold, `assets/tokens.css` is a starting file). Every later value references a token. No raw hex, no raw px in components.
2. **Fonts.** Identify, license, self-host, and metric-match the fallback so there is no layout shift. Load `references/typography.md`. Getting the font wrong is the single most visible failure in a replica - it is more noticeable than color.
3. **Layout skeleton.** Container widths, grid, section order, and vertical rhythm. Grayboxes only. Compare against the reference screenshot before adding any content.
4. **Components.** Build each one from its Phase 2 anatomy. Match border and radius exactly; these read as "cheap" faster than color does.
5. **Media.** Aspect-ratio boxes, `object-fit`, responsive `srcset`, and the framing/masking treatment. Load `references/media.md`. Reserve space so nothing shifts on load.
6. **Motion.** Add last, from the catalogue. Load `references/motion.md` and use `assets/motion.css` + `assets/scroll-reveal.js` rather than reaching for a library. Honor `prefers-reduced-motion` in every single one.

Rules that hold throughout:

- If a value is not in the token file, it is a bug, not a decision.
- Match the reference's restraint. Most well-designed sites use one accent, two or three neutrals, two type sizes above body, and one radius. Adding more is how a replica turns generic.
- Copy the reference's *syntax*, not its sentences: sentence case vs title case, headline length, whether subheads are one line or two, whether buttons are verbs ("Get started") or nouns ("Pricing"), whether numerals are used. Then write the user's real content in that shape.
- Never ship a placeholder that looks like a placeholder in production. Correctly-sized neutral blocks, not "lorem ipsum" over a gray gradient.

### Phase 5 - Fidelity QA (LOOP)

Load `references/fidelity-qa.md`. Loop until every gate passes:

```bash
$B goto http://localhost:3000
$B eval ./capture/extract_tokens.js > build-tokens.json
python <skill-dir>/scripts/fidelity_audit.py ref-tokens.json build-tokens.json
$B responsive ./capture/build
```

Gates:

- [ ] `fidelity_audit.py` reports no drift in fonts, type scale, palette, radii, borders, shadows, motion durations, or breakpoints
- [ ] Side-by-side screenshots at 375 / 768 / 1280 / 1440 match in section order, rhythm, and proportion
- [ ] Every animation in the catalogue is implemented, with the recorded duration and easing, and is disabled under `prefers-reduced-motion`
- [ ] Every image slot has the right aspect ratio and crop at every breakpoint; no layout shift on load (CLS effectively 0)
- [ ] Video behaves as recorded: same autoplay/mute/loop/poster policy, with a still fallback
- [ ] Fonts self-hosted, preloaded, fallback metric-matched; no FOUT jump
- [ ] Header scroll behavior matches
- [ ] WCAG 2.2 AA contrast holds after the palette work - if the reference fails contrast, fix it and note the deviation
- [ ] No console errors, no 404s on assets
- [ ] Open asset slots listed explicitly in the report

When the reference and the build disagree on something the reference did badly (contrast failure, no reduced-motion support, layout shift, missing alt text), fix it in the build and record the deliberate deviation. Fidelity is to the design, not to the bugs.

### Phase 6 - Ship

Run the `secure-build` skill's shipping and deployment references if present, or follow the same order: secret scan, `.gitignore` sanity, branch, atomic commits, push, PR.

Two things specific to a replica:

- Confirm no reference-owned asset was committed. Grep the build for the reference's domain, logo filenames, and image CDN URLs before the first commit.
- Confirm every self-hosted font is licensed for web use and the license file ships with it.

**Attribution: commits and PRs are authored by the repository owner only.** Never add `Co-Authored-By: Claude`, "Generated with Claude Code", or any other AI/tool trailer or footer to a commit message, PR body, tag, or release note - strip them if present. Confirm `git config user.name`/`user.email` are the human author's before the first commit.

## Definition of done

- [ ] Mode declared (`system-match` or `full-restore`) and honored
- [ ] Reference measured, not described - `ref-tokens.json` exists and was used
- [ ] Token report, component anatomy, motion catalogue, and asset manifest all written
- [ ] Asset requests sent with what/why/how/achieves; placeholders correctly sized; open slots reported
- [ ] Palette is an exact lift or a stated derivation - no invented colors
- [ ] Fonts identified, licensed, self-hosted, metric-matched
- [ ] Every catalogued animation implemented with recorded timing and reduced-motion support
- [ ] `fidelity_audit.py` clean; side-by-side matches at four viewports
- [ ] No reference-owned assets in the repo
- [ ] Deliberate deviations from the reference listed with reasons

## Bundled resources

| File | Read when |
|---|---|
| `references/originality.md` | Phase 0 - what to replicate vs. replace, and how to say it once |
| `references/extraction.md` | Phase 1 - the full capture protocol, browse commands, what to record |
| `references/design-tokens.md` | Phase 2/4 - building the token system; exact-lift vs. structural palette derivation |
| `references/typography.md` | Phase 4 - identifying, licensing, self-hosting, and metric-matching fonts |
| `references/motion.md` | Phase 2/4 - the animation catalogue and copy-ready implementations |
| `references/media.md` | Phase 4 - image framing, cropping, masks, responsive sizing, video usage patterns |
| `references/asset-intake.md` | Phase 3 - the request format and the standard catalogue of asks |
| `references/fidelity-qa.md` | Phase 5 - the verification loop and how to read the audit output |
| `scripts/extract_tokens.js` | Phase 1 and 5 - run in the page via `browse eval`; emits the design-system JSON |
| `scripts/fidelity_audit.py` | Phase 5 - diffs reference tokens against build tokens |
| `assets/tokens.css` | Phase 4 - token scaffold to fill from the report |
| `assets/motion.css` | Phase 4 - reveal, marquee, parallax, hover and header primitives |
| `assets/scroll-reveal.js` | Phase 4 - IntersectionObserver reveal with stagger and reduced-motion |
