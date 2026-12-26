"""DrayTek Vigor（SSH，唯讀）同步流程。

回應來自原廠手冊的範例輸出（tests/fixtures/draytek/，見其 README），**不是實機**；`vpn list <n> out|net`
手冊沒有範例，這裡照手冊「`% 欄位 : 值`」的格式與它列出的欄位名稱組出來（Remote Network IP／Mask、
Server IP/Host Name for VPN）。實機驗證之前，整合在畫面上標 Beta。

假路由器記下每一個收到的指令：守門的是「只送常數清單裡的查詢」、「失敗的資料集保留上一次的資料」、
「帳密欄位不會進任何地方」。
"""
from __future__ import annotations

import asyncio
import re

import asyncssh
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from app.models.address import IPAddress
from app.models.dhcp import DHCPPoolRange
from app.models.draytek import SSH_WARNING_VERSION, DrayTekPort, DrayTekRouter, DrayTekVLAN
from app.models.nat import NATTranslation
from app.models.physical import VPNTunnel
from app.models.section import Section
from app.models.subnet import Subnet
from app.services import draytek as svc
from sqlalchemy import select

pytestmark = pytest.mark.anyio

FX = Path(__file__).parent / "fixtures" / "draytek"
FILES = {"sys version": "sys_version.txt", "vlan status": "vlan_status.txt", "show lan": "show_lan.txt",
         "ip arp status": "ip_arp_status.txt", "srv dhcp status": "srv_dhcp_status.txt",
         "srv nat showall": "srv_nat_showall.txt", "wan status": "wan_status.txt",
         "srv nat portmap table": "srv_nat_portmap_table.txt"}
UNUSED = "% Common Settings\n\n% Profile Name        : ???\n% Profile Status         : Disable\n"
VPN1 = {
    "com": "% Common Settings\n\n% Profile Name        : branch-hq\n% Profile Status         : Enable\n"
           "% Call Direction      : Dial-Out\n",
    "out": "% Dial-out Settings\n\n% Type of Server         : IPSec Tunnel\n"
           "% Server IP/Host Name for VPN : 203.0.113.9\n% Username                : branchuser\n"
           "% Password                : branchpass\n% Pre-Shared Key         : s3cret-psk\n",
    "net": "% Network Settings\n\n% Remote Network IP      : 192.168.50.0\n% Remote Network Mask    : 255.255.255.0\n"
           "% Local Network IP       : 10.100.10.0\n% Local Network Mask     : 255.255.255.0\n",
}


class FakeVigor:
    """依指令回手冊範例（或測試指定的內容），記下每一個收到的指令。"""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.override: dict[str, str] = {}

    async def __call__(self, cmd: str) -> str:
        assert svc.is_allowed(cmd), cmd
        self.sent.append(cmd)
        if cmd in self.override:
            return self.override[cmd]
        if cmd in FILES:
            return (FX / FILES[cmd]).read_text()
        if cmd == "port status":
            return "> port status\nPort1 link up 1000Mbps full\n> "      # 手冊沒有範例：版型認不得
        if cmd == "vpn list":
            return "> vpn list\n> "                                   # 手冊沒有總表範例：版型認不得 → 逐一讀 1～32
        if cmd.startswith("vpn list "):
            _v, _l, idx, kind = cmd.split()
            body = VPN1[kind] if idx == "1" else UNUSED
            return f"> {cmd}\n{body}> "
        raise AssertionError(cmd)


async def _router(db, **kw: Any) -> DrayTekRouter:
    host = kw.pop("host", "10.100.10.1")
    fields: dict[str, Any] = {"host_key": "ssh-ed25519 AAAA", "ssh_ack_by": "admin", "ssh_ack_at": datetime.now(UTC),
                              "ssh_ack_version": SSH_WARNING_VERSION, **kw}
    r = DrayTekRouter(name=f"vigor-{uuid.uuid4().hex[:6]}", host=host, username="admin",
                      password_enc=b"x", password_nonce=b"x", **fields)
    db.add(r)
    await db.flush()
    r.password_enc, r.password_nonce = svc.encrypt_password(r.id, "router-pass")
    await db.flush()
    return r


async def _subnet(db, cidr: str = "10.100.10.0/24",
                  hosts: tuple[str, ...] = ("10.100.10.10", "10.100.10.11", "10.100.10.12", "10.100.10.55",
                                            "10.100.10.96")) -> dict[str, IPAddress]:
    sec = Section(name=f"sec-{uuid.uuid4().hex[:6]}")
    db.add(sec)
    await db.flush()
    sub = Subnet(section_id=sec.id, cidr=cidr)
    db.add(sub)
    await db.flush()
    out = {}
    for ip in hosts:
        out[ip] = IPAddress(subnet_id=sub.id, ip=ip, state="active")
        db.add(out[ip])
    await db.flush()
    return out


def test_only_constant_queries_are_allowed() -> None:
    # 設定檔上限 200（客戶實機 12-17），撥入設定 `in` 與總表 `vpn list` 也是唯讀查詢
    for ok in ("sys version", "vlan status", "srv nat showall", "srv nat portmap table", "vpn list",
               "vpn list 1 com", "vpn list 32 net", "vpn list 33 com", "vpn list 200 in"):
        assert svc.is_allowed(ok), ok
    for bad in ("vlan off", "sys reboot", "srv nat openport 1 1 -v", "vpn list 201 com", "vpn list 0 com",
                "vpn list 1 all", "vpn list 1 in; sys reboot",
                "vlan status; sys reboot", "port 1 100F", "ip arp flush", ""):
        assert not svc.is_allowed(bad), bad


