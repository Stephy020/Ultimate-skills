# Typography

The font is the most visible thing in a replica. Get the color slightly wrong and people feel it; get the font wrong and people see it. Do this before layout, not after.

## 1. Identify what is actually loading

`getComputedStyle().fontFamily` returns the declared stack, which is not proof that the first entry loaded. Check three things from `ref-tokens.json`:

- `typography.families` - the declared stacks and their usage counts
- `fonts.faces` - `@font-face` rules with the real file URLs, weights, styles, and `unicode-range`
- `fonts.loaded` - `document.fonts` entries that reported `status: "loaded"`

The `@font-face` `src` URL is the answer. The filename usually names the font outright (`/fonts/GT-Walsheim-Medium.woff2`), and the host tells you the licensing path:

| Host pattern | Meaning |
|---|---|
| `fonts.gstatic.com` | Google Fonts - free, self-host the files |
| Same-origin `/fonts/*.woff2` | Self-hosted - could be anything; read the filename |
| `use.typekit.net` | Adobe Fonts - needs an Adobe subscription |
| `use.typography.com` | Hoefler&Co - commercial license |
| `cloud.typenetwork.com`, `fast.fonts.net` | Monotype/Type Network - commercial |
| No `@font-face`, system stack | `-apple-system`/`ui-sans-serif` - free, just copy the stack |

If there is no `@font-face` and the family is a real name, it may be loaded via a stylesheet on another origin whose rules are unreadable from script. Check the network log:

```bash
$B network | grep -Ei '\.(woff2?|ttf|otf)(\?|$)'
```

## 2. Decide the source

Three outcomes, in order of preference:

**Free and self-hostable.** SIL OFL / Apache / Google Fonts. Download the `.woff2` files, put them in `public/fonts/`, ship the license file, write your own `@font-face`. Never hotlink `fonts.googleapis.com` - it is an extra connection, a third-party request, and slower than serving from your own origin.

**Commercial, user must license.** Name the font, name the foundry, give a rough web license cost, and offer the closest free substitute so the build proceeds. This is an `ASK USER` item for `references/asset-intake.md`.

**Proprietary, no license exists.** Custom cuts (Airbnb Cereal, Uber Move, Netflix Sans, Circular for Spotify) cannot be bought. Substitute using the matching method below.

Never download the reference's `.woff2` and ship it. That is the one action to refuse outright.

## 3. Matching a font you cannot use

Match on skeleton, not on vibe. Compare, in this order:

1. **Classification** - geometric sans (Futura-like: circular `o`, single-storey `a`), grotesque (Helvetica-like: closed apertures, horizontal terminals), neo-grotesque (Inter-like: large x-height, open apertures), humanist (calligraphic stress, angled terminals), transitional/old-style serif, slab, display.
2. **x-height ratio** - the single most impactful metric. A high x-height font swapped for a low one changes the whole page's density even at the same `font-size`.
3. **Width / advance** - does the line break in the same place? Measure a known string.
4. **Terminal treatment** - flat vs. angled cuts on `t`, `e`, `s`, `c`.
5. **Single vs. double-storey `a` and `g`** - the fastest visual identifier.
6. **Available weights and whether it is variable.**

Substitutions that hold up:

| Unavailable | Free match | Why |
|---|---|---|
| Circular, Cera, Poppins-ish geometric | Poppins, Outfit, Plus Jakarta Sans | Geometric, single-storey `a`, circular bowls |
| GT America, Founders Grotesk | Inter, Geist, Public Sans | Neo-grotesque, high x-height, wide range |
| Helvetica Now, Neue Haas | Inter Tight, Archivo, Instrument Sans | Tight neo-grotesque |
| Söhne, Graphik | Inter, Manrope, Hanken Grotesk | Slightly humanist grotesque |
| Aeonik, Neue Montreal | Space Grotesk, Familjen Grotesk, Bricolage | Quirky terminals, geometric base |
| GT Walsheim, Brandon | Nunito Sans, Be Vietnam Pro | Soft geometric, rounded |
| Tiempos, Freight Text | Source Serif 4, Newsreader, Literata | Contemporary text serif |
| Canela, GT Super | Instrument Serif, Fraunces, Playfair Display | High-contrast display serif |
| Söhne Mono, GT America Mono | JetBrains Mono, Geist Mono, IBM Plex Mono | Coding mono with real italics |
| SF Pro / system | `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif` | Just use the stack |

