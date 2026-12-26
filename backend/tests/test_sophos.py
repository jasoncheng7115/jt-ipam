"""Sophos Firewall 整合（SFOS XML API，唯讀）。

大多數測試用一個假的 APIController 取代對外連線（`safe_request`），依 reqxml 裡要的實體回對應的 XML；
回應形狀在 tests/sophos_mock.py（照官方文件的參數表與 Sophos 官方 SDK）。另有一項走真的 TCP。
位址一律用 RFC 5737。
"""
from __future__ import annotations

import re
import uuid
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest
from app.models.address import IPAddress
from app.models.nat import NATTranslation
from app.models.physical import VPNTunnel
from app.models.section import Section
from app.models.sophos import SophosFirewall, SophosHostObject, SophosRule
from app.models.subnet import Subnet
from app.services import sophos as svc
from app.services.fw_review import normalize_sophos
from sqlalchemy import select

from tests.sophos_mock import ENTITIES, HEAD, LOGIN_OK, PASSWORD, USER, SophosMock

pytestmark = pytest.mark.anyio

_HEAD = HEAD
_LOGIN_OK = LOGIN_OK


class FakeSFOS:
    """假的 APIController：記下每一份請求，依 `<Get><實體>` 回 XML。"""

    def __init__(self) -> None:
        self.requests: list[str] = []
        self.status: str | None = None        # 例如 '<Status code="534">…</Status>'
        self.login_ok = True
        self.zero: set[str] = set()
        self.denied: set[str] = set()

    async def __call__(self, method: str, url: str, **kw: Any) -> httpx.Response:
        assert method == "POST"
        assert url.endswith("/webconsole/APIController")
        reqxml = parse_qs(kw["content"].decode())["reqxml"][0]
        self.requests.append(reqxml)
        if self.status:
            return httpx.Response(200, text=f"{_HEAD}{self.status}</Response>")
        if not self.login_ok:
            return httpx.Response(200, text=f"{_HEAD}<Login><status>Authentication Failure</status></Login></Response>")
        m = re.search(r"<Get><(\w+)>", reqxml)
        if not m:
            return httpx.Response(200, text=f"{_HEAD}{_LOGIN_OK}</Response>")
        ent = m.group(1)
        if ent in self.zero:
            body = f'<{ent}><Status>Number of records Zero.</Status></{ent}>'
        elif ent in self.denied:
            body = f'<{ent}><Status code="541">You do not have permission to perform this operation.</Status></{ent}>'
        else:
            body = ENTITIES.get(ent, "")
        return httpx.Response(200, text=f"{_HEAD}{_LOGIN_OK}{body}</Response>")


@pytest.fixture
def fake(monkeypatch) -> FakeSFOS:
    f = FakeSFOS()
    monkeypatch.setattr(svc, "safe_request", f)
    return f


async def _fw(db, **kw) -> SophosFirewall:
    fw = SophosFirewall(name=f"sfos-{uuid.uuid4().hex[:6]}", api_url="https://192.0.2.1:4444", username="api-ro",
                        password_enc=b"x", password_nonce=b"x", sync_rules=True, sync_hosts=True, sync_nat=True,
                        **kw)
    db.add(fw)
    await db.flush()
    fw.password_enc, fw.password_nonce = svc.encrypt_password(fw.id, "p<a&ss")
    await db.flush()
    return fw


async def _ips(db) -> dict[str, IPAddress]:
    sec = Section(name=f"sec-{uuid.uuid4().hex[:6]}")
    db.add(sec)
    await db.flush()
    out: dict[str, IPAddress] = {}
    for cidr, ips in (("192.0.2.0/24", ("192.0.2.10", "192.0.2.11", "192.0.2.12")),
                      ("198.51.100.0/24", ("198.51.100.20",))):
        sub = Subnet(section_id=sec.id, cidr=cidr)
        db.add(sub)
        await db.flush()
        for ip in ips:
            out[ip] = IPAddress(subnet_id=sub.id, ip=ip, state="active")
            db.add(out[ip])
    await db.flush()
    return out


async def test_password_is_xml_escaped_in_every_request(db_session, fake) -> None:
    """密碼帶 `<`、`&` 不跳脫的話，整份請求會變成另一份 XML（或被插入別的指令）。"""
    fw = await _fw(db_session)
    await svc.get_entity(fw, "IPHost")
    assert "<Password>p&lt;a&amp;ss</Password>" in fake.requests[0]
    assert "p<a&ss" not in fake.requests[0]


