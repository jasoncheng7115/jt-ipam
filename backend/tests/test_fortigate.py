"""FortiGate 整合（Beta）。

無實機可驗 → 測試重點在**容錯解析**與「不破壞既有資料」：
欄位缺失／外層形狀不同／某端點掛掉，都不能拖垮整輪同步，也不能亂建 IP。
"""

from __future__ import annotations

import uuid

import pytest
from app.models.fortigate import FortiGateFirewall
from app.services import fortigate as fg
from sqlalchemy import func, select


# ─────────────── 純解析（不需 DB）───────────────
def test_unwrap_tolerates_dict_and_list() -> None:
    """FortiOS 一般回 {"results": [...]}；global=1 等情境可能是外層陣列 → 都要吃得下。"""
    assert fg._unwrap({"results": [{"a": 1}], "status": "success"}) == [{"a": 1}]
    assert fg._unwrap([{"results": [{"a": 1}]}, {"results": [{"b": 2}]}]) == [{"a": 1}, {"b": 2}]
    assert fg._rows({"name": "single"}) == [{"name": "single"}]   # 單筆物件
    assert fg._rows(None) == []


def test_names_flattens_fortios_name_objects() -> None:
    """srcaddr/dstintf 等是 [{"name": ...}] 結構。"""
    assert fg._names([{"name": "port1"}, {"name": "port2"}]) == "port1, port2"
    assert fg._names("lan") == "lan"
    assert fg._names([]) is None
    assert fg._names(None) is None


def test_port_and_mac_and_ip_parsers() -> None:
    assert fg._to_port("80-90") == 80          # 埠可能是範圍字串
    assert fg._to_port("443") == 443
    assert fg._to_port("any") is None
    assert fg._norm_mac("AA-BB-CC-11-22-33") == "aa:bb:cc:11:22:33"
    assert fg._norm_mac("nope") is None
    assert fg._valid_ip("10.0.0.5/24") == "10.0.0.5"
    assert fg._valid_ip("Web_Server_Alias") is None   # 別名不是 IP


# ─────────────── DB-backed ───────────────
async def _mk_fw(session, name="fgt-test", vdoms=None):  # type: ignore[no-untyped-def]
    fw = FortiGateFirewall(
        name=name, api_url="https://192.0.2.1",
        api_token_enc=b"x", api_token_nonce=b"x", vdoms=vdoms,
    )
    session.add(fw)
    await session.flush()
    return fw


def _patch_api(monkeypatch, mapping, fail: set[str] | None = None):
    """以 path 為鍵回假資料；fail 內的 path 直接丟 FortiGateError（模擬端點不存在／無權限）。"""
    async def fake(_fw, path, *, vdom=None, timeout=15.0):  # type: ignore[no-untyped-def]
        if fail and path in fail:
            raise fg.FortiGateError("simulated endpoint failure")
        val = mapping.get(path, [])
        return val(vdom) if callable(val) else val
    monkeypatch.setattr(fg, "_api_get", fake)


@pytest.mark.anyio
async def test_list_vdoms_prefers_config_then_discovery_then_unscoped(db_session, monkeypatch) -> None:
    fw = await _mk_fw(db_session, "fgt-vdom", vdoms=["v1", "v2"])
    _patch_api(monkeypatch, {})
    assert await fg.list_vdoms(fw) == ["v1", "v2"]          # 使用者指定優先

    fw2 = await _mk_fw(db_session, "fgt-auto")
    _patch_api(monkeypatch, {fg.EP_VDOMS: [{"name": "root"}, {"name": "guest"}]})
    assert await fg.list_vdoms(fw2) == ["root", "guest"]    # 自動探索

    # 問不到 VDOM 清單 → **不指定範圍**（不是猜 "root"）。
    # 猜一個名字塞進每一支請求，壞掉時會壞在全部端點上（issue #26，v0.6.4 改）。
    _patch_api(monkeypatch, {}, fail={fg.EP_VDOMS})
    assert await fg.list_vdoms(fw2) == [fg.NO_VDOM]


