"""源碼審查（2027-01，codex）在主控台、代理與轉送節點找到、確認成立的問題。"""
from __future__ import annotations

import asyncio
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncssh
import pytest
from app.core import console_guard
from app.core.security import hash_api_token
from app.models.user import APIToken
from app.services import guacd
from app.services import sftp as svc

from tests.relay_helpers import *  # noqa: F403  (載入轉送節點程式的路徑設定)
from tests.test_console_guard import _setup
from tests.test_rbac_dns_objects import _user
from tests.test_relay_node_program import R
from tests.test_sftp_transfer import _client, sftp_server  # noqa: F401  (fixture)

ENDPOINTS = Path(__file__).resolve().parents[1] / "app" / "api" / "v1" / "endpoints"


async def _token(s, user, scopes: list[str]) -> tuple[str, APIToken]:
    raw = f"jt_{uuid.uuid4().hex}{uuid.uuid4().hex}"
    t = APIToken(user_id=user.id, name="t", token_hash=hash_api_token(raw), token_prefix=raw[:8], scopes=scopes,
                 expires_at=datetime.now(UTC) + timedelta(days=1))
    s.add(t)
    await s.commit()
    return raw, t


async def test_a_console_opened_with_an_api_token_ends_with_that_token(db_session) -> None:
    u, ip = await _setup(db_session)
    _raw, t = await _token(db_session, u, [])
    request = type("R", (), {"state": type("S", (), {"session_id": None, "api_token": t})()})()
    sid = console_guard.ticket_fields(request)["sid"]
    assert len(sid) <= 64                                     # 轉送節點的連線紀錄欄位放得下
    check = lambda: console_guard.revoked_reason("ssh", u.id, ip.id, sid)  # noqa: E731
    assert await check() is None
    t.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()
    assert await check() == "session_revoked"
    t.expires_at, t.revoked_at = datetime.now(UTC) + timedelta(days=1), datetime.now(UTC)
    await db_session.commit()
    assert await check() == "session_revoked"


@pytest.mark.parametrize("make", [guacd.Parser, R.GuacParser], ids=["server", "relay"])
def test_an_unfinished_instruction_cannot_grow_without_a_limit(make) -> None:
    part = "60000." + "x" * 60000 + ","
    with pytest.raises(ValueError):
        p = make()
        for _ in range(40):
            p.feed(part + "5.ab")                             # 每次都停在一個部分的中間
            p.feed("cde,")
    with pytest.raises(ValueError):
        p = make()
        for _ in range(5000):
            p.feed("0.,")                                     # 很多空的部分
    p = make()                                                # 上限是一條一條算的
    for _ in range(40):
        assert p.feed(part[:-1] + ";") == [["x" * 60000]]


async def test_too_many_open_streams_end_the_connection() -> None:
    class Ws:
        def __init__(self) -> None:
            self.n = 0

        async def send_text(self, _t: str) -> None: ...

        async def receive_text(self) -> str:
            self.n += 1
            return guacd.encode("argv", str(self.n), "text/plain", "font-size")

    class Reader:
        def at_eof(self) -> bool:
            return False

    class Conn:
        reader = Reader()

        async def read_chunk(self) -> str:
            await asyncio.sleep(3600)
            return ""

        async def send_raw(self, _t: str) -> None: ...

        async def send(self, *_a: object) -> None: ...

    ws = Ws()
    r = await asyncio.wait_for(guacd.relay(ws, Conn(), argv_allow={"font-size": lambda _v: True}), 10)
    assert r.ended_by == "client" and ws.n <= 64


def test_the_relay_connects_guacd_only_to_the_checked_address() -> None:
    from app.api.v1.endpoints.rdp_console import guacd_rdp_params
    from app.api.v1.endpoints.vnc_console import guacd_vnc_params
    for p in (guacd_rdp_params("192.0.2.9", 3389, "u", "p", "d", paste=True), guacd_vnc_params("192.0.2.9", 5900, "u", "p")):
        assert R._guacd_params(p, "192.0.2.9", int(p["port"])) == p          # 正常的參數一個都沒少
        got = R._guacd_params({**p, "hostname": "127.0.0.1", "port": "22", "gateway-hostname": "127.0.0.1", "sftp-hostname": "x"}, "192.0.2.9", 3389)
        assert (got["hostname"], got["port"]) == ("192.0.2.9", "3389") and not any("-hostname" in k for k in got)


