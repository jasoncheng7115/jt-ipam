"""轉送節點的檔案包（簽章、完整性）、安裝程式的守門，以及連線頁的 CSP。"""
from __future__ import annotations

import base64
import hashlib
import io
import os
import re
import subprocess
import tarfile
import uuid
from pathlib import Path

import pytest
from app.models.relay_node import RelayNode
from app.services import relay_program

from tests.test_python_agent_trust import SCAN, _load

ROOT = Path(__file__).resolve().parents[2]
INSTALLER = ROOT / "agent" / "jt-ipam-relay-node-installer.sh"
JT_IPAM = ROOT / "scripts" / "jt-ipam.sh"


def _sums() -> dict[str, str]:
    lines = [x for x in relay_program.MANIFEST.read_text().splitlines() if not x.startswith("#")]
    return {name: digest for digest, name in (x.split("  ", 1) for x in lines)}


def test_the_signed_list_matches_the_files() -> None:
    for name, digest in _sums().items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, f"{name} 改過沒重簽：跑 scripts/sign-agents.sh"
    assert re.match(r"# serial \d{10}\n", relay_program.MANIFEST.read_text())
    sig = relay_program.SIGNATURE.read_text()
    assert _load(SCAN)._verify_signature(relay_program.MANIFEST.read_bytes(), sig)
    base64.b64decode(sig, validate=False)


def test_the_package_has_everything_the_installer_uses() -> None:
    names = set(_sums())
    text = INSTALLER.read_text()
    used = set(re.findall(r'\$REPO_ROOT/((?:scripts|agent|deploy)/[\w./-]+)', text))
    for lib in ("scripts/guacd/install.sh", "scripts/sunshine-gateway/install.sh"):
        used |= set(re.findall(r'\$REPO_ROOT/((?:scripts|agent|deploy)/[\w./-]+\.\w+|scripts/guacd/SHA256SUMS)',
                               (ROOT / lib).read_text()))
    assert used
    assert {u for u in used if not u.endswith(("/", "scripts/sunshine-gateway"))} <= names
    assert {f"deploy/systemd/jt-ipam-relay-{u}" for u in ("node.service", "update.service", "update.timer")} <= names


@pytest.mark.anyio
async def test_the_package_is_served_as_listed(client) -> None:
    raw = (await client.get("/api/v1/relay-node/package.tar.gz")).content
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        got = {m.name: hashlib.sha256(tar.extractfile(m).read()).hexdigest() for m in tar}  # type: ignore[union-attr]
    assert got == _sums()
    assert (await client.get("/api/v1/relay-node/package.sha256")).content == relay_program.MANIFEST.read_bytes()
    assert (await client.get("/api/v1/relay-node/installer.sh")).text.startswith("#!/usr/bin/env bash")


def _bash(tmp: Path, body: str) -> subprocess.CompletedProcess[str]:
    """安裝程式的函式單獨跑：把最後一行的 main 拿掉再 source。"""
    lib = tmp / "installer.sh"
    lib.write_text(INSTALLER.read_text().replace('\nmain "$@"\n', "\n"))
    return subprocess.run(["bash", "-c", f". '{lib}'\nDEST='{tmp}/dest'\n{body}"],  # noqa: S603, S607
                          capture_output=True, text=True, timeout=60)


def test_only_a_signed_and_newer_list_is_accepted(tmp_path) -> None:
    (tmp_path / "dest").mkdir()
    m, sig = relay_program.MANIFEST, relay_program.SIGNATURE
    check = f"verify_list '{m}' '{sig}' && echo accepted"
    assert "accepted" in _bash(tmp_path, check).stdout
    changed = tmp_path / "changed"
    changed.write_text(m.read_text().replace("# serial 1", "# serial 9"))
    r = _bash(tmp_path, f"verify_list '{changed}' '{sig}' && echo accepted")
    assert "accepted" not in r.stdout
    assert "signature" in r.stderr
    (tmp_path / "dest" / "package.sha256").write_text("# serial 99999999999\n")
    r = _bash(tmp_path, check)
    assert "accepted" not in r.stdout
    assert "older" in r.stderr


