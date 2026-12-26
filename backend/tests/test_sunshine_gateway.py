"""Sunshine Gateway 用戶端：配對資料的保管與搬移、配對、錯誤代碼、串流啟動。"""
from __future__ import annotations

import asyncio
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from sqlalchemy import select

from app.core.config import get_settings
from app.models.sunshine import SunshinePairing
from app.services import sunshine_gateway as G
from tests.sunshine_helpers import DESKTOP, add_pairing, fake, pairings, running_gateway

pytestmark = pytest.mark.anyio
ADDR = "198.51.100.20"


@pytest.fixture
async def gw(tmp_path, monkeypatch, db_session):
    async with running_gateway(tmp_path, monkeypatch) as fake:
        yield fake


async def _host(gw, db, **kw) -> int:
    """已經配對好、資料存在資料庫裡的 PC。"""
    gw.pc(ADDR, **kw)
    await add_pairing(db, 4_000_000_001, ADDR)
    await db.commit()
    return 4_000_000_001


async def test_the_pairing_is_handed_over_only_when_it_is_used(gw, db_session) -> None:
    hid = await _host(gw, db_session, paired=True)
    assert gw.opened == []
    assert (await G.host(hid)).paired
    assert gw.opened == [{"address": ADDR, "port": 47989, "pairing": fake.PAIRING}]


async def test_a_missing_or_unreadable_pairing_says_pair_again(gw, db_session) -> None:
    for broken in (False, True):
        if broken:
            await add_pairing(db_session, 5, ADDR)
            row = await db_session.get(SunshinePairing, 5)
            row.data_enc = b"x" * 40
            await db_session.commit()
        with pytest.raises(G.GatewayError) as e:
            await G.host(5)
        assert e.value.code == "sun_not_paired"


async def test_pairings_of_the_old_gateway_move_into_the_database(gw, db_session) -> None:
    """1.0.32 以前存在 Gateway 的檔案裡。升級後不必重新配對，存好之後那個檔案（沒有加密）就刪掉。"""
    gw.pc(ADDR, paired=True)
    gw.legacy = {"77": {"address": ADDR, "port": 47989, "pairing": fake.PAIRING}}
    assert (await G.host(77)).paired
    assert await pairings(db_session) == {77} and gw.legacy_dropped == 1
    raw = (await db_session.execute(select(SunshinePairing.data_enc))).scalar_one()
    assert b"FAKE KEY" not in raw
    gw.legacy = {"77": {"address": ADDR, "port": 1, "pairing": {**fake.PAIRING, "client_private_key": "OLD"}}}
    await G.host_ids()                                       # 已經有的不可以被舊檔蓋掉
    db_session.expire_all()
    assert (await db_session.get(SunshinePairing, 77)).http_port == 47989


async def test_the_old_file_stays_when_it_cannot_be_stored(gw, db_session, monkeypatch) -> None:
    gw.legacy = {"77": {"address": ADDR, "port": 47989, "pairing": fake.PAIRING}}

    async def broken(_rows) -> None:
        raise RuntimeError("database is down")
    monkeypatch.setattr(G, "_store", broken)
    with pytest.raises(RuntimeError):
        await G.import_legacy()
    assert gw.legacy and not gw.legacy_dropped


async def test_the_program_that_cannot_run_is_reported(gw) -> None:
    await G.ping()
    gw.problem = "OSError: Exec format error"
    with pytest.raises(G.GatewayError) as e:
        await G.ping()
    assert e.value.code == "sun_gateway_unavailable" and "Exec format" in e.value.reason


async def test_missing_secret_means_not_installed(gw, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "sunshine_gateway_secret_file", "/nonexistent/secret")
    assert not G.installed()
    with pytest.raises(G.NotInstalled) as e:
        await G.ping()
    assert e.value.code == "sun_gateway_unavailable"


