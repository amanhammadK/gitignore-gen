"""End-to-end CLI tests verifying subcommands, JSON/text output, and exit codes."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from gitignore_gen.cli import main


def test_cli_list_templates_text_and_json(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["list-templates"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "python" in out
    assert "nextjs" in out
    assert "terraform" in out

    rc_json = main(["list-templates", "--category", "infra", "--json"])
    assert rc_json == 0
    data = json.loads(capsys.readouterr().out)
    assert {item["name"] for item in data} == {"docker", "terraform"}

    rc_show = main(["list-templates", "--show", "py"])
    assert rc_show == 0
    show_out = capsys.readouterr().out
    assert "__pycache__/" in show_out


def test_cli_detect_json_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "Cargo.toml").write_text('[package]\nname = "demo"\n', encoding="utf-8")
    (tmp_path / "Dockerfile").write_text("FROM rust:1.80\n", encoding="utf-8")

    rc = main(["detect", str(tmp_path), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert "rust" in payload["templates"]
    assert "docker" in payload["templates"]


def test_cli_init_refuses_overwrite_without_force_and_supports_stdout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "app"\n', encoding="utf-8")

    # --stdout prints generated content without writing .gitignore
    rc_stdout = main(["init", str(tmp_path), "--stdout"])
    assert rc_stdout == 0
    stdout_content = capsys.readouterr().out
    assert "__pycache__/" in stdout_content
    assert not (tmp_path / ".gitignore").exists()

    # Normal init writes .gitignore
    rc_init = main(["init", str(tmp_path)])
    assert rc_init == 0
    assert (tmp_path / ".gitignore").exists()
    capsys.readouterr()

    # Second init without --force exits 1
    rc_conflict = main(["init", str(tmp_path)])
    assert rc_conflict == 1
    err = capsys.readouterr().err
    assert "already exists" in err

    # With --force succeeds
    rc_force = main(["init", str(tmp_path), "--force", "-t", "docker"])
    assert rc_force == 0
    assert ".docker/" in (tmp_path / ".gitignore").read_text(encoding="utf-8")


def test_cli_merge_preserves_custom_entries_and_creates_backup(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "go.mod").write_text("module example.com/app\n", encoding="utf-8")
    gi = tmp_path / ".gitignore"
    gi.write_text("# Custom user rule\nmy_secret_notes.txt\n", encoding="utf-8")

    rc = main(["merge", str(tmp_path), "--backup", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["changed"] is True
    assert "go" in payload["added_sections"]
    assert (tmp_path / ".gitignore.bak").exists()

    updated = gi.read_text(encoding="utf-8")
    assert "my_secret_notes.txt" in updated
    assert "coverage.out" in updated

    # Re-running merge reports changed=False
    rc2 = main(["merge", str(tmp_path), "--json"])
    assert rc2 == 0
    payload2 = json.loads(capsys.readouterr().out)
    assert payload2["changed"] is False


def test_cli_audit_exit_codes_and_fail_on_threshold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    subprocess.run(["git", "-C", str(tmp_path), "init"], check=True, capture_output=True)
    (tmp_path / ".DS_Store").write_bytes(b"junk")
    subprocess.run(
        ["git", "-C", str(tmp_path), "add", "-f", ".DS_Store"], check=True, capture_output=True
    )

    # Default --fail-on low exits 1 because .DS_Store is low severity
    rc_low = main(["audit", str(tmp_path), "--json"])
    assert rc_low == 1
    data = json.loads(capsys.readouterr().out)
    assert data["counts_by_severity"]["low"] == 1

    # --fail-on high exits 0 because only low findings exist
    rc_high = main(["audit", str(tmp_path), "--fail-on", "high"])
    assert rc_high == 0
    capsys.readouterr()

    # --fail-on none exits 0
    rc_none = main(["audit", str(tmp_path), "--fail-on", "none"])
    assert rc_none == 0


def test_cli_unknown_template_returns_exit_code_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = main(["init", str(tmp_path), "--no-detect", "-t", "does_not_exist"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "Unknown template" in err
