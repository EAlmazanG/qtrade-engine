import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from docs_check import documented_make_targets, ensure_agent_entrypoints, validate_markdown
from docs_suggest import get_changed_files, infer_change_types, load_change_impact


class MarkdownGuardrailsTest(TestCase):
    def test_checks_every_target_in_an_example(self) -> None:
        text = "Run " + chr(96) + "make lint typecheck test SCOPE=web FILES='a b'" + chr(96)
        self.assertEqual(documented_make_targets(text), {"lint", "typecheck", "test"})

    def test_reports_broken_links_and_unknown_commands(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "docs").mkdir()
            (root / "README.md").touch()
            file = Path("docs/topic.md")
            (root / file).write_text(
                "[Valid](../README.md#section) [Missing](missing.md) "
                "[External](https://example.invalid/example)\n\n"
                "make docs-check imaginary-target\n"
            )
            self.assertEqual(
                validate_markdown(root, file, {"docs-check"}),
                [
                    "docs/topic.md: unknown make target: imaginary-target",
                    "docs/topic.md: broken repository link: missing.md",
                ],
            )

    def test_claude_requires_an_import_and_copilot_a_link(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".github").mkdir()
            (root / "AGENTS.md").write_text("Common instructions\n")
            (root / "CLAUDE.md").write_text("Read AGENTS.md\n")
            copilot = root / ".github/copilot-instructions.md"
            copilot.write_text("Read AGENTS.md\n")

            self.assertEqual(len(ensure_agent_entrypoints(root)), 2)
            (root / "CLAUDE.md").write_text("@AGENTS.md\n")
            copilot.write_text("[Common rules](../AGENTS.md)\n")
            self.assertEqual(ensure_agent_entrypoints(root), [])


class ChangeRoutingTest(TestCase):
    def test_routes_only_the_relevant_research_app(self) -> None:
        manifest = load_change_impact()["change_types"]
        self.assertEqual(
            infer_change_types(["apps/research-api/src/app/module.py"], manifest),
            ["research_api"],
        )
        self.assertEqual(
            infer_change_types(["apps/research-web/src/app/page.tsx"], manifest),
            ["research_web"],
        )
        self.assertEqual(
            infer_change_types([".github/copilot-instructions.md"], manifest),
            ["agent_guidance"],
        )
        self.assertEqual(infer_change_types(["somewhere/CLAUDE.md"], manifest), [])

    def test_collects_staged_unstaged_and_untracked_paths(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*arguments: str) -> None:
                subprocess.run(
                    [
                        "git",
                        "-c",
                        "core.hooksPath=/dev/null",
                        "-c",
                        "commit.gpgSign=false",
                        *arguments,
                    ],
                    cwd=root,
                    check=True,
                    capture_output=True,
                )

            git("init", "-q", "--template=")
            (root / ".gitignore").write_text("ignored.md\n")
            (root / "old.md").touch()
            (root / "working.md").touch()
            git("add", ".")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                "commit",
                "-qm",
                "Fixture",
            )
            git("mv", "old.md", "staged.md")
            (root / "working.md").write_text("Unstaged\n")
            (root / "new guide.md").touch()
            (root / "ignored.md").touch()

            self.assertEqual(
                get_changed_files([], root),
                ["new guide.md", "old.md", "staged.md", "working.md"],
            )
