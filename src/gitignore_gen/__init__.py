"""gitignore-gen: Repo-aware .gitignore generator, stack detector, and tracked-file leak auditor."""

from __future__ import annotations

__version__ = "0.1.0"

from gitignore_gen.auditor import AuditFinding, AuditReport, audit_repository
from gitignore_gen.detector import DetectedStack, DetectionResult, detect_stacks
from gitignore_gen.generator import GenerateResult, MergeResult, generate_gitignore, merge_gitignore
from gitignore_gen.matcher import GitIgnoreMatcher
from gitignore_gen.templates import Template, get_template, list_templates, resolve_template_name

__all__ = [
    "AuditFinding",
    "AuditReport",
    "DetectedStack",
    "DetectionResult",
    "GenerateResult",
    "GitIgnoreMatcher",
    "MergeResult",
    "Template",
    "__version__",
    "audit_repository",
    "detect_stacks",
    "generate_gitignore",
    "get_template",
    "list_templates",
    "merge_gitignore",
    "resolve_template_name",
]