@pytest.mark.anyio
async def test_dhcp_and_arp_stamp_existing_only(db_session, admin_user, monkeypatch) -> None:
    """租約／ARP 只標記既有 IP，絕不新建（與 OPNsense/pfSense 一致）。"""
    from app.models.address import IPAddress
    from app.models.section import Section
    from app.models.subnet import Subnet

    sect = Section(name="fg-sec")
    db_session.add(sect)
    await db_session.flush()
    sub = Subnet(section_id=sect.id, cidr="10.7.0.0/24")
    db_session.add(sub)
    await db_session.flush()
    ipa = IPAddress(subnet_id=sub.id, ip="10.7.0.10")
    db_session.add(ipa)
    await db_session.flush()

    fw = await _mk_fw(db_session, "fgt-dhcp", vdoms=["root"])
    _patch_api(monkeypatch, {
        fg.EP_DHCP_LEASES: [
            {"ip": "10.7.0.10", "mac": "aa:bb:cc:00:11:22", "hostname": "pc-fg",
             "reserved": False, "status": "leased"},
            {"ip": "10.7.0.99", "mac": "aa:bb:cc:00:11:33"},   # IPAM 沒有 → 不建
        ],
        fg.EP_ARP: [{"ip": "10.7.0.10", "mac": "aa:bb:cc:00:11:22", "interface": "port1"}],
    })
    before = await db_session.scalar(select(func.count()).select_from(IPAddress))
    assert await fg.sync_dhcp_leases(db_session, fw, ["root"]) == 1
    assert await fg.sync_arp(db_session, fw, ["root"]) == 1
    after = await db_session.scalar(select(func.count()).select_from(IPAddress))

    assert after == before                     # 沒有新建 IP
    await db_session.refresh(ipa)
    assert ipa.in_dhcp_lease is True
    assert ipa.hostname == "pc-fg"
    assert str(ipa.mac).lower() == "aa:bb:cc:00:11:22"


@pytest.mark.anyio
async def test_dhcp_ranges_written_with_own_source(db_session, admin_user, monkeypatch) -> None:
    """發放範圍寫進共用表，source_type='fortigate'（ip-range 是巢狀清單）。"""
    from app.models.dhcp import DHCPPoolRange
    fw = await _mk_fw(db_session, "fgt-range", vdoms=["root"])
    _patch_api(monkeypatch, {fg.EP_DHCP_SERVERS: [
        {"interface": "internal", "status": "enable",
         "ip-range": [{"start-ip": "10.7.0.100", "end-ip": "10.7.0.200"},
                      {"start-ip": "10.7.0.210", "end-ip": "10.7.0.220"}]},
        {"interface": "dmz", "status": "disable",      # 停用 → 略過
         "ip-range": [{"start-ip": "10.8.0.10", "end-ip": "10.8.0.20"}]},
    ]})
    assert await fg.sync_dhcp_ranges(db_session, fw, ["root"]) == 2
    rows = (await db_session.execute(select(DHCPPoolRange).where(
        DHCPPoolRange.source_type == "fortigate", DHCPPoolRange.source_id == fw.id,
    ))).scalars().all()
    assert sorted((r.start_ip, r.end_ip) for r in rows) == [
        ("10.7.0.100", "10.7.0.200"), ("10.7.0.210", "10.7.0.220")]


@pytest.mark.anyio
async def test_nat_vip_and_ippool(db_session, admin_user, monkeypatch) -> None:
    """VIP 的 mappedip 是 [{"range": ...}]；external_id 帶 VDOM 首碼且不與其他來源衝突。"""
    from app.models.nat import NATTranslation
    fw = await _mk_fw(db_session, "fgt-nat", vdoms=["root"])
    _patch_api(monkeypatch, {
        fg.EP_VIP: [{"name": "web-vip", "extip": "203.0.113.10", "extport": "443",
                     "mappedip": [{"range": "10.7.0.10"}], "mappedport": "8443",
                     "portforward": "enable", "protocol": "tcp", "comment": "web"}],
        fg.EP_IPPOOL: [{"name": "snat-pool", "startip": "203.0.113.20",
                        "endip": "203.0.113.29"}],
    })
    assert await fg.sync_nat(db_session, fw, ["root"]) == 2
    rows = (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"fortigate:{fw.id}"))).scalars().all()
    by_name = {r.name: r for r in rows}
    assert by_name["web-vip"].type == "port_forward"
    assert by_name["web-vip"].dst_port == 8443
    assert by_name["web-vip"].external_id == "root:web-vip"
    assert by_name["snat-pool"].type == "many_to_one"
    assert "203.0.113.20-203.0.113.29" in (by_name["snat-pool"].description or "")


