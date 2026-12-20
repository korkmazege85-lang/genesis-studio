"""GENESIS agent bridge contract. No real provider, project or CLI is used."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workers import Workers


class WorkerTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name) / "project"
        self.project.mkdir()
        self.jobs = Path(tmp.name) / "jobs"
        self.file = self.project / "feature.py"
        guard = patch("subprocess.Popen", side_effect=AssertionError("External process"))
        self.process = guard.start()
        self.addCleanup(guard.stop)
        invoke = patch.object(Workers, "invoke", return_value="No changes")
        self.invoke = invoke.start()
        self.addCleanup(invoke.stop)
        self.bridge = Workers(self.project, self.jobs)

    def tearDown(self):
        self.process.assert_not_called()

    def stage(self, existing=False):
        provider = "claude" if existing else "antigravity"
        if existing:
            self.file.write_bytes(b"VERSION = 1\n")

        def edit(provider, cwd, prompt):
            target = cwd / self.file.name
            self.assertNotEqual(target.resolve(), self.file.resolve())
            if existing:
                self.assertEqual(target.read_bytes(), self.file.read_bytes())
            target.write_bytes(b"VERSION = 2\n")
            return "Updated feature.py"

        self.invoke.side_effect = edit
        result = self.bridge.run(provider, "Set VERSION to 2 in feature.py",
                                 [self.file.name] if existing else [], [self.file.name])
        self.invoke.assert_called_once()
        self.assertEqual(result["status"], "ready")
        self.assertRegex(result["job"], r"^[a-fA-F0-9]+$")
        self.assertEqual(result["files"], [self.file.name])
        if existing:
            self.assertEqual(self.file.read_bytes(), b"VERSION = 1\n")
        else:
            self.assertFalse(self.file.exists())
        return result["job"]

    def test_new_file_staged_then_applied(self):
        job = self.stage()
        self.assertEqual(self.bridge.apply(job)["status"], "applied")
        self.assertEqual(self.file.read_bytes(), b"VERSION = 2\n")

    def test_edit_existing_input_output(self):
        job = self.stage(existing=True)
        self.assertEqual(self.bridge.apply(job)["status"], "applied")
        self.assertEqual(self.file.read_bytes(), b"VERSION = 2\n")

    def test_stale_result_preserves_user_edit(self):
        job = self.stage(existing=True)
        self.file.write_bytes(b"VERSION = 3\n")
        with self.assertRaises(ValueError):
            self.bridge.apply(job)
        self.assertEqual(self.file.read_bytes(), b"VERSION = 3\n")

    def test_path_escape_rejected_before_provider(self):
        outside = self.project.parent / "outside.py"
        outside.write_bytes(b"ORIGINAL = True\n")
        for inputs, outputs in [(["../outside.py"], ["feature.py"]), ([], ["../outside.py"])]:
            with self.subTest(inputs=inputs, outputs=outputs), self.assertRaises(ValueError):
                self.bridge.run("claude", "Change the file", inputs, outputs)
        self.invoke.assert_not_called()
        self.assertEqual(outside.read_bytes(), b"ORIGINAL = True\n")

    def test_unrequested_file_rejects_whole_job(self):
        def extra(provider, cwd, prompt):
            (cwd / "feature.py").write_bytes(b"VERSION = 2\n")
            (cwd / "extra.py").write_bytes(b"UNREQUESTED = True\n")
            return "Added files"

        self.invoke.side_effect = extra
        with self.assertRaises(ValueError):
            self.bridge.run("antigravity", "Create feature.py", [], ["feature.py"])
        self.invoke.assert_called_once()
        self.assertFalse(self.file.exists())
        self.assertFalse((self.project / "extra.py").exists())

    def test_text_response_without_output_is_not_success(self):
        self.invoke.return_value = "I finished feature.py"
        with self.assertRaises(ValueError):
            self.bridge.run("claude", "Create feature.py", [], ["feature.py"])
        self.invoke.assert_called_once()
        self.assertFalse(self.file.exists())


if __name__ == "__main__":
    main()
