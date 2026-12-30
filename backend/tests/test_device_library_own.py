"""第二個來源：jt-ipam 自己補的型號也從 GitHub 更新，不必等升級。"""
from __future__ import annotations

import pytest
from app.models.device_model import DeviceLibraryEntry
from app.services import device_library as lib
from app.services import device_library_extra as extra

from tests.test_device_library import _no_extra, gh  # noqa: F401

pytestmark = pytest.mark.anyio


def _file(*models: str, day: str = "2030-01-01", u: int = 1) -> bytes:
    return extra.stamp("".join(f"Acme ; {m} ; {u} ; 4xg ; 1xdc ; -\n" for m in models).encode(), day)


@pytest.fixture
def bundled(monkeypatch, tmp_path):
    f = tmp_path / "extra.txt"
    monkeypatch.setattr(extra, "EXTRA", f)
    f.write_bytes(_file("Box", day="2029-12-01"))
    return f


async def _own(s) -> list[str]:
    return sorted(await lib._own_shas(s))


def test_revision_follows_the_content() -> None:
    raw = _file("Box", day="2030-01-01")
    assert extra.revision(raw) == ("2030-01-01", 1)
    assert extra.stamp(raw, "2030-02-02") == raw
    assert extra.revision(raw + b"Acme ; New ; 1 ; - ; - ; -\n") is None                       # 改了沒換版本、或下載不完整
    again = extra.stamp(raw + b"# x\n", "2030-01-01")
    assert extra.revision(again) == ("2030-01-01", 2)


def test_the_bundled_list_has_a_valid_revision() -> None:
    """沒過：跑 python -m app.cli.device_library stamp，不然已安裝的站台收不到這次的修改。"""
    assert extra.revision(extra.EXTRA.read_bytes())


def test_later_port_kinds_are_added_on_comment_lines() -> None:
    """1.0.38 讀到不認得的埠代碼會整份清單都不收：新種類只能寫在 `#+` 行（舊版當註解略過）。"""
    base = "Acme ; Printer, Printer 2 ; 0 ; 1xf:LAN ; 1xc14 ; - ; shape=printer\n"
    docs = extra.parse(base + "#+ Acme ; Printer ; 1xn\n")
    assert [[p["name"] for p in d["interfaces"]] for d in docs] == [["LAN", "wlan1"], ["LAN"]]
    assert docs[0]["interfaces"][1]["type"] == "ieee802.11n"
    with pytest.raises(ValueError, match="line 2: Acme Other is not listed above"):
        extra.parse(base + "#+ Acme ; Other ; 1xn\n")
    with pytest.raises(ValueError, match="unknown port"):
        extra.parse(base + "#+ Acme ; Printer ; 1xzz\n")
    # MEDIA 是 1.0.38 的代碼，不能再加；新的放 LATER_MEDIA
    assert set(extra.MEDIA) == set("f g m m5 t s x y q c c2 d o fc8 fc16 fc32 ax ac be".split())


async def test_new_models_arrive_without_an_upgrade(gh, db_session, bundled) -> None:  # noqa: F811
    await lib.check_and_update(db_session)
    assert await _own(db_session) == ["jt-acme-box"]
    gh.own = _file("Box", "Box 2")
    out = await lib.check_and_update(db_session)
    assert (out["status"], out["own"]) == ("updated", {"status": "updated", "changed": 1, "removed": 0})
    assert await _own(db_session) == ["jt-acme-box", "jt-acme-box-2"]
    st = await lib.status(db_session)
    assert (st["own_date"], st["own_error"], st["own_url"]) == ("2030-01-01", None, "https://github.com/jasoncheng7115/jt-ipam")

    assert (await lib.check_and_update(db_session))["status"] == "up_to_date"
    gh.own = _file("Box", "Box 2", "Box 3", day="2030-01-08")                 # 社群的沒變，只有自己的有變
    out = await lib.check_and_update(db_session)
    assert (out["status"], out["changed"]) == ("updated", 1)
    assert len(await _own(db_session)) == 3


async def test_upgrade_with_a_newer_list_wins(gh, db_session, bundled) -> None:  # noqa: F811
    gh.own = _file("Box", "Box 2")
    await lib.check_and_update(db_session)
    bundled.write_bytes(_file("Box", "Box 9", day="2030-03-01"))
    assert (await lib.check_and_update(db_session))["own"]["status"] == "up_to_date"      # GitHub 上的比較舊
    await lib._apply_extra(db_session)                                        # 升級時 ensure_bundled 會做
    assert await _own(db_session) == ["jt-acme-box", "jt-acme-box-9"]


@pytest.mark.parametrize("own", [
    _file("Box", "Box 2")[:-20],                                             # 不完整
    _file("Box", "Box 2", day="2029-01-01"),                                 # 比較舊
    b"Acme ; Box 2 ; 1 ; 4xg ; 1xdc ; -\n",                                  # 沒有版本
])
async def test_other_lists_are_ignored(gh, db_session, bundled, own) -> None:  # noqa: F811
    gh.own = own
    assert (await lib.check_and_update(db_session))["own"] == {"status": "up_to_date"}
    assert await _own(db_session) == ["jt-acme-box"]


@pytest.mark.parametrize(("own", "why"), [
    (extra.stamp(b"Acme ; Box 2 ; 1 ; 4xfuture ; 1xdc ; -\n", "2030-01-01"), "newer jt-ipam version"),
    (_file("Box 2", u=88), "automatic check"),
])
async def test_a_list_we_cannot_use_is_refused_and_the_other_source_still_updates(gh, db_session, bundled, own, why) -> None:  # noqa: F811
    gh.own = own
    out = await lib.check_and_update(db_session)
    assert out["status"] == "updated"
    assert out["changed"] == 4
    assert why in out["own"]["error"]
    assert await _own(db_session) == ["jt-acme-box"]
    assert why in (await lib.status(db_session))["own_error"]
    gh.own = b""
    await lib.check_and_update(db_session)
    assert (await lib.status(db_session))["own_error"] is None


async def test_one_source_failing_does_not_stop_the_other(gh, db_session, bundled) -> None:  # noqa: F811
    gh.own_down = True
    assert (await lib.check_and_update(db_session))["status"] == "updated"
    gh.own_down, gh.down, gh.own = False, True, _file("Box", "Box 2")
    out = await lib.check_and_update(db_session)
    assert out["status"] == "error"
    assert out["own"]["status"] == "updated"
    assert await db_session.get(DeviceLibraryEntry, "jt-acme-box-2")


async def test_cli_prints_the_result_when_updates_are_off_or_own_list_fails(gh, db_session, bundled, monkeypatch, capsys) -> None:  # noqa: F811
    from contextlib import asynccontextmanager

    from app.cli import device_library as cli

    @asynccontextmanager
    async def session():
        yield db_session
    monkeypatch.setattr(cli, "SessionLocal", session)
    await lib.set_auto_update(db_session, False)
    assert await cli._update(False, None) == 0
    assert capsys.readouterr().out.startswith("disabled\t")
    await lib.set_auto_update(db_session, True)
    gh.own = extra.stamp(b"Acme ; Box 2 ; 1 ; 4xfuture ; 1xdc ; -\n", "2030-01-01")
    assert await cli._update(False, None) == 0
    assert "warning\tjt-ipam models not updated" in capsys.readouterr().out