async def test_nat_vip_status_disable_is_marked(db_session, admin_user, monkeypatch) -> None:
    """VIP 停用（status: disable）要標成停用（使用者 2026-10-11）；沒有 status 欄位的版本當作啟用。"""
    from app.models.nat import NATTranslation
    fw = await _mk_fw(db_session, "fgt-nat-off", vdoms=["root"])
    _patch_api(monkeypatch, {
        fg.EP_VIP: [{"name": "off-vip", "extip": "203.0.113.11", "mappedip": [{"range": "192.0.2.11"}],
                     "status": "disable"},
                    {"name": "on-vip", "extip": "203.0.113.12", "mappedip": [{"range": "192.0.2.12"}]}],
        fg.EP_IPPOOL: [],
    })
    await fg.sync_nat(db_session, fw, ["root"])
    rows = (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"fortigate:{fw.id}"))).scalars().all()
    assert {r.name: r.disabled for r in rows} == {"off-vip": True, "on-vip": False}


@pytest.mark.anyio
async def test_vpn_status_from_nested_proxyid(db_session, admin_user, monkeypatch) -> None:
    """IPsec 狀態在巢狀 proxyid[].status；SSL-VPN 配發 IP 在 subsessions[].aip。"""
    from app.models.address import IPAddress
    from app.models.physical import VPNTunnel
    from app.models.section import Section
    from app.models.subnet import Subnet

    sect = Section(name="fg-vpn-sec")
    db_session.add(sect)
    await db_session.flush()
    sub = Subnet(section_id=sect.id, cidr="10.212.134.0/24")
    db_session.add(sub)
    await db_session.flush()
    db_session.add(IPAddress(subnet_id=sub.id, ip="10.212.134.5"))
    await db_session.flush()

    fw = await _mk_fw(db_session, "fgt-vpn", vdoms=["root"])
    _patch_api(monkeypatch, {
        fg.EP_VPN_IPSEC: [
            {"name": "to-branch", "rgwy": "198.51.100.7", "type": "automatic",
             "proxyid": [{"p2name": "to-branch-sub", "status": "up"}]},
            {"name": "to-dr", "rgwy": "198.51.100.8",
             "proxyid": [{"p2name": "x", "status": "down"}]},
        ],
        fg.EP_VPN_SSL: [
            {"user_name": "u1", "remote_host": "203.0.113.55",
             "subsessions": [{"aip": "10.212.134.5"}]},
        ],
    })
    out = await fg.sync_vpn(db_session, fw, ["root"])
    assert out["tunnels"] == 2
    assert out["ssl_sessions"] == 1

    tuns = {t.name: t for t in (await db_session.execute(
        select(VPNTunnel).where(VPNTunnel.name.like("fgt-vpn/ipsec/%")))).scalars().all()}
    assert tuns["fgt-vpn/ipsec/root/to-branch"].status == "active"
    assert tuns["fgt-vpn/ipsec/root/to-dr"].status == "offline"
    assert tuns["fgt-vpn/ipsec/root/to-branch"].b_endpoint == "198.51.100.7"


