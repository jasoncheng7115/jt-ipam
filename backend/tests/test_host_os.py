"""jt-ipam 主機的作業系統家族：提示裡的套件名稱與安裝指令要對得上這台主機。

規則與 scripts/guacd/os-tag.sh 相同（安裝腳本也是看它）：Debian／Ubuntu 用 apt 與 Debian 的套件名，
RHEL 系（RHEL、Rocky、AlmaLinux、CentOS Stream、Oracle Linux）用 dnf 與 RHEL 的套件名。
在 Rocky 上叫人 `apt install fonts-noto-cjk`，等於沒給答案。
"""

from pathlib import Path

import pytest
from app.services import host_os


def _osr(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "os-release"
    p.write_text(body)
    return p


@pytest.mark.parametrize(
    ("body", "family"),
    [
        ('ID=debian\nVERSION_ID="12"\n', "debian"),
        ('ID=ubuntu\nID_LIKE=debian\nVERSION_ID="24.04"\n', "debian"),
        ('ID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID="22"\n', "debian"),
        ('ID="rocky"\nID_LIKE="rhel centos fedora"\nVERSION_ID="9.9"\n', "el"),
        ('ID="almalinux"\nID_LIKE="rhel centos fedora"\nVERSION_ID="10.3"\n', "el"),
        ('ID="rhel"\nID_LIKE="fedora"\nVERSION_ID="9.6"\n', "el"),
        ('ID="ol"\nID_LIKE="fedora"\nVERSION_ID="9.5"\n', "el"),
        ("ID=fedora\nVERSION_ID=43\n", "other"),
    ],
)
def test_family(tmp_path, body, family):
    assert host_os.os_family(_osr(tmp_path, body)) == family


def test_missing_os_release_is_other(tmp_path):
    assert host_os.os_family(tmp_path / "nope") == "other"


def test_package_names_follow_the_family(tmp_path):
    deb = _osr(tmp_path, 'ID=debian\nVERSION_ID="13"\n')
    assert host_os.package_name("snmp", deb) == "snmp"
    assert host_os.package_name("fonts-noto-cjk", deb) == "fonts-noto-cjk"
    el9 = _osr(tmp_path, 'ID="rocky"\nID_LIKE="rhel centos fedora"\nVERSION_ID="9.9"\n')
    assert host_os.package_name("snmp", el9) == "net-snmp-utils"
    # EL9 叫 -ttc-fonts，EL10 改名（安裝腳本 ensure_report_font 也是這樣挑）
    assert host_os.package_name("fonts-noto-cjk", el9) == "google-noto-sans-cjk-ttc-fonts"
    el10 = _osr(tmp_path, 'ID="almalinux"\nID_LIKE="rhel centos fedora"\nVERSION_ID="10.3"\n')
    assert host_os.package_name("fonts-noto-cjk", el10) == "google-noto-sans-cjk-fonts"
    # 沒有對照的名稱照原樣（兩邊同名，例如 xclip）
    assert host_os.package_name("xclip", el10) == "xclip"


def test_install_command(tmp_path):
    deb = _osr(tmp_path, 'ID=ubuntu\nID_LIKE=debian\nVERSION_ID="24.04"\n')
    assert host_os.install_cmd(["fonts-noto-cjk"], deb) == "sudo apt-get install -y fonts-noto-cjk"
    el = _osr(tmp_path, 'ID="rocky"\nID_LIKE="rhel centos fedora"\nVERSION_ID="9.9"\n')
    assert host_os.install_cmd(["snmp", "fonts-noto-cjk"], el) == (
        "sudo dnf install -y net-snmp-utils google-noto-sans-cjk-ttc-fonts"
    )
