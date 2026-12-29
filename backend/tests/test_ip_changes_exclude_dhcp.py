"""IP 異動記錄要能排除 DHCP 的記錄（使用者 2026-12-29）。

DHCP 用戶端來來去去，上下線與改名會把真正要看的異動淹掉。排除的是：DHCP 範圍內的位址（整合同步的
集區與手動範圍）、有租約或固定分配的位址、DHCP 伺服器回報的記錄。範圍要認子網路：重疊網段時，
另一個單位的集區不可以讓這邊的記錄消失。

同一頁的來源篩選以前只認 7 種，其他來源（畫面上選得到）會靜靜回傳全部。
"""
from __future__ import annotations

import uuid
from typing import Any

import pytest
from app.models.address import IPAddress
from app.models.dhcp import DHCPPoolRange
from app.models.ip_change_log import IPChangeLog
from app.models.ip_range import IPRange
from app.models.section import Section
from app.models.subnet import Subnet

pytestmark = pytest.mark.anyio
URL = "/api/v1/ip-changes"


@pytest.fixture
async def data(db_session: Any) -> dict[str, Any]:
    secs = [Section(name=f"s-{uuid.uuid4().hex[:6]}") for _ in range(2)]
    db_session.add_all(secs)
    await db_session.flush()
    main = Subnet(section_id=secs[0].id, cidr="198.51.100.0/24")
    # 兩個單位用同一段位址，只有第一個有手動 DHCP 範圍
    twin_a = Subnet(section_id=secs[0].id, cidr="203.0.113.0/24")
    twin_b = Subnet(section_id=secs[1].id, cidr="203.0.113.0/24")
    db_session.add_all([main, twin_a, twin_b])
    await db_session.flush()
    db_session.add_all([
        DHCPPoolRange(source_type="opnsense", source_id=uuid.uuid4(), source_name="fw", source="kea",
                      subnet_cidr="198.51.100.0/24", start_ip="198.51.100.100", end_ip="198.51.100.120"),
        # 同步回來的是文字欄位：壞掉的一筆不可以讓整頁失敗
        DHCPPoolRange(source_type="opnsense", source_id=uuid.uuid4(), source_name="bad", source="kea",
                      subnet_cidr=None, start_ip="not-an-ip", end_ip="198.51.100.250"),
        IPRange(subnet_id=twin_a.id, start_ip="203.0.113.10", end_ip="203.0.113.20", purpose="dhcp"),
        IPRange(subnet_id=main.id, start_ip="198.51.100.30", end_ip="198.51.100.40", purpose="reserved"),
    ])
    leased = IPAddress(subnet_id=main.id, ip="198.51.100.50", in_dhcp_lease=True)
    fixed = IPAddress(subnet_id=main.id, ip="198.51.100.51", dhcp_reserved=True)
    static = IPAddress(subnet_id=main.id, ip="198.51.100.5")
    db_session.add_all([leased, fixed, static])
    await db_session.flush()

    def log(sub: Any, ip: str, *, ip_id: Any = None, source: str = "scanner") -> IPChangeLog:
        return IPChangeLog(ip_id=ip_id, subnet_id=sub.id if sub else None, ip_text=ip, event_type="online",
                           field="effective_status", source=source)
    db_session.add_all([
        log(main, "198.51.100.5", ip_id=static.id),
        log(main, "198.51.100.35", source="wazuh"),        # 保留範圍，不是 DHCP
        log(main, "198.51.100.99"),                        # 集區前一個
        log(main, "198.51.100.100"),                       # 集區第一個（IP 已刪除，只剩快照）
        log(main, "198.51.100.120"),                       # 集區最後一個
        log(main, "198.51.100.50", ip_id=leased.id),
        log(main, "198.51.100.51", ip_id=fixed.id),
        log(main, "198.51.100.60", source="kea_dhcp"),     # DHCP 伺服器回報的
        log(twin_a, "203.0.113.15"),
        log(twin_b, "203.0.113.15"),                       # 另一個單位的同一個位址：留著
        log(None, "192.0.2.9"),                            # 子網路已刪除：判斷不了就留著
    ])
    await db_session.commit()
    return {"main": main, "twin_a": twin_a, "twin_b": twin_b}


async def test_exclude_dhcp(client: Any, auth_headers: Any, data: Any) -> None:
    r = await client.get(URL, params={"exclude_dhcp": "true"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    got = {(i["ip_text"], i["subnet_id"]) for i in body["items"]}
    main = str(data["main"].id)
    assert got == {("198.51.100.5", main), ("198.51.100.35", main), ("198.51.100.99", main),
                   ("203.0.113.15", str(data["twin_b"].id)), ("192.0.2.9", None)}
    assert body["total"] == 5, "總數要跟著篩選，不然分頁會多出空白頁"


async def test_default_keeps_everything(client: Any, auth_headers: Any, data: Any) -> None:
    assert (await client.get(URL, headers=auth_headers)).json()["total"] == 11


async def test_exclude_dhcp_combines_with_other_filters_and_sort(
    client: Any, auth_headers: Any, data: Any,
) -> None:
    r = await client.get(URL, headers=auth_headers, params={
        "exclude_dhcp": "true", "subnet_id": str(data["main"].id), "sort": "ip", "order": "asc"})
    assert [i["ip_text"] for i in r.json()["items"]] == ["198.51.100.5", "198.51.100.35", "198.51.100.99"]


async def test_exclude_dhcp_without_any_range(client: Any, auth_headers: Any, db_session: Any) -> None:
    db_session.add(IPChangeLog(ip_text="192.0.2.1", event_type="online", source="scanner"))
    await db_session.commit()
    r = await client.get(URL, params={"exclude_dhcp": "true"}, headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["total"] == 1


async def test_every_source_filters(client: Any, auth_headers: Any, data: Any) -> None:
    """畫面上選得到的來源都要真的篩選；沒有記錄的來源回 0 筆，不是全部。"""
    for source, ips in (("wazuh", ["198.51.100.35"]), ("kea_dhcp", ["198.51.100.60"]), ("zabbix", [])):
        r = await client.get(URL, params={"source": source}, headers=auth_headers)
        assert [i["ip_text"] for i in r.json()["items"]] == ips, source
