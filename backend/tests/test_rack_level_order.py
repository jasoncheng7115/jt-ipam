"""重排層架的層：裝置跟著原本那一層走（使用者 2026-12-29）。

由來：9 層的層架要在最下面加一層。加層只會加在最上面，把新的一層拖到最下面之後，原本第 1～9 層的裝置
要變成第 2～10 層 —— 實際上沒有人動過它們。放在「頂」（最上面那片板的上面）的要留在頂上。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from app.models.device import Device
from app.models.location import Rack

pytestmark = pytest.mark.anyio
MM = [110, 120, 130]


@pytest.fixture
async def shelf(db_session: Any) -> SimpleNamespace:
    r = Rack(name="S", kind="wood_shelf", u_height=3, level_heights=list(MM))
    db_session.add(r)
    await db_session.flush()
    for name, pos, size in (("one", 1, 1), ("three", 3, 1), ("top", 4, 1)):
        db_session.add(Device(name=name, type="server", rack_id=r.id, u_position=pos, u_size=size))
    await db_session.commit()
    return SimpleNamespace(id=r.id)


async def _patch(client: Any, headers: Any, rack: Any, status: int = 200, **body: Any) -> Any:
    r = await client.patch(f"/api/v1/racks/{rack.id}", headers=headers, json=body)
    assert r.status_code == status, r.text
    return r.json()


async def _where(session: Any, rack: Any) -> dict[str, int]:
    from sqlalchemy import select
    session.expire_all()
    return {n: p for n, p in (await session.execute(
        select(Device.name, Device.u_position).where(Device.rack_id == rack.id))).all()}


async def test_a_new_level_at_the_bottom_moves_every_device_up(client: Any, auth_headers: Any, db_session: Any, shelf: Any) -> None:
    out = await _patch(client, auth_headers, shelf, u_height=4, level_heights=[300, *MM], level_order=[None, 1, 2, 3])
    assert out["u_height"] == 4
    assert out["level_heights"] == [300, *MM]
    assert await _where(db_session, shelf) == {"one": 2, "three": 4, "top": 5}


async def test_a_new_level_on_top_keeps_devices_and_the_open_top(client: Any, auth_headers: Any, db_session: Any, shelf: Any) -> None:
    await _patch(client, auth_headers, shelf, u_height=4, level_heights=[*MM, 90], level_order=[1, 2, 3, None])
    assert await _where(db_session, shelf) == {"one": 1, "three": 3, "top": 5}, "頂上的要留在頂上，不可以掉進新的那一層"


async def test_swapping_levels(client: Any, auth_headers: Any, db_session: Any, shelf: Any) -> None:
    out = await _patch(client, auth_headers, shelf, level_order=[3, 2, 1])
    assert out["level_heights"] == [130, 120, 110], "沒另外給層高時，層高跟著層走"
    assert await _where(db_session, shelf) == {"one": 3, "three": 1, "top": 4}


async def test_a_dropped_level_must_be_empty(client: Any, auth_headers: Any, db_session: Any, shelf: Any) -> None:
    r = await _patch(client, auth_headers, shelf, 409, u_height=2, level_order=[1, 2])
    assert r["detail"]["code"] == "rack_level_blocked"
    assert r["detail"]["params"]["names"] == "three"
    assert await _where(db_session, shelf) == {"one": 1, "three": 3, "top": 4}, "擋下來就要什麼都沒變"
    # 第 2 層是空的：拿掉之後上面的往下
    await _patch(client, auth_headers, shelf, u_height=2, level_order=[1, 3])
    assert await _where(db_session, shelf) == {"one": 1, "three": 2, "top": 3}


async def test_a_device_over_several_levels_is_not_torn_apart(client: Any, auth_headers: Any, db_session: Any) -> None:
    r = Rack(name="T", kind="wood_shelf", u_height=4)
    db_session.add(r)
    await db_session.flush()
    db_session.add(Device(name="tall", type="server", rack_id=r.id, u_position=1, u_size=2))
    await db_session.commit()
    rack = SimpleNamespace(id=r.id)
    for order in ([1, 3, 2, 4], [2, 1, 3, 4]):
        out = await _patch(client, auth_headers, rack, 409, level_order=order)
        assert out["detail"]["code"] == "rack_level_split", order
    await _patch(client, auth_headers, rack, level_order=[3, 4, 1, 2])
    assert await _where(db_session, rack) == {"tall": 3}


async def test_reservations_move_with_their_level(client: Any, auth_headers: Any, db_session: Any, shelf: Any) -> None:
    from app.models.rack_reservation import RackReservation
    res = RackReservation(rack_id=shelf.id, name="hold", u_position=2, u_size=1,
                          expires_at=datetime.now(UTC) + timedelta(days=30))
    db_session.add(res)
    await db_session.commit()
    rid = res.id
    await _patch(client, auth_headers, shelf, u_height=4, level_order=[None, 1, 2, 3])
    db_session.expire_all()
    assert (await db_session.get(RackReservation, rid)).u_position == 3


@pytest.mark.parametrize("order", [[1, 2], [1, 1, 2], [1, 2, 4], [0, 1, 2]])
async def test_a_wrong_order_is_refused(client: Any, auth_headers: Any, db_session: Any, shelf: Any, order: list[int]) -> None:
    r = await client.patch(f"/api/v1/racks/{shelf.id}", headers=auth_headers, json={"level_order": order})
    assert r.status_code == 422, r.text
    assert await _where(db_session, shelf) == {"one": 1, "three": 3, "top": 4}
