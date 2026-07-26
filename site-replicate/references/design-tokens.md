# Design tokens

Phase 2 turns raw measurements into a system. Phase 4 builds only from that system. If a value in a component is not a token, it is a bug.

## Reading the extraction

`ref-tokens.json` reports every value that appears on the page with a usage count. The counts are the important part - they separate the system from the noise.

- A value used 40+ times is a token.
- A value used 3-10 times is probably a token used in one component family.
- A value used once is either a one-off or, more often, a rounding artifact of the same token (`15.984px` and `16px` are the same 16px token; `0.9375rem` is too).

**Collapse before you codify.** Sort each dimension by count, take the top values, snap near-duplicates together, and check the survivors form a ladder. If they do not form a ladder, you are reading a site without a system - build the ladder yourself from the values that dominate.

## Color

This is where a replica is won or lost, and where generic AI output is most obvious. There are exactly two legitimate ways to arrive at the palette.

### Mode A - exact lift

Take the hex values from `ref-tokens.json` → `colors` and assign them to roles. Correct for `full-restore` and whenever the user says "the same colors".

The census gives you frequency, which maps to roles almost mechanically:

| Rank by painted area | Role |
|---|---|
| Largest background area | `--bg` (page surface) |
| Second background, slightly off the first | `--surface` (cards, panels) |
| Highest-contrast text color | `--text` |
| Text color at 60-75% of that contrast | `--text-muted` |
| Low-contrast color on borders only | `--border` |
| Saturated color on buttons and links, small area | `--accent` |
| The accent shifted darker/more saturated | `--accent-hover` |
| Text color sitting on the accent | `--on-accent` |

Most well-designed sites have 6-9 colors total. If the census shows 30, they are opacity variants of the same few - resolve them against their backgrounds and collapse.

### Mode B - structural match (different colors, same quality)

This is the answer to "colors that give a similar look but are not the same". What makes a palette look designed is not the hue. It is:

1. **Neutral count and temperature.** Two neutrals or five? Are they true gray, or warm (yellow-tinted) or cool (blue-tinted)? Tinted neutrals are the single biggest tell of a considered palette; pure `#808080` gray is the tell of a generic one.
2. **Where the contrast steps land.** The lightness gap between page background and card surface (often only 2-4%), between text and background (usually 85-95%), and between border and surface (5-12%).
3. **Accent chroma and area.** How saturated the accent is, and how little of it there is. Restrained palettes use one accent on under 5% of the painted area.
4. **Whether surfaces are tinted.** Good palettes tint the "white" toward the accent by a few percent instead of using `#ffffff`.

Reproduce those four properties, change the hue. Method:

```
1. Convert every reference color to OKLCH:  oklch(L C H)
2. Record L and C for each role. These stay.
3. Pick one new hue H_accent.
4. Rotate: every color keeps its L and C, and takes
      H_new = H_old + (H_accent - H_reference_accent)
5. Re-check contrast; OKLCH L is perceptual, so ratios move very little, but verify.
```

This preserves the structure exactly and changes the identity. It is why the result looks like the same designer made it, rather than like a different template.

CSS `oklch()` ships in every current browser, so the tokens can be written in it directly - and relative color syntax does the rotation in the file:

```css
:root {
  --accent: oklch(0.58 0.17 258);                      /* the one decision */
  --accent-hover: oklch(from var(--accent) calc(l - 0.06) c h);
  --accent-subtle: oklch(from var(--accent) 0.96 0.03 h);

  /* neutrals tinted 3% toward the accent hue, not pure gray */
  --bg:      oklch(0.99 0.004 258);
  --surface: oklch(0.97 0.006 258);
  --border:  oklch(0.91 0.008 258);
  --text:    oklch(0.24 0.015 258);
  --text-muted: oklch(0.52 0.012 258);
  --on-accent: oklch(0.99 0 0);
}
```

Alternative to a straight rotation, when the reference accent is unusable (trademark, or the user hates the color): keep L and C, choose a hue from the same *family behavior*. Analogous (±30°) reads as a sibling brand. Complementary (180°) keeps the energy but changes the mood. Anything more than one accent hue needs a stated reason.

### What never happens

- A purple-to-pink or indigo-to-fuchsia gradient, on text or anywhere else, unless the reference has one and you are lifting it.
- More than one accent hue without a stated reason.
- Pure `#000000` text or pure `#ffffff` page background, unless the reference measurably uses them.
- A color chosen because it "feels modern", "conveys trust", or matches a mood board that does not exist. Every color is lifted or derived by the rule above. Write the rule in the token file as a comment.
- Six-stop gradients, mesh gradients, or blurred color blobs as decoration.

### Contrast

Verify after any derivation. WCAG 2.2 AA: 4.5:1 body text, 3:1 large text (18.66px bold / 24px regular) and UI component boundaries. If the reference fails - and marketing sites often do on muted text and on placeholder text - fix it in the build and record the deviation. Do not inherit a bug for fidelity.

## Typography scale

From `ref-tokens.json` → `typography.sizes`, sorted by count. The body size is nearly always the highest-count value: 16px or 17-18px on modern marketing sites.

Reconstruct the ladder, then check the ratio between steps. Common: 1.2 (minor third), 1.25, 1.333 (perfect fourth), 1.5. Display sizes usually break the ratio and jump.

