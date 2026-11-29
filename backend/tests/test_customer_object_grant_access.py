"""GitHub issue #61：被授予物件層級授權（單位）的使用者看不到「單位」頁。

後端 /customers 早就照物件授權過濾，擋人的是前端：選單只在 is_admin 時出現、路由 meta.admin 把人送回首頁。
/me 多回 visible_types（看得到哪些物件類型），前端照它決定選單與能不能進頁面；能做什麼仍由後端逐筆把關。
"""
from __future__ import annotations

import uuid

import pytest

from app.models.customer import Customer
from app.models.permission import Permission

pytestmark = pytest.mark.anyio


async def _user(db, *, admin: bool = False):
    from app.core.security import hash_password
    from app.models.user import User
    from app.services.auth import issue_access_token
    u = User(username=f"u-{uuid.uuid4().hex[:6]}", email=f"u-{uuid.uuid4().hex[:6]}@test.local", display_name="u",
             password_hash=hash_password("TestPassword2026!"), auth_provider="local", is_active=True, is_admin=admin)
    db.add(u)
    await db.commit()
    return u, {"Authorization": f"Bearer {issue_access_token(u)}"}


async def test_me_lists_customer_as_visible_for_a_customer_grant(client, db_session) -> None:
    mine = Customer(name=f"c-mine-{uuid.uuid4().hex[:4]}")
    other = Customer(name=f"c-other-{uuid.uuid4().hex[:4]}")
    db_session.add_all([mine, other])
    await db_session.flush()
    u, h = await _user(db_session)
    db_session.add(Permission(object_type="customer", object_id=mine.id, principal_type="user",
                              principal_id=u.id, level="write"))
    await db_session.commit()

    me = (await client.get("/api/v1/auth/me", headers=h)).json()
    assert "customer" in me["visible_types"]
    assert "subnet" not in me["visible_types"]

    r = await client.get("/api/v1/customers", headers=h)
    assert r.status_code == 200
    assert [c["name"] for c in r.json()["items"]] == [mine.name]
    assert (await client.get(f"/api/v1/customers/{mine.id}", headers=h)).status_code == 200
    assert (await client.get(f"/api/v1/customers/{other.id}", headers=h)).status_code in (403, 404)
    r = await client.patch(f"/api/v1/customers/{mine.id}", headers=h, json={"description": "updated by grantee"})
    assert r.status_code == 200


async def test_user_without_grants_sees_no_types_and_admin_sees_all(client, db_session) -> None:
    _u, h = await _user(db_session)
    assert (await client.get("/api/v1/auth/me", headers=h)).json()["visible_types"] == []
    _a, ha = await _user(db_session, admin=True)
    assert "customer" in (await client.get("/api/v1/auth/me", headers=ha)).json()["visible_types"]
