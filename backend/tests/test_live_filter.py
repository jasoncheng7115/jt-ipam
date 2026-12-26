"""儀表板的上線／近期出現／離線／未知，與 IP 位址清單的燈號是同一套規則（客戶 2026-12-26）。

客戶：儀表板「未知 1」，翻遍 IP 位址清單找不到灰色的。原因是儀表板讀快照 effective_status（從沒看過＝未知），
清單的燈即時算（有開掃描卻從沒看過＝離線）。現在兩邊都用 agent_scope.live_kind_expr，清單可以用 `live` 篩，
儀表板的數字點進去就是那幾筆。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from app.core.security import hash_password
from app.models.address import IPAddress
from app.models.permission import Permission
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.user import User
from app.services.agent_scope import classify_liveness, live_kind_expr
from app.services.auth import issue_access_token
from app.services.evidence import default_liveness_sources
from sqlalchemy import select

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _no_cache():  # type: ignore[no-untyped-def]
    from app.api.v1.endpoints import warroom
    warroom._cache.clear()
    yield
    warroom._cache.clear()

KINDS = ("online", "stale", "offline", "unknown")


async def _site(db) -> dict:  # type: ignore[no-untyped-def]
    now = datetime.now(UTC)
    sec = Section(name=f"lf-{uuid.uuid4().hex[:6]}")
    db.add(sec)
    await db.flush()
    scan = Subnet(section_id=sec.id, cidr="10.31.0.0/24", scan_enabled=True)
    noscan = Subnet(section_id=sec.id, cidr="10.32.0.0/24", scan_enabled=False)
    old = Subnet(section_id=sec.id, cidr="10.33.0.0/24", scan_enabled=True, archived_at=now)
    db.add_all([scan, noscan, old])
    await db.flush()
    ago = lambda m: now - timedelta(minutes=m)  # noqa: E731
    # (說明, 欄位)：同一組情況放進有掃描與沒掃描的子網路
    cases: list[tuple[str, dict]] = [
        ("never", {}),
        ("never-unknown", {"effective_status": "unknown"}),          # 客戶那一筆
        ("fresh", {"last_seen_scanner": ago(5)}),
        ("recent", {"last_seen_scanner": ago(60)}),
        ("gone", {"last_seen_scanner": ago(600)}),
        ("gone-noping", {"last_seen_scanner": ago(600), "exclude_from_ping": True}),
        ("never-noping", {"exclude_from_ping": True}),
        ("follow-no-device", {"liveness_from_device": True}),
        ("arp-only", {"last_seen_arp": ago(5)}),                     # LibreNMS ARP 預設不採信
        ("dns-only", {"last_seen_dns": ago(1)}),                     # AdGuard 不算
        ("fw-arp", {"arp_seen": {"arp:opnsense": ago(3).isoformat()}}),
        ("fw-arp-old", {"arp_seen": {"arp:opnsense": ago(60).isoformat(), "vpn:pfsense": ago(900).isoformat()}}),
        ("lease", {"arp_seen": {"lease:opnsense": ago(1).isoformat()}}),
        ("bad-time", {"arp_seen": {"arp:opnsense": "not-a-time"}}),   # 壞資料不可以讓整頁失敗
        ("wazuh-newer", {"last_seen_wazuh": ago(2), "last_seen_scanner": ago(900)}),
    ]
    for net, sub in ((31, scan), (32, noscan), (33, old)):
        for i, (name, kw) in enumerate(cases, 1):
            db.add(IPAddress(subnet_id=sub.id, ip=f"10.{net}.0.{i}", hostname=f"{name}-{net}", state="active", **kw))
    await db.commit()
    return {"scan": scan, "noscan": noscan, "old": old, "now": now, "n": len(cases)}


@pytest.mark.parametrize("sources", [None, ["scanner"], ["arp"], ["lease:opnsense", "arp:opnsense"], []])
async def test_sql_rule_matches_the_light(db_session, sources) -> None:  # type: ignore[no-untyped-def]
    s = await _site(db_session)
    cfg = {"minutes": 30, "sources": default_liveness_sources() if sources is None else sources}
    rows = (await db_session.execute(
        select(IPAddress, Subnet.scan_enabled, live_kind_expr(cfg, now=s["now"]))
        .join(Subnet, Subnet.id == IPAddress.subnet_id))).all()
    assert len(rows) == s["n"] * 3
    for ip, scan_enabled, got in rows:
        row = SimpleNamespace(**{c.key: getattr(ip, c.key) for c in IPAddress.__table__.columns},
                              subnet_scan_enabled=scan_enabled)
        want = classify_liveness(row, minutes=30, sources=cfg["sources"], now=s["now"])
        assert got == want, f"{ip.hostname}：SQL {got}，燈號 {want}"


async def test_dashboard_numbers_open_exactly_those_addresses(client, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    s = await _site(db_session)
    st = (await client.get("/api/v1/dashboard/overview", headers=auth_headers)).json()["status"]
    assert set(st) == set(KINDS)
    assert all(st[k] > 0 for k in KINDS), st
    assert sum(st.values()) == s["n"] * 2                            # 已歸檔的子網路不算，跟清單一致
    seen: set[str] = set()
    for k in KINDS:
        r = await client.get(f"/api/v1/addresses?live={k}&page_size=200", headers=auth_headers)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["total"] == len(d["items"]) == st[k], k
        seen |= {i["id"] for i in d["items"]}
    assert len(seen) == s["n"] * 2
    # 客戶那一筆：有開掃描、從沒看過 → 跟清單的紅燈一樣算離線，不是未知
    off = (await client.get("/api/v1/addresses?live=offline&page_size=200", headers=auth_headers)).json()["items"]
    assert "never-unknown-31" in {i["hostname"] for i in off}
    unk = (await client.get("/api/v1/addresses?live=unknown&page_size=200", headers=auth_headers)).json()["items"]
    assert "never-31" not in {i["hostname"] for i in unk}
    assert "never-32" in {i["hostname"] for i in unk}


async def test_live_filter_combines_and_rejects_unknown_values(client, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    s = await _site(db_session)
    d = (await client.get(f"/api/v1/addresses?live=online&subnet_id={s['scan'].id}&q=fresh", headers=auth_headers)).json()
    assert [i["hostname"] for i in d["items"]] == ["fresh-31"]
    assert d["total"] == 1
    assert (await client.get("/api/v1/addresses?live=red", headers=auth_headers)).status_code == 422


async def test_live_filter_stays_inside_the_visible_scope(client, db_session) -> None:  # type: ignore[no-untyped-def]
    s = await _site(db_session)
    u = User(username=f"lf-{uuid.uuid4().hex[:6]}", email=f"{uuid.uuid4().hex[:6]}@test.local",
             password_hash=hash_password("TestPassword2026!"), auth_provider="local", is_active=True)
    db_session.add(u)
    await db_session.flush()
    db_session.add(Permission(object_type="subnet", object_id=s["noscan"].id, principal_type="user",
                              principal_id=u.id, level="read"))
    await db_session.commit()
    hdr = {"Authorization": f"Bearer {issue_access_token(u)}"}
    st = (await client.get("/api/v1/dashboard/overview", headers=hdr)).json()["status"]
    assert sum(st.values()) == s["n"]
    for k in KINDS:
        d = (await client.get(f"/api/v1/addresses?live={k}&page_size=200", headers=hdr)).json()
        assert d["total"] == st[k], k
        assert all(i["subnet_id"] == str(s["noscan"].id) for i in d["items"])


async def test_war_room_shows_the_same_numbers(client, auth_headers, db_session) -> None:  # type: ignore[no-untyped-def]
    await _site(db_session)
    st = (await client.get("/api/v1/dashboard/overview", headers=auth_headers)).json()["status"]
    rows = (await client.get("/api/v1/warroom/pages/stats?page=1", headers=auth_headers)).json()["status"]["rows"]
    assert [r["status"] for r in rows] == list(KINDS)
    assert {r["status"]: r["count"] for r in rows} == st