def test_a_package_with_other_content_is_refused(tmp_path) -> None:
    good, out = tmp_path / "p.tgz", tmp_path / "out"
    good.write_bytes(relay_program.package())
    out.mkdir()
    r = _bash(tmp_path, f"unpack '{relay_program.MANIFEST}' '{good}' '{out}' && echo fine")
    assert "fine" in r.stdout, r.stderr
    bad = tmp_path / "bad.tgz"
    with tarfile.open(bad, "w:gz") as tar:
        for name in _sums():
            raw = (ROOT / name).read_bytes() + (b"#x" if name.endswith("relay.py") else b"")
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            tar.addfile(info, io.BytesIO(raw))
        extra = tarfile.TarInfo("../../outside")
        extra.size = 1
        tar.addfile(extra, io.BytesIO(b"x"))
    (tmp_path / "out2" / "deep").mkdir(parents=True)
    r = _bash(tmp_path, f"unpack '{relay_program.MANIFEST}' '{bad}' '{tmp_path}/out2/deep' && echo fine")
    assert "fine" not in r.stdout
    assert "checksum mismatch" in r.stderr
    assert not (tmp_path / "outside").exists()


def test_the_installer_is_valid_bash_and_does_nothing_when_cut_off() -> None:
    text = INSTALLER.read_text()
    assert subprocess.run(["bash", "-n", str(INSTALLER)]).returncode == 0  # noqa: S603, S607
    assert text.rstrip().endswith('main "$@"')


# ── 連線頁 ──

def _directive(csp: str, name: str) -> str:
    return next(d.strip() for d in csp.split(";") if d.strip().startswith(name))


@pytest.mark.anyio
@pytest.mark.skipif(not (ROOT / "frontend/dist/index.html").is_file(), reason="frontend/dist 未建置")
async def test_console_pages_may_connect_to_enabled_nodes_only(client, db_session) -> None:
    on = RelayNode(name="a", public_url="https://on.example.net:8443", enabled=True)
    off = RelayNode(name="b", public_url="https://off.example.net", enabled=False)
    db_session.add_all([on, off])
    await db_session.commit()
    for kind in ("rdp", "vnc", "sunshine"):
        r = await client.get(f"/{kind}/{uuid.uuid4()}")
        assert r.status_code == 200
        csp = r.headers["content-security-policy"]
        assert _directive(csp, "connect-src") == "connect-src 'self' wss://on.example.net:8443"
        assert _directive(csp, "frame-ancestors") == "frame-ancestors 'none'"
        assert r.headers["x-frame-options"] == "DENY"
    r = await client.get(f"/relay-check/{off.id}")
    assert _directive(r.headers["content-security-policy"], "connect-src") == "connect-src 'self' wss://off.example.net"
    assert _directive(r.headers["content-security-policy"], "frame-ancestors") == "frame-ancestors 'self'"
    assert r.headers["x-frame-options"] == "SAMEORIGIN"
    r = await client.get(f"/ssh/{uuid.uuid4()}")                      # 其他頁面不變
    assert _directive(r.headers["content-security-policy"], "connect-src") == "connect-src 'self'"


