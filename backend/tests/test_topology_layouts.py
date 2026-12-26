"""拓樸圖的儲存版面與預設（客戶 2026-12-16；使用者：「每個人跟全站兩種都要」）。

- 個人版面：只有本人看得到、改得到、刪得到。
- 全站版面：大家看得到；只有管理員能建立、修改、刪除，也只有管理員能設全站預設。
- 預設：開頁面時先用自己的預設，沒有才用全站預設。
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models.audit import AuditLog

pytestmark = pytest.mark.anyio
BASE = "/api/v1/topology/layouts"
POS = {"dev-a": [10.5, -20], "subnet:abc": [300, 40]}


async def _user_headers(s, *, admin: bool) -> dict:
    from app.core.security import hash_password
    from app.models.user import User
    from app.services.auth import issue_access_token
    u = User(username=f"u-{uuid.uuid4().hex[:6]}", email=f"u-{uuid.uuid4().hex[:6]}@test.local", display_name="u",
             password_hash=hash_password("TestPassword2026!"), auth_provider="local", is_active=True, is_admin=admin)
    s.add(u)
    await s.commit()
    return {"Authorization": f"Bearer {issue_access_token(u)}"}


async def _viewer(s) -> dict:
    """看得到東西的一般帳號（唯讀檢視者：全域讀取，過得了 forbid_zero_visibility）。"""
    from app.core.security import hash_password
    from app.models.permission import Permission
    from app.models.user import User
    from app.services.auth import issue_access_token
    u = User(username=f"v-{uuid.uuid4().hex[:6]}", email=f"v-{uuid.uuid4().hex[:6]}@test.local", display_name="v",
             password_hash=hash_password("TestPassword2026!"), auth_provider="local", is_active=True, is_admin=False)
    s.add(u)
    await s.flush()
    s.add_all([Permission(object_type=t, object_id=None, principal_type="user", principal_id=u.id, level="read")
               for t in ("infra", "subnet")])
    await s.commit()
    return {"Authorization": f"Bearer {issue_access_token(u)}"}


async def test_personal_layouts_are_private(client, db_session) -> None:
    alice, bob = await _viewer(db_session), await _viewer(db_session)
    r = await client.post(BASE, headers=alice, json={"name": "我的", "view": "l3", "positions": POS})
    assert r.status_code == 201, r.text
    lid = r.json()["id"]
    assert r.json()["shared"] is False and r.json()["mine"] is True
    assert [i["id"] for i in (await client.get(BASE, headers=alice, params={"view": "l3"})).json()["items"]] == [lid]
    assert (await client.get(BASE, headers=bob, params={"view": "l3"})).json()["items"] == []
    assert (await client.get(f"{BASE}/{lid}", headers=bob)).status_code == 404
    assert (await client.put(f"{BASE}/{lid}", headers=bob, json={"name": "x"})).status_code == 404
    assert (await client.delete(f"{BASE}/{lid}", headers=bob)).status_code == 404
    # 另一種檢視方式的清單是分開的
    assert (await client.get(BASE, headers=alice, params={"view": "l2"})).json()["items"] == []
    got = (await client.get(f"{BASE}/{lid}", headers=alice)).json()
    assert got["positions"] == POS


async def test_only_admins_manage_site_layouts_and_the_site_default(client, auth_headers, db_session) -> None:
    viewer = await _viewer(db_session)
    r = await client.post(BASE, headers=viewer, json={"name": "全站", "view": "l3", "positions": POS, "shared": True})
    assert r.status_code == 403
    r = await client.post(BASE, headers=auth_headers, json={"name": "全站", "view": "l3", "positions": POS,
                                                            "shared": True})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    items = (await client.get(BASE, headers=viewer, params={"view": "l3"})).json()["items"]
    assert [(i["id"], i["shared"], i["mine"]) for i in items] == [(sid, True, False)]
    assert (await client.put(f"{BASE}/{sid}", headers=viewer, json={"positions": POS})).status_code == 403
    assert (await client.delete(f"{BASE}/{sid}", headers=viewer)).status_code == 403
    r = await client.put(f"{BASE}/default", headers=viewer, json={"view": "l3", "layout_id": sid, "scope": "site"})
    assert r.status_code == 403
    r = await client.put(f"{BASE}/default", headers=auth_headers, json={"view": "l3", "layout_id": sid, "scope": "site"})
    assert r.status_code == 200, r.text
    lst = (await client.get(BASE, headers=viewer, params={"view": "l3"})).json()
    assert (lst["site_default"], lst["my_default"], lst["effective"]) == (sid, None, sid)


async def test_my_default_wins_over_the_site_default(client, auth_headers, db_session) -> None:
    viewer = await _viewer(db_session)
    sid = (await client.post(BASE, headers=auth_headers, json={"name": "全站", "view": "l3", "positions": POS,
                                                               "shared": True})).json()["id"]
    await client.put(f"{BASE}/default", headers=auth_headers, json={"view": "l3", "layout_id": sid, "scope": "site"})
    mid = (await client.post(BASE, headers=viewer, json={"name": "我的", "view": "l3", "positions": POS})).json()["id"]
    # 個人預設可以是自己的或全站的版面，不能是別人的個人版面
    r = await client.put(f"{BASE}/default", headers=viewer, json={"view": "l3", "layout_id": mid, "scope": "me"})
    assert r.status_code == 200, r.text
    lst = (await client.get(BASE, headers=viewer, params={"view": "l3"})).json()
    assert (lst["my_default"], lst["site_default"], lst["effective"]) == (mid, sid, mid)
    other = await _viewer(db_session)
    r = await client.put(f"{BASE}/default", headers=other, json={"view": "l3", "layout_id": mid, "scope": "me"})
    assert r.status_code == 404
    # 清掉自己的預設 → 回到全站預設
    await client.put(f"{BASE}/default", headers=viewer, json={"view": "l3", "layout_id": None, "scope": "me"})
    assert (await client.get(BASE, headers=viewer, params={"view": "l3"})).json()["effective"] == sid
    # 刪掉版面，預設跟著消失
    await client.delete(f"{BASE}/{sid}", headers=auth_headers)
    assert (await client.get(BASE, headers=viewer, params={"view": "l3"})).json()["effective"] is None


async def test_site_default_must_be_a_site_layout_and_match_the_view(client, auth_headers, db_session) -> None:
    mine = (await client.post(BASE, headers=auth_headers, json={"name": "管理員自己的", "view": "l3",
                                                                "positions": POS})).json()["id"]
    r = await client.put(f"{BASE}/default", headers=auth_headers, json={"view": "l3", "layout_id": mine,
                                                                        "scope": "site"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "topology_layout_not_shared"
    r = await client.put(f"{BASE}/default", headers=auth_headers, json={"view": "l2", "layout_id": mine,
                                                                        "scope": "me"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "topology_layout_view_mismatch"


async def test_update_and_rename(client, db_session) -> None:
    v = await _viewer(db_session)
    lid = (await client.post(BASE, headers=v, json={"name": "a", "view": "switch", "positions": POS})).json()["id"]
    r = await client.put(f"{BASE}/{lid}", headers=v, json={"name": "b", "positions": {"dev-a": [1, 2]}})
    assert r.status_code == 200 and r.json()["name"] == "b"
    assert (await client.get(f"{BASE}/{lid}", headers=v)).json()["positions"] == {"dev-a": [1, 2]}


@pytest.mark.parametrize("body", [
    {"name": "x", "view": "nope", "positions": POS},
    {"name": "", "view": "l3", "positions": POS},
    {"name": "x" * 101, "view": "l3", "positions": POS},
    {"name": "x", "view": "l3", "positions": {"a": [1]}},
    {"name": "x", "view": "l3", "positions": {"a": ["1", 2]}},
    {"name": "x", "view": "l3", "positions": {"a": [1e12, 2]}},
    {"name": "x", "view": "l3", "positions": {"k" * 200: [1, 2]}},
])
async def test_bad_input_is_rejected(client, db_session, body) -> None:
    v = await _viewer(db_session)
    assert (await client.post(BASE, headers=v, json=body)).status_code == 422


async def test_too_many_nodes_is_rejected(client, db_session) -> None:
    v = await _viewer(db_session)
    big = {f"n{i}": [i, i] for i in range(20001)}
    assert (await client.post(BASE, headers=v, json={"name": "x", "view": "l3", "positions": big})).status_code == 422


async def test_per_user_limit(client, db_session, monkeypatch) -> None:
    from app.api.v1.endpoints import topology_layouts as ep
    monkeypatch.setattr(ep, "MAX_PER_OWNER", 2)
    v = await _viewer(db_session)
    for i in range(2):
        assert (await client.post(BASE, headers=v, json={"name": f"x{i}", "view": "l3", "positions": POS})
                ).status_code == 201
    r = await client.post(BASE, headers=v, json={"name": "x3", "view": "l3", "positions": POS})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "topology_layout_limit"


async def test_zero_visibility_account_is_refused(client, db_session) -> None:
    h = await _user_headers(db_session, admin=False)       # 沒有任何可見範圍
    assert (await client.get(BASE, headers=h, params={"view": "l3"})).status_code == 403
    assert (await client.post(BASE, headers=h, json={"name": "x", "view": "l3", "positions": POS})).status_code == 403


async def test_changes_are_audited(client, auth_headers, db_session) -> None:
    lid = (await client.post(BASE, headers=auth_headers, json={"name": "a", "view": "l3", "positions": POS,
                                                               "shared": True})).json()["id"]
    await client.put(f"{BASE}/{lid}", headers=auth_headers, json={"name": "b"})
    await client.put(f"{BASE}/default", headers=auth_headers, json={"view": "l3", "layout_id": lid, "scope": "site"})
    await client.delete(f"{BASE}/{lid}", headers=auth_headers)
    rows = (await db_session.execute(select(AuditLog).where(AuditLog.object_type == "topology_layout")
                                     .order_by(AuditLog.id))).scalars().all()
    assert [r.action for r in rows] == ["create", "update", "set_default", "delete"]
    assert rows[0].diff["shared"] is True and rows[0].diff["nodes"] == 2
