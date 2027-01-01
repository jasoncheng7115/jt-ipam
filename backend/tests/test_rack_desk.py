"""辦公桌（kind＝desk）：沒有機櫃的公司，主機放在辦公桌上或桌下的地板（使用者 2026-12-31）。

固定兩層：第 1 層＝桌下的地板、第 2 層＝桌面。桌面離地高度可以改（升降桌），放在上面的裝置跟著桌面走。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

PX = 250.0 / 482.6
UTILS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "utils"
DEV = [{"name": "nas", "type": "storage", "u_position": 2, "u_size": 1, "rack_slot": 0, "rack_slot_span": 12, "rack_vslot": 0, "rack_vslot_span": 20},
       {"name": "ups", "type": "ups", "u_position": 1, "u_size": 1, "rack_slot": 20, "rack_slot_span": 8, "rack_vslot": 0, "rack_vslot_span": 15}]


def test_a_desk_has_two_levels_and_no_rack_units() -> None:
    from app.services.rack import (
        RACK_KINDS,
        has_open_top,
        placeable_levels,
        rack_defaults,
        rack_side_px,
        uses_rack_units,
    )
    assert "desk" in RACK_KINDS
    assert not uses_rack_units("desk")
    assert not has_open_top("desk") and placeable_levels("desk", 2) == 2, "桌面就是第 2 層，上面沒有第三個位置"
    assert rack_defaults("desk") == (1400.0, 730.0)
    assert rack_side_px("desk", 1400) == 0.0


def test_the_space_below_follows_the_desk_height() -> None:
    from app.services.rack import DESK_TOP_SPACE_MM, level_heights_mm
    assert level_heights_mm("desk", None, None, 2) == [705.0, DESK_TOP_SPACE_MM], "730 − 桌面 25mm"
    assert level_heights_mm("desk", 1250, None, 2) == [1225.0, DESK_TOP_SPACE_MM], "升高桌子只有桌下變高"
    assert level_heights_mm("desk", 1250, [100, 100], 2) == [1225.0, DESK_TOP_SPACE_MM], "逐層高度不適用辦公桌"
    assert level_heights_mm("desk", 1250, None, 2, board_mm=40) == [1210.0, DESK_TOP_SPACE_MM]


def test_a_desk_is_drawn_to_scale_over_the_whole_width_range() -> None:
    from app.services.rack import level_boards_px, level_render_px
    for width in (800, 1400, 2000):
        w, rows = level_render_px("desk", width, 1300, None, 2)
        assert abs(w - width * PX) < 0.01, "寬的桌子不能被夾住，不然桌上的設備會變寬"
        assert abs(rows[0] - 1275 * PX) < 0.01
        assert abs(rows[1] - 600 * PX) < 0.01
    assert level_boards_px("desk", 2, 12.0) == (0.0, [12.0, 0.0]), "桌面在兩層中間；地板沒有板"


def test_twelve_finishes_top_and_frame() -> None:
    from app.services.rack import FINISHES, normalize_finish
    from app.services.rack_svg import FINISH_COLORS
    want = {f"{t}_{f}" for t in ("light", "walnut", "white", "black") for f in ("white", "black", "gray")}
    assert set(FINISHES["desk"]) == want == set(FINISH_COLORS["desk"])
    assert normalize_finish("desk", None) == "light_white"
    assert all(len(f) <= 16 for f in want), "欄位是 varchar(16)"


# ─────────────────── 圖形：後端與前端同一份算式 ───────────────────

CASES = [(1400, 620, "adjustable", "front", True), (1400, 1250, "adjustable", "front", False), (1400, 1250, "adjustable", "rear", True),
         (800, 600, "adjustable", "rear", False), (2000, 1300, None, "front", False), (1400, 730, "fixed", "rear", False), (1400, 730, "fixed", "front", True)]


def _shapes(w: float, h: float, legs: str | None, face: str, casters: bool = False) -> list[dict[str, Any]]:
    from app.services.rack_desk import desk_shapes
    from app.services.rack_svg import FINISH_COLORS
    return desk_shapes(w, h, 25, legs, FINISH_COLORS["desk"]["light_white"], face, casters)


def test_shapes_match_the_frontend_fixture() -> None:
    """畫面、匯出、接線圖用 deskFrame.ts，嵌入的 SVG 用 rack_desk.py；兩邊都對同一份檔案。"""
    want = json.loads((UTILS / "__tests__" / "deskShapes.json").read_text(encoding="utf-8"))
    got = [{"case": list(c), "shapes": [{**s, **{k: round(s[k], 3) for k in "xywhr"}} for s in _shapes(*c)]} for c in CASES]
    assert got == want


def test_raising_the_desk_only_slides_the_inner_tubes_out() -> None:
    def tubes(h: int) -> list[float]:
        return sorted(round(s["h"]) for s in _shapes(1400, h, "adjustable", "front") if s["k"] == "desk-tube" and s["x"] < 700)
    low, high = tubes(620), tubes(1250)
    assert max(low) == 390 and 390 in high, "外管長度固定"
    assert sum(high) - sum(low) == pytest.approx(630, abs=3), "多出來的高度全部由內管與中管伸出來"


@pytest.mark.parametrize(("w", "h"), [(800, 600), (800, 1300), (2000, 600), (2000, 1300)])
@pytest.mark.parametrize("casters", [False, True])
@pytest.mark.parametrize("legs", ["fixed", "adjustable"])
def test_nothing_sticks_out_of_the_desk(w: int, h: int, legs: str, casters: bool) -> None:
    for face in ("front", "rear"):
        for s in _shapes(w, h, legs, face, casters):
            assert s["x"] >= 0 and s["x"] + s["w"] <= w + 0.01, s
            assert s["y"] >= 0 and s["y"] + s["h"] <= h + 3.01, s


@pytest.mark.parametrize("legs", ["fixed", "adjustable"])
def test_casters_are_optional_and_the_desk_still_stands_on_the_floor(legs: str) -> None:
    """不是每張辦公桌都有輪子（使用者 2027-01-01）；沒有輪子就是腳墊，兩種都要碰到地板、桌面高度一樣。"""
    for casters, has, no in ((True, "desk-wheel", "desk-glide"), (False, "desk-glide", "desk-wheel")):
        s = _shapes(1400, 730, legs, "front", casters)
        assert no not in {q["k"] for q in s}
        assert max(q["y"] + q["h"] for q in s if q["k"] == has) == 730
        assert next(q for q in s if q["k"] == "desk-top")["y"] == 0


def test_front_has_the_hand_control_and_rear_has_the_cable_tray() -> None:
    def kinds(legs: str, face: str) -> set[str]:
        return {s["k"] for s in _shapes(1400, 730, legs, face)}
    assert "desk-control" in kinds("adjustable", "front")
    assert "desk-tray" not in kinds("adjustable", "front")
    assert "desk-tray" in kinds("adjustable", "rear")
    assert "desk-control" not in kinds("adjustable", "rear")
    assert "desk-control" not in kinds("fixed", "front")
    assert "desk-tube" not in kinds("fixed", "front")


def test_embed_svg_draws_the_desk() -> None:
    from app.services.rack_svg import FINISH_COLORS, build_rack_svg
    svg = build_rack_svg("D", 2, DEV, kind="desk", width_mm=1400, row_height_mm=730, finish="walnut_black", leg_type="adjustable")
    assert "desk-wheel" not in svg
    assert build_rack_svg("D", 2, DEV, kind="desk", width_mm=1400, row_height_mm=730, casters=True).count('class="desk-wheel"') == 4
    assert svg.count('class="desk-tube"') == 6
    assert 'class="desk-control"' in svg
    assert FINISH_COLORS["desk"]["walnut_black"]["wood"] in svg
    assert ">桌面</text>" in svg
    assert ">桌下</text>" in svg
    assert ">1</text>" not in svg
    assert "D (辦公桌)" in svg, "標題不寫層數"
    top = re.search(r'class="desk-top" x="[\d.]+" y="([\d.]+)"', svg)
    nas = re.search(r'y="([\d.]+)" width="[\d.]+" height="([\d.]+)" fill="rgba\(245', svg)
    assert top
    assert nas
    assert float(nas[1]) + float(nas[2]) == pytest.approx(float(top[1]), abs=1.1), "站在桌面上"


# ─────────────────── API ───────────────────


async def _create(client: Any, headers: Any, status: int = 201, **body: Any) -> Any:
    r = await client.post("/api/v1/racks", headers=headers, json={"name": "DESK", "kind": "desk", **body})
    assert r.status_code == status, r.text
    return r.json()


async def _patch(client: Any, headers: Any, rack: Any, status: int = 200, **body: Any) -> Any:
    r = await client.patch(f"/api/v1/racks/{rack['id']}", headers=headers, json=body)
    assert r.status_code == status, r.text
    return r.json()


@pytest.mark.anyio
async def test_create_and_read_back(client: Any, auth_headers: Any) -> None:
    d = await _create(client, auth_headers, leg_type="adjustable", casters=True, row_height_mm=1100, finish="white_black")
    assert (d["u_height"], d["leg_type"], d["row_height_mm"]) == (2, "adjustable", 1100), "沒給層數就是兩層"
    g = (await client.get(f"/api/v1/racks/{d['id']}/diagram", headers=auth_headers)).json()
    assert (g["leg_type"], g["casters"], g["finish"], g["open_top"], g["render_floor_px"]) == ("adjustable", True, "white_black", False, 0.0)
    assert g["render_width_px"] == pytest.approx(1400 * PX)
    assert len(g["render_row_px_list"]) == 2
    plain = await _create(client, auth_headers)
    p = (await client.get(f"/api/v1/racks/{plain['id']}/diagram", headers=auth_headers)).json()
    assert (p["leg_type"], p["casters"]) == ("fixed", False)


@pytest.mark.anyio
@pytest.mark.parametrize(("body", "code"), [
    ({"u_height": 3}, "rack_desk_levels"), ({"row_height_mm": 500}, "rack_desk_height_range"),
    ({"width_mm": 700}, "rack_desk_width_range"), ({"kind": "shelf", "row_height_mm": 1200}, "rack_row_height_max"),
])
async def test_limits(client: Any, auth_headers: Any, body: dict[str, Any], code: str) -> None:
    assert (await _create(client, auth_headers, 422, **body))["detail"]["code"] == code


@pytest.mark.anyio
async def test_devices_stand_on_or_below_the_desk(client: Any, auth_headers: Any) -> None:
    d = await _create(client, auth_headers)

    async def put(status: int, **body: Any) -> Any:
        r = await client.post("/api/v1/devices", headers=auth_headers, json={"type": "server", "rack_id": d["id"], "u_size": 1, **body})
        assert r.status_code == status, r.text
        return r.json()
    await put(201, name="a", u_position=2, rack_slot=0, rack_slot_span=20)
    await put(201, name="b", u_position=2, rack_slot=20, rack_slot_span=20)
    await put(201, name="c", u_position=1, rack_slot=0, rack_slot_span=20)
    assert (await put(409, name="d", u_position=2, rack_slot=10, rack_slot_span=20))["detail"]["code"] == "rack_desk_overlap"
    for bad in ({"u_position": 3}, {"u_position": 1, "u_size": 2}):
        assert (await put(409, name="e", **bad))["detail"]["code"] == "rack_desk_position"


@pytest.mark.anyio
async def test_changing_the_height_keeps_the_size_of_devices_below(client: Any, auth_headers: Any, db_session: Any) -> None:
    """層內的高度存成 60 分之幾：桌子升高而比例不變的話，桌下的主機會跟著變高。"""
    from app.models.device import Device
    d = await _create(client, auth_headers, row_height_mm=625, leg_type="adjustable")
    for name, pos, at, span in (("low", 1, 0, 40), ("stacked", 1, 40, 10), ("full", 1, 0, 60), ("top", 2, 0, 30)):
        db_session.add(Device(name=name, type="server", rack_id=d["id"], u_position=pos, u_size=1, rack_slot=0, rack_slot_span=10,
                              rack_vslot=at, rack_vslot_span=span, rack_face="rear" if name == "full" else "front"))
    await db_session.commit()
    await _patch(client, auth_headers, d, row_height_mm=1225)

    async def spans() -> dict[str, tuple[int, int]]:
        g = (await client.get(f"/api/v1/racks/{d['id']}/diagram", headers=auth_headers)).json()
        return {x["name"]: (x["rack_vslot"], x["rack_vslot_span"]) for x in g["devices"]}
    assert await spans() == {"low": (0, 20), "stacked": (20, 5), "full": (0, 60), "top": (0, 30)}
    await _patch(client, auth_headers, d, row_height_mm=625)
    assert await spans() == {"low": (0, 40), "stacked": (40, 10), "full": (0, 60), "top": (0, 30)}


@pytest.mark.anyio
async def test_levels_of_a_desk_cannot_be_inserted_removed_or_reordered(client: Any, auth_headers: Any) -> None:
    d = await _create(client, auth_headers)
    r = await client.post(f"/api/v1/racks/{d['id']}/levels", headers=auth_headers, json={"op": "insert", "at": 1, "dry_run": True})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "rack_desk_levels"
    assert (await _patch(client, auth_headers, d, 409, level_order=[2, 1]))["detail"]["code"] == "rack_desk_levels"
    assert (await _patch(client, auth_headers, d, 422, u_height=5))["detail"]["code"] == "rack_desk_levels"


@pytest.mark.anyio
async def test_switching_kinds_drops_sizes_that_do_not_fit(client: Any, auth_headers: Any, db_session: Any) -> None:
    from app.models.device import Device
    s = await _create(client, auth_headers, kind="shelf", u_height=5, row_height_mm=350, width_mm=600)
    out = await _patch(client, auth_headers, s, kind="desk")
    assert (out["u_height"], out["row_height_mm"], out["width_mm"]) == (2, None, None), "350 與 600 不在辦公桌的範圍，改用預設"
    await _patch(client, auth_headers, s, row_height_mm=1200, leg_type="adjustable", casters=True)
    out = await _patch(client, auth_headers, s, kind="shelf")
    assert (out["row_height_mm"], out["leg_type"], out["casters"]) == (None, None, None)
    full = await _create(client, auth_headers, kind="shelf", u_height=5)
    db_session.add(Device(name="high", type="server", rack_id=full["id"], u_position=4, u_size=1))
    await db_session.commit()
    err = (await _patch(client, auth_headers, full, 409, kind="desk"))["detail"]
    assert err["code"] == "rack_desk_shrink_blocked"
    assert "high" in err["params"]["devices"]


@pytest.mark.anyio
async def test_free_space_search_leaves_desks_out(client: Any, auth_headers: Any) -> None:
    await _create(client, auth_headers)
    r = await client.post("/api/v1/racks/find-space", headers=auth_headers, json={"u_size": 1})
    assert r.status_code == 200, r.text
    assert "DESK" not in r.text


@pytest.mark.anyio
async def test_ai_tools_name_the_position(client: Any, auth_headers: Any, db_session: Any, admin_user: Any) -> None:
    from app.mcp.tools import get_device, list_devices, list_racks
    d = await _create(client, auth_headers, leg_type="adjustable", row_height_mm=1100)
    made = (await client.post("/api/v1/devices", headers=auth_headers, json={
        "name": "nas", "type": "server", "rack_id": d["id"], "u_position": 2, "u_size": 1})).json()
    rack = (await list_racks(db_session, user=admin_user))["racks"][0]
    assert (rack["leg_type"], rack["desk_height_mm"]) == ("adjustable", 1100)
    assert rack["row_names"] == {"1": "floor below the desk", "2": "desk top"}
    assert (await get_device(db_session, user=admin_user, device_id=made["id"]))["rack"]["row_name"] == "desk top"
    dev = next(x for x in (await list_devices(db_session, user=admin_user))["devices"] if x["name"] == "nas")
    assert dev["rack_row_name"] == "desk top"
