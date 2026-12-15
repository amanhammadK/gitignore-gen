"""Repository stack and environment detector."""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from gitignore_gen.templates import CATEGORY_ORDER, TEMPLATES

SKIP_WALK_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".next",
        "target",
        ".gradle",
        ".terraform",
        "dist",
        "build",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
    }
)

ML_PACKAGES: frozenset[str] = frozenset(
    {
        "torch",
        "pytorch",
        "tensorflow",
        "keras",
        "transformers",
        "diffusers",
        "scikit-learn",
        "sklearn",
        "xgboost",
        "lightgbm",
        "catboost",
        "jupyter",
        "jupyterlab",
        "notebook",
        "ipykernel",
        "wandb",
        "mlflow",
        "onnx",
        "onnxruntime",
        "vllm",
        "peft",
        "accelerate",
        "datasets",
    }
)

ML_WEIGHT_EXTS: frozenset[str] = frozenset(
    {
        ".ipynb",
        ".safetensors",
        ".ckpt",
        ".pt",
        ".pth",
        ".onnx",
        ".gguf",
        ".h5",
        ".hdf5",
    }
)


@dataclass
class DetectedStack:
    """A single detected project stack or environment with supporting evidence."""

    name: str
    title: str
    category: str
    confidence: str
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "title": self.title,
            "category": self.category,
            "confidence": self.confidence,
            "evidence": list(self.evidence),
        }


@dataclass
class DetectionResult:
    """Complete stack detection result for a directory."""

    root: Path
    stacks: list[DetectedStack]
    scanned_files: int

    @property
    def template_names(self) -> list[str]:
        return [s.name for s in self.stacks]

    def to_dict(self) -> dict[str, object]:
        return {
            "root": str(self.root),
            "scanned_files": self.scanned_files,
            "templates": self.template_names,
            "stacks": [s.to_dict() for s in self.stacks],
        }


def _read_text_safe(path: Path, max_bytes: int = 128_000) -> str:
    """Read a text file up to max_bytes, returning empty string on I/O or decode errors."""
    try:
        with path.open("rb") as fh:
            raw = fh.read(max_bytes)
        return raw.decode("utf-8", errors="replace")
    except OSError:
        return ""


def _parse_package_json_deps(path: Path) -> set[str]:
    """Extract dependency package names from package.json safely."""
    text = _read_text_safe(path)
    if not text:
        return set()
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return set()
    if not isinstance(data, dict):
        return set()

    deps: set[str] = set()
    for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        block = data.get(section)
        if isinstance(block, dict):
            deps.update(str(k).lower() for k in block)
    return deps


def _extract_python_dep_tokens(text: str) -> set[str]:
    """Extract lowercase package name tokens from pyproject.toml or requirements text."""
    return {m.group(0).lower() for m in re.finditer(r"[A-Za-z][A-Za-z0-9._-]{1,40}", text)}


def _add_evidence(
    store: dict[str, tuple[str, list[str]]],
    template: str,
    reason: str,
    confidence: str = "high",
) -> None:
    """Record a detection signal for a template, upgrading confidence if stronger."""
    rank = {"low": 1, "medium": 2, "high": 3}
    if template not in store:
        store[template] = (confidence, [reason])
        return
    cur_conf, reasons = store[template]
    if reason not in reasons and len(reasons) < 8:
        reasons.append(reason)
    if rank.get(confidence, 0) > rank.get(cur_conf, 0):
        store[template] = (confidence, reasons)


