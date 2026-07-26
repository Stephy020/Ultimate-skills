# Asset intake

Phase 3. The build needs things no agent can produce: the user's logo, photos of real people, a licensed font, real numbers. Ask for all of them once, with enough precision that the user can act without a follow-up round trip, then keep building around correctly-sized placeholders.

## The rule

Never fabricate an asset that stands in for reality. A generated "photo of the team", an invented testimonial, a made-up customer logo, or a plausible-looking statistic is not a placeholder - it is a false claim that will ship. Use a neutral, correctly-sized block and list the slot in the report.

Do fill in anything that has a legitimate stand-in: icons from a licensed set, abstract textures and patterns, generated background art that is decorative, and correctly-cropped neutral blocks for photo slots.

## Request format

Every ask has four parts. Missing any one of them produces a useless round trip.

```
### <Item name>  -  <N> needed

**Spec**    800x1000px (4:5 portrait), JPG or WebP, ≥72 DPI, subject's eyes at ~30% from top
**Why**     The About grid uses a staggered portrait column; without it that section
            renders as three gray blocks and the page's only human moment is missing.
**Drop at** public/images/team/<firstname>-<lastname>.jpg   (lowercase, hyphenated)
**Result**  The About section matches the reference exactly - portraits crop identically
            at every breakpoint, the grayscale-to-color hover works, and the staggered
            offset reads as intentional instead of broken.
**If you can't**  I'll keep neutral 4:5 blocks in place. The layout stays correct and
            you can drop files in later with no code change.
```

Group all requests into a single message with a short preamble that says what is blocked and what is not. Then get back to building.

## Standard catalogue

Work through this list against the Phase 2 asset manifest. Most builds need six to ten of these.

### Brand

| Item | Spec to request | What it unblocks |
|---|---|---|
| Primary logo | SVG (preferred) or 1000px+ PNG with transparency | Header, footer, OG image, favicon source |
| Monochrome logo | SVG, single color, no embedded fills | Dark header, footer, watermark, print |
| Icon mark | SVG, square, legible at 32px | Favicon, app icon, avatar, compact header |
| Favicon source | 512x512 PNG or SVG | `favicon.ico`, `apple-touch-icon`, manifest icons |
| Brand colors | Hex values, or "match the reference" | The accent token; without it the palette is a stated derivation |
| Brand font files | The licensed `.woff2` + the license PDF | Exact type match instead of a substitute |

### Photography

| Item | Spec to request | What it unblocks |
|---|---|---|
| Hero image | 2400x1350 (16:9) or per the reference's ratio, JPG/WebP, subject off-center for text overlay | The single largest visual on the page and the LCP element |
| Team portraits | 800x1000 (4:5), consistent lighting and background across all of them | The About grid; consistency is what makes the grid read as designed |
| Product / screenshot | 2x the display size, PNG for UI, real data not lorem | Feature sections, device frames |
| Office / process / detail | 1600px+ long edge, same color treatment as the rest | Secondary sections, the texture between big moments |
| Customer logos | SVG each, on transparent, plus written permission to display | The logo wall - cannot be substituted or invented |

Say this explicitly when asking for portraits: they must be shot or edited consistently. Five photos with five different backgrounds and color temperatures will look wrong in a grid no matter how good the code is. If they only have inconsistent photos, a uniform duotone or grayscale treatment rescues them - offer it.

### Video

| Item | Spec to request | What it unblocks |
|---|---|---|
| Hero background loop | 6-12s, 1920x1080, no audio track, seamless loop point, MP4 source | The autoplay background pattern; without it the hero uses a still |
| Product demo | Any length, with audio, 1080p+ | The poster-then-play section |
| Poster frame | Or "I'll pull frame 1" | What shows before playback, under reduced motion, and on failure |
| Captions | VTT file or a transcript to convert | Accessibility compliance for any video with speech |

Always add: "I'll compress and encode to WebM + MP4, strip the audio from the background loop, and generate the poster - send the highest-quality original you have."

### Copy and facts

| Item | Why it must come from the user |
|---|---|
| Company name, tagline, elevator pitch | Sets the voice for every other line |
| Real headline and subhead, or approval of drafts | I can write in the reference's syntax, but the claims must be yours |
| Testimonials with names, titles, companies | Requires the quoted person's permission; inventing them is fraud |
| Metrics, pricing, guarantees | Legally binding claims |
| Team names, roles, bios | Pairs with the portraits |
| Contact details, address, social links | Footer, schema markup, contact form target |
| Legal pages | Privacy policy, terms, cookie notice - templates need review |

For copy specifically, offer the useful middle ground: *"Send me bullet points and I'll write them in the reference's voice - sentence case, 6-9 word headlines, verb-first buttons - then you approve before it ships."* That gets a real page written without inventing claims.

### Technical

| Item | What it unblocks |
|---|---|
| Domain name | Deploy target, canonical URLs, OG tags, sitemap |
| Form destination | Email address, Formspree/Resend key, or an API endpoint |
| Analytics choice | Plausible/Fathom/GA4 - and the site ID |
| CMS decision | Whether content is hardcoded or editable, which changes the whole data layer |
| Existing accounts | Vercel/Netlify/Cloudflare, so deploy goes to their account not a new one |

## Placeholder policy while you wait

Every unfilled slot gets a placeholder that is *correct in every dimension except the content*:

```html
<!-- ASSET SLOT: team portrait, 4:5, public/images/team/*.jpg -->
<div class="media media--portrait" data-asset-slot="team-portrait" role="img"
     aria-label="Team portrait placeholder">
</div>
```

```css
[data-asset-slot] {
  background: var(--surface);
  border: 1px dashed var(--border);
  display: grid; place-items: center;
}
[data-asset-slot]::after {
  content: attr(data-asset-slot);
  font: var(--text-xs)/1 var(--font-mono); color: var(--text-muted);
}
@media not all and (scripting: none) { /* production build strips the dashed style */ }
```

Requirements:

- **Exact aspect ratio and exact grid position.** The point is to prove the layout is right before the real file lands.
- **Neutral fill from the token palette.** Not a gradient, not a stock "image placeholder" icon, not a gray-to-purple blob.
- **A `data-asset-slot` attribute** so `grep -rn 'data-asset-slot' src/` produces the outstanding list at any moment.
- **A build-time check** that fails the production build if any slot remains - one grep in the CI pipeline. Never let a dashed placeholder reach a live site silently.

## Reporting back

The final report names every open slot with its spec, so the user has a to-do list rather than a mystery:

```
Open asset slots (5):
  hero-image        2400x1350 16:9      → public/images/hero.jpg
  team-portrait     800x1000 4:5  x3    → public/images/team/*.jpg
  customer-logos    SVG x6              → public/images/logos/*.svg
  hero-video        6-12s 1920x1080     → public/video/hero.mp4  (still fallback active)
  brand-font        GT Walsheim .woff2  → public/fonts/  (using Nunito Sans, ~2% wider)

Everything else is built and verified. Drop files at those paths and they render
with no code change.
```

## Anti-patterns

- "Please provide some images." No spec, no path, no reason - guarantees another round trip.
- Generating a photorealistic person and shipping it as a team member.
- Writing a testimonial with a plausible name and job title.
- Filling a metrics band with round numbers that sound right.
- Using the reference site's own photos as "temporary" placeholders. They end up committed.
- Blocking the entire build on an asset. Build around it and report the gap.
- Asking for assets at the end. The specs come from the layout, so ask as soon as Phase 2 produces the manifest - before the build, not after.
