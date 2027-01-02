"""源碼審查（2027-01，codex）在出站、工具、排程與部署檔找到、確認成立的問題。"""
from __future__ import annotations

import asyncio
import re
import time
import uuid
from pathlib import Path

import pytest
from app.models.address import IPAddress
from app.models.ip_range import IPRange
from app.models.section import Section
from app.models.subnet import Subnet
from app.services import netdiag
from app.services.subnet import find_first_free_address

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("cidr", ["10.0.0.0/8", "2001:db8::/64", "192.0.2.0/25"])
def test_a_large_network_is_refused_without_being_expanded(cidr: str) -> None:
    t0 = time.monotonic()
    with pytest.raises(netdiag.NetDiagError) as e:
        netdiag.expand_targets(cidr)
    assert e.value.code == "nd_cidr_too_big" and time.monotonic() - t0 < 1


def test_the_largest_allowed_network_still_works() -> None:
    assert len(netdiag.expand_targets("192.0.2.0/26")) == 62
    assert netdiag.expand_targets("192.0.2.9/32") == ["192.0.2.9"]


async def test_the_http_check_does_not_download_the_body(monkeypatch) -> None:
    """對方可以回一份沒有盡頭的內容；這個工具只要狀態與標頭。"""
    sent = 0

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        nonlocal sent
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 200 OK\r\nServer: endless\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\n\r\n")
        try:
            while True:
                writer.write(b"10000\r\n" + b"x" * 65536 + b"\r\n")
                await writer.drain()
                sent += 65536
        except (ConnectionError, OSError):
            return

    srv = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = srv.sockets[0].getsockname()[1]

    async def allow(_url: str) -> None: ...
    monkeypatch.setattr(netdiag, "_diag_check", lambda _h, _a: None)
    monkeypatch.setattr(netdiag, "_assert_diag_http_target", allow)
    try:
        r = await asyncio.wait_for(netdiag.http_check(f"http://127.0.0.1:{port}/", timeout=3), 8)
    finally:
        srv.close()
    assert (r.ok, r.status, r.server) == (True, 200, "endless"), r.error
    assert sent < 32 * 1024 * 1024


async def test_first_free_address_of_a_huge_subnet(db_session) -> None:
    sec = Section(name=f"s-{uuid.uuid4().hex[:6]}")
    db_session.add(sec)
    await db_session.flush()

    async def sub(cidr: str) -> Subnet:
        s = Subnet(section_id=sec.id, cidr=cidr)
        db_session.add(s)
        await db_session.flush()
        return s

    big = await sub("10.0.0.0/8")
    assert await find_first_free_address(db_session, big) == "10.0.0.1"
    db_session.add_all([IPAddress(subnet_id=big.id, ip=i) for i in ("10.0.0.1", "10.0.0.2", "10.200.0.0", "10.200.0.1")])
    db_session.add(IPRange(subnet_id=big.id, name="dhcp", start_ip="10.0.0.3", end_ip="10.199.255.255", purpose="dhcp"))
    await db_session.commit()
    t0 = time.monotonic()
    assert await find_first_free_address(db_session, big) == "10.200.0.2"      # 範圍後面接著已用的：兩個都跳過
    assert time.monotonic() - t0 < 2
    # 滿了、最後一個可用、/31 與 /32
    full = await sub("192.0.2.0/30")
    db_session.add_all([IPAddress(subnet_id=full.id, ip=i) for i in ("192.0.2.1", "192.0.2.2")])
    last = await sub("192.0.2.8/30")
    db_session.add(IPAddress(subnet_id=last.id, ip="192.0.2.9"))
    p2p, one = await sub("192.0.2.16/31"), await sub("255.255.255.255/32")
    db_session.add_all([IPAddress(subnet_id=p2p.id, ip="192.0.2.16"), IPAddress(subnet_id=one.id, ip="255.255.255.255")])
    await db_session.commit()
    assert [await find_first_free_address(db_session, s) for s in (full, last, p2p, one)] == [None, "192.0.2.10", "192.0.2.17", None]