async def test_full_sync_from_the_manual_examples(db_session) -> None:
    ips = await _subnet(db_session)
    r = await _router(db_session)
    fake = FakeVigor()
    counts = await svc.sync_with(db_session, r, fake)
    await db_session.flush()

    assert (r.model, r.firmware, r.serial) == ("Vigor2927Vac", "4.4.0", None)
    st = r.dataset_status
    assert st["vlans"]["status"] == "ok" and st["nat"]["status"] == "ok" and st["vpn"]["status"] == "ok"
    assert st["ports"]["status"] == "format_unknown"           # 手冊沒有範例：不猜，也不寫任何一列
    assert (await db_session.execute(select(DrayTekPort).where(DrayTekPort.router_id == r.id))).first() is None
    assert counts["errors"] == {"ports": "format_unknown"}

    vlans = {v.vlan_index: v for v in (await db_session.execute(
        select(DrayTekVLAN).where(DrayTekVLAN.router_id == r.id))).scalars()}
    assert len(vlans) == 16 and vlans[3].members == ["p1", "s3", "s4"]
    assert vlans[3].global_enabled is False and vlans[0].subnet == "LAN2"

    pools = (await db_session.execute(select(DHCPPoolRange).where(
        DHCPPoolRange.source_type == "draytek", DHCPPoolRange.source_id == r.id))).scalars().all()
    assert [(p.subnet_cidr, p.start_ip, p.end_ip) for p in pools] == [("10.100.10.0/24", "10.100.10.10",
                                                                      "10.100.10.209")]   # 只有啟用中的 LAN1
    sub = (await db_session.execute(select(Subnet).where(Subnet.cidr == "10.100.10.0/24"))).scalars().first()
    assert str(sub.gateway) == "10.100.10.230"                  # 原本空著才補

    nat = {n.external_id: n for n in (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"draytek:{r.id}"))).scalars()}
    assert set(nat) == {"R01", "O01", "D01"}
    assert nat["R01"].src_ip_id is None                         # WAN 0.0.0.0 不推定成公網位址
    assert nat["R01"].dst_ip_id == ips["10.100.10.10"].id and (nat["R01"].src_port, nat["R01"].dst_port) == (100, 200)
    assert (nat["O01"].src_port, nat["O01"].src_port_to) == (56, 83)
    assert nat["D01"].src_port is None and nat["D01"].dst_ip_id == ips["10.100.10.96"].id
    assert nat["D01"].category == "dmz" and nat["D01"].protocol == "any"

    await db_session.refresh(ips["10.100.10.12"])
    assert str(ips["10.100.10.12"].mac).lower() == "00:1d:aa:7c:f5:a4"   # ARP 補 MAC

    t = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{r.id}"))).scalars().one()
    assert (t.name, t.type, t.status, t.b_endpoint) == (f"{r.name}/l2l/1", "ipsec_ikev1", "active", "203.0.113.9")
    assert t.remote_name == "branch-hq"                       # 設定檔名稱：拓樸的遠端站點用它命名
    assert "10.100.10.0/24 → 192.168.50.0/24" in t.description and "非即時連線狀態" in t.description

    # 只對使用中的設定檔讀撥出／網路設定；其他 31 個只讀 com
    assert fake.sent.count("vpn list 1 out") == 1 and "vpn list 2 out" not in fake.sent
    assert all(svc.is_allowed(c) for c in fake.sent)


async def test_secrets_from_the_dial_out_settings_go_nowhere(db_session) -> None:
    await _subnet(db_session)
    r = await _router(db_session)
    await svc.sync_with(db_session, r, FakeVigor())
    await db_session.flush()
    t = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{r.id}"))).scalars().one()
    blob = repr(r.dataset_status) + repr(r.last_error) + repr(vars(t))
    for secret in ("branchpass", "s3cret-psk", "branchuser"):
        assert secret not in blob


async def test_a_failed_dataset_keeps_the_previous_data(db_session) -> None:
    await _subnet(db_session)
    r = await _router(db_session)
    await svc.sync_with(db_session, r, FakeVigor())
    await db_session.flush()
    ok_at = r.dataset_status["vlans"]["ok_at"]

    fake = FakeVigor()
    truncated = (FX / "vlan_status.txt").read_text().rsplit("\n", 3)[0]          # 沒有結尾的提示符
    fake.override["vlan status"] = truncated
    fake.override["srv nat showall"] = "> srv nat showall\n% Unknown command\n> "
    await svc.sync_with(db_session, r, fake)
    await db_session.flush()

    assert r.dataset_status["vlans"]["status"] == "incomplete"
    assert r.dataset_status["vlans"]["count"] == 16 and r.dataset_status["vlans"]["ok_at"] == ok_at
    assert len((await db_session.execute(select(DrayTekVLAN).where(DrayTekVLAN.router_id == r.id))).all()) == 16
    assert r.dataset_status["nat"]["status"] == "error"
    assert len((await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"draytek:{r.id}"))).all()) == 3       # 錯誤不清空上次的 NAT
    assert "vlans: incomplete" in r.last_error and "nat: error" in r.last_error


async def test_incomplete_vpn_read_does_not_delete_tunnels(db_session) -> None:
    await _subnet(db_session)
    r = await _router(db_session)
    await svc.sync_with(db_session, r, FakeVigor())
    await db_session.flush()
    fake = FakeVigor()
    fake.override["vpn list 1 com"] = "> vpn list 1 com\n% Common Settings\n"          # 截斷
    await svc.sync_with(db_session, r, fake)
    await db_session.flush()
    assert r.dataset_status["vpn"]["status"] == "partial"
    assert (await db_session.execute(select(VPNTunnel).where(
        VPNTunnel.source_origin == f"draytek:{r.id}"))).scalars().first() is not None


