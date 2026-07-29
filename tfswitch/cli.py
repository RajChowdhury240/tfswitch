import os
import platform
import re
import requests
import zipfile
import shutil
import subprocess
import urllib3
from pathlib import Path
from InquirerPy import inquirer
from packaging import version as pkg_version

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

IS_WINDOWS = platform.system().lower() == "windows"

if IS_WINDOWS:
    _appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    TERRAFORM_DIR = _appdata / ".terraform_versions"
    TERRAFORM_BIN = _appdata / ".terraform_bin" / "terraform.exe"
    USER_BIN = Path.home() / "bin" / "terraform.exe"
    BIN_NAME = "terraform.exe"
else:
    TERRAFORM_DIR = Path.home() / ".terraform_versions"
    TERRAFORM_BIN = Path.home() / ".terraform_bin" / "terraform"
    USER_BIN = Path.home() / "bin" / "terraform"
    BIN_NAME = "terraform"


def get_os_arch():
    system = platform.system().lower()
    arch = platform.machine().lower()

    if system == "darwin":
        system = "darwin"
    elif system == "linux":
        system = "linux"
    elif system == "windows":
        system = "windows"
    else:
        raise Exception(f"Unsupported system: {system}")

    if arch in ("x86_64", "amd64"):
        arch = "amd64"
    elif arch in ("arm64", "aarch64"):
        arch = "arm64"
    else:
        raise Exception(f"Unsupported arch: {arch}")

    return system, arch


def fetch_available_versions():
    url = "https://releases.hashicorp.com/terraform/index.json"
    r = requests.get(url, verify=False, timeout=10)
    data = r.json()["versions"]

    versions = []
    for v in data.keys():
        try:
            pkg_version.parse(v)
            if "beta" not in v and "rc" not in v and "alpha" not in v:
                versions.append(v)
        except Exception:
            continue

    return sorted(versions, key=pkg_version.parse, reverse=True)


def download_terraform(version: str):
    system, arch = get_os_arch()
    url = f"https://releases.hashicorp.com/terraform/{version}/terraform_{version}_{system}_{arch}.zip"
    print(f"Downloading {url} ...")

    r = requests.get(url, stream=True, verify=False, timeout=60)
    if r.status_code != 200:
        raise Exception(f"Terraform {version} not found!")

    zip_path = TERRAFORM_DIR / f"terraform_{version}.zip"
    TERRAFORM_DIR.mkdir(parents=True, exist_ok=True)

    with open(zip_path, "wb") as f:
        shutil.copyfileobj(r.raw, f)

    extract_path = TERRAFORM_DIR / version
    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        zip_ref.extractall(extract_path)

    os.remove(zip_path)

    terraform_bin = extract_path / BIN_NAME
    if not IS_WINDOWS:
        terraform_bin.chmod(0o755)

    print(f"Terraform {version} installed at {extract_path}")


def add_to_user_path_windows(target_dir: str):
    result = subprocess.run(
        ["reg", "query", "HKCU\\Environment", "/v", "Path"],
        capture_output=True, text=True, timeout=10
    )
    current = ""
    for line in result.stdout.splitlines():
        m = re.search(r"Path\s+REG_(?:EXPAND_)?SZ\s+(.+)", line)
        if m:
            current = m.group(1).strip()
            break

    parts = current.split(";") if current else []
    if target_dir in parts:
        return

    new_path = f"{current};{target_dir}" if current else target_dir
    subprocess.run(["setx", "PATH", new_path], capture_output=True, timeout=10)


def update_symlinks(version: str):
    bin_path = TERRAFORM_DIR / version / BIN_NAME

    if IS_WINDOWS:
        target_dir = TERRAFORM_BIN.parent
        target_dir.mkdir(parents=True, exist_ok=True)
        if TERRAFORM_BIN.exists():
            TERRAFORM_BIN.unlink()
        shutil.copy2(bin_path, TERRAFORM_BIN)

        add_to_user_path_windows(str(target_dir.resolve()))
    else:
        target_dir = TERRAFORM_BIN.parent
        target_dir.mkdir(parents=True, exist_ok=True)
        if TERRAFORM_BIN.exists() or TERRAFORM_BIN.is_symlink():
            TERRAFORM_BIN.unlink()
        TERRAFORM_BIN.symlink_to(bin_path)

        user_bin_dir = USER_BIN.parent
        user_bin_dir.mkdir(parents=True, exist_ok=True)
        if USER_BIN.exists() or USER_BIN.is_symlink():
            USER_BIN.unlink()
        USER_BIN.symlink_to(bin_path)
        USER_BIN.chmod(0o755)

        shell_rc = Path.home() / (".zshrc" if os.environ.get("SHELL", "").endswith("zsh") else ".bashrc")
        export_line = 'export PATH="$HOME/bin:$PATH"'
        if not shell_rc.exists() or export_line not in shell_rc.read_text():
            with open(shell_rc, "a") as f:
                f.write(f"\n# Added by tfswitch\n{export_line}\n")
            print(f"Added ~/bin to PATH in {shell_rc}, restart your shell to apply.")

    print(f"Switched to Terraform {version}")


def switch_terraform(version: str):
    bin_path = TERRAFORM_DIR / version / BIN_NAME
    if not bin_path.exists():
        download_terraform(version)

    update_symlinks(version)

    try:
        subprocess.run([str(USER_BIN if IS_WINDOWS else USER_BIN), "-v"], check=False)
    except Exception as e:
        print(f"Could not run terraform: {e}")


def main():
    available = fetch_available_versions()

    choice = inquirer.select(
        message="Select Terraform version:",
        choices=[{"name": v, "value": v} for v in available],
    ).execute()

    switch_terraform(choice)
