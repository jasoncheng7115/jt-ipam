"""轉送節點：登記、檢查清單、啟用、挑選、票證、租約與撤銷。

沒有啟用中的節點時，行為要跟以前完全一樣；節點只拿得到發給它的票證與那一次連線的內容。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.models.audit import AuditLog
from app.models.notification import Notification
from app.models.relay_node import RelayNode, RelaySession
from app.models.system_setting import SystemSetting
from app.services import relay_nodes as N
from sqlalchemy import select, update

from tests.relay_helpers import URL, NodeClient, make_cert, pass_test, ready, register, status
from tests.sunshine_helpers import FakeRedis, make_ip

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def redis(monkeypatch):
    from app.api.v1.endpoints import rdp_console, relay_nodes, vnc_console
    fake = FakeRedis()
    for mod in (N, relay_nodes, rdp_console, vnc_console):
        monkeypatch.setattr(mod, "_redis_client", lambda: fake)
    return fake


@pytest.fixture(autouse=True)
async def guacd_engines(db_session, monkeypatch):
    """RDP 與 VNC 的引擎是 guacd（預設），這台主機的 guacd 也能用。"""
    from app.services import guacd

    async def probe(*, use_cache: bool = True):
        return {"ok": True, "address": "", "protocols": {"rdp": True, "vnc": True, "ssh": True}, "error": ""}
    monkeypatch.setattr(guacd, "probe", probe)


async def _ip(db):
    row = await make_ip(db)
    row.rdp_enabled = row.vnc_enabled = True
    await db.commit()
    return row


async def _node(db, nc: NodeClient) -> RelayNode:
    db.expire_all()
    return await db.get(RelayNode, uuid.UUID(nc.id))


async def _checks(client, admin, nc: NodeClient) -> dict[str, dict]:
    items = (await client.get("/api/v1/relay-nodes", headers=admin)).json()["items"]
    return {c["key"]: c for i in items if i["id"] == nc.id for c in i["checks"]}


# ── 登記 ──

async def test_the_registration_code_works_once_and_expires(client, auth_headers, db_session) -> None:
    r = await client.post("/api/v1/relay-nodes", headers=auth_headers, json={"name": "r1", "public_url": URL})
    made = r.json()
    assert not made["registered"]
    assert not made["enabled"]
    body = {"code": made["enroll_code"], "version": "1.0.0", "protocol": 1}
    first = await client.post("/api/v1/relay-node/enroll", json=body)
    assert first.status_code == 200
    assert first.json()["public_url"] == URL
    assert (await client.post("/api/v1/relay-node/enroll", json=body)).status_code == 403
    node = await db_session.get(RelayNode, uuid.UUID(made["id"]))
    assert node.key_hash == N.hash_key(first.json()["key"])          # 只存雜湊

    again = (await client.post(f"/api/v1/relay-nodes/{made['id']}/enroll-code", headers=auth_headers)).json()
    await db_session.execute(update(RelayNode).values(enroll_expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    await db_session.commit()
    late = await client.post("/api/v1/relay-node/enroll", json={**body, "code": again["enroll_code"]})
    assert late.status_code == 403
    # 新的登記沒有完成：原本的金鑰照樣可用
    nc = NodeClient(client, made, first.json()["key"])
    assert (await nc.beat()).status_code == 200


async def test_registering_again_replaces_the_key(client, auth_headers) -> None:
    nc = await register(client, auth_headers)
    code = (await client.post(f"/api/v1/relay-nodes/{nc.id}/enroll-code", headers=auth_headers)).json()["enroll_code"]
    r = await client.post("/api/v1/relay-node/enroll", json={"code": code, "version": "1.0.0", "protocol": 1})
    assert r.status_code == 200
    assert (await nc.beat()).status_code == 401
    assert (await NodeClient(client, {"id": nc.id}, r.json()["key"]).beat()).status_code == 200


@pytest.mark.parametrize("url", ["http://relay.example.net", "https://relay.example.net/path", "https://a b", "https://",
                                 "https://user@relay.example.net", "https://relay.example.net;x", "javascript:alert(1)"])
async def test_the_address_must_be_a_plain_https_origin(client, auth_headers, url) -> None:
    r = await client.post("/api/v1/relay-nodes", headers=auth_headers, json={"name": "r", "public_url": url})
    assert r.status_code == 422, r.text


async def test_only_admins_manage_nodes(client, db_session) -> None:
    from app.services.auth import issue_access_token

    from tests.sunshine_helpers import make_user
    user = await make_user(db_session)
    await db_session.commit()
    h = {"Authorization": f"Bearer {issue_access_token(user)}"}
    assert (await client.get("/api/v1/relay-nodes", headers=h)).status_code == 403
    assert (await client.post("/api/v1/relay-nodes", headers=h, json={"name": "x", "public_url": URL})).status_code == 403
    assert (await client.get("/api/v1/relay-nodes/sessions", headers=h)).status_code == 403


# ── 檢查清單 ──

async def test_a_node_can_only_be_enabled_after_every_check(client, auth_headers, db_session) -> None:
    nc = await register(client, auth_headers)
    url = f"/api/v1/relay-nodes/{nc.id}"
    checks = await _checks(client, auth_headers, nc)
    assert [k for k, c in checks.items() if not c["ok"]] == ["browser"]
    r = await client.patch(url, headers=auth_headers, json={"enabled": True})
    assert r.status_code == 409
    assert r.json()["detail"]["params"]["items"] == ["browser"]

    assert (await pass_test(client, auth_headers, nc)).status_code == 200
    assert (await client.patch(url, headers=auth_headers, json={"enabled": True})).json()["enabled"] is True
    # 換網址要重新測試，所以先停用
    r = await client.patch(url, headers=auth_headers, json={"public_url": "https://other.example.net"})
    assert r.json()["enabled"] is False
    assert r.json()["verified_at"] is None


@pytest.mark.parametrize(("cert", "code"), [
    (make_cert(days=-1)[0], "cert_expired"),
    (make_cert("other.example.net")[0], "cert_name"),
    (make_cert(self_signed=True)[0], "cert_self_signed"),
    ("not a certificate", "cert_missing"),
])
async def test_the_certificate_is_checked(client, auth_headers, cert, code) -> None:
    nc = await register(client, auth_headers, cert=cert)
    assert (await _checks(client, auth_headers, nc))["certificate"]["code"] == code


async def test_a_wildcard_certificate_matches_one_level_only(client, auth_headers) -> None:
    assert N.name_matches("relay.example.net", ["*.example.net"])
    assert not N.name_matches("a.relay.example.net", ["*.example.net"])
    assert not N.name_matches("example.net", ["*.example.net"])
    assert N.name_matches("192.0.2.5", ["192.0.2.5"])


async def test_missing_parts_and_old_programs_are_reported(client, auth_headers, db_session) -> None:
    nc = await register(client, auth_headers, kinds=["rdp", "sunshine"])
    await nc.beat(status=status(make_cert()[0], rdp=False, gateway=False))
    checks = await _checks(client, auth_headers, nc)
    assert not checks["component_rdp"]["ok"]
    assert not checks["component_sunshine"]["ok"]
    assert "component_vnc" not in checks
    await client.post("/api/v1/relay-node/beat", headers=nc.headers, json={"version": "9", "protocol": 2})
    assert (await _checks(client, auth_headers, nc))["version"]["code"] == "version_mismatch"
    await db_session.execute(update(RelayNode).values(last_seen_at=datetime.now(UTC) - timedelta(seconds=30)))
    await db_session.commit()
    assert (await _checks(client, auth_headers, nc))["online"]["code"] == "offline"


async def test_the_browser_test_needs_the_answer_from_this_node(client, auth_headers) -> None:
    a, b = await register(client, auth_headers), await register(client, auth_headers)
    t = (await client.post(f"/api/v1/relay-nodes/{a.id}/test", headers=auth_headers)).json()
    assert t["url"] == "wss://relay.example.net:8443/relay/v1/check"
    assert (await b.redeem("check", t["ticket"])).status_code == 403          # 別的節點換不到，也不會用掉
    answer = (await a.redeem("check", t["ticket"])).json()["answer"]
    assert (await a.redeem("check", t["ticket"])).status_code == 403          # 只能用一次
    url = f"/api/v1/relay-nodes/{a.id}/test/result"
    assert (await client.post(url, headers=auth_headers, json={"answer": "x" * 32})).status_code == 409
    assert (await client.post(url, headers=auth_headers, json={"answer": answer})).status_code == 200


# ── 挑節點 ──

async def _pick(db, ip, kind: str = "rdp") -> str | None:
    db.expire_all()
    await db.refresh(ip)
    got = await N.pick(db, kind=kind, ip=ip)
    return str(got.id) if got else None


async def test_without_an_enabled_node_nothing_changes(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    r = (await client.post(f"/api/v1/addresses/{ip.id}/rdp/ticket", headers=auth_headers)).json()
    assert "relay" not in r
    assert r["engine"] == "guacd"
    assert r["ws_path"].endswith("/rdp/ws")
    await register(client, auth_headers)                                       # 登記了但沒有啟用
    r = (await client.post(f"/api/v1/addresses/{ip.id}/rdp/ticket", headers=auth_headers)).json()
    assert "relay" not in r


async def test_scoped_nodes_win_over_general_ones_then_priority_then_load(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    general = await ready(client, auth_headers, priority=1)
    assert await _pick(db_session, ip) == general.id
    scoped = await ready(client, auth_headers, priority=900, all_subnets=False,
                         scopes=[{"object_type": "subnet", "object_id": str(ip.subnet_id)}])
    elsewhere = await ready(client, auth_headers, priority=0, all_subnets=False)
    assert await _pick(db_session, ip) == scoped.id != elsewhere.id
    await client.patch(f"/api/v1/relay-nodes/{scoped.id}", headers=auth_headers, json={"enabled": False})
    low = await ready(client, auth_headers, priority=1, max_sessions=2)
    db_session.add(RelaySession(node_id=uuid.UUID(general.id), node_name="x", kind="rdp", username="u",
                                address="198.51.100.20", status="active", detail={}))
    await db_session.commit()
    assert await _pick(db_session, ip) == low.id                               # 同順序：目前用量少的
    assert await _pick(db_session, ip, "vnc") == low.id


async def test_a_section_covers_the_subnets_below_it(client, auth_headers, db_session) -> None:
    from app.models.section import Section
    from app.models.subnet import Subnet
    ip = await _ip(db_session)
    top = Section(name=f"top-{uuid.uuid4().hex[:6]}")
    db_session.add(top)
    await db_session.flush()
    sub = await db_session.get(Subnet, ip.subnet_id)
    (await db_session.get(Section, sub.section_id)).parent_id = top.id
    await db_session.commit()
    nc = await ready(client, auth_headers, all_subnets=False, scopes=[{"object_type": "section", "object_id": str(top.id)}])
    assert await _pick(db_session, ip) == nc.id


async def test_an_unavailable_node_falls_back_as_configured(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers, all_subnets=False,
                     scopes=[{"object_type": "subnet", "object_id": str(ip.subnet_id)}])
    await db_session.execute(update(RelayNode).values(last_seen_at=datetime.now(UTC) - timedelta(seconds=30)))
    await db_session.commit()
    assert await _pick(db_session, ip) is None                                 # 預設：jt-ipam 自己處理
    r = await client.put("/api/v1/relay-nodes/settings", headers=auth_headers, json={"fallback": "refuse"})
    assert r.status_code == 200
    r = await client.post(f"/api/v1/addresses/{ip.id}/rdp/ticket", headers=auth_headers)
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "relay_no_node"
    # 節點沒有負責的位址不受影響
    other = await _ip(db_session)
    assert (await client.post(f"/api/v1/addresses/{other.id}/rdp/ticket", headers=auth_headers)).status_code == 200
    assert (await _node(db_session, nc)).enabled


async def test_a_full_node_is_not_used(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers, max_sessions=1)
    db_session.add(RelaySession(node_id=uuid.UUID(nc.id), node_name="x", kind="rdp", username="u",
                                address="198.51.100.20", status="active", detail={}))
    await db_session.commit()
    assert await _pick(db_session, ip) is None


async def test_addresses_behind_a_jump_host_or_another_engine_stay_on_the_server(client, auth_headers, db_session) -> None:
    from app.models.scan_agent import ScanAgent
    await ready(client, auth_headers)
    ip = await _ip(db_session)
    agent = ScanAgent(name="a1", enroll_key_hash="0" * 64, enabled=True)
    db_session.add(agent)
    await db_session.flush()
    ip.console_agent_id = agent.id
    await db_session.commit()
    r = (await client.post(f"/api/v1/addresses/{ip.id}/vnc/ticket", headers=auth_headers)).json()
    assert "relay" not in r
    ip.console_agent_id = None
    await db_session.commit()
    r = (await client.post(f"/api/v1/addresses/{ip.id}/vnc/ticket", headers=auth_headers)).json()
    assert r["relay"]["url"].endswith("/relay/v1/vnc")


# ── 兌換與租約 ──

async def _ticket(client, auth, ip, kind: str = "rdp") -> dict:
    r = await client.post(f"/api/v1/addresses/{ip.id}/{kind}/ticket",
                          headers={**auth, "Origin": "https://ipam.example.net"})
    assert r.status_code == 200, r.text
    return r.json()


async def _open(client, auth, nc, ip, kind: str = "rdp"):
    t = await _ticket(client, auth, ip, kind)
    return await nc.redeem(kind, t["ticket"], origin="https://ipam.example.net", user_agent="Test/1",
                           config={"username": "alice", "width": 1601, "height": 900})


async def test_the_ticket_gives_the_node_only_this_connection(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    nc, other = await ready(client, auth_headers, priority=1), await ready(client, auth_headers, priority=2)
    t = await _ticket(client, auth_headers, ip)
    assert t["relay"]["url"] == "wss://relay.example.net:8443/relay/v1/rdp"
    cfg = {"username": "alice", "width": 1600, "height": 900}
    good = {"origin": "https://ipam.example.net", "config": cfg}
    assert (await other.redeem("rdp", t["ticket"], **good)).status_code == 403     # 不是發給它的
    assert (await nc.redeem("vnc", t["ticket"], **good)).status_code == 403        # 種類不對
    r = await nc.redeem("rdp", t["ticket"], **good)                               # 上面兩次都沒有用掉它
    assert r.status_code == 200, r.text
    spec = r.json()
    assert spec["host"] == "198.51.100.20"
    assert spec["port"] == 3389
    assert spec["password_from_browser"] is True
    assert spec["params"]["password"] == ""
    assert spec["params"]["username"] == "alice"
    assert (await nc.redeem("rdp", t["ticket"], **good)).status_code == 403        # 單次


async def test_the_ticket_is_bound_to_the_page_it_was_given_to(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers)
    t = await _ticket(client, auth_headers, ip)
    r = await nc.redeem("rdp", t["ticket"], origin="https://evil.example.org", config={"username": "a"})
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "relay_ticket_invalid"


async def test_a_typed_password_never_reaches_the_server(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers)
    t = await _ticket(client, auth_headers, ip)
    r = await nc.redeem("rdp", t["ticket"], origin="https://ipam.example.net", config={"username": "a", "password": "p"})
    assert r.status_code == 422


async def test_a_session_is_audited_with_the_node_and_the_browser_address(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers)
    sid = (await _open(client, auth_headers, nc, ip)).json()["session_id"]
    assert (await nc.beat([(sid, "connecting")])).json()["stop"] == []
    await nc.beat([(sid, "active")])
    await nc.beat([(sid, "active")])                                             # 只記一次
    r = await client.post("/api/v1/relay-node/end", headers=nc.headers, json={
        "id": sid, "reason": "closed", "stats": {"bytes_to_browser": 5_000_000_000, "junk": "x"}})
    assert r.status_code == 200
    rows = (await db_session.execute(select(AuditLog).where(
        AuditLog.action.in_(("rdp.session_open", "rdp.session_close"))).order_by(AuditLog.id))).scalars().all()
    assert [a.action for a in rows] == ["rdp.session_open", "rdp.session_close"]
    assert str(rows[0].actor_ip) == "198.51.100.77"
    assert rows[0].diff["relay_node"].startswith("relay-")
    assert rows[0].diff["username"] == "alice"
    assert rows[1].diff["stats"] == {"bytes_to_browser": 5_000_000_000}


def _stop(sid: str, reason: str) -> list[dict]:
    return [{"id": sid, "reason": reason, "shown": None, "resumable": False}]


async def test_losing_permission_ends_the_session_at_the_next_report(client, auth_headers, db_session, admin_user) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers)
    sid = (await _open(client, auth_headers, nc, ip)).json()["session_id"]
    await nc.beat([(sid, "active")])
    admin_user.is_active = False
    await db_session.commit()
    assert (await nc.beat([(sid, "active")])).json()["stop"] == _stop(sid, "account_inactive")


async def test_an_administrator_can_end_a_session(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers)
    sid = (await _open(client, auth_headers, nc, ip)).json()["session_id"]
    listed = (await client.get("/api/v1/relay-nodes/sessions", headers=auth_headers)).json()
    assert [s["id"] for s in listed] == [sid]
    assert listed[0]["client_ip"] == "198.51.100.77"
    assert (await client.post(f"/api/v1/relay-nodes/sessions/{sid}/stop", headers=auth_headers)).status_code == 202
    assert (await nc.beat([(sid, "active")])).json()["stop"] == _stop(sid, "admin")


async def test_a_silent_node_loses_its_sessions_and_is_reported_once(client, auth_headers, db_session, admin_user) -> None:
    ip, admin_id = await _ip(db_session), admin_user.id
    nc = await ready(client, auth_headers)
    sid = (await _open(client, auth_headers, nc, ip)).json()["session_id"]
    await nc.beat([(sid, "active")])
    old = datetime.now(UTC) - timedelta(seconds=120)
    await db_session.execute(update(RelaySession).values(last_beat_at=old))
    await db_session.execute(update(RelayNode).values(last_seen_at=old))
    await db_session.commit()
    await N.sweep()
    await N.sweep()
    db_session.expire_all()
    row = await db_session.get(RelaySession, uuid.UUID(sid))
    assert (row.status, row.reason) == ("closed", "node_lost")
    notes = (await db_session.execute(select(Notification).where(Notification.user_id == admin_id))).scalars().all()
    assert [n.title_key for n in notes] == ["notif.relay_node_offline"]
    # 節點回來了：那條連線要它結束，之後再離線會再通知
    assert (await nc.beat([(sid, "active")])).json()["stop"] == _stop(sid, "lost")
    assert (await _node(db_session, nc)).offline_notified_at is None


async def test_an_address_the_node_made_up_does_no_harm(client, auth_headers, db_session) -> None:
    """節點回報的瀏覽器位址會寫進稽核（INET）：不是位址就會讓之後的收尾與刪除節點全部失敗；
    寫法跟資料庫讀回來的不同，稽核鏈就會被判成斷掉。"""
    from app.core.audit import verify_chain

    ip = await _ip(db_session)
    nc = await ready(client, auth_headers, max_sessions=5)
    for given, kept in (("x", None), ("2001:DB8::1", "2001:db8::1"), ("fe80::1%eth0", "fe80::1")):
        t = await _ticket(client, auth_headers, ip)
        r = await nc.redeem("rdp", t["ticket"], origin="https://ipam.example.net", client_ip=given,
                            config={"username": "alice"})
        assert r.status_code == 200, r.text
        row = await db_session.get(RelaySession, uuid.UUID(r.json()["session_id"]))
        assert row.client_ip == kept
        await nc.beat([(str(row.id), "active")])
    assert (await client.delete(f"/api/v1/relay-nodes/{nc.id}", headers=auth_headers)).status_code == 204
    db_session.expire_all()
    assert (await verify_chain(db_session))[0] is True


async def test_one_session_that_cannot_be_closed_does_not_stop_the_others(client, auth_headers, db_session, monkeypatch) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers, max_sessions=5)
    a, b = [(await _open(client, auth_headers, nc, ip)).json()["session_id"] for _ in range(2)]
    await db_session.execute(update(RelaySession).values(last_beat_at=datetime.now(UTC) - timedelta(seconds=120)))
    await db_session.commit()
    real = N.close

    async def close(s, row, reason, **kw):
        if str(row.id) == min(a, b):
            raise RuntimeError("broken row")
        await real(s, row, reason, **kw)

    monkeypatch.setattr(N, "close", close)
    await N.sweep()
    db_session.expire_all()
    left = {str(r.id): r.status for r in (await db_session.execute(select(RelaySession))).scalars()}
    assert left == {min(a, b): "connecting", max(a, b): "failed"}


async def test_a_ticket_is_worth_nothing_after_the_node_was_disabled(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers)
    t = await _ticket(client, auth_headers, ip)
    assert (await client.patch(f"/api/v1/relay-nodes/{nc.id}", headers=auth_headers, json={"enabled": False})).status_code == 200
    r = await nc.redeem("rdp", t["ticket"], origin="https://ipam.example.net", config={"username": "alice"})
    assert (r.status_code, r.json()["detail"]["code"]) == (403, "relay_ticket_invalid")


async def test_the_limit_also_holds_when_tickets_were_given_earlier(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers, max_sessions=1)
    a, b = await _ticket(client, auth_headers, ip), await _ticket(client, auth_headers, ip)
    kw = {"origin": "https://ipam.example.net", "config": {"username": "x"}}
    assert (await nc.redeem("rdp", a["ticket"], **kw)).status_code == 200
    r = await nc.redeem("rdp", b["ticket"], **kw)
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "relay_node_full"


async def test_deleting_a_node_revokes_its_key_and_closes_its_sessions(client, auth_headers, db_session) -> None:
    ip = await _ip(db_session)
    nc = await ready(client, auth_headers)
    sid = (await _open(client, auth_headers, nc, ip)).json()["session_id"]
    assert (await client.delete(f"/api/v1/relay-nodes/{nc.id}", headers=auth_headers)).status_code == 204
    assert (await nc.beat()).status_code == 401
    row = await db_session.get(RelaySession, uuid.UUID(sid))
    assert row.reason == "node_deleted"
    assert row.node_id is None
    assert row.node_name


# ── 憑證 ──

async def test_a_node_gets_only_the_certificate_assigned_to_it(client, auth_headers, db_session) -> None:
    from app.core.security import encrypt_secret
    from app.models.certificate import Certificate, CertVersion
    pem, key = make_cert()
    fp = N.cert_facts(pem)["fingerprint"]
    cert = Certificate(name=f"c-{uuid.uuid4().hex[:6]}")
    db_session.add(cert)
    await db_session.flush()
    enc, nonce = encrypt_secret(key, aad=f"cert_version:{cert.id}:{fp}".encode())
    db_session.add(CertVersion(certificate_id=cert.id, fingerprint_sha256=fp, not_after=datetime.now(UTC) + timedelta(days=60),
                               cert_pem=pem, key_enc=enc, key_nonce=nonce, is_current=True))
    await db_session.commit()
    nc = await register(client, auth_headers, certificate_id=str(cert.id))
    other = await register(client, auth_headers)
    assert (await nc.beat()).json()["config"]["certificate"] == fp
    got = (await client.get("/api/v1/relay-node/certificate", headers=nc.headers)).json()
    assert got["key_pem"] == key
    assert got["chain_pem"].startswith("-----BEGIN CERTIFICATE")
    assert (await client.get("/api/v1/relay-node/certificate", headers=other.headers)).status_code == 404
    assert (await client.get("/api/v1/relay-node/certificate")).status_code == 401
    logged = (await db_session.execute(select(AuditLog).where(AuditLog.action == "cert_bundle_download"))).scalars().all()
    assert len(logged) == 1


async def test_the_fallback_setting_is_kept(client, auth_headers, db_session) -> None:
    await client.put("/api/v1/relay-nodes/settings", headers=auth_headers, json={"fallback": "refuse"})
    assert (await client.get("/api/v1/relay-nodes", headers=auth_headers)).json()["settings"] == {"fallback": "refuse"}
    assert (await db_session.get(SystemSetting, N.SETTINGS_KEY)).value == {"fallback": "refuse"}
