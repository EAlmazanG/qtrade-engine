from __future__ import annotations

import json
import re
import shlex
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

REPO_ROOT = Path(__file__).resolve().parent.parent
MAKEFILE_PATH = REPO_ROOT / "Makefile"
CHANGE_IMPACT_PATH = REPO_ROOT / "docs/change-impact.json"

REQUIRED_COMMANDS = {
    "README.md": {
        "doctor",
        "setup",
        "dev-up",
        "dev-down",
        "reference",
        "ops-config",
        "compose-check",
        "docs-check",
        "docs-suggest",
        "quick-check",
        "ci",
    },
    "apps/research-api/AGENTS.md": {
        "api-lint",
        "api-format",
        "api-typecheck",
        "api-test",
        "api-migrate",
    },
    "apps/research-web/AGENTS.md": {"web-lint", "web-format", "web-typecheck", "web-test"},
}
MAKE_TARGET_PATTERN = re.compile(r"^([A-Za-z0-9_.-]+):", re.MULTILINE)
MAKE_EXAMPLE_PATTERN = re.compile(r"(?:`|^\s*)(make [^`\n]+)", re.MULTILINE)
LINK_PATTERN = re.compile(r"\]\((?:<([^>\n]+)>|([^\s()]+))\)")


def repository_markdown() -> list[Path]:
    paths = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", "*.md"],
        cwd=REPO_ROOT,
    )
    return sorted(
        {Path(item.decode(errors="surrogateescape")) for item in paths.split(b"\0") if item}
    )


def documented_make_targets(content: str) -> set[str]:
    targets = set()
    for command in MAKE_EXAMPLE_PATTERN.findall(content):
        for argument in shlex.split(command)[1:]:
            if argument.startswith("-") or "=" in argument:
                continue
            targets.add(argument)
    return targets


def validate_markdown(root: Path, file: Path, make_targets: set[str]) -> list[str]:
    document = (root / file).resolve()
    if not document.is_relative_to(root.resolve()):
        return [f"{file}: Markdown file resolves outside the repository"]
    content = document.read_text()
    errors = []
    try:
        targets = documented_make_targets(content)
    except ValueError as error:
        errors.append(f"{file}: invalid make command: {error}")
    else:
        for target in sorted(targets - make_targets):
            errors.append(f"{file}: unknown make target: {target}")
        for target in sorted(REQUIRED_COMMANDS.get(file.as_posix(), set()) - targets):
            errors.append(f"{file}: missing documented command: make {target}")

    for bracketed, plain in LINK_PATTERN.findall(content):
        link = bracketed or plain
        url = urlsplit(link)
        if url.scheme or url.netloc or not url.path:
            continue
        path = unquote(url.path)
        candidate = (
            (root if path.startswith("/") else root / file.parent) / path.lstrip("/")
        ).resolve()
        if not candidate.is_relative_to(root.resolve()) or not candidate.exists():
            errors.append(f"{file}: broken repository link: {link}")
    return errors


def ensure_agent_entrypoints(root: Path) -> list[str]:
    errors = []
    canonical = root / "AGENTS.md"
    claude = root / "CLAUDE.md"
    copilot = root / ".github/copilot-instructions.md"

    if not canonical.is_file() or not canonical.read_text().strip():
        errors.append("AGENTS.md: missing canonical guidance")
    if not claude.is_file() or "@AGENTS.md" not in claude.read_text().splitlines():
        errors.append("CLAUDE.md: add @AGENTS.md as an explicit import")
    if not copilot.is_file() or not any(
        plain == "../AGENTS.md" or bracketed == "../AGENTS.md"
        for bracketed, plain in LINK_PATTERN.findall(copilot.read_text())
    ):
        errors.append(".github/copilot-instructions.md: link to ../AGENTS.md")
    return errors


def ensure_change_impact_manifest(make_targets: set[str]) -> list[str]:
    errors: list[str] = []

    if not CHANGE_IMPACT_PATH.exists():
        return ["Missing change-impact manifest: docs/change-impact.json"]

    try:
        data = json.loads(CHANGE_IMPACT_PATH.read_text())
    except json.JSONDecodeError as exc:
        return [f"Invalid JSON in docs/change-impact.json: {exc}"]

    if not isinstance(data, dict):
        return ["docs/change-impact.json must contain a top-level object"]

    if data.get("version") != 1:
        errors.append("docs/change-impact.json must declare version 1")

    change_types = data.get("change_types")
    if not isinstance(change_types, dict) or not change_types:
        return errors + ["docs/change-impact.json must define a non-empty change_types object"]

    for change_name, payload in change_types.items():
        if not isinstance(payload, dict):
            errors.append(f"change_types.{change_name} must be an object")
            continue

        for key in ("review_context", "update_docs", "run_checks"):
            value = payload.get(key)
            if not isinstance(value, list):
                errors.append(f"change_types.{change_name}.{key} must be an array")
                continue

            for item in value:
                if not isinstance(item, str) or not item:
                    errors.append(f"change_types.{change_name}.{key} contains an invalid value")
                    continue

                if key == "run_checks":
                    if item not in make_targets:
                        errors.append(
                            f"change_types.{change_name}.run_checks "
                            f"references missing make target: {item}"
                        )
                    continue

                candidate = REPO_ROOT / item
                if not candidate.exists():
                    errors.append(
                        f"change_types.{change_name}.{key} references missing path: {item}"
                    )

        match_paths = payload.get("match_paths")
        if match_paths is not None:
            if not isinstance(match_paths, list):
                errors.append(f"change_types.{change_name}.match_paths must be an array")
            else:
                for item in match_paths:
                    if not isinstance(item, str) or not item:
                        errors.append(
                            f"change_types.{change_name}.match_paths contains an invalid value"
                        )

    return errors


def main() -> int:
    make_targets = set(MAKE_TARGET_PATTERN.findall(MAKEFILE_PATH.read_text()))
    files = repository_markdown()
    errors = [
        *ensure_agent_entrypoints(REPO_ROOT),
        *ensure_change_impact_manifest(make_targets),
    ]
    for required in REQUIRED_COMMANDS:
        if not (REPO_ROOT / required).is_file():
            errors.append(f"{required}: missing command guide")
    checked = 0
    for file in files:
        if (REPO_ROOT / file).is_file():
            errors.extend(validate_markdown(REPO_ROOT, file, make_targets))
            checked += 1

    if errors:
        for error in errors:
            print(error)
        return 1

    print(f"Documentation guardrails passed ({checked} Markdown files).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