@pytest.mark.parametrize("conf", ["jt-ipam.conf", "jt-ipam-external-proxy.conf"])
def test_the_upgrade_adds_the_same_nginx_location_as_a_fresh_install(tmp_path, conf) -> None:
    shipped = (ROOT / "deploy/nginx" / conf).read_text()
    block = re.search(r'    location ~ "\^/\(rdp\|vnc\|sunshine\|relay-check\).*?\n    \}\n', shipped, re.S)
    assert block
    start = shipped.index("    # jt-ipam-console-pages")
    site = tmp_path / "site"
    site.write_text(shipped[:start] + shipped[block.end() + 1:])
    script = JT_IPAM.read_text()
    fn = re.search(r"^patch_nginx_console_pages\(\) \{\n.*?^\}\n", script, re.S | re.M)
    assert fn
    helper = re.search(r"^nginx_free_name\(\) .*\n", script, re.M)
    assert helper is not None
    body = helper[0] + fn[0].replace("/etc/nginx/sites-available/jt-ipam", str(site))
    r = subprocess.run(["bash", "-c", "log() { :; }; warn() { echo \"$*\" >&2; }; nginx() { :; }; "  # noqa: S603, S607
                        "apply_nginx_config() { :; }\n" + body + "patch_nginx_console_pages; patch_nginx_console_pages"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = site.read_text()
    assert got.count("relay-check") == 1
    assert block[0] in got
    # 加在主站的「location /」前面，不是 8088 或轉址那兩個 server
    assert got.index("relay-check") > got.index("location /api/ {")


def test_installer_accepts_real_addresses():
    """網址檢查的規則要真的在 bash 裡跑：寫錯括號時每個網址都會被拒絕，裝不起來。"""
    line = next(ln.strip() for ln in INSTALLER.read_text().splitlines() if ln.strip().startswith("local url_re="))
    rule = line.removeprefix("local ")

    def ok(url: str) -> bool:
        return subprocess.run(["bash", "-c", rule + '; [[ "$1" =~ $url_re ]]', "x", url], check=False).returncode == 0

    for url in ("https://ipam.example.com", "https://192.0.2.10:8443", "https://[2001:db8::1]:8443", "https://ipam_1.example.com"):
        assert ok(url), url
    for url in ("http://ipam.example.com", "https://", "https://a b", "https://a/$(id)", "https://a;id"):
        assert not ok(url), url


def test_first_installation_has_no_older_list(tmp_path):
    """第一次安裝時沒有舊的清單：讀不到要當成「沒有」，不可以讓 set -e 不出聲地結束。"""
    line = next(ln for ln in INSTALLER.read_text().splitlines() if ln.startswith("serial_of()"))
    listed = tmp_path / "new"
    listed.write_text("# serial 1700000000\n")
    out = subprocess.run(["bash", "-c", f'set -euo pipefail; {line}\nold="$(serial_of "$1/none")"; new="$(serial_of "$1/new")"; echo "[$old][$new]"',
                          "x", str(tmp_path)], capture_output=True, text=True, check=True).stdout
    assert out == "[][1700000000]\n"


def test_settings_survive_being_written_and_read(tmp_path):
    """指紋是 base64，結尾常常是 =：讀回來少一個字，節點就再也更新不了（連得上卻說憑證不符）。"""
    text = INSTALLER.read_text()
    parts = [re.search(rf"^{name}\(\) \{{.*?^\}}$", text, re.M | re.S)[0] for name in ("read_settings", "write_settings")]
    settings = re.search(r"^SETTINGS=\(.*?\)$", text, re.M | re.S)[0]
    script = "\n".join(["set -euo pipefail", "die() { exit 9; }", settings, f"ENVFILE={tmp_path}/env", *parts,
                        'JT_IPAM_PIN="$1"; JT_IPAM_RELAY_KEY="$2"; write_settings; unset JT_IPAM_PIN JT_IPAM_RELAY_KEY',
                        'read_settings; printf "%s\\n" "$JT_IPAM_PIN" "$JT_IPAM_RELAY_KEY"'])
    for pin, key in (("sha256//4lNvIpCrBlJKiP5mM+ZhvTAdHv/ZnKyedzZ7rPwy1rQ=", "a-b_c="), ("sha256//x==", "k")):
        out = subprocess.run(["bash", "-c", script, "x", pin, key], capture_output=True, text=True, check=True).stdout
        assert out.splitlines() == [pin, key]


def test_an_unchanged_list_is_recognised_without_diffutils(tmp_path):
    """最小安裝的 Rocky 9 沒有 cmp：每 5 分鐘都當成有新版重裝一次，節點上的連線全部中斷（2026-12-26 實測）。"""
    text = INSTALLER.read_text()
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    assert not re.search(r"(^|[\s;&|(])(cmp|diff)\s", code, re.M)
    line = next(ln for ln in text.splitlines() if ln.startswith("same_file()"))
    for name, body in (("a", "x\n"), ("b", "x\n"), ("c", "y\n")):
        (tmp_path / name).write_text(body)

    def same(x: str, y: str) -> bool:
        script = f'set -euo pipefail\n{line}\nif same_file "{tmp_path / x}" "{tmp_path / y}"; then echo yes; else echo no; fi'
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True).stdout == "yes\n"  # noqa: S603, S607
    assert same("a", "b")
    assert not same("a", "c")
    assert not same("a", "missing")


def _guacd(tmp_path: Path, deps: str, sums_for: str | None, *, local: bool = False) -> str:
    """跑 install_guacd 到「安裝套件」那一步之前，回傳它說了什麼。apt 與下載都換成假的。"""
    root = tmp_path / "root"
    (root / "scripts/guacd").mkdir(parents=True)
    name = "jt-ipam-guacd-1.0-1-debian13-amd64"
    dl = tmp_path / "dl"
    dl.mkdir()
    (dl / f"{name}.tar.gz").write_bytes(b"tar")
    (dl / f"{name}.deps").write_text(deps)
    (root / "scripts/guacd/source.env").write_text("GUACD_VERSION=1.0\nGUACD_BUILD_REV=1\n")
    lines = [f"{hashlib.sha256(b'tar').hexdigest()}  {name}.tar.gz"]
    if sums_for is not None:
        lines.append(f"{hashlib.sha256(sums_for.encode()).hexdigest()}  {name}.deps")
    (root / "scripts/guacd/SHA256SUMS").write_text("\n".join(lines) + "\n")
    script = f"""
        set -euo pipefail
        log() {{ echo "log $*"; }}; warn() {{ echo "warn $*"; }}
        jt_os_tag() {{ echo debian13; }}; jt_os_arch() {{ echo amd64; }}
        curl() {{ local out; while (( $# )); do [[ $1 == -o ]] && out="$2"; shift; done; cp "{dl}/$(basename "$out")" "$out"; }}
        apt-get() {{ echo "APT $*"; return 1; }}
        REPO_ROOT="{root}" OS_FAMILY=debian
        source "{ROOT}/scripts/guacd/install.sh"
        install_guacd {f'"{dl}/{name}.tar.gz"' if local else ""} || true
    """
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True).stdout  # noqa: S603, S607


