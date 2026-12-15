"""GitHub release metadata and the Windows installer handoff."""

import base64
import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Optional

from config.version import APP_VERSION


_REPOSITORY = 'mrsaeedi/Window-Screen-Date-Time-Widget'
LATEST_RELEASE_URL = f'https://api.github.com/repos/{_REPOSITORY}/releases/latest'
INSTALLER_NAME = 'ScreenTimeWidget_Setup.exe'


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    size: int
    sha256: str


class MissingInstaller(ValueError):
    """The release does not have a usable Windows installer."""


def _version_tuple(version: str) -> tuple:
    match = re.fullmatch(r'v?([0-9]{1,9})\.([0-9]{1,9})\.([0-9]{1,9})', version)
    if not match:
        raise ValueError('Expected a stable version tag')
    return tuple(map(int, match.groups()))


def parse_latest_release(payload: bytes) -> Optional[Release]:
    release = json.loads(payload)
    if release['draft'] or release['prerelease']:
        return None

    tag = release['tag_name']
    if _version_tuple(tag) <= _version_tuple(APP_VERSION):
        return None

    url = f'https://github.com/{_REPOSITORY}/releases/download/{tag}/{INSTALLER_NAME}'
    for asset in release['assets']:
        if asset['name'] != INSTALLER_NAME:
            continue
        size = asset['size']
        digest = re.fullmatch(r'sha256:([a-fA-F0-9]{64})', asset.get('digest') or '')
        if asset['state'] == 'uploaded' and asset['browser_download_url'] == url and type(size) is int and size > 0 and digest:
            return Release(tag.removeprefix('v'), url, size, digest[1].lower())
    raise MissingInstaller(tag)


def can_install_update() -> bool:
    return sys.platform == 'win32' and getattr(sys, 'frozen', False)


# Runs outside the application so the installer can replace the executable.
# The relaunch uses a fresh PyInstaller extraction after the old one exits.
_INSTALL_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$job = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__JOB__')) | ConvertFrom-Json
$failure = $null
$canRelaunch = $false
try {
    $parent = Get-Process -Id $job.parentPid -ErrorAction SilentlyContinue
    $launcher = Get-Process -Id $job.launcherPid -ErrorAction SilentlyContinue
    if ($parent -and -not $parent.WaitForExit(30000)) {
        throw 'The widget did not exit.'
    }
    if ($launcher -and -not $launcher.HasExited -and $launcher.Path -eq $job.app -and -not $launcher.WaitForExit(30000)) {
        throw 'The widget launcher did not exit.'
    }
    $canRelaunch = $true
    if ((Get-FileHash -LiteralPath $job.installer -Algorithm SHA256).Hash -ne $job.sha256) {
        throw 'Installer checksum mismatch.'
    }
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    $setup = Start-Process -FilePath $job.installer -PassThru -ArgumentList @(
        '/SP-', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
        '/NOCLOSEAPPLICATIONS', '/NORESTARTAPPLICATIONS', '/RESTARTEXITCODE=3010'
    )
    $setup.WaitForExit()
    if ($setup.ExitCode -eq 3010) {
        $failure = $job.restartMessage
        $canRelaunch = $false
    } elseif ($setup.ExitCode -ne 0) {
        throw "Setup exited with code $($setup.ExitCode)."
    }
} catch {
    $failure = $job.failureMessage
} finally {
    Remove-Item -LiteralPath $job.installer -ErrorAction SilentlyContinue
    try { [IO.Directory]::Delete([IO.Path]::GetDirectoryName($job.installer)) } catch {}
}

if ($canRelaunch) {
    try {
        $running = Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($job.app)) -ErrorAction SilentlyContinue |
            Where-Object { $_.Path -eq $job.app }
        if (-not $running) {
            Start-Process -FilePath $job.app -WorkingDirectory ([IO.Path]::GetDirectoryName($job.app))
        }
    } catch {
        $failure = $job.failureMessage
    }
}
if ($failure) {
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show($failure, $job.title)
}
"""


def launch_silent_install(installer: Path, release: Release, labels: dict) -> None:
    if not can_install_update():
        raise OSError('Automatic installation requires the packaged Windows app')

    job = {
        'parentPid': os.getpid(),
        'launcherPid': os.getppid(),
        'app': sys.executable,
        'installer': str(installer),
        'sha256': release.sha256,
        'title': labels['update'],
        'failureMessage': labels['update_install_error'],
        'restartMessage': labels['update_restart_required'],
    }
    payload = base64.b64encode(json.dumps(job).encode('utf-8')).decode('ascii')
    script = _INSTALL_SCRIPT.replace('__JOB__', payload)
    encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    # Do not let PowerShell inherit the frozen widget's DLL search directory.
    set_dll_directory = ctypes.windll.kernel32.SetDllDirectoryW
    set_dll_directory.argtypes = (ctypes.c_wchar_p,)
    bundle_dir = getattr(sys, '_MEIPASS', None)
    if bundle_dir:
        set_dll_directory(None)
    try:
        subprocess.Popen(
            [str(powershell), '-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-EncodedCommand', encoded],
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    finally:
        if bundle_dir:
            set_dll_directory(bundle_dir)