@pytest.mark.anyio
async def test_policies_and_addresses_mirror(db_session, admin_user, monkeypatch) -> None:
    from app.models.fortigate import FortiGateAddressObject, FortiGatePolicy
    fw = await _mk_fw(db_session, "fgt-obj", vdoms=["root"])
    _patch_api(monkeypatch, {
        fg.EP_POLICY: [{"policyid": 1, "name": "allow-out", "status": "enable",
                        "action": "accept", "srcintf": [{"name": "internal"}],
                        "dstintf": [{"name": "wan1"}], "srcaddr": [{"name": "all"}],
                        "dstaddr": [{"name": "all"}], "service": [{"name": "ALL"}],
                        "nat": "enable", "comments": "c"}],
        fg.EP_ADDRESS: [
            {"name": "srv1", "type": "ipmask", "subnet": "10.7.0.10 255.255.255.255"},
            {"name": "rng1", "type": "iprange", "start-ip": "10.7.0.20", "end-ip": "10.7.0.30"},
        ],
        fg.EP_ADDRGRP: [{"name": "grp1", "member": [{"name": "srv1"}, {"name": "rng1"}]}],
    })
    assert await fg.sync_policies(db_session, fw, ["root"]) == 1
    assert await fg.sync_addresses(db_session, fw, ["root"]) == 3

    pol = (await db_session.execute(select(FortiGatePolicy).where(
        FortiGatePolicy.firewall_id == fw.id))).scalars().one()
    assert (pol.policyid, pol.srcintf, pol.nat) == ("1", "internal", True)

    objs = {o.name: o for o in (await db_session.execute(select(FortiGateAddressObject).where(
        FortiGateAddressObject.firewall_id == fw.id))).scalars().all()}
    assert objs["srv1"].value == "10.7.0.10/255.255.255.255"
    assert objs["rng1"].value == "10.7.0.20-10.7.0.30"
    assert objs["grp1"].kind == "group"
    assert objs["grp1"].members == ["srv1", "rng1"]


@pytest.mark.anyio
async def test_failing_endpoint_does_not_break_other_syncs(db_session, admin_user, monkeypatch) -> None:
    """某端點掛掉（版本差異／無權限）→ 該項回 0，其他項照常（容錯的核心保證）。"""
    fw = await _mk_fw(db_session, "fgt-partial", vdoms=["root"])
    fw.sync_dhcp_ranges = True
    fw.sync_policies = True
    fw.sync_arp = False
    from app.models.dhcp import DHCPPoolRange
    db_session.add(DHCPPoolRange(
        source_type="fortigate", source_id=fw.id, source_name=fw.name,
        subnet_cidr="internal", start_ip="10.7.0.1", end_ip="10.7.0.9", family=4, source="fortigate"))
    await db_session.flush()
    _patch_api(monkeypatch, {
        fg.EP_POLICY: [{"policyid": 7, "name": "p7"}],
    }, fail={fg.EP_DHCP_SERVERS})     # DHCP server 端點不可用
    out = await fg.sync_instance(db_session, fw)
    assert out["policies"] == 1       # 其他項不受影響
    # 以前：掛掉的項目回 0 —— 其實是把既有範圍整批清掉，而且 last_error 是空的（藏起失敗）。
    # 現在：保留既有資料、講出來（2026-09-26 稽核）
    assert "dhcp_ranges" in out["errors"]
    kept = (await db_session.execute(select(DHCPPoolRange).where(
        DHCPPoolRange.source_id == fw.id))).scalars().all()
    assert len(kept) == 1, "讀取失敗不可以清掉既有的發放範圍"
    assert fw.last_error and "dhcp_ranges" in fw.last_error


