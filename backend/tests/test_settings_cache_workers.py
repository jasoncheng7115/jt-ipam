"""正式環境有好幾個後端行程：一個行程存了設定，其他行程的下一個請求就要讀到新值。

以前設定快取放在模組裡（每個行程各一份、60 秒），存檔的那個行程清得掉自己的，清不掉別人的。
這裡用另一條連線直接改資料庫，模擬「別的行程存檔」。
"""
from __future__ import annotations

import json

import pytest
from sqlalchemy import text

from app.services import ip_request_policy, system_config
from app.services.hostname import _P as HOSTNAME


async def _llm(s): return (await system_config.get_llm_config(s)).chat_model
async def _audit(s): return (await system_config.get_audit_forward(s)).host
async def _notify(s): return (await system_config.get_notification_channels(s))["smtp_host"]
async def _policy(s): return (await ip_request_policy.get_policy(s))["approver_mode"]
async def _order(s): return (await HOSTNAME.get_order(s))[0]


CASES = {
    "llm": (_llm, {"chat_model": "old"}, {"chat_model": "new"}, "old", "new"),
    "audit_forward": (_audit, {"host": "192.0.2.1"}, {"host": "192.0.2.2"}, "192.0.2.1", "192.0.2.2"),
    "notification_channels": (_notify, {"smtp_host": "a.example"}, {"smtp_host": "b.example"}, "a.example", "b.example"),
    "ip_request_policy": (_policy, {"approver_mode": "designated"}, {"approver_mode": "stages"}, "designated", "stages"),
    HOSTNAME.key: (_order, {"order": ["manual"]}, {"order": [HOSTNAME.sources[-1]]},
                   "manual", HOSTNAME.sources[-1]),
}


@pytest.mark.parametrize("key", list(CASES))
async def test_a_change_saved_by_another_process_is_seen_by_the_next_request(session_factory, key) -> None:
    read, old, new, want_old, want_new = CASES[key]
    fresh = session_factory

    async def save(value: dict) -> None:
        async with fresh() as s:
            await s.execute(text(
                "INSERT INTO system_settings (key, value) VALUES (:k, CAST(:v AS jsonb)) "
                "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value"), {"k": key, "v": json.dumps(value)})
            await s.commit()

    await save(old)
    async with fresh() as s:
        assert await read(s) == want_old
    await save(new)
    async with fresh() as s:
        assert await read(s) == want_new
