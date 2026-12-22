"""對外開放服務「新增」併進既有的對外曝險那一類。

為什麼不另開一個事件：異常偵測已經有「對外曝險」，而對外開放服務清單看的是同一件事
的另一面（清單 vs 問題）。兩個都發通知的話，同一個新開的埠會收到兩則 ——
使用者要管兩個開關，而且會開始懷疑哪一個才是真的。

**第一次執行必須是安靜的**：沒有基準時，站上每一個既有的對外服務都會是「新增」，
那會在第一次啟用的當下送出幾十則通知，然後這個功能就被關掉了。

2026-12-23：這裡以前用 `{"ip": …}` 這種清單上不存在的形狀測試，所以全部通過、實際上從來沒有動過
（真的清單位址在 `identity.ip`）。現在假資料跟真的同一個形狀，另外用真的 `attack_surface()` 再走一次。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.models.address import IPAddress
from app.models.nat import NATTranslation
from app.models.firewall import OPNsenseFirewall
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.system_setting import SystemSetting
from app.services.anomaly import NEW_EXPOSURE_HOURS, _item_fingerprint, detect_new_exposure
from sqlalchemy.orm.attributes import flag_modified


class _Surface:
    """假的對外開放服務清單（形狀照 fw_lookup.attack_surface）。"""

    def __init__(self, items):
        self.items = items

    async def __call__(self, session):
        return self.items


def item(ip, port, proto="tcp", **kw):
    return {"via": "nat", "source": "opnsense", "firewall": "fw-a", "name": f"fwd {port}", "protocol": proto,
            "port": port, "identity": {"registered": True, "ip": ip, "ip_id": str(uuid.uuid4()), "hostname": "h",
                                       "status": "online", "subnet": "198.51.100.0/24", "wazuh": None}, **kw}


async def test_first_run_records_a_baseline_and_says_nothing(db_session):
    out = await detect_new_exposure(db_session, surface=_Surface([item("198.51.100.7", 443), item("198.51.100.8", 22)]))
    assert out == [], "第一次只建立基準，不能把既有的全部報成新增"
    row = await db_session.get(SystemSetting, "attack_surface_baseline")
    assert sorted(row.value["keys"]) == ["198.51.100.7|443|tcp", "198.51.100.8|22|tcp"]


async def test_the_empty_baseline_left_by_older_versions_counts_as_the_first_run(db_session):
    db_session.add(SystemSetting(key="attack_surface_baseline", value={"keys": []}))
    await db_session.flush()
    assert await detect_new_exposure(db_session, surface=_Surface([item("198.51.100.7", 443)])) == []


async def test_the_first_exposure_of_a_site_that_had_none_is_reported(db_session):
    """基準建立時真的一個都沒有：之後第一個開口就是新的，不能又當成建立基準。"""
    assert await detect_new_exposure(db_session, surface=_Surface([])) == []
    out = await detect_new_exposure(db_session, surface=_Surface([item("198.51.100.7", 443)]))
    assert [o["ip"] for o in out] == ["198.51.100.7"]


async def test_a_newly_opened_service_is_listed_for_a_day(db_session):
    base = [item("198.51.100.7", 443)]
    await detect_new_exposure(db_session, surface=_Surface(base))

    more = [*base, item("198.51.100.9", 3389, public_names=[{"name": "rdp.example.com"}])]
    out = await detect_new_exposure(db_session, surface=_Surface(more))
    assert len(out) == 1
    assert out[0]["kind"] == "exposed_new"
    assert (out[0]["ip"], out[0]["ports"], out[0]["names"]) == ("198.51.100.9", ["tcp/3389"], ["rdp.example.com"])
    # 欄位要跟同一類的其他列一樣，畫面才不會少一格
    assert {"ip_address_id", "hostname", "owner", "effective_status", "subnet", "monitored", "rules"} <= set(out[0])

    again = await detect_new_exposure(db_session, surface=_Surface(more))
    assert [_item_fingerprint(x) for x in again] == [_item_fingerprint(x) for x in out], "通知靠識別碼去重"

    row = await db_session.get(SystemSetting, "attack_surface_baseline")
    row.value["keys"]["198.51.100.9|3389|tcp"] = (
        datetime.now(UTC) - timedelta(hours=NEW_EXPOSURE_HOURS + 1)).isoformat()
    flag_modified(row, "value")
    await db_session.flush()
    assert await detect_new_exposure(db_session, surface=_Surface(more)) == []


async def test_another_port_on_the_same_host_is_a_new_notification(db_session):
    await detect_new_exposure(db_session, surface=_Surface([]))
    one = await detect_new_exposure(db_session, surface=_Surface([item("198.51.100.7", 443)]))
    two = await detect_new_exposure(db_session, surface=_Surface([item("198.51.100.7", 443), item("198.51.100.7", 22)]))
    assert len(two) == 1 and two[0]["ports"] == ["tcp/22", "tcp/443"]
    assert _item_fingerprint(one[0]) != _item_fingerprint(two[0])


async def test_a_service_that_closes_is_not_reported_and_reappears_as_new(db_session):
    """關掉一個對外服務是好事，不是異常；之後又打開是新的一次曝險。"""
    both = [item("198.51.100.7", 443), item("198.51.100.8", 22)]
    await detect_new_exposure(db_session, surface=_Surface(both))
    assert await detect_new_exposure(db_session, surface=_Surface(both[:1])) == []
    out = await detect_new_exposure(db_session, surface=_Surface(both))
    assert [o["ip"] for o in out] == ["198.51.100.8"]


async def test_with_the_real_surface_list(db_session):
    """走真的 attack_surface()：NAT 開了新的埠轉發就要報。"""
    fw = OPNsenseFirewall(name="fw-real", api_url="https://192.0.2.1", api_key_enc=b"x", api_key_nonce=b"x",
                          api_secret_enc=b"x", api_secret_nonce=b"x")
    sec = Section(name="s-exposure")
    db_session.add_all([fw, sec])
    await db_session.flush()
    sn = Subnet(section_id=sec.id, cidr="10.20.0.0/24")
    db_session.add(sn)
    await db_session.flush()
    ipa = IPAddress(subnet_id=sn.id, ip="10.20.0.5", hostname="web")
    db_session.add(ipa)
    await db_session.flush()

    def nat(port):
        return NATTranslation(type="port_forward", name=f"fwd-{port}", protocol="tcp", src_port=port, dst_port=port,
                              dst_ip_id=ipa.id, src_interface="WAN", source_origin=f"opnsense:{fw.id}", disabled=False)
    db_session.add(nat(443))
    await db_session.flush()
    assert await detect_new_exposure(db_session) == []
    db_session.add(nat(8443))
    await db_session.flush()
    out = await detect_new_exposure(db_session)
    assert [(o["ip"].split("/")[0], o["ports"], o["hostname"], o["ip_address_id"]) for o in out] == [
        ("10.20.0.5", ["tcp/8443"], "web", str(ipa.id))]