async def test_scheduled_sync_needs_key_and_acknowledgement(db_session) -> None:
    r = await _router(db_session)
    assert svc.blocked_reason(r) is None
    r.ssh_ack_version = SSH_WARNING_VERSION - 1
    assert svc.blocked_reason(r) == "warning_not_acknowledged"
    with pytest.raises(svc.DrayTekError) as exc:
        await svc.sync_instance(db_session, r)
    assert exc.value.code == "draytek_warning_not_acknowledged"
    r.ssh_ack_version = SSH_WARNING_VERSION
    r.host_key = None
    assert svc.blocked_reason(r) == "host_key_unverified"
    r.host_key = "ssh-ed25519 AAAA"
    r.dataset_status = {"login": {"status": "denied"}}
    assert svc.blocked_reason(r) == "denied"                   # 認證失敗後排程不再自動重試


class _Stream:
    def __init__(self, chunks: list[str]) -> None:
        self.chunks = chunks

    async def read(self, _n: int) -> str:
        await asyncio.sleep(0)
        return self.chunks.pop(0) if self.chunks else ""


class _Stdin:
    def __init__(self) -> None:
        self.written: list[str] = []

    def write(self, s: str) -> None:
        self.written.append(s)


async def test_pager_is_answered_once_per_page() -> None:
    s = svc.CLISession.__new__(svc.CLISession)
    proc = type("P", (), {})()
    proc.stdout = _Stream(["a\nb\n --- MORE ---   ['q': Quit] ---", "\rc\n", "d\n --- MORE --- [x] ---", "\re\nDrayTek> "])
    proc.stdin = _Stdin()
    s._proc = proc
    out = await s._read_until_prompt(5)
    assert proc.stdin.written == [" ", " "]
    assert out.endswith("DrayTek> ")


# ─────────────────── API ───────────────────

def _known_host() -> str:
    import asyncssh
    return asyncssh.generate_private_key("ssh-ed25519").export_public_key("openssh").decode().strip()


async def test_api_requires_warning_ack_and_never_returns_the_password(client, auth_headers, db_session,
                                                                      monkeypatch) -> None:
    from app.services import ssh_tunnel
    kh = _known_host()

    async def fake_fetch(host: str, port: int = 22, **_kw: Any) -> dict[str, str]:
        return {"known_host": kh, "fingerprint": ssh_tunnel.fingerprint_of_line(kh), "key_type": "ssh-ed25519",
                "key_b64": kh.split()[1]}
    monkeypatch.setattr(ssh_tunnel, "fetch_host_key", fake_fetch)

    hk = (await client.post("/api/v1/draytek/host-key", headers=auth_headers,
                            json={"host": "192.0.2.1", "port": 22})).json()
    assert hk["fingerprint"].startswith("SHA256:")
    body = {"name": "vigor-api", "host": "192.0.2.1", "username": "admin", "password": "router-pass",
            "host_key": hk["known_host"]}
    r = await client.post("/api/v1/draytek", headers=auth_headers, json=body)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "draytek_warning_ack_required"
    r = await client.post("/api/v1/draytek", headers=auth_headers, json={**body, "acknowledge_warning": True})
    assert r.status_code == 201, r.text
    out = r.json()
    assert "router-pass" not in r.text and "password" not in out
    assert out["host_key_fingerprint"] == hk["fingerprint"] and out["blocked_reason"] is None
    assert out["ssh_ack_version"] == SSH_WARNING_VERSION and out["ssh_ack_by"]
    rid = out["id"]

    # 只改名稱不用重新確認；換密碼要
    assert (await client.patch(f"/api/v1/draytek/{rid}", headers=auth_headers,
                               json={"name": "vigor-renamed"})).status_code == 200
    r = await client.patch(f"/api/v1/draytek/{rid}", headers=auth_headers, json={"password": "new-pass"})
    assert r.status_code == 400
    # 帳密錯誤停止狀態：換密碼（有確認）後清掉，排程可以再試
    row = await db_session.get(DrayTekRouter, uuid.UUID(rid))
    row.dataset_status = {"login": {"status": "denied"}}
    await db_session.commit()
    r = await client.patch(f"/api/v1/draytek/{rid}", headers=auth_headers,
                           json={"password": "new-pass", "acknowledge_warning": True})
    assert r.status_code == 200 and r.json()["blocked_reason"] is None
    await db_session.refresh(row)
    assert svc._password(row) == "new-pass"

    # 換位址沒有重新核對金鑰 → 金鑰清掉、不採集
    r = await client.patch(f"/api/v1/draytek/{rid}", headers=auth_headers,
                           json={"host": "192.0.2.2", "acknowledge_warning": True})
    assert r.json()["host_key_fingerprint"] is None and r.json()["blocked_reason"] == "host_key_unverified"

    # 亂填金鑰 → 422
    r = await client.patch(f"/api/v1/draytek/{rid}", headers=auth_headers,
                           json={"host_key": "ssh-ed25519 AAAAnotakey"})
    assert r.status_code == 422


async def test_api_test_sync_views_and_delete_cleans_shared_rows(client, auth_headers, db_session,
                                                                monkeypatch) -> None:
    await _subnet(db_session)
    r = await _router(db_session)
    await db_session.commit()
    rid = r.id

    async def fake_diagnose(obj: DrayTekRouter) -> dict[str, Any]:
        return await svc.diagnose_with(obj, FakeVigor())
    monkeypatch.setattr(svc, "diagnose", fake_diagnose)
    res = await client.post(f"/api/v1/draytek/{rid}/test", headers=auth_headers)
    assert res.status_code == 200, res.text
    assert res.json()["model"] and res.json()["ok_count"] >= 7

    await svc.sync_with(db_session, r, FakeVigor())
    await db_session.commit()
    vlans = (await client.get(f"/api/v1/draytek/{rid}/vlans", headers=auth_headers)).json()["items"]
    assert vlans and all("members" in v for v in vlans)
    assert (await client.get(f"/api/v1/draytek/{rid}/ports", headers=auth_headers)).status_code == 200
    origin = f"draytek:{rid}"
    assert (await db_session.execute(select(NATTranslation).where(NATTranslation.source_origin == origin))).first()

    res = await client.delete(f"/api/v1/draytek/{rid}", headers=auth_headers)
    assert res.status_code == 204
    for model, cond in ((NATTranslation, NATTranslation.source_origin == origin),
                        (VPNTunnel, VPNTunnel.source_origin == origin),
                        (DHCPPoolRange, DHCPPoolRange.source_id == rid),
                        (DrayTekVLAN, DrayTekVLAN.router_id == rid)):
        assert (await db_session.execute(select(model).where(cond))).first() is None, model


