import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import translate_docs as td
import sync_go_dev_doc as website
import generate_std_docs as std

EN = "This is a detailed English explanation about compiling and testing Go applications."
KO = "이것은 Go 애플리케이션의 컴파일과 테스트 방법을 상세히 설명하는 문서입니다."
NEW = EN + " This paragraph has changed."
NEW_KO = KO + " 이 문단이 변경되었습니다."

def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()

class IncrementalSyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "upstream"
        self.output = self.root / "output"
        self.source.mkdir()
        self.output.mkdir()
        git(self.source, "init", "-b", "main")
        git(self.source, "config", "user.name", "Test")
        git(self.source, "config", "user.email", "test@example.invalid")

    def put(self, rel, content):
        p = self.source / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    def commit(self):
        git(self.source, "add", ".")
        git(self.source, "commit", "-m", "fixture")
        return git(self.source, "rev-parse", "HEAD")

    def seed(self, rel, content=KO):
        p = self.output / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def invoke(self, module, base, revision, extra=()):
        argv = ["sync", "--source-repo", self.source.as_uri(), "--source-branch", "main",
                "--output-dir", str(self.output), "--baseline", base, "--revision", revision, *extra]
        with patch.object(sys, "argv", argv):
            return module.main()

    def test_website_changed_only_and_preserve_manual_file(self):
        for name in ("stable.md", "changed.md"):
            self.put("_content/doc/" + name, EN)
        base = self.commit()
        self.put("_content/doc/changed.md", NEW)
        self.put("_content/doc/new.md", EN)
        revision = self.commit()
        self.put("_content/doc/stable.md", NEW)
        self.commit()  # later branch head must not be used
        stable = self.seed("stable.md")
        before = stable.stat().st_mtime_ns
        self.seed("changed.md")
        manual = self.seed("manual.md")
        with patch.object(td, "translate_text", side_effect=lambda provider, txt: NEW_KO if txt == NEW else KO) as translator:
            self.assertEqual(self.invoke(website, base, revision, ("--translate",)), 0)
        self.assertEqual(translator.call_count, 2)
        self.assertEqual(stable.read_text(), KO)
        self.assertEqual(stable.stat().st_mtime_ns, before)
        self.assertEqual(manual.read_text(), KO)
        self.assertEqual((self.output / "changed.md").read_text().strip(), NEW_KO)
        self.assertTrue((self.output / "new.md").exists())

    def test_website_failed_translation_keeps_old_file_and_no_new_english(self):
        self.put("_content/doc/a.md", EN)
        base = self.commit()
        self.put("_content/doc/a.md", NEW)
        self.put("_content/doc/b.md", EN)
        revision = self.commit()
        old = self.seed("a.md")
        with patch.object(td, "translate_text", side_effect=RuntimeError("offline")):
            self.assertEqual(self.invoke(website, base, revision, ("--translate",)), 1)
        self.assertEqual(old.read_text(), KO)
        self.assertFalse((self.output / "b.md").exists())

    def test_general_sync_unchanged_and_english_rejection(self):
        self.put("stable.md", EN)
        self.put("changed.md", EN)
        base = self.commit()
        self.put("changed.md", NEW)
        revision = self.commit()
        stable = self.seed("stable.md")
        changed = self.seed("changed.md")
        with patch.object(td, "translate_text", side_effect=lambda p, t: t) as translator:
            self.assertEqual(self.invoke(td, base, revision), 1)
        self.assertEqual(translator.call_count, 1)
        self.assertEqual(stable.read_text(), KO)
        self.assertEqual(changed.read_text(), KO)

    def test_missing_baseline_fails_without_overwriting(self):
        self.put("a.md", EN)
        revision = self.commit()
        old = self.seed("a.md")
        with patch.object(td, "translate_text") as translator:
            with self.assertRaises(RuntimeError):
                self.invoke(td, "0" * 40, revision)
        translator.assert_not_called()
        self.assertEqual(old.read_text(), KO)

    def test_unchanged_invalid_document_is_repaired(self):
        self.put("a.md", EN)
        base = self.commit()
        self.put("other.txt", "change")
        revision = self.commit()
        self.seed("a.md", "제공해주신 마크다운 내용이 없습니다")
        with patch.object(td, "translate_text", return_value=KO) as translator:
            self.assertEqual(self.invoke(td, base, revision), 0)
        translator.assert_called_once()
        self.assertEqual((self.output / "a.md").read_text().strip(), KO)

    def test_standard_library_reuses_existing_synopsis(self):
        path = self.seed("fmt.md", std.build_std_page("fmt", EN, KO))
        before = path.read_text()
        with patch.object(sys, "argv", ["std", "--output-dir", str(self.output), "--translate-synopsis"]), \
             patch.object(std, "run", return_value="fmt\t" + EN), patch.object(std, "translate_text") as translator:
            self.assertEqual(std.main(), 0)
        translator.assert_not_called()
        self.assertEqual(path.read_text(), before)

    def test_standard_library_failed_update_preserves_page(self):
        path = self.seed("fmt.md", std.build_std_page("fmt", EN, KO))
        before = path.read_text()
        with patch.object(sys, "argv", ["std", "--output-dir", str(self.output), "--translate-synopsis"]), \
             patch.object(std, "run", return_value="fmt\t" + NEW), patch.object(std, "translate_text", side_effect=RuntimeError("offline")):
            self.assertEqual(std.main(), 1)
        self.assertEqual(path.read_text(), before)

    def test_ollama_402_preserves_translation(self):
        self.put("a.md", EN)
        base = self.commit()
        self.put("a.md", NEW)
        revision = self.commit()
        old = self.seed("a.md")
        with patch.dict(td.os.environ, {"TRANSLATION_PROVIDER": "ollama"}), \
             patch.object(td.requests, "get") as get, patch.object(td.requests, "post") as post:
            get.return_value.status_code = 200
            get.return_value.json.return_value = {"models": []}
            post.return_value.status_code = 402
            post.return_value.text = "Add usage credits"
            self.assertEqual(self.invoke(td, base, revision), 1)
        self.assertEqual(old.read_text(), KO)

    def test_copilot_requires_token_and_budget_confirmation(self):
        with patch.dict(td.os.environ, {}, clear=True), patch.object(td.subprocess, "run") as runner:
            with self.assertRaises(RuntimeError):
                td.translate_text("copilot", EN)
            td.os.environ["COPILOT_GITHUB_TOKEN"] = "test-token"
            with self.assertRaises(RuntimeError):
                td.translate_text("copilot", EN)
            runner.assert_not_called()

    def test_copilot_isolated_command_and_valid_result(self):
        with patch.dict(td.os.environ, {"COPILOT_GITHUB_TOKEN": "test-token",
                    "COPILOT_INCLUDED_ONLY": "true", "GITHUB_TOKEN": "excluded",
                    "OTHER_SECRET": "excluded"}, clear=True), patch.object(td.subprocess, "run") as runner:
            runner.return_value = subprocess.CompletedProcess([], 0, KO, "")
            self.assertEqual(td.translate_text("copilot", EN), KO)
            cmd = runner.call_args.args[0]
            self.assertIn("--disable-builtin-mcps", cmd)
            self.assertIn("--deny-tool=ask_user", cmd)
            self.assertIn("--max-ai-credits=1", cmd)
            self.assertNotIn("test-token", cmd)
            env = runner.call_args.kwargs["env"]
            self.assertEqual(env["COPILOT_GITHUB_TOKEN"], "test-token")
            self.assertNotIn("GITHUB_TOKEN", env)
            self.assertNotIn("OTHER_SECRET", env)

    def test_copilot_failure_and_english_output_are_rejected(self):
        with patch.dict(td.os.environ, {"COPILOT_GITHUB_TOKEN": "test-token",
                    "COPILOT_INCLUDED_ONLY": "true"}, clear=True), patch.object(td.subprocess, "run") as runner:
            runner.return_value = subprocess.CompletedProcess([], 1, "", "private diagnostic")
            with self.assertRaisesRegex(RuntimeError, "exit 1"):
                td.translate_text("copilot", EN)
            runner.return_value = subprocess.CompletedProcess([], 0, EN, "")
            with self.assertRaises(ValueError):
                td.translate_text("copilot", EN)

    def test_quality_ignores_code_and_links(self):
        code = "```go\npackage main\nfunc main() { println(\"hello world\") }\n```"
        td.validate_translation(code, code)
        td.validate_translation(EN + "\n\n" + code, KO + "\n\n" + code)
        with self.assertRaises(ValueError):
            td.validate_translation(EN, EN)
        with self.assertRaises(ValueError):
            td.validate_translation(EN, "제공해주신 마크다운 내용이 없습니다")
        with self.assertRaises(ValueError):
            td.validate_translation(EN, "")

if __name__ == "__main__":
    unittest.main()
