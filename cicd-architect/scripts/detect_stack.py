#!/usr/bin/env python3
"""Detect a repository's stack and recommend a CI/CD pipeline. Stdlib only.

Usage:
    python detect_stack.py [path] [--json] [--depth N]

Prints languages, package managers, runtime versions, frameworks, test/lint/build
commands, monorepo tooling, containers, IaC, service dependencies, existing CI, and
the deploy target - plus which workflow templates to start from.

Exit codes: 0 = something detected, 1 = nothing detected, 2 = usage error.
"""
from __future__ import annotations

import json
import os
import re
import sys

try:
    import tomllib  # py3.11+
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None

SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", "out", ".next", ".nuxt", ".svelte-kit",
    "vendor", "venv", ".venv", "env", "__pycache__", ".mypy_cache", ".pytest_cache",
    "coverage", ".turbo", ".cache", "target", ".terraform", ".gradle", "Pods",
    "bin", "obj", ".idea", ".vscode", "tmp", ".yarn",
}
DEFAULT_DEPTH = 3


def read(path, limit=400_000):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def load_json(path):
    try:
        return json.loads(read(path))
    except (ValueError, OSError):
        return {}


def load_toml(path):
    raw = read(path)
    if tomllib:
        try:
            return tomllib.loads(raw)
        except Exception:
            return {}
    return {}


def walk(root, depth):
    """Yield (relative_dir, filenames) up to `depth` levels below root."""
    root = os.path.abspath(root)
    for dirpath, dirnames, filenames in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        level = 0 if rel == "." else rel.count(os.sep) + 1
        if level >= depth:
            dirnames[:] = []
        # note: exact-match only - a `.git*` prefix filter would drop `.github/`
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        yield rel, dirpath, filenames


