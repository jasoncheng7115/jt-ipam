#!/usr/bin/env python3
"""測試用的假 Sunshine Gateway：照啟動器（agent/jt_ipam_relay.py gateway）與真正 Gateway 的 API 回答，PC 都是假的。

單元測試直接用 `FakeGateway`；也可以單獨執行（給瀏覽器測試用）：
    python3 fake_gateway.py --port 18111 --secret 0123456789abcdef0123
不會有真的畫面，影像與聲音是固定的幾個 byte。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import secrets
from dataclasses import dataclass, field

from aiohttp import WSMsgType, web


PAIRING = {"client_private_key": "FAKE KEY", "client_certificate": "FAKE CERT", "server_certificate": "FAKE PC CERT"}


@dataclass
class FakePC:
    address: str
    unique_id: str = field(default_factory=lambda: secrets.token_hex(8).upper())
    name: str = "GAMING-PC"
    online: bool = True
    paired: bool = False
    current_game: int = 0
    apps: list[dict] = field(default_factory=lambda: [
        {"app_id": 881448767, "title": "Desktop", "is_hdr_supported": False},
        {"app_id": 1093255277, "title": "Virtual Monitor", "is_hdr_supported": False},
    ])
    cancels: int = 0
    cancel_works: bool = True
    start_works: bool = True


class FakeGateway:
    def __init__(self, secret: str = "s" * 32) -> None:
        self.secret = secret
        self.tokens: set[str] = set()
        self.pcs: dict[str, FakePC] = {}
        self.hosts: dict[int, str] = {}          # host_id → address（開著的行程）
        self.opened: list[dict] = []             # 每次要求開行程帶的內容
        self.legacy: dict[str, dict] = {}        # 舊版留下的配對檔
        self.legacy_dropped = 0
        self.problem: str | None = None
        self.pair_answer: asyncio.Future | None = None   # 測試設定配對結果（True／False）
        self.pin = "4821"
        self.requests: list[dict] = []           # 每次啟動串流收到的內容
        self.received: list[bytes] = []          # 串流中收到的 binary
        self.pongs: list[bytes] = []
        self.streams: list[web.WebSocketResponse] = []
        self.closed = 0

    # ── 測試用 ──
    def pc(self, address: str, **kw) -> FakePC:
        self.pcs[address] = FakePC(address, **kw)
        return self.pcs[address]

    def app(self) -> web.Application:
        app = web.Application(middlewares=[self._auth])
        r = app.router
        r.add_get("/v1/health", self._health)
        r.add_get("/v1/legacy", self._legacy)
        r.add_delete("/v1/legacy", self._drop_legacy)
        r.add_post("/v1/pc/{id}", self._open)
        r.add_delete("/v1/pc/{id}", self._close)
        r.add_get("/v1/pc/{id}/pairing", self._pairing)
        r.add_post("/v1/pc/{id}/pairing", self._ok)
        r.add_get("/api/host", self._host)
        r.add_get("/api/apps", self._apps)
        r.add_post("/api/pair", self._pair)
        r.add_post("/api/host/cancel", self._cancel)
        r.add_get("/api/host/stream/web_socket", self._stream)
        return app

    @web.middleware
    async def _auth(self, request, handler):
        if request.path.startswith("/v1/"):
            if request.headers.get("Authorization") != f"Bearer {self.secret}":
                return web.json_response({"error": "wrong secret"}, status=401)
        elif request.cookies.get("mlSession") not in self.tokens:
            raise web.HTTPUnauthorized
        return await handler(request)

    async def _health(self, _request):
        return web.json_response({"ok": self.problem is None, "problem": self.problem, "running": len(self.hosts)})

    async def _legacy(self, _request):
        return web.json_response({"hosts": self.legacy})

    async def _drop_legacy(self, _request):
        self.legacy, self.legacy_dropped = {}, self.legacy_dropped + 1
        return web.json_response({})

    async def _open(self, request):
        body = await request.json()
        self.opened.append(body)
        self.hosts[int(request.match_info["id"])] = body["address"]
        token = secrets.token_hex(16)
        self.tokens.add(token)
        return web.json_response({"port": request.url.port, "session": token})

    async def _close(self, request):
        self.hosts.pop(int(request.match_info["id"]), None)
        return web.json_response({})

    async def _pairing(self, request):
        pc = self.pcs.get(self.hosts.get(int(request.match_info["id"]), ""))
        if pc is None:
            return web.json_response({"error": "no such process"}, status=404)
        return web.json_response({"pairing": dict(PAIRING) if pc.paired else None})

    async def _ok(self, _request):
        return web.json_response({})

    def _by_id(self, raw) -> FakePC:
        address = self.hosts.get(int(raw))
        if address is None or address not in self.pcs:
            raise web.HTTPNotFound(text="host not found")
        return self.pcs[address]

    def _detail(self, host_id: int, pc: FakePC) -> dict:
        return {"host_id": host_id, "owner": "Global", "name": pc.name,
                "paired": "Paired" if pc.paired else "NotPaired",
                "server_state": None if not pc.online else "Busy" if pc.current_game else "Free",
                "address": pc.address, "http_port": 47989, "https_port": 47984, "version": "7.1.431.-1",
                "unique_id": pc.unique_id, "current_game": pc.current_game}

    async def _host(self, request):
        host_id = int(request.query["host_id"])
        return web.json_response({"host": self._detail(host_id, self._by_id(host_id))})

    async def _apps(self, request):
        pc = self._by_id(request.query["host_id"])
        if not pc.paired:
            raise web.HTTPForbidden
        if not pc.online:
            raise web.HTTPInternalServerError
        return web.json_response({"apps": pc.apps})

    async def _pair(self, request):
        host_id = int((await request.json())["host_id"])
        pc = self._by_id(host_id)
        resp = web.StreamResponse()
        await resp.prepare(request)
        await resp.write(json.dumps({"Pin": self.pin}).encode() + b"\n")
        self.pair_answer = asyncio.get_running_loop().create_future()
        pc.paired = bool(await self.pair_answer)
        await resp.write(json.dumps({"Paired": self._detail(host_id, pc)} if pc.paired else "PairError").encode() + b"\n")
        return resp

    async def _cancel(self, request):
        pc = self._by_id((await request.json())["host_id"])
        pc.cancels += 1
        if pc.cancel_works:
            pc.current_game = 0
        return web.json_response({"success": pc.cancel_works})

    async def _stream(self, request):
        ws = web.WebSocketResponse(autoping=False)
        await ws.prepare(request)
        req = json.loads((await ws.receive(timeout=10)).data)["Request"]
        self.requests.append(req)
        pc = self._by_id(req["host_id"])
        if not pc.paired or not pc.online or not pc.start_works:
            await ws.close()
            return ws
        pc.current_game = pc.current_game or req["app_id"]
        await ws.send_str(json.dumps({"Response": {
            # 真的 Gateway 不看 preferred_codecs，挑支援清單裡最新的
            "video_codec": 1 << (req["supported_codecs"].bit_length() - 1), "audio_sample_rate": 48000,
            "audio_channel_count": 2, "audio_samples_per_frame": 240, "app_name": "Desktop"}}))
        self.streams.append(ws)
        await ws.send_bytes(b"\x01\x01\x00\x00\x00\x00frame")
        await ws.send_bytes(b"\x02opus")
        await ws.send_str(json.dumps({"Stats": {"RelayRtt": {"rtt_ms": 3.2, "rtt_variance_ms": 0.4}}}))
        await ws.ping(b"probe-1")
        async for m in ws:
            if m.type == WSMsgType.BINARY:
                self.received.append(m.data)
            elif m.type == WSMsgType.PONG:
                self.pongs.append(m.data)
        self.closed += 1
        self.streams.remove(ws)
        return ws


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18111)
    ap.add_argument("--secret", required=True)
    ap.add_argument("--pc", action="append", default=[], help="address of a fake PC, already paired")
    a = ap.parse_args()
    gw = FakeGateway(a.secret)
    for addr in a.pc:
        gw.pc(addr)

    async def auto_pair() -> None:               # 單獨執行時，配對 5 秒後自動成功
        while True:
            await asyncio.sleep(5)
            if gw.pair_answer is not None and not gw.pair_answer.done():
                gw.pair_answer.set_result(True)

    async def background(_app):
        t = asyncio.create_task(auto_pair())
        yield
        t.cancel()
    app = gw.app()
    app.cleanup_ctx.append(background)
    web.run_app(app, host="127.0.0.1", port=a.port)


if __name__ == "__main__":
    main()
