"""站對站 VPN 用兩端網段配對（客戶 12-18）。

DrayTek 的 CLI 把撥入設定檔的遠端閘道 198.51.100.221 印成 `198.51.100.2200000000000000000`（客戶實機是 15 個字元的最長形式
IP 被截斷；這裡用文件專用位址示意），撥入端拿不到對方位址，只靠端點比對就只有單向。兩端的網段剛好相反：A 的本端 / 遠端＝B 的遠端 / 本端，
用這個配對。只在別的方法配不起來時用；有好幾個候選就不配（不猜）；0.0.0.0/0 不拿來比。
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models.device import Device
from app.models.physical import VPNTunnel
from app.services.vpn_pairing import link_peers

pytestmark = pytest.mark.anyio


async def _dev(db, name: str) -> Device:
    d = Device(name=f"{name}-{uuid.uuid4().hex[:4]}", type="router")
    db.add(d)
    await db.flush()
    return d


def _t(name: str, dev: Device, local: list[str] | None, remote: list[str] | None, **kw) -> VPNTunnel:
    return VPNTunnel(name=f"{name}-{uuid.uuid4().hex[:4]}", type=kw.pop("type", "ipsec_ikev1"), status="active",
                     a_device_id=dev.id, a_networks=local, b_networks=remote, **kw)


async def test_dial_in_without_peer_address_pairs_by_networks(db_session) -> None:
    a, b = await _dev(db_session, "vigor-a"), await _dev(db_session, "vigor-b")
    ta = _t("a/l2l/2", a, ["10.0.0.0/8"], ["192.168.14.0/24"], a_endpoint="198.51.100.76")   # 撥入，對方位址讀不到
    tb = _t("b/l2l/1", b, ["192.168.14.0/24"], ["10.0.0.0/8"], a_endpoint="203.0.113.221",
            b_endpoint="198.51.100.76")
    db_session.add_all([ta, tb])
    await link_peers(db_session)
    assert (ta.b_device_id, ta.pairing_method) == (b.id, "subnet_match")
    assert (tb.b_device_id, tb.pairing_method) == (a.id, "ipsec_endpoint")    # 端點配得到的照舊用端點


async def test_networks_must_match_both_ways(db_session) -> None:
    a, b = await _dev(db_session, "vigor-a"), await _dev(db_session, "vigor-b")
    ta = _t("a/1", a, ["10.0.0.0/8"], ["192.168.14.0/24"])
    tb = _t("b/1", b, ["192.168.14.0/24"], ["172.16.0.0/12"])           # 只對上一半
    db_session.add_all([ta, tb])
    await link_peers(db_session)
    assert ta.b_device_id is None and tb.b_device_id is None


async def test_ambiguous_candidates_are_not_guessed(db_session) -> None:
    a, b, c = await _dev(db_session, "hq"), await _dev(db_session, "br1"), await _dev(db_session, "br2")
    ta = _t("hq/1", a, ["10.0.0.0/8"], ["192.168.14.0/24"])
    tb = _t("br1/1", b, ["192.168.14.0/24"], ["10.0.0.0/8"])
    tc = _t("br2/1", c, ["192.168.14.0/24"], ["10.0.0.0/8"])            # 兩個分點用同一組網段
    db_session.add_all([ta, tb, tc])
    await link_peers(db_session)
    assert ta.b_device_id is None


async def test_default_route_is_not_used(db_session) -> None:
    a, b = await _dev(db_session, "a"), await _dev(db_session, "b")
    ta = _t("a/1", a, ["10.0.0.0/8"], ["0.0.0.0/0"])
    tb = _t("b/1", b, ["0.0.0.0/0"], ["10.0.0.0/8"])
    db_session.add_all([ta, tb])
    await link_peers(db_session)
    assert ta.b_device_id is None


async def test_same_device_is_never_its_own_peer(db_session) -> None:
    a = await _dev(db_session, "a")
    ta = _t("a/1", a, ["10.0.0.0/8"], ["192.168.14.0/24"])
    tb = _t("a/2", a, ["192.168.14.0/24"], ["10.0.0.0/8"])
    db_session.add_all([ta, tb])
    await link_peers(db_session)
    assert ta.b_device_id is None


async def test_network_spelling_is_normalised_and_order_ignored(db_session) -> None:
    a, b = await _dev(db_session, "a"), await _dev(db_session, "b")
    ta = _t("a/1", a, ["10.0.1.20/8"], ["192.168.14.0/24", "192.168.15.0/24"])   # DrayTek 本機網路寫的是主機位址
    tb = _t("b/1", b, ["192.168.15.0/24", "192.168.14.0/24"], ["10.0.0.0/8"])
    db_session.add_all([ta, tb])
    await link_peers(db_session)
    assert ta.b_device_id == b.id and tb.b_device_id == a.id


async def test_subnet_pairing_is_undone_when_networks_change(db_session) -> None:
    a, b = await _dev(db_session, "a"), await _dev(db_session, "b")
    ta = _t("a/1", a, ["10.0.0.0/8"], ["192.168.14.0/24"])
    tb = _t("b/1", b, ["192.168.14.0/24"], ["10.0.0.0/8"])
    db_session.add_all([ta, tb])
    await link_peers(db_session)
    assert ta.b_device_id == b.id
    tb.a_networks = ["192.168.99.0/24"]
    await link_peers(db_session)
    assert ta.b_device_id is None and ta.pairing_method is None


async def test_draytek_sync_stores_the_networks(db_session) -> None:
    from tests.test_draytek import _router

    from app.services import draytek as svc
    r = await _router(db_session)
    await svc.apply_vpn(db_session, r, [{
        "index": 2, "name": "to-branch", "enabled": True, "direction": "Dial-In", "online": True,
        "server_type": "IPsec", "peer": None, "remote_network": "192.168.14.0/24", "local_network": "10.0.0.0/8"}],
        complete=True)
    t = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"draytek:{r.id}"))).scalars().one()
    assert (t.a_networks, t.b_networks) == (["10.0.0.0/8"], ["192.168.14.0/24"])
