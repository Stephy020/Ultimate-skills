#!/usr/bin/env python3
"""Flag the mechanical markers of AI-generated UI. Stdlib only.

Usage:
    python ui_slop_scan.py [path] [--json] [--quiet] [--copy-only] [--style-only]

Exit codes: 0 = clean, 1 = findings, 2 = usage error.

This catches what is greppable: gradient text, emoji in UI, filler copy, decorative
badges, template shadows. It cannot judge hierarchy, spacing rhythm, or whether the
page says anything. After this is clean, do the judgment pass in
`references/ui-craft.md`.
"""
from __future__ import annotations

import json
import os
import re
import sys

SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", "out", ".next", ".nuxt", ".svelte-kit",
    "vendor", "venv", ".venv", "__pycache__", "coverage", ".turbo", ".cache", "target",
    ".idea", ".vscode", "public/vendor", "storybook-static",
}
UI_EXT = {
    ".tsx", ".jsx", ".ts", ".js", ".vue", ".svelte", ".astro", ".html", ".htm",
    ".css", ".scss", ".sass", ".less", ".mdx", ".liquid", ".hbs", ".ejs", ".erb", ".php",
}
SKIP_NAME = re.compile(r"(?i)(\.min\.|\.test\.|\.spec\.|\.d\.ts$|tailwind\.config|\.stories\.)")
MAX_BYTES = 1_500_000

# (category, severity, pattern, fix)
RULES = [
    ("gradient-text", "HIGH",
     r"(?i)(bg-clip-text|-webkit-background-clip:\s*text)",
     "gradient text heading - use a solid ink color with size/weight for hierarchy"),
    ("gradient-text", "HIGH",
     r"(?i)text-transparent",
     "transparent text is almost always a gradient heading - use a solid color"),
    ("ai-palette", "HIGH",
     r"(?i)(from|via|to)-(purple|violet|fuchsia|indigo)-\d{3}",
     "purple/indigo gradient is the default AI palette - pick one considered accent color"),
    ("ai-palette", "MEDIUM",
     r"(?i)linear-gradient\([^)]*(#(a|b|c|8)[0-9a-f]{2}(f|e|d)[0-9a-f]{2}|purple|violet|magenta|#7c3aed|#8b5cf6|#a855f7|#6366f1|#ec4899)",
     "purple-to-pink CSS gradient - replace with a flat surface or a single accent"),
    ("gradient-decor", "MEDIUM",
     r"(?i)bg-gradient-to-(r|br|tr|b|l)\b",
     "decorative gradient - flat surfaces with real borders read as designed"),
    ("template-depth", "MEDIUM",
     r"(?i)\bshadow-2xl\b",
     "shadow-2xl is decoration, not hierarchy - use one or two elevation levels"),
    ("template-depth", "LOW",
     r"(?i)\brounded-(3xl|full)\b(?![^<>]*\b(avatar|badge|pill|switch|toggle|dot|spinner)\b)",
     "oversized radius on a container - keep radius consistent (6/8/12px)"),
    ("glassmorphism", "MEDIUM",
     r"(?i)(backdrop-blur-(xl|2xl|3xl)|backdrop-filter:\s*blur\((1[2-9]|[2-9]\d)px\))",
     "glassmorphism panel - use a solid surface with a 1px border"),
    ("animated-decor", "MEDIUM",
     r"(?i)(animate-(pulse|bounce)\s+[^\"']*\b(blob|orb|glow|gradient)|animate-gradient|animate-blob)",
     "decorative motion - animate state changes only"),
    ("filler-copy", "HIGH",
     r"(?i)\b(seamlessly|effortlessly|unlock the (power|potential)|take your \w+ to the next level|"
     r"revolutioniz\w+|supercharge|game[- ]chang\w+|cutting[- ]edge|next[- ]generation|"
     r"in today's fast[- ]paced|the possibilities are endless|elevate your|harness the power|"
     r"unleash|transform the way you|say goodbye to|and much more!|dive in|embark on)\b",
     "marketing filler - state what it does with a specific, verifiable claim"),
    ("filler-copy", "MEDIUM",
     r"(?i)>\s*(Get Started|Learn More|Click Here|Submit|Read More)\s*<",
     "generic button label - name the outcome ('Create invoice', 'Start free trial')"),
    ("filler-copy", "HIGH",
     r"(?i)\b(lorem ipsum|dolor sit amet|your name here|placeholder text|coming soon\.\.\.)\b",
     "placeholder copy shipped - write real copy or cut the section"),
    ("fake-proof", "HIGH",
     r"(?i)(trusted by (over )?\d[\d,.]*\+? (companies|teams|users|developers)|"
     r"join \d[\d,.]*\+? (happy )?(users|customers)|\d+\+? five[- ]star)",
     "unverifiable social proof - remove unless the number is real and sourced"),
    ("ai-badge", "HIGH",
     r"(?i)(AI[- ]Powered|Powered by AI|✨\s*AI|Blazing[- ]?Fast|Lightning[- ]?Fast|"
     r">\s*(New!|Hot!|Popular!|Best Seller!)\s*<)",
     "decorative badge with no information - badges should carry state only"),
    ("emoji-ui", "HIGH",
     "[\U0001F300-\U0001FAFF✨⚡✅❌\U0001F680\U0001F525\U0001F4A1\U0001F389⭐\U0001F44B\U0001F64C]",
     "emoji used as an icon/decoration - use a real icon set (Lucide, Phosphor, Radix)"),
    ("shouting", "LOW",
     r"(?i)<h[1-3][^>]*>[^<]{0,80}!\s*<",
     "exclamation mark in a heading - drop it"),
    ("centered-everything", "LOW",
     r"(?i)text-center[^\"']*\bmax-w-(3xl|4xl|5xl|6xl|7xl)\b",
     "long centered prose - left-align body text and cap the measure at ~65ch"),
    ("a11y", "HIGH",
     r"(?i)outline:\s*(none|0)\s*;(?![^}]*outline-offset)(?![^}]*box-shadow)",
     "focus outline removed without a replacement - keyboard users lose the focus ring"),
    ("a11y", "MEDIUM",
     r"(?i)<img(?![^>]*\balt=)[^>]*>",
     "img without alt - add meaningful alt text, or alt=\"\" if decorative"),
    ("a11y", "MEDIUM",
     r"(?i)<(div|span)[^>]*\bonClick=(?![^>]*(role=|tabIndex))",
     "click handler on a non-interactive element - use <button>, or add role + tabIndex + key handler"),
    ("a11y", "LOW",
     r"(?i)target=[\"']_blank[\"'](?![^>]*rel=)",
     "target=_blank without rel=\"noopener noreferrer\""),
    ("a11y", "MEDIUM",
     r"(?i)user-scalable\s*=\s*no|maximum-scale\s*=\s*1",
     "zoom disabled - breaks WCAG 1.4.4 (resize text)"),
]
COMPILED = [(c, s, re.compile(p), f) for c, s, p, f in RULES]
COPY_CATEGORIES = {"filler-copy", "fake-proof", "ai-badge", "shouting"}
STYLE_CATEGORIES = {"gradient-text", "ai-palette", "gradient-decor", "template-depth",
                    "glassmorphism", "animated-decor", "centered-everything", "emoji-ui"}

