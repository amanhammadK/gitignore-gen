"""Tracked-file and filesystem leak auditor for secrets, build artifacts, and model weights."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from gitignore_gen.matcher import GitIgnoreMatcher
from gitignore_gen.templates import sort_template_names

SEVERITY_RANK: dict[str, int] = {
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}

# Directory names whose contents should not be committed to git.
# Tuple: (severity, category, reason, recommended_template)
BAD_DIRECTORIES: dict[str, tuple[str, str, str, str]] = {
    "node_modules": (
        "high",
        "artifact",
        "Node.js dependency directory",
        "node",
    ),
    ".next": (
        "high",
        "artifact",
        "Next.js build output directory",
        "nextjs",
    ),
    ".venv": (
        "high",
        "artifact",
        "Python virtual environment directory",
        "python",
    ),
    "venv": (
        "high",
        "artifact",
        "Python virtual environment directory",
        "python",
    ),
    "__pycache__": (
        "medium",
        "cache",
        "Python bytecode cache directory",
        "python",
    ),
    ".pytest_cache": (
        "medium",
        "cache",
        "Pytest cache directory",
        "python",
    ),
    ".mypy_cache": (
        "medium",
        "cache",
        "Mypy type-checker cache directory",
        "python",
    ),
    ".ruff_cache": (
        "medium",
        "cache",
        "Ruff linter cache directory",
        "python",
    ),
    ".ipynb_checkpoints": (
        "medium",
        "cache",
        "Jupyter notebook checkpoint directory",
        "ml",
    ),
    ".gradle": (
        "medium",
        "cache",
        "Gradle build cache directory",
        "gradle",
    ),
    ".terraform": (
        "medium",
        "cache",
        "Terraform provider plugin directory",
        "terraform",
    ),
    ".vite": (
        "medium",
        "cache",
        "Vite pre-bundle cache directory",
        "vite",
    ),
    ".turbo": (
        "medium",
        "cache",
        "Turborepo cache directory",
        "node",
    ),
    "htmlcov": (
        "medium",
        "cache",
        "Coverage HTML report directory",
        "python",
    ),
    "wandb": (
        "medium",
        "cache",
        "Weights & Biases local run logs",
        "ml",
    ),
    "mlruns": (
        "medium",
        "cache",
        "MLflow local tracking directory",
        "ml",
    ),
    ".idea": (
        "low",
        "os-editor",
        "JetBrains IDE workspace directory",
        "jetbrains",
    ),
}

MODEL_WEIGHT_EXTS: frozenset[str] = frozenset(
    {
        ".safetensors",
        ".ckpt",
        ".gguf",
        ".pt",
        ".pth",
        ".onnx",
        ".h5",
        ".hdf5",
    }
)

SAFE_ENV_SUFFIXES: tuple[str, ...] = (
    ".example",
    ".sample",
    ".template",
    ".dist",
    ".schema",
)

SECRET_FILENAMES: frozenset[str] = frozenset(
    {
        ".env",
        "id_rsa",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        ".npmrc",
        ".pypirc",
        ".netrc",
        "credentials.json",
        "secrets.json",
        "terraform.tfstate",
    }
)

SECRET_EXTS: frozenset[str] = frozenset({".pem", ".key", ".p12", ".pfx", ".jks"})


@dataclass
class AuditFinding:
    """A single tracked or filesystem leak detected during audit."""

    path: str
    severity: str
    category: str
    reason: str
    recommended_template: str | None
    file_count: int
    total_bytes: int
    covered_by_gitignore: bool
    remediation: str

    def to_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "severity": self.severity,
            "category": self.category,
            "reason": self.reason,
            "recommended_template": self.recommended_template,
            "file_count": self.file_count,
            "total_bytes": self.total_bytes,
            "covered_by_gitignore": self.covered_by_gitignore,
            "remediation": self.remediation,
        }


@dataclass
class AuditReport:
    """Aggregated audit report for a repository or directory."""

    root: Path
    source: str
    scanned_files: int
    findings: list[AuditFinding]
    recommended_templates: list[str]

    @property
    def counts_by_severity(self) -> dict[str, int]:
        counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for item in self.findings:
            if item.severity in counts:
                counts[item.severity] += 1
        return counts

    def has_failure(self, fail_on: str) -> bool:
        """Return True if any finding meets or exceeds fail_on severity threshold."""
        if fail_on == "none":
            return False
        threshold = SEVERITY_RANK.get(fail_on, 1)
        return any(SEVERITY_RANK.get(f.severity, 0) >= threshold for f in self.findings)

    def to_dict(self) -> dict[str, object]:
        return {
            "root": str(self.root),
            "source": self.source,
            "scanned_files": self.scanned_files,
            "total_findings": len(self.findings),
            "counts_by_severity": self.counts_by_severity,
            "recommended_templates": list(self.recommended_templates),
            "findings": [f.to_dict() for f in self.findings],
        }


def _is_git_repo(root: Path) -> bool:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False
    return proc.returncode == 0 and proc.stdout.strip().lower() == "true"


def _list_git_tracked_files(root: Path) -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git ls-files failed: {err or 'unknown git error'}")
    raw_entries = proc.stdout.split(b"\x00")
    files: list[str] = []
    for entry in raw_entries:
        if not entry:
            continue
        files.append(entry.decode("utf-8", errors="replace").replace("\\", "/"))
    return files


def _list_filesystem_files(root: Path) -> list[str]:
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root, topdown=True):
        dirnames[:] = sorted(d for d in dirnames if d != ".git")
        current = Path(dirpath)
        rel_dir = "" if current == root else current.relative_to(root).as_posix()
        for fname in sorted(filenames):
            rel = fname if not rel_dir else f"{rel_dir}/{fname}"
            files.append(rel)
    return files


def _safe_file_size(root: Path, rel_path: str) -> int:
    try:
        return (root / Path(*PurePosixPath(rel_path).parts)).stat().st_size
    except OSError:
        return 0


def _match_bad_directory(parts: tuple[str, ...]) -> tuple[str, tuple[str, str, str, str]] | None:
    """Return (matched_dir_prefix, metadata) if any parent segment is a known artifact directory."""
    # Check Rust target/debug or target/release specifically before generic folders
    for idx in range(len(parts) - 2):
        if parts[idx] == "target" and parts[idx + 1] in {"debug", "release"}:
            prefix = "/".join(parts[: idx + 1]) + "/"
            return prefix, ("high", "artifact", "Rust Cargo build output directory", "rust")

    for idx, segment in enumerate(parts[:-1]):
        if segment in BAD_DIRECTORIES:
            prefix = "/".join(parts[: idx + 1]) + "/"
            return prefix, BAD_DIRECTORIES[segment]
    return None


def _classify_file(
    rel_path: str,
    size_bytes: int,
    max_size_bytes: int,
) -> tuple[str, str, str, str | None] | None:
    """Classify a single relative POSIX path, returning (severity, category, reason, template)."""
    p = PurePosixPath(rel_path)
    name = p.name
    lower = name.lower()
    suffix = p.suffix.lower()

    # 1. Secrets & credential leaks (excluding safe example/template variants)
    is_safe_example = lower.endswith(SAFE_ENV_SUFFIXES)
    if not is_safe_example:
        if lower in SECRET_FILENAMES:
            tpl = "terraform" if "tfstate" in lower else "env"
            return ("critical", "secret", f"Sensitive secret or state file ({name})", tpl)
        if lower.startswith(".env."):
            return ("critical", "secret", f"Local environment secret file ({name})", "env")
        if re.match(r".*\.tfstate(\..+)?$", lower):
            return ("critical", "secret", "Terraform state file may contain secrets", "terraform")
        if lower.endswith(".tfvars") or lower.endswith(".tfvars.json"):
            return ("critical", "secret", "Terraform variable values file", "terraform")
        if suffix in SECRET_EXTS:
            return ("critical", "secret", f"Private key or certificate material ({suffix})", "env")
        if re.match(r"^service[-_]?account.*\.json$", lower):
            return ("critical", "secret", "Cloud service account credentials file", "env")

    # 2. Model weights & ML checkpoints
    if suffix in MODEL_WEIGHT_EXTS:
        return ("high", "model-weight", f"ML model weight or checkpoint ({suffix})", "ml")

    # 3. Compiled / cache single files
    if suffix in {".pyc", ".pyo", ".pyd"}:
        return ("medium", "cache", f"Compiled Python bytecode ({suffix})", "python")
    if name == ".coverage" or re.match(r"^\.coverage\..+$", name):
        return ("medium", "cache", "Python coverage data file", "python")
    if suffix == ".tsbuildinfo":
        return ("medium", "cache", "TypeScript incremental build info", "node")
    if suffix == ".class":
        return ("medium", "cache", "Compiled Java bytecode (.class)", "java")

    # 4. OS & editor clutter
    if name == ".DS_Store" or name.startswith("._"):
        return ("low", "os-editor", "macOS Finder metadata file", "macos")
    if lower in {"thumbs.db", "desktop.ini"}:
        return ("low", "os-editor", "Windows Explorer metadata file", "windows")
    if suffix in {".swp", ".swo"}:
        return ("low", "os-editor", "Editor swap file", None)

    # 5. Oversized binary / file check
    if max_size_bytes > 0 and size_bytes >= max_size_bytes:
        mb = size_bytes / (1024 * 1024)
        return (
            "high",
            "large-file",
            f"Large file ({mb:.1f} MB exceeds {max_size_bytes / (1024 * 1024):.1f} MB limit)",
            None,
        )

    return None


def _build_remediation(path: str, is_dir: bool, source: str, covered: bool) -> str:
    target = path.rstrip("/")
    if source == "git-index":
        flag = "-r --cached" if is_dir else "--cached"
        cmd = f'git rm {flag} "{target}"'
        if not covered:
            return f"{cmd} (and add pattern to .gitignore)"
        return cmd
    if not covered:
        return f'Add "{path}" to .gitignore before committing'
    return "Already ignored by .gitignore; safe to delete locally if unneeded"


def audit_repository(
    root: str | Path,
    *,
    mode: str = "auto",
    max_size_mb: float = 10.0,
    group_dirs: bool = True,
) -> AuditReport:
    """Audit tracked files (git ls-files) or filesystem for secrets and build/ML leaks.

    Args:
        root: Repository or directory path to audit.
        mode: 'auto' (git ls-files if in a git repo else filesystem), 'git', or 'fs'.
        max_size_mb: Size threshold in MiB above which files are flagged as large-file leaks.
        group_dirs: Collapse multi-file artifact directories (e.g. node_modules/) into one finding.
    """
    base = Path(root).resolve()
    if not base.exists():
        raise FileNotFoundError(f"Directory does not exist: {base}")
    if not base.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {base}")
    if mode not in {"auto", "git", "fs"}:
        raise ValueError(f"Invalid audit mode '{mode}'. Choose from: auto, git, fs")

    in_git = _is_git_repo(base)
    if mode == "git":
        if not in_git:
            raise RuntimeError(f"Not a git repository: {base}")
        source = "git-index"
        paths = _list_git_tracked_files(base)
    elif mode == "fs":
        source = "filesystem"
        paths = _list_filesystem_files(base)
    else:
        if in_git:
            git_paths = _list_git_tracked_files(base)
            # Guard against unrelated ancestor repos (e.g. a ~/.git dotfiles repo):
            # if this directory has no .git of its own and 0 tracked files, scan filesystem.
            if git_paths or (base / ".git").exists():
                source = "git-index"
                paths = git_paths
            else:
                fs_paths = _list_filesystem_files(base)
                if fs_paths:
                    source = "filesystem"
                    paths = fs_paths
                else:
                    source = "git-index"
                    paths = []
        else:
            source = "filesystem"
            paths = _list_filesystem_files(base)

    gitignore_path = base / ".gitignore"
    matcher: GitIgnoreMatcher | None = None
    if gitignore_path.is_file():
        try:
            matcher = GitIgnoreMatcher.from_text(
                gitignore_path.read_text(encoding="utf-8", errors="replace")
            )
        except OSError:
            matcher = None

    max_size_bytes = int(max_size_mb * 1024 * 1024) if max_size_mb > 0 else 0

    dir_groups: dict[str, AuditFinding] = {}
    findings: list[AuditFinding] = []
    rec_templates: set[str] = set()

    for rel_path in paths:
        parts = PurePosixPath(rel_path).parts
        size_bytes = _safe_file_size(base, rel_path)

        bad_dir = _match_bad_directory(parts)
        if bad_dir is not None:
            prefix, (severity, category, reason, tpl) = bad_dir
            if tpl:
                rec_templates.add(tpl)
            if group_dirs:
                if prefix in dir_groups:
                    existing = dir_groups[prefix]
                    existing.file_count += 1
                    existing.total_bytes += size_bytes
                else:
                    covered = matcher.is_ignored(prefix, is_dir=True) if matcher else False
                    dir_groups[prefix] = AuditFinding(
                        path=prefix,
                        severity=severity,
                        category=category,
                        reason=reason,
                        recommended_template=tpl,
                        file_count=1,
                        total_bytes=size_bytes,
                        covered_by_gitignore=covered,
                        remediation=_build_remediation(prefix, True, source, covered),
                    )
                continue
            else:
                covered = matcher.is_ignored(rel_path, is_dir=False) if matcher else False
                findings.append(
                    AuditFinding(
                        path=rel_path,
                        severity=severity,
                        category=category,
                        reason=reason,
                        recommended_template=tpl,
                        file_count=1,
                        total_bytes=size_bytes,
                        covered_by_gitignore=covered,
                        remediation=_build_remediation(rel_path, False, source, covered),
                    )
                )
                continue

        classification = _classify_file(rel_path, size_bytes, max_size_bytes)
        if classification is None:
            continue
        severity, category, reason, tpl = classification
        if tpl:
            rec_templates.add(tpl)
        covered = matcher.is_ignored(rel_path, is_dir=False) if matcher else False
        findings.append(
            AuditFinding(
                path=rel_path,
                severity=severity,
                category=category,
                reason=reason,
                recommended_template=tpl,
                file_count=1,
                total_bytes=size_bytes,
                covered_by_gitignore=covered,
                remediation=_build_remediation(rel_path, False, source, covered),
            )
        )

    findings.extend(dir_groups.values())
    findings.sort(key=lambda f: (-SEVERITY_RANK.get(f.severity, 0), f.path))

    return AuditReport(
        root=base,
        source=source,
        scanned_files=len(paths),
        findings=findings,
        recommended_templates=sort_template_names(rec_templates),
    )
