"""Sunshine 測試共用：假 Gateway（scripts/sunshine-test-target）、假 Redis、測試資料。"""
from __future__ import annotations

import importlib.util
import json
import sys
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from aiohttp.test_utils import TestServer
from sqlalchemy import select

from app.core.security import encrypt_secret
from app.models.address import IPAddress
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.sunshine import SunshineGrant, SunshineHost, SunshinePairing
from app.models.user import User

_path = Path(__file__).resolve().parents[2] / "scripts" / "sunshine-test-target" / "fake_gateway.py"
_spec = importlib.util.spec_from_file_location("sunshine_fake_gateway", _path)
assert _spec and _spec.loader
fake = importlib.util.module_from_spec(_spec)
sys.modules["sunshine_fake_gateway"] = fake
_spec.loader.exec_module(fake)
FakeGateway = fake.FakeGateway

DESKTOP, VMON = 881448767, 1093255277
APPS = [
    {"id": "desk", "app_id": DESKTOP, "name": "Desktop", "note": "", "end_mode": "keep", "keep_seconds": 1800},
    {"id": "vmon", "app_id": VMON, "name": "Virtual Monitor", "note": "", "end_mode": "quit", "keep_seconds": 60},
]


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, Any] = {}
        self.ttl: dict[str, int] = {}

    async def set(self, key: str, value: Any, ex: int | None = None, nx: bool = False) -> bool | None:
        if nx and key in self.store:
            return None
        self.store[key] = value.encode() if isinstance(value, str) else value
        if ex:
            self.ttl[key] = ex
        return True

    async def get(self, key: str):
        return self.store.get(key)

    async def delete(self, *keys: str) -> None:
        for k in keys:
            self.store.pop(k, None)

    async def eval(self, _script: str, _numkeys: int, key: str, *_a: Any):
        return self.store.pop(key, None)


async def make_user(db, *, admin: bool = False) -> User:
    u = User(username=f"u-{uuid.uuid4().hex[:8]}", email=f"{uuid.uuid4().hex[:8]}@example.invalid",
             password_hash="x", auth_provider="local", is_active=True, is_admin=admin)
    db.add(u)
    await db.flush()
    return u


async def make_ip(db, ip: str = "198.51.100.20") -> IPAddress:
    sec = Section(name=f"sec-{uuid.uuid4().hex[:6]}")
    db.add(sec)
    await db.flush()
    sub = Subnet(section_id=sec.id, cidr="198.51.100.0/24")
    db.add(sub)
    await db.flush()
    row = IPAddress(subnet_id=sub.id, ip=ip, state="active")
    db.add(row)
    await db.flush()
    return row


async def add_pairing(db, host_id: int, address: str) -> None:
    """已經存下來的配對資料（重複給同一個編號就換掉）。"""
    enc, nonce = encrypt_secret(json.dumps(fake.PAIRING), aad=f"sunshine_pairing:{host_id}".encode())
    await db.merge(SunshinePairing(id=host_id, address=address, http_port=47989, data_enc=enc, data_nonce=nonce))
    await db.flush()


async def pairings(db) -> set[int]:
    """資料庫裡存著的配對編號。"""
    return set((await db.execute(select(SunshinePairing.id))).scalars())


async def make_host(db, ip: IPAddress, gw: Any = None, *, grant: list[User] = (), paired: bool = True,  # type: ignore[assignment]
                    **kw: Any) -> SunshineHost:
    """一台已配對的 PC；給了假 Gateway 就一併在那邊建好。"""
    address = str(ip.ip).split("/")[0]
    host = SunshineHost(address_id=ip.id, enabled=True, apps=[dict(a) for a in APPS], **kw)
    if paired:
        uid = "ABCDEF0123456789"
        host.pair_state, host.gateway_host_id, host.host_name = "paired", 2_150_337_724, "GAMING-PC"
        host.paired_address = address
        if gw is not None:
            uid = (gw.pcs.get(address) or gw.pc(address)).unique_id
            gw.pcs[address].paired = True
            await add_pairing(db, 2_150_337_724, address)
        host.host_unique_id = uid
    db.add(host)
    await db.flush()
    for u in grant:
        db.add(SunshineGrant(host_id=host.id, user_id=u.id))
    await db.commit()
    return host


@asynccontextmanager
async def running_gateway(tmp_path: Path, monkeypatch: Any) -> AsyncIterator[Any]:
    """起一個假 Gateway，並把 jt-ipam 的設定指過去。"""
    from app.core.config import get_settings
    from app.services import sunshine_gateway

    gw = FakeGateway()
    server = TestServer(gw.app(), host="127.0.0.1")
    await server.start_server()
    secret = tmp_path / "secret"
    secret.write_text(gw.secret + "\n")
    monkeypatch.setattr(get_settings(), "sunshine_gateway_url", f"http://127.0.0.1:{server.port}")
    monkeypatch.setattr(get_settings(), "sunshine_gateway_secret_file", str(secret))
    sunshine_gateway._drafts.clear()

    async def nothing(_address: str, _port: int) -> None: ...
    monkeypatch.setattr(sunshine_gateway, "clear_pending", nothing)      # 測試位址連不到，別等逾時
    try:
        yield gw
    finally:
        await server.close()
