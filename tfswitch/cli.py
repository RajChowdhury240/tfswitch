import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import requests
from packaging.version import Version

from . import windows

IS_WINDOWS = platform.system() == "Windows"
RELEASES = "https://releases.hashicorp.com/terraform"
STABLE_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")

if IS_WINDOWS:
    _base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    BIN_NAME = "terraform.exe"
else:
    _base = Path.home()
    BIN_NAME = "terraform"

TERRAFORM_DIR = _base / ".terraform_versions"
TERRAFORM_BIN = _base / ".terraform_bin" / BIN_NAME
USER_BIN = Path.home() / "bin" / BIN_NAME


def get_os_arch():
    system = platform.system().lower()
    machine = platform.machine().lower()
    architectures = {
        "x86_64": "amd64", "amd64": "amd64",
        "arm64": "arm64", "aarch64": "arm64",
    }
    if system not in ("darwin", "linux", "windows") or machine not in architectures:
        raise ValueError(f"Unsupported platform: {system}/{machine}")
    return system, architectures[machine]


def stable_versions(names):
    stable = (v for v in names if STABLE_VERSION.fullmatch(v))
    return sorted(stable, key=Version, reverse=True)


def fetch_available_versions():
    response = requests.get(f"{RELEASES}/index.json", timeout=10)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("versions"), dict):
        raise ValueError("Unexpected Terraform release index")
    versions = stable_versions(data["versions"])
    if not versions:
        raise ValueError("No stable releases found in the Terraform release index")
    return versions


def cached_versions():
    if not TERRAFORM_DIR.is_dir():
        return []
    return stable_versions(
        path.name for path in TERRAFORM_DIR.iterdir() if (path / BIN_NAME).is_file()
    )


def version_choices(offline):
    if not offline:
        try:
            return fetch_available_versions()
        except (OSError, ValueError) as exc:
            # Requests network and HTTP errors inherit from OSError.
            print(f"Could not load Terraform releases: {exc}", file=sys.stderr)
            print("Trying cached versions.", file=sys.stderr)

    versions = cached_versions()
    if not versions:
        raise ValueError(
            "No cached versions. Run tfswitch 1.10.5 while online to install one."
        )
    return versions


def select_version(versions):
    # Some Windows terminals (notably MinTTY) expose pipes instead of a console.
    if IS_WINDOWS and not (sys.stdin.isatty() and sys.stdout.isatty()):
        # Keep recent releases closest to the input prompt for long lists.
        print("Available versions:", ", ".join(reversed(versions)))
        choice = input("Enter a Terraform version: ").strip()
        if choice not in versions:
            raise ValueError("Choose a version from the list.")
        return choice

    from InquirerPy import inquirer

    return inquirer.select(message="Select Terraform version:", choices=versions).execute()


def download_terraform(version):
    system, arch = get_os_arch()
    url = f"{RELEASES}/{version}/terraform_{version}_{system}_{arch}.zip"
    print(f"Downloading {url} ...", flush=True)

    # Stage on the same filesystem. An interrupted download never enters the cache.
    TERRAFORM_DIR.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=str(TERRAFORM_DIR)) as temp:
        archive = Path(temp) / "terraform.zip"
        with requests.get(url, stream=True, timeout=60) as response:
            response.raise_for_status()
            with archive.open("wb") as output:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    output.write(chunk)

        with zipfile.ZipFile(archive) as package:
            if BIN_NAME not in package.namelist():
                raise ValueError(f"Terraform archive is missing {BIN_NAME}")
            binary = Path(package.extract(BIN_NAME, temp))
        if not IS_WINDOWS:
            binary.chmod(0o755)
        destination = TERRAFORM_DIR / version / BIN_NAME
        destination.parent.mkdir(parents=True, exist_ok=True)
        binary.replace(destination)


def activate(version):
    cached = TERRAFORM_DIR / version / BIN_NAME
    TERRAFORM_BIN.parent.mkdir(parents=True, exist_ok=True)
    if IS_WINDOWS:
        # Keep the previous executable in place if copying fails or it is in use.
        with TemporaryDirectory(dir=str(TERRAFORM_BIN.parent)) as temp:
            staged = Path(temp) / BIN_NAME
            shutil.copy2(cached, staged)
            try:
                staged.replace(TERRAFORM_BIN)
            except PermissionError as exc:
                raise PermissionError(
                    f"Cannot replace {TERRAFORM_BIN}. Close any running Terraform "
                    f"processes and check write permissions. {exc}"
                ) from exc
        return TERRAFORM_BIN

    USER_BIN.parent.mkdir(parents=True, exist_ok=True)
    for link in (TERRAFORM_BIN, USER_BIN):
        if link.exists() and not link.is_symlink():
            raise FileExistsError(f"Refusing to replace an existing file at {link}")
    for link in (TERRAFORM_BIN, USER_BIN):
        if link.is_symlink():
            link.unlink()
        link.symlink_to(cached)
    return USER_BIN


def configure_unix_path(persist):
    export_line = 'export PATH="$HOME/bin:$PATH"'
    if persist:
        shell = ".zshrc" if os.environ.get("SHELL", "").endswith("zsh") else ".bashrc"
        shell_rc = Path.home() / shell
        if not shell_rc.exists() or export_line not in shell_rc.read_text():
            with shell_rc.open("a") as profile:
                profile.write(f"\n# Added by tfswitch\n{export_line}\n")
            print(f"Added ~/bin to PATH in {shell_rc}. Restart your shell to apply.")
    print(f"To use this version in the current shell, run {export_line}")


def switch_terraform(version, offline=False, persist=True):
    if not STABLE_VERSION.fullmatch(version):
        raise ValueError("Expected a stable Terraform version such as 1.10.5.")
    if not (TERRAFORM_DIR / version / BIN_NAME).is_file():
        if offline:
            raise ValueError(
                f"Terraform {version} is not cached. Run without --offline to download it."
            )
        download_terraform(version)

    active = activate(version)
    # Terraform itself normally contacts Checkpoint when displaying its version.
    subprocess.run(
        [str(active), "-v"], check=True, env=dict(os.environ, CHECKPOINT_DISABLE="1")
    )
    print(f"Switched to Terraform {version} at {active}")

    found = shutil.which("terraform")
    if found and Path(found) == active:
        return
    if found:
        print(f"Your PATH currently selects {found}.", file=sys.stderr)
    if IS_WINDOWS:
        windows.configure_path(active.parent, persist)
    else:
        configure_unix_path(persist)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="tfswitch", description="Install and switch Terraform versions."
    )
    parser.add_argument(
        "version", nargs="?", help="stable version (e.g. 1.10.5), or omit to choose"
    )
    parser.add_argument("--offline", action="store_true", help="only use cached versions")
    parser.add_argument(
        "--no-path", action="store_true", help="skip registry and shell profile changes"
    )
    args = parser.parse_args(argv)

    try:
        version = args.version
        if version is None:
            version = select_version(version_choices(args.offline))
        switch_terraform(version, offline=args.offline, persist=not args.no_path)
    except KeyboardInterrupt:
        return 130
    except EOFError:
        print("No interactive input. Try tfswitch 1.10.5.", file=sys.stderr)
        return 1
    except requests.exceptions.SSLError as exc:
        print(f"tfswitch: {exc}", file=sys.stderr)
        print("Check your CA bundle and REQUESTS_CA_BUNDLE.", file=sys.stderr)
        return 1
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        print(f"tfswitch: {exc}", file=sys.stderr)
        return 1
    return 0
