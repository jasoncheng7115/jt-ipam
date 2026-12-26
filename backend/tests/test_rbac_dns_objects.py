"""DNS 可以逐台、逐網域授權；全域資料（防火牆、NAT、VPN、虛擬化…）要另外授權（使用者 2026-12-24）。

以前任一類物件的「全部」授權就等於看得到全域資料：給「全部子網路」會連 DNS 與防火牆一起給出去，
也沒有辦法讓某些人只看某一個 Cloudflare 帳號或網域。
"""
from __future__ import annotations

import importlib.util
import secrets
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from app.models.cloudflare import CfZoneSecurity, DNSPublicChange
from app.models.dns import DNSRecord, DNSServer, DNSZone
from app.models.permission import Permission
from app.models.user import User
from app.services import permission as perm
from sqlalchemy import func, select, text

from tests.sunshine_helpers import make_ip, make_user
from tests.test_cloudflare_tunnel_use import T1, T2, _tunnel

pytestmark = pytest.mark.anyio
API = "/api/v1"


async def grant(db, user: User, otype: str, oid: uuid.UUID | None = None, level: str = "read") -> None:
    db.add(Permission(object_type=otype, object_id=oid, principal_type="user", principal_id=user.id, level=level))
    await db.flush()


def auth(user: User) -> dict[str, str]:
    from app.services.auth import issue_access_token
    return {"Authorization": f"Bearer {issue_access_token(user)}"}


class World:
    """兩個 Cloudflare 帳號：cf1 有 a、b 兩個網域，cf2 有 c；都有一條 tunnel。"""
    cf1: DNSServer
    cf2: DNSServer
    zones: dict[str, DNSZone]


@pytest.fixture
async def world(db_session) -> World:
    w = World()
    w.zones = {}
    w.cf1, w.cf2 = (DNSServer(name=n, type="cloudflare", enabled=True) for n in ("cf1", "cf2"))
    db_session.add_all([w.cf1, w.cf2])
    await db_session.flush()
    ipa = await make_ip(db_session)
    for name, server in (("a.example", w.cf1), ("b.example", w.cf1), ("c.example", w.cf2)):
        z = w.zones[name[0]] = DNSZone(server_id=server.id, name=name, type="forward")
        db_session.add(z)
        await db_session.flush()
        db_session.add_all([
            DNSRecord(zone_id=z.id, name=f"rbacweb.{name}", type="A", value="198.51.100.20", ttl=300, source="from_dns_pulled"),
            CfZoneSecurity(zone_id=z.id, ssl_mode="full"),
            DNSPublicChange(server_id=server.id, zone=name, name=f"rbacweb.{name}", type="A", change="added", at=datetime.now(UTC),
                            before=None, after={"values": ["198.51.100.20"]})])
    await _tunnel(db_session, w.cf1, [("rbacweb.a.example", "http://198.51.100.20:80")], tid=T1, name="tun1", host_ip_id=ipa.id)
    await _tunnel(db_session, w.cf2, [("rbacweb.c.example", "http://198.51.100.20:80")], tid=T2, name="tun2")
    await db_session.commit()
    return w


async def _names(client, user) -> set[str]:
    r = await client.get(f"{API}/dns/records", params={"q": "rbacweb", "merge": False}, headers=auth(user))
    assert r.status_code == 200, r.text
    return {i["name"].split(".", 1)[1][0] for i in r.json()["items"]}


async def _user(db, *grants: tuple[str, uuid.UUID | None]) -> User:
    u = await make_user(db)
    for t, i in grants:
        await grant(db, u, t, i)
    await db.commit()
    return u


async def test_zone_grant_shows_only_that_zone_everywhere(client, db_session, world) -> None:
    u = await _user(db_session, ("dns_zone", world.zones["a"].id))
    h = auth(u)
    assert await _names(client, u) == {"a"}
    zones = (await client.get(f"{API}/dns/zones", headers=h)).json()
    assert [(z["name"], z["server_name"]) for z in zones["items"]] == [("a.example", "cf1")] and zones["total"] == 1
    assert [s["name"] for s in (await client.get(f"{API}/dns/sources", headers=h)).json()] == ["cf1"]
    counts = (await client.get(f"{API}/dns/records/type-counts", params={"q": "rbacweb"}, headers=h)).json()
    assert sum(c["count"] for c in counts) == 1
    cf = (await client.get(f"{API}/cloudflare/zones", headers=h)).json()
    assert [z["zone"] for z in cf["zones"]] == ["a.example"]
    ch = (await client.get(f"{API}/cloudflare/dns-changes", headers=h)).json()
    assert {c["zone"] for c in ch["items"]} == {"a.example"} and ch["total"] == 1
    # tunnel 屬於整個帳號、會列出內部服務：只有單一網域的授權看不到
    assert (await client.get(f"{API}/cloudflare/tunnels", headers=h)).json()["tunnels"] == []


