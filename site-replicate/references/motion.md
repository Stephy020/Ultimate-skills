# Motion

Motion is what a screenshot cannot show and what most replicas skip. Build the catalogue in Phase 2, implement it last in Phase 4, verify the timing in Phase 5.

## The catalogue

One row per distinct animation on the page. Fill it from the Phase 1 scroll frames and from `ref-tokens.json` → `motion`.

| # | Element | Trigger | Property | From → To | Duration | Easing | Delay/stagger | Replays |
|---|---|---|---|---|---|---|---|---|
| 1 | Hero H1 | load | opacity + translateY | 0, 24px → 1, 0 | 700ms | ease-out | 0 | no |
| 2 | Hero subhead | load | opacity + translateY | 0, 24px → 1, 0 | 700ms | ease-out | 100ms | no |
| 3 | Feature cards | scroll, 20% visible | opacity + translateY | 0, 32px → 1, 0 | 600ms | ease-out | 80ms stagger | no |
| 4 | Logo strip | always | translateX | 0 → -50% | 40s | linear | - | infinite |
| 5 | Primary button | hover | background + translateY | -, 0 → -, -1px | 150ms | ease-out | - | - |
| 6 | Header | scroll > 40px | background + border | transparent → surface + 1px | 250ms | ease-in-out | - | - |

Anything that moves goes in the table. If the table has one row, you have not looked hard enough - a typical marketing site has 8-15.

## Durations and easing that read as professional

Take the real values from the extraction. When the extraction is ambiguous, these are the bands that competent sites sit in:

| Kind | Duration | Easing |
|---|---|---|
| Hover, focus, small state change | 120-200ms | `cubic-bezier(0.16, 1, 0.3, 1)` |
| Dropdown, tooltip, accordion | 200-300ms | `cubic-bezier(0.65, 0, 0.35, 1)` |
| Scroll reveal | 500-800ms | `cubic-bezier(0.16, 1, 0.3, 1)` |
| Modal, drawer | 300-400ms | `cubic-bezier(0.32, 0.72, 0, 1)` |
| Page transition | 400-600ms | `cubic-bezier(0.65, 0, 0.35, 1)` |
| Marquee full cycle | 20-60s | `linear` (the only correct use of linear) |
| Stagger between siblings | 60-120ms | - |

Tells that the motion was not designed: everything at 300ms; CSS default `ease` everywhere; `linear` on a fade; bounce/spring easing on serious UI; reveal distances over 60px; stagger over 150ms (the last card arrives long after the user has read the first).

## Scroll reveal

The most common animation on the web, and the one most often done badly - with a library, without reduced-motion support, and re-triggering every time the user scrolls past.

Use `assets/motion.css` + `assets/scroll-reveal.js`. The pattern:

```css
[data-reveal] {
  opacity: 0;
  transform: translateY(var(--reveal-distance, 24px));
  transition:
    opacity var(--dur-slow, 600ms) var(--ease-out),
    transform var(--dur-slow, 600ms) var(--ease-out);
  transition-delay: var(--reveal-delay, 0ms);
  will-change: opacity, transform;
}
[data-reveal].is-revealed { opacity: 1; transform: none; }

@media (prefers-reduced-motion: reduce) {
  [data-reveal] { opacity: 1; transform: none; transition: none; }
}
```

```js
const io = new IntersectionObserver((entries) => {
  for (const e of entries) {
    if (!e.isIntersecting) continue;
    e.target.classList.add('is-revealed');
    io.unobserve(e.target);          // reveal once - never re-animate
  }
}, { threshold: 0.15, rootMargin: '0px 0px -10% 0px' });
```

Points that matter:

- **`threshold: 0.15`** matches the common "starts when about a fifth is visible". Read the real trigger point off the scroll frames.
- **`rootMargin` with a negative bottom** delays the trigger slightly so elements are not already fully on screen when they animate.
- **`unobserve` after revealing.** Content that re-animates on scroll-up is a strong amateur tell unless the reference genuinely does it.
- **Remove `will-change` after the transition ends** on long lists; leaving it on hundreds of elements costs memory.
- **Elements above the fold must not be reveal-gated.** If JS is slow or fails, the hero must still be visible. Either reveal them on load, or start them visible and only gate below-the-fold content.

### Stagger

