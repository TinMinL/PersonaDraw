import json
from io import BytesIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_dist
import install_skill
import persona_files as pf

sys.path.insert(0, str(ROOT / "tests/voice/fixed"))
from prepare_inline import inline


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="龙 cat ")
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name).resolve()
        self.target = self.project / ".agents/skills/persona-draw"
        self.backup = self.project / ".persona-draw/agents/backup-0.4.24"
        with ZipFile(ROOT / "dist/persona-draw-skill-0.4.24.zip") as old:
            self.old = old.read("persona-draw/SKILL.md")
        self.assertEqual(pf.hashes({"SKILL.md": self.old}), pf.V024)

    def seed(self):
        self.target.mkdir(parents=True)
        (self.target / "SKILL.md").write_bytes(self.old)

    def cli(self, *args, host="codex", expect=0):
        p = subprocess.run([sys.executable, str(ROOT / "scripts/install_skill.py"),
                            host, str(self.project), *args], capture_output=True)
        self.assertEqual(p.returncode, expect, p.stderr)
        return p

    def test_five_hosts_entire_tree(self):
        for host in ("dsh", "agy", "gemini", "codex", "claude"):
            with self.subTest(host=host):
                self.cli(host=host)
                path = self.project / ".claude/skills/persona-draw" if host == "claude" else self.target
                self.assertEqual(pf.read_tree(path), pf.runtime())

    def test_linked_parent_is_allowed_but_project_leaf_is_not(self):
        real = self.project / "real"
        nested = real / "nested"
        nested.mkdir(parents=True)
        alias = self.project / "linked"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        self.project = alias
        self.cli(expect=1)
        self.project = alias / "nested"
        self.cli()
        self.assertEqual(pf.read_tree(nested / ".agents/skills/persona-draw"), pf.runtime())

    def test_build_output_parent_vs_leaf(self):
        real = self.project / "real"
        real.mkdir()
        alias = self.project / "linked"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        command = [sys.executable, str(ROOT / "scripts/build_dist.py"), "--output"]
        self.assertNotEqual(subprocess.run([*command, str(alias)], capture_output=True).returncode, 0)
        output = subprocess.run([*command, str(alias / "out")], capture_output=True)
        self.assertEqual(output.returncode, 0, output.stderr)
        self.assertEqual(len(list((real / "out").glob("*.zip"))), 2)

    def test_restored_with_leftover_backup(self):
        self.seed()
        self.backup.mkdir(parents=True)
        (self.backup / "SKILL.md").write_bytes(self.old)
        for mode in ("--upgrade", "--rollback"):
            with self.subTest(mode=mode):
                result = self.cli(mode, expect=1)
                self.assertIn(b"move", result.stderr)
                self.assertNotIn(b"use --rollback", result.stderr)
                self.assertEqual(pf.hashes(pf.read_tree(self.target)), pf.V024)
                self.assertEqual(pf.hashes(pf.read_tree(self.backup)), pf.V024)

    def test_dry_run_never_writes(self):
        self.cli("--dry-run")
        self.assertEqual(list(self.project.iterdir()), [])
        self.seed()
        self.cli("--upgrade", "--dry-run")
        self.assertFalse(self.backup.parent.exists())
        self.assertEqual(pf.hashes(pf.read_tree(self.target)), pf.V024)

    def test_upgrade_and_restore(self):
        self.seed()
        rules = [self.project / n for n in ("AGENTS.md", "GEMINI.md")]
        for p in rules:
            p.write_bytes(b"local")
        self.cli(expect=1)
        self.cli("--upgrade")
        self.assertEqual(pf.read_tree(self.target), pf.runtime())
        self.assertEqual(pf.hashes(pf.read_tree(self.backup)), pf.V024)
        self.cli("--rollback")
        self.assertEqual(pf.hashes(pf.read_tree(self.target)), pf.V024)
        self.assertTrue(all(p.read_bytes() == b"local" for p in rules))

    def test_refuse_partial_custom_extra_or_empty(self):
        self.cli()
        cat = self.target / "references/personas/cat.md"
        cat.unlink()
        self.cli(expect=1)
        self.assertFalse(cat.exists())
        cat.write_bytes(b"local")
        self.cli("--upgrade", expect=1)
        self.assertEqual(cat.read_bytes(), b"local")
        cat.write_bytes(pf.runtime()["references/personas/cat.md"])
        extra = self.target / "private"
        extra.mkdir()
        self.cli(expect=1)
        (extra / "extra.md").write_bytes(b"custom")
        self.cli(expect=1)
        self.assertEqual((extra / "extra.md").read_bytes(), b"custom")

    def test_refuse_unknown_upgrade_and_modified_rollback(self):
        self.seed()
        entry = self.target / "SKILL.md"
        entry.write_bytes(self.old + b"custom")
        self.cli("--upgrade", expect=1)
        self.assertFalse(self.backup.exists())
        entry.write_bytes(self.old)
        self.cli("--upgrade")
        entry.write_bytes(b"new custom")
        self.cli("--rollback", expect=1)
        self.assertEqual(entry.read_bytes(), b"new custom")

    def test_interrupted_upgrade(self):
        self.seed()
        self.backup.parent.mkdir(parents=True)
        self.target.rename(self.backup)
        self.cli(expect=1)
        self.cli("--rollback")
        self.assertEqual(pf.hashes(pf.read_tree(self.target)), pf.V024)

    def test_tampered_backup(self):
        self.seed()
        self.cli("--upgrade")
        (self.backup / "SKILL.md").write_bytes(b"bad")
        self.cli("--rollback", expect=1)
        self.assertEqual(pf.read_tree(self.target), pf.runtime())

    def test_verify_failure_restores_old_tree(self):
        self.seed()
        verify = install_skill.verify

        def fail_after_move(path, expected):
            if path == self.target and expected != pf.V024:
                raise ValueError("injected verification failure")
            verify(path, expected)

        with patch.object(install_skill, "verify", side_effect=fail_after_move):
            with self.assertRaisesRegex(ValueError, "injected"):
                install_skill.install("codex", self.project, upgrade=True)
        self.assertEqual(pf.hashes(pf.read_tree(self.target)), pf.V024)

    def test_shadow_even_when_already_installed(self):
        self.cli()
        for base in (".agent", ".dsh", ".gemini"):
            other = self.project / base / "skills/persona-draw"
            other.mkdir(parents=True)
            self.cli(expect=1)
            other.rmdir()

    def test_links_in_project_and_installed_tree(self):
        real = self.project / "elsewhere"
        real.mkdir()
        alias = self.project / ".agents"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        self.cli(expect=1)
        self.assertEqual(list(real.iterdir()), [])
        alias.unlink()
        self.cli()
        cat = self.target / "references/personas/cat.md"
        cat.unlink()
        cat.symlink_to(pf.SOURCE / "references/personas/cat.md")
        self.cli(expect=1)
        self.assertTrue(cat.is_symlink())


