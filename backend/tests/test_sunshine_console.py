"""Sunshine 的 WebSocket：從票證到收尾，對假 Gateway 跑整段。"""
from __future__ import annotations

import asyncio
import contextlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.api.v1.endpoints import sunshine_console as con
from app.models.audit import AuditLog
from app.models.permission import Permission
from app.models.sunshine import SunshineGrant, SunshineSession
from app.services import sunshine
from app.services import sunshine_sessions as SS
from app.services.auth import issue_access_token
from tests.sunshine_helpers import DESKTOP, VMON, FakeRedis, make_host, make_ip, make_user, running_gateway

pytestmark = pytest.mark.anyio
PC = "198.51.100.20"
KEY_A = b"\x00\x06\x02\x0e\x00\x00\x00\x00\x0a\x03\x00\x00\x00\x00\x41\x80\x00\x00\x00"


class WS:
    """只有處理函式會用到的部分。"""

    def __init__(self) -> None:
        self.inbox: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.texts: list[dict[str, Any]] = []
        self.blobs: list[bytes] = []
        self.closed: int | None = None
        self.client = type("C", (), {"host": "192.0.2.50"})()
        self.headers = {"user-agent": "test"}

    async def accept(self) -> None:
        return None

    async def receive(self) -> dict[str, Any]:
        return await self.inbox.get()

    async def send_text(self, s: str) -> None:
        self.texts.append(json.loads(s))

    async def send_bytes(self, b: bytes) -> None:
        self.blobs.append(b)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        if self.closed is not None:
            raise RuntimeError("closed twice")
        self.closed = code

    # 測試端
    def text(self, **obj: Any) -> None:
        self.inbox.put_nowait({"type": "websocket.receive", "text": json.dumps(obj)})

    def blob(self, raw: bytes) -> None:
        self.inbox.put_nowait({"type": "websocket.receive", "bytes": raw})

    def gone(self) -> None:
        self.inbox.put_nowait({"type": "websocket.disconnect", "code": 1006})

    def of(self, t: str) -> dict[str, Any] | None:
        return next((m for m in self.texts if m["t"] == t), None)


async def until(cond, seconds: float = 8.0) -> None:
    async with asyncio.timeout(seconds):
        while not cond():
            await asyncio.sleep(0.01)


class Env:
    def __init__(self, client, db, gw) -> None:
        self.client, self.db, self.gw = client, db, gw
        self.tasks: list[asyncio.Task] = []

    async def setup(self, **host: Any) -> None:
        await sunshine.save_settings(self.db, sunshine.Settings(enabled=True, capacity=2), updated_by=None)
        self.ip = await make_ip(self.db)
        self.ann, self.bob = await make_user(self.db), await make_user(self.db)
        for u in (self.ann, self.bob):
            self.db.add(Permission(principal_type="user", principal_id=u.id, object_type="subnet",
                                   object_id=self.ip.subnet_id, level="read"))
        self.host = await make_host(self.db, self.ip, self.gw, grant=[self.ann, self.bob], **host)
        self.pc = self.gw.pcs[PC]

    async def ticket(self, user, profile: str = "desk") -> dict[str, Any]:
        r = await self.client.post(
            f"/api/v1/addresses/{self.ip.id}/sunshine/sessions",
            headers={"Authorization": f"Bearer {issue_access_token(user)}"},
            json={"profile": profile, "request_id": str(uuid.uuid4())})
        assert r.status_code == 201, r.text
        return r.json()

    def open(self, t: dict[str, Any], *, session: str | None = None, **start: Any) -> WS:
        ws = WS()
        self.tasks.append(asyncio.create_task(
            con.sunshine_ws(websocket=ws, address_id=self.ip.id, session=uuid.UUID(session or t["session_id"]))))
        ws.text(**{"t": "start", "ticket": t["ticket"], "width": 1920, "height": 1080, "fps": 60,
                   "bitrate_kbps": 15000, "codecs": ["h264", "hevc"], **start})
        return ws

    async def play(self, user, profile: str = "desk", **start: Any) -> WS:
        ws = self.open(await self.ticket(user, profile), **start)
        await until(lambda: len(ws.blobs) >= 3 or ws.closed is not None)
        assert ws.closed is None, ws.texts
        return ws

    async def done(self) -> None:
        async with asyncio.timeout(10):
            await asyncio.gather(*self.tasks)

    async def row(self, *, last: bool = True) -> SunshineSession:
        self.db.expunge_all()
        return (await self.db.execute(select(SunshineSession).order_by(
            SunshineSession.created_at.desc()))).scalars().first()