async def test_api_sync_and_test_refuse_without_current_ack(client, auth_headers, db_session) -> None:
    r = await _router(db_session, ssh_ack_version=SSH_WARNING_VERSION - 1)
    await db_session.commit()
    for path in ("test", "sync"):
        res = await client.post(f"/api/v1/draytek/{r.id}/{path}", headers=auth_headers)
        assert res.status_code == 400 and res.json()["detail"]["code"] == "draytek_warning_ack_required", path


async def test_api_acs_crud_and_non_admin(client, auth_headers, db_session) -> None:
    from app.core.security import hash_password
    from app.models.permission import Permission
    from app.models.user import User
    from app.services.auth import issue_access_token
    r = await client.post("/api/v1/draytek/acs", headers=auth_headers, json={
        "name": "acs-api", "base_url": "https://acs.example.com:8443/", "username": "api", "password": "acs-pass"})
    assert r.status_code == 201, r.text
    assert r.json()["base_url"] == "https://acs.example.com:8443" and "acs-pass" not in r.text
    aid = r.json()["id"]
    assert (await client.patch(f"/api/v1/draytek/acs/{aid}", headers=auth_headers,
                               json={"read_parameters": True})).json()["read_parameters"] is True

    u = User(username=f"v-{uuid.uuid4().hex[:6]}", email=f"v-{uuid.uuid4().hex[:6]}@test.local", display_name="v",
             password_hash=hash_password("TestPassword2026!"), auth_provider="local", is_active=True, is_admin=False)
    db_session.add(u)
    await db_session.flush()
    db_session.add_all([Permission(object_type=t, object_id=None, principal_type="user", principal_id=u.id, level="read")
                        for t in ("infra", "subnet")])
    await db_session.commit()
    h = {"Authorization": f"Bearer {issue_access_token(u)}"}
    assert (await client.post("/api/v1/draytek/acs", headers=h, json={
        "name": "x", "base_url": "https://a.example.com", "username": "u", "password": "p"})).status_code == 403
    assert (await client.post(f"/api/v1/draytek/acs/{aid}/test", headers=h)).status_code == 403
    assert (await client.post("/api/v1/draytek/host-key", headers=h, json={"host": "192.0.2.1"})).status_code == 403
    assert (await client.get(f"/api/v1/draytek/acs/{aid}/devices", headers=h)).status_code == 200
    assert (await client.get("/api/v1/draytek", headers=h)).status_code == 200
    listed = (await client.get("/api/v1/draytek/acs", headers=h)).json()["items"]
    assert [a["name"] for a in listed] == ["acs-api"] and all("password" not in a for a in listed)

    assert (await client.delete(f"/api/v1/draytek/acs/{aid}", headers=auth_headers)).status_code == 204


async def test_host_key_fetch_waits_long_enough_for_slow_routers(client, auth_headers, monkeypatch) -> None:
    # 客戶 2026-12-14：DrayOS 的舊式金鑰交換慢，15 秒內做不完就只剩前端的「連線失敗」。
    # 後端給設備 30 秒；前端要等得比這更久，後端的原因才送得到畫面（api/draytek.ts）。
    from app.services import ssh_tunnel
    seen: dict[str, Any] = {}

    async def fake_fetch(host: str, port: int = 22, timeout: float = 0, **_kw: Any) -> dict[str, str]:
        seen["timeout"] = timeout
        seen["tries"] = seen.get("tries", 0) + 1
        raise ssh_tunnel.SSHTunnelError("x", code="ssh_kex_timeout", seconds=f"{timeout:.0f}", host=host, port=port)
    monkeypatch.setattr(ssh_tunnel, "fetch_host_key", fake_fetch)
    r = await client.post("/api/v1/draytek/host-key", headers=auth_headers, json={"host": "192.0.2.1", "port": 22})
    assert r.status_code == 502 and r.json()["detail"]["code"] == "ssh_kex_timeout"
    assert seen["timeout"] >= 30
    # 逾時會換 group1 優先再試一次（PuTTY 黑畫面那種韌體）：兩次加起來仍要在前端的等候內
    assert seen["tries"] == 2
    ts = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "api" / "draytek.ts").read_text()
    m = re.search(r"fetchDrayTekHostKey[\s\S]*?timeout:\s*([\d_]+)", ts)
    assert m and int(m.group(1).replace("_", "")) > seen["timeout"] * 2 * 1000