async def test_server_grant_shows_all_its_zones_and_tunnels(client, db_session, world) -> None:
    u = await _user(db_session, ("dns_server", world.cf1.id))
    assert await _names(client, u) == {"a", "b"}
    r = (await client.get(f"{API}/cloudflare/tunnels", headers=auth(u))).json()
    assert [t["name"] for t in r["tunnels"]] == ["tun1"]
    # 看得到 tunnel 不代表看得到它送到哪一台內部主機
    tun = r["tunnels"][0]
    assert tun["host"] is None and tun["host_hidden"] is True
    assert tun["services"][0]["target"] is None and tun["services"][0]["target_hidden"] is True


async def test_record_does_not_link_to_an_ip_the_user_cannot_see(client, db_session, world) -> None:
    u = await _user(db_session, ("dns_zone", world.zones["a"].id))
    admin = await make_user(db_session, admin=True)
    await db_session.commit()
    async def item(who):
        return (await client.get(f"{API}/dns/records", params={"q": "rbacweb.a"}, headers=auth(who))).json()["items"][0]
    seen, full = await item(u), await item(admin)
    assert full["matched_ip_id"] and full["target_hidden"] is False
    assert seen["matched_ip_id"] is None and seen["target_hidden"] is True


async def test_search_filters_by_zone(client, db_session, world) -> None:
    async def hits(u):
        r = await client.get(f"{API}/search", params={"q": "rbacweb"}, headers=auth(u))
        assert r.status_code == 200, r.text
        return {x["label"] for x in r.json()["results"] if x["type"] == "dns_record"}
    assert await hits(await _user(db_session, ("dns_zone", world.zones["c"].id))) == {"rbacweb.c.example"}
    assert await hits(await _user(db_session, ("subnet", None))) == set()
    assert len(await hits(await _user(db_session, ("infra", None)))) == 3


async def test_mcp_dns_tools_follow_the_zones(db_session, world) -> None:
    from app.mcp import tools
    u = await _user(db_session, ("dns_zone", world.zones["b"].id))
    none = await _user(db_session, ("subnet", None))
    for name in tools.DNS_SCOPED_TOOLS:
        assert await tools.authorize_tool(db_session, user=u, name=name) is None, name
        assert await tools.authorize_tool(db_session, user=none, name=name), name
    assert await tools.authorize_tool(db_session, user=u, name="list_dns_servers")
    assert {z["name"] for z in (await tools.list_dns_zones(db_session, user=u))["zones"]} == {"b.example"}
    recs = await tools.list_dns_records(db_session, user=u, name="rbacweb")
    assert {r["name"] for r in recs["records"]} == {"rbacweb.b.example"}
    found = await tools.dns_lookup(db_session, user=u, name="rbacweb")
    assert {r["name"] for r in found["records"]} == {"rbacweb.b.example"} and found["count"] == 1
    assert "198.51.100.20" not in str([r.get("ipam_ip") or r.get("matched_ip") for r in found["records"]])


async def test_all_subnets_no_longer_brings_global_data(client, db_session, world) -> None:
    u = await _user(db_session, ("subnet", None), ("device", None))
    assert not await perm.has_global_read(db_session, u)
    for path in ("/dns/zones", "/dns/records", "/cloudflare/tunnels", "/cloudflare/zones", "/cloudflare/dns-changes", "/nat"):
        assert (await client.get(f"{API}{path}", headers=auth(u))).status_code == 403, path
    me = (await client.get(f"{API}/auth/me", headers=auth(u))).json()
    assert me["has_visibility"] and not me["has_global_read"]


async def test_infra_grant_is_global_read_and_covers_dns(client, db_session, world) -> None:
    u = await _user(db_session, ("infra", None))
    assert await perm.has_global_read(db_session, u)
    assert await perm.dns_zone_scope(db_session, u) is None
    assert await _names(client, u) == {"a", "b", "c"}
    assert len((await client.get(f"{API}/cloudflare/tunnels", headers=auth(u))).json()["tunnels"]) == 2


async def test_me_reports_dns_visibility(client, db_session, world) -> None:
    u = await _user(db_session, ("dns_zone", world.zones["a"].id))
    me = (await client.get(f"{API}/auth/me", headers=auth(u))).json()
    assert me["has_visibility"] and not me["has_global_read"] and me["visible_types"] == ["dns_zone"]
    assert me["create_types"] == []