```html
<div class="grid" data-stagger="80">
  <article data-reveal>…</article>
  <article data-reveal>…</article>
  <article data-reveal>…</article>
</div>
```

The script sets `--reveal-delay` per child from the parent's `data-stagger`. Cap total stagger at ~400ms; beyond that the last item feels broken rather than choreographed.

### Direction

Match the reference. Cards usually rise (`translateY`). Side-by-side content often comes in from the side it sits on (text from the left, image from the right, i.e. `translateX(-32px)` / `translateX(32px)`). Set `--reveal-x` / `--reveal-distance` per element rather than hardcoding.

## Continuous right-to-left motion (marquee / logo strip / ticker)

Very common: a logo wall, testimonial rail, or word ticker sliding continuously. The correct implementation duplicates the content so the loop is seamless.

```html
<div class="marquee" style="--marquee-duration: 40s">
  <div class="marquee__track">
    <ul class="marquee__group">…logos…</ul>
    <ul class="marquee__group" aria-hidden="true">…same logos again…</ul>
  </div>
</div>
```

```css
.marquee {
  overflow: hidden;
  /* the edge fade - present on nearly every well-made marquee */
  mask-image: linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent);
}
.marquee__track {
  display: flex;
  width: max-content;
  animation: marquee-x var(--marquee-duration, 40s) linear infinite;
}
.marquee__group { display: flex; gap: var(--space-7); flex-shrink: 0; }

@keyframes marquee-x {
  from { transform: translateX(0); }
  to   { transform: translateX(-50%); }   /* exactly one group width */
}

.marquee:hover .marquee__track { animation-play-state: paused; }

@media (prefers-reduced-motion: reduce) {
  .marquee__track { animation: none; }
  .marquee { mask-image: none; overflow-x: auto; }
}
```

Details that make it correct:

- **`translateX(-50%)` with the content duplicated exactly twice.** Any other value jumps at the loop point.
- **`aria-hidden` on the duplicate**, or screen readers read every logo twice.
- **`linear`, always.** Any easing makes the loop visibly stutter.
- **Duration is a function of content width.** Same duration with more logos means faster movement. To keep a constant speed across breakpoints, set the duration from the measured track width in JS: `duration = trackWidth / pxPerSecond`.
- **Left-to-right** is the same animation with `to { transform: translateX(50%) }` and the groups reversed, or simply `animation-direction: reverse`.
- **Vertical** versions swap `translateX` for `translateY` and the mask to `180deg`.

Measure the reference's speed from the two marquee frames captured 2s apart: `px moved / 2 = px per second`, then `duration = groupWidth / pxPerSecond`.

## Parallax and scroll-linked motion

Prefer the native scroll-driven animations API where support allows - it runs off the main thread and needs no scroll listener:

```css
@supports (animation-timeline: view()) {
  .parallax-media {
    animation: parallax linear both;
    animation-timeline: view();
    animation-range: entry 0% exit 100%;
  }
  @keyframes parallax {
    from { transform: translateY(-8%); }
    to   { transform: translateY(8%); }
  }
}
```

Fallback, and for browsers without it, a `requestAnimationFrame`-throttled listener - never an unthrottled `scroll` handler:

```js
let ticking = false;
addEventListener('scroll', () => {
  if (ticking) return;
  ticking = true;
  requestAnimationFrame(() => {
    const y = scrollY;
    for (const el of parallaxEls) {
      const rate = Number(el.dataset.parallax) || 0.15;
      el.style.transform = `translate3d(0, ${(y - el.offsetTop) * rate}px, 0)`;
    }
    ticking = false;
  });
}, { passive: true });
```

Ratios: background media 0.1-0.3, foreground accents 0.05-0.15. Anything above 0.4 reads as broken rather than deep. Disable entirely under `prefers-reduced-motion` - parallax is a known vestibular trigger.

## Header on scroll

Four behaviors, often combined. Match exactly what the Phase 1 header frames showed.

```css
.site-header {
  position: sticky; top: 0; z-index: 50;
  background: transparent;
  border-bottom: 1px solid transparent;
  transition: background var(--dur) var(--ease-in-out),
              border-color var(--dur) var(--ease-in-out),
              height var(--dur) var(--ease-in-out),
              transform var(--dur) var(--ease-in-out);
}
.site-header.is-scrolled {
  background: color-mix(in oklch, var(--bg) 80%, transparent);
  backdrop-filter: saturate(1.4) blur(12px);
  border-bottom-color: var(--border);
}
.site-header.is-hidden { transform: translateY(-100%); }   /* hide on scroll down */
```