@pytest_asyncio.fixture
async def env(client, db_session, tmp_path, monkeypatch):
    fake = FakeRedis()

    async def no_limit(*_a: Any, **_k: Any) -> None:
        return None
    monkeypatch.setattr(con, "_redis_client", lambda: fake)
    monkeypatch.setattr(con, "limit_per_ip", no_limit)
    monkeypatch.setattr(con, "BEAT_EVERY", 0.05)
    async with running_gateway(tmp_path, monkeypatch) as gw:
        e = Env(client, db_session, gw)
        yield e
        for t in e.tasks:
            t.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t


async def test_a_whole_session(env) -> None:
    await env.setup(max_width=1280, max_height=720)
    ws = await env.play(env.ann, prefer="hevc")
    assert [m["stage"] for m in ws.texts if m["t"] == "stage"] == ["check", "gateway", "host"]
    ready = ws.of("ready")
    assert (ready["codec"], ready["width"], ready["height"], ready["app"], ready["end_mode"]) == (
        "hevc", 1280, 720, "Desktop", "keep")
    assert ready["audio"] == {"sample_rate": 48000, "channels": 2, "samples_per_frame": 240}
    req = env.gw.requests[0]                              # 上限以核准的為準，不是瀏覽器說了算
    assert (req["width"], req["height"], req["app_id"], req["bitrate"]) == (1280, 720, DESKTOP, 15000)
    # 影音原樣轉送；Gateway 的 ping 交給瀏覽器，不代答
    await until(lambda: ws.of("rtt"))
    assert ws.blobs == [b"\x01\x01\x00\x00\x00\x00frame", b"\x02opus", b"\x10probe-1"] and env.gw.pongs == []
    ws.blob(b"\x10probe-1")
    ws.blob(KEY_A)
    await until(lambda: env.gw.pongs and env.gw.received)
    assert env.gw.pongs == [b"probe-1"] and env.gw.received == [KEY_A]
    ws.text(t="first_frame", ms=812)
    ws.text(t="stats", fps=59.94, decode_ms=2, delay_ms=31, dropped=0, kbps=9000, title="secret", junk=[1])
    await asyncio.sleep(0.2)
    row = await env.row()
    assert row.status == "active" and row.stream["first_frame_ms"] == 812
    assert row.stats == {"fps": 59.9, "decode_ms": 2, "delay_ms": 31, "dropped": 0, "kbps": 9000}

    ws.text(t="leave")
    await env.done()
    assert ws.of("ended") == {"t": "ended", "reason": "user", "resumable": True} and ws.closed == 1000
    await until(lambda: env.gw.closed == 1)
    assert len(env.gw.received) == 2 and env.gw.received[1][9:10] == b"\x04"      # 按著的 A 有放開
    row = await env.row()
    assert (row.status, row.end_reason, row.app_open) == ("closed", "left", True) and env.pc.cancels == 0
    logs = {a.action: a.diff for a in (await env.db.execute(select(AuditLog))).scalars()}
    assert logs["sunshine.session_start"]["app"] == "Desktop" and logs["sunshine.session_end"]["reason"] == "left"


async def test_where_the_time_goes(env, monkeypatch) -> None:
    """每一段花多久：畫格的時間戳原樣帶出來，播放器才接得上自己的時間；瀏覽器回覆探測之後才有來回時間。"""
    monkeypatch.setattr(con, "TRACE_EVERY", 0.1)
    monkeypatch.setattr(con, "LAG_EVERY", 0.01)
    await env.setup()
    ws = await env.play(env.ann)
    await until(lambda: b"\x10probe-1" in ws.blobs)
    await asyncio.sleep(0.02)
    ws.blob(b"\x10probe-1")

    def seen(cond) -> bool:
        return any(cond(m) for m in ws.texts if m["t"] == "trace")
    await until(lambda: seen(lambda m: m["frames"]) and seen(lambda m: m["audio"][0] == 1)
                and seen(lambda m: (m["rtt"] or 0) >= 20))
    ts, came, went = next(m["frames"][0] for m in ws.texts if m["t"] == "trace" and m["frames"])
    assert ts == 0 and 0 <= came <= went
    ws.text(t="leave")
    await env.done()


async def test_a_broken_measurement_never_ends_the_session(env, monkeypatch) -> None:
    monkeypatch.setattr(con, "TRACE_EVERY", 0.02)
    monkeypatch.setattr(con, "LAG_EVERY", 0.01)

    def boom(*_a: Any) -> None:
        raise ValueError("measurement")
    monkeypatch.setattr(con.Trace, "take", boom)
    await env.setup()
    ws = await env.play(env.ann)
    await asyncio.sleep(0.2)
    assert ws.closed is None
    ws.text(t="leave")
    await env.done()
    assert (await env.row()).end_reason == "left"