async def test_wrong_secret_does_not_leak_it(gw, tmp_path, monkeypatch) -> None:
    bad = tmp_path / "bad"
    bad.write_text("w" * 40)
    monkeypatch.setattr(get_settings(), "sunshine_gateway_secret_file", str(bad))
    with pytest.raises(G.GatewayError) as e:
        await G.ping()
    assert "w" * 10 not in str(e.value) and "401" in str(e.value)


@pytest.mark.parametrize("url", ["http://198.51.100.9:18111", "https://127.0.0.1:18111", "http://gateway:18111", ""])
async def test_only_loopback_is_allowed(gw, monkeypatch, url) -> None:
    monkeypatch.setattr(get_settings(), "sunshine_gateway_url", url)
    with pytest.raises(G.GatewayError):
        await G.ping()


async def test_gateway_down(gw, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "sunshine_gateway_url", "http://127.0.0.1:1")
    with pytest.raises(G.GatewayError) as e:
        await G.ping()
    assert e.value.code == "sun_gateway_unavailable"


async def test_unreachable_pc_when_adding(gw) -> None:
    gw.pc(ADDR, online=False)
    with pytest.raises(G.GatewayError) as e:
        await G.add_host(ADDR, 47989)
    assert e.value.code == "sun_host_unreachable"


async def test_pairing_success_and_failure(gw, db_session) -> None:
    gw.pc(ADDR)
    info = await G.add_host(ADDR, 47989)
    hid = info.host_id
    assert info.unique_id == gw.pcs[ADDR].unique_id and not await pairings(db_session)
    async with G.pair(hid, timeout=5) as (pin, done):
        assert pin == "4821"
        await asyncio.sleep(0.05)
        gw.pair_answer.set_result(False)
        with pytest.raises(G.GatewayError) as e:
            await done
        assert e.value.code == "sun_pair_failed"
    async with G.pair(hid, timeout=5) as (_pin, done):
        await asyncio.sleep(0.05)
        gw.pair_answer.set_result(True)
        assert (await done).paired
    assert await pairings(db_session) == {hid} and not G._drafts      # 成功才存
    assert [a["name"] for a in await G.apps(hid)] == ["Desktop", "Virtual Monitor"]


async def test_apps_need_pairing_and_a_running_pc(gw, db_session) -> None:
    hid = await _host(gw, db_session)
    with pytest.raises(G.GatewayError) as e:
        await G.apps(hid)
    assert e.value.code == "sun_not_paired"
    gw.pcs[ADDR].paired, gw.pcs[ADDR].online = True, False
    with pytest.raises(G.GatewayError) as e:
        await G.apps(hid)
    assert e.value.code == "sun_host_unreachable"


async def test_deleting_twice_is_fine(gw, db_session) -> None:
    hid = await _host(gw, db_session)
    await G.delete_host(hid)
    await G.delete_host(hid)
    assert not await pairings(db_session)


async def test_stream_starts_and_keeps_early_media(gw, db_session) -> None:
    hid = await _host(gw, db_session, paired=True)
    s = await G.open_stream(host_id=hid, app_id=DESKTOP, width=1280, height=720, fps=60, bitrate_kbps=8000,
                            codecs=1, prefer=1)
    assert s.response["video_codec"] == 1
    assert gw.requests[0] == {"host_id": hid, "app_id": DESKTOP, "width": 1280, "height": 720, "fps": 60,
                              "bitrate": 8000, "hdr": False, "local_audio_play_mode": False,
                              "supported_codecs": 1, "preferred_codecs": 1}
    assert (await G.host(hid)).current_game == DESKTOP
    await s.close()
    assert await G.cancel(hid)
    assert (await G.host(hid)).current_game == 0