COMMENT_LINE = re.compile(r"^\s*(//|/\*|\*|<!--|#)")


def iter_files(root: str):
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if os.path.splitext(name)[1].lower() not in UI_EXT or SKIP_NAME.search(name):
                continue
            path = os.path.join(dirpath, name)
            try:
                if os.path.getsize(path) > MAX_BYTES:
                    continue
            except OSError:
                continue
            yield path


def scan_file(path: str, categories):
    out = []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            lines = fh.readlines()
    except OSError:
        return out
    for lineno, line in enumerate(lines, 1):
        if len(line) > 2000 or COMMENT_LINE.match(line):
            continue
        for category, severity, rx, fix in COMPILED:
            if categories and category not in categories:
                continue
            if rx.search(line):
                out.append({
                    "file": path, "line": lineno, "category": category,
                    "severity": severity, "fix": fix, "context": line.strip()[:110],
                })
    return out


def safe(text: str) -> str:
    enc = sys.stdout.encoding or "utf-8"
    return text.encode(enc, errors="replace").decode(enc, errors="replace")


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    flags = {a for a in argv[1:] if a.startswith("--")}
    unknown = flags - {"--json", "--quiet", "--copy-only", "--style-only"}
    if unknown:
        print(f"unknown flag(s): {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    root = args[0] if args else "."
    if not os.path.exists(root):
        print(f"no such path: {root}", file=sys.stderr)
        return 2

    categories = None
    if "--copy-only" in flags:
        categories = COPY_CATEGORIES
    elif "--style-only" in flags:
        categories = STYLE_CATEGORIES

    findings, scanned = [], 0
    for path in iter_files(root):
        scanned += 1
        findings.extend(scan_file(path, categories))

    if "--json" in flags:
        print(json.dumps({"scanned": scanned, "findings": findings}, indent=2))
        return 1 if findings else 0

    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    # group by category, worst-affected category first
    worst = {}
    for f in findings:
        rank = order.get(f["severity"], 3)
        worst[f["category"]] = min(worst.get(f["category"], 9), rank)
    findings.sort(key=lambda f: (worst[f["category"]], f["category"],
                                 order.get(f["severity"], 3), f["file"], f["line"]))

    if "--quiet" not in flags:
        current = None
        for f in findings:
            if f["category"] != current:
                current = f["category"]
                print(f"\n== {current} ==")
            print(safe(f"[{f['severity']}] {f['file']}:{f['line']}"))
            print(safe(f"          {f['context']}"))
            print(safe(f"      fix: {f['fix']}"))

    by_cat = {}
    for f in findings:
        by_cat[f["category"]] = by_cat.get(f["category"], 0) + 1

    if findings:
        summary = ", ".join(f"{k}:{v}" for k, v in sorted(by_cat.items(), key=lambda kv: -kv[1]))
        print(f"\n{len(findings)} finding(s) across {scanned} UI files - {summary}")
        print("Fix these, then do the judgment pass in references/ui-craft.md.")
        return 1
    print(f"clean: no mechanical AI-slop markers in {scanned} UI files. "
          f"Now do the judgment pass in references/ui-craft.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
