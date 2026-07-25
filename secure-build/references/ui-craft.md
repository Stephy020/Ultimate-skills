# UI craft: removing the AI look

Default AI-generated UI has a recognizable signature: purple gradients, emoji bullets, pill badges, three feature cards, and copy that says nothing. Users read it as low-effort and untrustworthy. This file is the catalogue of what to remove and what to do instead.

## Contents

- [Banned on sight](#banned-on-sight)
- [Copy](#copy)
- [Color](#color)
- [Typography](#typography)
- [Layout and space](#layout-and-space)
- [Components](#components)
- [Motion](#motion)
- [States](#states)
- [Accessibility (WCAG 2.2 AA)](#accessibility-wcag-22-aa)
- [Dark mode](#dark-mode)
- [Performance as design](#performance-as-design)
- [The judgment pass](#the-judgment-pass)

## Banned on sight

| Pattern | Why it reads as AI slop | Do this instead |
|---|---|---|
| Gradient text headings (`bg-clip-text` + `from-purple-600 to-pink-500`) | The single strongest tell | Solid ink color, larger size, tighter tracking |
| Purple/indigo -> pink/blue gradient anywhere | Default palette of every generated template | One accent color chosen for the domain; gradients only as subtle surface tints if at all |
| Emoji as icons, bullets, or in headings (🚀 ✨ 🔥 💡 ⚡) | Nothing shipped by a design team does this | A real icon set (Lucide, Phosphor, Radix, Heroicons) at consistent size and stroke |
| Decorative badges: "AI-Powered", "New!", "Blazing Fast", "✨ Now with AI" | Zero information, pure filler | Delete. Use badges only for state: `Draft`, `3 failing`, `Beta` |
| Three-column feature grid, icon + 3-word title + 2 lines of filler | The canonical generated landing page | Show the product: real screenshot, real data, a specific claim with a number |
| `shadow-2xl` + `rounded-3xl` + backdrop blur stacked for decoration | Depth used as decoration rather than hierarchy | One or two elevation levels total; radius consistent (e.g. 6/8/12px) |
| Glassmorphism panels over gradient blobs | 2021 template aesthetic | Flat surfaces, real borders (`1px` at 8-12% contrast), deliberate background |
| Everything centered, everything equal weight | No hierarchy, no focal point | Left-align body content; one clear primary action per view |
| Identical cards in a uniform grid for non-uniform content | Content forced into a template | Vary size/prominence by importance; use lists/tables when data is tabular |
| "Trusted by" with fake logos, fake testimonials, invented metrics | Fabrication | Omit until real. Empty is better than fake |
| Hero with a stock illustration of abstract shapes | Says nothing about the product | Product UI screenshot, a real terminal, or nothing |
| Sparkle/wand iconography for anything AI | Cliché | Name the capability plainly |
| Lorem ipsum, "Your Name Here", `TODO` copy shipped | Unfinished | Write real copy or cut the section |
| Full-width `max-w-7xl` text | Unreadable line length | 60-75ch measure for prose |
| Animated gradient borders, marquee logo strips, floating blobs | Motion without purpose | Motion only for state change and orientation |

Run `scripts/ui_slop_scan.py <ui-dir>` to catch the mechanical instances, then do the judgment pass by eye.

## Copy

Delete these words and their sentences: *seamlessly, effortlessly, unlock, elevate, revolutionize, supercharge, game-changing, cutting-edge, robust, powerful, leverage, dive in, embark, journey, in today's fast-paced world, whether you're X or Y, the possibilities are endless*.

Rules:
- Say what it does, in the user's words, in one line. "Track invoices and get paid" beats "Streamline your financial workflow".
- Numbers over adjectives: "Deploys in 40 seconds" beats "lightning fast".
- Buttons are verbs describing the outcome: `Create invoice`, not `Get Started` / `Submit` / `Click here`.
- Errors state cause and fix: "Card declined - try another card or contact your bank", not "Something went wrong".
- Sentence case for headings and buttons; Title Case reads like a 2010 template.
- No exclamation marks in product chrome. One is a mistake; two is a personality.
- Empty states explain what will appear and give the action that fills it.
- Microcopy near risky actions states the consequence ("This deletes 4 projects. Cannot be undone.").

## Color

- Pick one accent. Everything else is neutral. If a second accent exists, it means something (destructive, warning).
- Neutrals are not pure gray: tint them slightly toward the accent's hue for cohesion.
- Do not use pure black (`#000`) on white; use `#0A0A0B`-`#18181B` range. Pure white surfaces on dark mode are equally harsh.
- Semantic colors are fixed roles: success/warning/danger/info, each with a text-safe and a surface variant.
- Contrast: body text >= 4.5:1, large text and UI borders/icons >= 3:1. Verify, do not eyeball.
- Never encode meaning in color alone - add an icon, label, or shape.
- Avoid the default Tailwind `indigo-600`/`violet-500` pairing; it is the fingerprint of generated UI. `zinc`/`stone`/`slate` neutrals with a considered accent (a deep green, an ink blue, an amber, a brick red) read as designed.

A workable token set:

```css
:root {
  --bg: #FCFCFD;  --surface: #FFFFFF;  --border: #E4E4E7;
  --text: #18181B; --text-muted: #52525B; --text-subtle: #A1A1AA;
  --accent: #1D4ED8; --accent-hover: #1E40AF; --accent-fg: #FFFFFF;
  --danger: #B42318; --warning: #B54708; --success: #067647;
  --radius: 8px; --radius-sm: 6px;
  --shadow-sm: 0 1px 2px rgb(16 24 40 / .06);
  --shadow-md: 0 4px 12px -2px rgb(16 24 40 / .10);
}
```

## Typography

- Two families maximum, and one is usually enough. System stack or a real typeface (Inter, Geist, Söhne-alikes, IBM Plex, Instrument, a serif for editorial). If a display face is used, use it only for display.
- Define a scale and never freelance sizes: e.g. 12, 14, 16, 18, 20, 24, 30, 36, 48.
- Hierarchy comes from size + weight + color, not from color alone and never from all-caps everything.
- Headings: tighter tracking at large sizes (`-0.02em`), line-height ~1.1-1.2. Body: line-height 1.5-1.6, tracking 0.
- Limit weights to 2-3 (e.g. 400/500/600). Avoid 700+ for body UI; avoid 300 for small text.
- Tabular numerals (`font-variant-numeric: tabular-nums`) in tables, prices, timers, and metrics.
- Never center long paragraphs. Never justify. Cap prose at ~65ch.

## Layout and space

- One spacing scale (4px base: 4/8/12/16/24/32/48/64). Every gap comes from it.
- Space communicates grouping - related items closer, unrelated further. Uniform spacing everywhere means no structure.
- Establish a grid and let elements break it deliberately, not randomly.
- Give the page one focal point. If everything is emphasized, nothing is.
- Density matters: dashboards and tables should show more rows, not float three cards in an ocean of padding.
- Align to a consistent left edge; ragged left edges look accidental.
- Responsive: design the narrow layout as a real layout, not the desktop one squeezed. Tap targets >= 44x44px. Test at 320px, 768px, 1280px, 1920px.
- Avoid layout shift: reserve space for images/async content (aspect-ratio, skeletons that match final size).

## Components

**Buttons** - primary (one per view), secondary, ghost, destructive. Consistent height (32/36/40), consistent padding, consistent radius. Disabled state must still be readable. Loading state replaces the label with a spinner *and* keeps the width stable.

**Forms** - labels above inputs (not placeholders as labels), inline validation on blur not on every keystroke, error text below the field in danger color with an icon, required marked explicitly, autocomplete attributes set, submit disabled only while in flight. Group related fields; one column beats two for most forms.

**Tables** - left-align text, right-align numbers, tabular numerals, sticky header, zebra only if it aids scanning, row actions revealed on hover but reachable by keyboard, pagination or virtualization for >100 rows, sortable columns show their state.

**Cards** - only when the content is genuinely a unit. A card with one line of text is a div with extra shadow.

**Navigation** - current location always visible, breadcrumbs for depth >2, no more than 7 top-level items, keyboard shortcut for search on a real app.

**Modals** - only for focused, interrupting tasks. Focus trapped, `Esc` closes, focus returns to the trigger, background scroll locked, never nest modals.

**Toasts** - for confirmation of async results, auto-dismiss non-critical only, never for errors that need action, `aria-live="polite"`.

**Icons** - one set, consistent stroke width and size, always paired with text in navigation, `aria-hidden` when decorative.

## Motion

- Durations: 120-200ms for micro (hover, toggle), 200-320ms for panels/modals, > 400ms only for deliberate large transitions.
- Easing: `cubic-bezier(0.2, 0, 0, 1)` for enter, `cubic-bezier(0.4, 0, 1, 1)` for exit. Linear only for progress/spinners.
- Animate `transform` and `opacity`. Animating `width/height/top/left` causes jank.
- No animation on page load beyond a fast fade; no scroll-triggered reveal on every section (it delays reading and looks templated).
- Always honour:

```css
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: .01ms !important; animation-iteration-count: 1 !important; transition-duration: .01ms !important; scroll-behavior: auto !important; }
}
```

## States

Every data-bearing surface implements all five. Missing states are the most common gap between a demo and a product.

1. **Loading** - skeletons matching the final layout (not a centered spinner on a blank page); no layout shift when content arrives.
2. **Empty** - what goes here, why it is empty, and the button that fixes it. Never a shrug emoji.
3. **Error** - what failed, whether it is retryable, the retry action, and a support path. Never a raw stack trace or "Error: undefined".
4. **Partial/slow** - optimistic updates with rollback, stale-while-revalidate indicators, cancel for long operations.
5. **Dense/overflow** - long names, 10k rows, missing avatars, RTL text, 3-line titles. Test with realistic worst-case data, not "John Doe".

Also: offline behaviour, permission-denied views, and the first-run experience.

## Accessibility (WCAG 2.2 AA)

- Semantic HTML first: `button` for actions, `a` for navigation, real `form`, `h1-h6` in order, landmarks (`header/nav/main/aside/footer`).
- Every interactive element reachable and operable by keyboard; visible focus ring with >= 3:1 contrast (never `outline: none` without a replacement).
- Focus order follows visual order; focus is managed on route change, modal open/close, and after deletion.
- Images have meaningful `alt` (or `alt=""` when decorative); icon-only buttons have `aria-label`.
- Form fields have programmatically associated labels and `aria-describedby` for errors/help.
- Live regions for async status; do not announce every keystroke.
- Color contrast verified for text, icons, borders, focus, and disabled states.
- Works at 200% zoom and at 320px width without horizontal scroll.
- Respects `prefers-reduced-motion`, `prefers-color-scheme`, and forced-colors mode.
- Test: keyboard-only pass, `axe` scan, and one screen-reader pass on the primary flow.

## Dark mode

- Not an inversion. Elevate surfaces with lighter backgrounds, not bigger shadows (shadows barely read on dark).
- Desaturate accents slightly; pure saturated colors vibrate on dark backgrounds.
- Background `#0B0B0C`-`#141416`, surfaces `+2-4%` lightness per elevation level, borders at ~10-14% white.
- Text `rgba(255,255,255,.92)` for primary, `.64` secondary, `.44` disabled - avoid pure white.
- Images/illustrations may need a dark variant or a subtle `filter` adjustment.
- Verify contrast again in dark mode; it commonly fails where light mode passes.

## Performance as design

- Ship the font subset, `font-display: swap`, and preload the one face used above the fold.
- Images: correct format (AVIF/WebP), correct size, `loading="lazy"` below the fold, explicit dimensions.
- Budget: LCP < 2.5s, INP < 200ms, CLS < 0.1 on a mid-tier mobile connection.
- Avoid loading a 300KB animation library for a fade.
- Perceived speed: optimistic UI, instant navigation feedback, skeletons within 100ms.

## The judgment pass

After the mechanical scan is clean, look at the screen and answer:

1. If the logo were removed, would this look like a specific product or like a template?
2. What is the one thing the user should do here? Is it visually the most prominent thing?
3. Is there any element on screen that carries no information?
4. Would a designer be able to name the rule behind every size, color, and space used?
5. Does the copy make a specific, verifiable claim, or is it filler?
6. What happens with 0 items, 1 item, and 10,000 items?
7. Does it survive keyboard-only use and 200% zoom?

Any "no" is a finding. Fix and look again.
