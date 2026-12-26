"""轉送節點程式（agent/jt_ipam_relay.py node）：用真的 TLS、WebSocket 與假的 guacd、假的 jt-ipam 跑。

守的是：瀏覽器拿票證才進得來、使用者打的密碼不會送到 jt-ipam、只轉發允許的 guacd 指令、jt-ipam 說結束就結束、
jt-ipam 沒有回應就全部結束，以及節點自己擋掉不該連的位址。
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import hmac
import importlib.util
import json
import ssl
import sys
import time
from pathlib import Path
from typing import Any

import pytest
import websockets
from app.services import guacd as server_guacd

from tests.relay_helpers import make_cert
from tests.test_guacd import FakeGuacd

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("jt_ipam_relay_node", ROOT / "agent" / "jt_ipam_relay.py")
assert _spec
assert _spec.loader
R = importlib.util.module_from_spec(_spec)
sys.modules["jt_ipam_relay_node"] = R
_spec.loader.exec_module(R)

pytestmark = pytest.mark.anyio
FRAME = [R.guac_encode("size", "0", "800", "600"), R.guac_encode("sync", "7")]
CODES = {str(k): v for k, v in server_guacd.STATUS_CODES.items()}


KEY = "node-key-of-the-test"


def ticket(kind: str = "rdp", name: str = "good", key: str = KEY) -> str:
    token = name + base64.urlsafe_b64encode(hashlib.sha256(str(time.monotonic_ns()).encode()).digest()).decode()[:43 - len(name)]
    mac = hmac.new(hashlib.sha256(key.encode()).hexdigest().encode(), f"{kind}:{token}".encode(), hashlib.sha256)
    return token + base64.urlsafe_b64encode(mac.digest()[:16]).decode().rstrip("=")


class FakeServer:
    """假的 jt-ipam：票證 "good…" 有效，記下節點說過的每一句。"""

    key = KEY

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.stop: list[dict[str, str]] = []
        self.down = False
        self.target = "198.51.100.20"
        self.protocol = "rdp"

    def call(self, method: str, path: str, body: Any = None, timeout: float = 15) -> dict[str, Any]:
        if self.down:
            raise R.Unavailable("ConnectionRefusedError")
        self.calls.append((path, json.loads(json.dumps(body))))
        if path == "/beat":
            return {"stop": self.stop, "config": {"tls_source": "self_signed", "certificate": None}}
        if path == "/redeem":
            if not body["ticket"].startswith("good"):
                raise R.Refused("relay_ticket_invalid", "the ticket is not valid")
            if body["kind"] == "check":
                return {"answer": "A" * 32}
            return {"session_id": "00000000-0000-0000-0000-000000000001", "protocol": self.protocol, "host": self.target,
                    "port": 3389, "params": {"hostname": self.target, "port": "3389", "username": "alice", "password": ""},
                    "password_from_browser": True, "width": 800, "height": 600, "dpi": 96, "timezone": None,
                    "first_frame_seconds": 5, "client_opcodes": ["key", "mouse", "sync", "disconnect"],
                    "status_codes": CODES}
        return {"ok": True}

    def of(self, path: str) -> list[dict[str, Any]]:
        return [b for p, b in self.calls if p == path]


class Running:
    def __init__(self, node: Any, port: int, pem: str) -> None:
        self.node, self.port = node, port
        self.ssl = ssl.create_default_context(cadata=pem)

    def connect(self, kind: str, **kw: Any):  # type: ignore[no-untyped-def]
        return websockets.connect(f"wss://relay.example.net:{self.port}/relay/v1/{kind}", host="127.0.0.1", ssl=self.ssl,
                                  origin="https://ipam.example.net", max_size=None, **kw)


@contextlib.asynccontextmanager
async def running(tmp_path: Path, server: FakeServer):
    pem, key = make_cert(self_signed=True)
    (tmp_path / "self_signed-cert.pem").write_text(pem)
    (tmp_path / "self_signed-key.pem").write_text(key)
    node = R.Node(server, tmp_path)
    node.load_certificate()
    srv = await asyncio.start_server(node.client, "127.0.0.1", 0, ssl=node.context, limit=R.MAX_HEAD)
    task = asyncio.gather(node.report(), node.upkeep())
    try:
        yield Running(node, srv.sockets[0].getsockname()[1], pem)
    finally:
        task.cancel()
        srv.close()
        for link in list(node.links.values()):
            link.stop("node_stopped")
        if node.tasks:
            await asyncio.wait(set(node.tasks), timeout=5)


async def _first(ws: Any, name: str = "good", **config: Any) -> None:
    await ws.send(json.dumps({"ticket": ticket(name=name), "username": "alice", "width": 800, "height": 600, **config}))


async def _until(check: Any, seconds: float = 20) -> None:
    async with asyncio.timeout(seconds):
        while not check():                    # noqa: ASYNC110
            await asyncio.sleep(0.05)


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(R, "BEAT_SECONDS", 0.2)


async def test_the_guacamole_codec_is_the_same_as_the_servers() -> None:
    text = "".join(server_guacd.encode(*i) for i in (["size", "0", "10"], ["clipboard", "中文，😀;.,"], ["x", ""]))
    assert "".join(R.guac_encode(*i) for i in (["size", "0", "10"], ["clipboard", "中文，😀;.,"], ["x", ""])) == text
    for step in (1, 2, 5, 1000):
        ours, theirs = R.GuacParser(), server_guacd.Parser()
        a = [i for n in range(0, len(text), step) for i in ours.feed(text[n:n + step])]
        b = [i for n in range(0, len(text), step) for i in theirs.feed(text[n:n + step])]
        assert a == b
        assert len(a) == 3


async def test_a_connection_from_ticket_to_report(tmp_path, monkeypatch) -> None:
    server = FakeServer()
    async with FakeGuacd(FRAME) as guacd, running(tmp_path, server) as r:
        monkeypatch.setattr(R, "GUACD", ("127.0.0.1", guacd.port))
        async with r.connect("rdp") as ws:
            await _first(ws, password="S3cret")
            assert json.loads(await ws.recv()) == {"type": "status", "state": "connecting"}
            assert json.loads(await ws.recv())["state"] == "connected"
            assert await ws.recv() == "".join(FRAME)
            await _until(lambda: any(s["state"] == "active" for b in server.of("/beat") for s in b["sessions"]))
            await ws.send(R.guac_encode("key", "65", "1") + R.guac_encode("connect", "evil") + R.guac_encode("select", "ssh"))
            await _until(lambda: ["key", "65", "1"] in guacd.received)
        await _until(lambda: server.of("/end"))
    connects = [i for i in guacd.received if i[0] == "connect"]
    assert len(connects) == 1
    assert "S3cret" in connects[0]                              # 密碼交給本機的 guacd …
    assert "S3cret" not in json.dumps(server.calls)             # … 從來沒有送到 jt-ipam
    assert [i[1] for i in guacd.received if i[0] == "select"].count("ssh") == 0
    redeemed = server.of("/redeem")[0]
    assert redeemed["origin"] == "https://ipam.example.net"
    assert redeemed["client_ip"] == "127.0.0.1"
    end = server.of("/end")[0]
    assert end["reason"] == "closed"
    assert end["failed"] is False
    assert end["stats"]["bytes_to_browser"] > 0


async def test_jt_ipam_ends_a_connection(tmp_path, monkeypatch) -> None:
    server = FakeServer()
    async with FakeGuacd(FRAME) as guacd, running(tmp_path, server) as r:
        monkeypatch.setattr(R, "GUACD", ("127.0.0.1", guacd.port))
        async with r.connect("rdp") as ws:
            await _first(ws)
            for _ in range(3):
                await ws.recv()
            server.stop = [{"id": "00000000-0000-0000-0000-000000000001", "reason": "account_inactive"}]
            with pytest.raises(websockets.ConnectionClosed) as e:
                await asyncio.wait_for(ws.recv(), 20)
        assert (e.value.rcvd.code, e.value.rcvd.reason) == (4403, "access revoked: account_inactive")
        await _until(lambda: server.of("/end"))
        assert server.of("/end")[0]["reason"] == "account_inactive"


async def test_everything_ends_when_jt_ipam_does_not_answer(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(R, "SERVER_LOST_SECONDS", 1.0)
    server = FakeServer()
    async with FakeGuacd(FRAME) as guacd, running(tmp_path, server) as r:
        monkeypatch.setattr(R, "GUACD", ("127.0.0.1", guacd.port))
        async with r.connect("rdp") as ws:
            await _first(ws)
            for _ in range(3):
                await ws.recv()
            server.down = True
            with pytest.raises(websockets.ConnectionClosed) as e:
                await asyncio.wait_for(ws.recv(), 20)
        assert (e.value.rcvd.code, e.value.rcvd.reason) == (1011, "server_lost")


async def test_guacds_reason_reaches_the_page(tmp_path, monkeypatch) -> None:
    server = FakeServer()
    script = [R.guac_encode("error", "Authentication failure", str(0x0301))]
    async with FakeGuacd(script) as guacd, running(tmp_path, server) as r:
        monkeypatch.setattr(R, "GUACD", ("127.0.0.1", guacd.port))
        async with r.connect("rdp") as ws:
            await _first(ws)
            await ws.recv()
            msg = json.loads(await ws.recv())
        assert (msg["type"], msg["code"]) == ("error", "guacd_unauthorized")
        await _until(lambda: server.of("/end"))
        assert server.of("/end")[0] | {"stats": None} == {
            "id": "00000000-0000-0000-0000-000000000001", "reason": "guacd_unauthorized", "failed": True, "stats": None}


async def test_bad_tickets_and_first_messages_are_refused(tmp_path) -> None:
    server = FakeServer()
    async with running(tmp_path, server) as r:
        async with r.connect("rdp") as ws:
            await _first(ws, "stolen")
            await ws.recv()
            assert json.loads(await ws.recv())["code"] == "relay_ticket_invalid"
        for text in ("not json", json.dumps([1]), json.dumps({"ticket": 5}), json.dumps({"username": "a"})):
            async with r.connect("rdp") as ws:
                await ws.send(text)
                with pytest.raises(websockets.ConnectionClosed) as e:
                    await ws.recv()
                assert e.value.rcvd.code == 4400
        assert len(server.of("/redeem")) == 1
        with pytest.raises(websockets.InvalidStatus) as bad:
            async with r.connect("ssh"):
                pass
        assert bad.value.response.status_code == 404


async def test_made_up_tickets_never_reach_jt_ipam(tmp_path) -> None:
    """沒有登入的人不可以讓節點一直去問 jt-ipam：額度用完，節點的回報就會被擋下來，所有連線都會結束。"""
    from app.models.relay_node import RelayNode
    from app.services import relay_nodes as N

    server = FakeServer()
    async with running(tmp_path, server) as r:
        real = N._signed(RelayNode(key_hash=N.hash_key(KEY)), "rdp")
        for wrong in ("x" * 16, "x" * 65, real[:-1] + ("A" if real[-1] != "A" else "B"), ticket("vnc"),
                      ticket(key="another node")):
            async with r.connect("rdp") as ws:
                await ws.send(json.dumps({"ticket": wrong}))
                assert json.loads(await ws.recv())["code"] == "relay_ticket_invalid"
        async with r.connect("sunshine") as ws:
            await ws.send(json.dumps({"ticket": "x" * 65}))
            assert json.loads(await ws.recv())["code"] == "sun_ticket_invalid"
        assert not server.of("/redeem")
        for _ in range(2):                                # 真的票證會去問，但同一張只問一次
            async with r.connect("rdp") as ws:
                await ws.send(json.dumps({"ticket": real}))
                await ws.recv()
        assert [b["ticket"] for b in server.of("/redeem")] == [real]
        assert not r.node.waiting


async def _raw(r: Running, kind: str = "rdp") -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    rd, w = await asyncio.open_connection("127.0.0.1", r.port, ssl=r.ssl, server_hostname="relay.example.net")
    w.write((f"GET /relay/v1/{kind} HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
             f"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {'A' * 22}==\r\n\r\n").encode())
    await rd.readuntil(b"\r\n\r\n")
    return rd, w


async def test_tiny_or_huge_first_messages_do_not_hold_up_the_node(tmp_path) -> None:
    async with running(tmp_path, FakeServer()) as r:
        for head, more in ((b"\x01\x80" + b"\0" * 4, (b"\x00\x80" + b"\0" * 4) * 20_000),      # 內容是空的片段
                           (b"\x01\xfe\xff\xff" + b"\0" * 4, b"")):                            # 宣稱 64 KB
            rd, w = await _raw(r)
            began = time.monotonic()
            w.write(head + more)
            assert await asyncio.wait_for(rd.read(), 20) == b""                                 # 直接斷線
            assert time.monotonic() - began < 5
            w.close()
        await _until(lambda: not r.node.waiting)


async def test_one_address_cannot_take_every_place(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(R, "MAX_WAITING_EACH", 2)
    async with running(tmp_path, FakeServer()) as r:
        held = [await _raw(r) for _ in range(2)]
        with pytest.raises((asyncio.IncompleteReadError, ConnectionError)):
            await _raw(r)
        for _rd, w in held:
            w.close()
        await _until(lambda: not r.node.waiting)
        (await _raw(r))[1].close()


async def test_slow_checks_do_not_delay_the_reports(tmp_path, monkeypatch) -> None:
    async def slow(_self: Any) -> dict[str, object]:
        await asyncio.sleep(3600)
        return {}

    monkeypatch.setattr(R.Node, "_status", slow)
    server = FakeServer()
    async with running(tmp_path, server):
        await _until(lambda: len(server.of("/beat")) > 5)
        assert not any("status" in b for b in server.of("/beat"))


async def test_the_test_from_the_management_page(tmp_path) -> None:
    async with running(tmp_path, FakeServer()) as r, r.connect("check") as ws:
        await ws.send(json.dumps({"ticket": ticket("check")}))
        assert json.loads(await ws.recv()) == {"type": "answer", "answer": "A" * 32}


@pytest.mark.parametrize(("address", "allow", "blocked"), [
    ("127.0.0.1", "", True), ("::1", "", True), ("::ffff:127.0.0.1", "", True), ("169.254.169.254", "", True),
    ("224.0.0.1", "", True), ("0.0.0.0", "", True), ("example.net", "", True),  # noqa: S104
    ("198.51.100.20", "", False), ("198.51.100.20", "198.51.100.0/24, 203.0.113.0/24", False),
    ("192.0.2.9", "198.51.100.0/24", True), ("2001:db8::5", "2001:db8::/32", False),
])
async def test_the_node_never_connects_to_itself(monkeypatch, address, allow, blocked) -> None:
    monkeypatch.setenv("JT_IPAM_RELAY_ALLOW", allow)
    assert R._blocked_target(address) is blocked


async def test_a_blocked_target_is_reported_and_guacd_is_not_asked(tmp_path, monkeypatch) -> None:
    server = FakeServer()
    server.target = "127.0.0.1"
    async with FakeGuacd(FRAME) as guacd, running(tmp_path, server) as r:
        monkeypatch.setattr(R, "GUACD", ("127.0.0.1", guacd.port))
        async with r.connect("rdp") as ws:
            await _first(ws)
            await ws.recv()
            assert json.loads(await ws.recv())["code"] == "relay_target_blocked"
        assert not [i for i in guacd.received if i[0] == "connect"]


async def test_the_websocket_client_talks_to_a_standard_server() -> None:
    async def echo(ws: Any) -> None:
        async for m in ws:
            await ws.send(m)

    async with websockets.serve(echo, "127.0.0.1", 0, max_size=None) as srv:
        ws = await R.connect_websocket("127.0.0.1", srv.sockets[0].getsockname()[1], "/x", {"X-Test": "1"}, limit=1 << 20)
        for data in (b"", b"a" * 125, b"b" * 126, b"c" * 70_000):
            await ws.send(data)
            assert await ws.receive() == (R._BINARY, data)
        await ws.send("文字")
        assert await ws.receive() == (R._TEXT, "文字".encode())
        await ws.close()


async def test_a_new_certificate_is_used_without_a_restart(tmp_path) -> None:
    pem, key = make_cert()
    server = FakeServer()
    real = server.call

    def call(method: str, path: str, body: Any = None, timeout: float = 15) -> dict[str, Any]:
        if path == "/certificate":
            return {"fingerprint": "f1", "chain_pem": pem, "key_pem": key}
        got = real(method, path, body, timeout)
        return got | {"config": {"tls_source": "managed", "certificate": "f1"}} if path == "/beat" else got

    server.call = call  # type: ignore[method-assign]
    async with running(tmp_path, server) as r:
        await _until(lambda: r.node.cert_loaded and r.node.cert_loaded[0] == "managed")
        any_cert = ssl.create_default_context()
        any_cert.check_hostname, any_cert.verify_mode = False, ssl.CERT_NONE
        _rd, w = await asyncio.open_connection("127.0.0.1", r.port, ssl=any_cert)
        assert w.get_extra_info("ssl_object").getpeercert(True) == ssl.PEM_cert_to_DER_cert(pem)
        w.close()
        await _until(lambda: any(b["status"]["cert_pem"].strip() == pem.strip()
                                 for b in server.of("/beat") if "status" in b))
    assert (tmp_path / "managed-key.pem").stat().st_mode & 0o777 == 0o600


