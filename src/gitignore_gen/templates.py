"""Built-in .gitignore templates and alias resolution."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Template:
    """A named collection of .gitignore patterns for a stack, tool, editor, or OS."""

    name: str
    title: str
    category: str
    description: str
    rules: tuple[str, ...]
    aliases: tuple[str, ...] = ()


CATEGORY_ORDER: dict[str, int] = {
    "language": 10,
    "framework": 20,
    "tooling": 30,
    "infra": 40,
    "ml": 50,
    "security": 60,
    "editor": 70,
    "os": 80,
}

TEMPLATES: dict[str, Template] = {
    "python": Template(
        name="python",
        title="Python",
        category="language",
        description="Python bytecode, build artifacts, caches, coverage, and virtualenvs",
        aliases=("py", "python3"),
        rules=(
            "__pycache__/",
            "*.py[cod]",
            "*$py.class",
            "*.so",
            ".Python",
            "build/",
            "develop-eggs/",
            "dist/",
            "downloads/",
            "eggs/",
            ".eggs/",
            "lib/",
            "lib64/",
            "parts/",
            "sdist/",
            "var/",
            "wheels/",
            "*.egg-info/",
            ".installed.cfg",
            "*.egg",
            "MANIFEST",
            ".venv/",
            "venv/",
            "ENV/",
            "env/",
            ".pytest_cache/",
            ".mypy_cache/",
            ".ruff_cache/",
            ".pytype/",
            ".hypothesis/",
            ".tox/",
            ".nox/",
            "htmlcov/",
            ".coverage",
            ".coverage.*",
            "coverage.xml",
            "*.cover",
            ".cache",
            "nosetests.xml",
            "pip-log.txt",
            "pip-delete-this-directory.txt",
        ),
    ),
    "uv": Template(
        name="uv",
        title="uv (Python)",
        category="tooling",
        description="uv virtual environments and local caches (keeps uv.lock tracked)",
        rules=(
            ".venv/",
            ".uv-cache/",
            "uv-cache/",
        ),
    ),
    "poetry": Template(
        name="poetry",
        title="Poetry (Python)",
        category="tooling",
        description="Poetry local virtualenvs and package build output",
        rules=(
            ".venv/",
            "dist/",
            ".poetry/",
        ),
    ),
    "node": Template(
        name="node",
        title="Node.js / TypeScript",
        category="language",
        description="Node dependencies, package manager logs, TypeScript build info, and coverage",
        aliases=("js", "ts", "javascript", "typescript", "nodejs"),
        rules=(
            "node_modules/",
            "npm-debug.log*",
            "yarn-debug.log*",
            "yarn-error.log*",
            "pnpm-debug.log*",
            "lerna-debug.log*",
            ".npm",
            ".yarn/cache",
            ".yarn/unplugged",
            ".yarn/build-state.yml",
            ".yarn/install-state.gz",
            ".pnp.*",
            ".pnpm-store/",
            ".eslintcache",
            ".stylelintcache",
            "*.tsbuildinfo",
            "dist/",
            "build/",
            "coverage/",
            ".nyc_output/",
            ".parcel-cache/",
            ".turbo/",
            "logs/",
            "*.log",
        ),
    ),
    "nextjs": Template(
        name="nextjs",
        title="Next.js",
        category="framework",
        description="Next.js build output, static export directory, and Vercel metadata",
        aliases=("next", "next.js"),
        rules=(
            ".next/",
            "out/",
            ".vercel",
            "next-env.d.ts",
            "*.tsbuildinfo",
        ),
    ),
    "vite": Template(
        name="vite",
        title="Vite",
        category="framework",
        description="Vite build directories, cache, and local overrides",
        rules=(
            "dist/",
            "dist-ssr/",
            ".vite/",
            "*.local",
        ),
    ),
    "rust": Template(
        name="rust",
        title="Rust",
        category="language",
        description="Cargo target build directory, debug symbols, and rustfmt backups",
        aliases=("rs", "cargo"),
        rules=(
            "/target/",
            "**/*.rs.bk",
            "*.pdb",
            "debug/",
        ),
    ),
    "go": Template(
        name="go",
        title="Go",
        category="language",
        description="Go compiled binaries, test binaries, coverage profiles, and workspace files",
        aliases=("golang",),
        rules=(
            "*.exe",
            "*.exe~",
            "*.dll",
            "*.so",
            "*.dylib",
            "*.test",
            "*.out",
            "coverage.txt",
            "coverage.out",
            "go.work",
            "go.work.sum",
            "bin/",
        ),
    ),
    "java": Template(
        name="java",
        title="Java",
        category="language",
        description="Compiled Java class files, JAR/WAR archives, crash logs, and Maven target",
        aliases=("jvm", "maven"),
        rules=(
            "*.class",
            "*.log",
            "*.ctxt",
            ".mtj.tmp/",
            "*.jar",
            "*.war",
            "*.nar",
            "*.ear",
            "*.zip",
            "*.tar.gz",
            "*.rar",
            "hs_err_pid*",
            "replay_pid*",
            "target/",
        ),
    ),
    "gradle": Template(
        name="gradle",
        title="Gradle",
        category="tooling",
        description="Gradle caches, build output, and heap dumps (keeps gradle-wrapper.jar)",
        rules=(
            ".gradle/",
            "build/",
            "!gradle/wrapper/gradle-wrapper.jar",
            "!**/src/main/**/build/",
            "!**/src/test/**/build/",
            "*.hprof",
            ".kotlin/",
        ),
    ),
    "docker": Template(
        name="docker",
        title="Docker",
        category="infra",
        description="Local Docker compose overrides, exported image tarballs, and local env files",
        aliases=("containers",),
        rules=(
            ".docker/",
            "docker-compose.override.yml",
            "docker-compose.override.yaml",
            "compose.override.yml",
            "compose.override.yaml",
            ".env.docker",
        ),
    ),
    "terraform": Template(
        name="terraform",
        title="Terraform",
        category="infra",
        description="Terraform provider cache, state files, variable files, and override files",
        aliases=("tf", "opentofu"),
        rules=(
            ".terraform/",
            "*.tfstate",
            "*.tfstate.*",
            "crash.log",
            "crash.*.log",
            "*.tfvars",
            "*.tfvars.json",
            "!*.tfvars.example",
            "override.tf",
            "override.tf.json",
            "*_override.tf",
            "*_override.tf.json",
            ".terraformrc",
            "terraform.rc",
        ),
    ),
    "ml": Template(
        name="ml",
        title="ML / AI & Jupyter",
        category="ml",
        description="Jupyter checkpoints, model weights, experiment trackers, and local caches",
        aliases=("ai", "ai-ml", "jupyter", "pytorch", "huggingface"),
        rules=(
            ".ipynb_checkpoints/",
            "*/.ipynb_checkpoints/*",
            "*.safetensors",
            "*.ckpt",
            "*.pt",
            "*.pth",
            "*.onnx",
            "*.gguf",
            "*.h5",
            "*.hdf5",
            "*.pkl",
            "*.joblib",
            "*.parquet",
            "wandb/",
            "mlruns/",
            "lightning_logs/",
            "runs/",
            "tensorboard/",
            "catboost_info/",
            ".cache/huggingface/",
            "checkpoints/",
            "weights/",
        ),
    ),
    "env": Template(
        name="env",
        title="Secrets & Environment Files",
        category="security",
        description="Local .env files, private keys, and credential files (keeps .env examples)",
        aliases=("secrets", "dotenv"),
        rules=(
            ".env",
            ".env.*",
            "!.env.example",
            "!.env.sample",
            "!.env.template",
            "*.pem",
            "*.key",
            "*.p12",
            "*.pfx",
            "credentials.json",
            "secrets.json",
        ),
    ),
    "vscode": Template(
        name="vscode",
        title="Visual Studio Code",
        category="editor",
        description="Local VS Code workspace state while keeping shared team config tracked",
        aliases=("code",),
        rules=(
            ".vscode/*",
            "!.vscode/settings.json",
            "!.vscode/tasks.json",
            "!.vscode/launch.json",
            "!.vscode/extensions.json",
            "*.code-workspace",
            ".history/",
        ),
    ),
    "jetbrains": Template(
        name="jetbrains",
        title="JetBrains IDEs",
        category="editor",
        description="IntelliJ IDEA, PyCharm, WebStorm, and GoLand project metadata",
        aliases=("idea", "pycharm", "intellij", "webstorm", "goland"),
        rules=(
            ".idea/",
            "*.iml",
            "*.iws",
            "*.ipr",
            "cmake-build-*/",
        ),
    ),
    "macos": Template(
        name="macos",
        title="macOS",
        category="os",
        description="Finder metadata, AppleDouble resource forks, and Spotlight indexes",
        aliases=("mac", "osx", "darwin"),
        rules=(
            ".DS_Store",
            ".AppleDouble",
            ".LSOverride",
            "._*",
            ".Spotlight-V100",
            ".Trashes",
            ".fseventsd",
        ),
    ),
    "windows": Template(
        name="windows",
        title="Windows",
        category="os",
        description="Explorer thumbnail caches, folder config files, and recycle bin metadata",
        aliases=("win", "win32"),
        rules=(
            "Thumbs.db",
            "Thumbs.db:encryptable",
            "ehthumbs.db",
            "ehthumbs_vista.db",
            "Desktop.ini",
            "$RECYCLE.BIN/",
            "*.lnk",
        ),
    ),
}


def build_alias_map() -> dict[str, str]:
    """Return a lowercase mapping of canonical names and aliases to canonical names."""
    mapping: dict[str, str] = {}
    for name, template in TEMPLATES.items():
        mapping[name.lower()] = name
        for alias in template.aliases:
            mapping[alias.lower()] = name
    return mapping


ALIAS_MAP: dict[str, str] = build_alias_map()


def resolve_template_name(raw_name: str) -> str:
    """Resolve a template name or alias to its canonical template key.

    Raises:
        ValueError: If the name is not a recognized template or alias.
    """
    cleaned = raw_name.strip().lower()
    if cleaned in ALIAS_MAP:
        return ALIAS_MAP[cleaned]
    available = ", ".join(sorted(TEMPLATES))
    raise ValueError(f"Unknown template '{raw_name}'. Available templates: {available}")


def get_template(name: str) -> Template:
    """Fetch a Template by canonical name or alias."""
    canonical = resolve_template_name(name)
    return TEMPLATES[canonical]


def list_templates(category: str | None = None) -> list[Template]:
    """Return templates sorted by category order then name, optionally filtered by category."""
    items = list(TEMPLATES.values())
    if category is not None:
        cat_norm = category.strip().lower()
        items = [t for t in items if t.category == cat_norm]
    items.sort(key=lambda t: (CATEGORY_ORDER.get(t.category, 999), t.name))
    return items


def sort_template_names(names: list[str] | set[str] | tuple[str, ...]) -> list[str]:
    """Resolve, deduplicate, and deterministically order canonical template names."""
    seen: set[str] = set()
    resolved: list[str] = []
    for name in names:
        canonical = resolve_template_name(name)
        if canonical not in seen:
            seen.add(canonical)
            resolved.append(canonical)
    resolved.sort(key=lambda n: (CATEGORY_ORDER.get(TEMPLATES[n].category, 999), n))
    return resolved
