# Capture protocol

Phase 1. The goal is to leave this phase with numbers, not impressions. Everything downstream reads from these files.

## Setup

```bash
B=$(git rev-parse --show-toplevel 2>/dev/null)/.claude/skills/gstack/browse/dist/browse
[ -x "$B" ] || B=~/.claude/skills/gstack/browse/dist/browse
mkdir -p capture

# `browse eval` only accepts a script under the current working directory or
# TMPDIR - a path into ~/.claude/skills/ is rejected. Copy it in first.
cp <path-to-this-skill>/scripts/extract_tokens.js capture/
```

Then always call it as `$B eval ./capture/extract_tokens.js`. Add `capture/` to `.gitignore` now, before anything lands in it.

If `browse` is not available, the fallbacks in order: a headless Chrome/Playwright script running the same `extract_tokens.js`, the user pasting the output of that script from their own DevTools console, or - worst case - measuring from full-page screenshots the user provides. Never substitute a guess for a measurement.

## 1. The design system, measured

```bash
$B goto "<reference-url>"
$B wait --networkidle
$B eval ./capture/extract_tokens.js > capture/ref-tokens.json
```

`extract_tokens.js` walks the rendered DOM and reports what is actually painted: font families with usage counts, the type scale, the full color census by role, border widths and colors, the radius ladder, the shadow ladder, transition and animation timings, keyframe names, CSS custom properties, `@font-face` sources, media-query breakpoints, container widths, and an inventory of every image and video with real dimensions.

Read the JSON before doing anything else. The `summary` block at the top is the design system in about forty lines.

Run it a second time after scrolling, because lazy-mounted sections are not in the DOM at load:

```bash
$B js "window.scrollTo(0, document.body.scrollHeight)"
$B wait --networkidle
$B js "window.scrollTo(0, 0)"
$B eval ./capture/extract_tokens.js > capture/ref-tokens-full.json
```

Use `ref-tokens-full.json` as the reference for Phase 5.

## 2. Screens at every breakpoint

```bash
$B responsive capture/ref                # 375 / 768 / 1280
$B viewport 1440x900 && $B screenshot capture/ref-1440.png
$B viewport 1920x1080 && $B screenshot capture/ref-1920.png
```

Read every PNG back with the Read tool. A screenshot you did not look at is not a capture.

Note per breakpoint: which columns collapse, what the container padding becomes, whether the nav turns into a drawer, which sections get reordered or dropped, and how headline sizes change. Sites rarely scale type linearly; most jump at one or two breakpoints or use `clamp()`.

## 3. Structure, copy, and IA

```bash
$B html  > capture/ref-dom.html
$B text  > capture/ref-copy.txt
$B links > capture/ref-links.txt
$B data --og --jsonld --meta > capture/ref-meta.json
$B accessibility > capture/ref-a11y.txt
```

From these, record:

- **Section order** and what each section is for. This is the page's argument; a replica with the right components in the wrong order does not read the same.
- **Semantic structure** - heading levels, landmarks, list vs. div. The a11y tree shows what the page actually announces.
- **Copy syntax** (Phase 4 copies the shape, not the sentences):
  - Sentence case or Title Case in headings?
  - Headline length in words. Subhead: one line or two?
  - Buttons: verbs ("Get started", "Book a demo") or nouns ("Pricing")?
  - Numerals spelled out or digits? Any use of stats as a design element?
  - Person: "we", "you", or neither?
  - Punctuation habits - does it use periods in headlines? Em dashes? Ampersands?
- **Meta and OG** - the OG image dimensions tell you what social card the build needs.

## 4. Motion (the part a static dump misses)

Motion is where replicas fail most often, and it cannot be read out of the DOM alone. Do this deliberately.

### Scroll-triggered entrances

Step down the page and diff:

```bash
$B viewport 1440x900
$B goto "<reference-url>"
for y in 0 400 800 1200 1600 2000 2400 3000 3600 4200; do
  $B js "window.scrollTo(0, $y)"
  $B screenshot capture/scroll-$y.png
done
```

Read the frames in sequence. For each element that appears, record in the motion catalogue:

| Field | How to determine it |
|---|---|
| Trigger | Scroll position relative to the element's own top - usually "when ~15-25% visible" |
| Property | opacity / translateY / translateX / scale / clip-path / blur |
| Distance | Compare the element's position mid-animation to its resting position, in px |
| Duration | From the computed `transition-duration` or `animation-duration` in `ref-tokens.json` |
| Easing | From `transition-timing-function` - almost never `linear`, usually a custom cubic-bezier |
| Delay / stagger | Whether siblings enter together or offset; measure the offset in ms |
| Replays? | Scroll back up and down again - does it re-animate or stay revealed? |

`ref-tokens.json` gives you the exact durations and easings from computed styles, which is far more accurate than counting frames. Use the frames to determine *what* moves and *how far*; use the JSON for *how long* and *what curve*.

