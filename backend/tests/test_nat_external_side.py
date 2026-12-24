"""NAT 規則「對外那一側」要跟防火牆上設定的一樣：對外位址、對外埠、來源限制。

2026-12-24 正式站台接上 Cloudflare 才發現：OPNsense 新版 API 的欄位叫 `destination.network`／`destination.port`，
程式讀的是 `destination_net`／`destination_port`，所以對外位址從沒存到（同一個介面有兩個公網位址就分不出來），
對外埠與內部埠不同時也記成內部埠。欄位名稱照正式防火牆的實際回應。
"""
from __future__ import annotations

import uuid
from typing import Any

import pytest
from sqlalchemy import select

from app.models.firewall import OPNsenseFirewall, OPNsenseSyncedAlias
from app.models.nat import NATTranslation
from app.services import opnsense_firewall as opn
from app.services import public_dns as pd
from app.services.nat_sources import single_address
from tests.test_public_dns import WAN1, WAN2, _cf, _fw, _host


def _row(ident: str, **kw: Any) -> dict[str, Any]:
    return {"uuid": ident, "disabled": "0", "interface": "opt2", "%interface": "WAN2", "ipprotocol": "inet",
            "protocol": "tcp", "is_automatic": False, "destination.not": "0", "source.not": "0", "descr": ident, **kw}


async def _sync(db, monkeypatch, fw: OPNsenseFirewall, d_nat: list[dict[str, Any]],
                one: list[dict[str, Any]] | None = None) -> dict[str, NATTranslation]:
    async def _post(_fw: Any, path: str, _body: Any = None, **_k: Any) -> dict[str, Any]:
        return {"rows": d_nat if "d_nat" in path else (one or []) if "one_to_one" in path else []}

    async def _ifmap(_fw: Any) -> dict[str, str]:
        return {"opt2": "WAN2"}
    monkeypatch.setattr(opn, "_api_post", _post)
    monkeypatch.setattr(opn, "_iface_name_map", _ifmap)
    await opn.sync_nat_rules(db, fw)
    await db.flush()
    return {n.external_id: n for n in (await db.execute(
        select(NATTranslation).where(NATTranslation.source_origin == f"opnsense:{fw.id}"))).scalars()}


async def test_opnsense_dotted_fields_are_read(db_session, monkeypatch) -> None:
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["opt2", "wan2"], WAN2: ["opt2", "wan2"]})
    got = await _sync(db_session, monkeypatch, fw, [
        _row("diff", **{"destination.network": f"{WAN1}/32", "destination.port": "18006", "target": "10.20.0.5",
                        "local-port": "8006", "source.network": "partners"}),
        _row("bare", **{"destination.network": WAN2, "destination.port": "443", "target": "10.20.0.5", "local-port": "443"}),
        _row("self", **{"destination.network": "wanip", "destination.port": "Port_SMTP", "target": "10.20.0.5",
                        "local-port": "Port_SMTP", "source.network": "any"}),
    ])
    d, b, s = got["diff"], got["bare"], got["self"]
    assert (d.ext_address, d.src_port, d.dst_port, d.src_alias, d.dst_ip_id) == (WAN1, 18006, 8006, "partners", ipa.id)
    assert (b.ext_address, b.src_port, b.dst_alias) == (WAN2, 443, None)
    assert (s.ext_address, s.dst_alias, s.src_port, s.src_port_alias, s.dst_port_alias, s.src_alias) == (
        None, "wanip", None, "Port_SMTP", "Port_SMTP", None)


async def test_opnsense_one_to_one_uses_external_and_source(db_session, monkeypatch) -> None:
    """1:1 的模型沒有 target：external 是對外位址，source_net 是內部主機（OPNsense Filter.xml）。"""
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"]})
    got = await _sync(db_session, monkeypatch, fw, [], [
        {"uuid": "bin", "enabled": "1", "interface": "wan", "external": WAN1, "source_net": "10.20.0.5/32",
         "destination_net": "any", "description": "1:1"}])
    assert (got["bin"].ext_address, got["bin"].dst_ip_id, got["bin"].src_alias, got["bin"].dst_alias) == (WAN1, ipa.id, None, None)