```js
let last = 0;
addEventListener('scroll', () => {
  const y = scrollY;
  header.classList.toggle('is-scrolled', y > 40);
  header.classList.toggle('is-hidden', y > last && y > 200);   // down + past hero
  last = y;
}, { passive: true });
```

Use `backdrop-filter` only if the reference does. It is expensive on low-end devices and a solid background is often what the reference actually uses.

## Text reveal by mask

Sharper than a plain fade and common on design-led sites. Each line sits in an `overflow: hidden` wrapper and slides up from below.

```css
.line-mask { overflow: hidden; }
.line-mask > span {
  display: block;
  transform: translateY(110%);
  transition: transform 800ms var(--ease-out);
  transition-delay: var(--reveal-delay, 0ms);
}
.is-revealed .line-mask > span { transform: none; }
```

Split by line, not by character. Per-character animation on a headline is slow to read and is itself a generic-AI tell unless the reference does it. Split at build time or with `Intl.Segmenter`; do not ship a 40KB text-splitting library for one headline.

## Hover states

Read the exact magnitudes off the reference; these are the common ones:

```css
.btn {
  transition: background var(--dur-fast) var(--ease-out),
              transform var(--dur-fast) var(--ease-out),
              box-shadow var(--dur-fast) var(--ease-out);
}
.btn:hover { background: var(--accent-hover); transform: translateY(-1px); }
.btn:active { transform: translateY(0); transition-duration: 60ms; }

.card { transition: border-color var(--dur) var(--ease-out), transform var(--dur) var(--ease-out); }
.card:hover { border-color: var(--border-strong); transform: translateY(-2px); }

/* image tile: the image scales, the frame does not */
.tile { overflow: hidden; border-radius: var(--radius); }
.tile img { transition: transform 500ms var(--ease-out); }
.tile:hover img { transform: scale(1.04); }

/* underline that draws from the left */
.link { background-image: linear-gradient(currentColor, currentColor);
        background-size: 0% 1px; background-position: 0 100%;
        background-repeat: no-repeat;
        transition: background-size var(--dur) var(--ease-out); }
.link:hover { background-size: 100% 1px; }
```

Always pair `:hover` with `:focus-visible` so keyboard users get the same affordance, and never gate an affordance behind hover alone on touch.

## Counters and number animation

```js
function countTo(el, target, ms = 1400) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
    el.textContent = target.toLocaleString(); return;
  }
  const t0 = performance.now();
  const tick = (t) => {
    const p = Math.min((t - t0) / ms, 1);
    const eased = 1 - Math.pow(1 - p, 3);            // ease-out cubic
    el.textContent = Math.round(target * eased).toLocaleString();
    if (p < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
```

Use `font-variant-numeric: tabular-nums` on the element or the layout jitters as digits change width. Trigger from the same IntersectionObserver as the reveals.

## Performance rules

- **Animate `transform` and `opacity` only.** Anything else (width, height, top, margin, box-shadow, filter) triggers layout or paint every frame.
- `will-change` on elements about to animate, removed after. Never as a blanket rule.
- `contain: layout paint` on independently-animating sections.
- Passive scroll listeners; `requestAnimationFrame` throttling; `IntersectionObserver` instead of `getBoundingClientRect` in a scroll handler.
- Do not add GSAP/Framer/AOS/Lenis for effects that are 20 lines of CSS. If the reference genuinely uses scroll-smoothing or timeline choreography that CSS cannot express, then reach for a library - and say why.

## Reduced motion

Every animation needs an answer here. The blanket reset belongs in the stylesheet, and per-effect overrides handle the cases where "instant" is wrong:

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
}
```

Reduced motion means *reduced*, not *removed*: keep opacity fades (they do not trigger vestibular responses), drop the movement. Autoplaying background video should pause and show its poster. Marquees should stop and become scrollable. Parallax should be off entirely.

Verify by emulating the setting in DevTools and reloading. Every page must be fully usable and fully readable with it on.
