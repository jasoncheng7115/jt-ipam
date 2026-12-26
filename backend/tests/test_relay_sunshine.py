"""經由轉送節點的 Sunshine：影音走節點，PC 的使用權、上限、稽核與收尾都還在 jt-ipam。

前半是伺服器端（節點來兌換、回報、結束），後半用真的節點程式接假 Gateway，跟後端自己的 WebSocket 逐項對照。
"""
from __future__ import annotations

import ast
import asyncio
import contextlib
import json
import uuid
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
import websockets
from app.api.v1.endpoints import sunshine_console as con
from app.models.audit import AuditLog
from app.models.permission import Permission
from app.models.relay_node import RelaySession
from app.models.sunshine import SunshineSession
from app.services import relay_nodes as N
from app.services import sunshine
from app.services import sunshine_sessions as SS
from app.services.auth import issue_access_token
from sqlalchemy import select, update

from tests.relay_helpers import ready
from tests.sunshine_helpers import (
    DESKTOP,
    FakeRedis,
    fake,
    make_host,
    make_ip,
    make_user,
    running_gateway,
)
from tests.test_relay_node_program import FakeServer, R, _until, running, ticket

pytestmark = pytest.mark.anyio
PC = "198.51.100.20"
ORIGIN = "https://ipam.example.net"
START = {"width": 1920, "height": 1080, "fps": 60, "bitrate_kbps": 15000, "codecs": ["h264", "hevc"]}
KEY_A = b"\x00\x06\x02\x0e\x00\x00\x00\x00\x0a\x03\x00\x00\x00\x00\x41\x80\x00\x00\x00"


# ── 伺服器端 ──

class Env:
    def __init__(self, client: Any, db: Any, gw: Any, admin: dict[str, str]) -> None:
        self.client, self.db, self.gw, self.admin = client, db, gw, admin

    async def setup(self, **node: Any) -> None:
        await sunshine.save_settings(self.db, sunshine.Settings(enabled=True, capacity=2), updated_by=None)
        self.ip = await make_ip(self.db)
        self.ann, self.bob = await make_user(self.db), await make_user(self.db)
        for u in (self.ann, self.bob):
            self.db.add(Permission(principal_type="user", principal_id=u.id, object_type="subnet",
                                   object_id=self.ip.subnet_id, level="read"))
        self.host = await make_host(self.db, self.ip, self.gw, grant=[self.ann, self.bob], max_width=1280, max_height=720)
        self.pc = self.gw.pcs[PC]
        self.node = await ready(self.client, self.admin, **node)

    async def ticket(self, user: Any, status: int = 201) -> dict[str, Any]:
        r = await self.client.post(
            f"/api/v1/addresses/{self.ip.id}/sunshine/sessions",
            headers={"Authorization": f"Bearer {issue_access_token(user)}", "Origin": ORIGIN},
            json={"profile": "desk", "request_id": str(uuid.uuid4())})
        assert r.status_code == status, r.text
        return r.json()

    async def redeem(self, t: dict[str, Any], *, node: Any = None, **config: Any) -> Any:
        return await (node or self.node).redeem("sunshine", t["ticket"], origin=ORIGIN, config={**START, **config})

    async def row(self) -> SunshineSession:
        self.db.expunge_all()
        return (await self.db.execute(select(SunshineSession).order_by(SunshineSession.created_at.desc()))).scalars().first()

    async def logs(self) -> dict[str, dict[str, Any]]:
        return {a.action: a.diff for a in (await self.db.execute(select(AuditLog))).scalars()}


@pytest_asyncio.fixture
async def env(client, db_session, auth_headers, tmp_path, monkeypatch):
    from app.api.v1.endpoints import relay_nodes
    redis = FakeRedis()

    async def no_limit(*_a: Any, **_k: Any) -> None:
        return None
    for mod in (N, relay_nodes, con):
        monkeypatch.setattr(mod, "_redis_client", lambda: redis)
    monkeypatch.setattr(con, "limit_per_ip", no_limit)
    async with running_gateway(tmp_path, monkeypatch) as gw:
        yield Env(client, db_session, gw, auth_headers)


async def test_without_a_node_nothing_changes(env) -> None:
    await env.setup(kinds=["rdp"])
    t = await env.ticket(env.ann)
    assert t["relay"] is None
    assert t["ws_path"].startswith(f"/api/v1/addresses/{env.ip.id}/sunshine/ws")