def detect_stacks(
    root: str | Path,
    *,
    max_depth: int = 4,
    include_os: bool = False,
    include_env: bool = True,
) -> DetectionResult:
    """Scan a directory tree to detect languages, frameworks, tools, editors, and OS artifacts.

    Args:
        root: Repository or directory path to scan.
        max_depth: Maximum directory traversal depth (0 = root only).
        include_os: When True, include the current host OS template even if no OS junk exists.
        include_env: When True, include 'env' template whenever .env files or a code stack exists.
    """
    base = Path(root).resolve()
    if not base.exists():
        raise FileNotFoundError(f"Directory does not exist: {base}")
    if not base.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {base}")

    signals: dict[str, tuple[str, list[str]]] = {}
    scanned_files = 0
    base_depth = len(base.parts)

    for dirpath, dirnames, filenames in os.walk(base, topdown=True):
        current = Path(dirpath)
        depth = len(current.parts) - base_depth
        rel_dir = "." if current == base else current.relative_to(base).as_posix()

        # Check notable directories before pruning them from recursion
        for dname in list(dirnames):
            rel_sub = dname if rel_dir == "." else f"{rel_dir}/{dname}"
            if dname == ".vscode":
                _add_evidence(signals, "vscode", f"{rel_sub}/", "high")
            elif dname == ".idea":
                _add_evidence(signals, "jetbrains", f"{rel_sub}/", "high")
            elif dname == ".terraform":
                _add_evidence(signals, "terraform", f"{rel_sub}/", "high")
            elif dname == ".gradle":
                _add_evidence(signals, "gradle", f"{rel_sub}/", "high")
            elif dname == ".next":
                _add_evidence(signals, "nextjs", f"{rel_sub}/", "high")
            elif dname in {".ipynb_checkpoints", "wandb", "mlruns"}:
                _add_evidence(signals, "ml", f"{rel_sub}/", "high")

        # Prune heavy/ignored directories and enforce max_depth
        if depth >= max_depth:
            dirnames[:] = []
        else:
            dirnames[:] = sorted(
                d for d in dirnames if d not in SKIP_WALK_DIRS and not d.startswith(".git")
            )

        for fname in sorted(filenames):
            scanned_files += 1
            rel_file = fname if rel_dir == "." else f"{rel_dir}/{fname}"
            fpath = current / fname
            lower = fname.lower()
            suffix = fpath.suffix.lower()

            # Python & package managers
            if fname in {"pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "Pipfile.lock"}:
                _add_evidence(signals, "python", rel_file, "high")
                if fname == "pyproject.toml":
                    content = _read_text_safe(fpath)
                    if "[tool.poetry" in content:
                        _add_evidence(signals, "poetry", f"{rel_file} ([tool.poetry])", "high")
                    if "[tool.uv" in content:
                        _add_evidence(signals, "uv", f"{rel_file} ([tool.uv])", "high")
                    tokens = _extract_python_dep_tokens(content)
                    ml_hits = sorted(tokens & ML_PACKAGES)
                    if ml_hits:
                        _add_evidence(
                            signals,
                            "ml",
                            f"{rel_file} (deps: {', '.join(ml_hits[:3])})",
                            "medium",
                        )
            elif fname == "uv.lock":
                _add_evidence(signals, "python", rel_file, "high")
                _add_evidence(signals, "uv", rel_file, "high")
            elif fname == "poetry.lock":
                _add_evidence(signals, "python", rel_file, "high")
                _add_evidence(signals, "poetry", rel_file, "high")
            elif re.match(r"^requirements.*\.txt$", lower):
                _add_evidence(signals, "python", rel_file, "high")
                tokens = _extract_python_dep_tokens(_read_text_safe(fpath))
                ml_hits = sorted(tokens & ML_PACKAGES)
                if ml_hits:
                    _add_evidence(
                        signals,
                        "ml",
                        f"{rel_file} (deps: {', '.join(ml_hits[:3])})",
                        "medium",
                    )
            elif fname == ".python-version" or suffix == ".py":
                _add_evidence(signals, "python", rel_file, "medium")

            # Node / JS / TS / Next.js / Vite
            if fname == "package.json":
                _add_evidence(signals, "node", rel_file, "high")
                deps = _parse_package_json_deps(fpath)
                if "next" in deps:
                    _add_evidence(signals, "nextjs", f"{rel_file} (dep: next)", "high")
                if "vite" in deps:
                    _add_evidence(signals, "vite", f"{rel_file} (dep: vite)", "high")
            elif fname in {
                "package-lock.json",
                "yarn.lock",
                "pnpm-lock.yaml",
                "bun.lockb",
                "bun.lock",
                "tsconfig.json",
                ".nvmrc",
            }:
                _add_evidence(signals, "node", rel_file, "high")
            elif re.match(r"^next\.config\.(js|mjs|cjs|ts)$", lower):
                _add_evidence(signals, "node", rel_file, "high")
                _add_evidence(signals, "nextjs", rel_file, "high")
            elif re.match(r"^vite\.config\.(js|mjs|cjs|ts)$", lower):
                _add_evidence(signals, "node", rel_file, "high")
                _add_evidence(signals, "vite", rel_file, "high")

            # Rust
            if fname in {"Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "rust-toolchain"}:
                _add_evidence(signals, "rust", rel_file, "high")
            elif suffix == ".rs":
                _add_evidence(signals, "rust", rel_file, "medium")

            # Go
            if fname in {"go.mod", "go.sum", "go.work"}:
                _add_evidence(signals, "go", rel_file, "high")
            elif suffix == ".go":
                _add_evidence(signals, "go", rel_file, "medium")

            # Java / Gradle
            if fname in {
                "build.gradle",
                "build.gradle.kts",
                "settings.gradle",
                "settings.gradle.kts",
                "gradlew",
            }:
                _add_evidence(signals, "java", rel_file, "high")
                _add_evidence(signals, "gradle", rel_file, "high")
            elif fname == "pom.xml":
                _add_evidence(signals, "java", rel_file, "high")
            elif suffix == ".java":
                _add_evidence(signals, "java", rel_file, "medium")

            # Docker
            if (
                fname == "Dockerfile"
                or fname.startswith("Dockerfile.")
                or lower.endswith(".dockerfile")
                or lower
                in {
                    "docker-compose.yml",
                    "docker-compose.yaml",
                    "compose.yml",
                    "compose.yaml",
                    ".dockerignore",
                }
            ):
                _add_evidence(signals, "docker", rel_file, "high")

            # Terraform
            if suffix in {".tf", ".tfvars"} or fname == ".terraform.lock.hcl":
                _add_evidence(signals, "terraform", rel_file, "high")

            # ML / Jupyter / Weights
            if suffix in ML_WEIGHT_EXTS:
                _add_evidence(signals, "ml", rel_file, "high")

            # Secrets / Environment files
            if fname == ".env" or (
                fname.startswith(".env.")
                and not lower.endswith((".example", ".sample", ".template", ".dist"))
            ):
                _add_evidence(signals, "env", rel_file, "high")
            elif fname in {".env.example", ".env.sample", ".env.template"}:
                _add_evidence(signals, "env", rel_file, "medium")

            # Editors & OS artifacts
            if suffix == ".code-workspace":
                _add_evidence(signals, "vscode", rel_file, "high")
            elif suffix in {".iml", ".ipr", ".iws"}:
                _add_evidence(signals, "jetbrains", rel_file, "high")
            elif fname == ".DS_Store":
                _add_evidence(signals, "macos", rel_file, "high")
            elif lower in {"thumbs.db", "desktop.ini"}:
                _add_evidence(signals, "windows", rel_file, "high")

    # Add baseline env template if any application/infra stack was found and include_env is True
    if include_env and "env" not in signals and signals:
        _add_evidence(signals, "env", "baseline security defaults", "low")

    # Optionally include current host OS template
    if include_os:
        if sys.platform == "darwin" and "macos" not in signals:
            _add_evidence(signals, "macos", "host platform (macOS)", "low")
        elif sys.platform.startswith("win") and "windows" not in signals:
            _add_evidence(signals, "windows", "host platform (Windows)", "low")

    detected: list[DetectedStack] = []
    for name, (confidence, evidence) in signals.items():
        tpl = TEMPLATES[name]
        detected.append(
            DetectedStack(
                name=tpl.name,
                title=tpl.title,
                category=tpl.category,
                confidence=confidence,
                evidence=evidence,
            )
        )

    detected.sort(key=lambda s: (CATEGORY_ORDER.get(s.category, 999), s.name))
    return DetectionResult(root=base, stacks=detected, scanned_files=scanned_files)
