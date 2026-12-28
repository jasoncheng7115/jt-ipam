"""型號庫每週差異的自動審核：不合理的不收、留著原本的並記下原因。"""
from __future__ import annotations

from typing import Any

import pytest
from app.models.device_model import DeviceLibraryEntry, ModuleLibraryEntry
from app.services import device_library as lib
from app.services import device_library_extra as extra
from app.services import device_library_review as rv

from tests.test_device_library import SWITCH, FakeGitHub, _no_extra, gh  # noqa: F401

pytestmark = pytest.mark.anyio
SW1 = "device-types/Acme/sw1.yaml"


def _e(u: float = 1, ports: int = 0, power: int = 0, outlets: int = 0, sha: str = "1" * 40, **data: Any) -> dict[str, Any]:
    many = lambda n: [{"name": f"p{i}"} for i in range(n)]  # noqa: E731
    return {"slug": "acme-x", "blob_sha": sha, "u_height": u,
            "data": {"ports": many(ports), "power": many(power), "outlets": many(outlets), **data}}


@pytest.mark.parametrize(("old", "new", "codes"), [
    (_e(1), _e(2), []),                                        # 常見的更正
    (_e(2), _e(0), ["height"]),
    (_e(0), _e(1), ["height"]),
    (_e(2), _e(12), ["height"]),
    (_e(ports=48), _e(ports=52), []),
    (_e(ports=48), _e(), ["ports"]),
    (_e(ports=48), _e(ports=4), ["ports"]),
    (_e(ports=2), _e(ports=1), []),
    (_e(ports=8), _e(ports=200), ["ports"]),
    (_e(), _e(ports=48), []),                                  # 原本沒寫，補上的
    (_e(power=2), _e(), ["power"]),
    (_e(power=2), _e(power=1), []),
    (_e(power=2), _e(bays=[{"name": "PSU 1", "kind": "psu"}]), []),       # 改寫成可抽換的電源插槽
    (_e(power=2), _e(bays=[{"name": "PCIe 1", "kind": "pcie"}]), ["power"]),
    (_e(outlets=24), _e(outlets=2), ["outlets"]),
    (_e(weight_kg=8.0), _e(weight_kg=17.6), []),
    (_e(weight_kg=8.0), _e(weight_kg=8000.0), ["weight"]),
    (None, _e(1, ports=48, power=2), []),
    (None, _e(1.3), ["height"]),
    (None, _e(90), ["height"]),
    (None, _e(ports=700), ["ports"]),
    (None, _e(power=40), ["power"]),
])
def test_what_is_held_back(old: dict[str, Any] | None, new: dict[str, Any], codes: list[str]) -> None:
    assert [x["code"] for x in rv.review(new, old)] == codes


def test_accepted_by_hand(monkeypatch) -> None:
    before = rv.mark()
    monkeypatch.setattr(rv, "ACCEPTED", {("acme-x", "1" * 40)})
    assert rv.review(_e(0), _e(2)) == []
    assert rv.mark() != before


def test_the_bundled_library_passes() -> None:
    """門檻訂得太緊，全新安裝就會少掉正常的型號。"""
    body = lib.load_bundle(lib.BUNDLED.read_bytes())
    assert [e["slug"] for e in body["entries"] + body["modules"] if rv.implausible(e)] == []


def test_our_corrections_are_not_undone(monkeypatch) -> None:
    monkeypatch.setattr(extra, "FIXES", {("acme-x", "1" * 40): {"u_height": 2.0, "power": [{"name": "p0"}]}})
    old = _e(2, power=1)
    assert [x["code"] for x in rv.review(_e(1, power=1, sha="2" * 40), old)] == ["correction"]
    assert rv.review(_e(2, power=1, sha="2" * 40), old) == []      # 上游改成跟我們一樣


def _break(gh: FakeGitHub, commit: str = "c") -> None:  # noqa: F811
    gh.commit = commit * 40
    gh.files[SW1] = SWITCH.format(n=1).replace("u_height: 1", "u_height: 0").encode()


async def _get(s, slug: str = "acme-switch-1") -> DeviceLibraryEntry | None:
    return await s.get(DeviceLibraryEntry, slug, populate_existing=True)