async def test_a_session_through_a_node(env) -> None:
    await env.setup()
    t = await env.ticket(env.ann)
    assert t["relay"]["url"].endswith("/relay/v1/sunshine")
    assert not t["ws_path"]
    r = await env.redeem(t)
    assert r.status_code == 200, r.text
    got = r.json()
    # 只拿到這一台 PC 的配對資料；上限以核准的為準
    assert got["pc"] == {"address": PC, "port": 47989, "pairing": fake.PAIRING}
    assert got["request"]["Request"] == {
        "host_id": env.host.gateway_host_id, "app_id": DESKTOP, "width": 1280, "height": 720, "fps": 30, "bitrate": 15000,
        "hdr": False, "local_audio_play_mode": False, "supported_codecs": 1, "preferred_codecs": 1}
    assert (await env.row()).status == "connecting"
    assert (await env.row()).app_open
    # 票證只能用一次
    assert (await env.redeem(t)).json()["detail"]["code"] == "sun_ticket_invalid"

    stream = {"codec": "h264", "width": 1280, "height": 720, "fps": 60, "bitrate_kbps": 15000, "first_frame_ms": 700}
    beat = await env.node.report([{"id": got["session_id"], "state": "active", "stream": {**stream, "x": "y"},
                                              "stats": {"fps": 59.94, "junk": [1]}}])
    assert beat.json()["stop"] == []
    row = await env.row()
    assert (row.status, row.stream, row.stats) == ("active", stream, {"fps": 59.9})

    r = await env.client.post("/api/v1/relay-node/end", headers=env.node.headers, json={
        "id": got["session_id"], "reason": "left", "failed": False, "stats": {"bytes_to_browser": 5}})
    assert r.status_code == 200
    row = await env.row()
    assert (row.status, row.end_reason, row.app_open) == ("closed", "left", True)
    logs = await env.logs()
    assert logs["sunshine.session_start"]["relay_node"]
    assert logs["sunshine.session_end"]["reason"] == "left"
    assert logs["sunshine.session_end"]["codec"] == "h264"
    assert not any(k.startswith("sunshine.session_") and k not in ("sunshine.session_start", "sunshine.session_end") for k in logs)


async def test_the_lease_is_kept_while_the_node_reports(env) -> None:
    await env.setup()
    got = (await env.redeem(await env.ticket(env.ann))).json()
    old = SS.datetime.now(SS.UTC) - SS.timedelta(seconds=14)
    await env.db.execute(update(SunshineSession).values(heartbeat_at=old))
    await env.db.commit()
    await env.node.beat([(got["session_id"], "active")])
    assert (await env.row()).heartbeat_at > old
    # 這時別人不能用同一台 PC，而且要說明是忙碌（不是票證錯誤）
    refused = await env.redeem(await env.ticket(env.bob))
    assert refused.json()["detail"]["code"] == "sun_busy"
    assert "user" not in refused.json()["detail"]["params"]
    # 節點不再回報：使用權交還
    await env.db.execute(update(RelaySession).values(last_beat_at=old - SS.timedelta(seconds=10)))
    await env.db.commit()
    await N.sweep()
    assert (await env.row()).id is not None
    rows = {r.id: r for r in (await env.db.execute(select(SunshineSession))).scalars()}
    assert {r.end_reason for r in rows.values()} == {"node_lost", "sun_busy"}


@pytest.mark.parametrize(("how", "expected"), [
    ("user", ("left", "user", True)), ("quit", ("user_quit", "user", False)), ("admin", ("admin", "admin", False)),
    ("superseded", ("superseded", "superseded", False)), ("permission", ("revoked", "revoked", False)),
    ("node_admin", ("admin", "admin", False)), ("ended", ("lost", None, False)),
])
async def test_who_ends_a_session_reaches_the_node(env, how, expected) -> None:
    await env.setup()
    got = (await env.redeem(await env.ticket(env.ann))).json()
    if how == "permission":
        await env.db.execute(update(type(env.ann)).where(type(env.ann).id == env.ann.id).values(is_active=False))
    elif how == "node_admin":
        await env.client.post(f"/api/v1/relay-nodes/sessions/{got['session_id']}/stop", headers=env.admin)
    elif how == "ended":
        await env.db.execute(update(SunshineSession).values(status="closed"))
    else:
        await env.db.execute(update(SunshineSession).values(
            stop_reason="user" if how == "quit" else how, stop_quit=how == "quit"))
    await env.db.commit()
    stop = (await env.node.beat([(got["session_id"], "active")])).json()["stop"]
    assert [(s["reason"], s["shown"], s["resumable"]) for s in stop] == [expected]


async def test_a_pc_that_is_off_gives_the_reservation_back(env) -> None:
    await env.setup()
    env.pc.online = False
    r = await env.redeem(await env.ticket(env.ann))
    assert r.status_code == 403
    assert r.json()["detail"]["code"].startswith("sun_host")
    row = await env.row()
    assert (row.status, row.end_reason) == ("failed", r.json()["detail"]["code"])
    assert (await env.logs())["sunshine.session_failed"]["reason"] == row.end_reason


