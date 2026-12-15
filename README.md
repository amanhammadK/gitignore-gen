# gitignore-gen

Repo-aware `.gitignore` generator, stack detector, and tracked-file leak auditor for Python, JS/TS, Rust, Go, Java/Gradle, Docker, Terraform, and ML/AI repositories.

Pure Python 3.10+ standard library runtime with zero third-party dependencies.

## Architecture

```
  Repository Directory / Git Index
       |
       +--> detector.py   (walks tree, inspects manifests & deps -> detected stacks)
       |        |
       |        v
       +--> generator.py  (orders templates, deduplicates rules, merges preserving user lines)
       |        |
       |        v
       |    .gitignore    (section-commented, deterministic, idempotent)
       |
       +--> auditor.py    (scans `git ls-files -z` or filesystem + matcher.py coverage)
                |
                v
            Leak Report   (critical secrets, build artifacts, caches, model weights, fix cmds)
```

## Installation

Install directly from GitHub:

```bash
pip install git+https://github.com/amanhammadK/gitignore-gen.git
```

Or install locally for development:

```bash
git clone https://github.com/amanhammadK/gitignore-gen.git
cd gitignore-gen
pip install -e ".[dev]"
```

## Quick Start

### 1. Detect project stacks

```bash
gitignore-gen detect .
```

Sample output:

```text
Directory: /workspace/ai-platform
Scanned files: 42
Detected stacks (6):
  - node        [language  | high  ]  web/package.json, web/tsconfig.json
  - python      [language  | high  ]  pyproject.toml, uv.lock
  - nextjs      [framework | high  ]  web/package.json (dep: next)
  - uv          [tooling   | high  ]  uv.lock, pyproject.toml ([tool.uv])
  - docker      [infra     | high  ]  Dockerfile, docker-compose.yml
  - ml          [ml        | medium]  pyproject.toml (deps: torch, transformers)
  - env         [security  | low   ]  baseline security defaults

Recommended templates: node, python, nextjs, uv, docker, ml, env
```

### 2. Generate a deduplicated `.gitignore`

```bash
gitignore-gen init .
```

Write to stdout without modifying disk, or add explicit templates:

```bash
gitignore-gen init . --stdout
gitignore-gen init . -t terraform,macos,vscode --force
```

### 3. Safely merge into an existing `.gitignore`

Preserves every custom comment, negation pattern (`!.env.example`, `!important.cfg`), and user rule verbatim. Re-running `merge` is idempotent.

```bash
gitignore-gen merge . --backup
gitignore-gen merge . -t ml,docker --dry-run
```

Sample output:

```text
Merged 21 new rules into /workspace/ai-platform/.gitignore (sections added: ml, docker; 4 existing rules skipped)
```

### 4. Audit tracked files for leaked secrets, artifacts, and model weights

Scans `git ls-files -z` when inside a Git repository (falling back to the filesystem otherwise), collapses noisy artifact directories like `node_modules/` and `.next/`, checks `.gitignore` coverage, and prints exact `git rm --cached` remediation commands.

```bash
gitignore-gen audit .
gitignore-gen audit . --fail-on high --json
```

Sample output:

```text
Audit root: /workspace/ai-platform
Scan source: git-index (184 files)
Findings: 4 total (critical=1, high=2, medium=1, low=0)

[CRITICAL] .env (secret, 312 B, ignored)
           Reason: Sensitive secret or state file (.env)
           Action: git rm --cached ".env"
[HIGH    ] web/.next/ (artifact, 4.2 MB, 63 files, not-in-.gitignore)
           Reason: Next.js build output directory
           Action: git rm -r --cached "web/.next" (and add pattern to .gitignore)
[HIGH    ] weights/adapter.safetensors (model-weight, 18.6 MB, not-in-.gitignore)
           Reason: ML model weight or checkpoint (.safetensors)
           Action: git rm --cached "weights/adapter.safetensors" (and add pattern to .gitignore)
[MEDIUM  ] src/app/__pycache__/ (cache, 28.4 KB, 6 files, ignored)
           Reason: Python bytecode cache directory
           Action: git rm -r --cached "src/app/__pycache__"

Suggested merge command: gitignore-gen merge -t python,nextjs,ml,env
```

### 5. List or inspect built-in templates

```bash
gitignore-gen list-templates
gitignore-gen list-templates --category ml
gitignore-gen list-templates --show python
```

## CLI Reference

| Subcommand | Description | Key Flags |
| --- | --- | --- |
| `detect [path]` | Auto-detect project stacks and recommended templates | `--max-depth`, `--include-os`, `--no-env`, `--json` |
| `init [path]` | Generate a deduplicated, section-commented `.gitignore` | `-t/--templates`, `-e/--exclude`, `-o/--output`, `--no-detect`, `--force`, `--stdout`, `--dry-run`, `--json` |
| `merge [path]` | Safely append missing rules to an existing `.gitignore` preserving custom entries | `-t/--templates`, `-e/--exclude`, `-o/--output`, `--no-detect`, `--backup`, `--stdout`, `--dry-run`, `--json` |
| `audit [path]` | Audit `git ls-files` or filesystem for secrets, build directories, caches, and model weights | `--mode auto\|git\|fs`, `--max-size-mb`, `--fail-on low\|medium\|high\|critical\|none`, `--no-group`, `--json` |
| `list-templates` | List built-in templates or display all rules for one template | `--category`, `--show`, `--json` |

### Supported Built-In Templates

- **Languages:** `python` (`py`), `node` (`js`, `ts`), `rust` (`rs`, `cargo`), `go` (`golang`), `java` (`maven`)
- **Frameworks:** `nextjs` (`next`), `vite`
- **Tooling:** `uv`, `poetry`, `gradle`
- **Infrastructure:** `docker`, `terraform` (`tf`)
- **ML / AI:** `ml` (`ai`, `jupyter`, `pytorch`, `huggingface`)
- **Security:** `env` (`secrets`, `dotenv`)
- **Editors & OS:** `vscode`, `jetbrains` (`idea`, `pycharm`), `macos` (`mac`), `windows` (`win`)

### Exit Codes

- `0`: Command succeeded (or `audit` found no leaks meeting `--fail-on`).
- `1`: `audit` reported leaks meeting `--fail-on`, `init` refused to overwrite an existing `.gitignore` without `--force`, or an invalid template/path was supplied.
- `2`: Invalid CLI arguments.

## Development and Testing

```bash
ruff format --check src tests
ruff check src tests
pytest -q
```

## License

MIT License. Copyright (c) 2026 Aman Hammad.