async def test_quit_ends_the_application(env) -> None:
    await env.setup()
    ws = await env.play(env.ann, "vmon")
    ws.text(t="quit")
    await env.done()
    assert ws.of("ended")["resumable"] is False
    await SS.sweep()
    assert env.pc.cancels == 1 and env.pc.current_game == 0 and not (await env.row()).app_open


async def test_reconnecting_continues_the_same_application(env) -> None:
    await env.setup()
    ws = await env.play(env.ann)
    ws.gone()
    await env.done()
    assert (await env.row()).end_reason == "browser_gone" and env.pc.current_game == DESKTOP
    again = await env.play(env.ann)
    assert again.of("ready") and env.pc.cancels == 0


@pytest.mark.parametrize(("family", "want"), [("linux", "linux"), ("windows", "windows"), (None, None), ("unknown", None)])
async def test_ticket_tells_the_operating_system(env, family, want) -> None:
    """Linux 主機收 Unicode 文字不可靠，播放器要據此選「傳送文字」的送法。"""
    await env.setup()
    env.ip.os_family = family
    await env.db.commit()
    assert (await env.ticket(env.ann))["host_os"] == want


@pytest.mark.parametrize("case", ["used", "wrong", "session", "nothing", "late"])
async def test_bad_tickets(env, case, monkeypatch) -> None:
    await env.setup()
    t = await env.ticket(env.ann)
    if case == "used":
        first = env.open(t)
        await until(lambda: first.of("ready"))
        ws = env.open(t)
    elif case == "wrong":
        ws = env.open({**t, "ticket": "x" * 43})
    elif case == "session":
        other = await env.ticket(env.ann)
        ws = env.open(t, session=other["session_id"])
    elif case == "nothing":
        monkeypatch.setattr(con, "START_WAIT", 0.05)
        ws = WS()
        await con.sunshine_ws(websocket=ws, address_id=env.ip.id, session=uuid.uuid4())
        assert ws.closed == 4408 and not ws.texts
        return
    else:
        await env.db.execute(SunshineSession.__table__.update().values(
            created_at=datetime.now(UTC) - timedelta(minutes=5)))
        await env.db.commit()
        ws = env.open(t)
    await until(lambda: ws.closed is not None)
    assert ws.of("error")["code"] == "sun_ticket_invalid" and not ws.of("ready")


async def test_permission_taken_away_before_and_during(env) -> None:
    await env.setup()
    t = await env.ticket(env.bob)
    ws = await env.play(env.ann)
    await env.db.execute(SunshineGrant.__table__.delete())
    await env.db.commit()
    late = env.open(t)
    await until(lambda: late.closed is not None and ws.closed is not None)
    assert late.of("error")["code"] == "sun_not_permitted" and late.closed == 4403
    assert ws.of("ended") == {"t": "ended", "reason": "revoked", "resumable": False} and ws.closed == 4403
    await env.done()
    await SS.sweep()
    assert env.pc.cancels == 1                            # 撤權沒有保留時間


async def test_somebody_else_is_using_it(env) -> None:
    await env.setup()
    await env.play(env.ann)
    ws = env.open(await env.ticket(env.bob))
    await until(lambda: ws.closed is not None)
    assert ws.of("error") == {"t": "error", "code": "sun_busy", "params": {}, "detail": ""}   # 不說是誰
    await env.db.execute(Permission.__table__.update().where(Permission.principal_id == env.bob.id)
                         .values(level="admin"))
    await env.db.commit()
    ws = env.open(await env.ticket(env.bob))
    await until(lambda: ws.closed is not None)
    assert ws.of("error")["params"] == {"user": env.ann.username}
    assert len(env.gw.requests) == 1


async def test_a_second_tab_takes_over(env) -> None:
    await env.setup()
    old = await env.play(env.ann)
    new = await env.play(env.ann)
    assert old.of("ended") == {"t": "ended", "reason": "superseded", "resumable": False}
    assert new.closed is None and env.pc.cancels == 0


async def test_an_administrator_ends_it(env, auth_headers) -> None:
    await env.setup()
    ws = await env.play(env.ann)
    r = await env.client.delete(f"/api/v1/sunshine/sessions/{(await env.row()).id}", headers=auth_headers,
                                params={"reason": "maintenance"})
    assert r.status_code == 200
    await env.done()
    assert ws.of("ended")["reason"] == "admin"


@pytest.mark.parametrize("raw", [b"\x00\x09\x09\x00\x00", b"\x03x", b"\x00" * 300])
async def test_unknown_input_is_never_forwarded(env, raw) -> None:
    await env.setup()
    ws = await env.play(env.ann)
    ws.blob(raw)
    await env.done()
    assert ws.of("error")["code"] == "sun_protocol" and env.gw.received == []
    assert (await env.row()).end_reason == "protocol"