@pytest.mark.parametrize("bad", [{"width": 1}, {"codecs": []}, {"codecs": ["x"]}, {"fps": "60"}])
async def test_a_bad_first_message_is_refused(env, bad) -> None:
    await env.setup()
    r = await env.redeem(await env.ticket(env.ann), **bad)
    assert r.json()["detail"]["code"] == "sun_protocol"


# ── 節點程式 ──

@pytest.mark.parametrize(("ours", "names"), [
    ("sunshine_proto.py", ["_input", "ClientFilter", "negotiated", "_FIXED", "_CODEC_MASKS", "_T_IDR", "_T_INPUT", "_PADS",
                                 "PROBE_MAX", "CLIENT_BINARY_MAX", "_TEXT_MAX_BYTES", "_PAD_STATE", "_PAD_ARRIVAL"]),
    ("sunshine_trace.py", ["Trace", "FRAMES_MAX", "PROBES_MAX", "_VIDEO_HEAD"]),
])
def test_the_node_has_the_same_filter_and_measurement(ours, names) -> None:
    root = Path(__file__).resolve().parents[2]
    renamed = {"_input": "_sun_input", "_TEXT": "_IN_TEXT"}

    class Clean(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.Name:
            node.id = renamed.get(node.id, node.id) if self.server else node.id
            return node

        def __init__(self, server: bool) -> None:
            self.server = server

    def parts(path: Path, server: bool) -> dict[str, str]:
        out: dict[str, str] = {}
        for n in ast.parse(path.read_text()).body:
            for d in ast.walk(n):                  # 說明文字的語言不同，不比
                if isinstance(d, ast.FunctionDef | ast.ClassDef) and ast.get_docstring(d) is not None:
                    d.body = d.body[1:]
            name = getattr(n, "name", None) or (n.targets[0].id if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) else None)
            if name:
                n = Clean(server).visit(n)
                if hasattr(n, "name"):
                    n.name = ""
                if isinstance(n, ast.Assign):
                    n = n.value
                out[name] = ast.dump(n)
        return out

    server = parts(root / "backend/app/services" / ours, True)
    node = parts(root / "agent/jt_ipam_relay.py", False)
    for name in names:
        assert node[renamed.get(name, name)] == server[name], name


class SunServer(FakeServer):
    def __init__(self, **spec: Any) -> None:
        super().__init__()
        self.spec = spec

    def call(self, method: str, path: str, body: Any = None, timeout: float = 15) -> dict[str, Any]:
        got = super().call(method, path, body, timeout)
        if path != "/redeem":
            return got
        return {"session_id": "00000000-0000-0000-0000-000000000001", "host_id": 7,
                "pc": {"address": PC, "port": 47989, "pairing": fake.PAIRING},
                "request": {"Request": {"host_id": 7, "app_id": DESKTOP, "width": 1280, "height": 720, "fps": 60,
                                        "bitrate": 15000, "supported_codecs": 1, "preferred_codecs": 1}},
                "stream": {"width": 1280, "height": 720, "fps": 60, "bitrate_kbps": 15000},
                "ready": {"app": "Desktop", "end_mode": "keep", "keep_seconds": 1800},
                "idle_seconds": 3600, "max_seconds": 7200, **self.spec}


@pytest_asyncio.fixture
async def gateway(tmp_path, monkeypatch):
    from app.core.config import get_settings
    async with running_gateway(tmp_path, monkeypatch) as gw:
        gw.pc(PC).paired = True
        port = int(get_settings().sunshine_gateway_url.rsplit(":", 1)[1])
        monkeypatch.setattr(R, "GATEWAY", ("127.0.0.1", port))
        yield gw


class Player:
    def __init__(self, ws: Any) -> None:
        self.ws, self.texts, self.blobs = ws, [], []

    async def read(self) -> None:
        with contextlib.suppress(websockets.ConnectionClosedError):
            async for m in self.ws:
                self.blobs.append(m) if isinstance(m, bytes) else self.texts.append(json.loads(m))

    def of(self, t: str) -> Any:
        return next((m for m in self.texts if m["t"] == t), None)


async def _play(r: Any, gw: Any) -> tuple[Any, Player, asyncio.Task[None]]:
    r.node.gateway_secret = gw.secret
    ws = await r.connect("sunshine")
    await ws.send(json.dumps({"t": "start", "ticket": ticket("sunshine"), **START}))
    p = Player(ws)
    return ws, p, asyncio.create_task(p.read())


