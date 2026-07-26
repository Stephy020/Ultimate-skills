#!/usr/bin/env python3
"""Diff a build's measured design system against the reference's.

Both inputs are produced by extract_tokens.js:

    browse goto <reference-url>   && browse eval extract_tokens.js > ref-tokens.json
    browse goto http://localhost:3000 && browse eval extract_tokens.js > build-tokens.json
    python fidelity_audit.py ref-tokens.json build-tokens.json

Usage:
    python fidelity_audit.py REFERENCE.json BUILD.json [options]

    --palette-mode exact|structural   how to compare color (default: exact)
                                      structural = hue may differ, but lightness
                                      and chroma structure must match
    --ignore CATEGORY                 suppress one category (repeatable)
    --json                            machine-readable output
    --quiet                           summary line only

Categories: fonts type-scale weights tracking line-height palette radii borders
            shadows spacing motion breakpoints containers media

Exit codes: 0 = no drift, 1 = drift found, 2 = usage error.

Drift is not automatically a bug. A recorded font substitution, a deliberate
contrast fix, or a content difference are all legitimate - write the reason in
the report, then --ignore that category. Do not use --ignore to get a green run.
"""
from __future__ import annotations

import json
import math
import re
import sys

CATEGORIES = [
    "fonts", "type-scale", "weights", "tracking", "line-height", "palette",
    "radii", "borders", "shadows", "spacing", "motion", "breakpoints",
    "containers", "media",
]

# ---------------------------------------------------------------- color ----

HEX_RE = re.compile(r"^#([0-9a-fA-F]{6})([0-9a-fA-F]{2})?$")


def hex_to_rgb(value):
    m = HEX_RE.match((value or "").strip())
    if not m:
        return None
    n = int(m.group(1), 16)
    return ((n >> 16) & 255, (n >> 8) & 255, n & 255)


def _linear(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


OKLCH_RE = re.compile(
    r"^oklch\(\s*([\d.]+%?)\s+([\d.]+%?)\s+([-\d.]+)(?:deg)?\s*(?:/\s*[\d.%]+\s*)?\)$", re.I)
OKLAB_RE = re.compile(
    r"^oklab\(\s*([\d.]+%?)\s+(-?[\d.]+)\s+(-?[\d.]+)\s*(?:/\s*[\d.%]+\s*)?\)$", re.I)
RGB_RE = re.compile(
    r"^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)\s*(?:[,/]\s*[\d.%]+\s*)?\)$", re.I)


def _pct(token, scale=1.0):
    token = token.strip()
    if token.endswith("%"):
        return float(token[:-1]) / 100.0 * scale
    return float(token)


def to_oklch(value):
    """Any CSS color the extractor emits -> (L, C, H).

    L in 0..1, C in 0..~0.4, H in degrees. Accepts hex, rgb()/rgba(), oklch()
    and oklab() - modern sites (and this skill's own tokens.css) declare colors
    in oklch, and a hex-only parser would silently skip their whole palette.
    """
    if not value:
        return None
    raw = str(value).strip()

    m = OKLCH_RE.match(raw)
    if m:
        L = _pct(m.group(1))
        C = _pct(m.group(2), 0.4)
        H = float(m.group(3)) % 360.0
        return (round(L, 4), round(C, 4), round(H, 1))

    m = OKLAB_RE.match(raw)
    if m:
        L = _pct(m.group(1))
        a, bb = float(m.group(2)), float(m.group(3))
        return (round(L, 4), round(math.hypot(a, bb), 4),
                round(math.degrees(math.atan2(bb, a)) % 360.0, 1))

    rgb = hex_to_rgb(raw)
    if rgb is None:
        m = RGB_RE.match(raw)
        if not m:
            return None
        rgb = tuple(int(round(float(m.group(i)))) for i in (1, 2, 3))

    r, g, b = (_linear(x) for x in rgb)

    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b

    l_, m_, s_ = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))

    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_

    C = math.hypot(a, bb)
    H = math.degrees(math.atan2(bb, a)) % 360.0
    return (round(L, 4), round(C, 4), round(H, 1))


def fmt_oklch(lch):
    return "oklch(%.3f %.3f %.1f)" % lch


# ---------------------------------------------------------------- utils ----

def get(d, path, default=None):
    cur = d
    for key in path.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur if cur is not None else default


