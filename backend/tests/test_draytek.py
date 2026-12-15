"""DrayTek Vigor（SSH，唯讀）同步流程。

回應來自原廠手冊的範例輸出（tests/fixtures/draytek/，見其 README），**不是實機**；`vpn list <n> out|net`
手冊沒有範例，這裡照手冊「`% 欄位 : 值`」的格式與它列出的欄位名稱組出來（Remote Network IP／Mask、
Server IP/Host Name for VPN）。實機驗證之前，整合在畫面上標 Beta。

假路由器記下每一個收到的指令：守門的是「只送常數清單裡的查詢」、「失敗的資料集保留上一次的資料」、
「帳密欄位不會進任何地方」。
"""
from __future__ import annotations

import asyncio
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
         "srv nat showall": "srv_nat_showall.txt", "wan status": "wan_status.txt"}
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
        if cmd.startswith("vpn list "):
            _v, _l, idx, kind = cmd.split()
            body = VPN1[kind] if idx == "1" else UNUSED
            return f"> {cmd}\n{body}> "
        raise AssertionError(cmd)


async def _router(db, **kw: Any) -> DrayTekRouter:
    fields: dict[str, Any] = {"host_key": "ssh-ed25519 AAAA", "ssh_ack_by": "admin", "ssh_ack_at": datetime.now(UTC),
                              "ssh_ack_version": SSH_WARNING_VERSION, **kw}
    r = DrayTekRouter(name=f"vigor-{uuid.uuid4().hex[:6]}", host="10.100.10.1", username="admin",
                      password_enc=b"x", password_nonce=b"x", **fields)
    db.add(r)
    await db.flush()
    r.password_enc, r.password_nonce = svc.encrypt_password(r.id, "router-pass")
    await db.flush()
    return r


async def _subnet(db) -> dict[str, IPAddress]:
    sec = Section(name=f"sec-{uuid.uuid4().hex[:6]}")
    db.add(sec)
    await db.flush()
    sub = Subnet(section_id=sec.id, cidr="10.100.10.0/24")
    db.add(sub)
    await db.flush()
    out = {}
    for ip in ("10.100.10.10", "10.100.10.11", "10.100.10.12", "10.100.10.55", "10.100.10.96"):
        out[ip] = IPAddress(subnet_id=sub.id, ip=ip, state="active")
        db.add(out[ip])
    await db.flush()
    return out


def test_only_constant_queries_are_allowed() -> None:
    for ok in ("sys version", "vlan status", "srv nat showall", "vpn list 1 com", "vpn list 32 net"):
        assert svc.is_allowed(ok), ok
    for bad in ("vlan off", "sys reboot", "srv nat openport 1 1 -v", "vpn list 33 com", "vpn list 1 all",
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
    db_session.add(Permission(object_type="subnet", object_id=None, principal_type="user", principal_id=u.id,
                              level="read"))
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
        raise ssh_tunnel.SSHTunnelError("x", code="ssh_kex_timeout", seconds=f"{timeout:.0f}", host=host, port=port)
    monkeypatch.setattr(ssh_tunnel, "fetch_host_key", fake_fetch)
    r = await client.post("/api/v1/draytek/host-key", headers=auth_headers, json={"host": "192.0.2.1", "port": 22})
    assert r.status_code == 502 and r.json()["detail"]["code"] == "ssh_kex_timeout"
    assert seen["timeout"] >= 30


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