async def test_dns_grant_does_not_open_settings(client, db_session, world) -> None:
    u = await _user(db_session, ("dns_server", world.cf1.id))
    h = auth(u)
    assert (await client.get(f"{API}/dns/servers", headers=h)).status_code == 403
    assert (await client.delete(f"{API}/dns/servers/{world.cf1.id}", headers=h)).status_code == 403


async def test_grant_api_rules(client, auth_headers, db_session, world) -> None:
    u = await _user(db_session)
    async def post(otype, oid, level="read"):
        return await client.post(f"{API}/system/permissions", headers=auth_headers, json={
            "object_type": otype, "object_id": oid and str(oid), "principal_type": "user",
            "principal_id": str(u.id), "level": level})
    assert (await post("dns_zone", world.zones["a"].id)).status_code == 200
    assert (await post("dns_server", None)).status_code == 200
    assert (await post("infra", None)).status_code == 200
    for otype, oid, level in (("dns_zone", world.zones["a"].id, "write"), ("dns_server", None, "admin"),
                              ("infra", None, "write"), ("infra", uuid.uuid4(), "read")):
        r = await post(otype, oid, level)
        assert r.status_code == 422 and r.json()["detail"]["code"].startswith("perm_"), (otype, level, r.text)


async def test_deleting_a_server_removes_its_grants(client, auth_headers, db_session, world) -> None:
    await _user(db_session, ("dns_server", world.cf1.id), ("dns_zone", world.zones["a"].id), ("dns_zone", world.zones["c"].id))
    r = await client.delete(f"{API}/dns/servers/{world.cf1.id}", headers=auth_headers)
    assert r.status_code in (200, 204), r.text
    left = (await db_session.execute(select(Permission.object_id).where(
        Permission.object_type.in_(perm.READ_ONLY_TYPES), Permission.object_id.is_not(None)))).scalars().all()
    assert left == [world.zones["c"].id]


async def test_types_match_the_database_constraint(db_session) -> None:
    d = await db_session.scalar(text(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'permission_object_type_valid'"))
    assert {t for t in perm.GRANT_TYPES if f"'{t}'" in d} == set(perm.GRANT_TYPES)
    assert d.count("::character varying") == len(perm.GRANT_TYPES) or d.count("'") == 2 * len(perm.GRANT_TYPES)


async def test_upgrade_keeps_what_people_could_see(db_session) -> None:
    """升級補的授權：原本算全域讀取的（六類之一的「全部」）才補，補一筆，重跑不重複。"""
    path = Path(__file__).parents[1] / "alembic" / "versions" / "0267_dns_permissions.py"
    spec = importlib.util.spec_from_file_location("m0267", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    wide = await _user(db_session, ("subnet", None), ("rack", None))
    only_ip = await _user(db_session, ("ip", None))
    one = await _user(db_session, ("subnet", uuid.uuid4()))
    for _ in range(2):
        await db_session.execute(text(m.KEEP_GLOBAL_READ))
    async def n(u):
        return await db_session.scalar(select(func.count()).select_from(Permission).where(
            Permission.principal_id == u.id, Permission.object_type == "infra"))
    assert [await n(u) for u in (wide, only_ip, one)] == [1, 0, 0]


async def test_importing_an_older_export_keeps_what_people_could_see(db_session, tmp_path) -> None:
    """舊版的匯出檔沒有 infra 授權：匯入後要補，不然搬機之後唯讀檢視者什麼全域資料都看不到。
    這台原本就有的帳號是在新版設定的，不可以順便替它們加權限。"""
    from app.services.system_transfer import crypto, exporter, importer
    u = await _user(db_session, ("subnet", None))
    raw, _ = await exporter.export_compressed(db_session, ["users_rbac"])
    for version, name in (("0266_nat_ext_address", "old"), ("0267_dns_permissions", "new")):
        with (tmp_path / name).open("wb") as f:
            crypto.write_sealed(f, raw, "a-long-passphrase", metadata={"schema_version": version, "scope": ["users_rbac"]},
                                rng=secrets)

    async def has() -> bool:
        return bool(await db_session.scalar(select(func.count()).select_from(Permission).where(
            Permission.principal_id == u.id, Permission.object_type == "infra")))

    async def load(name: str, mode: str) -> dict:
        return await importer.import_file(db_session, str(tmp_path / name), "a-long-passphrase", mode=mode)
    await load("old", "merge")                 # 這台原本就有這個授權：不加
    assert not await has()
    await load("new", "replace")               # 新版匯出的：照檔案裡的
    assert not await has()
    r = await load("old", "replace")           # 搬到新主機：補上
    assert await has() and r["global_read_kept"] >= 1