async def test_full_sync_mirrors_rules_hosts_nat_arp_and_vpn(db_session, fake) -> None:
    ips = await _ips(db_session)
    fw = await _fw(db_session)
    counts = await svc.sync_instance(db_session, fw)
    await db_session.flush()
    assert "errors" not in counts, counts
    assert fw.last_error is None
    assert fw.api_version == "2200.1"

    rules = {r.name: r for r in (await db_session.execute(
        select(SophosRule).where(SophosRule.firewall_id == fw.id))).scalars()}
    assert set(rules) == {"Allow web", "Old rule"}
    web = rules["Allow web"]
    assert (web.position, web.action, web.disabled) == (1, "Accept", False)
    assert (web.source_zones, web.dest_zones) == ("WAN", "DMZ")
    assert web.destination == "web1, web-group"
    assert web.source is None                       # 沒寫＝Any
    assert web.service == "HTTPS"
    assert rules["Old rule"].disabled is True

    hosts = {(h.name, h.kind): h for h in (await db_session.execute(
        select(SophosHostObject).where(SophosHostObject.firewall_id == fw.id))).scalars()}
    assert hosts[("lan-net", "address")].value == "192.0.2.0/24"
    assert hosts[("web-group", "group")].members == ["web1"]
    assert hosts[("api-host", "fqdn")].value == "api.example.net"

    # NAT：只收有轉換目的地的（DNAT），物件名稱換成位址才連得到 IPAM；純 SNAT 不收
    nats = (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"sophos:{fw.id}"))).scalars().all()
    assert [n.name for n in nats] == ["Publish web"]
    assert nats[0].dst_ip_id == ips["192.0.2.10"].id
    assert nats[0].src_ip_id == ips["198.51.100.20"].id
    assert nats[0].src_interface == "Port2"

    # ARP：REACHABLE 才記上線證據；STALE 只補 MAC；PERMANENT 不碰
    await db_session.refresh(ips["192.0.2.10"])
    await db_session.refresh(ips["192.0.2.11"])
    await db_session.refresh(ips["192.0.2.12"])
    assert "arp:sophos" in (ips["192.0.2.10"].arp_seen or {})
    assert str(ips["192.0.2.10"].mac).lower() == "00:1b:44:11:3a:b7"
    assert "arp:sophos" not in (ips["192.0.2.11"].arp_seen or {})
    assert str(ips["192.0.2.11"].mac).lower() == "00:1b:44:11:3a:b8"
    assert ips["192.0.2.12"].mac is None

    # VPN：只收站對站，遠端存取不是兩個站台之間的通道
    tunnels = (await db_session.execute(select(VPNTunnel).where(
        VPNTunnel.source_origin == f"sophos:{fw.id}"))).scalars().all()
    assert [t.name for t in tunnels] == [f"{fw.name}/ipsec/to-branch"]
    assert tunnels[0].b_endpoint == "203.0.113.9"
    assert tunnels[0].status == "active"


async def test_resync_removes_what_the_firewall_no_longer_has(db_session, fake) -> None:
    await _ips(db_session)
    fw = await _fw(db_session)
    await svc.sync_instance(db_session, fw)
    await db_session.flush()
    fake.zero |= {"FirewallRule", "NATRule"}
    await svc.sync_instance(db_session, fw)
    await db_session.flush()
    assert not (await db_session.execute(select(SophosRule).where(SophosRule.firewall_id == fw.id))).scalars().all()
    assert not (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"sophos:{fw.id}"))).scalars().all()


async def test_zero_records_is_not_an_error(db_session, fake) -> None:
    fw = await _fw(db_session)
    fake.zero.add("FQDNHost")
    assert await svc.get_entity(fw, "FQDNHost") == []


async def test_one_unreadable_entity_does_not_stop_the_rest(db_session, fake) -> None:
    """管理員角色讀不到某個實體很常見：那一段記錯誤，其他照常同步。"""
    await _ips(db_session)
    fw = await _fw(db_session)
    fake.denied.add("FirewallRule")
    counts = await svc.sync_instance(db_session, fw)
    assert "rules" in counts["errors"]
    assert counts["nat"] == 1
    assert "rules" in (fw.last_error or "")


async def test_hosts_unreadable_skips_nat_instead_of_wiping_it(db_session, fake) -> None:
    """主機物件讀不到時 NAT 的位址換不了：這一輪不動 NAT，而不是把舊的全刪掉或寫成沒連 IPAM 的版本。"""
    await _ips(db_session)
    fw = await _fw(db_session)
    await svc.sync_instance(db_session, fw)
    await db_session.flush()
    fake.denied.add("IPHost")
    counts = await svc.sync_instance(db_session, fw)
    await db_session.flush()
    assert "nat" in counts["errors"]
    nats = (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"sophos:{fw.id}"))).scalars().all()
    assert len(nats) == 1
    assert nats[0].dst_ip_id is not None


