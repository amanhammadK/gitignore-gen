"""Human-readable text and JSON formatters for CLI output."""

from __future__ import annotations

import json

from gitignore_gen.auditor import AuditReport
from gitignore_gen.detector import DetectionResult
from gitignore_gen.generator import GenerateResult, MergeResult
from gitignore_gen.templates import Template


def _format_bytes(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    if num_bytes < 1024 * 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.1f} MB"
    return f"{num_bytes / (1024 * 1024 * 1024):.2f} GB"


def format_detection_text(result: DetectionResult) -> str:
    lines = [
        f"Directory: {result.root}",
        f"Scanned files: {result.scanned_files}",
    ]
    if not result.stacks:
        lines.append("Detected stacks: none")
        return "\n".join(lines)

    lines.append(f"Detected stacks ({len(result.stacks)}):")
    for stack in result.stacks:
        evidence = ", ".join(stack.evidence[:4])
        lines.append(
            f"  - {stack.name:<11} [{stack.category:<9} | {stack.confidence:<6}]  {evidence}"
        )
    lines.append("")
    lines.append(f"Recommended templates: {', '.join(result.template_names)}")
    return "\n".join(lines)


def format_detection_json(result: DetectionResult) -> str:
    return json.dumps(result.to_dict(), indent=2)


def format_audit_text(report: AuditReport) -> str:
    counts = report.counts_by_severity
    lines = [
        f"Audit root: {report.root}",
        f"Scan source: {report.source} ({report.scanned_files} files)",
    ]
    if not report.findings:
        lines.append("Status: CLEAN (no tracked leaks or build artifacts detected)")
        return "\n".join(lines)

    lines.append(
        "Findings: "
        f"{len(report.findings)} total "
        f"(critical={counts['critical']}, high={counts['high']}, "
        f"medium={counts['medium']}, low={counts['low']})"
    )
    lines.append("")

    for finding in report.findings:
        size_str = _format_bytes(finding.total_bytes)
        count_part = f", {finding.file_count} files" if finding.file_count > 1 else ""
        cov_tag = "ignored" if finding.covered_by_gitignore else "not-in-.gitignore"
        lines.append(
            f"[{finding.severity.upper():<8}] {finding.path} "
            f"({finding.category}, {size_str}{count_part}, {cov_tag})"
        )
        lines.append(f"           Reason: {finding.reason}")
        lines.append(f"           Action: {finding.remediation}")

    if report.recommended_templates:
        lines.append("")
        lines.append(
            "Suggested merge command: "
            f"gitignore-gen merge -t {','.join(report.recommended_templates)}"
        )

    return "\n".join(lines)


def format_audit_json(report: AuditReport) -> str:
    return json.dumps(report.to_dict(), indent=2)


def format_templates_text(templates: list[Template]) -> str:
    if not templates:
        return "No templates matched."
    lines = [
        f"{'NAME':<12} {'CATEGORY':<10} {'RULES':>5}  {'ALIASES':<22} DESCRIPTION",
        f"{'-' * 12} {'-' * 10} {'-' * 5}  {'-' * 22} {'-' * 40}",
    ]
    for tpl in templates:
        aliases = ", ".join(tpl.aliases[:3]) if tpl.aliases else "-"
        row = (
            f"{tpl.name:<12} {tpl.category:<10} {len(tpl.rules):>5}  "
            f"{aliases:<22} {tpl.description}"
        )
        lines.append(row)
    return "\n".join(lines)


def format_templates_json(templates: list[Template]) -> str:
    payload = [
        {
            "name": t.name,
            "title": t.title,
            "category": t.category,
            "description": t.description,
            "aliases": list(t.aliases),
            "rule_count": len(t.rules),
            "rules": list(t.rules),
        }
        for t in templates
    ]
    return json.dumps(payload, indent=2)


def format_template_detail_text(tpl: Template) -> str:
    aliases = ", ".join(tpl.aliases) if tpl.aliases else "none"
    lines = [
        f"Template: {tpl.name} ({tpl.title})",
        f"Category: {tpl.category}",
        f"Aliases:  {aliases}",
        f"Summary:  {tpl.description}",
        f"Rules ({len(tpl.rules)}):",
        "",
        *tpl.rules,
    ]
    return "\n".join(lines)


def format_init_summary(result: GenerateResult, target_path: str, dry_run: bool) -> str:
    action = "Would write" if dry_run else "Wrote"
    return (
        f"{action} {target_path} "
        f"({result.total_rules} rules from {len(result.templates_used)} templates: "
        f"{', '.join(result.templates_used)}; "
        f"{result.duplicates_removed} duplicate rules removed)"
    )


def format_merge_summary(result: MergeResult, target_path: str, dry_run: bool) -> str:
    if not result.changed:
        return (
            f"No changes needed for {target_path} "
            f"({result.skipped_duplicates} rules already covered)"
        )
    action = "Would merge" if dry_run else "Merged"
    return (
        f"{action} {len(result.added_rules)} new rules into {target_path} "
        f"(sections added: {', '.join(result.added_sections)}; "
        f"{result.skipped_duplicates} existing rules skipped)"
    )