def values_of(entries, limit=None):
    """[{value, count}, ...] -> [value, ...]"""
    if not isinstance(entries, list):
        return []
    out = []
    for e in entries:
        if isinstance(e, dict) and "value" in e:
            out.append(str(e["value"]))
        elif isinstance(e, (str, int, float)):
            out.append(str(e))
    return out[:limit] if limit else out


def nums(seq):
    out = []
    for v in seq or []:
        try:
            out.append(float(v))
        except (TypeError, ValueError):
            m = re.match(r"^-?[\d.]+", str(v))
            if m:
                try:
                    out.append(float(m.group(0)))
                except ValueError:
                    pass
    return sorted(set(out))


def ms(value):
    s = str(value).strip()
    if s.endswith("ms"):
        try:
            return float(s[:-2])
        except ValueError:
            return None
    if s.endswith("s"):
        try:
            return float(s[:-1]) * 1000
        except ValueError:
            return None
    try:
        return float(s)
    except ValueError:
        return None


def near(value, pool, tol):
    return any(abs(value - p) <= tol for p in pool)


def family_key(stack):
    """First family in a CSS font stack, lowercased, quotes stripped."""
    first = str(stack).split(",")[0].strip().strip("\"'").lower()
    return re.sub(r"\s+", " ", first)


def norm_easing(value):
    v = re.sub(r"\s+", "", str(value).lower())
    aliases = {
        "cubic-bezier(0.25,0.1,0.25,1)": "ease",
        "cubic-bezier(0,0,1,1)": "linear",
        "cubic-bezier(0.42,0,1,1)": "ease-in",
        "cubic-bezier(0,0,0.58,1)": "ease-out",
        "cubic-bezier(0.42,0,0.58,1)": "ease-in-out",
    }
    return aliases.get(v, v)


# --------------------------------------------------------------- checks ----