@pytest.mark.parametrize(("status", "code"), [
    ('<Status code="532">API operations are not allowed from the requester IP address.</Status>', "sophos_api_disabled"),
    ('<Status code="534">API operations are not allowed from the requester IP address.</Status>',
     "sophos_ip_not_allowed"),
])
async def test_api_off_and_ip_not_allowed_say_what_to_do(db_session, fake, status: str, code: str) -> None:
    fw = await _fw(db_session)
    fake.status = status
    with pytest.raises(svc.SophosError) as ei:
        await svc.diagnose(fw)
    assert ei.value.code == code


async def test_login_failure(db_session, fake) -> None:
    fw = await _fw(db_session)
    fake.login_ok = False
    with pytest.raises(svc.SophosError) as ei:
        await svc.diagnose(fw)
    assert ei.value.code == "sophos_login_failed"


async def test_diagnose_lists_every_entity(db_session, fake) -> None:
    fw = await _fw(db_session)
    fake.denied.add("IPSecConnection")
    out = await svc.diagnose(fw)
    by = {c["endpoint"]: c for c in out["checks"]}
    assert by["firewall_rules"] == {"endpoint": "firewall_rules", "ok": True, "rows": 2}
    assert by["ipsec"]["ok"] is False
    assert out["ok_count"] == len(out["checks"]) - 1
    assert out["api_version"] == "2200.1"


def test_not_xml_and_not_api_are_reported() -> None:
    """登入頁（HTML）或別的服務回來的內容：講清楚不是 Sophos API。"""
    import asyncio

    fw = SophosFirewall(id=uuid.uuid4(), name="x", api_url="https://192.0.2.1:4444", username="u",
                        password_enc=b"", password_nonce=b"")
    fw.password_enc, fw.password_nonce = svc.encrypt_password(fw.id, "p")

    async def html(*_a: Any, **_k: Any) -> httpx.Response:
        return httpx.Response(200, text="<html><body>login</body></html>")

    orig = svc.safe_request
    svc.safe_request = html          # type: ignore[assignment]
    try:
        with pytest.raises(svc.SophosError) as ei:
            asyncio.run(svc.get_entity(fw, "IPHost"))
        assert ei.value.code == "sophos_not_api"
    finally:
        svc.safe_request = orig      # type: ignore[assignment]


def test_rule_normalisation_uses_the_name_and_ignores_order() -> None:
    """名稱就是識別；順序被拖動不算「規則變了」（與其他廠牌一致）。"""
    from app.services.fw_review import rules_hash

    def row(**kw: Any) -> Any:
        base = {"name": "a", "action": "Accept", "disabled": False, "source_zones": "LAN", "dest_zones": "WAN",
                "service": None, "source": None, "destination": None, "policy_type": "Network", "description": None,
                "position": 1}
        base.update(kw)
        return type("R", (), base)()
    a = normalize_sophos([row(name="a", position=1), row(name="b", position=2)])
    b = normalize_sophos([row(name="b", position=1), row(name="a", position=2)])
    assert rules_hash(a) == rules_hash(b)
    c = normalize_sophos([row(name="a", action="Drop"), row(name="b", position=2)])
    assert rules_hash(a) != rules_hash(c)


# ─────────────────── API ───────────────────

async def test_api_crud_never_returns_the_password_and_delete_cleans_shared_rows(
        client, auth_headers, db_session, fake) -> None:
    await _ips(db_session)
    await db_session.commit()
    r = await client.post("/api/v1/sophos", headers=auth_headers, json={
        "name": "sfos-api", "api_url": "https://192.0.2.1:4444/", "username": "api-ro", "password": "s3cret!",
        "sync_rules": True, "sync_hosts": True, "sync_nat": True})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["api_url"] == "https://192.0.2.1:4444"
    assert "password" not in body
    assert "s3cret" not in r.text
    fid = body["id"]

    r = await client.post(f"/api/v1/sophos/{fid}/test", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["ok_count"] == 7

    fw = await db_session.get(SophosFirewall, uuid.UUID(fid))
    await svc.sync_instance(db_session, fw)
    await db_session.commit()
    rules = (await client.get(f"/api/v1/sophos/{fid}/rules", headers=auth_headers)).json()["items"]
    assert [x["name"] for x in rules] == ["Allow web", "Old rule"]
    hosts = (await client.get(f"/api/v1/sophos/{fid}/hosts", headers=auth_headers)).json()["items"]
    assert {h["kind"] for h in hosts} == {"address", "group", "fqdn"}

    # 改名不帶密碼＝密碼不變
    r = await client.patch(f"/api/v1/sophos/{fid}", headers=auth_headers, json={"name": "sfos-renamed"})
    assert r.status_code == 200
    await db_session.refresh(fw)
    assert svc._decrypt_password(fw) == "s3cret!"

    r = await client.delete(f"/api/v1/sophos/{fid}", headers=auth_headers)
    assert r.status_code == 204
    left = (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"sophos:{fid}"))).scalars().all()
    assert left == []
    assert (await db_session.execute(select(VPNTunnel).where(
        VPNTunnel.source_origin == f"sophos:{fid}"))).scalars().all() == []


