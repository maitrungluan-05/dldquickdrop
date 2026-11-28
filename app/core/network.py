"""Network discovery and port availability helpers."""

from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
import sys


def _is_usable_lan_ip(ip: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(ip)
    except ipaddress.AddressValueError:
        return False
    return not (addr.is_loopback or addr.is_link_local or addr.is_unspecified)


def get_primary_lan_ip() -> str:
    """Detect the active LAN IPv4 address using outbound route inspection."""
    sock: socket.socket | None = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.5)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if _is_usable_lan_ip(ip):
            return ip
    except OSError:
        pass
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    try:
        _, _, ip_list = socket.gethostbyname_ex(socket.gethostname())
        for ip in ip_list:
            if _is_usable_lan_ip(ip):
                return ip
    except OSError:
        pass

    return "127.0.0.1"


def _parse_windows_ipconfig() -> list[dict[str, str]]:
    """Parse active IPv4 adapters from Windows ipconfig without spawning a visible window."""
    if sys.platform != "win32":
        return []
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            ["ipconfig"],
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=creationflags,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    if proc.returncode != 0:
        return []

    results: list[dict[str, str]] = []
    current_adapter = "Unknown Adapter"
    for line in proc.stdout.splitlines():
        stripped = line.strip()
        if not line.startswith(" ") and line.strip().endswith(":"):
            current_adapter = line.strip().rstrip(":")
            # Clean up prefix like "Wireless LAN adapter Wi-Fi" -> "Wi-Fi"
            for prefix in (
                "Wireless LAN adapter ",
                "Ethernet adapter ",
                "Unknown adapter ",
            ):
                if current_adapter.startswith(prefix):
                    current_adapter = current_adapter[len(prefix) :]
                    break
        elif "IPv4 Address" in stripped or "IPv4-Adresse" in stripped:
            match = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", stripped)
            if match:
                ip = match.group(1)
                if _is_usable_lan_ip(ip):
                    results.append({"interface": current_adapter, "ip": ip})
    return results


def list_lan_ipv4_addresses() -> list[dict[str, str]]:
    """Return candidate LAN IPv4 interfaces with primary active route marked first."""
    primary = get_primary_lan_ip()
    candidates: list[dict[str, str]] = []
    seen_ips: set[str] = set()

    for item in _parse_windows_ipconfig():
        ip = item["ip"]
        if ip not in seen_ips:
            seen_ips.add(ip)
            candidates.append(
                {
                    "interface": item["interface"],
                    "ip": ip,
                    "is_primary": "true" if ip == primary else "false",
                }
            )

    try:
        _, _, host_ips = socket.gethostbyname_ex(socket.gethostname())
        for ip in host_ips:
            if _is_usable_lan_ip(ip) and ip not in seen_ips:
                seen_ips.add(ip)
                candidates.append(
                    {
                        "interface": "Network Adapter",
                        "ip": ip,
                        "is_primary": "true" if ip == primary else "false",
                    }
                )
    except OSError:
        pass

    if primary != "127.0.0.1" and primary not in seen_ips:
        candidates.insert(
            0,
            {"interface": "Primary Route", "ip": primary, "is_primary": "true"},
        )

    candidates.sort(key=lambda x: (x["is_primary"] != "true", x["interface"]))
    return candidates


def resolve_advertised_ip(preferred_interface: str) -> str:
    """Resolve the IP address to embed in pairing QR codes based on user preference."""
    candidates = list_lan_ipv4_addresses()
    if preferred_interface and preferred_interface != "auto":
        for item in candidates:
            if item["ip"] == preferred_interface or item["interface"] == preferred_interface:
                return item["ip"]
        if _is_usable_lan_ip(preferred_interface):
            return preferred_interface
    return get_primary_lan_ip()


def is_port_available(host: str, port: int) -> tuple[bool, str | None]:
    """Check if TCP port can be bound on the given host."""
    sock: socket.socket | None = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind((host, port))
        return True, None
    except OSError as exc:
        return False, str(exc)
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
