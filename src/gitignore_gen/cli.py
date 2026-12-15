"""Command-line interface for gitignore-gen."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path

from gitignore_gen import __version__
from gitignore_gen.auditor import audit_repository
from gitignore_gen.detector import detect_stacks
from gitignore_gen.formatter import (
    format_audit_json,
    format_audit_text,
    format_detection_json,
    format_detection_text,
    format_init_summary,
    format_merge_summary,
    format_template_detail_text,
    format_templates_json,
    format_templates_text,
)
from gitignore_gen.generator import generate_gitignore, merge_gitignore
from gitignore_gen.templates import get_template, list_templates


def _parse_csv_args(values: list[str] | None) -> list[str]:
    if not values:
        return []
    parsed: list[str] = []
    for item in values:
        for piece in item.split(","):
            cleaned = piece.strip()
            if cleaned:
                parsed.append(cleaned)
    return parsed


def _resolve_requested_templates(
    root: Path,
    explicit_templates: list[str],
    *,
    no_detect: bool,
    max_depth: int,
    include_os: bool,
    include_env: bool,
) -> list[str]:
    templates: list[str] = []
    if not no_detect:
        detection = detect_stacks(
            root,
            max_depth=max_depth,
            include_os=include_os,
            include_env=include_env,
        )
        templates.extend(detection.template_names)
    templates.extend(explicit_templates)
    return templates


def _cmd_detect(args: argparse.Namespace) -> int:
    result = detect_stacks(
        args.path,
        max_depth=args.max_depth,
        include_os=args.include_os,
        include_env=not args.no_env,
    )
    if args.json:
        print(format_detection_json(result))
    else:
        print(format_detection_text(result))
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.path).resolve()
    explicit = _parse_csv_args(args.templates)
    excluded = _parse_csv_args(args.exclude)

    selected = _resolve_requested_templates(
        root,
        explicit,
        no_detect=args.no_detect,
        max_depth=args.max_depth,
        include_os=args.include_os,
        include_env=not args.no_env,
    )
    if not selected:
        print(
            "Error: no stacks detected and no templates specified. "
            "Pass --templates (e.g. -t python,node) or inspect available templates with "
            "'gitignore-gen list-templates'.",
            file=sys.stderr,
        )
        return 1

    result = generate_gitignore(selected, exclude=excluded)
    if not result.templates_used:
        print("Error: all selected templates were excluded.", file=sys.stderr)
        return 1

    if args.stdout:
        sys.stdout.write(result.content)
        return 0

    output_path = Path(args.output) if args.output else root / ".gitignore"
    if output_path.exists() and not args.force and not args.dry_run:
        print(
            f"Error: {output_path} already exists. "
            "Use 'gitignore-gen merge' to preserve custom rules, or pass --force to overwrite.",
            file=sys.stderr,
        )
        return 1

    if not args.dry_run:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(result.content, encoding="utf-8", newline="\n")

    if args.json:
        payload = {
            **result.to_dict(),
            "output": str(output_path),
            "dry_run": args.dry_run,
        }
        print(json.dumps(payload, indent=2))
    else:
        print(format_init_summary(result, str(output_path), args.dry_run))
    return 0


def _cmd_merge(args: argparse.Namespace) -> int:
    root = Path(args.path).resolve()
    explicit = _parse_csv_args(args.templates)
    excluded = _parse_csv_args(args.exclude)

    selected = _resolve_requested_templates(
        root,
        explicit,
        no_detect=args.no_detect,
        max_depth=args.max_depth,
        include_os=args.include_os,
        include_env=not args.no_env,
    )
    if not selected:
        print(
            "Error: no stacks detected and no templates specified. "
            "Pass --templates (e.g. -t python,docker).",
            file=sys.stderr,
        )
        return 1

    output_path = Path(args.output) if args.output else root / ".gitignore"
    existing_content = (
        output_path.read_text(encoding="utf-8", errors="replace") if output_path.exists() else ""
    )

    result = merge_gitignore(existing_content, selected, exclude=excluded)

    if args.stdout:
        sys.stdout.write(result.content)
        return 0

    if result.changed and not args.dry_run:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if args.backup and output_path.exists():
            backup_path = output_path.with_name(output_path.name + ".bak")
            shutil.copy2(output_path, backup_path)
        output_path.write_text(result.content, encoding="utf-8", newline="\n")

    if args.json:
        payload = {
            **result.to_dict(),
            "output": str(output_path),
            "dry_run": args.dry_run,
        }
        print(json.dumps(payload, indent=2))
    else:
        print(format_merge_summary(result, str(output_path), args.dry_run))
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    report = audit_repository(
        args.path,
        mode=args.mode,
        max_size_mb=args.max_size_mb,
        group_dirs=not args.no_group,
    )
    if args.json:
        print(format_audit_json(report))
    else:
        print(format_audit_text(report))

    if report.has_failure(args.fail_on):
        return 1
    return 0


def _cmd_list_templates(args: argparse.Namespace) -> int:
    if args.show:
        tpl = get_template(args.show)
        if args.json:
            print(format_templates_json([tpl]))
        else:
            print(format_template_detail_text(tpl))
        return 0

    items = list_templates(category=args.category)
    if args.json:
        print(format_templates_json(items))
    else:
        print(format_templates_text(items))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gitignore-gen",
        description=(
            "Repo-aware .gitignore generator, stack detector, and tracked-file leak auditor."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # detect
    p_detect = subparsers.add_parser(
        "detect",
        help="Auto-detect project stacks and recommended .gitignore templates",
    )
    p_detect.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Repository directory to scan (default: current directory)",
    )
    p_detect.add_argument(
        "--max-depth",
        type=int,
        default=4,
        help="Maximum subdirectory scan depth (default: 4)",
    )
    p_detect.add_argument(
        "--include-os",
        action="store_true",
        help="Include current host OS template even if no OS artifacts are present",
    )
    p_detect.add_argument(
        "--no-env",
        action="store_true",
        help="Do not automatically include baseline secrets/env template",
    )
    p_detect.add_argument("--json", action="store_true", help="Output result as JSON")
    p_detect.set_defaults(func=_cmd_detect)

    # init
    p_init = subparsers.add_parser(
        "init",
        help="Generate a deduplicated, section-commented .gitignore",
    )
    p_init.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Repository directory to scan and write into (default: current directory)",
    )
    p_init.add_argument(
        "-t",
        "--templates",
        action="append",
        help="Additional templates (comma-separated or repeated, e.g. -t python,docker)",
    )
    p_init.add_argument(
        "-e",
        "--exclude",
        action="append",
        help="Templates to exclude (comma-separated or repeated)",
    )
    p_init.add_argument(
        "-o",
        "--output",
        help="Custom output file path (default: <path>/.gitignore)",
    )
    p_init.add_argument(
        "--no-detect",
        action="store_true",
        help="Skip auto-detection and only use --templates",
    )
    p_init.add_argument(
        "--max-depth",
        type=int,
        default=4,
        help="Maximum subdirectory scan depth (default: 4)",
    )
    p_init.add_argument(
        "--include-os",
        action="store_true",
        help="Include current host OS template",
    )
    p_init.add_argument(
        "--no-env",
        action="store_true",
        help="Do not automatically include baseline secrets/env template",
    )
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing .gitignore file",
    )
    p_init.add_argument(
        "--stdout",
        action="store_true",
        help="Print generated .gitignore content to stdout without writing a file",
    )
    p_init.add_argument(
        "--dry-run",
        action="store_true",
        help="Show summary without modifying files on disk",
    )
    p_init.add_argument("--json", action="store_true", help="Output summary as JSON")
    p_init.set_defaults(func=_cmd_init)

    # merge
    p_merge = subparsers.add_parser(
        "merge",
        help="Safely merge missing rules into an existing .gitignore preserving custom entries",
    )
    p_merge.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Repository directory to scan (default: current directory)",
    )
    p_merge.add_argument(
        "-t",
        "--templates",
        action="append",
        help="Additional templates to merge (comma-separated or repeated)",
    )
    p_merge.add_argument(
        "-e",
        "--exclude",
        action="append",
        help="Templates to exclude (comma-separated or repeated)",
    )
    p_merge.add_argument(
        "-o",
        "--output",
        help="Target .gitignore file path (default: <path>/.gitignore)",
    )
    p_merge.add_argument(
        "--no-detect",
        action="store_true",
        help="Skip auto-detection and only merge --templates",
    )
    p_merge.add_argument(
        "--max-depth",
        type=int,
        default=4,
        help="Maximum subdirectory scan depth (default: 4)",
    )
    p_merge.add_argument(
        "--include-os",
        action="store_true",
        help="Include current host OS template",
    )
    p_merge.add_argument(
        "--no-env",
        action="store_true",
        help="Do not automatically include baseline secrets/env template",
    )
    p_merge.add_argument(
        "--backup",
        action="store_true",
        help="Create a .gitignore.bak backup before modifying an existing file",
    )
    p_merge.add_argument(
        "--stdout",
        action="store_true",
        help="Print merged .gitignore content to stdout without writing a file",
    )
    p_merge.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview merge summary without writing changes",
    )
    p_merge.add_argument("--json", action="store_true", help="Output merge summary as JSON")
    p_merge.set_defaults(func=_cmd_merge)

    # audit
    p_audit = subparsers.add_parser(
        "audit",
        help="Audit git-tracked files or filesystem for secrets, artifacts, and model weights",
    )
    p_audit.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Repository or directory to audit (default: current directory)",
    )
    p_audit.add_argument(
        "--mode",
        choices=("auto", "git", "fs"),
        default="auto",
        help="Scan source: git ls-files when available (auto), strict git, or filesystem (fs)",
    )
    p_audit.add_argument(
        "--max-size-mb",
        type=float,
        default=10.0,
        help="Flag tracked files at or above this size in MiB (default: 10.0; 0 disables)",
    )
    p_audit.add_argument(
        "--fail-on",
        choices=("low", "medium", "high", "critical", "none"),
        default="low",
        help="Exit with code 1 if findings meet or exceed this severity (default: low)",
    )
    p_audit.add_argument(
        "--no-group",
        action="store_true",
        help="Report every leaked file individually instead of grouping artifact directories",
    )
    p_audit.add_argument("--json", action="store_true", help="Output audit report as JSON")
    p_audit.set_defaults(func=_cmd_audit)

    # list-templates
    p_list = subparsers.add_parser(
        "list-templates",
        help="List built-in .gitignore templates or inspect a specific template's rules",
    )
    p_list.add_argument(
        "--category",
        help=(
            "Filter templates by category "
            "(language, framework, tooling, infra, ml, security, editor, os)"
        ),
    )
    p_list.add_argument(
        "--show",
        help="Display all rules for a specific template name or alias",
    )
    p_list.add_argument("--json", action="store_true", help="Output templates as JSON")
    p_list.set_defaults(func=_cmd_list_templates)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ValueError, FileNotFoundError, NotADirectoryError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
