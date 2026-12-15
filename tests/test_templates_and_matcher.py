"""Tests for templates registry, alias resolution, and pure-Python .gitignore matcher."""

from __future__ import annotations

import textwrap

import pytest

from gitignore_gen.matcher import GitIgnoreMatcher, extract_active_rule_set
from gitignore_gen.templates import (
    TEMPLATES,
    get_template,
    list_templates,
    resolve_template_name,
    sort_template_names,
)


def test_resolve_template_aliases_and_unknown() -> None:
    assert resolve_template_name("py") == "python"
    assert resolve_template_name("TypeScript") == "node"
    assert resolve_template_name("next.js") == "nextjs"
    assert resolve_template_name("tf") == "terraform"
    assert resolve_template_name("jupyter") == "ml"
    assert resolve_template_name("idea") == "jetbrains"
    assert resolve_template_name("mac") == "macos"

    with pytest.raises(ValueError, match="Unknown template"):
        resolve_template_name("nonexistent_stack")


def test_list_templates_category_filter_and_ordering() -> None:
    all_tpls = list_templates()
    assert len(all_tpls) == len(TEMPLATES)
    ml_only = list_templates(category="ml")
    assert [t.name for t in ml_only] == ["ml"]
    assert get_template("rs").name == "rust"

    ordered = sort_template_names(["windows", "python", "nextjs", "uv", "python"])
    assert ordered == ["python", "nextjs", "uv", "windows"]


def test_matcher_handles_globs_directories_anchored_and_negations() -> None:
    text = textwrap.dedent(
        """\
        # Comment line
        *.pyc
        __pycache__/
        /root_only.txt
        .env
        .env.*
        !.env.example
        **/*.safetensors
        """
    )
    matcher = GitIgnoreMatcher.from_text(text)

    assert matcher.is_ignored("app/main.pyc")
    assert matcher.is_ignored("pkg/__pycache__/mod.cpython-312.pyc")
    assert matcher.is_ignored("pkg/__pycache__", is_dir=True)
    assert matcher.is_ignored("root_only.txt")
    assert not matcher.is_ignored("nested/root_only.txt")
    assert matcher.is_ignored(".env")
    assert matcher.is_ignored(".env.production")
    assert not matcher.is_ignored(".env.example")
    assert matcher.is_ignored("models/v1/weights.safetensors")
    assert not matcher.is_ignored("src/main.py")


def test_matcher_ignores_escaped_comments_and_trailing_spaces() -> None:
    rules = extract_active_rule_set("# comment\n  \n*.log   \n\\#literal\n!keep.log\n")
    assert rules == {"*.log", r"\#literal", "!keep.log"}

    matcher = GitIgnoreMatcher.from_text(r"\#important" + "\n")
    assert matcher.is_ignored("#important")
    assert not matcher.is_ignored("important")