@pytest.mark.parametrize(("codecs", "prefer", "sent"), [
    (4353, 1, 1),            # 自動或選 H.264：不能把更新的編碼也送出去，Gateway 會挑最新的
    (4353, 256, 257),        # 選 HEVC：主機沒有 HEVC 時退回 H.264，但不會變成 AV1
    (4353, 4096, 4353),
    (4352, 256, 256),
])
async def test_the_chosen_codec_is_the_newest_one_offered(gw, db_session, codecs, prefer, sent) -> None:
    """Gateway 的 WebSocket 模式不看 preferred_codecs，只在 supported_codecs 裡挑最新的（12-23 實機測試）。"""
    hid = await _host(gw, db_session, paired=True)
    s = await G.open_stream(host_id=hid, app_id=DESKTOP, width=1280, height=720, fps=60, bitrate_kbps=8000,
                            codecs=codecs, prefer=prefer)
    await s.close()
    assert gw.requests[0]["supported_codecs"] == sent


async def test_stream_that_cannot_start(gw, db_session) -> None:
    hid = await _host(gw, db_session, paired=True, start_works=False)
    with pytest.raises(G.GatewayError) as e:
        await G.open_stream(host_id=hid, app_id=DESKTOP, width=1280, height=720, fps=60, bitrate_kbps=8000,
                            codecs=1, prefer=1)
    assert e.value.code == "sun_start_failed"


# ── PC 上沒有走完的配對 ──

@asynccontextmanager
async def _pc(status: int = 200, delay: float = 0):
    seen: list[dict] = []

    async def pair(request):
        seen.append(dict(request.query))
        await asyncio.sleep(delay)
        return web.Response(status=status, text='<root status_code="400"/>', headers={"Location": "/elsewhere"})

    app = web.Application()
    app.router.add_get("/pair", pair)
    server = TestServer(app)
    await server.start_server()
    try:
        yield server, seen
    finally:
        await server.close()


async def test_clear_pending_ends_the_unfinished_pairing() -> None:
    """取消或逾時的配對會留在 PC 上，下一次馬上失敗（409）：送一個順序不對的步驟，PC 就會丟掉它。"""
    async with _pc() as (pc, seen):
        await G.clear_pending(pc.host, pc.port)
    assert len(seen) == 1 and seen[0]["uniqueid"] == "jt-ipam" and "clientchallenge" in seen[0]
    assert "phrase" not in seen[0] and "salt" not in seen[0]         # 絕不能變成又開一個新的配對


@pytest.mark.parametrize("status", [302, 500])
async def test_clear_pending_is_best_effort(status) -> None:
    async with _pc(status) as (pc, seen):
        await G.clear_pending(pc.host, pc.port)
        assert len(seen) == 1                                       # 不跟著轉址走
    await G.clear_pending("127.0.0.1", 1)                            # 連不到也不可以丟錯


def test_the_name_sent_to_the_pc_matches_the_gateway_config() -> None:
    cfg = Path(__file__).resolve().parents[2] / "deploy" / "systemd" / "jt-ipam-sunshine-gateway.json"
    assert json.loads(cfg.read_text())["moonlight"]["pair_device_name"] == G.GATEWAY_ID


async def test_pairings_move_with_the_system_export(gw, db_session, tmp_path) -> None:
    """換主機不必重新配對：匯出檔帶著配對資料，匯入時用新主機的金鑰重新加密。"""
    from app.services.system_transfer import crypto, exporter, importer
    hid = await _host(gw, db_session, paired=True)
    raw, _ = await exporter.export_compressed(db_session, ["integrations"])
    with (tmp_path / "x").open("wb") as f:
        crypto.write_sealed(f, raw, "a-long-passphrase", metadata={"schema_version": "0270", "scope": ["integrations"]},
                            rng=secrets)
    await G.delete_host(hid)
    with pytest.raises(G.GatewayError):
        await G.host(hid)
    await importer.import_file(db_session, str(tmp_path / "x"), "a-long-passphrase", mode="merge")
    await db_session.commit()
    assert (await G.host(hid)).paired and gw.opened[-1]["pairing"] == fake.PAIRING
