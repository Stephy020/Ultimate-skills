# Replicate vs. replace

Read once, at Phase 0. Say the conclusion to the user in two sentences, then build. Do not lecture, do not repeat it in later phases, and do not refuse work that is ordinary.

## The line

Copying how a site is *built* is normal professional practice. Every design system in existence was learned by measuring other people's work. Grid, type scale, spacing rhythm, color structure, border language, component anatomy, and motion timing are craft. Reproduce them exactly.

What belongs to someone else is the *identity*: the marks that make a visitor think they are looking at that specific company, and the creative work that company paid for.

| Replicate exactly | Replace with the user's own |
|---|---|
| Grid, container widths, breakpoints | Logo, wordmark, favicon, brand name |
| Type scale, weights, letter-spacing, line-height | Licensed fonts the user has no license for (see below) |
| Color structure and contrast steps | Trademarked brand colors used *as* the brand |
| Spacing scale and vertical rhythm | Photography of real people, offices, products |
| Border widths, radii, shadow ladder | Illustrations, custom icon sets, 3D renders |
| Component anatomy and states | Body copy, headlines, taglines |
| Section order and page structure | Testimonials, customer names, customer logos |
| Animation triggers, distances, durations, easing | Case studies, statistics, pricing |
| Image framing, aspect ratios, crop behavior | Legal pages, privacy policy, terms |
| Video usage pattern (autoplay/loop/poster/scrub) | The video files themselves |

## Two modes

**`system-match`** - the default, and what almost every request actually wants. Same design system, same feel, same quality bar; the user's own brand, copy, and media. This is what "make it look exactly like X" means in practice, because the user does not want X's logo on their own site.

**`full-restore`** - everything identical, brand assets included. Legitimate when the user owns the reference site (rebuilding their own marketing site on a new stack, recovering a site with no source, migrating off a page builder) or has written permission. Ask once, take the answer, move on.

## How to say it

One time, in Phase 0, in two sentences. Then build:

> I'll match the design system exactly - type scale, color structure, spacing, borders, radii, and every animation. Your logo, photos, and copy go in place of theirs; tell me if you own this site and I'll copy those too.

That is the whole conversation. Do not add caveats to later messages, do not add a disclaimer to the README, do not water down the fidelity of the work.

## Fonts specifically

Fonts are the most common real legal problem in a replica, and the easiest to get right.

- **Open source (SIL OFL, Apache)** - Inter, Geist, Manrope, Satoshi (check version), Public Sans, Source Serif, IBM Plex, Space Grotesk, JetBrains Mono. Self-host freely.
- **Google Fonts** - free for web. Self-host the files rather than hotlinking; it is faster and avoids a third-party request.
- **Commercial foundry** (Monotype, Klim, Commercial Type, Colophon, Pangram Pangram, Displaay, Grilli) - the user needs their own webfont license, priced on pageviews. Say which font it is, roughly what a license costs, and offer the closest free alternative so the build is not blocked.
- **Custom/proprietary** (a foundry cut it for that company - Airbnb Cereal, Uber Move, Netflix Sans, Spotify Circular) - no license exists to buy. Substitute; `references/typography.md` has the matching method.

Never lift a `.woff2` from the reference site's CDN and ship it. That is the one font action to refuse.

## Assets that must come from the user

These have no substitute and no generated stand-in. They go in the Phase 3 request:

- Logo files (SVG preferred, plus a monochrome version and a favicon source)
- Photographs of real people, real premises, real products
- Customer logos and testimonials (needs the customer's permission too)
- Real metrics, pricing, and claims
- Legal copy

Generating a fake testimonial, a fake customer logo wall, or a fake statistic to fill a section is not a placeholder. It is a false statement on a live site. Use an empty-state treatment or a correctly-sized neutral block and list the slot in the report.

## Screenshots and scraped media

Downloading the reference's images to measure them (dimensions, crop, aspect ratio, dominant color) is fine and is part of Phase 1. Shipping them is not, under `system-match`. Delete the capture directory from the build, add it to `.gitignore`, and grep for the reference domain before the first commit:

```bash
grep -rIn --exclude-dir=node_modules --exclude-dir=.git \
  -e 'reference-domain\.com' -e 'cdn\.reference' ./src ./public
```
