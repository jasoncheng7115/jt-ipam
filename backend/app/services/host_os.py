"""jt-ipam 主機的作業系統家族：給人看的套件名稱與安裝指令要對得上這台主機。

判斷規則與 scripts/guacd/os-tag.sh 相同（安裝腳本、guacd 預編都看那一份）：
- debian：Debian、Ubuntu 與 ID_LIKE 是它們的衍生版 → apt、Debian 的套件名
- el：RHEL、Rocky、AlmaLinux、CentOS Stream、Oracle Linux（或 ID_LIKE 含 rhel）→ dnf、RHEL 的套件名
- other：其他（Fedora 不算 RHEL 系：套件版本與命名都不同）
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

OS_RELEASE = Path("/etc/os-release")

#: Debian 套件名 → RHEL 系的名稱；沒列的兩邊同名
_EL_NAMES = {
    "snmp": "net-snmp-utils",
    "iputils-ping": "iputils",
    "iputils-tracepath": "iputils",
    "freeipmi-tools": "freeipmi",
    "krb5-user": "krb5-workstation",
    "libkrb5-dev": "krb5-devel",
}


def _fields(path: Path) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    out: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, val = line.partition("=")
        if sep:
            out[key.strip()] = val.strip().strip("\"'")
    return out


def os_family(path: Path = OS_RELEASE) -> str:
    f = _fields(path)
    os_id = f.get("ID", "")
    like = f.get("ID_LIKE", "").split()
    if os_id in ("debian", "ubuntu"):
        return "debian"
    if os_id in ("rhel", "rocky", "almalinux", "centos", "ol"):
        return "el"
    if os_id == "fedora":
        return "other"
    if "rhel" in like:
        return "el"
    if "debian" in like or "ubuntu" in like:
        return "debian"
    return "other"


def package_name(debian_name: str, path: Path = OS_RELEASE) -> str:
    """Debian 的套件名換成這台主機上的名稱。"""
    if os_family(path) != "el":
        return debian_name
    if debian_name == "fonts-noto-cjk":
        # 同一套 Noto Sans CJK：EL9 叫 -ttc-fonts，EL10 改名（安裝腳本的 ensure_report_font 同樣這樣挑）
        major = _fields(path).get("VERSION_ID", "").split(".")[0]
        return "google-noto-sans-cjk-ttc-fonts" if major == "9" else "google-noto-sans-cjk-fonts"
    return _EL_NAMES.get(debian_name, debian_name)


def install_cmd(debian_names: Iterable[str], path: Path = OS_RELEASE) -> str:
    """照著貼就能裝的指令（套件名已換成這台主機的）。"""
    names = " ".join(package_name(n, path) for n in debian_names)
    tool = "dnf" if os_family(path) == "el" else "apt-get"
    return f"sudo {tool} install -y {names}"
