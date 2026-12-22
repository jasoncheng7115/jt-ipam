"""topology builder 測試：VPN 對接去重 + 遠端站點 fallback。

對應 app/services/topology.py 的 VPN 區塊：
- 對接的兩端各有一條 tunnel（A→B、B→A），同一對 device 只該畫一條邊。
- 對端是外部 endpoint（b_device 為 null）時，要產生一個 vpn_site 節點 + 一條邊。
"""

from __future__ import annotations

from app.models.device import Device
from app.models.physical import VPNTunnel
from app.services.topology import build_topology


async def _device(session, name: str) -> Device:
    d = Device(name=name, type="firewall")
    session.add(d)
    await session.flush()
    return d


async def test_vpn_confirmed_pair_dedups_to_one_edge(db_session):
    a = await _device(db_session, "fw-a")
    b = await _device(db_session, "fw-b")
    # 對接：兩端各一條 tunnel，互指對方 device
    db_session.add(VPNTunnel(name="fw-a/wg/x", type="wireguard", status="active",
                             a_device_id=a.id, b_device_id=b.id))
    db_session.add(VPNTunnel(name="fw-b/wg/y", type="wireguard", status="active",
                             a_device_id=b.id, b_device_id=a.id))
    await db_session.flush()

    g = await build_topology(db_session, include_wireless=False, include_l3=False)
    vpn_edges = [e for e in g["edges"] if e["data"]["kind"] == "vpn"]
    assert len(vpn_edges) == 1, "對接兩端應去重成一條邊"
    src, tgt = vpn_edges[0]["data"]["source"], vpn_edges[0]["data"]["target"]
    assert {src, tgt} == {str(a.id), str(b.id)}


async def test_paired_vpn_draws_edge_even_when_peer_filtered_out(db_session):
    """子網路過濾下，對端防火牆不在該網段時，對接的 VPN 仍要連成 device↔device 線。"""
    from app.models.address import IPAddress
    from app.models.section import Section
    from app.models.subnet import Subnet

    a = await _device(db_session, "fw-a")   # 在過濾的網段內
    b = await _device(db_session, "fw-b")   # 不在過濾的網段內
    sec = Section(name="topo-sec"); db_session.add(sec); await db_session.flush()
    sub = Subnet(section_id=sec.id, cidr="10.55.0.0/24"); db_session.add(sub); await db_session.flush()
    # 只有 fw-a 在此網段有 IP（fw-b 沒有 → 預設會被過濾掉）
    db_session.add(IPAddress(subnet_id=sub.id, ip="10.55.0.1", device_id=a.id))
    db_session.add(VPNTunnel(name="fw-a/wg/x", type="wireguard", status="active",
                             a_device_id=a.id, b_device_id=b.id))
    db_session.add(VPNTunnel(name="fw-b/wg/y", type="wireguard", status="active",
                             a_device_id=b.id, b_device_id=a.id))
    await db_session.flush()

    g = await build_topology(db_session, subnet_ids=[sub.id], include_wireless=False, include_l3=False)
    vpn_edges = [e for e in g["edges"] if e["data"]["kind"] == "vpn"]
    site_nodes = [n for n in g["nodes"] if n["data"].get("type") == "vpn_site"]
    assert len(vpn_edges) == 1, "對接 VPN 應連成一條 device↔device 線"
    assert {vpn_edges[0]["data"]["source"], vpn_edges[0]["data"]["target"]} == {str(a.id), str(b.id)}
    assert site_nodes == [], "對接成功時不應退回遠端站點節點"


async def test_vpn_external_site_makes_site_node(db_session):
    a = await _device(db_session, "fw-a")
    db_session.add(VPNTunnel(name="fw-a/wg/ext", type="wireguard", status="active",
                             a_device_id=a.id, b_device_id=None, b_endpoint="203.0.113.9"))
    await db_session.flush()

    g = await build_topology(db_session, include_wireless=False, include_l3=False)
    site_nodes = [n for n in g["nodes"] if n["data"].get("type") == "vpn_site"]
    vpn_edges = [e for e in g["edges"] if e["data"]["kind"] == "vpn"]
    assert len(site_nodes) == 1
    assert site_nodes[0]["data"]["label"] == "203.0.113.9"
    assert len(vpn_edges) == 1
    assert vpn_edges[0]["data"]["target"] == site_nodes[0]["data"]["id"]