Verify the substitution by rendering the reference's actual hero headline at the reference's actual size in both fonts and comparing widths. If the substitute is more than ~4% wider or narrower, adjust `letter-spacing` or pick another.

## 4. Self-hosting correctly

```css
@font-face {
  font-family: "Inter";
  src: url("/fonts/inter-variable.woff2") format("woff2-variations");
  font-weight: 100 900;          /* variable: declare the range */
  font-style: normal;
  font-display: swap;            /* never `block`; never omit */
  unicode-range: U+0000-00FF, U+0131, U+2000-206F, U+2074, U+20AC, U+2122;
}
```

- **Variable fonts** where available: one file covers every weight, usually smaller than two static cuts.
- **Subset** to the ranges the site actually uses. Latin-only typically cuts a variable file by 60-80%. `pyftsubset` (fonttools) or `glyphhanger` does this.
- **`woff2` only.** Every browser that matters supports it; shipping `woff`/`ttf` fallbacks doubles the payload for no one.
- **Preload the fonts used above the fold**, and only those:
  ```html
  <link rel="preload" href="/fonts/inter-variable.woff2" as="font" type="font/woff2" crossorigin>
  ```
  `crossorigin` is required even same-origin, or the preload is fetched twice.
- **Never `@import`** a font stylesheet. It serializes the request behind CSS parsing.

## 5. Metric-matched fallback (kills the layout jump)

`font-display: swap` shows the fallback first, then swaps. If the fallback has different metrics, the page visibly reflows. Override the fallback's metrics so both fonts occupy the same space:

```css
@font-face {
  font-family: "Inter Fallback";
  src: local("Arial");
  ascent-override: 90.2%;
  descent-override: 22.48%;
  line-gap-override: 0%;
  size-adjust: 107.4%;
}

:root { --font-sans: "Inter", "Inter Fallback", system-ui, sans-serif; }
```

Get the numbers from the `fontaine` or `@capsizecss/metrics` packages, or compute them: `size-adjust` = target font's unitsPerEm-normalized avg width ÷ fallback's. Next.js `next/font` and Nuxt fontaine do this automatically - if the project uses them, use them.

Verify: load the page with the webfont blocked in DevTools and confirm nothing moves when it un-blocks.

## 6. Rendering details worth copying

These are small and they are exactly what separates a careful build from a template:

```css
body {
  font-feature-settings: "kern" 1, "liga" 1;
  -webkit-font-smoothing: antialiased;      /* only if the reference does it */
  text-rendering: optimizeLegibility;
}

/* tabular numerals wherever numbers sit in a column or animate */
.stat, .price, td.num { font-variant-numeric: tabular-nums; }

/* optical sizing on variable fonts that support it */
h1, h2 { font-optical-sizing: auto; }

/* stop orphans in headlines */
h1, h2, h3 { text-wrap: balance; }
p { text-wrap: pretty; }
```

`text-wrap: balance` on headings is worth checking against the reference - many carefully-built sites manually break headlines with `<br>` at specific breakpoints, and `balance` reproduces the intent more robustly.

Check whether the reference uses `-webkit-font-smoothing: antialiased`. It makes text lighter on macOS; matching it or not matching it is a visible difference in weight.

## 7. The scale in context

Record from the extraction, per breakpoint:

| Element | 375px | 768px | 1440px |
|---|---|---|---|
| Hero H1 | | | |
| Section H2 | | | |
| Card title | | | |
| Body | | | |
| Caption/meta | | | |

Body size usually does not change. Display sizes change a lot. If the reference uses `clamp()`, take its exact arguments from the extraction rather than approximating with breakpoints - the interpolation behavior differs.

## Checks before leaving this phase

- [ ] Every `@font-face` in the reference accounted for: identified, sourced or substituted
- [ ] License confirmed; license file in the repo for self-hosted fonts
- [ ] `woff2` only, subset, `font-display: swap`
- [ ] Above-the-fold fonts preloaded with `crossorigin`
- [ ] Metric-matched fallback in place; no visible reflow on swap
- [ ] Weights limited to what the reference uses (usually two or three)
- [ ] Negative tracking on display sizes, matching the reference's values
- [ ] Rendered headline width within ~4% of the reference at 1440
