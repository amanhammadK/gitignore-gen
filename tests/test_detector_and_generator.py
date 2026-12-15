"""Tests for repository stack detection, deduplicated generation, and safe merging."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from gitignore_gen.detector import detect_stacks
from gitignore_gen.generator import generate_gitignore, merge_gitignore


def test_detect_polyglot_python_uv_nextjs_docker_ml_repo(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\ndependencies = ["torch>=2.0", "transformers"]\n\n[tool.uv]\n',
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    (tmp_path / "Dockerfile").write_text("FROM python:3.12-slim\n", encoding="utf-8")
    (tmp_path / ".vscode").mkdir()
    (tmp_path / ".vscode" / "settings.json").write_text("{}", encoding="utf-8")

    web = tmp_path / "web"
    web.mkdir()
    (web / "package.json").write_text(
        json.dumps({"dependencies": {"next": "15.0.0", "react": "19.0.0"}}),
        encoding="utf-8",
    )
    (tmp_path / "infra").mkdir()
    (tmp_path / "infra" / "main.tf").write_text("terraform {}\n", encoding="utf-8")

    result = detect_stacks(tmp_path)
    names = set(result.template_names)

    assert {"python", "uv", "node", "nextjs", "docker", "terraform", "ml", "vscode", "env"} <= names
    assert result.scanned_files >= 5


def test_detect_rust_go_java_gradle_vite_and_malformed_package_json(tmp_path: Path) -> None:
    (tmp_path / "Cargo.toml").write_text('[package]\nname = "demo"\n', encoding="utf-8")
    (tmp_path / "go.mod").write_text("module example.com/demo\n", encoding="utf-8")
    (tmp_path / "build.gradle.kts").write_text("plugins {}\n", encoding="utf-8")
    (tmp_path / "vite.config.ts").write_text("export default {};\n", encoding="utf-8")
    # Malformed package.json should not crash detection
    (tmp_path / "package.json").write_text("{not valid json", encoding="utf-8")
    (tmp_path / ".DS_Store").write_bytes(b"\x00\x01\x02")
    (tmp_path / "Thumbs.db").write_bytes(b"\x00\x01")
    (tmp_path / ".idea").mkdir()

    result = detect_stacks(tmp_path)
    names = set(result.template_names)
    assert {
        "rust",
        "go",
        "java",
        "gradle",
        "node",
        "vite",
        "macos",
        "windows",
        "jetbrains",
    } <= names


def test_detect_respects_max_depth_and_missing_dir(tmp_path: Path) -> None:
    deep = tmp_path / "a" / "b" / "c"
    deep.mkdir(parents=True)
    (deep / "Cargo.toml").write_text('[package]\nname = "deep"\n', encoding="utf-8")

    shallow = detect_stacks(tmp_path, max_depth=1)
    assert "rust" not in shallow.template_names

    deeper = detect_stacks(tmp_path, max_depth=4)
    assert "rust" in deeper.template_names

    with pytest.raises(FileNotFoundError):
        detect_stacks(tmp_path / "does_not_exist")


def test_generate_gitignore_deduplicates_across_templates() -> None:
    # python, uv, poetry all contain .venv/; node and vite both contain dist/
    result = generate_gitignore(["python", "uv", "poetry", "node", "vite"])
    lines = [
        line.strip()
        for line in result.content.splitlines()
        if line.strip() and not line.startswith("#")
    ]

    assert len(lines) == len(set(lines))
    assert result.duplicates_removed >= 4
    assert "# === Python (python) ===" in result.content
    assert "# === Node.js / TypeScript (node) ===" in result.content
    assert "# === Vite (vite) ===" in result.content
    assert result.content.endswith("\n")


def test_generate_gitignore_exclude_filter() -> None:
    result = generate_gitignore(["python", "docker", "env"], exclude=["env"])
    assert "env" not in result.templates_used
    assert ".env" not in result.content.splitlines()
    assert "__pycache__/" in result.content.splitlines()


def test_merge_gitignore_preserves_custom_rules_and_is_idempotent() -> None:
    existing = "# Team custom rules\ninternal_cache/\n!.env\n__pycache__/\n"
    first = merge_gitignore(existing, ["python", "env"])

    assert first.changed is True
    # Custom lines preserved verbatim at the top
    assert first.content.startswith(existing.rstrip("\n"))
    # Already-present __pycache__/ is not duplicated
    assert first.content.count("__pycache__/") == 1
    # User explicitly negated !.env, so .env should NOT be re-added
    added_set = set(first.added_rules)
    assert ".env" not in added_set
    assert "*.py[cod]" in added_set
    assert ".venv/" in added_set

    # Running merge a second time must be a complete no-op
    second = merge_gitignore(first.content, ["python", "env"])
    assert second.changed is False
    assert second.added_rules == []
    assert second.content == first.content


def test_detect_poetry_and_requirements_ml_and_no_env(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[tool.poetry]\nname = 'mlapp'\n", encoding="utf-8")
    (tmp_path / "poetry.lock").write_text("# lock\n", encoding="utf-8")
    (tmp_path / "requirements-ml.txt").write_text(
        "scikit-learn==1.5.0\njupyterlab\n", encoding="utf-8"
    )

    res = detect_stacks(tmp_path, include_env=False)
    names = set(res.template_names)
    assert {"python", "poetry", "ml"} <= names
    assert "env" not in names


def test_merge_into_empty_content_creates_header_and_sections() -> None:
    res = merge_gitignore("", ["rust", "docker"])
    assert res.changed is True
    assert "# Generated by gitignore-gen" in res.content
    assert "/target/" in res.content
    assert ".docker/" in res.content