class Audit:
    def __init__(self, ref, build, palette_mode):
        self.ref = ref
        self.build = build
        self.palette_mode = palette_mode
        self.findings = []

    def add(self, category, severity, message, detail=""):
        self.findings.append({
            "category": category,
            "severity": severity,
            "message": message,
            "detail": detail,
        })

    # -- fonts -------------------------------------------------------------
    def fonts(self):
        rf = [family_key(v) for v in get(self.ref, "summary.fontFamilies", [])]
        bf = [family_key(v) for v in get(self.build, "summary.fontFamilies", [])]
        rset, bset = set(rf), set(bf)

        for fam in sorted(rset - bset):
            self.add("fonts", "HIGH", "reference family not present in build: %s" % fam,
                     "build uses: %s" % (", ".join(sorted(bset)) or "(none)"))
        for fam in sorted(bset - rset):
            self.add("fonts", "MEDIUM", "build family not in reference: %s" % fam,
                     "record it as a deliberate substitution, or fix the load")

        rfaces = get(self.ref, "fonts.faces", [])
        bfaces = get(self.build, "fonts.faces", [])
        if rfaces and not bfaces:
            self.add("fonts", "HIGH", "reference self-hosts %d @font-face(s); build declares none" % len(rfaces),
                     "the build is probably rendering a system fallback")

        for face in bfaces:
            if not face.get("display"):
                self.add("fonts", "LOW", "@font-face without font-display: %s" % face.get("family"),
                         "add font-display: swap")
        if bfaces and not any(f.get("sizeAdjust") or f.get("ascentOverride") for f in bfaces):
            self.add("fonts", "LOW", "no metric-matched fallback declared",
                     "size-adjust / ascent-override prevent the swap reflow")

    # -- type --------------------------------------------------------------
    def type_scale(self):
        r = nums(get(self.ref, "summary.typeScale", []))
        b = nums(get(self.build, "summary.typeScale", []))
        if not r or not b:
            return
        # only care about sizes that carry the page: ignore the long tail
        for size in [s for s in r if s >= 12]:
            if not near(size, b, 1.5):
                self.add("type-scale", "MEDIUM", "reference size %gpx has no match in the build" % size,
                         "build scale: %s" % ", ".join("%g" % x for x in b))
        for size in [s for s in b if s >= 12]:
            if not near(size, r, 1.5):
                self.add("type-scale", "LOW", "build size %gpx is not in the reference scale" % size,
                         "snap it to the nearest token")

    def weights(self):
        r = set(nums(get(self.ref, "summary.fontWeights", [])))
        b = set(nums(get(self.build, "summary.fontWeights", [])))
        for w in sorted(r - b):
            self.add("weights", "MEDIUM", "reference uses weight %g, build does not" % w)
        for w in sorted(b - r):
            self.add("weights", "LOW", "build uses weight %g, reference does not" % w,
                     "extra weights are a tell; most sites use two or three")

    def tracking(self):
        r = values_of(get(self.ref, "typography.letterSpacings", []))
        b = values_of(get(self.build, "typography.letterSpacings", []))
        r_neg = [v for v in r if str(v).startswith("-")]
        b_neg = [v for v in b if str(v).startswith("-")]
        if r_neg and not b_neg:
            self.add("tracking", "HIGH", "reference uses negative letter-spacing, build uses none",
                     "reference values: %s" % ", ".join(r_neg[:5]))

        big = [s for s in nums(get(self.build, "summary.typeScale", [])) if s >= 32]
        if big and not b_neg:
            self.add("tracking", "MEDIUM",
                     "display sizes present (%s) with no negative tracking anywhere"
                     % ", ".join("%gpx" % s for s in big[:4]),
                     "large type at 0 tracking reads loose")

    def line_height(self):
        # Ratios, not computed px - 24px line-height means nothing without the
        # font-size it belongs to.
        r = nums(values_of(get(self.ref, "typography.lineHeightRatios", []), 10))
        b = nums(values_of(get(self.build, "typography.lineHeightRatios", []), 10))
        if not r or not b:
            return

        # body leading is the densest signal: the tightest ratio at/above 1.3
        def body_leading(scale):
            candidates = [x for x in scale if x >= 1.3]
            return min(candidates) if candidates else max(scale)

        rb, bb = body_leading(r), body_leading(b)
        if abs(rb - bb) > 0.12:
            self.add("line-height", "MEDIUM",
                     "body leading differs: reference %.2f, build %.2f" % (rb, bb),
                     "leading changes perceived density more than font-size does")

        # display leading: headings should tighten as they grow
        r_tight, b_tight = min(r), min(b)
        if r_tight < 1.2 and b_tight > r_tight + 0.15:
            self.add("line-height", "MEDIUM",
                     "reference tightens display leading to %.2f; build stops at %.2f"
                     % (r_tight, b_tight),
                     "large type at body leading reads loose")

    # -- color -------------------------------------------------------------
    def palette(self):
        # Compare in OKLCH so a hex reference and an oklch() build compare
        # correctly, and so "the same color written two ways" is one color.
        rp = [(c, to_oklch(c)) for c in get(self.ref, "summary.palette", [])]
        bp = [(c, to_oklch(c)) for c in get(self.build, "summary.palette", [])]
        rp = [x for x in rp if x[1]]
        bp = [x for x in bp if x[1]]

        if not rp or not bp:
            self.add("palette", "LOW", "palette not comparable",
                     "no parseable colors in %s" % ("the reference" if not rp else "the build"))
            return

        r_lch = [x[1] for x in rp]
        b_lch = [x[1] for x in bp]

        if self.palette_mode == "structural":
            # hue is allowed to differ; lightness/chroma structure is not
            r_l = sorted(round(x[0], 2) for x in r_lch)
            b_l = sorted(round(x[0], 2) for x in b_lch)
            for lightness in r_l:
                if not near(lightness, b_l, 0.06):
                    self.add("palette", "MEDIUM",
                             "reference has a color at lightness %.2f with no build counterpart" % lightness,
                             "structural match requires the same lightness steps")
            r_c = sorted(round(x[1], 3) for x in r_lch)
            b_c = sorted(round(x[1], 3) for x in b_lch)
            if r_c and b_c and abs(max(r_c) - max(b_c)) > 0.06:
                self.add("palette", "MEDIUM",
                         "accent chroma differs: reference peaks at %.3f, build at %.3f" % (max(r_c), max(b_c)),
                         "a much more saturated accent changes the whole feel")
            r_hues = sorted(set(round(x[2] / 30) for x in r_lch if x[1] > 0.04))
            b_hues = sorted(set(round(x[2] / 30) for x in b_lch if x[1] > 0.04))
            if len(b_hues) > len(r_hues) + 1:
                self.add("palette", "HIGH",
                         "build uses %d chromatic hue families, reference uses %d"
                         % (len(b_hues), len(r_hues)),
                         "more accent hues than the reference is how a replica turns generic")
        else:
            # perceptual distance; hue weighted down for near-neutrals, where a
            # hue reading off a chroma of 0.005 is meaningless noise
            def dist(a, b):
                hue_weight = min(a[1], b[1]) * 2.0
                dh = abs(a[2] - b[2])
                dh = min(dh, 360 - dh)
                return abs(a[0] - b[0]) + abs(a[1] - b[1]) * 2 + (dh / 180.0) * hue_weight

            for raw, lch in rp:
                if b_lch and min(dist(lch, x) for x in b_lch) < 0.03:
                    continue
                nearest = min(b_lch, key=lambda x: dist(lch, x)) if b_lch else None
                self.add("palette", "MEDIUM", "reference color %s not in the build" % raw,
                         "nearest build color: %s" % (fmt_oklch(nearest) if nearest else "(none)"))
            for raw, lch in bp:
                if r_lch and min(dist(lch, x) for x in r_lch) < 0.03:
                    continue  # close enough to be an opacity or anti-aliasing variant
                self.add("palette", "MEDIUM", "build color %s is not in the reference" % raw,
                         "every color is lifted or derived by a stated rule - this is neither")

        # gradients: flag decorative ones the reference does not have
        rg = len(get(self.ref, "colors.gradients", []))
        bg = len(get(self.build, "colors.gradients", []))
        if bg > rg + 1:
            self.add("palette", "HIGH", "build declares %d gradients, reference has %d" % (bg, rg),
                     "decorative gradients are the most recognizable generic-AI tell")

        # contrast: the build must pass regardless of what the reference does
        for pair in get(self.build, "summary.contrastCheck", []):
            if pair.get("ratio") is None:
                continue
            if pair.get("overGradient"):
                # The ratio here is against the surface *under* the gradient, so
                # it is the no-image fallback, not what a user sees.
                if pair["ratio"] < 4.5:
                    self.add("palette", "MEDIUM",
                             "%s sits on a gradient with no background-color fallback"
                             % pair.get("fg"),
                             "if the gradient does not paint, the text is invisible "
                             "(%.2f:1 against %s) - set a solid background-color too"
                             % (pair["ratio"], pair.get("bg")))
                continue
            if pair["ratio"] < 4.5:
                self.add("palette", "HIGH",
                         "contrast %.2f:1 fails WCAG AA (%s on %s)"
                         % (pair["ratio"], pair.get("fg"), pair.get("bg")),
                         "fix in the build even if the reference fails too; record the deviation")

    # -- geometry ----------------------------------------------------------
    def radii(self):
        r = nums(get(self.ref, "summary.radii", []))
        b = nums(get(self.build, "summary.radii", []))
        r_real = [x for x in r if x > 0]
        b_real = [x for x in b if x > 0]
        for value in r_real:
            if not near(value, b_real, 2):
                self.add("radii", "MEDIUM", "reference radius %gpx has no build match" % value,
                         "build radii: %s" % (", ".join("%g" % x for x in b_real) or "(none)"))
        for value in b_real:
            if not near(value, r_real, 2) and value < 1000:
                self.add("radii", "MEDIUM", "build radius %gpx is not in the reference" % value)
        if len([x for x in b_real if x < 1000]) > max(3, len([x for x in r_real if x < 1000])):
            self.add("radii", "LOW", "build uses more distinct radii than the reference",
                     "most sites run one or two; collapse to the ladder")

    def borders(self):
        r = nums(get(self.ref, "summary.borderWidths", []))
        b = nums(get(self.build, "summary.borderWidths", []))
        for w in r:
            if not near(w, b, 0.6):
                self.add("borders", "MEDIUM", "reference border width %gpx missing from build" % w)
        for w in b:
            if not near(w, r, 0.6):
                self.add("borders", "LOW", "build border width %gpx not in reference" % w)

        rb = [(v, to_oklch(v)) for v in values_of(get(self.ref, "colors.borders", []), 6)]
        bb = [(v, to_oklch(v)) for v in values_of(get(self.build, "colors.borders", []), 6)]
        rb = [x for x in rb if x[1]]
        bb = [x for x in bb if x[1]]
        if self.palette_mode == "exact" and rb and bb:
            matched = any(
                abs(a[1][0] - b[1][0]) < 0.03 and abs(a[1][1] - b[1][1]) < 0.03
                for a in rb for b in bb
            )
            if not matched:
                self.add("borders", "MEDIUM", "no border color in common",
                         "reference: %s | build: %s"
                         % (", ".join(x[0] for x in rb[:3]), ", ".join(x[0] for x in bb[:3])))

    def shadows(self):
        r = values_of(get(self.ref, "effects.shadows", []), 6)
        b = values_of(get(self.build, "effects.shadows", []), 6)
        if not r and b:
            self.add("shadows", "HIGH", "reference uses no box-shadow; build declares %d" % len(b),
                     "the reference separates with borders - adding shadows breaks the match")
        if r and not b:
            self.add("shadows", "MEDIUM", "reference uses box-shadow; build declares none",
                     "reference: %s" % (r[0][:90] if r else ""))

        # blur radius as a proxy for "how heavy" the shadows are
        def blurs(vals):
            out = []
            for v in vals:
                found = re.findall(r"(-?[\d.]+)px", v)
                if len(found) >= 3:
                    try:
                        out.append(abs(float(found[2])))
                    except ValueError:
                        pass
            return out

        rb, bb = blurs(r), blurs(b)
        if rb and bb and max(bb) > max(rb) * 2.5:
            self.add("shadows", "MEDIUM",
                     "build shadows are much heavier (max blur %gpx vs %gpx)" % (max(bb), max(rb)),
                     "oversized soft shadows read as template output")

    def spacing(self):
        r = nums(get(self.ref, "summary.spacingScale", []))
        b = nums(get(self.build, "summary.spacingScale", []))
        if not r or not b:
            return

        def base_of(scale):
            for unit in (8, 4):
                on = [v for v in scale if v % unit == 0]
                if len(on) >= max(3, len(scale) * 0.6):
                    return unit
            return None

        rbase, bbase = base_of(r), base_of(b)
        if rbase and bbase and rbase != bbase:
            self.add("spacing", "MEDIUM", "spacing base differs: reference %dpx, build %dpx" % (rbase, bbase))
        if rbase and not bbase:
            self.add("spacing", "MEDIUM", "reference runs a %dpx spacing scale; build values are ad-hoc" % rbase,
                     "build values: %s" % ", ".join("%g" % x for x in b[:12]))

        big_r = [x for x in r if x >= 48]
        big_b = [x for x in b if x >= 48]
        if big_r and big_b:
            if abs(max(big_r) - max(big_b)) > max(24, max(big_r) * 0.35):
                self.add("spacing", "MEDIUM",
                         "section rhythm differs: reference tops out at %gpx, build at %gpx"
                         % (max(big_r), max(big_b)),
                         "vertical rhythm is the most visible spacing signal")

    # -- motion ------------------------------------------------------------
    def motion(self):
        r = [x for x in (ms(v) for v in get(self.ref, "summary.durationsMs", [])) if x]
        b = [x for x in (ms(v) for v in get(self.build, "summary.durationsMs", [])) if x]

        if r and not b:
            self.add("motion", "HIGH", "reference animates; build declares no transitions or animations",
                     "reference durations: %s" % ", ".join("%gms" % x for x in r[:8]))
            return
        if not r:
            return

        for d in [x for x in r if x <= 5000]:
            if not near(d, b, max(50, d * 0.25)):
                self.add("motion", "MEDIUM", "reference duration %gms has no build counterpart" % d,
                         "build: %s" % ", ".join("%gms" % x for x in b[:10]))
        for d in [x for x in b if x <= 5000]:
            if not near(d, r, max(50, d * 0.25)):
                self.add("motion", "LOW", "build duration %gms is not in the reference" % d)

        r_long = [x for x in r if x > 5000]
        b_long = [x for x in b if x > 5000]
        if r_long and not b_long:
            self.add("motion", "HIGH", "reference has continuous motion (%gs cycle); build has none"
                     % (max(r_long) / 1000),
                     "usually a marquee or logo strip - check the catalogue")
        elif r_long and b_long and abs(max(r_long) - max(b_long)) > max(r_long) * 0.25:
            self.add("motion", "MEDIUM", "marquee speed differs: reference %gs, build %gs"
                     % (max(r_long) / 1000, max(b_long) / 1000))

        re_ = set(norm_easing(v) for v in get(self.ref, "summary.easings", []))
        be_ = set(norm_easing(v) for v in get(self.build, "summary.easings", []))
        for e in sorted(re_ - be_):
            self.add("motion", "MEDIUM", "reference easing not used in build: %s" % e)
        if "ease" in be_ and "ease" not in re_:
            self.add("motion", "MEDIUM", "build uses the CSS default `ease`; the reference does not",
                     "default easing is a tell - use the reference's curve")
        for e in sorted(be_ - re_):
            if e in ("linear",) and not b_long:
                self.add("motion", "LOW", "build uses `linear` outside a continuous animation",
                         "linear on a fade or a move looks mechanical")

        rk = set(get(self.ref, "summary.keyframeNames", []))
        bk = set(get(self.build, "summary.keyframeNames", []))
        if len(rk) > len(bk) + 2:
            self.add("motion", "MEDIUM",
                     "reference declares %d keyframe animations, build declares %d" % (len(rk), len(bk)),
                     "reference names: %s" % ", ".join(sorted(rk)[:10]))

    # -- layout ------------------------------------------------------------
    def breakpoints(self):
        r = nums(get(self.ref, "summary.breakpoints", []))
        b = nums(get(self.build, "summary.breakpoints", []))
        if not r:
            return
        if not b:
            self.add("breakpoints", "HIGH", "no media-query breakpoints found in the build",
                     "reference: %s" % ", ".join("%g" % x for x in r))
            return
        for bp in r:
            if not near(bp, b, 32):
                self.add("breakpoints", "MEDIUM", "reference breakpoint %gpx missing from build" % bp,
                         "build: %s" % ", ".join("%g" % x for x in b))

    def containers(self):
        r = nums(values_of(get(self.ref, "layout.containers", []), 3))
        b = nums(values_of(get(self.build, "layout.containers", []), 3))
        if r and b and not near(max(r), b, 64):
            self.add("containers", "MEDIUM", "container width differs: reference %gpx, build %gpx"
                     % (max(r), max(b)),
                     "content will not start and end at the same x-position")
        if r and not b:
            self.add("containers", "MEDIUM", "reference constrains content to %gpx; build has no max-width"
                     % max(r))

    # -- media -------------------------------------------------------------
    def media(self):
        b_imgs = get(self.build, "media.images", [])
        no_dims = get(self.build, "media.imagesWithoutDimensions", 0)
        no_alt = get(self.build, "media.imagesWithoutAlt", 0)

        if no_dims:
            self.add("media", "HIGH", "%d build image(s) have no width/height and no aspect-ratio" % no_dims,
                     "this is layout shift; set both attributes or an aspect-ratio box")
        if no_alt:
            self.add("media", "HIGH", "%d build image(s) have no alt attribute" % no_alt,
                     'decorative images need alt="" - present and empty')

        lazy_first = [im for im in b_imgs[:2] if im.get("loading") == "lazy"]
        if lazy_first:
            self.add("media", "MEDIUM", "the first image is lazy-loaded",
                     'the LCP image must not be lazy; give it fetchpriority="high"')
        if b_imgs and not any(im.get("fetchpriority") == "high" for im in b_imgs):
            self.add("media", "LOW", "no image marked fetchpriority=\"high\"",
                     "the hero image should be prioritized")
        below = b_imgs[3:]
        if below and not any(im.get("loading") == "lazy" for im in below):
            self.add("media", "LOW", "no below-the-fold image is lazy-loaded")
        if b_imgs and not any(im.get("srcsetCount") or im.get("insidePicture") for im in b_imgs):
            self.add("media", "MEDIUM", "no responsive image sources (srcset or <picture>) in the build",
                     "one fixed size is served to every viewport")

        # framing recipes the reference uses and the build does not
        def fits(items):
            return set(
                (im.get("framing") or {}).get("objectFit")
                for im in items if (im.get("framing") or {}).get("objectFit")
            )

        r_fits = fits(get(self.ref, "media.images", []))
        b_fits = fits(b_imgs)
        for f in sorted(r_fits - b_fits):
            if f != "fill":
                self.add("media", "LOW", "reference uses object-fit: %s; build does not" % f)

        # video policy
        for v in get(self.build, "media.videos", []):
            if v.get("autoplay"):
                if not v.get("muted"):
                    self.add("media", "HIGH", "autoplay video without muted",
                             "browsers will block it; iOS needs muted + playsinline")
                if not v.get("playsinline"):
                    self.add("media", "HIGH", "autoplay video without playsinline",
                             "iOS opens it fullscreen instead of playing inline")
                if not v.get("poster"):
                    self.add("media", "MEDIUM", "autoplay video without a poster",
                             "poster is the reduced-motion and failed-load fallback")
            if v.get("controls") and not v.get("hasCaptions"):
                self.add("media", "MEDIUM", "video with controls has no captions track")

        for f in get(self.build, "media.iframes", []):
            if f.get("kind") in ("youtube", "vimeo", "wistia") and f.get("loading") != "lazy":
                self.add("media", "MEDIUM", "%s iframe is not lazy-loaded" % f["kind"],
                         "use a click-to-load facade; a raw embed costs 500KB-1MB")

    def run(self):
        self.fonts()
        self.type_scale()
        self.weights()
        self.tracking()
        self.line_height()
        self.palette()
        self.radii()
        self.borders()
        self.shadows()
        self.spacing()
        self.motion()
        self.breakpoints()
        self.containers()
        self.media()
        return self.findings