async def test_test_endpoint_reports_502_with_the_error_code(client, auth_headers, db_session, fake) -> None:
    r = await client.post("/api/v1/sophos", headers=auth_headers, json={
        "name": "sfos-534", "api_url": "https://192.0.2.1:4444", "username": "u", "password": "p"})
    fid = r.json()["id"]
    fake.status = '<Status code="534">API operations are not allowed from the requester IP address.</Status>'
    r = await client.post(f"/api/v1/sophos/{fid}/test", headers=auth_headers)
    assert r.status_code == 502
    assert r.json()["detail"]["code"] == "sophos_ip_not_allowed"


async def test_non_admin_cannot_manage_but_read_all_viewer_sees_rules(client, db_session, fake) -> None:
    from app.core.security import hash_password
    from app.models.permission import Permission
    from app.models.user import User
    from app.services.auth import issue_access_token
    fw = await _fw(db_session)
    u = User(username=f"v-{uuid.uuid4().hex[:6]}", email=f"v-{uuid.uuid4().hex[:6]}@test.local", display_name="v",
             password_hash=hash_password("TestPassword2026!"), auth_provider="local", is_active=True, is_admin=False)
    db_session.add(u)
    await db_session.flush()
    db_session.add_all([Permission(object_type=t, object_id=None, principal_type="user", principal_id=u.id, level="read")
                        for t in ("infra", "subnet")])
    await db_session.commit()
    h = {"Authorization": f"Bearer {issue_access_token(u)}"}
    assert (await client.post("/api/v1/sophos", headers=h, json={
        "name": "x", "api_url": "https://192.0.2.1:4444", "username": "u", "password": "p"})).status_code == 403
    assert (await client.post(f"/api/v1/sophos/{fw.id}/test", headers=h)).status_code == 403
    assert (await client.get(f"/api/v1/sophos/{fw.id}/rules", headers=h)).status_code == 200
    listed = (await client.get("/api/v1/sophos", headers=h)).json()["items"]
    assert all("password" not in x for x in listed)


async def test_over_real_tcp_through_the_outbound_guard(db_session, monkeypatch) -> None:
    """不 monkeypatch safe_request：表單編碼、Content-Type、帳密跳脫都要真的過一次 HTTP。"""
    from app.core.config import get_settings
    # 本機 mock 在 127.0.0.1：跟正式環境一樣用出站允許清單放行（e2e 也是這樣設）
    monkeypatch.setattr(get_settings(), "outbound_allow_cidrs", ["127.0.0.1/32"])
    srv = SophosMock()
    try:
        fw = SophosFirewall(name=f"sfos-tcp-{uuid.uuid4().hex[:4]}", api_url=srv.url, username=USER,
                            password_enc=b"x", password_nonce=b"x")
        db_session.add(fw)
        await db_session.flush()
        fw.password_enc, fw.password_nonce = svc.encrypt_password(fw.id, PASSWORD)
        out = await svc.diagnose(fw)
        assert out["ok_count"] == len(out["checks"]), out
        hit = srv.hits("POST", "/webconsole/APIController")[0]
        assert hit["headers"]["content-type"] == "application/x-www-form-urlencoded"
        fw.password_enc, fw.password_nonce = svc.encrypt_password(fw.id, "wrong")
        with pytest.raises(svc.SophosError) as ei:
            await svc.diagnose(fw)
        assert ei.value.code == "sophos_login_failed"
    finally:
        srv.close()


async def test_ip_firewall_lookup_finds_sophos_rules_and_host_objects(db_session, fake) -> None:
    """IP 頁的防火牆反查：規則寫的是物件名稱（web1、web-group），要靠主機物件才對得到這個位址。"""
    from app.services.fw_lookup import rules_touching_ip
    await _ips(db_session)
    fw = await _fw(db_session)
    await svc.sync_instance(db_session, fw)
    await db_session.flush()
    out = await rules_touching_ip(db_session, "192.0.2.10")
    rules = [r for r in out["rules"] if r["source_type"] == "sophos"]
    assert [r["descr"] for r in rules] == ["Allow web"]          # 停用的 Old rule 不列
    assert rules[0]["firewall_id"] == str(fw.id)
    aliases = sorted(a["name"] for a in out["aliases"] if a["source_type"] == "sophos")
    assert aliases == ["lan-net", "web-group", "web1"]           # 網段物件涵蓋它也算；FQDN 不算
    other = await rules_touching_ip(db_session, "203.0.113.50")
    assert not [r for r in other["rules"] if r["source_type"] == "sophos"]
