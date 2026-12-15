"""Pure-Python .gitignore rule parser and path matcher."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath


@dataclass(frozen=True)
class IgnoreRule:
    """A single compiled rule parsed from a .gitignore file."""

    raw: str
    pattern: str
    negated: bool
    dir_only: bool
    anchored: bool
    regex: re.Pattern[str]


def _strip_unescaped_trailing_spaces(line: str) -> str:
    """Remove trailing spaces unless escaped with a backslash, per gitignore spec."""
    line = line.rstrip("\r\n")
    idx = len(line)
    while idx > 0 and line[idx - 1] == " ":
        # Count preceding backslashes to see if this space is escaped
        backslashes = 0
        j = idx - 2
        while j >= 0 and line[j] == "\\":
            backslashes += 1
            j -= 1
        if backslashes % 2 == 1:
            break
        idx -= 1
    return line[:idx]


def _glob_to_regex(pattern: str) -> str:
    """Translate a gitignore glob pattern (without leading/trailing slashes) into regex."""
    out: list[str] = []
    i = 0
    n = len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "\\" and i + 1 < n:
            out.append(re.escape(pattern[i + 1]))
            i += 2
            continue
        if ch == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                # Handle **/ , /** , and /**/
                next_i = i + 2
                if next_i < n and pattern[next_i] == "/":
                    out.append("(?:.*/)?")
                    i = next_i + 1
                else:
                    out.append(".*")
                    i = next_i
            else:
                out.append("[^/]*")
                i += 1
            continue
        if ch == "?":
            out.append("[^/]")
            i += 1
            continue
        if ch == "[":
            j = i + 1
            if j < n and pattern[j] in ("!", "^"):
                j += 1
            if j < n and pattern[j] == "]":
                j += 1
            while j < n and pattern[j] != "]":
                j += 1
            if j >= n:
                out.append(re.escape("["))
                i += 1
            else:
                content = pattern[i + 1 : j]
                if content.startswith("!"):
                    content = "^" + content[1:]
                out.append(f"[{content}]")
                i = j + 1
            continue
        out.append(re.escape(ch))
        i += 1
    return "".join(out)


def compile_rule(raw_line: str) -> IgnoreRule | None:
    """Parse and compile a single .gitignore line into an IgnoreRule, or None if blank/comment."""
    stripped = _strip_unescaped_trailing_spaces(raw_line)
    if not stripped:
        return None
    if stripped.startswith("#"):
        return None

    negated = False
    pattern = stripped
    if pattern.startswith("!"):
        negated = True
        pattern = pattern[1:]
    elif pattern.startswith(r"\#") or pattern.startswith(r"\!"):
        pattern = pattern[1:]

    if not pattern:
        return None

    dir_only = pattern.endswith("/")
    if dir_only:
        pattern = pattern.rstrip("/")
        if not pattern:
            return None

    # A pattern is anchored if it begins with '/' or contains '/' anywhere in the middle.
    anchored = "/" in pattern
    if pattern.startswith("/"):
        pattern = pattern.lstrip("/")

    body = _glob_to_regex(pattern)
    regex_str = f"^{body}$" if anchored else f"^(?:.*/)?{body}$"

    return IgnoreRule(
        raw=stripped,
        pattern=pattern,
        negated=negated,
        dir_only=dir_only,
        anchored=anchored,
        regex=re.compile(regex_str),
    )


class GitIgnoreMatcher:
    """Evaluates relative POSIX paths against an ordered list of .gitignore rules."""

    def __init__(self, rules: list[IgnoreRule]) -> None:
        self.rules = rules

    @classmethod
    def from_text(cls, text: str) -> GitIgnoreMatcher:
        compiled: list[IgnoreRule] = []
        for line in text.splitlines():
            rule = compile_rule(line)
            if rule is not None:
                compiled.append(rule)
        return cls(compiled)

    def is_ignored(self, rel_path: str, is_dir: bool = False) -> bool:
        """Return True if rel_path (POSIX-style relative path) is ignored by these rules.

        Also checks parent directory prefixes because ignoring a directory ignores its contents.
        """
        norm = rel_path.replace("\\", "/").strip("/")
        if not norm:
            return False

        # Check parent directories first; in Git, if a parent dir is ignored, files inside are too.
        parts = PurePosixPath(norm).parts
        for depth in range(1, len(parts)):
            parent = "/".join(parts[:depth])
            if self._match_exact(parent, is_dir=True):
                return True

        return self._match_exact(norm, is_dir=is_dir)

    def _match_exact(self, norm_path: str, is_dir: bool) -> bool:
        ignored = False
        for rule in self.rules:
            if rule.dir_only and not is_dir:
                continue
            if rule.regex.match(norm_path):
                ignored = not rule.negated
        return ignored


def extract_active_rule_set(text: str) -> set[str]:
    """Return normalized active rule strings from existing .gitignore text for deduplication."""
    active: set[str] = set()
    for line in text.splitlines():
        cleaned = _strip_unescaped_trailing_spaces(line)
        if not cleaned or cleaned.startswith("#"):
            continue
        active.add(cleaned)
    return active
