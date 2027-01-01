"""Local work signals must stay independent of network, Git and credentials."""
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[1] / "skills/kahroba-work/scripts/watch.py"
spec = importlib.util.spec_from_file_location("watch", SOURCE)
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)


class WorkSignals(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def invoke(self, *args, **kwargs):
        stream = StringIO()
        with redirect_stdout(stream):
            status = watch.main([str(self.root), *args], **kwargs)
        output = stream.getvalue()
        self.assertNotIn(str(self.root), output)
        self.assertNotIn("DoNotPublish", output)
        return status, [json.loads(line) for line in output.splitlines()]

    def test_git_and_non_git_without_body_reads(self):
        (self.root / "DoNotPublish.cs").write_text("DoNotPublish")
        for name in (".env", ".git/config", ".cache/save.cs", "node_modules/pkg/dev.js",
                     "build/out.cs", "Library/temp.gd", "secrets.cs", "private/token.py",
                     "manifest.json", "app.jks", "foo.log", "oauth_config.ts",
                     "credentials.js", "dev.env.py", "settings/local.ts", "env/key.swift"):
            file = self.root / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("DoNotPublish")
        with patch("builtins.open", side_effect=AssertionError("no contents")), \
                patch("io.open", side_effect=AssertionError("no contents")), \
                patch("subprocess.run", side_effect=AssertionError("no Git")), \
                patch("socket.socket", side_effect=AssertionError("no network")):
            status, events = self.invoke("--once")
        self.assertEqual(status, 0)
        self.assertEqual(events, [{"event": "baseline", "files": 1}])

    def test_bounded_polling_and_zero_changes(self):
        durations = []
        status, events = self.invoke("--interval", "5", "--duration", "11", sleep=durations.append)
        self.assertEqual(status, 0)
        self.assertEqual(durations, [5, 5, 1])
        self.assertEqual([e["event"] for e in events], ["baseline", "stopped"])

    def test_changes_generate_prompt_without_path_or_content(self):
        old = self.root / "DoNotPublish.py"
        old.touch()
        changed = self.root / "map.gd"
        changed.write_text("one")

        def edit(seconds):
            old.unlink()
            changed.write_text("DoNotPublish")
            (self.root / "new.ts").touch()
        status, events = self.invoke("--interval", "5", "--duration", "5", sleep=edit)
        self.assertEqual(status, 0)
        self.assertEqual([e["event"] for e in events], ["baseline", "changes", "stopped"])
        self.assertEqual({k: events[1][k] for k in ("added", "modified", "removed")},
                         {"added": 1, "modified": 1, "removed": 1})
        self.assertEqual(events[1]["next"], "review_local_evidence")

    def test_missing_or_unreadable_root_never_implies_deletions(self):
        def disappear(seconds):
            self.root.rmdir()
        status, events = self.invoke("--duration", "5", sleep=disappear)
        self.assertEqual(status, 1)
        self.assertEqual([e["event"] for e in events], ["baseline", "error"])

    def test_no_symlink_traversal(self):
        with tempfile.TemporaryDirectory() as sibling:
            external = Path(sibling) / "hidden.cs"
            external.touch()
            try:
                (self.root / "alias.py").symlink_to(external)
                (self.root / "alias").symlink_to(sibling, target_is_directory=True)
            except OSError as exc:
                if os.name == "nt" and getattr(exc, "winerror", None) == 1314:
                    return
                raise
            self.assertEqual(self.invoke("--once")[1][0]["files"], 0)

    def test_malformed_argument_is_not_echoed(self):
        self.assertEqual(self.invoke("--interval", "DoNotPublish")[0], 2)
        self.assertEqual(self.invoke("DoNotPublish")[0], 2)

    def test_bad_limits_and_oversized_scans(self):
        for option, value in (("--interval", "0"), ("--interval", "3601"),
                              ("--duration", "0"), ("--duration", "86401")):
            self.assertEqual(self.invoke(option, value)[0], 2)
        with patch.object(watch, "MAX_ENTRIES", 1):
            (self.root / "one.cs").touch()
            (self.root / "two.cs").touch()
            self.assertEqual(self.invoke("--once")[0], 1)
