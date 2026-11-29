"""Clean Windows system integration: HKCU Run registry autostart and Private LAN Firewall."""

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger("quickdrop.system")

_RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE_NAME = "DLDQuickDrop"
_FIREWALL_RULE_PREFIX = "DLD QuickDrop LAN Receiver"


def get_autostart_command(start_minimized: bool = True) -> str:
    """Build the silent launcher command registered under HKCU Run."""
    if getattr(sys, "frozen", False):
        cmd = f'"{Path(sys.executable).resolve()}"'
    else:
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        runner = pythonw if pythonw.is_file() else Path(sys.executable)
        entry = Path(__file__).resolve().parent.parent.parent / "run_app.py"
        cmd = f'"{runner}" "{entry}"'
    if start_minimized:
        cmd += " --minimized"
    return cmd


def is_windows_autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, _RUN_VALUE_NAME)
            return bool(str(val).strip())
    except FileNotFoundError:
        return False
    except OSError:
        return False


def _remove_legacy_startup_shortcut() -> None:
    """Clean up any old Startup folder .lnk so HKCU Run doesn't double-launch."""
    if sys.platform != "win32":
        return
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return
    legacy_lnk = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "DLD QuickDrop.lnk"
    try:
        legacy_lnk.unlink(missing_ok=True)
    except OSError:
        pass


def set_windows_autostart(enabled: bool, start_minimized: bool = True) -> tuple[bool, str | None]:
    """Register or unregister silent background startup in Windows Current User Run Registry."""
    if sys.platform != "win32":
        return True, None
    try:
        import winreg

        _remove_legacy_startup_shortcut()
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                cmd = get_autostart_command(start_minimized=start_minimized)
                winreg.SetValueEx(key, _RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
                logger.info("Registered Windows auto-start in HKCU Run")
            else:
                try:
                    winreg.DeleteValue(key, _RUN_VALUE_NAME)
                    logger.info("Removed Windows auto-start from HKCU Run")
                except FileNotFoundError:
                    pass
        return True, None
    except OSError as exc:
        logger.warning("Failed to update HKCU Run registry: %s", exc)
        return False, str(exc)


def is_process_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def firewall_rule_name(port: int) -> str:
    return f"{_FIREWALL_RULE_PREFIX} (TCP {int(port)})"


def check_windows_firewall_rule(port: int) -> bool:
    """Return True if an inbound allow rule exists for the specified TCP port."""
    if sys.platform != "win32":
        return True
    name = firewall_rule_name(port)
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            ["netsh", "advfirewall", "firewall", "show", "rule", f"name={name}"],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=creationflags,
        )
        return proc.returncode == 0 and name.lower() in proc.stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return False


def configure_windows_firewall(port: int, allow_uac_prompt: bool = False) -> tuple[bool, str]:
    """Create or refresh a Private-profile Windows Defender Firewall inbound rule for TCP port."""
    if sys.platform != "win32":
        return True, "Non-Windows platform."

    port = int(port)
    name = firewall_rule_name(port)
    mdns_rule = "DLD QuickDrop mDNS Discovery (UDP 5353)"
    ps_cmd = (
        f"$r='{name}'; $m='{mdns_rule}'; "
        f"Get-NetFirewallRule -DisplayName $r,$m -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue; "
        f"New-NetFirewallRule -DisplayName $r -Direction Inbound -Protocol TCP -LocalPort {port} -Action Allow -Profile Private | Out-Null; "
        f"New-NetFirewallRule -DisplayName $m -Direction Inbound -Protocol UDP -LocalPort 5353 -Action Allow -Profile Private | Out-Null"
    )
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    if is_process_admin():
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=creationflags,
            )
            if proc.returncode == 0:
                return True, f"Firewall rule '{name}' configured for Private network."
            return False, proc.stderr.strip() or "Failed to configure firewall rule."
        except (OSError, subprocess.SubprocessError) as exc:
            return False, str(exc)

    if not allow_uac_prompt:
        return (
            False,
            "Administrator permission is required to modify Windows Firewall. Use Settings -> Configure LAN Firewall.",
        )

    # Request native Windows UAC elevation only when triggered explicitly by user button
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            "powershell.exe",
            f'-NoProfile -ExecutionPolicy Bypass -Command "{ps_cmd}"',
            None,
            0,
        )
        if rc > 32:
            return True, f"Requested Windows Firewall configuration for TCP port {port}."
        return False, "Administrator UAC prompt was cancelled or declined."
    except Exception as exc:
        return False, str(exc)
