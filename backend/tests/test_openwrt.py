"""OpenWrt 整合（LuCI 的 ubus JSON-RPC，唯讀）。

回應是**真機擷取**的內容（tests/fixtures/openwrt_25_12_6.json：OpenWrt 25.12.6＋LuCI，位址改成 RFC 5737），
用一個假的 safe_request 依 JSON-RPC 的（物件, 方法）回對應的那一份。真機回歸另見 test_openwrt_real.py。
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
from app.models.address import IPAddress
from app.models.dhcp import DHCPPoolRange, DHCPReservation
from app.models.nat import NATTranslation
from app.models.openwrt import OpenWrtIPSet, OpenWrtRouter, OpenWrtRule
from app.models.section import Section
from app.models.subnet import Subnet
from app.services import openwrt as svc
from app.services.fw_review import normalize_openwrt, rules_hash
from sqlalchemy import select

pytestmark = pytest.mark.anyio

FIX = json.loads((Path(__file__).parent / "fixtures" / "openwrt_25_12_6.json").read_text())
PASSWORD = "openwrt-test-pw"
SID = "a" * 32


class FakeOpenWrt:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any]]] = []
        self.denied: set[tuple[str, str]] = set()
        self.neigh = FIX["neigh"]["result"][1]["stdout"]

    async def __call__(self, method: str, url: str, **kw: Any) -> httpx.Response:
        assert method == "POST"
        assert url.endswith("/ubus")
        req = json.loads(kw["content"])
        sid, obj, meth, args = req["params"]
        self.calls.append((obj, meth, args))
        rid = req["id"]

        def ok(data: Any) -> httpx.Response:
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": rid, "result": [0, data]})
        if (obj, meth) == ("session", "login"):
            if args.get("password") != PASSWORD:
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": rid, "result": [6]})
            return ok({"ubus_rpc_session": SID, "acls": {}})
        if sid != SID or (obj, meth) in self.denied or (obj == "uci" and ("uci", args.get("config")) in self.denied):
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": rid,
                                             "error": {"code": -32002, "message": "Access denied"}})
        if (obj, meth) == ("uci", "get"):
            return ok(FIX["uci"][args["config"]]["result"][1])
        if (obj, meth) == ("luci-rpc", "getDHCPLeases"):
            return ok(FIX["getDHCPLeases"]["result"][1])
        if (obj, meth) == ("network.interface", "dump"):
            return ok(FIX["interface_dump"]["result"][1])
        if (obj, meth) == ("system", "board"):
            return ok(FIX["board"]["result"][1])
        if (obj, meth) == ("file", "exec"):
            return ok({"code": 0, "stdout": self.neigh})
        raise AssertionError((obj, meth))


@pytest.fixture
def fake(monkeypatch) -> FakeOpenWrt:
    f = FakeOpenWrt()
    monkeypatch.setattr(svc, "safe_request", f)
    return f


async def _router(db, **kw: Any) -> OpenWrtRouter:
    r = OpenWrtRouter(name=f"owrt-{uuid.uuid4().hex[:6]}", api_url="https://198.51.100.1", username="jtipam",
                      password_enc=b"x", password_nonce=b"x", **kw)
    db.add(r)
    await db.flush()
    r.password_enc, r.password_nonce = svc.encrypt_password(r.id, PASSWORD)
    await db.flush()
    return r


async def _ips(db) -> dict[str, IPAddress]:
    sec = Section(name=f"sec-{uuid.uuid4().hex[:6]}")
    db.add(sec)
    await db.flush()
    out: dict[str, IPAddress] = {}
    for cidr, ips in (("192.0.2.0/24", ("192.0.2.10", "192.0.2.50", "192.0.2.120")),
                      ("198.51.100.0/24", ("198.51.100.254",))):
        sub = Subnet(section_id=sec.id, cidr=cidr)
        db.add(sub)
        await db.flush()
        for ip in ips:
            out[ip] = IPAddress(subnet_id=sub.id, ip=ip, state="active")
            db.add(out[ip])
    await db.flush()
    return out


def test_neighbour_text_from_busybox_and_ip_full() -> None:
    busybox = "198.51.100.254 dev br-lan lladdr 42:e4:e9:19:86:0a ref 1 used 0/0/0 probes 4 REACHABLE\n"
    full = ("192.0.2.9 dev br-lan lladdr 00:1b:44:11:3a:b7 STALE\n"
            "192.0.2.8 dev br-lan  FAILED\n"
            "192.0.2.7 dev br-lan lladdr 00:1b:44:11:3a:b9 PERMANENT\n")
    assert svc.parse_neigh(busybox) == [("198.51.100.254", "42:e4:e9:19:86:0a", "REACHABLE")]
    assert svc.parse_neigh(full) == [("192.0.2.9", "00:1b:44:11:3a:b7", "STALE"), ("192.0.2.8", None, "FAILED"),
                                     ("192.0.2.7", "00:1b:44:11:3a:b9", "PERMANENT")]


def test_dhcp_range_is_relative_to_the_interface_network() -> None:
    """`start 100`、`limit 150` 是相對於介面網段的位置；超出網段的部分截掉，ignore 的介面不發放。"""
    pools, res = svc.dhcp_layout(FIX["uci"]["dhcp"]["result"][1]["values"], {"lan": "198.51.100.1/24"})
    assert pools == [{"subnet_cidr": "198.51.100.0/24", "start_ip": "198.51.100.100", "end_ip": "198.51.100.249",
                      "family": 4, "interface": "lan"}]
    assert [(x.ip, x.mac, x.hostname) for x in res] == [("192.0.2.50", "00:1b:44:11:3a:c1", "printer")]
    small = {"x": {".type": "dhcp", ".index": 0, "interface": "lan", "start": "200", "limit": "150"}}
    pools, _ = svc.dhcp_layout(small, {"lan": "10.0.0.1/24"})
    assert (pools[0]["start_ip"], pools[0]["end_ip"]) == ("10.0.0.200", "10.0.0.254")


async def test_full_sync_against_real_responses(db_session, fake) -> None:
    ips = await _ips(db_session)
    r = await _router(db_session)
    counts = await svc.sync_instance(db_session, r)
    await db_session.flush()
    assert "errors" not in counts, counts
    assert r.version == "OpenWrt 25.12.6 r33311-981c978eff"

    rules = (await db_session.execute(select(OpenWrtRule).where(OpenWrtRule.router_id == r.id)
                                      .order_by(OpenWrtRule.position))).scalars().all()
    assert [x.name for x in rules][-1] == "Allow SSH from mgmt"
    assert rules[0].name == "Allow-DHCP-Renew"            # 出廠規則照順序
    ssh = rules[-1]
    assert (ssh.target, ssh.src_zone, ssh.source, ssh.dest_port, ssh.proto) == (
        "ACCEPT", "wan", "198.51.100.0/24", "22", "tcp")
    sets = (await db_session.execute(select(OpenWrtIPSet).where(OpenWrtIPSet.router_id == r.id))).scalars().all()
    assert [(x.name, x.members) for x in sets] == [("servers", ["192.0.2.10", "192.0.2.0/28"])]

    nat = (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"openwrt:{r.id}"))).scalars().all()
    assert [(n.name, n.src_port, n.dst_port, n.protocol, n.src_interface) for n in nat] == [
        ("Publish web", 8443, 443, "tcp", "wan")]
    assert nat[0].dst_ip_id == ips["192.0.2.10"].id

    pools = (await db_session.execute(select(DHCPPoolRange).where(DHCPPoolRange.source_id == r.id))).scalars().all()
    assert [(p.start_ip, p.end_ip) for p in pools] == [("198.51.100.100", "198.51.100.249")]
    res = (await db_session.execute(select(DHCPReservation).where(DHCPReservation.source_id == r.id))).scalars().all()
    assert [x.ip for x in res] == ["192.0.2.50"]
    await db_session.refresh(ips["192.0.2.120"])
    assert "lease:openwrt" in (ips["192.0.2.120"].arp_seen or {})
    assert ips["192.0.2.120"].hostname == "laptop-07"

    # 真機那一刻的鄰居是 DELAY：只補 MAC，不算上線
    await db_session.refresh(ips["198.51.100.254"])
    assert "arp:openwrt" not in (ips["198.51.100.254"].arp_seen or {})
    assert str(ips["198.51.100.254"].mac).lower() == "42:e4:e9:19:86:0a"


async def test_reachable_neighbour_counts_as_online(db_session, fake) -> None:
    ips = await _ips(db_session)
    r = await _router(db_session)
    fake.neigh = "198.51.100.254 dev br-lan lladdr 42:e4:e9:19:86:0a ref 1 used 0/0/0 probes 4 REACHABLE\n"
    await svc.sync_instance(db_session, r)
    await db_session.flush()
    await db_session.refresh(ips["198.51.100.254"])
    assert "arp:openwrt" in (ips["198.51.100.254"].arp_seen or {})


async def test_only_read_calls_are_made(db_session, fake) -> None:
    await _ips(db_session)
    r = await _router(db_session)
    await svc.sync_instance(db_session, r)
    await svc.diagnose(r)
    assert {(o, m) for o, m, _a in fake.calls} <= svc.READ_CALLS
    assert all(a == {"command": "/sbin/ip", "params": ["-4", "neigh", "show"]}
               for o, m, a in fake.calls if (o, m) == ("file", "exec"))


async def test_missing_acl_reports_that_item_only(db_session, fake) -> None:
    """唯讀帳號的 ACL 缺一項：那一段記「Access denied」，其他照常（真機上試過 ACL 少給 uci get 的情況）。"""
    await _ips(db_session)
    r = await _router(db_session)
    fake.denied.add(("luci-rpc", "getDHCPLeases"))
    counts = await svc.sync_instance(db_session, r)
    assert "dhcp" in counts["errors"]
    assert "Access denied" in counts["errors"]["dhcp"]
    assert counts["nat"] == 1
    d = await svc.diagnose(r)
    assert [c["endpoint"] for c in d["checks"] if not c["ok"]] == ["dhcp_leases"]


async def test_login_failure(db_session, fake) -> None:
    r = await _router(db_session)
    r.password_enc, r.password_nonce = svc.encrypt_password(r.id, "wrong")
    with pytest.raises(svc.OpenWrtError) as ei:
        await svc.diagnose(r)
    assert ei.value.code == "openwrt_login_failed"


def test_rule_identity_survives_reordering() -> None:
    """匿名區段的名稱會隨位置改變：規則異動偵測用名稱當識別，在上面插一條不會讓底下全部變成「刪掉又新增」。"""
    def row(name: str, section: str) -> Any:
        return type("R", (), {"name": name, "section": section, "target": "ACCEPT", "src_zone": "wan",
                              "dest_zone": None, "proto": "tcp", "source": None, "destination": None,
                              "dest_port": "22", "disabled": False})()
    a = normalize_openwrt([row("ssh", "cfg0a"), row("web", "cfg0b")])
    b = normalize_openwrt([row("web", "cfg0a"), row("ssh", "cfg0c")])
    assert rules_hash(a) == rules_hash(b)


async def test_api_crud_and_cleanup(client, auth_headers, db_session, fake) -> None:
    await _ips(db_session)
    await db_session.commit()
    r = await client.post("/api/v1/openwrt", headers=auth_headers, json={
        "name": "owrt-api", "api_url": "https://198.51.100.1/", "username": "jtipam", "password": PASSWORD})
    assert r.status_code == 201, r.text
    body = r.json()
    assert "password" not in body
    assert PASSWORD not in r.text
    rid = body["id"]
    d = (await client.post(f"/api/v1/openwrt/{rid}/test", headers=auth_headers)).json()
    assert d["ok_count"] == len(d["checks"]) == 6
    obj = await db_session.get(OpenWrtRouter, uuid.UUID(rid))
    await svc.sync_instance(db_session, obj)
    await db_session.commit()
    assert (await client.get(f"/api/v1/openwrt/{rid}/rules", headers=auth_headers)).json()["items"]
    assert (await client.get(f"/api/v1/openwrt/{rid}/ipsets", headers=auth_headers)).json()["items"]
    assert (await client.delete(f"/api/v1/openwrt/{rid}", headers=auth_headers)).status_code == 204
    assert not (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"openwrt:{rid}"))).scalars().all()
    assert not (await db_session.execute(select(DHCPReservation).where(
        DHCPReservation.source_id == uuid.UUID(rid)))).scalars().all()


async def test_ip_firewall_lookup_resolves_ipsets(db_session, fake) -> None:
    from app.services.fw_lookup import rules_touching_ip
    await _ips(db_session)
    r = await _router(db_session)
    await svc.sync_instance(db_session, r)
    await db_session.flush()
    out = await rules_touching_ip(db_session, "192.0.2.10")
    assert [a["name"] for a in out["aliases"] if a["source_type"] == "openwrt"] == ["servers"]
    ssh = await rules_touching_ip(db_session, "198.51.100.77")
    assert [x["descr"] for x in ssh["rules"] if x["source_type"] == "openwrt"] == ["Allow SSH from mgmt"]