@pytest.mark.anyio
async def test_delete_firewall_cleans_shared_tables(db_session, admin_user, monkeypatch) -> None:
    """刪 FortiGate 要清掉共用表裡自己的列，且不動其他來源（無外鍵 cascade 可依靠）。"""
    from app.models.dhcp import DHCPPoolRange
    from app.models.nat import NATTranslation
    fw = await _mk_fw(db_session, "fgt-del", vdoms=["root"])
    db_session.add(DHCPPoolRange(
        source_type="fortigate", source_id=fw.id, source_name=fw.name,
        subnet_cidr="internal", start_ip="10.7.0.1", end_ip="10.7.0.9", family=4,
        source="fortigate"))
    db_session.add(DHCPPoolRange(
        source_type="opnsense", source_id=uuid.uuid4(), source_name="other",
        subnet_cidr="10.9.0.0/24", start_ip="10.9.0.1", end_ip="10.9.0.9", family=4,
        source="kea"))
    db_session.add(NATTranslation(
        name="fg-nat", type="port_forward", source_origin=f"fortigate:{fw.id}",
        external_id="root:x"))
    await db_session.commit()

    # 呼叫端點真正用的那個清理函式，不要在測試裡重寫一份同樣的 DELETE ——
    # 否則端點漏清共用表，這個測試照樣會綠。
    from app.api.v1.endpoints.fortigate import cleanup_shared_rows

    await cleanup_shared_rows(db_session, fw.id)
    await db_session.flush()

    assert await db_session.scalar(select(func.count()).select_from(DHCPPoolRange).where(
        DHCPPoolRange.source_type == "fortigate")) == 0
    assert await db_session.scalar(select(func.count()).select_from(DHCPPoolRange).where(
        DHCPPoolRange.source_type == "opnsense")) == 1      # 其他來源不受影響
    assert await db_session.scalar(select(func.count()).select_from(NATTranslation).where(
        NATTranslation.source_origin == f"fortigate:{fw.id}")) == 0


@pytest.mark.anyio
async def test_diagnose_probes_run_concurrently(monkeypatch) -> None:
    """診斷的 10 支探測必須並行。

    循序跑的話，對「不可達主機」（IP 填錯／防火牆丟包 —— 客戶第一次設定最常遇到的
    情況）會累加成 10 × 逾時 ≈ 100 秒，前端診斷視窗看起來像凍住。
    """
    import asyncio
    import time
    import types

    async def slow_get(fw, path, *, vdom=None, timeout=15.0):
        await asyncio.sleep(0.3)                     # 模擬等到逾時
        raise fg.FortiGateError("transport: ConnectTimeout")

    monkeypatch.setattr(fg, "_api_get", slow_get)
    fw = types.SimpleNamespace(
        id=uuid.uuid4(), api_url="https://192.0.2.241", vdoms=["root"],
        verify_tls=False, scope_subnet_ids=None, name="bh",
    )
    started = time.monotonic()
    out = await fg.diagnose(fw)
    elapsed = time.monotonic() - started

    n = len(out["checks"])
    assert n == 12, f"探測數變成 {n}，測試需同步更新"
    # 並行 → 約等於單支耗時；循序會是 n 倍。留寬裕倍數避免 CI 抖動誤判。
    assert elapsed < 0.3 * 4, f"耗時 {elapsed:.2f}s 接近循序（{0.3 * n:.2f}s）→ 並行沒生效"
    # 並行不能犧牲診斷資訊：每支都要各自回報錯誤
    assert all(not c["ok"] and c.get("error") for c in out["checks"])


@pytest.mark.anyio
async def test_vpn_reports_endpoint_unavailable(db_session, admin_user, monkeypatch) -> None:
    """端點讀不到時要明講，不能偽裝成「0 個連線」。

    客戶實測回報 `ssl_sessions: 0` —— 但那有兩種完全不同的意思：「當下沒人連線」
    與「端點失敗被吞掉」。無實機開發時，這正是判斷解析對不對最需要分辨的地方。
    """
    fw = await _mk_fw(db_session, "fgt-vpn-flags", vdoms=["root"])

    # SSL 端點掛掉、IPsec 正常 → 只有 ssl_unavailable
    _patch_api(monkeypatch, {fg.EP_VPN_IPSEC: []}, fail={fg.EP_VPN_SSL})
    out = await fg.sync_vpn(db_session, fw, ["root"])
    assert out["ssl_sessions"] == 0
    assert out.get("ssl_unavailable") is True
    assert "ipsec_unavailable" not in out

    # 兩個都正常且真的沒人連線 → 0 但不得有旗標（才能與「失敗」區分）
    _patch_api(monkeypatch, {fg.EP_VPN_IPSEC: [], fg.EP_VPN_SSL: []})
    out = await fg.sync_vpn(db_session, fw, ["root"])
    assert out["ssl_sessions"] == 0
    assert "ssl_unavailable" not in out
    assert "ipsec_unavailable" not in out

    # 兩個都掛 → 兩個旗標都要有
    _patch_api(monkeypatch, {}, fail={fg.EP_VPN_IPSEC, fg.EP_VPN_SSL})
    out = await fg.sync_vpn(db_session, fw, ["root"])
    assert out.get("ssl_unavailable") is True
    assert out.get("ipsec_unavailable") is True