async def test_the_player_sees_the_same_messages(tmp_path, gateway) -> None:
    server = SunServer()
    async with running(tmp_path, server) as r:
        ws, p, reading = await _play(r, gateway)
        await _until(lambda: len(p.blobs) >= 3 and p.of("trace"))
        assert [m["stage"] for m in p.texts if m["t"] == "stage"] == ["check", "host"]
        assert p.of("ready") == {
            "t": "ready", "codec": "h264", "width": 1280, "height": 720, "fps": 60, "bitrate_kbps": 15000, "app": "Desktop",
            "end_mode": "keep", "keep_seconds": 1800, "audio": {"sample_rate": 48000, "channels": 2, "samples_per_frame": 240}}
        assert p.blobs == [b"\x01\x01\x00\x00\x00\x00frame", b"\x02opus", b"\x10probe-1"]
        assert gateway.pongs == []                     # Gateway 的 ping 交給瀏覽器，不代答
        await ws.send(b"\x10probe-1")
        await ws.send(KEY_A)
        await _until(lambda: gateway.pongs and gateway.received)
        assert gateway.received == [KEY_A]
        await ws.send(json.dumps({"t": "first_frame", "ms": 812.4}))
        await ws.send(json.dumps({"t": "stats", "fps": 59.9}))
        await _until(lambda: any(s.get("stats") == {"fps": 59.9} and s["stream"]["first_frame_ms"] == 812
                                 for b in server.of("/beat") for s in b["sessions"]))
        await ws.send(json.dumps({"t": "leave"}))
        await asyncio.wait_for(reading, 20)
        assert p.of("ended") == {"t": "ended", "reason": "user", "resumable": True}
        assert ws.close_code == 1000
        await _until(lambda: server.of("/end"))
        assert gateway.received[1][9:10] == b"\x04"    # 按著的 A 有放開
    assert (server.of("/end")[0]["reason"], server.of("/end")[0]["failed"]) == ("left", False)


async def test_jt_ipam_ends_it_with_a_reason_for_the_player(tmp_path, gateway) -> None:
    server = SunServer()
    async with running(tmp_path, server) as r:
        ws, p, reading = await _play(r, gateway)
        await _until(lambda: p.of("ready"))
        server.stop = [{"id": "00000000-0000-0000-0000-000000000001", "reason": "superseded", "shown": "superseded",
                        "resumable": False}]
        await asyncio.wait_for(reading, 20)
        assert p.of("ended")["reason"] == "superseded"
        assert ws.close_code == 1000
        await _until(lambda: server.of("/end"))
        assert server.of("/end")[0]["reason"] == "superseded"


async def test_a_lost_node_lets_the_player_reconnect(tmp_path, gateway) -> None:
    """節點停止（更新、重開機）：不說「已結束」，直接以 1011 關閉，播放器會自己換一張票證重連。"""
    async with running(tmp_path, SunServer()) as r:
        ws, p, reading = await _play(r, gateway)
        await _until(lambda: p.of("ready"))
        for link in list(r.node.links.values()):
            link.stop("node_stopped")
        await asyncio.wait_for(reading, 20)
        assert p.of("ended") is None
        assert ws.close_code == 1011


async def test_idle_input_is_what_counts(tmp_path, gateway, monkeypatch) -> None:
    monkeypatch.setattr(R, "SUN_NOTICE", 2)
    server = SunServer(idle_seconds=4)
    async with running(tmp_path, server) as r:
        ws, p, reading = await _play(r, gateway)
        await asyncio.wait_for(reading, 30)
        assert p.of("notice")["code"] == "sun_idle_soon"
        assert p.of("ended") == {"t": "ended", "reason": "idle", "resumable": True}


async def test_input_outside_the_protocol_ends_the_session(tmp_path, gateway) -> None:
    server = SunServer()
    async with running(tmp_path, server) as r:
        ws, p, reading = await _play(r, gateway)
        await _until(lambda: p.of("ready"))
        await ws.send(b"\x00\x99\x99\x00\x00")
        await asyncio.wait_for(reading, 20)
        assert p.of("error")["code"] == "sun_protocol"
        await _until(lambda: server.of("/end"))
        assert (server.of("/end")[0]["reason"], server.of("/end")[0]["failed"]) == ("protocol", True)
    assert gateway.received == []


async def test_refusals_are_told_in_the_players_format(tmp_path, gateway) -> None:
    server = SunServer(pc={"address": "127.0.0.1", "port": 47989, "pairing": fake.PAIRING})
    async with running(tmp_path, server) as r:
        ws, p, reading = await _play(r, gateway)
        await asyncio.wait_for(reading, 20)
        assert (p.of("error")["code"], p.of("error")["detail"]) == ("relay_target_blocked", "127.0.0.1")
        async with r.connect("sunshine") as bad:
            await bad.send(json.dumps({"t": "start", "ticket": ticket("sunshine", "stolen"), **START}))
            assert json.loads(await bad.recv())["t"] == "stage"
            assert json.loads(await bad.recv())["code"] == "relay_ticket_invalid"
