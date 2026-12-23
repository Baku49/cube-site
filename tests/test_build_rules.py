"""公開ルールの対象範囲・原稿の固定・サマリーの共通描画を検証する。"""

import contextlib
import hashlib
import importlib.util
import io
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_rules


COMMIT = "a" * 40
UPDATED = "2026年12月23日"
SUMMARY = """## 対戦

- 新しいルール 16

## 指定

- 伝説のクリーチャー

## 固有色

新しい本文

## 特殊指定

### 共闘

説明1

### トレードマーク

説明2

### 背景

説明3
"""


class BuildRulesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="test-cube-rules-")
        self.addCleanup(self.temporary.cleanup)
        self.root = pathlib.Path(self.temporary.name)
        shutil.copyfile(ROOT / "build.py", self.root / "build.py")
        for slug, document_id, _ in build_rules.DOCUMENTS:
            path, _ = build_rules.document_paths(slug, document_id)
            content = "# 見出し\n\n日本語の原稿。\n\n## 条件\n\n**強調**する。\n"
            if document_id == "summary":
                content = SUMMARY
            elif document_id == "glossary":
                content = "・キーワード能力\n\n共闘　説明。\n" if slug == "metacube" else "◯用語\n\n用語：説明。\n"
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        (self.root / "src/metacube/summary_content.html").write_text("旧版の値は読み込まない", encoding="utf-8")
        self.unrelated = {
            "docs/okido/data/cards.json": b'{"unchanged":true}\n',
            "docs/metacube/cards.html": b"<html>existing cards</html>\n",
            "docs/assets/summary/c-atraxa.webp": b"existing image bytes",
        }
        for path, content in self.unrelated.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)

    def snapshot(self):
        return {str(path.relative_to(self.root)): path.read_bytes()
                for path in self.root.rglob("*") if path.is_file()}

    def plan(self):
        return build_rules.build_plan(self.root, COMMIT, UPDATED)

    def test_dry_run_is_read_only_and_has_exactly_eleven_documents(self):
        before = self.snapshot()
        plan = self.plan()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(plan["manifest"]["documents"]), 11)
        self.assertEqual(len(plan["outputs"]), 12)
        self.assertEqual(plan["manifest"]["sourceRepository"], "Baku49/cube-site")
        self.assertEqual(plan["manifest"]["sourceCommit"], COMMIT)
        for document in plan["manifest"]["documents"]:
            content = (self.root / document["sourcePath"]).read_bytes()
            self.assertEqual(document["sha256"], hashlib.sha256(content).hexdigest())
            self.assertEqual(document["byteLength"], len(content))
            self.assertEqual(document["format"], "markdown")

    def test_apply_changes_only_rules_and_is_idempotent(self):
        before = self.snapshot()
        plan = self.plan()
        changed = build_rules.apply_plan(self.root, plan)
        self.assertEqual(set(changed), set(plan["outputs"]))
        after = self.snapshot()
        self.assertEqual({path for path in after if before.get(path) != after[path]}, set(changed))
        for path, content in self.unrelated.items():
            self.assertEqual((self.root / path).read_bytes(), content)
        self.assertEqual(build_rules.apply_plan(self.root, plan), [])

    def test_targeted_build_does_not_require_card_or_pack_templates(self):
        self.assertFalse((self.root / "src/okido/cards_app_body.html").exists())
        self.assertFalse((self.root / "src/okido/pack_body.html").exists())
        self.assertIn("docs/okido/rules.html", self.plan()["outputs"])

    def test_summary_text_and_shared_renderer_are_markdown_based(self):
        plan = self.plan()
        generated = plan["outputs"]["docs/metacube/summary.html"].decode("utf-8")
        self.assertIn("新しいルール 16", generated)
        self.assertNotIn("旧版の値は読み込まない", generated)
        self.assertEqual(generated.count('<section class="sum-panel'), 4)
        self.assertEqual(generated.count('<div class="sum-step">'), 3)
        self.assertIn("../assets/summary/c-atraxa.webp", generated)
        spec = importlib.util.spec_from_file_location("test_full_renderer", self.root / "build.py")
        renderer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(renderer)
        renderer.UPDATED = UPDATED
        renderer.build_summary(next(cube for cube in renderer.CUBES if cube["slug"] == "metacube"))
        self.assertEqual((self.root / "docs/metacube/summary.html").read_bytes(), plan["outputs"]["docs/metacube/summary.html"])

    def test_missing_or_invalid_source_fails_without_writes(self):
        path = self.root / "src/okido/aid.md"
        path.unlink()
        before = self.snapshot()
        with self.assertRaises(FileNotFoundError):
            self.plan()
        self.assertEqual(self.snapshot(), before)
        path.write_bytes(b"\xff")
        before = self.snapshot()
        with self.assertRaises(UnicodeDecodeError):
            self.plan()
        self.assertEqual(self.snapshot(), before)

    def test_summary_without_sections_is_rejected(self):
        (self.root / "src/metacube/summary.md").write_text("見出しなし", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "##"):
            self.plan()

    def test_unexpected_output_path_is_rejected_before_any_write(self):
        plan = self.plan()
        plan["outputs"]["docs/okido/data/cards.json"] = b"overwrite"
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "範囲"):
            build_rules.apply_plan(self.root, plan)
        self.assertEqual(self.snapshot(), before)

    def test_source_and_destination_symlinks_are_rejected(self):
        source = self.root / "src/okido/aid.md"
        source.unlink()
        source.symlink_to(self.root / "src/okido/rule.md")
        with self.assertRaisesRegex(ValueError, "シンボリックリンク"):
            self.plan()
        source.unlink()
        source.write_text("通常の原稿", encoding="utf-8")
        plan = self.plan()
        (self.root / "docs/rules-manifest.json").symlink_to(self.root / "docs/okido/data/cards.json")
        with self.assertRaisesRegex(ValueError, "シンボリックリンク"):
            build_rules.apply_plan(self.root, plan)
        self.assertEqual((self.root / "docs/okido/data/cards.json").read_bytes(), self.unrelated["docs/okido/data/cards.json"])

    def test_manifest_commit_must_match_the_actual_source_bytes(self):
        sources = build_rules.read_sources(self.root)
        with mock.patch.object(build_rules, "git_output", side_effect=lambda root, *args: sources[args[-1].split(":", 1)[1]]):
            build_rules.verify_source_commit(self.root, COMMIT, sources)
        with mock.patch.object(build_rules, "git_output", return_value=b"different"):
            with self.assertRaisesRegex(ValueError, "一致しません"):
                build_rules.verify_source_commit(self.root, COMMIT, sources)

    def test_default_cli_checks_without_applying(self):
        sources = build_rules.read_sources(self.root)
        def fake_git(root, *args):
            if args == ("rev-parse", "HEAD"):
                return COMMIT.encode() + b"\n"
            if args[:3] == ("show", "-s", "--format=%cI"):
                return b"2026-12-23T00:00:00+09:00\n"
            return sources[args[-1].split(":", 1)[1]]
        before = self.snapshot()
        output = io.StringIO()
        with mock.patch.object(build_rules, "__file__", str(self.root / "scripts/build_rules.py")), \
             mock.patch.object(build_rules, "git_output", side_effect=fake_git), contextlib.redirect_stdout(output):
            self.assertEqual(build_rules.main([]), 0)
        self.assertTrue(json.loads(output.getvalue())["dryRun"])
        self.assertEqual(self.snapshot(), before)

    def test_commit_date_uses_japan_time_and_commit_format_is_strict(self):
        self.assertEqual(build_rules.format_source_date("2026-12-22T23:59:00+00:00"), UPDATED)
        for value in ("main", "a" * 39, "a" * 41, "A" * 40):
            with self.assertRaises(ValueError):
                build_rules.checked_commit(value)


if __name__ == "__main__":
    unittest.main()
