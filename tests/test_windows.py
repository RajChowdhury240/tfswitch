import sys
import unittest
from unittest.mock import MagicMock, patch

from tfswitch import windows


class UserPathTests(unittest.TestCase):
    target = r"C:\Users\A User\AppData\Roaming\.terraform_bin"

    def setUp(self):
        self.reg = MagicMock(KEY_QUERY_VALUE=1, KEY_SET_VALUE=2, REG_SZ=1, REG_EXPAND_SZ=2)
        self.reg.ExpandEnvironmentStrings.side_effect = lambda s: s.replace(
            "%APPDATA%", r"C:\Users\A User\AppData\Roaming"
        )
        modules = patch.dict(sys.modules, winreg=self.reg)
        modules.start()
        self.addCleanup(modules.stop)
        self.key = self.reg.OpenKey.return_value.__enter__.return_value

    def test_preserves_long_path_variables_and_type(self):
        original = r"%USERPROFILE%\bin;" + r"C:\Some Tools;" * 120
        self.reg.QueryValueEx.return_value = original, self.reg.REG_EXPAND_SZ
        self.assertTrue(windows.add_to_user_path(self.target))
        self.reg.OpenKey.assert_called_once_with(self.reg.HKEY_CURRENT_USER, "Environment", 0, 3)
        self.reg.SetValueEx.assert_called_once_with(
            self.key, "Path", 0, self.reg.REG_EXPAND_SZ, self.target + ";" + original
        )

    def test_mixed_case_quoted_expanded_path_is_not_duplicated(self):
        self.reg.QueryValueEx.return_value = (
            r'C:\Tools;"%APPDATA%\.TERRAFORM_BIN\"', self.reg.REG_EXPAND_SZ
        )
        self.assertFalse(windows.add_to_user_path(self.target))
        self.reg.SetValueEx.assert_not_called()

    def test_plain_string_type_is_preserved(self):
        self.reg.QueryValueEx.return_value = r"C:\Tools", self.reg.REG_SZ
        windows.add_to_user_path(self.target)
        self.reg.SetValueEx.assert_called_once_with(
            self.key, "Path", 0, self.reg.REG_SZ, self.target + r";C:\Tools"
        )

    def test_missing_user_path_is_created(self):
        self.reg.QueryValueEx.side_effect = FileNotFoundError
        windows.add_to_user_path(self.target)
        self.reg.SetValueEx.assert_called_once_with(
            self.key, "Path", 0, self.reg.REG_EXPAND_SZ, self.target
        )

    def test_unreadable_path_is_never_overwritten(self):
        self.reg.QueryValueEx.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            windows.add_to_user_path(self.target)
        self.reg.SetValueEx.assert_not_called()

    def test_unexpected_type_is_never_overwritten(self):
        self.reg.QueryValueEx.return_value = [r"C:\Tools"], 7
        with self.assertRaises(OSError):
            windows.add_to_user_path(self.target)
        self.reg.SetValueEx.assert_not_called()