async def test_two_public_addresses_on_one_interface_are_told_apart(db_session, monkeypatch) -> None:
    """正式站台的樣子：同一個介面兩個公網位址，443 各轉到不同主機；名稱只能列在自己那一台。"""
    web, meet = await _host(db_session), await _host(db_session, "10.21.0.6", "10.21.0.0/24")
    fw = await _fw(db_session, {WAN1: ["opt2", "wan2"], WAN2: ["opt2", "wan2"]})
    await _sync(db_session, monkeypatch, fw, [
        _row("web", **{"destination.network": f"{WAN1}/32", "destination.port": "443", "target": "10.20.0.5", "local-port": "443"}),
        _row("meet", **{"destination.network": WAN2, "destination.port": "443", "target": "10.21.0.6", "local-port": "443"})])
    await _cf(db_session, [("www.example.com", "A", WAN1, True), ("meet.example.com", "A", WAN2, False)])
    assert [(n["name"], n["ambiguous"]) for n in await pd.names_for_host(db_session, "10.20.0.5", web.id)] == [("www.example.com", False)]
    assert [(n["name"], n["ambiguous"]) for n in await pd.names_for_host(db_session, "10.21.0.6", meet.id)] == [("meet.example.com", False)]


async def test_port_alias_decides_whether_proxied_names_reach_it(db_session, monkeypatch) -> None:
    """埠寫成別名時用別名的內容判斷：經過代理的名稱只到得了網頁那幾個埠，到不了 21115。"""
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["opt2", "wan2"]})
    db_session.add_all([
        OPNsenseSyncedAlias(firewall_id=fw.id, name="Port_RD", alias_type="port", content=["21115:21117"], member_count=1),
        OPNsenseSyncedAlias(firewall_id=fw.id, name="Port_Web", alias_type="port", content=["80", "443"], member_count=2)])
    base = {"destination.network": WAN1, "target": "10.20.0.5"}
    await _cf(db_session, [("www.example.com", "A", WAN1, True), ("rd.example.com", "A", WAN1, False)])
    await _sync(db_session, monkeypatch, fw, [_row("rd", **base, **{"destination.port": "Port_RD", "local-port": "Port_RD"})])
    assert [n["name"] for n in await pd.names_for_host(db_session, "10.20.0.5", ipa.id)] == ["rd.example.com"]
    await _sync(db_session, monkeypatch, fw, [_row("web", **base, **{"destination.port": "Port_Web", "local-port": "Port_Web"})])
    got = {n["name"]: n["ports"] for n in await pd.names_for_host(db_session, "10.20.0.5", ipa.id)}
    assert got == {"rd.example.com": [80, 443], "www.example.com": [80, 443]}
    # 別名內容沒有同步到：不下結論，照舊當成連得到
    await _sync(db_session, monkeypatch, fw, [_row("x", **base, **{"destination.port": "Port_None", "local-port": "Port_None"})])
    assert len(await pd.names_for_host(db_session, "10.20.0.5", ipa.id)) == 2


@pytest.mark.parametrize(("raw", "want"), [
    ("203.0.113.5", "203.0.113.5"), ("203.0.113.5/32", "203.0.113.5"), ("2001:db8::5/128", "2001:db8::5"),
    ("203.0.113.0/29", None), ("0.0.0.0", None), ("wanip", None), ("", None), (None, None),
    ("203.0.113.1-203.0.113.9", None), ({"a": 1}, None)])
def test_single_address(raw: Any, want: str | None) -> None:
    assert single_address(raw) == want


async def test_pfsense_keeps_the_external_address(db_session, monkeypatch) -> None:
    from app.models.pfsense import PfSenseFirewall
    from app.services import pfsense as pf
    fw = PfSenseFirewall(name=f"pf-{uuid.uuid4().hex[:6]}", api_url="https://192.0.2.7", api_key_enc=b"x", api_key_nonce=b"y")
    db_session.add(fw)
    await db_session.flush()

    async def _get(_fw: Any, _ep: str, **_k: Any) -> list[dict[str, Any]]:
        return [{"interface": "wan", "protocol": "tcp", "destination": WAN2, "destination_port": "443",
                 "target": "10.20.0.5", "local_port": "443", "descr": "a"},
                {"interface": "wan", "protocol": "tcp", "destination": "wan:ip", "destination_port": "80",
                 "target": "10.20.0.5", "local_port": "80", "descr": "b"}]
    monkeypatch.setattr(pf, "_api_get", _get)
    await pf.sync_nat(db_session, fw)
    await db_session.flush()
    got = {n.name: n.ext_address for n in (await db_session.execute(
        select(NATTranslation).where(NATTranslation.source_origin == f"pfsense:{fw.id}"))).scalars()}
    assert got == {"a": WAN2, "b": None}
