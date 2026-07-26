# Images and video

How media is *framed* is a bigger part of a site's look than which photos it uses. Two sites with the same stock photo look different because one crops to 4:5 with a 12px radius inside a bordered card and the other bleeds full-width edge to edge. Reproduce the framing.

## Reading the framing recipe

For every image, `ref-tokens.json` → `media.images` reports:

| Field | What it tells you |
|---|---|
| `naturalWidth/Height` | The source asset's real size - and therefore what to ask the user for |
| `renderedWidth/Height` | The display box; the ratio between the two is the DPR the site serves |
| `aspectRatio` | The crop |
| `objectFit` / `objectPosition` | How the image sits in its box - `cover` with a non-center position is a deliberate crop |
| `borderRadius` | Including per-corner values, which are used more than people expect |
| `clipPath` / `maskImage` | Non-rectangular framing |
| `filter` | Grayscale logo walls, brightness on hero overlays |
| `overflowsContainer` | Full-bleed and off-canvas treatments |
| `loading` / `fetchpriority` / `sizes` / `srcset` | The delivery strategy |

Write each one down as a recipe before building: *"team portraits: 4:5, `object-fit: cover`, `object-position: 50% 30%`, 8px radius, 1px border, grayscale until hover"*.

## The framing patterns worth knowing

**Aspect-ratio box.** Always reserve the space; this is what keeps CLS at zero.

```css
.media { aspect-ratio: 16 / 9; overflow: hidden; border-radius: var(--radius); }
.media > img, .media > video { width: 100%; height: 100%; object-fit: cover; display: block; }
```

**Art direction (different crop per breakpoint).** A 16:9 hero at desktop and 4:5 at mobile is not a CSS resize, it is a different crop. Use `<picture>`:

```html
<picture>
  <source media="(min-width: 768px)" srcset="/img/hero-wide.avif" type="image/avif">
  <source media="(min-width: 768px)" srcset="/img/hero-wide.webp" type="image/webp">
  <source srcset="/img/hero-tall.avif" type="image/avif">
  <img src="/img/hero-tall.jpg" alt="" width="800" height="1000" fetchpriority="high" decoding="async">
</picture>
```

Check the reference at each breakpoint. If the subject stays centered while the frame changes shape, it is `object-fit` + `object-position`; if the composition changes, they art-directed it and the user needs to supply both crops.

**Full-bleed inside a contained layout.**

```css
.full-bleed { width: 100vw; margin-inline: calc(50% - 50vw); }
```

**Off-canvas / overflowing.** Common in hero sections - the image starts inside the container and runs off the right edge. Usually `margin-right: calc(-1 * var(--gutter))` at mobile and a grid column that extends past the container at desktop.

**Overlapping and offset stacks.** Two or three images offset diagonally with negative margins and different z-indexes. Read the offsets in px from the screenshots; they are almost always on the spacing scale.

**Device / browser frames.** A screenshot inside a mocked-up browser chrome or phone body. Either an SVG frame with the screenshot positioned inside it, or a CSS-built frame (rounded rect, top bar, three dots). Check whether the reference's frame has a shadow and whether the screenshot has its own inner radius - concentric radii matter here.

**Masked shapes.** Circles (`border-radius: 50%`), squircles, blobs, and arch/keyhole shapes:

```css
.arch { border-radius: 9999px 9999px 0 0; }
.blob { clip-path: path("M…"); }               /* export from the design tool */
.mask { -webkit-mask-image: url(/mask.svg); mask-image: url(/mask.svg); mask-size: cover; }
```

**Grayscale logo walls.**

```css
.logo-wall img { filter: grayscale(1); opacity: .6; transition: filter var(--dur), opacity var(--dur); }
.logo-wall img:hover { filter: none; opacity: 1; }
```

**Gradient scrim over a hero image** so text stays readable. This is a legitimate gradient - the kind to avoid is decorative. Match the reference's direction, stops, and opacity:

```css
.hero-media::after {
  content: ""; position: absolute; inset: 0;
  background: linear-gradient(to top, oklch(0 0 0 / .55), oklch(0 0 0 / 0) 60%);
}
```

## Responsive delivery

```html
<img
  src="/img/card-800.jpg"
  srcset="/img/card-400.jpg 400w, /img/card-800.jpg 800w, /img/card-1200.jpg 1200w"
  sizes="(min-width: 1024px) 380px, (min-width: 640px) 45vw, 100vw"
  width="800" height="1000"
  alt="Descriptive alternative text"
  loading="lazy" decoding="async">
```

Rules:

- **`width` and `height` on every `<img>`**, even when CSS overrides them. They give the browser the aspect ratio before the file arrives, which is what prevents shift.
- **`sizes` must reflect the real layout.** A wrong `sizes` makes the browser download a 1600px file for a 380px slot. Compute it from the grid.
- **`loading="lazy"` on everything below the fold; never on the LCP image.** The hero gets `fetchpriority="high"` and no lazy attribute.
- **AVIF → WebP → JPG** in that order via `<picture>`, or let the framework's image component handle it (`next/image`, `nuxt-img`, `astro:assets`, Cloudinary, imgix).
- **SVG for logos and icons**, inlined when they need to inherit `currentColor`.
- **2x assets only where it matters.** A 3x hero is wasted bytes on most screens.

## Alt text

Not optional, and not decorative filler:

- Meaningful image → describe what it shows in the context of the page.
- Purely decorative → `alt=""` (empty, present) so screen readers skip it.
- Image inside a link with no other text → the alt describes the *destination*, not the picture.
- Never `alt="image"`, `alt="photo"`, or the filename.

## Video

Identify which pattern the reference uses; each has a different implementation and a different ask for the user.

### 1. Muted autoplay background loop

The hero-behind-text pattern. Constraints are strict and universally gotten wrong:

```html
<video
  class="hero-video"
  autoplay muted loop playsinline
  preload="metadata"
  poster="/video/hero-poster.jpg"
  aria-hidden="true" tabindex="-1">
  <source src="/video/hero.webm" type="video/webm">
  <source src="/video/hero.mp4" type="video/mp4">
</video>
```

- **`muted` and `playsinline` are both required** or iOS refuses to autoplay and opens fullscreen instead.
- **`poster` is required.** It is what shows before the first frame decodes, and it is what shows under reduced motion and on a failed load. Export it from the video's own first frame.
- **`preload="metadata"`**, not `auto` - a hero video downloading in full blocks everything else.
- **Keep it under ~3MB.** Trim to 6-12s, drop the audio track entirely, cap at 1080p (720p is usually enough behind an overlay), and encode two formats: WebM/VP9 or AV1, plus H.264 MP4 for Safari fallback.
- **Loop point matters.** A video that visibly jumps at the loop looks broken. Either the content loops naturally or the last frame matches the first.
- **Reduced motion and save-data must pause it:**

```js
const rm = matchMedia('(prefers-reduced-motion: reduce)');
const saveData = navigator.connection?.saveData;
if (rm.matches || saveData) { video.removeAttribute('autoplay'); video.pause(); video.load(); }
rm.addEventListener('change', e => e.matches ? video.pause() : video.play().catch(() => {}));
```

- **Never autoplay with sound.** Browsers block it and users hate it.

### 2. Poster-then-play product demo

Shows a still with a play button; loads and plays on click. Best default for anything over 10 seconds. Keep controls, keep audio, and do not autoplay.

### 3. Scroll-scrubbed video

The frame advances with scroll position. Expensive and fragile: it needs a specially encoded file with dense keyframes, and it stutters badly on mid-range hardware. Only build it if the reference actually does it, and always ship a static-image fallback under reduced motion.

### 4. Embedded (YouTube / Vimeo / Mux / Wistia)

Never drop a raw iframe in the page - it costs 500KB-1MB and sets third-party cookies before anyone clicks. Use a facade: render the poster image plus a play button, and swap in the iframe on click. `lite-youtube-embed` is the reference implementation; the pattern is ~30 lines to write directly.

Set `loading="lazy"` on the iframe, and use `youtube-nocookie.com` for the privacy-preserving variant.

### Captions and accessibility

Any video with speech needs a `<track kind="captions" src="…vtt" srclang="en" label="English" default>`. Decorative background video gets `aria-hidden="true"` and `tabindex="-1"` so it is skipped entirely. Never put information in a video that appears nowhere else on the page.

## Icons

Match the reference's icon language: stroke vs. filled, stroke width (1.5px and 2px look very different), corner style, and grid size (20/24 are the common ones). Mixing two icon sets is instantly visible.

Free sets that cover most references: Lucide (1.5-2px stroke, rounded), Heroicons (Tailwind's, outline + solid), Phosphor (six weights), Radix Icons (15px, tight), Tabler (2px stroke, large set).

Inline SVG when the icon needs `currentColor`; a sprite sheet when there are many; never an icon font.

**Emoji are not icons.** If the reference uses emoji, it is one of the rare cases where copying it makes the build look worse - flag it and use a real icon set instead.

## What to ask the user for

Every media slot the build cannot fill becomes an entry in the Phase 3 request, with exact specs. See `references/asset-intake.md`. The specs come straight from the framing recipe: if the reference's team portraits are 800x1000 with the subject's eyes at 30% from the top, that is what you ask for.
