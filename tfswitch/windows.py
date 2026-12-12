"""User PATH configuration for native Windows Python, including Git Bash."""

import ntpath
import sys


def normalize(path):
    return ntpath.normcase(ntpath.normpath(path.strip().strip('"')))


def add_to_user_path(target_dir):
    """Update only HKCU, preserving the original value and its registry type."""
    import winreg

    access = winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, access) as key:
        try:
            current, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current, kind = "", winreg.REG_EXPAND_SZ

        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            raise OSError("Unexpected registry type for the user PATH")

        target = normalize(target_dir)
        for part in current.split(";"):
            if kind == winreg.REG_EXPAND_SZ:
                part = winreg.ExpandEnvironmentStrings(part)
            if normalize(part) == target:
                return False

        updated = target_dir + (";" + current if current else "")
        winreg.SetValueEx(key, "Path", 0, kind, updated)
    return True


def notify_environment_change():
    """Ask desktop applications to refresh the environment for new terminals."""
    try:
        import ctypes

        # HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG
        return ctypes.windll.user32.SendMessageTimeoutW(
            0xFFFF, 0x001A, 0, "Environment", 0x0002, 1000, None
        )
    except (OSError, AttributeError, ImportError):
        return False


def configure_path(target_dir, persist):
    if persist:
        try:
            if add_to_user_path(str(target_dir)):
                print(f"Added {target_dir} to your user PATH.")
                if notify_environment_change():
                    print("Reopen your terminal to pick up the change.")
                else:
                    print("You may need to sign out and back in to refresh PATH.")
        except (OSError, ImportError) as exc:
            print(f"Could not update your Windows user PATH: {exc}", file=sys.stderr)

    print("Choose the command for your current terminal.")
    print(r'  CMD:      set "PATH=%APPDATA%\.terraform_bin;%PATH%"')
    print('  Git Bash: export PATH="$(cygpath -u "$APPDATA")/.terraform_bin:$PATH"')