# ----------------------------------------------------------------- main ----

def load(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read().strip()
    # browse may wrap the result in quotes or emit it as a JSON string
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise SystemExit("not valid JSON: %s" % path)
    if isinstance(data, str):
        data = json.loads(data)
    if not isinstance(data, dict) or "summary" not in data:
        raise SystemExit("%s is not an extract_tokens.js report (no `summary` key)" % path)
    return data


VALUE_OPTS = {"--palette-mode", "--ignore"}
BOOL_OPTS = {"--json", "--quiet"}


def parse_args(argv):
    """Positional args, plus options in both `--opt value` and `--opt=value` form."""
    args, flags = [], {"--ignore": []}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            name, _, inline = a.partition("=")
            if name in VALUE_OPTS:
                if inline:
                    value = inline
                elif i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                    i += 1
                    value = argv[i]         # consume it, so it is not a positional
                else:
                    raise SystemExit("%s needs a value" % name)
                if name == "--ignore":
                    flags["--ignore"].append(value)
                else:
                    flags[name] = value
            elif name in BOOL_OPTS:
                flags[name] = True
            else:
                raise SystemExit("unknown option: %s" % name)
        else:
            args.append(a)
        i += 1
    return args, flags


def main(argv):
    args, flags = parse_args(argv[1:])

    if len(args) != 2:
        print(__doc__)
        return 2

    palette_mode = flags.get("--palette-mode", "exact")
    if palette_mode not in ("exact", "structural"):
        print("--palette-mode must be `exact` or `structural`")
        return 2

    ignored = set(flags["--ignore"])
    unknown = ignored - set(CATEGORIES)
    if unknown:
        print("unknown category: %s\nvalid: %s" % (", ".join(sorted(unknown)), " ".join(CATEGORIES)))
        return 2

    ref = load(args[0])
    build = load(args[1])

    findings = [f for f in Audit(ref, build, palette_mode).run() if f["category"] not in ignored]

    if flags.get("--json"):
        print(json.dumps({
            "reference": ref.get("url"),
            "build": build.get("url"),
            "paletteMode": palette_mode,
            "ignored": sorted(ignored),
            "findings": findings,
        }, indent=2))
        return 1 if findings else 0

    rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    worst = {}
    for f in findings:
        worst[f["category"]] = min(worst.get(f["category"], 9), rank.get(f["severity"], 3))
    findings.sort(key=lambda f: (worst[f["category"]], f["category"], rank.get(f["severity"], 3), f["message"]))

    if not flags.get("--quiet"):
        current = None
        for f in findings:
            if f["category"] != current:
                current = f["category"]
                print("\n== %s ==" % current)
            print("  [%s] %s" % (f["severity"], f["message"]))
            if f["detail"]:
                print("         %s" % f["detail"])

    print("")
    print("reference : %s" % (ref.get("url") or args[0]))
    print("build     : %s" % (build.get("url") or args[1]))
    print("palette   : %s match" % palette_mode)
    if ignored:
        print("ignored   : %s" % ", ".join(sorted(ignored)))

    if findings:
        counts = {}
        for f in findings:
            counts[f["severity"]] = counts.get(f["severity"], 0) + 1
        print("\n%d drift finding(s): %s" % (
            len(findings),
            ", ".join("%d %s" % (counts[k], k) for k in ("HIGH", "MEDIUM", "LOW") if k in counts),
        ))
        print("Fix, or record the reason and re-run with --ignore <category>.")
        return 1

    print("\nclean: no drift between reference and build")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
