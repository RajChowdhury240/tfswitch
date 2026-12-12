# tfswitch

Install and switch between stable Terraform versions from a terminal. Pick a
release from a menu or give an exact version. Each download is cached under
your own profile so you can switch back offline.

Supports native Windows Python in CMD and Git Bash, macOS, and Linux on x86-64
and ARM64 where HashiCorp publishes a matching build. Requires Python 3.7+
and pip. No PowerShell, Windows administrator privileges, or `sudo` required.

## Install

To get the features described here directly from this repository, run these
commands in CMD or Git Bash with a user installation of Windows Python.

```sh
git clone https://github.com/RajChowdhury240/tfswitch.git
cd tfswitch
python -m pip install --user --upgrade .
python -m tfswitch --help
```

Use `py` in place of `python` if you use the Windows Python launcher. If your
Python Scripts directory is on PATH, you can use `tfswitch` anywhere you see
`python -m tfswitch`.

On macOS or Linux, install in an isolated environment with
[pipx](https://pipx.pypa.io/).

```sh
pipx install git+https://github.com/RajChowdhury240/tfswitch.git
tfswitch --help
```

For the latest **published** package, run `python -m pip install --upgrade tfswitch`
in a virtual environment. The Windows and offline options below require
tfswitch 1.2.0 or later. If your package index has an earlier version, use the
repository install above.

## Switch versions

| Command | What happens |
| --- | --- |
| `tfswitch` | Select a stable release from the menu, newest first. |
| `tfswitch 1.10.5` | Switch directly. Download only if that version is missing. |
| `tfswitch --offline` | Choose from the local cache without contacting HashiCorp. |
| `tfswitch 1.10.5 --offline` | Use this cached version or exit with an error. |
| `tfswitch 1.10.5 --no-path` | Switch without editing the registry or shell profile. |

Combine `--offline` and `--no-path` as needed. With no version argument,
tfswitch normally fetches the release index. If the index is unavailable, it
offers cached versions. An exact version skips the index entirely.

The selected version is shared by projects and terminals that use this
account's tfswitch executable. Switching does not edit Terraform project files.

## Windows on a managed laptop

Use **native Windows Python** in either shell. Your organization needs to
permit Python, access to `releases.hashicorp.com` for new downloads, and
execution of Terraform under your profile. Ask IT if any of these are blocked.

Windows uses a regular copy of `terraform.exe`, so creating symlinks and
enabling Developer Mode are unnecessary. By default, tfswitch can add its
directory to the current user's PATH under `HKCU\Environment`. It leaves the
system PATH alone. Reopen your terminal after the first change.

If your organization restricts registry changes, use `--no-path` and the
session commands below. If Windows denies an automatic PATH update, tfswitch
also prints these commands. The PATH changes last until the terminal closes.

### CMD

```bat
python -m tfswitch 1.10.5 --no-path
set "PATH=%APPDATA%\.terraform_bin;%PATH%"
where terraform
terraform -version
```

### Git Bash

```bash
python -m tfswitch 1.10.5 --no-path
export PATH="$(cygpath -u "$APPDATA")/.terraform_bin:$PATH"
type -a terraform
terraform -version
```

If Git Bash exposes a pipe instead of an interactive console, tfswitch offers
a text prompt. Pass the version directly to skip the prompt altogether.

If another installation appears first in `where terraform` or `type -a terraform`,
use the session command for your shell above. Close running Terraform processes
before switching if Windows reports that the executable is in use.

## macOS and Linux

Run `tfswitch` and select a release with the arrow keys and Enter. On first use,
tfswitch can add `~/bin` to PATH in `~/.zshrc` for Zsh or `~/.bashrc` otherwise.
To apply it immediately in the current shell, run

```bash
export PATH="$HOME/bin:$PATH"
terraform -version
```

Use `--no-path` to manage your own shell profile. If a regular file already
occupies either symlink location below, tfswitch stops so you can review it.

## Storage

| Platform | Version cache | Active executable |
| --- | --- | --- |
| Windows | `%APPDATA%\.terraform_versions\<version>\terraform.exe` | `%APPDATA%\.terraform_bin\terraform.exe` |
| macOS and Linux | `~/.terraform_versions/<version>/terraform` | `~/bin/terraform` and `~/.terraform_bin/terraform` both link to the cache |

## Corporate proxies and certificates

HTTPS certificate verification is enabled. If your network requires a proxy
or a custom CA bundle, set the relevant [Requests environment variables](https://requests.readthedocs.io/en/latest/user/advanced/#ssl-cert-verification)
using values supplied by IT. The paths and proxy below are examples.

**CMD**

```bat
set "HTTPS_PROXY=http://proxy.example.com:8080"
set "REQUESTS_CA_BUNDLE=C:\Company\certs\ca-bundle.pem"
```

**Git Bash with Windows Python**

```bash
export HTTPS_PROXY=http://proxy.example.com:8080
export REQUESTS_CA_BUNDLE='C:/Company/certs/ca-bundle.pem'
```

Retry the switch in the same terminal. For a disconnected session, use
`--offline` with a version you already downloaded.

## Development

From the repository root, in a Python virtual environment, run

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

The unit tests use temporary profiles and mock the registry and release server.
Windows CI also downloads Terraform in CMD and switches offline from Git Bash.

<details>
<summary>Terminal screenshots</summary>

![Interactive version selection](https://github.com/user-attachments/assets/ca5f1bc9-fc0c-4079-a2ea-5b1e332c9b61)
![Terraform version switching](https://github.com/user-attachments/assets/3a780cc8-3088-4ab6-8f55-d3638e933532)

</details>
