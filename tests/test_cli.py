import io
import os
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import requests

from tfswitch import cli


class SwitchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name) / "User Name"
        self.cache = self.home / ".terraform_versions"
        self.active = self.home / ".terraform_bin" / "terraform.exe"
        self.mock(patch.multiple(
            cli, IS_WINDOWS=True, BIN_NAME="terraform.exe",
            TERRAFORM_DIR=self.cache, TERRAFORM_BIN=self.active,
            USER_BIN=self.home / "bin" / "terraform.exe",
        ))
        self.mock(patch.object(Path, "home", return_value=self.home))
        self.mock(patch.object(cli.shutil, "which", return_value=None))
        self.get = self.mock(patch.object(requests, "get"))
        self.run = self.mock(patch.object(subprocess, "run"))
        self.persist = self.mock(patch.object(cli.windows, "add_to_user_path", return_value=False))
        self.out = self.mock(patch("sys.stdout", new_callable=io.StringIO))
        self.err = self.mock(patch("sys.stderr", new_callable=io.StringIO))

    def mock(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def seed(self, version):
        binary = self.cache / version / cli.BIN_NAME
        binary.parent.mkdir(parents=True)
        binary.write_bytes(version.encode())
        return binary

    def serve_zip(self, name):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(name, b"new version")
            archive.writestr("other.txt", b"ignore")
        response = self.get.return_value.__enter__.return_value
        response.iter_content.return_value = [stream.getvalue()]

    def test_direct_download_uses_platform_and_only_extracts_binary(self):
        self.serve_zip("terraform.exe")
        with patch("platform.system", return_value="Windows"), patch("platform.machine", return_value="AMD64"):
            self.assertEqual(cli.main(["1.10.5"]), 0)
        self.get.assert_called_once_with(
            "https://releases.hashicorp.com/terraform/1.10.5/terraform_1.10.5_windows_amd64.zip",
            stream=True, timeout=60,
        )
        self.assertEqual(self.active.read_bytes(), b"new version")
        self.assertEqual(list((self.cache / "1.10.5").iterdir()), [self.cache / "1.10.5" / "terraform.exe"])
        self.persist.assert_called_once_with(str(self.active.parent))

    def test_direct_cached_switch_uses_windows_destination_without_network(self):
        for version in ("1.9.8", "1.10.5"):
            self.seed(version)
            self.assertEqual(cli.main([version, "--no-path"]), 0)
            self.assertEqual(self.active.read_bytes(), version.encode())
            self.assertFalse(self.active.is_symlink())
            args, kwargs = self.run.call_args
            self.assertEqual(args[0], [str(self.active), "-v"])
            self.assertTrue(kwargs["check"])
            self.assertEqual(kwargs["env"]["CHECKPOINT_DISABLE"], "1")
        self.assertFalse(cli.USER_BIN.exists())
        self.get.assert_not_called()
        self.persist.assert_not_called()

    def test_offline_does_not_download_missing_version(self):
        self.assertEqual(cli.main(["1.10.5", "--offline"]), 1)
        self.assertIn("not cached", self.err.getvalue())
        self.assertEqual(cli.main(["--offline"]), 1)
        self.assertIn("No cached versions", self.err.getvalue())
        self.get.assert_not_called()
        self.run.assert_not_called()

    def test_offline_picker_only_lists_complete_stable_versions(self):
        for version in ("1.9.8", "1.10.5", "1.10.6-rc1"):
            self.seed(version)
        (self.cache / "1.11.0").mkdir()
        with patch.object(cli, "select_version", return_value="1.9.8") as select:
            self.assertEqual(cli.main(["--offline"]), 0)
            select.assert_called_once_with(["1.10.5", "1.9.8"])
        self.get.assert_not_called()

    def test_interactive_index_filters_and_sorts_versions(self):
        self.get.return_value.json.return_value = {
            "versions": {"1.9.1": {}, "1.10.2": {}, "1.11.0-beta1": {}, "invalid": {}}
        }
        self.seed("1.10.2")
        with patch.object(cli, "select_version", return_value="1.10.2") as select:
            self.assertEqual(cli.main([]), 0)
            select.assert_called_once_with(["1.10.2", "1.9.1"])
        self.get.assert_called_once_with("https://releases.hashicorp.com/terraform/index.json", timeout=10)
        self.get.return_value.raise_for_status.assert_called_once_with()

    def test_index_failure_falls_back_to_cache_and_plain_windows_prompt(self):
        self.seed("1.10.5")
        self.get.side_effect = requests.exceptions.ConnectionError("offline")
        with patch("builtins.input", return_value="1.10.5") as prompt:
            self.assertEqual(cli.main([]), 0)
            prompt.assert_called_once()
        self.assertIn("Trying cached versions", self.err.getvalue())
        self.assertEqual(self.get.call_count, 1)

    def test_invalid_input_stops_before_file_or_network_access(self):
        for invalid in ("../1.10.5", "1.10", "1.2.3-beta1", "latest", "1.0.1/other"):
            with self.subTest(invalid=invalid):
                self.assertEqual(cli.main([invalid]), 1)
        self.assertFalse(self.cache.exists())
        self.get.assert_not_called()

    def test_bad_archive_does_not_replace_active_or_pollute_cache(self):
        self.seed("1.9.8")
        cli.activate("1.9.8")
        self.serve_zip("wrong-file.exe")
        self.assertEqual(cli.main(["1.10.5"]), 1)
        self.assertEqual(self.active.read_bytes(), b"1.9.8")
        self.assertEqual(list(self.cache.iterdir()), [self.cache / "1.9.8"])
        self.run.assert_not_called()

    def test_tls_error_does_not_retry_without_verification(self):
        self.get.side_effect = requests.exceptions.SSLError("certificate verify failed")
        self.assertEqual(cli.main(["1.10.5"]), 1)
        self.assertEqual(self.get.call_count, 1)
        self.assertFalse(self.active.exists())
        self.assertIn("certificate", self.err.getvalue())
        self.assertIn("REQUESTS_CA_BUNDLE", self.err.getvalue())

    def test_registry_untouched_when_active_executable_already_on_path(self):
        self.seed("1.10.5")
        with patch.object(cli.shutil, "which", return_value=str(self.active)):
            self.assertEqual(cli.main(["1.10.5"]), 0)
        self.persist.assert_not_called()

    def test_user_notified_when_another_binary_has_precedence(self):
        self.seed("1.10.5")
        with patch.object(cli.shutil, "which", return_value="other/terraform.exe"):
            self.assertEqual(cli.main(["1.10.5", "--no-path"]), 0)
        self.assertIn("other/terraform.exe", self.err.getvalue())
        self.assertIn("Git Bash", self.out.getvalue())
        self.persist.assert_not_called()

    def test_locked_windows_binary_is_preserved(self):
        self.seed("1.9.8")
        self.seed("1.10.5")
        cli.activate("1.9.8")
        with patch.object(Path, "replace", side_effect=PermissionError("in use")):
            self.assertEqual(cli.main(["1.10.5"]), 1)
        self.assertEqual(self.active.read_bytes(), b"1.9.8")
        self.assertEqual(list(self.active.parent.iterdir()), [self.active])
        self.run.assert_not_called()

    def test_execution_failure_does_not_report_success_or_edit_path(self):
        self.seed("1.10.5")
        self.run.side_effect = subprocess.CalledProcessError(1, "terraform")
        self.assertEqual(cli.main(["1.10.5"]), 1)
        self.assertNotIn("Switched", self.out.getvalue())
        self.persist.assert_not_called()

    def test_policy_denied_shows_session_commands_and_keeps_binary(self):
        self.seed("1.10.5")
        self.persist.side_effect = PermissionError("policy blocked")
        self.assertEqual(cli.main(["1.10.5"]), 0)
        self.assertIn("policy blocked", self.err.getvalue())
        self.assertIn(r'set "PATH=%APPDATA%\.terraform_bin;%PATH%"', self.out.getvalue())
        self.assertIn('cygpath -u "$APPDATA"', self.out.getvalue())
        self.assertEqual(self.active.read_bytes(), b"1.10.5")

    @unittest.skipIf(os.name == "nt", "POSIX symlinks")
    def test_posix_existing_file_is_preserved(self):
        with patch.object(cli, "IS_WINDOWS", False):
            self.seed("1.10.5")
            cli.USER_BIN.parent.mkdir()
            cli.USER_BIN.write_bytes(b"existing binary")
            self.assertEqual(cli.main(["1.10.5"]), 1)
            self.assertEqual(cli.USER_BIN.read_bytes(), b"existing binary")
            self.run.assert_not_called()

    @unittest.skipIf(os.name == "nt", "POSIX symlinks")
    def test_posix_links_and_profile(self):
        user_bin = self.home / "bin" / "terraform"
        internal_bin = self.home / ".terraform_bin" / "terraform"
        with patch.multiple(cli, IS_WINDOWS=False, BIN_NAME="terraform",
                            TERRAFORM_BIN=internal_bin, USER_BIN=user_bin), \
                patch.dict(os.environ, SHELL="/bin/zsh"):
            first = self.seed("1.9.8")
            second = self.seed("1.10.5")
            self.assertEqual(cli.main(["1.9.8", "--no-path"]), 0)
            self.assertEqual(user_bin.resolve(), first.resolve())
            profile = self.home / ".zshrc"
            self.assertFalse(profile.exists())
            for _ in range(2):
                self.assertEqual(cli.main(["1.10.5"]), 0)
            for link in (internal_bin, user_bin):
                self.assertTrue(link.is_symlink())
                self.assertEqual(link.resolve(), second.resolve())
            self.assertEqual(profile.read_text().count('export PATH="$HOME/bin:$PATH"'), 1)
        self.persist.assert_not_called()