```css
:root {
  --text-xs:   0.75rem;   /* 12 - labels, legal */
  --text-sm:   0.875rem;  /* 14 - captions, meta */
  --text-base: 1rem;      /* 16 - body */
  --text-lg:   1.125rem;  /* 18 - lead paragraph */
  --text-xl:   1.375rem;  /* 22 - card titles */
  --text-2xl:  1.75rem;   /* 28 - section subheads */
  --text-3xl:  2.5rem;    /* 40 - section heads */
  --text-4xl:  clamp(2.75rem, 5vw, 4.5rem);  /* hero */

  --leading-tight: 1.05;  /* display */
  --leading-snug:  1.25;  /* headings */
  --leading-body:  1.6;   /* paragraphs */

  --tracking-display: -0.03em;  /* negative on large sizes, always */
  --tracking-tight:   -0.01em;
  --tracking-normal:  0;
  --tracking-wide:    0.08em;   /* small caps eyebrows only */
}
```

Two rules that hold on almost every well-set site and that generic output gets wrong:

- **Letter-spacing goes negative as size goes up.** Display type at 0 tracking looks loose and amateur. Check the reference's tracking at each size; it is in the extraction.
- **Line-height goes down as size goes up.** Body at 1.5-1.65, headings at 1.2-1.3, display at 1.0-1.1.

Record weights separately. Most sites use exactly two or three (e.g. 400/500/700). Using every weight the family ships is a tell.

## Spacing

Take `spacing.values` from the extraction and find the base unit - divide the common values by 4 and by 8 and see which produces integers. Then build the ladder and stop using anything off it.

```css
:root {
  --space-1: 0.25rem;  --space-2: 0.5rem;   --space-3: 0.75rem;
  --space-4: 1rem;     --space-5: 1.5rem;   --space-6: 2rem;
  --space-7: 3rem;     --space-8: 4rem;     --space-9: 6rem;
  --space-10: 8rem;

  --section-y: clamp(4rem, 9vw, 8rem);   /* vertical rhythm between sections */
  --container: 1200px;                    /* from the extraction's container widths */
  --container-narrow: 720px;              /* prose column */
  --gutter: clamp(1rem, 4vw, 2rem);
}
```

Section padding is the highest-signal spacing value on a marketing site. Get it from the extraction rather than guessing; it is usually between 80 and 160px at desktop and roughly half that at mobile.

## Borders, radii, shadows

These three read as "expensive" or "cheap" faster than color does, and they are the most commonly skipped part of a replica.

```css
:root {
  --border-width: 1px;
  --border: 1px solid var(--color-border);
  --border-strong: 1px solid var(--color-border-strong);

  --radius-sm: 6px;
  --radius:    10px;
  --radius-lg: 16px;
  --radius-full: 9999px;

  --shadow-sm: 0 1px 2px oklch(0 0 0 / 0.05);
  --shadow:    0 1px 3px oklch(0 0 0 / 0.08), 0 1px 2px oklch(0 0 0 / 0.04);
  --shadow-lg: 0 12px 32px -8px oklch(0 0 0 / 0.12);
}
```

What to check in the extraction, because these are the details that give a replica away:

- **Does the reference use borders or shadows for card separation?** Many current sites use a 1px border and no shadow at all. Adding `shadow-2xl` to a site that uses hairlines destroys the match instantly.
- **Radius consistency.** Most sites use one or two radii. A site with `rounded-3xl` cards, `rounded-full` buttons, and `rounded-lg` inputs is not following a system.
- **Nested radius.** When a rounded element sits inside another, the inner radius should be `outer - padding`, not the same value. Concentric radii are a strong quality signal.
- **Shadow color.** Good shadows are tinted toward the surface hue and very low opacity, not black at 25%.
- **Border color vs. surface.** Usually only 5-12% lightness apart. A `#e5e7eb` border on `#ffffff` is the default-Tailwind look; check what the reference actually uses.

## Motion tokens

```css
:root {
  --dur-fast:   140ms;   /* hover, focus, small state changes */
  --dur:        240ms;   /* most transitions */
  --dur-slow:   420ms;   /* entrances, larger movement */
  --dur-marquee: 40s;    /* continuous strips */

  --ease-out:  cubic-bezier(0.16, 1, 0.3, 1);      /* entrances - decelerate hard */
  --ease-in-out: cubic-bezier(0.65, 0, 0.35, 1);   /* moves between two states */
  --ease-spring: cubic-bezier(0.34, 1.56, 0.64, 1); /* slight overshoot, use sparingly */
}
```

Take the real values from `ref-tokens.json` → `motion`. Sites with good motion use two or three durations and one or two easing curves throughout. `ease` (the CSS default) and `linear` on anything except a marquee are both tells.

## The token file

`assets/tokens.css` is the scaffold. Fill it from the report, and leave the derivation rule as a comment at the top so the next person knows why each value is what it is:

```css
/* Palette: structural match of <reference>.
   L and C lifted from the reference; hue rotated +142deg from 258 -> 40.
   Neutrals tinted 0.006 chroma toward the accent hue.
   Contrast verified: text/bg 14.2:1, muted/bg 5.1:1, accent/bg 4.8:1. */
```

Then: no raw hex, no raw px, no ad-hoc durations anywhere else in the codebase. Phase 5's audit compares the built page's computed values against the reference's, so anything invented shows up as drift.