@pytest.mark.anyio
async def test_one_dead_endpoint_does_not_abort_whole_sync(db_session, monkeypatch) -> None:
    """實機常見「10 支端點有 9 支可讀」：單一區段失敗不可讓整台同步中止。

    使用者實機回報 dhcp_leases 回 200 但不是 JSON（該韌體沒有這支端點）。原本
    sync_instance 沒隔離 → ARP／政策／位址物件全部不同步，畫面只顯示一行錯誤。
    """
    from app.services import fortigate as fg

    fw = FortiGateFirewall(
        name=f"fg-{uuid.uuid4().hex[:6]}", api_url="https://192.0.2.20",
        api_token_enc=b"x", api_token_nonce=b"y",
        sync_dhcp=True, sync_arp=True, sync_policies=False, sync_nat=False,
        sync_addresses=False, sync_vpn=False, sync_dhcp_ranges=False, sync_sdwan=False,
    )
    db_session.add(fw)
    await db_session.flush()

    async def _vdoms(_fw):
        return ["root"], True     # (VDOM 清單, 是否權威)

    async def _dead(*_a, **_k):
        raise fg.FortiGateError("回應不是 JSON（/api/v2/monitor/system/dhcp）")

    async def _arp_ok(*_a, **_k):
        return 7

    async def _iface(*_a, **_k):
        return 0

    monkeypatch.setattr(fg, "list_vdoms_ex", _vdoms)
    monkeypatch.setattr(fg, "sync_dhcp_leases", _dead)
    monkeypatch.setattr(fg, "sync_arp", _arp_ok)
    monkeypatch.setattr(fg, "sync_interface_ips", _iface)     # 介面位址（2026-10-14）：這支測試不管它

    counts = await fg.sync_instance(db_session, fw)
    assert counts["arp"] == 7, "DHCP 失敗把 ARP 一起帶走了"
    assert "dhcp" in counts["errors"]
    assert fw.last_error is not None, "部分失敗要留痕，不能假裝全部成功"
    assert "dhcp" in fw.last_error
    assert fw.last_sync_at is not None


def test_concatenated_json_documents_are_parsed() -> None:
    """FortiOS 實機把多份 JSON 直接串在一起回 —— 標準解析器會丟 Extra data。

    客戶站台實際症狀：`monitor/system/dhcp` 的 content-type 是 application/json、
    內容開頭也是合法的 `{"http_method":"GET","results":[...]}`，卻被判成「不是 JSON」，
    整段 DHCP 同步失效。根因是回應由多份文件相接（每 VDOM 一份），不是內容有問題。
    """
    import json as _json

    from app.services.fortigate import _loads_tolerant, _unwrap

    doc1 = {"http_method": "GET", "results": [
        {"ip": "198.51.100.84", "reserved": False,
         "mac": "00:00:5e:00:53:bb", "hostname": "phone-a"}], "vdom": "root"}
    doc2 = {"http_method": "GET", "results": [
        {"ip": "203.0.113.10", "reserved": True,
         "mac": "00:00:5e:00:53:cc", "hostname": "printer-b"}], "vdom": "vd2"}
    raw = _json.dumps(doc1) + _json.dumps(doc2)

    with pytest.raises(ValueError, match="Extra data"):
        _json.loads(raw)          # 這正是舊行為失敗的地方

    rows = _unwrap(_loads_tolerant(raw))
    assert [r["ip"] for r in rows] == ["198.51.100.84", "203.0.113.10"]
    assert [r["hostname"] for r in rows] == ["phone-a", "printer-b"]


