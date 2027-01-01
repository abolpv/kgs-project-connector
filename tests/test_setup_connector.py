"""Run with python3 -B -m unittest discover -s tests. No account or network needed."""
from contextlib import redirect_stdout
import hashlib
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch

import setup_connector as setup


URL = "https://staging.example.invalid/panel/mcp/"
FAKE = "mock-credential-for-offline-tests"


def block(number=42):
    return f"""[mcp_servers.kahroba_stage_{number}]
url = "{URL}"
bearer_token_env_var = "KAHROBA_STAGE_{number}_TOKEN"
default_tools_approval_mode = "auto"

[mcp_servers.kahroba_stage_{number}.tools.apply_change]
approval_mode = "prompt"
[mcp_servers.kahroba_stage_{number}.tools.manifest_read]
approval_mode = "prompt"
"""


class TestSetup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.config = self.home / ".codex" / "config.toml"
        self.skills = self.home / ".agents" / "skills"
        self.skill = self.skills / "kahroba-work" / "SKILL.md"
        self.enterContext(patch.object(setup, "STAGE_URL_DIGESTS", {hashlib.sha256(URL.encode()).hexdigest()}))
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.https = self.enterContext(patch("http.client.HTTPSConnection"))
        self.response = self.https.return_value.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = json.dumps({
            "jsonrpc": "2.0", "id": 1, "result": {"tools": [{"name": "project_context"}]},
        }).encode()
        self.output = self.enterContext(redirect_stdout(StringIO()))

    def paste(self, text, **kwargs):
        setup.run(BytesIO(text.encode()), self.config.parent, self.skills, **kwargs)

    def existing(self, data):
        self.config.parent.mkdir(exist_ok=True)
        self.config.write_bytes(data)

    def test_multiple_blocks_preserve_existing_comments_and_newlines(self):
        original = b'# existing\r\n[profiles.test]\r\nmodel = "test"\r\n[mcp_servers.local]\r\ncommand="example"'
        self.existing(original)
        self.paste(block() + "# " + FAKE + "\n" + block(93) + ".\ntrailing data\n")
        output = self.config.read_bytes()
        self.assertTrue(output.startswith(original))
        self.assertNotIn(b"\n", output.replace(b"\r\n", b""))
        self.assertNotIn(FAKE.encode(), output)
        self.assertNotIn(FAKE, self.output.getvalue())
        self.assertEqual(self.skill.read_bytes(), setup.SKILL_SOURCE.read_bytes())
        servers = tomllib.loads(output.decode())["mcp_servers"]
        self.assertEqual(set(servers), {"local", "kahroba_stage_42", "kahroba_stage_93"})
        self.assertEqual(servers["kahroba_stage_93"]["tools"]["apply_change"]["approval_mode"], "prompt")
        self.https.assert_not_called()
        if os.name == "posix":
            self.assertEqual(self.config.stat().st_mode & 0o077, 0)

    def test_idempotent_and_incremental(self):
        self.paste(block())
        first = self.config.read_bytes()
        with patch.object(setup, "save_config") as save, patch.object(setup, "install") as install:
            self.paste(block())
            save.assert_not_called()
            install.assert_not_called()
        self.paste(block(88) + block())
        self.assertTrue(self.config.read_bytes().startswith(first))
        self.assertEqual(len(tomllib.loads(self.config.read_text())["mcp_servers"]), 2)

    def test_rejects_unsafe_or_invalid_paste_before_writes_or_network(self):
        for bad in (
            "", "bad = [", block() * 2, block(0), block("004"), block().replace("_42_TOKEN", "_74_TOKEN"),
            block().replace("prompt", "auto"), block().split("[mcp_servers.kahroba_stage_42.tools")[0],
            block().replace("https://", "http://"), block().replace("staging.", "evil."),
            block().replace(URL, URL + "?token=" + FAKE), block().replace("stage_", "prod_"),
            block() + 'approval = "' + FAKE + '"', block() + '[metadata]\nallow = true',
            block() + "#" * setup.MAX_INPUT,
        ):
            with self.subTest(size=len(bad)):
                with self.assertRaises(setup.SetupError) as error:
                    self.paste(bad, check=True)
                self.assertNotIn(FAKE, str(error.exception))
                self.assertFalse(self.config.exists())
                self.assertFalse(self.skills.exists())
        self.https.assert_not_called()

    def test_rejects_existing_name_or_env_collision_for_entire_batch(self):
        for data in (
            block().replace("prompt", "auto"),
            block().replace("kahroba_stage_42", "unrelated"),
            block().replace("kahroba_stage_42", "KAHROBA_STAGE_42").replace("42_TOKEN", "55_TOKEN"),
            'mcp_servers = {}', 'mcp_servers = "invalid"', "bad = [",
        ):
            self.existing(data.encode())
            with self.assertRaises(setup.SetupError):
                self.paste(block(93) + block())
            self.assertEqual(self.config.read_bytes(), data.encode())
            self.assertFalse(self.skills.exists())

    def test_refuses_to_overwrite_a_different_skill(self):
        self.skill.parent.mkdir(parents=True)
        self.skill.write_text("custom instructions")
        with self.assertRaises(setup.SetupError):
            self.paste(block())
        self.assertEqual(self.skill.read_text(), "custom instructions")
        self.assertFalse(self.config.exists())

    @unittest.skipUnless(os.name == "posix", "requires unprivileged symlinks")
    def test_rejects_config_symlink(self):
        self.config.parent.mkdir()
        self.config.symlink_to(self.home / "elsewhere")
        with self.assertRaises(setup.SetupError):
            self.paste(block())
        self.assertFalse((self.home / "elsewhere").exists())
        self.assertFalse(self.skills.exists())

    def test_stale_snapshot_keeps_concurrent_changes_and_cleans_temp(self):
        self.existing(b"# another process")
        with self.assertRaises(setup.SetupError):
            setup.save_config(self.config, b"# older", b"# would overwrite")
        self.assertEqual(self.config.read_bytes(), b"# another process")
        self.assertEqual(list(self.config.parent.iterdir()), [self.config])

    def test_dry_run_offline(self):
        self.paste(block(), dry_run=True)
        self.https.assert_not_called()
        self.assertEqual(list(self.home.iterdir()), [])

    def test_check_uses_only_tools_list_without_storing_credential(self):
        os.environ["KAHROBA_STAGE_42_TOKEN"] = FAKE
        self.paste(block(), check=True)
        self.https.assert_called_once_with("staging.example.invalid", None, timeout=10)
        connection = self.https.return_value
        connection.request.assert_called_once()
        method, path, payload, headers = connection.request.call_args.args
        self.assertEqual((method, path), ("POST", "/panel/mcp/"))
        self.assertEqual(json.loads(payload)["method"], "tools/list")
        self.assertEqual(headers["Authorization"], "Bearer " + FAKE)
        self.assertNotIn(FAKE, payload)
        self.assertNotIn(FAKE, self.config.read_text())
        self.assertNotIn(FAKE, self.output.getvalue())
        self.assertIn("project_context available", self.output.getvalue())
        connection.close.assert_called_once()

    def test_check_missing_or_malformed_env(self):
        for token in ("", "invalid\r\nheader"):
            os.environ["KAHROBA_STAGE_42_TOKEN"] = token
            with self.assertRaises(setup.SetupError):
                self.paste(block(), check=True)
        self.https.assert_not_called()
        self.assertEqual(list(self.home.iterdir()), [])

    def test_check_fails_closed_without_redirects_or_response_leaks(self):
        os.environ["KAHROBA_STAGE_42_TOKEN"] = FAKE
        for status, body in (
            (302, b""), (401, FAKE.encode()), (200, FAKE.encode()),
            (200, json.dumps({"id": 1, "jsonrpc": "2.0", "error": {"message": FAKE}}).encode()),
            (200, b'{"id":1,"jsonrpc":"2.0","result":{"tools":[]}}'),
        ):
            self.https.reset_mock()
            self.response.status = status
            self.response.read.return_value = body
            with self.assertRaises(setup.SetupError) as error:
                self.paste(block(), check=True)
            self.assertNotIn(FAKE, str(error.exception) + self.output.getvalue())
            self.https.return_value.request.assert_called_once()
            self.assertEqual(list(self.home.iterdir()), [])


    def test_upgrade_adds_required_read_approval(self):
        old=block().split('[mcp_servers.kahroba_stage_42.tools.manifest_read]')[0]
        self.existing(old.encode())
        self.paste(block())
        self.assertTrue(self.config.read_text().startswith(old))
        tools=tomllib.loads(self.config.read_text())['mcp_servers']['kahroba_stage_42']['tools']
        self.assertEqual(tools['manifest_read']['approval_mode'],'prompt')
        self.assertTrue((self.skill.parent/"scripts"/"kgs.py").is_file())

    def test_manifest_prompt_mandatory_for_new_and_existing_servers(self):
        old = block().split("[mcp_servers.kahroba_stage_42.tools.manifest_read]")[0]
        for new in (old, block().replace('manifest_read]\napproval_mode = "prompt"',
                                          'manifest_read]\napproval_mode = "auto"'),
                    block() + '[mcp_servers.kahroba_stage_42.tools.extra]\napproval_mode = "prompt"'):
            with self.assertRaises(setup.SetupError):
                self.paste(new, check=True)
        self.https.assert_not_called()
        self.assertFalse(self.config.exists())
        for current in (old + "other = true", old.replace("auto", "prompt"),
                        old.replace(URL, URL + "other"), old.replace("_42_TOKEN", "_89_TOKEN")):
            self.existing(current.encode())
            with self.assertRaises(setup.SetupError):
                self.paste(block())
            self.assertEqual(self.config.read_bytes(), current.encode())
        self.assertFalse(self.skills.exists())

    def test_crlf_legacy_upgrade_and_new_project_in_one_operation(self):
        old = block().split("[mcp_servers.kahroba_stage_42.tools.manifest_read]")[0]
        original = ("# keep this\n" + old + "# footer").replace("\n", "\r\n").encode()
        self.existing(original)
        self.paste(block(9) + block())
        data = self.config.read_bytes()
        self.assertTrue(data.startswith(original))
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        self.assertEqual(tomllib.loads(data.decode()), tomllib.loads(block(9) + block()))
        self.paste(block() + block(9))
        self.assertEqual(self.config.read_bytes(), data)

    def test_unchanged_beta4_skill_gets_backup_on_upgrade(self):
        legacy = b"fixture of reviewed legacy skill"
        self.skill.parent.mkdir(parents=True)
        self.skill.write_bytes(legacy)
        with patch("install.BETA4_SHA256", hashlib.sha256(legacy).hexdigest()):
            self.paste(block(), dry_run=True)
            self.assertEqual(list(self.skill.parent.iterdir()), [self.skill])
            self.assertEqual(self.skill.read_bytes(), legacy)
            self.paste(block())
            self.paste(block())
        self.assertEqual((self.skill.parent / "SKILL.beta.4.md.bak").read_bytes(), legacy)
        self.assertEqual(self.skill.read_bytes(), setup.SKILL_SOURCE.read_bytes())
        for name in ("watch.py", "kgs.py"):
            self.assertEqual((self.skill.parent / "scripts" / name).read_bytes(),
                             (setup.SKILL_SOURCE.parent / "scripts" / name).read_bytes())

    def test_custom_script_cannot_be_overwritten_or_merged(self):
        self.paste(block())
        script = self.skill.parent / "scripts" / "watch.py"
        script.write_text("# local changes")
        original = self.config.read_bytes()
        with self.assertRaises(setup.SetupError):
            self.paste(block(9), check=True)
        self.assertEqual(script.read_text(), "# local changes")
        self.assertEqual(self.config.read_bytes(), original)
        self.https.assert_not_called()

    @unittest.skipUnless(os.name == "posix", "requires unprivileged symlinks")
    def test_scripts_directory_cannot_redirect_installer(self):
        self.skill.parent.mkdir(parents=True)
        self.skill.write_bytes(setup.SKILL_SOURCE.read_bytes())
        (self.skill.parent / "scripts").symlink_to(self.home, target_is_directory=True)
        with self.assertRaises(setup.SetupError):
            self.paste(block())
        self.assertFalse((self.home / "watch.py").exists())
        self.assertFalse(self.config.exists())