async def test_vpn_site_label_prefers_the_remote_name(db_session):
    """客戶 12-16：兩台 Vigor 的撥入設定檔沒有對端位址，站點名稱只剩設定檔編號 1～4，兩台撞名成「同名 1/2」。
    站點名稱依序用遠端名稱（設定檔名稱）、對端位址、整個通道名稱（含路由器名稱，不會撞）。"""
    a = await _device(db_session, "2952 hq")
    b = await _device(db_session, "2962 hq")
    db_session.add(VPNTunnel(name="2952 hq/l2l/1", type="ipsec_ikev1", status="active", a_device_id=a.id,
                             remote_name="branch-kh", b_endpoint="203.0.113.9"))
    db_session.add(VPNTunnel(name="2952 hq/l2l/3", type="other", status="active", a_device_id=a.id))
    db_session.add(VPNTunnel(name="2962 hq/l2l/3", type="other", status="active", a_device_id=b.id))
    await db_session.flush()

    g = await build_topology(db_session, include_wireless=False, include_l3=False)
    labels = sorted(n["data"]["label"] for n in g["nodes"] if n["data"].get("type") == "vpn_site")
    assert labels == ["2952 hq/l2l/3", "2962 hq/l2l/3", "branch-kh"]
    site = next(n["data"] for n in g["nodes"] if n["data"].get("label") == "branch-kh")
    assert site["endpoint"] == "203.0.113.9"          # 位址仍在節點資料裡（提示框）


async def test_vpn_pair_with_several_tunnels_merges_into_one_edge(db_session):
    """客戶 12-21：分店到總部有兩條通道（主線離線、備援在線），圖上只畫一條線，狀態取的是先讀到的那條，
    主線離線就整條看成離線。同一對路由器仍畫一條線，但狀態只要有一條在線就是在線，線上帶通道數，
    點開列出每一條；兩端位址缺的由另一端的設定補上。"""
    hq = await _device(db_session, "hq")
    br = await _device(db_session, "branch")
    db_session.add(VPNTunnel(name="branch/l2l/1", type="ipsec_ikev1", status="offline",
                             a_device_id=br.id, b_device_id=hq.id, a_endpoint="198.51.100.7",
                             remote_name="to-hq"))
    db_session.add(VPNTunnel(name="branch/l2l/2", type="ipsec_ikev1", status="active",
                             a_device_id=br.id, b_device_id=hq.id, a_endpoint="198.51.100.7",
                             remote_name="to-hq-backup"))
    db_session.add(VPNTunnel(name="hq/l2l/6", type="other", status="active",
                             a_device_id=hq.id, b_device_id=br.id, a_endpoint="203.0.113.1",
                             b_endpoint="198.51.100.7", remote_name="to-branch"))
    await db_session.flush()

    g = await build_topology(db_session, include_wireless=False, include_l3=False)
    vpn_edges = [e["data"] for e in g["edges"] if e["data"]["kind"] == "vpn"]
    assert len(vpn_edges) == 1
    e = vpn_edges[0]
    assert e["status"] == "active", "有一條在線，整條線就是在線"
    assert e["tunnel_count"] == 2, "分店那端兩條、總部那端一條：實際是兩條通道"
    assert sorted(x["name"] for x in e["tunnels"]) == ["branch/l2l/1", "branch/l2l/2", "hq/l2l/6"]
    assert {x["name"]: x["status"] for x in e["tunnels"]}["branch/l2l/1"] == "offline"
    assert {x["name"]: x["remote_name"] for x in e["tunnels"]}["hq/l2l/6"] == "to-branch"
    ends = {e["source"]: e["a_endpoint"], e["target"]: e["b_endpoint"]}
    assert ends == {str(br.id): "198.51.100.7", str(hq.id): "203.0.113.1"}, "缺的位址由另一端補上"


async def test_vpn_pair_all_offline_stays_offline(db_session):
    a = await _device(db_session, "fw-a")
    b = await _device(db_session, "fw-b")
    db_session.add(VPNTunnel(name="fw-a/l2l/1", type="ipsec_ikev2", status="offline",
                             a_device_id=a.id, b_device_id=b.id))
    db_session.add(VPNTunnel(name="fw-b/l2l/1", type="ipsec_ikev2", status="offline",
                             a_device_id=b.id, b_device_id=a.id))
    await db_session.flush()

    g = await build_topology(db_session, include_wireless=False, include_l3=False)
    e = next(e["data"] for e in g["edges"] if e["data"]["kind"] == "vpn")
    assert e["status"] == "offline"
    assert e["tunnel_count"] == 1