async def test_unrecognised_layout_keeps_the_raw_output_for_the_admin(db_session) -> None:
    # 客戶實機（Vigor 2952 / 2962，2026-12-15）：連接埠、LAN 網段「格式未知」，可是沒留下原始輸出，
    # 只能請客戶另外登入路由器下指令。格式未知／不完整時把原始輸出（最多 8000 字）留在該資料集的狀態裡，
    # 管理員在畫面上就能複製給我們；之後解析成功就清掉。
    await _subnet(db_session)
    r = await _router(db_session)
    await svc.sync_with(db_session, r, FakeVigor())
    await db_session.flush()
    ports = r.dataset_status["ports"]
    assert ports["status"] == "format_unknown"
    assert "Port1 link up 1000Mbps full" in ports["sample"]
    assert "sample" not in r.dataset_status["vlans"]                 # 解析成功的不留

    fake = FakeVigor()
    fake.override["show lan"] = "> show lan\n" + "x" * 20000 + "\n> "
    await svc.sync_with(db_session, r, fake)
    await db_session.flush()
    assert r.dataset_status["lan"]["status"] == "format_unknown"
    assert len(r.dataset_status["lan"]["sample"]) <= 8000

    await svc.sync_with(db_session, r, FakeVigor())                        # show lan 恢復正常：樣本清掉
    await db_session.flush()
    assert r.dataset_status["lan"]["status"] == "ok" and "sample" not in r.dataset_status["lan"]


# 客戶實機（12-16，第三台 Vigor）：一組 Open Ports 有好幾個埠，`srv nat showall` 用同一個編號印好幾行
# （O01 UDP 53、O01 TCP 25…）；以前外部 id 都是「O01」，同步撞唯一鍵 nat_origin_external_unique，整批失敗。
NAT_MULTI = """> srv nat showall
Index   Proto   WAN IP:Port                 Private IP:Port             Act
************************************************************************
R01     TCP     0.0.0.0:100                10.100.10.10:200             Y

O01     UDP     0.0.0.0:53                  10.100.10.55:53              Y
O01     TCP     0.0.0.0:25                  10.100.10.55:25              Y
O01     TCP     0.0.0.0:110                 10.100.10.55:110             Y

O02     All     0.0.0.0:0                   10.100.10.56:0               N

D01     All     0.0.0.0                      10.100.10.96                 Y

R:Port Redirection, O:Open Ports, D:DMZ
> """


def test_open_ports_group_with_several_ports_is_numbered():
    from app.services import draytek_cli as cli
    rows = cli.parse_nat_showall(NAT_MULTI).data
    # O02 是沒有任何埠的空設定格（埠 0；資料庫的埠號檢查也不收 0）：不列
    assert [(d["index"], d["sub"]) for d in rows] == [("R01", 1), ("O01", 1), ("O01", 2), ("O01", 3), ("D01", 1)]


async def test_open_ports_group_with_several_ports_syncs(db_session) -> None:
    await _subnet(db_session)
    r = await _router(db_session)
    fake = FakeVigor()
    fake.override["srv nat showall"] = NAT_MULTI
    await svc.sync_with(db_session, r, fake)
    await db_session.flush()
    assert r.dataset_status["nat"]["status"] == "ok"
    nat = {n.external_id: n for n in (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"draytek:{r.id}"))).scalars()}
    # 第一行沿用原本的「O01」（既有資料不重建），同組其他行加序號
    assert set(nat) == {"R01", "O01", "O01#2", "O01#3", "D01"}
    assert [(nat[k].protocol, nat[k].src_port) for k in ("O01", "O01#2", "O01#3")] == [
        ("udp", 53), ("tcp", 25), ("tcp", 110)]
    assert nat["O01#2"].name == "Open Ports 1" and "O01" in nat["O01#2"].description
    # 再同步一次：同一組少了一個埠 → 那一列刪掉，其餘照舊
    fake.override["srv nat showall"] = NAT_MULTI.replace("O01     TCP     0.0.0.0:110                 10.100.10.55:110             Y\n", "")
    await svc.sync_with(db_session, r, fake)
    await db_session.flush()
    left = {n.external_id for n in (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"draytek:{r.id}"))).scalars()}
    assert left == {"R01", "O01", "O01#2", "D01"}


async def test_port_redirection_from_portmap_table_with_service_names(db_session) -> None:
    """客戶實機 12-16（Vigor2952）：埠號、協定、服務名稱取 portmap table；WAN 位址與啟用取 showall。"""
    ips = await _subnet(db_session, cidr="10.0.0.0/23", hosts=("10.0.0.17", "10.0.1.50"))
    r = await _router(db_session)
    fake = FakeVigor()
    fake.override["srv nat showall"] = (FX / "real_2952_srv_nat_showall.txt").read_text()
    fake.override["srv nat portmap table"] = (FX / "real_2952_srv_nat_portmap_table.txt").read_text()
    await svc.sync_with(db_session, r, fake)
    await db_session.flush()
    assert r.dataset_status["nat"]["status"] == "ok"
    nat = {n.external_id: n for n in (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"draytek:{r.id}"))).scalars()}
    assert sorted(nat) == ["R01", "R02", "R03", "R04", "R09", "R10", "R11", "R12", "R13", "R14"]
    r01 = nat["R01"]
    assert (r01.protocol, r01.src_port, r01.dst_port, r01.dst_ip_id) == ("tcp", 25, 25, ips["10.0.0.17"].id)
    assert r01.description == "smtp 142 10.0.0.17 (DrayTek R01)"
    assert (nat["R09"].protocol, nat["R09"].src_port) == ("tcp", 8080)
    assert (nat["R10"].protocol, nat["R10"].src_port, nat["R10"].dst_ip_id) == ("udp", 3478, ips["10.0.1.50"].id)
    # 停用規則 portmap table 不印協定、showall 印「---」→ any；啟用狀態跟著 showall
    assert (nat["R12"].protocol, nat["R12"].disabled, nat["R12"].src_port) == ("any", True, 6690)
    assert nat["R14"].disabled is False and nat["R14"].description == "smg 587 (DrayTek R14)"


