"""守門：Sunshine Gateway 的安裝——選用元件，裝不起來不可以擋住安裝或升級，也不可以對外開放。"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess

import pytest

from app.core.config import Settings
from app.services import sunshine_gateway as gw

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "scripts" / "sunshine-gateway"
UNIT = (ROOT / "deploy/systemd/jt-ipam-sunshine-gateway.service").read_text(encoding="utf-8")
CONFIG = json.loads((ROOT / "deploy/systemd/jt-ipam-sunshine-gateway.json").read_text(encoding="utf-8"))


def _install(tmp_path: pathlib.Path, tarball: pathlib.Path | str) -> subprocess.CompletedProcess[str]:
    """只跑到取得檔案為止：這幾種情況都不該碰到系統（curl／systemctl 換成會留下痕跡的假指令）。"""
    script = f"""
        source '{ROOT}/scripts/jt-ipam.sh'
        SUNSHINE_PREFIX='{tmp_path}/prefix'; SUNSHINE_STATE='{tmp_path}/state'
        curl() {{ return 22; }}
        systemctl() {{ echo "systemctl $*" >> '{tmp_path}/touched'; }}
        install_sunshine_gateway '{tmp_path}' '{tmp_path}/backend.env' nobody '{tarball}'
        echo "went on"
    """
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=60)  # noqa: S603, S607


@pytest.mark.parametrize("case", ["offline", "missing", "tampered"])
def test_a_failed_install_only_warns(tmp_path, case) -> None:
    given = ""
    if case == "missing":
        given = tmp_path / "nope.tar.gz"
    elif case == "tampered":
        given = tmp_path / "moonlight.tar.gz"
        given.write_bytes(b"not the release")
    r = _install(tmp_path, given)
    text = r.stdout + r.stderr
    assert r.returncode == 0 and "went on" in r.stdout
    assert ("checksum mismatch" if case == "tampered" else "could not get") in text and "--sunshine-tarball" in text
    assert not (tmp_path / "prefix").exists() and not (tmp_path / "touched").exists()
    assert not (tmp_path / "sunshine-gateway.secret").exists()


def test_release_is_pinned_for_both_architectures() -> None:
    env = (SRC / "source.env").read_text(encoding="utf-8")
    version = re.search(r"^SUNSHINE_GATEWAY_VERSION=(\S+)$", env, re.M).group(1)
    assert re.search(rf"^SUNSHINE_GATEWAY_URL=https://github\.com/\S+/v{re.escape(version)}$", env, re.M)
    sums = dict(reversed(line.split()) for line in (SRC / "SHA256SUMS").read_text().splitlines())
    assert set(sums) == {f"moonlight-web-{a}-unknown-linux-musl.tar.gz" for a in ("x86_64", "aarch64")}
    assert all(re.fullmatch(r"[0-9a-f]{64}", v) for v in sums.values())


def test_it_listens_on_loopback_where_the_backend_looks_for_it() -> None:
    bind = CONFIG["web_server"]["bind_address"]
    assert bind.startswith("127.0.0.1:")
    assert Settings.model_fields["sunshine_gateway_url"].default == f"http://{bind}"
    assert gw.GATEWAY_USER == CONFIG["moonlight"]["pair_device_name"] == "jt-ipam"
    assert CONFIG["webrtc"]["ice_servers"] == [] and CONFIG["web_server"]["first_login_create_admin"] is True


def test_the_service_is_locked_down() -> None:
    for line in ("DynamicUser=yes", "NoNewPrivileges=yes", "CapabilityBoundingSet=", "ProtectSystem=strict",
                 "StateDirectoryMode=0700", "PrivateDevices=yes", "UMask=0077"):
        assert f"\n{line}\n" in UNIT, line
    assert "InaccessiblePaths=-/etc/jt-ipam" in UNIT


def test_uninstall_removes_the_service_and_the_pairing_keys() -> None:
    text = (ROOT / "scripts/jt-ipam.sh").read_text(encoding="utf-8")
    body = text[text.index("cmd_uninstall()"):]
    assert "jt-ipam-sunshine-gateway.service" in body and 'rm -rf "$SUNSHINE_PREFIX"' in body