def test_units_that_run_our_code_cannot_write_the_program() -> None:
    """/opt/jt-ipam 屬於服務帳號；執行裡面程式的排程一律只能寫自己的資料。"""
    units = [u for u in (ROOT / "deploy" / "systemd").glob("*.service") if "/opt/jt-ipam/" in u.read_text()]
    assert len(units) >= 7
    for u in units:
        text = u.read_text()
        assert re.search(r"^User=jtipam$", text, re.M) and "ProtectSystem=strict" in text, u.name
        for path in re.findall(r"^ReadWritePaths=(.*)$", text, re.M):
            assert "/opt/" not in path, u.name


def test_tokens_in_a_query_string_stay_out_of_the_access_log() -> None:
    for f in ("jt-ipam.conf", "jt-ipam-external-proxy.conf"):
        loc = re.search(r"location = /warroom \{.*?\}", (ROOT / "deploy/nginx" / f).read_text(), re.S)
        assert loc and "jtipam_noquery" in loc[0], f
    assert 'name="referrer" content="strict-origin"' in (ROOT / "frontend/index.html").read_text()
    assert "/warroom#display=" in (ROOT / "frontend/src/views/WarroomSettings.vue").read_text()


def test_docker_edge_and_database_account() -> None:
    d = ROOT / "deploy" / "docker"
    nginx, compose = (d / "nginx.conf").read_text(), (d / "docker-compose.yml").read_text()
    assert "X-Forwarded-For   $remote_addr;" in nginx and "proxy_add_x_forwarded_for" not in nginx
    assert "frame-ancestors" in nginx and "X-Frame-Options" in nginx
    assert compose.count('POSTGRES_SUPERUSER_PASSWORD: ""') == 2             # 後端與同步拿不到資料庫管理帳號
    assert "NOSUPERUSER" in (d / "init-app-role.sh").read_text() and "init-app-role.sh:/docker-entrypoint-initdb.d/" in compose
    gen = (d / "gen-env.sh").read_text()
    assert gen.index("umask 077") < gen.index("> .env")


@pytest.mark.parametrize("before", ["no-log", "log-only"])
def test_the_upgrade_adds_the_war_room_location(tmp_path, before: str) -> None:
    import subprocess
    shipped = (ROOT / "deploy/nginx/jt-ipam.conf").read_text()
    site = tmp_path / "site"
    old = re.sub(r"    # Display links made before.*?\n    \}\n\n", "", shipped, flags=re.S)
    if before == "no-log":
        old = re.sub(r"^log_format jtipam_noquery.*?;\n", "", old, flags=re.S | re.M)
        old = re.sub(r"    # jtipam-lookup-noquery.*?\n    \}\n\n", "", old, flags=re.S).replace("        access_log /var/log/nginx/access.log jtipam_noquery;\n", "")
        assert "jtipam_noquery" not in old
    site.write_text(old)
    script = (ROOT / "scripts/jt-ipam.sh").read_text()
    fn = re.search(r"^patch_nginx_token_logging\(\) \{\n.*?^\}\n", script, re.S | re.M)
    helper = re.search(r"^nginx_free_name\(\) .*\n", script, re.M)
    assert helper is not None
    assert fn
    r = subprocess.run(["bash", "-c", "set -euo pipefail; log() { :; }; warn() { echo \"$*\" >&2; }; nginx() { :; }; apply_nginx_config() { :; }\n"  # noqa: S603, S607
                        + helper[0] + fn[0].replace("/etc/nginx/sites-available/jt-ipam", str(site)) + "patch_nginx_token_logging; patch_nginx_token_logging"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = site.read_text()
    assert [got.count(x) for x in ("location = /warroom {", "location /api/v1/lookup/ {", "log_format jtipam_noquery")] == [1, shipped.count("location /api/v1/lookup/ {"), 1]
    assert "location / {" in got and got.index("location = /warroom {") > got.index("listen 443")