def test_single_document_still_unwraps() -> None:
    """單一文件（絕大多數情況）行為不變。"""
    import json as _json

    from app.services.fortigate import _loads_tolerant, _unwrap

    raw = _json.dumps({"http_method": "GET", "results": [{"ip": "198.51.100.5"}]})
    assert _unwrap(_loads_tolerant(raw)) == [{"ip": "198.51.100.5"}]


def test_real_html_body_still_raises() -> None:
    """回網頁時仍要拋 ValueError（讓上層產生帶證據的錯誤訊息）。"""
    from app.services.fortigate import _loads_tolerant

    with pytest.raises(ValueError, match="Expecting value"):
        _loads_tolerant("<!DOCTYPE html><html><body>login</body></html>")


@pytest.mark.anyio
async def test_one_failing_vdom_does_not_wipe_policies_or_raise_a_false_alert(db_session, admin_user, monkeypatch) -> None:
    """兩個 VDOM、其中一個讀不到政策：以前照樣整份取代 → 那個 VDOM 的政策全被刪，
    規則異動偵測還發出「移除」告警。現在整個區段不動。"""
    from app.models.fortigate import FortiGatePolicy
    fw = await _mk_fw(db_session, "fgt-2vdom", vdoms=["a", "b"])
    both = {"a": [{"policyid": 1, "name": "pa"}], "b": [{"policyid": 2, "name": "pb"}]}
    _patch_api(monkeypatch, {fg.EP_POLICY: lambda vdom: both[vdom]})
    assert await fg.sync_policies(db_session, fw, ["a", "b"]) == 2

    async def half(_fw, path, *, vdom=None, timeout=15.0):  # type: ignore[no-untyped-def]
        if path == fg.EP_POLICY and vdom == "b":
            raise fg.FortiGateError("HTTP 403")
        return both[vdom] if path == fg.EP_POLICY else []
    monkeypatch.setattr(fg, "_api_get", half)
    with pytest.raises(fg.FortiGateError):
        await fg.sync_policies(db_session, fw, ["a", "b"])
    left = (await db_session.execute(select(FortiGatePolicy.name).where(
        FortiGatePolicy.firewall_id == fw.id))).scalars().all()
    assert sorted(left) == ["pa", "pb"]


@pytest.mark.anyio
async def test_an_unreadable_vdom_list_removes_nothing(db_session, admin_user, monkeypatch) -> None:
    """VDOM 清單讀不到 → 只看得到管理 VDOM：整份取代的區段這一輪不動，並講出來。"""
    from app.models.fortigate import FortiGatePolicy
    fw = await _mk_fw(db_session, "fgt-novdoms")
    fw.sync_policies = True
    fw.sync_dhcp = False
    fw.sync_arp = False
    db_session.add(FortiGatePolicy(firewall_id=fw.id, vdom="guest", policyid="9", name="guest-rule"))
    await db_session.flush()

    async def _vdoms(_fw):
        return [fg.NO_VDOM], False
    monkeypatch.setattr(fg, "list_vdoms_ex", _vdoms)
    _patch_api(monkeypatch, {fg.EP_POLICY: []})
    out = await fg.sync_instance(db_session, fw)
    assert "vdoms" in out["errors"]
    left = (await db_session.execute(select(FortiGatePolicy.name).where(
        FortiGatePolicy.firewall_id == fw.id))).scalars().all()
    assert left == ["guest-rule"]


