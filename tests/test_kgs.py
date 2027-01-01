import contextlib
import hashlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/kahroba-work/scripts"))
import kgs


class Helper(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / "نمایش.txt"
        self.server = "kahroba_stage_42"
        self.project = MagicMock()
        self.stdout = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.stdout))
        self.ask = self.enterContext(patch.object(kgs, "approve"))
        self.value = "synthetic-unique-value"

    def test_upload(self):
        data = b"fixture"
        self.path.write_bytes(data)
        checksum = hashlib.sha256(data).hexdigest()
        self.project.post.return_value = dict(size=len(data), sha256=checksum, upload=77)
        kgs.upload(self.project, self.server, self.path)
        path, sent, headers = self.project.post.call_args.args
        self.assertEqual((path, sent, headers["X-File-SHA256"]), ("upload/", data, checksum))
        self.assertIn("%", headers["X-File-Name"])
        self.assertNotIn(data.decode(), self.stdout.getvalue())
        self.project.post.return_value["sha256"] = "x"
        with self.assertRaises(kgs.Stop):
            kgs.upload(self.project, self.server, self.path)

    def test_deny(self):
        for name in [".env", "secret.jks", "private.pem.bak", "serverprofile", "empty", "large", "link"]:
            item = self.root / name
            if name == "link":
                item.symlink_to(self.root / "large")
            else:
                with item.open("wb") as f:
                    f.truncate({"large": kgs.LIMIT + 1, "empty": 0}.get(name, 5))
            with self.subTest(name=name), self.assertRaises(kgs.Stop):
                kgs.upload(self.project, self.server, item)
        self.project.post.assert_not_called()

    def test_cancel(self):
        self.ask.side_effect = kgs.Stop()
        self.path.write_bytes(b"ok")
        with self.assertRaises(kgs.Stop):
            kgs.upload(self.project, self.server, self.path)
        self.project.post.assert_not_called()

    def test_read_new_only(self):
        self.project.call.return_value = dict(name="V", value=self.value)
        kgs.manifest(self.project, self.server, "V", self.path)
        self.assertEqual(self.path.read_text(), self.value)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            kgs.manifest(self.project, self.server, "V", self.path)
        self.project.call.assert_called_once_with("manifest_read", name="V")
        self.assertNotIn(self.value, self.stdout.getvalue())

    def test_failed_read(self):
        self.project.call.side_effect = kgs.Stop()
        with self.assertRaises(kgs.Stop):
            kgs.manifest(self.project, self.server, "V", self.path)
        self.assertFalse(self.path.exists())

    @patch("getpass.getpass")
    def test_add(self, get):
        get.return_value = self.value
        self.project.call.side_effect = [
            dict(operation="preview_manifest_add", arguments=dict(name="V"), ticket="T"),
            dict(audit=7, name="V")]
        kgs.manifest(self.project, self.server, "V")
        self.assertEqual(self.ask.call_count, 2)
        self.project.call.assert_called_with("apply_change", ticket="T")
        self.assertNotIn(self.value, self.stdout.getvalue() + str(self.ask.call_args_list))

    @patch("http.client.HTTPSConnection")
    def test_pinning_and_no_redirect(self, https):
        with patch.dict(os.environ, CODEX_HOME=str(self.root), KAHROBA_STAGE_42_TOKEN="kgpm_" + "0"*43):
            url = "https://example.invalid/panel/mcp/"
            path = self.root / "config.toml"
            path.write_text(f'[mcp_servers.{self.server}]\nurl="{url}"\n'
                            'bearer_token_env_var="KAHROBA_STAGE_42_TOKEN"\n'
                            'tools.apply_change.approval_mode="prompt"\ntools.manifest_read.approval_mode="prompt"\n')
            with self.assertRaises(kgs.Stop):
                kgs.Project(self.server)
            with patch.object(kgs, "PIN", hashlib.sha256(url.encode()).hexdigest()):
                https.return_value.getresponse.return_value.status = 307
                with self.assertRaises(kgs.Stop):
                    kgs.Project(self.server).call("manifest_list")
                https.return_value.request.assert_called_once()
                path.write_text(path.read_text().replace("42_TOKEN", "43_TOKEN"))
                with self.assertRaises(kgs.Stop):
                    kgs.Project(self.server)