async def test_held_model_keeps_the_installed_data_and_is_listed(gh, db_session) -> None:  # noqa: F811
    await lib.check_and_update(db_session)
    _break(gh)
    gh.put(2, "comments: fine\n")
    gh.fetched.clear()
    out = await lib.check_and_update(db_session)
    assert (out["status"], out["changed"], out["held"], out["pending"]) == ("updated", 1, 1, 0)
    assert float((await _get(db_session)).u_height) == 1
    held = (await lib.status(db_session))["held"]
    assert held == [{"slug": "acme-switch-1", "manufacturer": "Acme", "model": "Switch 1", "new": False,
                     "reasons": [{"code": "height", "old": 1.0, "new": 0.0}]}]

    gh.commit, gh.fetched = "d" * 40, []                       # 內容沒變：不要每週重抓，也還列著
    await lib.check_and_update(db_session)
    assert gh.fetched == []
    assert len((await lib.status(db_session))["held"]) == 1

    gh.commit = "b" * 40                                       # 上游改好了
    gh.put(1, "comments: repaired\n")
    out = await lib.check_and_update(db_session)
    assert (out["changed"], out["held"]) == (1, 0)
    assert (await lib.status(db_session))["held"] == []


async def test_new_rules_review_the_held_ones_again(gh, db_session, monkeypatch) -> None:  # noqa: F811
    await lib.check_and_update(db_session)
    _break(gh)
    await lib.check_and_update(db_session)
    monkeypatch.setattr(rv, "ACCEPTED", {("acme-switch-1", lib.blob_sha(gh.files[SW1]))})
    out = await lib.check_and_update(db_session)               # 上游沒有新版本也要重新審核
    assert (out["status"], out["changed"], out["held"]) == ("updated", 1, 0)
    assert float((await _get(db_session)).u_height) == 0


async def test_held_model_that_moved_is_not_removed(gh, db_session) -> None:  # noqa: F811
    await lib.check_and_update(db_session)
    _break(gh)
    gh.files["device-types/Acme/moved.yaml"] = gh.files.pop(SW1)
    await lib.check_and_update(db_session)
    assert await _get(db_session)
    gh.commit = "d" * 40
    await lib.check_and_update(db_session)
    assert await _get(db_session)
    gh.commit = "b" * 40
    del gh.files["device-types/Acme/moved.yaml"]               # 真的拿掉了
    await lib.check_and_update(db_session)
    assert await _get(db_session) is None
    assert (await lib.status(db_session))["held"] == []


async def test_new_model_that_makes_no_sense_is_not_added(gh, db_session) -> None:  # noqa: F811
    gh.files["device-types/Acme/odd.yaml"] = SWITCH.format(n=9).replace("u_height: 1", "u_height: 88").encode()
    out = await lib.check_and_update(db_session)
    assert (out["models"], out["held"]) == (4, 1)
    assert (await lib.status(db_session))["held"][0]["new"] is True


async def test_cards_are_reviewed_too(gh, db_session) -> None:  # noqa: F811
    p = gh.card(1)
    await lib.check_and_update(db_session)
    gh.commit, gh.files[p] = "c" * 40, b"manufacturer: Acme\nmodel: NM-1\n"
    out = await lib.check_and_update(db_session)
    assert out["held"] == 1
    from sqlalchemy import select
    card = (await db_session.execute(select(ModuleLibraryEntry))).scalar_one()
    assert len(card.data["ports"]) == 1


async def test_mass_removal_is_not_followed(gh, db_session, monkeypatch) -> None:  # noqa: F811
    await lib.check_and_update(db_session)
    monkeypatch.setattr(rv, "too_many_gone", lambda gone, total: (gone, total) == (2, 4))
    gh.commit = "c" * 40
    del gh.files[SW1], gh.files["device-types/Acme/sw2.yaml"]
    out = await lib.check_and_update(db_session)
    assert (out["removed"], out["kept"], out["models"]) == (0, 2, 4)
    assert (await lib.status(db_session))["kept"] == 2


def test_size_of_a_mass_removal() -> None:
    assert rv.too_many_gone(1000, 18000)
    assert not rv.too_many_gone(150, 18000)