async def test_a_silent_browser_is_given_up(env, monkeypatch) -> None:
    await env.setup()
    monkeypatch.setattr(con, "SILENT_AFTER", 0.3)
    ws = await env.play(env.ann)
    await env.done()
    assert ws.closed == 1011 and not ws.of("ended") and (await env.row()).end_reason == "browser_gone"


async def test_idle_and_maximum_time(env, monkeypatch) -> None:
    await env.setup()
    monkeypatch.setattr(con, "NOTICE_BEFORE", 59.7)
    monkeypatch.setattr(sunshine, "load_settings", _settings(idle_minutes=1, max_minutes=100))
    clock = _Clock(monkeypatch)
    ws = await env.play(env.ann)
    await until(lambda: any(m["t"] == "notice" for m in ws.texts))
    assert ws.of("notice")["code"] == "sun_idle_soon"
    ws.blob(KEY_A)                                        # 有操作就重新計算
    await asyncio.sleep(0.2)
    clock.skip(50)
    ws.blob(b"\x10probe")
    await asyncio.sleep(0.2)
    assert ws.closed is None
    for _ in range(3):                                    # 只有自動的回應不算操作
        clock.skip(10)
        ws.blob(b"\x10probe")
        await asyncio.sleep(0.12)
    await env.done()
    assert ws.of("ended") == {"t": "ended", "reason": "idle", "resumable": True}


async def test_maximum_time(env, monkeypatch) -> None:
    await env.setup()
    monkeypatch.setattr(sunshine, "load_settings", _settings(idle_minutes=500, max_minutes=2))
    clock = _Clock(monkeypatch)
    ws = await env.play(env.ann)
    for _ in range(12):
        clock.skip(10)
        ws.blob(b"\x10p")
        await asyncio.sleep(0.12)
        if ws.closed is not None:
            break
    await env.done()
    assert ws.of("notice") == {"t": "notice", "code": "sun_max_soon", "params": {"seconds": 60}}
    assert ws.of("ended")["reason"] == "expired" and (await env.row()).end_reason == "max_time"


async def test_the_pc_ends_the_stream(env) -> None:
    await env.setup()
    ws = await env.play(env.ann)
    await env.gw.streams[0].close()
    await env.done()
    assert ws.of("ended")["reason"] == "host_closed"


async def test_the_gateway_disappears(env) -> None:
    await env.setup()
    ws = await env.play(env.ann)
    env.gw.streams[0]._req.transport.abort()
    await env.done()
    assert ws.of("error")["code"] == "sun_gateway_unavailable" and (await env.row()).end_reason == "gateway_lost"


@pytest.mark.parametrize(("change", "code"), [
    ({"start_works": False}, "sun_start_failed"), ({"online": False}, "sun_host_unreachable"),
    ({"paired": False}, "sun_not_paired"), ({"current_game": VMON}, "sun_busy"),
])
async def test_reasons_a_start_fails(env, change, code) -> None:
    await env.setup()
    for k, v in change.items():
        setattr(env.pc, k, v)
    ws = env.open(await env.ticket(env.ann))
    await env.done()
    assert ws.of("error")["code"] == code and not ws.of("ready")
    row = await env.row()
    assert row.status == "failed" and row.end_reason == code
    assert (await env.db.execute(select(AuditLog).where(AuditLog.action == "sunshine.session_failed"))).scalar_one()
    assert env.pc.cancels == 0


async def test_leaving_while_it_is_still_starting(env, monkeypatch) -> None:
    await env.setup()
    hold = asyncio.Event()

    async def slow(**_kw: Any) -> None:
        hold.set()
        await asyncio.sleep(30)
    monkeypatch.setattr(con.gw, "open_stream", slow)
    ws = env.open(await env.ticket(env.ann))
    await hold.wait()
    ws.gone()
    await env.done()
    row = await env.row()
    assert row.end_reason == "browser_gone" and row.app_open    # 可能已經啟動了：留給收尾去確認


def _settings(**kw: Any):
    async def load(_s: Any) -> sunshine.Settings:
        return sunshine.Settings(enabled=True, capacity=2, **kw)
    return load


class _Clock:
    """把 sunshine_console 看到的時間往前撥。"""

    def __init__(self, monkeypatch) -> None:
        import time as real
        self.extra = 0.0
        fake = type("T", (), {"monotonic": staticmethod(lambda: real.monotonic() + self.extra)})
        monkeypatch.setattr(con, "time", fake)

    def skip(self, seconds: float) -> None:
        self.extra += seconds
