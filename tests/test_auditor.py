"""Tests for git-index and filesystem leak auditing."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from gitignore_gen.auditor import audit_repository


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _init_git_repo(repo: Path) -> None:
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")


def test_audit_git_index_detects_secrets_artifacts_caches_weights_and_ignores_examples(
    tmp_path: Path,
) -> None:
    _init_git_repo(tmp_path)

    # Create a mix of clean files and leaked artifacts
    (tmp_path / ".gitignore").write_text(".env\nnode_modules/\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / ".env").write_text("API_KEY=secret123\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("API_KEY=changeme\n", encoding="utf-8")
    (tmp_path / "server.key").write_text("PRIVATE KEY\n", encoding="utf-8")
    (tmp_path / ".DS_Store").write_bytes(b"junk")

    (tmp_path / "node_modules" / "pkg").mkdir(parents=True)
    (tmp_path / "node_modules" / "pkg" / "a.js").write_text("1", encoding="utf-8")
    (tmp_path / "node_modules" / "pkg" / "b.js").write_text("2", encoding="utf-8")

    (tmp_path / "web" / ".next").mkdir(parents=True)
    (tmp_path / "web" / ".next" / "build-manifest.json").write_text("{}", encoding="utf-8")

    (tmp_path / "pkg" / "__pycache__").mkdir(parents=True)
    (tmp_path / "pkg" / "__pycache__" / "app.cpython-312.pyc").write_bytes(b"\x00\x01")

    (tmp_path / "weights").mkdir()
    (tmp_path / "weights" / "model.safetensors").write_bytes(b"\x00" * 64)

    # Force-add ignored files to simulate accidental tracking in git index
    _git(tmp_path, "add", "-f", ".")

    report = audit_repository(tmp_path, mode="git", group_dirs=True)
    assert report.source == "git-index"
    assert report.scanned_files >= 9

    by_path = {f.path: f for f in report.findings}
    assert ".env" in by_path
    assert by_path[".env"].severity == "critical"
    assert by_path[".env"].covered_by_gitignore is True
    assert 'git rm --cached ".env"' in by_path[".env"].remediation

    assert ".env.example" not in by_path
    assert "server.key" in by_path
    assert by_path["server.key"].severity == "critical"
    assert by_path["server.key"].covered_by_gitignore is False

    assert "node_modules/" in by_path
    assert by_path["node_modules/"].file_count == 2
    assert by_path["node_modules/"].severity == "high"
    assert "web/.next/" in by_path
    assert "pkg/__pycache__/" in by_path
    assert "weights/model.safetensors" in by_path
    assert by_path["weights/model.safetensors"].category == "model-weight"
    assert ".DS_Store" in by_path
    assert by_path[".DS_Store"].severity == "low"

    assert {"env", "node", "nextjs", "python", "ml", "macos"} <= set(report.recommended_templates)


def test_audit_filesystem_mode_and_large_file_threshold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    (tmp_path / "clean.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "huge.dat").write_bytes(b"0" * (2 * 1024 * 1024))

    # Not a git repo -> auto mode falls back cleanly to filesystem
    report = audit_repository(tmp_path, mode="auto", max_size_mb=1.0)
    assert report.source == "filesystem"
    assert len(report.findings) == 1
    assert report.findings[0].path == "huge.dat"
    assert report.findings[0].category == "large-file"
    assert report.findings[0].severity == "high"

    # Strict git mode on non-git directory raises RuntimeError
    with pytest.raises(RuntimeError, match="Not a git repository"):
        audit_repository(tmp_path, mode="git")


def test_audit_clean_git_repo_has_zero_findings(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "README.md").write_text("# Clean repo\n", encoding="utf-8")
    (tmp_path / "main.py").write_text("print('hi')\n", encoding="utf-8")
    _git(tmp_path, "add", ".")

    report = audit_repository(tmp_path)
    assert report.source == "git-index"
    assert report.findings == []
    assert report.has_failure("low") is False


def test_audit_no_group_reports_individual_paths(tmp_path: Path) -> None:
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "a.js").write_text("a", encoding="utf-8")
    (tmp_path / "node_modules" / "b.js").write_text("b", encoding="utf-8")

    report = audit_repository(tmp_path, mode="fs", group_dirs=False)
    paths = {f.path for f in report.findings}
    assert paths == {"node_modules/a.js", "node_modules/b.js"}


def test_audit_terraform_state_and_tfvars_respects_example_allowlist(tmp_path: Path) -> None:
    (tmp_path / "terraform.tfstate").write_text('{"version": 4}', encoding="utf-8")
    (tmp_path / "prod.tfvars").write_text('db_pass = "secret"', encoding="utf-8")
    (tmp_path / "prod.tfvars.example").write_text('db_pass = "changeme"', encoding="utf-8")

    report = audit_repository(tmp_path, mode="fs")
    by_path = {f.path: f for f in report.findings}
    assert "terraform.tfstate" in by_path
    assert by_path["terraform.tfstate"].severity == "critical"
    assert "prod.tfvars" in by_path
    assert by_path["prod.tfvars"].severity == "critical"
    assert "prod.tfvars.example" not in by_path
    assert "terraform" in report.recommended_templates