async def test_overwriting_a_private_file_is_private_from_the_first_byte(sftp_server) -> None:  # noqa: F811
    port, root = sftp_server
    (root / "key").write_bytes(b"OLD")
    (root / "key").chmod(0o600)
    conn, sftp = await _client(port)
    try:
        t = await svc.begin_upload(sftp, "/key", on_conflict="overwrite")
        async with await svc.open_upload(sftp, t) as fh:
            await fh.write(b"NEW")
            tmp = next(p for p in root.iterdir() if "jtipam" in p.name)
            assert tmp.stat().st_mode & 0o077 == 0
        await svc.finish_upload(sftp, t)
        assert (root / "key").read_bytes() == b"NEW" and (root / "key").stat().st_mode & 0o777 == 0o600
        # 新檔案照伺服器的預設權限
        t = await svc.begin_upload(sftp, "/new.txt", on_conflict=None)
        async with await svc.open_upload(sftp, t) as fh:
            await fh.write(b"X")
        await svc.finish_upload(sftp, t)
        assert (root / "new.txt").stat().st_mode & 0o777 != 0o600
        # 最後一步失敗：原本的檔案不動，暫存檔不留下
        t = await svc.begin_upload(sftp, "/key", on_conflict="overwrite")
        async with await svc.open_upload(sftp, t) as fh:
            await fh.write(b"LATER")

        class Refusing:
            def __getattr__(self, name):  # type: ignore[no-untyped-def]
                return getattr(sftp, name)

            async def posix_rename(self, *_a):  # type: ignore[no-untyped-def]
                raise asyncssh.SFTPPermissionDenied("no")
        with pytest.raises(asyncssh.SFTPPermissionDenied):
            await svc.finish_upload(Refusing(), t)
        assert (root / "key").read_bytes() == b"NEW" and not [p for p in root.iterdir() if "jtipam" in p.name]

        # 伺服器不收 chmod 又不說檔案是什麼權限：不取代
        class Silent(Refusing):
            async def chmod(self, *_a):  # type: ignore[no-untyped-def]
                raise asyncssh.SFTPPermissionDenied("no")

            async def stat(self, *_a):  # type: ignore[no-untyped-def]
                return asyncssh.SFTPAttrs()
        t = await svc.begin_upload(sftp, "/key", on_conflict="overwrite")
        async with await svc.open_upload(sftp, t) as fh:
            await fh.write(b"LATER")
        with pytest.raises(svc.SftpError):
            await svc.finish_upload(Silent(), t)
        assert (root / "key").read_bytes() == b"NEW"

        # 沒有 posix-rename 的伺服器：原檔刪了、連線卻在這時中斷 → 暫存檔是唯一一份，不可以跟著刪
        class Old(Refusing):
            async def posix_rename(self, *_a):  # type: ignore[no-untyped-def]
                raise asyncssh.SFTPOpUnsupported("no")

            async def remove(self, path):  # type: ignore[no-untyped-def]
                await sftp.remove(path)
                if path == t.final_path:
                    raise asyncio.CancelledError
        t = await svc.begin_upload(sftp, "/key", on_conflict="overwrite")
        async with await svc.open_upload(sftp, t) as fh:
            await fh.write(b"LAST")
        with pytest.raises(asyncio.CancelledError):
            await svc.finish_upload(Old(), t)
        assert [p.read_bytes() for p in root.iterdir() if "jtipam" in p.name] == [b"LAST"]
    finally:
        conn.close()


async def test_a_read_only_token_cannot_read_a_key_that_allows_changes(client, db_session) -> None:
    u = await _user(db_session)
    u.is_admin = True
    await db_session.commit()
    ro, _ = await _token(db_session, u, ["read"])
    rw, _ = await _token(db_session, u, [])
    for path in ("/api/v1/system/llm/mcp-key", "/api/v1/system/graylog-dsv/token", "/api/v1/system/warroom/token"):
        assert (await client.get(path, headers={"Authorization": f"Bearer {ro}"})).status_code == 403, path
        assert (await client.get(path, headers={"Authorization": f"Bearer {rw}"})).status_code in (200, 404), path


def test_every_endpoint_that_shows_a_key_refuses_read_only_tokens() -> None:
    """顯示金鑰的 GET 端點都有寫稽核，照那個動作名稱找；新加的忘了掛檢查，這裡擋。"""
    found = 0
    for f in ENDPOINTS.glob("*.py"):
        src = f.read_text(encoding="utf-8")
        for m in re.finditer(r"@\w+\.get\((.*?)\n(?=@\w+\.(?:get|post|put|patch|delete|websocket)\(|\Z)", src, re.S):
            if re.search(r'"(secret_view|view_agent_key|cert_agent_key_view)"', m[0]):
                found += 1
                assert "no_readonly_reveal" in m[0].split("async def", 1)[0], f"{f.name}: {m[0][:80]}"
    assert found >= 6


async def test_a_ticket_is_worth_nothing_once_its_token_is_revoked(db_session) -> None:
    """ticket 發出之後、連上之前權杖就撤銷了：兌換時就拒絕，不等看守的背景檢查。"""
    import json
    u, ip = await _setup(db_session)
    _raw, t = await _token(db_session, u, [])
    ticket = lambda **k: json.dumps({"user_id": str(u.id), "ip_id": str(ip.id), **k})  # noqa: E731
    assert await console_guard.claim_ticket(ticket(sid=f"api:{t.id}"))
    assert await console_guard.claim_ticket(ticket()) and not await console_guard.claim_ticket(None)
    t.revoked_at = datetime.now(UTC)
    await db_session.commit()
    assert not await console_guard.claim_ticket(ticket(sid=f"api:{t.id}"))
    assert not await console_guard.claim_ticket(ticket(sid=str(uuid.uuid4())))