### Continuous motion (marquees, tickers, right-to-left strips)

Logo strips, testimonial rails, and word tickers that move continuously are `@keyframes` with a long duration and `animation-timing-function: linear` and `iteration-count: infinite`. Get them from `ref-tokens.json` → `animations.keyframes` and `animations.declared`.

Record: direction (usually right-to-left, `translateX(0)` → `translateX(-50%)`), the full cycle duration (commonly 20-60s), whether it pauses on hover, whether the content is duplicated for a seamless loop, and whether the edges are masked with a gradient fade.

```bash
$B screenshot capture/marquee-t0.png
$B js "new Promise(r=>setTimeout(r,2000))"
$B screenshot capture/marquee-t2.png    # displacement over 2s gives you the speed
```

### Hover and focus states

```bash
$B snapshot -i                     # get refs for every interactive element
$B snapshot                        # baseline
$B hover @e5
$B snapshot -D                     # diff shows exactly what changed
$B css @e5 "transition"            # and the timing for it
$B css @e5 "transform"
```

Do this for: primary button, secondary button, nav link, card, image tile, and footer link. Record the property, the magnitude (a 2px lift and a 1.02 scale are different), and the duration - hover transitions are short, typically 120-200ms.

### Header behavior

Headers are the most-seen animation on the page and the most commonly botched.

```bash
$B js "window.scrollTo(0,0)"     && $B screenshot capture/header-top.png && $B css "header" "background-color"
$B js "window.scrollTo(0,600)"   && $B screenshot capture/header-down.png && $B css "header" "background-color"
$B js "window.scrollTo(0,300)"   && $B screenshot capture/header-up.png
$B css "header" "position"; $B css "header" "height"; $B css "header" "backdrop-filter"
$B css "header" "border-bottom"; $B css "header" "box-shadow"; $B css "header" "transition"
```

Record which of these it does: sticky vs. fixed vs. static; height shrink on scroll; background transparent → solid or blurred; border-bottom appearing; shadow appearing; hide on scroll-down and reveal on scroll-up; logo swapping between light and dark.

### Page load and hero

Reload with a cold cache and watch the first second. Record whether the hero animates in on load (common: a staggered fade-up of eyebrow → headline → subhead → buttons → image, each offset 60-120ms), whether there is a preloader, and whether text is revealed by a mask (`clip-path` or an overflow-hidden line wrapper) rather than a plain fade.

### Parallax and scroll-linked motion

```bash
$B css "<selector>" "transform"    # at several scroll positions
```

If `transform` changes continuously with scroll rather than snapping between two states, it is scroll-linked. Record the ratio: how many px the element moves per 100px of scroll. Typical background parallax is 0.1-0.3; foreground accents 0.05-0.15.

## 5. Media inventory

```bash
$B media --images > capture/ref-images.json
$B media --videos > capture/ref-videos.json
```

`extract_tokens.js` also reports, per image: natural size, rendered size, `object-fit`, `object-position`, `aspect-ratio`, `border-radius`, `clip-path`, `mask-image`, `filter`, and whether it overflows its container. That combination is the framing recipe.

For each video also record: `autoplay`, `muted`, `loop`, `playsinline`, `poster`, `preload`, the source format(s), the file size, and whether it is a real `<video>`, a background CSS video, or an embedded iframe (YouTube/Vimeo/Mux). See `references/media.md`.

Download the reference media only to measure it. Keep it in `capture/`, keep `capture/` in `.gitignore`, and do not ship it under `system-match`.

## 6. Performance and delivery notes

```bash
$B perf
$B network > capture/ref-network.txt
$B console
```

Worth recording: whether fonts are preloaded, whether the hero image is `fetchpriority="high"`, what image formats are served (AVIF/WebP/JPG), whether there is an image CDN doing the resizing, and total page weight. A replica that matches visually but loads in 8 seconds has not matched the site.

## Output of this phase

```
capture/
  ref-tokens.json          <- the design system, measured (primary artifact)
  ref-tokens-full.json     <- same, after scrolling the whole page
  ref-{mobile,tablet,desktop}.png
  ref-1440.png  ref-1920.png
  scroll-*.png             <- the motion frames
  header-{top,down,up}.png
  marquee-t0.png  marquee-t2.png
  ref-dom.html  ref-copy.txt  ref-links.txt  ref-meta.json  ref-a11y.txt
  ref-images.json  ref-videos.json  ref-network.txt
```

Add `capture/` to `.gitignore` before the first commit.

## Anti-patterns

- Describing the reference in prose instead of measuring it. "It has a clean modern look with a blue accent" is not a capture.
- Capturing at one viewport.
- Skipping the scroll pass, then discovering in Phase 5 that half the page animates.
- Reading `transition` off one element and assuming the whole site uses it. The token report gives the distribution; use the mode, not the first value.
- Treating the reference's computed `font-family` as the answer without checking `@font-face` for what is actually loaded and from where.