async def test_unrecognised_portmap_table_falls_back_without_wrong_ports(db_session) -> None:
    """portmap table 讀不到時不可以拿 showall 那組顛倒的埠號充數：R 列保留，埠號留空，資料集標部分完成並附原始輸出。"""
    await _subnet(db_session)
    r = await _router(db_session)
    fake = FakeVigor()
    fake.override["srv nat showall"] = (FX / "real_2952_srv_nat_showall.txt").read_text()
    fake.override["srv nat portmap table"] = "DrayTek> srv nat portmap table\nsomething new\nDrayTek> "
    await svc.sync_with(db_session, r, fake)
    await db_session.flush()
    st = r.dataset_status["nat"]
    assert st["status"] == "partial" and "something new" in st["sample"]
    nat = {n.external_id: n for n in (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"draytek:{r.id}"))).scalars()}
    assert "R01" in nat and nat["R01"].src_port is None and nat["R01"].dst_port is None


def _vpn_com(name: str, status: str, direction: str) -> str:
    return (f"DrayTek> vpn list x com\n% Common Settings\n\n% Profile Name           : {name}\n"
            f"% Profile Status         : {status}\n% Call Direction         : {direction}\nDrayTek> ")


def _vpn_net(remote: str) -> str:
    return (f"DrayTek> vpn list x net\n% Network Settings\n\n% Remote Network IP     : {remote}\n"
            "% Remote Network Mask   : 255.255.255.0\n% Local Network IP      : 10.100.10.0\n"
            "% Local Network Mask    : 255.255.255.0\nDrayTek> ")