async def test_nat_links_the_external_address(db_session, admin_user, monkeypatch) -> None:
    """issue #52：VIP 的對外 IP（extip）要連到 IPAM 記錄（src_ip_id），單一位址的 IP pool 也是。

    以前 extip 從頭到尾沒讀，src_ip_id 一律空的：從公網 IP 的頁面查不到「這個位址對外開了哪些服務」。
    對外 IP 通常不在整合的關聯子網路（只勾內網段）→ 範圍內找不到時，全站唯一完全相符也算；
    0.0.0.0、範圍、對不到或不唯一的都不連。
    """
    from app.models.address import IPAddress
    from app.models.nat import NATTranslation
    from app.models.section import Section
    from app.models.subnet import Subnet

    sec = Section(name=f"fg52-{uuid.uuid4().hex[:6]}")
    db_session.add(sec)
    await db_session.flush()
    pub = Subnet(section_id=sec.id, cidr="203.0.113.0/24")
    lan = Subnet(section_id=sec.id, cidr="198.51.100.0/24")
    db_session.add_all([pub, lan])
    await db_session.flush()
    ext = IPAddress(subnet_id=pub.id, ip="203.0.113.10")
    pool_ip = IPAddress(subnet_id=pub.id, ip="203.0.113.20")
    inner = IPAddress(subnet_id=lan.id, ip="198.51.100.20")
    db_session.add_all([ext, pool_ip, inner])
    await db_session.flush()
    fw = await _mk_fw(db_session, "fgt-extip", vdoms=["root"])
    fw.scope_subnet_ids = [str(lan.id)]          # 只勾內網段
    await db_session.flush()
    _patch_api(monkeypatch, {
        fg.EP_VIP: [
            {"name": "https", "extip": "203.0.113.10", "extport": "443", "mappedip": [{"range": "198.51.100.20"}],
             "mappedport": "443", "portforward": "enable", "protocol": "tcp"},
            {"name": "ssh", "extip": "203.0.113.10", "extport": "2222", "mappedip": [{"range": "198.51.100.20"}],
             "mappedport": "22", "portforward": "enable", "protocol": "tcp"},
            {"name": "any-ext", "extip": "0.0.0.0", "mappedip": [{"range": "198.51.100.20"}]},
            {"name": "ext-range", "extip": "203.0.113.10-203.0.113.12", "mappedip": [{"range": "198.51.100.20"}]},
            {"name": "unknown-ext", "extip": "203.0.113.99", "mappedip": [{"range": "198.51.100.20"}]},
        ],
        fg.EP_IPPOOL: [{"name": "one", "startip": "203.0.113.20", "endip": "203.0.113.20"},
                       {"name": "many", "startip": "203.0.113.20", "endip": "203.0.113.29"}],
    })
    await fg.sync_nat(db_session, fw, ["root"])
    rows = {r.name: r for r in (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"fortigate:{fw.id}"))).scalars().all()}
    assert rows["https"].src_ip_id == ext.id
    assert rows["https"].dst_ip_id == inner.id
    assert rows["ssh"].src_ip_id == ext.id, "同一個公網 IP 掛多條 VIP"
    assert rows["any-ext"].src_ip_id is None
    assert rows["ext-range"].src_ip_id is None
    assert rows["unknown-ext"].src_ip_id is None
    assert rows["one"].src_ip_id == pool_ip.id
    assert rows["many"].src_ip_id is None
    assert "203.0.113.20-203.0.113.29" in (rows["many"].description or "")


async def test_nat_external_address_must_be_unique(db_session, admin_user, monkeypatch) -> None:
    """範圍外放寬時仍然「唯一才連」：同一個位址在兩個子網路都有（重疊網段）就不猜。"""
    from app.models.address import IPAddress
    from app.models.nat import NATTranslation
    from app.models.section import Section
    from app.models.subnet import Subnet

    secs = [Section(name=f"fg52b-{i}-{uuid.uuid4().hex[:6]}") for i in range(2)]
    db_session.add_all(secs)
    await db_session.flush()
    subs = [Subnet(section_id=s.id, cidr="203.0.113.0/24") for s in secs]
    db_session.add_all(subs)
    await db_session.flush()
    db_session.add_all([IPAddress(subnet_id=s.id, ip="203.0.113.10") for s in subs])
    await db_session.flush()
    fw = await _mk_fw(db_session, "fgt-extip-dup", vdoms=["root"])
    _patch_api(monkeypatch, {
        fg.EP_VIP: [{"name": "dup", "extip": "203.0.113.10", "mappedip": [{"range": "198.51.100.21"}]}],
        fg.EP_IPPOOL: [],
    })
    await fg.sync_nat(db_session, fw, ["root"])
    row = (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"fortigate:{fw.id}"))).scalars().one()
    assert row.src_ip_id is None