class Detector:
    def __init__(self, root, depth=DEFAULT_DEPTH):
        self.root = os.path.abspath(root)
        self.depth = depth
        self.files = {}          # relative posix path -> absolute path
        self.r = {
            "root": self.root, "languages": [], "package_managers": [], "runtimes": {},
            "frameworks": [], "monorepo": None, "commands": {}, "services": [],
            "containers": [], "iac": [], "existing_ci": [], "deploy_targets": [],
            "publishes": [], "notes": [], "recommend": {},
        }

    # -- helpers -------------------------------------------------------
    def has(self, *names):
        return any(n in self.files for n in names)

    def find(self, pattern):
        rx = re.compile(pattern)
        return [p for p in self.files if rx.search(p)]

    def abs(self, rel):
        return self.files.get(rel, os.path.join(self.root, rel))

    def add(self, key, value):
        if value and value not in self.r[key]:
            self.r[key].append(value)

    # -- scan ----------------------------------------------------------
    def scan_files(self):
        for rel, dirpath, filenames in walk(self.root, self.depth):
            prefix = "" if rel == "." else rel.replace(os.sep, "/") + "/"
            for name in filenames:
                self.files[prefix + name] = os.path.join(dirpath, name)

    def run(self):
        self.scan_files()
        self.node()
        self.python()
        self.go()
        self.rust()
        self.jvm()
        self.ruby()
        self.php()
        self.dotnet()
        self.other_langs()
        self.containers()
        self.iac()
        self.existing_ci()
        self.deploy_targets()
        self.services()
        self.recommend()
        return self.r

    # -- ecosystems ----------------------------------------------------
    def node(self):
        roots = [p for p in self.files if p.endswith("package.json") and "node_modules/" not in p]
        if not roots:
            return
        self.add("languages", "javascript")
        pkg = load_json(self.abs("package.json")) if "package.json" in self.files else load_json(self.abs(roots[0]))

        # package manager
        pm = None
        if self.has("pnpm-lock.yaml"):
            pm = "pnpm"
        elif self.has("yarn.lock"):
            pm = "yarn"
        elif self.has("bun.lockb", "bun.lock"):
            pm = "bun"
        elif self.has("package-lock.json"):
            pm = "npm"
        declared = str(pkg.get("packageManager", ""))
        if declared:
            pm = declared.split("@")[0] or pm
            self.r["runtimes"]["packageManager"] = declared
        self.add("package_managers", pm or "npm (no lockfile committed)")
        if not pm:
            self.r["notes"].append("no JS lockfile committed - CI cannot use a reproducible install")

        # runtime version
        for f, key in ((".nvmrc", "node"), (".node-version", "node"), (".tool-versions", "asdf")):
            if self.has(f):
                self.r["runtimes"][key] = read(self.abs(f)).strip().splitlines()[0] if read(self.abs(f)).strip() else ""
        engines = pkg.get("engines", {})
        if isinstance(engines, dict) and engines.get("node"):
            self.r["runtimes"].setdefault("node", engines["node"])

        deps = {}
        for section in ("dependencies", "devDependencies", "peerDependencies"):
            d = pkg.get(section)
            if isinstance(d, dict):
                deps.update(d)
        dep_names = set(deps)

        fw = [
            ("next", "next.js"), ("nuxt", "nuxt"), ("@remix-run/react", "remix"),
            ("@angular/core", "angular"), ("astro", "astro"), ("svelte", "svelte"),
            ("vue", "vue"), ("react", "react"), ("@nestjs/core", "nestjs"),
            ("express", "express"), ("fastify", "fastify"), ("hono", "hono"),
            ("koa", "koa"), ("electron", "electron"), ("react-native", "react-native"),
            ("expo", "expo"), ("vite", "vite"), ("webpack", "webpack"), ("tailwindcss", "tailwind"),
            ("prisma", "prisma"), ("drizzle-orm", "drizzle"), ("@apollo/server", "apollo"),
        ]
        for dep, label in fw:
            if dep in dep_names:
                self.add("frameworks", label)
        if "typescript" in dep_names or self.has("tsconfig.json"):
            self.add("languages", "typescript")

        for dep, label in (("jest", "jest"), ("vitest", "vitest"), ("mocha", "mocha"),
                           ("@playwright/test", "playwright"), ("cypress", "cypress"),
                           ("ava", "ava"), ("node:test", "node:test")):
            if dep in dep_names:
                self.add("frameworks", label)
        if "eslint" in dep_names:
            self.add("frameworks", "eslint")
        if "@biomejs/biome" in dep_names or self.has("biome.json", "biome.jsonc"):
            self.add("frameworks", "biome")

        scripts = pkg.get("scripts", {}) if isinstance(pkg.get("scripts"), dict) else {}
        runner = pm or "npm"
        prefix = f"{runner} run " if runner != "npm" else "npm run "
        for key in ("lint", "typecheck", "type-check", "test", "test:unit", "build",
                    "check", "format", "e2e", "test:e2e", "coverage"):
            if key in scripts:
                self.r["commands"][key] = f"{prefix}{key}"
        if "test" in scripts:
            self.r["commands"]["test"] = f"{runner} test" if runner != "npm" else "npm test"
        install = {"pnpm": "pnpm install --frozen-lockfile", "yarn": "yarn install --immutable",
                   "bun": "bun install --frozen-lockfile"}.get(pm, "npm ci")
        self.r["commands"]["install"] = install
        if "typescript" in dep_names and "typecheck" not in self.r["commands"] and "type-check" not in self.r["commands"]:
            self.r["commands"]["typecheck"] = "npx tsc --noEmit"

        # monorepo
        if self.has("turbo.json"):
            self.r["monorepo"] = "turborepo"
        elif self.has("nx.json"):
            self.r["monorepo"] = "nx"
        elif self.has("lerna.json"):
            self.r["monorepo"] = "lerna"
        elif self.has("pnpm-workspace.yaml") or pkg.get("workspaces"):
            self.r["monorepo"] = f"{pm or 'npm'} workspaces"
        if pkg.get("name") and not pkg.get("private") and pkg.get("version"):
            self.r["publishes"].append("npm")

    def python(self):
        markers = ("pyproject.toml", "requirements.txt", "setup.py", "setup.cfg", "Pipfile", "tox.ini", "environment.yml")
        if not self.has(*markers) and not self.find(r"\.py$"):
            return
        self.add("languages", "python")

        pm = None
        if self.has("uv.lock"):
            pm = "uv"
        elif self.has("poetry.lock"):
            pm = "poetry"
        elif self.has("Pipfile.lock", "Pipfile"):
            pm = "pipenv"
        elif self.has("pdm.lock"):
            pm = "pdm"
        elif self.has("environment.yml"):
            pm = "conda"
        elif self.has("requirements.txt"):
            pm = "pip"
        data = load_toml(self.abs("pyproject.toml")) if self.has("pyproject.toml") else {}
        build_backend = ((data.get("build-system") or {}).get("build-backend") or "")
        if not pm and "hatchling" in build_backend:
            pm = "hatch"
        if not pm and "poetry" in build_backend:
            pm = "poetry"
        if not pm and self.has("pyproject.toml"):
            pm = "pip"
        self.add("package_managers", pm or "none (no dependency manifest)")

        if self.has(".python-version"):
            self.r["runtimes"]["python"] = read(self.abs(".python-version")).strip().splitlines()[0]
        req = (data.get("project") or {}).get("requires-python")
        if req:
            self.r["runtimes"].setdefault("python", req)

        blob = " ".join(filter(None, [
            read(self.abs("pyproject.toml")) if self.has("pyproject.toml") else "",
            read(self.abs("requirements.txt")) if self.has("requirements.txt") else "",
            read(self.abs("Pipfile")) if self.has("Pipfile") else "",
        ])).lower()
        for needle, label in (("django", "django"), ("fastapi", "fastapi"), ("flask", "flask"),
                              ("litestar", "litestar"), ("celery", "celery"), ("pandas", "pandas"),
                              ("torch", "pytorch"), ("tensorflow", "tensorflow"), ("streamlit", "streamlit"),
                              ("scrapy", "scrapy"), ("sqlalchemy", "sqlalchemy"), ("alembic", "alembic")):
            if needle in blob:
                self.add("frameworks", label)
        run = {"poetry": "poetry run ", "pipenv": "pipenv run ", "uv": "uv run ", "pdm": "pdm run "}.get(pm, "")
        if "pytest" in blob or self.has("tox.ini", "pytest.ini", "conftest.py") or self.find(r"tests?/"):
            self.add("frameworks", "pytest")
            self.r["commands"]["test"] = f"{run}pytest -q"
        if "ruff" in blob:
            self.add("frameworks", "ruff")
            self.r["commands"]["lint"] = f"{run}ruff check ."
            self.r["commands"]["format"] = f"{run}ruff format --check ."
        elif "flake8" in blob:
            self.r["commands"]["lint"] = f"{run}flake8"
        if "mypy" in blob:
            self.r["commands"]["typecheck"] = f"{run}mypy ."
        elif "pyright" in blob:
            self.r["commands"]["typecheck"] = f"{run}pyright"
        install = {
            "uv": "uv sync --frozen", "poetry": "poetry install --no-interaction",
            "pipenv": "pipenv install --deploy --dev", "pdm": "pdm install",
        }.get(pm)
        if not install:
            # only suggest a command whose input file actually exists
            if self.has("requirements.txt"):
                install = "pip install -r requirements.txt"
            elif self.has("pyproject.toml"):
                install = "pip install -e ."
            else:
                self.r["notes"].append("python sources but no dependency manifest - no install step to run in CI")
        if install:
            self.r["commands"]["install"] = install
        if data.get("project", {}).get("name") and build_backend:
            self.r["publishes"].append("pypi")

    def go(self):
        if not self.has("go.mod"):
            return
        self.add("languages", "go")
        self.add("package_managers", "go modules")
        mod = read(self.abs("go.mod"))
        m = re.search(r"^go\s+(\d+\.\d+(?:\.\d+)?)", mod, re.M)
        if m:
            self.r["runtimes"]["go"] = m.group(1)
        self.r["commands"].update({
            "install": "go mod download", "build": "go build ./...",
            "test": "go test ./... -race -coverprofile=coverage.out", "lint": "golangci-lint run",
            "vet": "go vet ./...",
        })
        if self.has("go.work"):
            self.r["monorepo"] = "go workspace"
        for needle, label in (("gin-gonic", "gin"), ("labstack/echo", "echo"), ("gofiber", "fiber"),
                              ("grpc", "grpc"), ("cobra", "cobra")):
            if needle in mod:
                self.add("frameworks", label)

    def rust(self):
        if not self.has("Cargo.toml"):
            return
        self.add("languages", "rust")
        self.add("package_managers", "cargo")
        data = load_toml(self.abs("Cargo.toml"))
        if data.get("workspace"):
            self.r["monorepo"] = "cargo workspace"
        if self.has("rust-toolchain.toml", "rust-toolchain"):
            self.r["runtimes"]["rust"] = "pinned via rust-toolchain"
        self.r["commands"].update({
            "install": "cargo fetch --locked", "build": "cargo build --release --locked",
            "test": "cargo test --locked", "lint": "cargo clippy --all-targets -- -D warnings",
            "format": "cargo fmt --check",
        })
        blob = read(self.abs("Cargo.toml")).lower()
        for needle, label in (("axum", "axum"), ("actix", "actix"), ("tokio", "tokio"),
                              ("rocket", "rocket"), ("tauri", "tauri"), ("wasm", "wasm")):
            if needle in blob:
                self.add("frameworks", label)
        if "[package]" in blob and "publish = false" not in blob:
            self.r["publishes"].append("crates.io")

    def jvm(self):
        if self.has("pom.xml"):
            self.add("languages", "java")
            self.add("package_managers", "maven")
            self.r["commands"].update({"install": "mvn -B -ntp dependency:go-offline",
                                       "build": "mvn -B -ntp package -DskipTests",
                                       "test": "mvn -B -ntp verify"})
        if self.has("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"):
            self.add("languages", "java")
            self.add("package_managers", "gradle")
            self.r["commands"].update({"build": "./gradlew build -x test", "test": "./gradlew test"})
        if self.find(r"\.kt$") or self.has("build.gradle.kts"):
            self.add("languages", "kotlin")
        if self.has("pom.xml") and "spring-boot" in read(self.abs("pom.xml")):
            self.add("frameworks", "spring boot")

    def ruby(self):
        if not self.has("Gemfile"):
            return
        self.add("languages", "ruby")
        self.add("package_managers", "bundler")
        blob = read(self.abs("Gemfile")).lower()
        if "rails" in blob:
            self.add("frameworks", "rails")
        if "rspec" in blob:
            self.r["commands"]["test"] = "bundle exec rspec"
        if "rubocop" in blob:
            self.r["commands"]["lint"] = "bundle exec rubocop"
        self.r["commands"]["install"] = "bundle install --jobs 4"
        if self.has(".ruby-version"):
            self.r["runtimes"]["ruby"] = read(self.abs(".ruby-version")).strip()

    def php(self):
        if not self.has("composer.json"):
            return
        self.add("languages", "php")
        self.add("package_managers", "composer")
        data = load_json(self.abs("composer.json"))
        deps = {**(data.get("require") or {}), **(data.get("require-dev") or {})}
        if "laravel/framework" in deps:
            self.add("frameworks", "laravel")
        if "symfony/framework-bundle" in deps:
            self.add("frameworks", "symfony")
        if any("phpunit" in k for k in deps):
            self.r["commands"]["test"] = "vendor/bin/phpunit"
        if any("phpstan" in k for k in deps):
            self.r["commands"]["typecheck"] = "vendor/bin/phpstan analyse"
        self.r["commands"]["install"] = "composer install --no-interaction --prefer-dist --no-progress"
        if deps.get("php"):
            self.r["runtimes"]["php"] = deps["php"]

    def dotnet(self):
        proj = self.find(r"\.(csproj|fsproj|sln)$")
        if not proj:
            return
        self.add("languages", "c#")
        self.add("package_managers", "nuget")
        self.r["commands"].update({"install": "dotnet restore", "build": "dotnet build -c Release --no-restore",
                                   "test": "dotnet test --no-build -c Release"})
        if self.has("global.json"):
            m = re.search(r'"version"\s*:\s*"([^"]+)"', read(self.abs("global.json")))
            if m:
                self.r["runtimes"]["dotnet"] = m.group(1)

    def other_langs(self):
        if self.has("mix.exs"):
            self.add("languages", "elixir")
            self.r["commands"].update({"install": "mix deps.get", "test": "mix test",
                                       "lint": "mix format --check-formatted"})
        if self.has("pubspec.yaml"):
            self.add("languages", "dart")
            self.r["commands"].update({"install": "flutter pub get", "test": "flutter test",
                                       "build": "flutter build apk"})
            self.add("frameworks", "flutter")
        if self.find(r"\.swift$") or self.has("Package.swift"):
            self.add("languages", "swift")
        if self.find(r"\.(tf)$"):
            pass  # handled in iac
        if self.find(r"\.(sh|bash)$") and len(self.r["languages"]) == 0:
            self.add("languages", "shell")

    def containers(self):
        for p in self.find(r"(^|/)(Dockerfile|Containerfile)(\.|$)"):
            self.add("containers", p)
        for p in self.find(r"(^|/)(docker-)?compose(\.\w+)?\.ya?ml$"):
            self.add("containers", p)

    def iac(self):
        if self.find(r"\.tf$"):
            self.add("iac", "terraform")
        if self.has("Pulumi.yaml"):
            self.add("iac", "pulumi")
        if self.find(r"(^|/)k8s/|(^|/)kubernetes/|(^|/)manifests/"):
            self.add("iac", "kubernetes manifests")
        if self.find(r"(^|/)Chart\.ya?ml$"):
            self.add("iac", "helm")
        if self.has("serverless.yml", "serverless.yaml"):
            self.add("iac", "serverless framework")
        if self.has("template.yaml", "template.yml") and "AWSTemplateFormatVersion" in read(self.abs("template.yaml")):
            self.add("iac", "cloudformation/sam")
        if self.has("cdk.json"):
            self.add("iac", "aws cdk")
        if self.find(r"\.bicep$"):
            self.add("iac", "bicep")
        if self.has("ansible.cfg") or self.find(r"(^|/)playbooks?/"):
            self.add("iac", "ansible")

    def existing_ci(self):
        for p in self.find(r"^\.github/workflows/.+\.ya?ml$"):
            self.add("existing_ci", p)
        for f, label in ((".gitlab-ci.yml", "gitlab ci"), ("Jenkinsfile", "jenkins"),
                         ("azure-pipelines.yml", "azure pipelines"), ("bitbucket-pipelines.yml", "bitbucket"),
                         (".travis.yml", "travis (dead - migrate)"), ("appveyor.yml", "appveyor"),
                         ("cloudbuild.yaml", "google cloud build"), ("buildkite.yml", "buildkite")):
            if self.has(f):
                self.add("existing_ci", label)
        if self.find(r"^\.circleci/config\.ya?ml$"):
            self.add("existing_ci", "circleci")
        if self.has(".pre-commit-config.yaml"):
            self.add("existing_ci", "pre-commit hooks")

    def deploy_targets(self):
        table = [
            (("vercel.json", "vercel.ts", ".vercel"), "vercel"),
            (("netlify.toml",), "netlify"),
            (("fly.toml",), "fly.io"),
            (("wrangler.toml", "wrangler.jsonc", "wrangler.json"), "cloudflare workers/pages"),
            (("render.yaml",), "render"),
            (("railway.json", "railway.toml"), "railway"),
            (("Procfile",), "heroku-style buildpack"),
            (("app.yaml",), "google app engine"),
            (("apprunner.yaml",), "aws app runner"),
            (("amplify.yml",), "aws amplify"),
            (("now.json",), "vercel (legacy config)"),
            (("firebase.json",), "firebase hosting"),
            (("staticwebapp.config.json",), "azure static web apps"),
        ]
        for names, label in table:
            if self.has(*names):
                self.add("deploy_targets", label)
        if "next.js" in self.r["frameworks"] and not self.r["deploy_targets"]:
            self.r["notes"].append("Next.js with no deploy config - Vercel is the default target")
        if self.r["containers"] and not self.r["deploy_targets"]:
            self.r["notes"].append("Dockerfile present with no deploy config - publish to GHCR and deploy from the image")

    def services(self):
        blob = ""
        for p in self.find(r"compose(\.\w+)?\.ya?ml$") + self.find(r"^docker-compose"):
            blob += read(self.abs(p))
        for f in ("package.json", "requirements.txt", "pyproject.toml", "go.mod", "Gemfile", "composer.json"):
            if self.has(f):
                blob += read(self.abs(f))
        env_example = next((p for p in self.files if p.endswith(".env.example")), None)
        if env_example:
            blob += read(self.abs(env_example))
        blob = blob.lower()
        for needles, label in (
            (("postgres", "pg", "psycopg", "pgx"), "postgres"),
            (("mysql", "mariadb"), "mysql"),
            (("redis", "ioredis"), "redis"),
            (("mongo",), "mongodb"),
            (("elasticsearch", "opensearch"), "elasticsearch"),
            (("rabbitmq", "amqp"), "rabbitmq"),
            (("kafka",), "kafka"),
            (("minio", "s3"), "s3-compatible storage"),
            (("localstack",), "localstack"),
        ):
            if any(re.search(rf"\b{re.escape(n)}", blob) for n in needles):
                self.add("services", label)
        if "playwright" in self.r["frameworks"] or "cypress" in self.r["frameworks"]:
            self.add("services", "browsers (playwright/cypress install step needed)")

    # -- recommendation ------------------------------------------------
    def recommend(self):
        rec = self.r["recommend"]
        rec["platform"] = "github-actions"
        templates = []
        langs = self.r["languages"]
        if "javascript" in langs or "typescript" in langs:
            templates.append("node-ci.yml")
        if "python" in langs:
            templates.append("python-ci.yml")
        if "go" in langs:
            templates.append("go-ci.yml")
        if "rust" in langs:
            templates.append("rust-ci.yml")
        if self.r["containers"]:
            templates.append("docker-publish.yml")
        if self.r["monorepo"] in ("turborepo", "nx"):
            templates.append("monorepo-turbo.yml")
        if self.r["deploy_targets"]:
            templates.append("deploy.yml")
        if self.r["publishes"]:
            templates.append("release-please.yml")
        templates.append("security.yml")
        templates.append("dependabot.yml")
        rec["templates"] = templates

        jobs = ["lint", "typecheck", "test", "build"] if self.r["commands"] else ["test"]
        if self.r["services"]:
            rec["service_containers"] = [s for s in self.r["services"] if s in
                                         ("postgres", "mysql", "redis", "mongodb", "elasticsearch", "rabbitmq", "kafka")]
        rec["jobs"] = [j for j in jobs if j in self.r["commands"] or j in ("test", "build")]
        secrets = []
        for t in self.r["deploy_targets"]:
            secrets += {
                "vercel": ["VERCEL_TOKEN", "VERCEL_ORG_ID", "VERCEL_PROJECT_ID"],
                "netlify": ["NETLIFY_AUTH_TOKEN", "NETLIFY_SITE_ID"],
                "fly.io": ["FLY_API_TOKEN"],
                "cloudflare workers/pages": ["CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"],
                "render": ["RENDER_DEPLOY_HOOK"],
                "railway": ["RAILWAY_TOKEN"],
            }.get(t, [])
        if "npm" in self.r["publishes"]:
            secrets.append("NPM_TOKEN (or OIDC trusted publishing)")
        if "pypi" in self.r["publishes"]:
            secrets.append("PyPI trusted publishing (no token needed)")
        if "crates.io" in self.r["publishes"]:
            secrets.append("CARGO_REGISTRY_TOKEN")
        rec["secrets_needed"] = sorted(set(secrets))
        if self.r["existing_ci"]:
            rec["action"] = "extend/fix the existing CI rather than replacing it"
        else:
            rec["action"] = "create CI from scratch"


