#!/usr/bin/env python3
"""Scan a directory for committed secrets. Stdlib only, no install required.

Usage:
    python secret_scan.py [path] [--all] [--json] [--quiet]

    path     directory or file to scan (default: .)
    --all    do not skip low-confidence generic matches
    --json   machine-readable output
    --quiet  only print the summary line

Exit codes: 0 = clean, 1 = findings, 2 = usage error.

This catches the mechanical cases. It is not a substitute for gitleaks/trufflehog
in CI, and it does not scan git history - run
`gitleaks detect --log-opts="--all"` before making a repository public.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys

SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", "out", ".next", ".nuxt", ".svelte-kit",
    "vendor", "venv", ".venv", "env", "__pycache__", ".mypy_cache", ".pytest_cache",
    ".ruff_cache", "coverage", ".coverage", ".turbo", ".cache", "target", "bin", "obj",
    ".terraform", ".gradle", ".idea", ".vscode", "Pods", ".angular", ".parcel-cache",
}
SKIP_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".ico", ".svg", ".bmp", ".pdf",
    ".zip", ".gz", ".tar", ".bz2", ".7z", ".rar", ".mp4", ".mp3", ".wav", ".mov",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".so", ".dll", ".dylib", ".exe", ".class",
    ".jar", ".wasm", ".pyc", ".min.js", ".map", ".lock",
}
SKIP_FILES = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "Cargo.lock", "composer.lock"}
MAX_BYTES = 2_000_000
MAX_LINE = 1000

# (name, severity, compiled pattern)
PATTERNS = [
    ("AWS access key id",        "CRITICAL", r"\b(?:AKIA|ASIA|ABIA|ACCA)[0-9A-Z]{16}\b"),
    ("AWS secret access key",    "CRITICAL", r"(?i)aws.{0,20}(?:secret|private).{0,20}['\"]([A-Za-z0-9/+=]{40})['\"]"),
    ("GitHub token",             "CRITICAL", r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{22,255}\b"),
    ("GitLab token",             "CRITICAL", r"\bglpat-[A-Za-z0-9_\-]{20,}\b"),
    ("Slack token",              "CRITICAL", r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    ("Slack webhook",            "HIGH",     r"https://hooks\.slack\.com/services/T[A-Za-z0-9_/]{20,}"),
    ("Stripe live secret key",   "CRITICAL", r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,}\b"),
    ("Stripe test secret key",   "MEDIUM",   r"\b(?:sk|rk)_test_[A-Za-z0-9]{20,}\b"),
    ("OpenAI API key",           "CRITICAL", r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_\-]{20,}\b"),
    ("Anthropic API key",        "CRITICAL", r"\bsk-ant-[A-Za-z0-9_\-]{20,}\b"),
    ("Google API key",           "HIGH",     r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    ("Google OAuth client secret", "HIGH",   r"\bGOCSPX-[A-Za-z0-9_\-]{20,}\b"),
    ("GCP service account key",  "CRITICAL", r"\"type\"\s*:\s*\"service_account\""),
    ("Azure storage key",        "CRITICAL", r"(?i)AccountKey=[A-Za-z0-9+/=]{60,}"),
    ("SendGrid API key",         "CRITICAL", r"\bSG\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}\b"),
    ("Twilio API key",           "HIGH",     r"\bSK[0-9a-fA-F]{32}\b"),
    ("Mailgun key",              "HIGH",     r"\bkey-[0-9a-f]{32}\b"),
    ("npm token",                "CRITICAL", r"\bnpm_[A-Za-z0-9]{36}\b"),
    ("PyPI token",               "CRITICAL", r"\bpypi-AgEIcHlwaS5vcmc[A-Za-z0-9_\-]{50,}"),
    ("Supabase service role JWT", "CRITICAL", r"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]*?service_role[A-Za-z0-9_\-]*\.[A-Za-z0-9_\-]{10,}"),
    ("JSON Web Token",           "MEDIUM",   r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b"),
    ("Private key block",        "CRITICAL", r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
    # user may be empty - `redis://:password@host` is a common form
    ("Database URL with password", "HIGH",   r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|rediss|amqp|mssql|clickhouse)://[^\s:@/]*:[^\s:@/]{3,}@[^\s/]+"),
    ("Basic auth in URL",        "HIGH",     r"https?://[^\s:@/]*:[^\s:@/]{3,}@[\w.\-]+"),
    ("Hardcoded password assign", "MEDIUM",  r"(?i)\b(?:password|passwd|pwd)\s*[:=]\s*['\"][^'\"\s]{6,}['\"]"),
    ("Generic secret assign",    "MEDIUM",   r"(?i)\b(?:api[_-]?key|apikey|secret|token|client[_-]?secret|access[_-]?key|auth[_-]?token|private[_-]?key)\s*[:=]\s*['\"]([A-Za-z0-9_\-+/=]{16,})['\"]"),
]
COMPILED = [(n, s, re.compile(p)) for n, s, p in PATTERNS]
LOW_CONFIDENCE = {"Generic secret assign", "Hardcoded password assign", "JSON Web Token", "Stripe test secret key"}

PLACEHOLDER = re.compile(
    r"(?i)(example|sample|dummy|placeholder|changeme|change_me|your[_\-]?|my[_\-]?secret|xxxx|"
    r"<[^>]{1,40}>|\{\{|\$\{|process\.env|os\.environ|import\.meta\.env|env\.|secrets\.|"
    r"redacted|fake|test[_\-]?key|not[_\-]?a[_\-]?real|todo|insert[_\-]?here|abcdef|123456|aaaa)"
)
COMMENTED_EXAMPLE = re.compile(r"^\s*(#|//|\*|--)\s")

# A DSN pointing at localhost or a bare docker/CI service alias, using a well-known
# throwaway credential, is test scaffolding rather than a leak. Remote hosts always flag.
DSN = re.compile(r"(?i)^(?P<scheme>\w+)://(?P<user>[^\s:@/]*):(?P<pw>[^\s:@/]+)@(?P<host>[^\s/:]+)")
THROWAWAY = {
    "postgres", "postgresql", "root", "password", "passwd", "mysql", "mariadb", "redis",
    "mongo", "mongodb", "test", "testing", "example", "changeme", "secret", "admin",
    "guest", "dev", "local", "docker", "user", "pass", "app", "db",
}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "host.docker.internal"}


def is_throwaway_dsn(text: str) -> bool:
    m = DSN.match(text.strip())
    if not m:
        return False
    host, user, pw = m.group("host").lower(), m.group("user").lower(), m.group("pw").lower()
    # bare hostname with no dot = docker-compose / CI service alias (e.g. `postgres`, `db`)
    local = host in LOCAL_HOSTS or "." not in host
    return local and (pw in THROWAWAY or pw == user)


def shannon(s: str) -> float:
    if not s:
        return 0.0
    counts = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def iter_files(root: str):
    if os.path.isfile(root):
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".git")]
        for name in filenames:
            if name in SKIP_FILES:
                continue
            lower = name.lower()
            if any(lower.endswith(ext) for ext in SKIP_EXT):
                continue
            path = os.path.join(dirpath, name)
            try:
                if os.path.getsize(path) > MAX_BYTES:
                    continue
            except OSError:
                continue
            yield path


def scan_file(path: str, include_low: bool):
    findings = []
    try:
        with open(path, "r", encoding="utf-8", errors="strict") as fh:
            lines = fh.readlines()
    except (UnicodeDecodeError, OSError):
        return findings  # binary or unreadable

    is_example_file = re.search(r"(?i)(\.example$|\.sample$|\.template$|(^|[/\\])(readme|changelog)\.)", path) is not None

    for lineno, line in enumerate(lines, 1):
        if len(line) > MAX_LINE:
            line = line[:MAX_LINE]
        for name, severity, rx in COMPILED:
            m = rx.search(line)
            if not m:
                continue
            captured = m.group(1) if m.groups() else m.group(0)
            if name in ("Database URL with password", "Basic auth in URL") and not include_low:
                if is_throwaway_dsn(m.group(0)):
                    continue
            low = name in LOW_CONFIDENCE
            if low or is_example_file:
                if PLACEHOLDER.search(line):
                    continue
                if is_example_file and severity != "CRITICAL":
                    continue
                if low and not include_low:
                    if shannon(captured) < 3.2 or len(captured) < 16:
                        continue
                    if COMMENTED_EXAMPLE.match(line) and PLACEHOLDER.search(line):
                        continue
            findings.append({
                "file": path,
                "line": lineno,
                "rule": name,
                "severity": severity,
                "match": captured[:12] + ("..." if len(captured) > 12 else ""),
                "context": line.strip()[:120],
            })
            break  # one finding per line is enough to act on
    return findings


def gitignore_check(root: str):
    """Warn when secret-bearing files are not ignored."""
    warnings = []
    gi = os.path.join(root, ".gitignore")
    content = ""
    if os.path.isfile(gi):
        try:
            with open(gi, "r", encoding="utf-8", errors="ignore") as fh:
                content = fh.read()
        except OSError:
            pass
    risky = [".env", "*.pem", "*.key"]
    env_exists = any(
        os.path.isfile(os.path.join(root, n)) for n in (".env", ".env.local", ".env.production")
    )
    if env_exists and ".env" not in content:
        warnings.append(".env file present but '.env' is not in .gitignore")
    if not os.path.isfile(gi):
        warnings.append("no .gitignore at the scan root")
    elif not any(r in content for r in risky):
        warnings.append(".gitignore does not cover .env / *.pem / *.key")
    return warnings


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    flags = {a for a in argv[1:] if a.startswith("--")}
    unknown = flags - {"--all", "--json", "--quiet"}
    if unknown:
        print(f"unknown flag(s): {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    root = args[0] if args else "."
    if not os.path.exists(root):
        print(f"no such path: {root}", file=sys.stderr)
        return 2

    findings = []
    scanned = 0
    for path in iter_files(root):
        scanned += 1
        findings.extend(scan_file(path, include_low="--all" in flags))

    warnings = gitignore_check(root if os.path.isdir(root) else os.path.dirname(root) or ".")

    if "--json" in flags:
        print(json.dumps({"scanned": scanned, "findings": findings, "warnings": warnings}, indent=2))
        return 1 if findings else 0

    order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2}
    findings.sort(key=lambda f: (order.get(f["severity"], 3), f["file"], f["line"]))

    if not ("--quiet" in flags):
        for f in findings:
            print(f"[{f['severity']}] {f['file']}:{f['line']}  {f['rule']}  ({f['match']})")
            print(f"          {f['context']}")
        for w in warnings:
            print(f"[WARN] {w}")

    if findings:
        print(f"\n{len(findings)} potential secret(s) in {scanned} files. "
              f"Rotate anything real, remove it from the code AND from git history, then re-run.")
        return 1
    print(f"clean: no secrets detected in {scanned} files"
          + (f" ({len(warnings)} warning(s))" if warnings else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