def test_the_package_list_of_guacd_is_verified(tmp_path):
    """這份清單會以 root 交給 apt／dnf，跟程式本身一樣要核對。"""
    ok = "libcairo2\nlibssl3t64\nlibglib2.0-0t64\n"
    for n, (deps, sums, local, installs) in enumerate((
            (ok, ok, False, True), (ok, None, False, False), (ok + "evil\n", ok, False, False),
            ("-oDPkg::Pre-Invoke::=x\n",) * 2 + (False, False), ("libcairo2 $(x)\n",) * 2 + (False, False),
            (ok, None, True, True), ("/tmp/x.deb\n", None, True, False))):
        (tmp_path / str(n)).mkdir()
        out = _guacd(tmp_path / str(n), deps, sums, local=local)
        assert ("APT " in out) is installs, (deps, out)


def test_every_published_guacd_build_has_a_verified_package_list():
    names = {ln.split()[1] for ln in (ROOT / "scripts/guacd/SHA256SUMS").read_text().splitlines()}
    assert {n.removesuffix(".tar.gz") for n in names if n.endswith(".tar.gz")} \
        == {n.removesuffix(".deps") for n in names if n.endswith(".deps")}


@pytest.mark.parametrize(("sessions", "active", "expected"), [("3", True, "busy"), ("0", True, "free"), ("", True, "free"),
                                                              ("3", False, "free"), ("9999999999", True, "busy")])
def test_an_update_waits_only_while_somebody_is_connected(tmp_path, sessions, active, expected):
    lib = tmp_path / "lib.sh"
    lib.write_text(INSTALLER.read_text().replace('\nmain "$@"\n', "\n"))
    (tmp_path / "sessions").write_text(sessions)
    old, new = tmp_path / "old", tmp_path / "new"
    old.touch()
    new.touch()
    os.utime(old, (0, 0))
    script = f"""
        source "{lib}"; STATE="{tmp_path}"
        systemctl() {{ {"true" if active else "false"}; }}
        runuser() {{ shift 3; "$@"; }}
        if busy >/dev/null; then echo busy; else echo free; fi
        for f in old new none; do if older_than "{tmp_path}/$f" 60; then echo old; else echo new; fi; done
    """
    out = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True).stdout  # noqa: S603, S607
    assert out.split() == [expected, "old", "new", "old"]


def test_removing_a_node_is_refused_on_a_jt_ipam_server():
    text = INSTALLER.read_text()
    assert text.index("this is a jt-ipam server") < text.index('== uninstall ]] && { uninstall')