class PackageTests(unittest.TestCase):
    def test_archives_and_reproducibility(self):
        packages = dict(build_dist.packages())
        self.assertEqual(packages, dict(build_dist.packages()))
        self.assertEqual(len(packages), 2)
        for name, data in packages.items():
            with ZipFile(BytesIO(data)) as archive:
                plugin = "-skill-" not in name
                prefix = "skills/persona-draw/" if plugin else "persona-draw/"
                expected = {prefix + member for member in pf.RUNTIME}
                if plugin:
                    expected.update(pf.MANIFESTS)
                self.assertEqual(set(archive.namelist()), expected)
                for member, content in pf.runtime().items():
                    self.assertEqual(content, archive.read(prefix + member))

    def test_missing_source_is_not_packaged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "SKILL.md").write_bytes(b"only")
            with patch.object(pf, "SOURCE", root), self.assertRaises(ValueError):
                dict(build_dist.packages())

    def test_invalid_skill_metadata_blocks_packages(self):
        for field, value in (("name", "wrong-name"), ("description", '"默认暗抽"'),
                             ("description", '""'), ("description", '"默认\\u6697抽"')):
            with self.subTest(field=field, value=value):
                files = pf.runtime()
                lines = files["SKILL.md"].decode().splitlines()
                lines[1 if field == "name" else 2] = f"{field}: {value}"
                files["SKILL.md"] = "\n".join(lines).encode()
                with patch.object(pf, "read_tree", return_value=files), self.assertRaises(ValueError):
                    dict(build_dist.packages())

    def test_literal_resource_paths(self):
        for path in ("references%2Fpersonas%2Fcat.md", "references/personas/cat.md?foo=1"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                pf.validate_links({**pf.runtime(), "SKILL.md": f"[x]({path})".encode()})

    def test_link_closure(self):
        for link in ("[bad](missing.md)", "![bad](../docs/a.md)", "[bad](%2e%2e/tests/a.md)",
                     "[bad](/tmp/local)", "[bad](file:///tmp/x)", "[bad][id]", "[id]: ../README.md"):
            with self.subTest(link=link), self.assertRaises(ValueError):
                pf.validate_links({"SKILL.md": link.encode()})

    def test_archive_rejects_paths_and_duplicates(self):
        for names in (("../outside",), ("a", "A"), ("a\\b",)):
            with self.subTest(names=names), self.assertRaises(ValueError):
                build_dist.archive({n: b"x" for n in names}, "skill/", {})

    def test_inline_experiment_is_isolated(self):
        files = inline()
        entry = files["SKILL.md"].decode()
        self.assertLessEqual(len(entry) + 100, 2300)
        for role in ("cat", "dragon"):
            path = f"references/personas/{role}.md"
            self.assertNotIn(path, files)
            self.assertNotIn(path, entry)
            self.assertIn(path, pf.runtime())
        self.assertEqual(len(files), 6)

    def test_entry_and_control_budget(self):
        files = pf.runtime()
        entry = files["SKILL.md"].decode()
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        prompts = [line[2:] for line in readme.splitlines() if line.startswith("> ")]
        self.assertEqual(len(prompts), 1)
        self.assertLessEqual(len(prompts[0]), 100)
        self.assertNotIn("暗抽", prompts[0])
        self.assertTrue(entry.startswith("---\nname: persona-draw\ndescription: "))
        self.assertLessEqual(len(entry), 1500)
        for name in pf.RUNTIME[1:]:
            self.assertIn(f"({name})", entry)
            if name.startswith("references/personas/"):
                self.assertLessEqual(len(files[name].decode()), 700)
        styles = files["references/temperaments.md"].decode().splitlines()
        self.assertEqual(len({line.split("：")[0] for line in styles if line.startswith("- ")}), 28)
        cases = json.loads((ROOT / "tests/voice/fixed/cases.json").read_bytes())
        self.assertEqual(cases["skill_sha256"], pf.V024["SKILL.md"])
        self.assertEqual(sum(c[2] for c in cases["cases"]) * 2, 24)


if __name__ == "__main__":
    unittest.main()