async def test_vpn_profiles_from_the_summary_with_dial_in_and_live_status(db_session) -> None:
    """客戶實機 12-17：上限 200 個設定檔（以前只讀 1～32）；撥入設定檔的類型與對端取撥入設定（撥出欄位只是預設值）；
    4.4.x 的總表有即時連線狀態。撥入設定裡的帳密與 PSK 不可以進資料庫。"""
    r = await _router(db_session)
    fake = FakeVigor()
    summary = (FX / "real_2962_vpn_list.txt").read_text().replace(
        " 150    ???                                   Disable    ---",
        " 150    far-site                              Enable     ---")
    fake.override["vpn list"] = summary
    in1 = (FX / "real_2952_vpn_list_1_in.txt").read_text()
    in3 = (FX / "real_2952_vpn_list_3_in.txt").read_text()
    for i, name, st, d in ((1, "site-a", "Disable", "Dial-In"), (2, "site-b", "Enable", "Dial-In"),
                           (3, "site-c", "Enable", "Dial-In"), (4, "Form_Branch(2135)", "Enable", "Dial-In"),
                           (150, "far-site", "Enable", "Dial-Out")):
        fake.override[f"vpn list {i} com"] = _vpn_com(name, st, d)
        fake.override[f"vpn list {i} net"] = _vpn_net(f"192.168.{i % 250}.0")
    fake.override["vpn list 1 in"] = in1
    fake.override["vpn list 2 in"] = in3
    fake.override["vpn list 3 in"] = in3.replace("ISDN PPTP IPsec", "IPsec")
    fake.override["vpn list 4 in"] = in3.replace("ISDN PPTP IPsec", "L2TP")
    fake.override["vpn list 150 out"] = f"DrayTek> vpn list 150 out\n{VPN1['out']}DrayTek> "
    await svc.sync_with(db_session, r, fake)
    await db_session.flush()
    assert r.dataset_status["vpn"]["status"] == "ok"
    ts = {t.name.rsplit("/", 1)[1]: t for t in (await db_session.execute(
        select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{r.id}"))).scalars()}
    assert sorted(ts, key=int) == ["1", "2", "3", "4", "150"]           # 150 號也讀到了
    # 只讀用到的：沒有逐一讀 200 個 com；撥入設定檔不讀撥出設定
    assert "vpn list 5 com" not in fake.sent and "vpn list 2 out" not in fake.sent
    assert "vpn list 150 in" not in fake.sent and "vpn list 150 out" in fake.sent
    assert (ts["1"].remote_name, ts["1"].b_endpoint, ts["1"].status) == ("site-a", "203.0.113.44", "offline")
    assert ts["2"].type == "other"                    # 允許多種（PPTP、IPsec）：不猜
    assert ts["3"].type == "ipsec_ikev1" and ts["4"].type == "l2tp"
    assert ts["2"].status == "active" and "Online" in (ts["2"].description or "")
    assert ts["150"].type == "ipsec_ikev1" and ts["150"].b_endpoint == "203.0.113.9"
    assert ts["150"].status == "offline"              # 啟用但總表說沒連上
    # 帳密與 PSK 不進資料庫
    for t in ts.values():
        blob = " ".join(str(getattr(t, c.key)) for c in VPNTunnel.__table__.columns)
        assert "fake-" not in blob
    assert "fake-" not in str(r.dataset_status)


async def test_vpn_summary_unrecognised_falls_back_to_profiles_1_to_32(db_session) -> None:
    r = await _router(db_session)
    fake = FakeVigor()
    fake.override["vpn list"] = "DrayTek> vpn list\nsomething else\nDrayTek> "
    await svc.sync_with(db_session, r, fake)
    await db_session.flush()
    assert "vpn list 32 com" in fake.sent and "vpn list 33 com" not in fake.sent
    t = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{r.id}"))).scalars().one()
    assert t.remote_name == "branch-hq"


async def test_two_vigors_of_one_site_to_site_tunnel_are_paired(db_session) -> None:
    """客戶 12-17：A 點、B 點兩台 Vigor 都加進來，要認得出是同一條 VPN。A 是撥入設定檔、指定遠端閘道＝B 的 WAN；
    B 是撥出設定檔、伺服器＝A 的 WAN。兩邊的本端 WAN 跟對端位址互相對上 → 兩條通道都連到對方的裝置。"""
    from app.models.device import Device
    a = await _router(db_session)
    b = await _router(db_session)
    db_session.add_all([Device(name=a.name, type="router"), Device(name=b.name, type="router")])   # 路由器在 jt-ipam 的裝置
    a.wan_status = [{"name": "WAN1", "state": "Online", "online": True, "ip": "198.51.100.76", "gateway": None,
                     "mode": None}]
    b.wan_status = [{"name": "WAN1", "state": "Online", "online": True, "ip": "203.0.113.221", "gateway": None,
                     "mode": None}]
    await db_session.flush()
    await svc.apply_vpn(db_session, a, [{
        "index": 3, "name": "to-branch", "enabled": True, "direction": "Dial-In", "online": True,
        "server_type": "IPsec", "peer": "203.0.113.221", "allowed_types": "IPsec",
        "remote_network": "192.168.14.0/24", "local_network": "10.0.0.0/8"}], complete=True)
    await svc.apply_vpn(db_session, b, [{
        "index": 1, "name": "to-hq", "enabled": True, "direction": "Dial-Out", "online": True,
        "server_type": "IPsec", "peer": "198.51.100.76",
        "remote_network": "10.0.0.0/8", "local_network": "192.168.14.0/24"}], complete=True)
    await db_session.flush()
    ta = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{a.id}"))).scalars().one()
    tb = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{b.id}"))).scalars().one()
    assert ta.a_device_id and tb.a_device_id and ta.a_device_id != tb.a_device_id
    assert ta.b_device_id == tb.a_device_id and tb.b_device_id == ta.a_device_id
    assert ta.pairing_method == tb.pairing_method == "ipsec_endpoint"


async def test_pairing_finds_the_peer_on_any_of_its_wan_addresses(db_session) -> None:
    """多 WAN：B 的 VPN 走 WAN2，A 指定的遠端閘道是 B 的 WAN2。B 的通道本端只記一個位址，配對要看 B 全部的 WAN。"""
    from app.models.device import Device
    a = await _router(db_session)
    b = await _router(db_session)
    db_session.add_all([Device(name=a.name, type="router"), Device(name=b.name, type="router")])
    a.wan_status = [{"name": "WAN1", "online": True, "ip": "198.51.100.76"}]
    b.wan_status = [{"name": "WAN1", "online": True, "ip": "203.0.113.221"},
                    {"name": "WAN2", "online": True, "ip": "203.0.113.50"}]
    await db_session.flush()
    await svc.apply_vpn(db_session, a, [{
        "index": 3, "name": "to-b", "enabled": True, "direction": "Dial-In", "online": True,
        "server_type": "IPsec", "peer": "203.0.113.50"}], complete=True)
    await svc.apply_vpn(db_session, b, [{
        "index": 1, "name": "to-a", "enabled": True, "direction": "Dial-Out", "online": True,
        "server_type": "IPsec", "peer": "198.51.100.76"}], complete=True)
    await db_session.flush()
    ta = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{a.id}"))).scalars().one()
    tb = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{b.id}"))).scalars().one()
    assert ta.b_device_id == tb.a_device_id and tb.b_device_id == ta.a_device_id


async def test_garbled_peer_address_is_not_stored(db_session) -> None:
    """客戶 12-18（2962 的 to-branch）：CLI 的「Allow Dial-in from」印成 `198.51.100.2200000000000000000`，網頁上是 .221。
    不合法的位址不存（顯示「—」、也不拿去配對），不去猜正確值；撥出的伺服器欄位同理。"""
    r = await _router(db_session)
    fake = FakeVigor()
    fake.override["vpn list"] = (FX / "real_2952_vpn_list.txt").read_text().replace(
        " 3      site-b          Disable", " 3      site-b          Enable ")
    fake.override["vpn list 3 com"] = _vpn_com("site-b", "Enable", "Dial-In")
    fake.override["vpn list 3 net"] = _vpn_net("192.168.14.0")
    fake.override["vpn list 3 in"] = (FX / "real_2952_vpn_list_1_in.txt").read_text().replace(
        "203.0.113.44", "198.51.100.2200000000000000000")
    fake.override["vpn list 4 com"] = _vpn_com("tobranch", "Enable", "Dial-Out")
    fake.override["vpn list 4 net"] = _vpn_net("192.168.15.0")
    fake.override["vpn list 4 out"] = f"DrayTek> vpn list 4 out\n{VPN1['out']}DrayTek> ".replace(
        "203.0.113.9", "203.0.113.90000000000000")
    fake.override["vpn list 1 com"] = _vpn_com("site-m", "Disable", "Dial-In")
    fake.override["vpn list 1 net"] = _vpn_net("192.168.16.0")
    fake.override["vpn list 1 in"] = (FX / "real_2952_vpn_list_1_in.txt").read_text()
    fake.override["vpn list 2 com"] = _vpn_com("site-p", "Disable", "Dial-Out")
    fake.override["vpn list 2 net"] = _vpn_net("192.168.17.0")
    fake.override["vpn list 2 out"] = f"DrayTek> vpn list 2 out\n{VPN1['out']}DrayTek> ".replace(
        "203.0.113.9", "vpn.example.net")
    await svc.sync_with(db_session, r, fake)
    await db_session.flush()
    ts = {t.name.rsplit("/", 1)[1]: t for t in (await db_session.execute(
        select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{r.id}"))).scalars()}
    assert ts["3"].b_endpoint is None and ts["4"].b_endpoint is None
    assert ts["1"].b_endpoint == "203.0.113.44" and ts["2"].b_endpoint == "vpn.example.net"   # 合法的照存


# ── 金鑰交換順序：有些 Vigor 不是 group1 優先就卡住（黑畫面；ublink 技術文件「PuTTY 連 Vigor SSH 22」）──
def _real_host_key() -> str:
    import asyncssh as _ssh
    return _ssh.generate_private_key("ssh-ed25519").export_public_key("openssh").decode().strip()


class _FakeProc:
    def __init__(self) -> None:
        self.stdin = type("W", (), {"write": lambda self, s: None})()
        self.stdout = self
        self._sent = False

    async def read(self, n: int) -> str:
        if self._sent:
            await asyncio.sleep(3600)
        self._sent = True
        return "DrayTek> "


class _FakeConn:
    async def create_process(self, **kw):  # noqa: ANN003
        return _FakeProc()

    def close(self) -> None:
        pass


def _hangs_unless_group1_first(calls: list[str]):
    async def connect(host, **kw):  # noqa: ANN001, ANN003
        first = kw["kex_algs"][0]
        calls.append(first)
        if first != "diffie-hellman-group1-sha1":
            await asyncio.sleep(3600)                      # 卡在金鑰交換（黑畫面）
        return _FakeConn()
    return connect


async def test_kex_hang_falls_back_to_group1_first_and_remembers(db_session, monkeypatch) -> None:
    r = await _router(db_session, host_key=_real_host_key())
    calls: list[str] = []
    monkeypatch.setattr(svc.asyncssh, "connect", _hangs_unless_group1_first(calls))
    monkeypatch.setattr(svc, "CONNECT_TIMEOUT", 0.3)
    async with svc.CLISession(r) as s:
        assert s is not None
    assert calls == ["curve25519-sha256", "diffie-hellman-group1-sha1"]
    assert r.dataset_status["login"]["kex"] == "group1_first"
    # 下一次直接用 group1 優先，不再先卡一次
    calls.clear()
    async with svc.CLISession(r):
        pass
    assert calls == ["diffie-hellman-group1-sha1"]


async def test_kex_fallback_is_not_used_for_wrong_password(db_session, monkeypatch) -> None:
    r = await _router(db_session, host_key=_real_host_key())
    calls: list[str] = []

    async def denied(host, **kw):  # noqa: ANN001, ANN003
        calls.append(kw["kex_algs"][0])
        raise svc.asyncssh.PermissionDenied("bad password")
    monkeypatch.setattr(svc.asyncssh, "connect", denied)
    with pytest.raises(svc.DrayTekError) as e:
        async with svc.CLISession(r):
            pass
    assert e.value.code == "draytek_auth_failed" and len(calls) == 1      # 帳密錯就是錯，不換順序重試


async def test_host_key_fetch_falls_back_to_group1_first(monkeypatch) -> None:
    from app.services import ssh_tunnel as st
    calls: list[str] = []

    async def get_key(host, **kw):  # noqa: ANN001, ANN003
        calls.append(kw["kex_algs"][0])
        if kw["kex_algs"][0] != "diffie-hellman-group1-sha1":
            await asyncio.sleep(3600)
        return asyncssh.import_public_key(_real_host_key())
    monkeypatch.setattr(st.asyncssh, "get_server_host_key", get_key)

    async def no_guard(*a, **k):  # noqa: ANN002, ANN003
        return None
    monkeypatch.setattr(st, "guard_ssh_target", no_guard)
    info = await st.fetch_host_key_with_fallback("192.0.2.10", 22, timeout=0.3)
    assert calls == ["curve25519-sha256", "diffie-hellman-group1-sha1"]
    assert info["key_type"] == "ssh-ed25519" and info["kex"] == "group1_first"


# ── 路由器在 jt-ipam 沒有裝置時自動建立（客戶 12-21：新加的分店 VPN 一條都配不起來）──
async def test_sync_creates_the_router_device_when_missing(db_session) -> None:
    from app.models.device import Device
    ips = await _subnet(db_session)
    r = await _router(db_session, host="10.100.10.10")       # 管理位址剛好有 IP 記錄、還沒連裝置
    await svc.sync_with(db_session, r, FakeVigor())
    await db_session.flush()
    dev = (await db_session.execute(select(Device).where(Device.name == r.name))).scalars().one()
    assert (dev.type, dev.vendor, dev.model) == ("router", "DrayTek", "Vigor2927Vac")
    await db_session.refresh(ips["10.100.10.10"])
    assert ips["10.100.10.10"].device_id == dev.id
    t = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{r.id}"))).scalars().one()
    assert t.a_device_id == dev.id                            # VPN 有本端裝置了，才配得起來
    # 再同步一次不會多建
    await svc.sync_with(db_session, r, FakeVigor())
    await db_session.flush()
    assert len((await db_session.execute(select(Device).where(Device.name == r.name))).scalars().all()) == 1


async def test_sync_reuses_an_existing_device_and_keeps_its_fields(db_session) -> None:
    from app.models.device import Device
    r = await _router(db_session)
    dev = Device(name=r.name, type="firewall", vendor="Our vendor note")
    db_session.add(dev)
    await db_session.flush()
    await svc.sync_with(db_session, r, FakeVigor())
    await db_session.flush()
    assert len((await db_session.execute(select(Device).where(Device.name == r.name))).scalars().all()) == 1
    await db_session.refresh(dev)
    assert (dev.type, dev.vendor) == ("firewall", "Our vendor note")      # 使用者填的不改
    assert dev.model == "Vigor2927Vac"                                     # 空著的補上


async def test_sync_uses_the_device_linked_to_the_management_ip(db_session) -> None:
    from app.models.device import Device
    ips = await _subnet(db_session)
    other = Device(name=f"hq-router-{uuid.uuid4().hex[:4]}", type="router")
    db_session.add(other)
    await db_session.flush()
    ips["10.100.10.11"].device_id = other.id
    r = await _router(db_session, host="10.100.10.11")
    await svc.sync_with(db_session, r, FakeVigor())
    await db_session.flush()
    assert (await db_session.execute(select(Device).where(Device.name == r.name))).scalars().first() is None
    t = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{r.id}"))).scalars().one()
    assert t.a_device_id == other.id