def render(r):
    out = []
    out.append(f"repo: {r['root']}")
    out.append(f"languages:        {', '.join(r['languages']) or 'none detected'}")
    out.append(f"package managers: {', '.join(r['package_managers']) or '-'}")
    if r["runtimes"]:
        out.append("runtime pins:     " + ", ".join(f"{k}={v}" for k, v in r["runtimes"].items() if v))
    out.append(f"frameworks:       {', '.join(r['frameworks']) or '-'}")
    out.append(f"monorepo:         {r['monorepo'] or 'no'}")
    if r["commands"]:
        out.append("commands:")
        for k, v in r["commands"].items():
            out.append(f"  {k:<10} {v}")
    out.append(f"services needed:  {', '.join(r['services']) or '-'}")
    out.append(f"containers:       {', '.join(r['containers']) or '-'}")
    out.append(f"iac:              {', '.join(r['iac']) or '-'}")
    out.append(f"existing ci:      {', '.join(r['existing_ci']) or 'none'}")
    out.append(f"deploy targets:   {', '.join(r['deploy_targets']) or 'none configured'}")
    out.append(f"publishes:        {', '.join(r['publishes']) or '-'}")
    rec = r["recommend"]
    out.append("")
    out.append(f"-> platform:  {rec.get('platform')}")
    out.append(f"-> action:    {rec.get('action')}")
    out.append(f"-> templates: {', '.join(rec.get('templates', []))}")
    if rec.get("service_containers"):
        out.append(f"-> services:  add service containers for {', '.join(rec['service_containers'])}")
    if rec.get("secrets_needed"):
        out.append(f"-> secrets:   {', '.join(rec['secrets_needed'])}")
    for n in r["notes"]:
        out.append(f"-> note:      {n}")
    return "\n".join(out)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    flags = [a for a in argv[1:] if a.startswith("--")]
    depth = DEFAULT_DEPTH
    for f in flags:
        if f.startswith("--depth"):
            try:
                depth = int(f.split("=", 1)[1]) if "=" in f else DEFAULT_DEPTH
            except ValueError:
                print("--depth expects --depth=N", file=sys.stderr)
                return 2
        elif f != "--json":
            print(f"unknown flag: {f}", file=sys.stderr)
            return 2
    root = args[0] if args else "."
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    result = Detector(root, depth).run()
    print(json.dumps(result, indent=2) if "--json" in flags else render(result))
    return 0 if result["languages"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
