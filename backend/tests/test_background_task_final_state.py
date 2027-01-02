"""issue #43 的第二半：作業失敗時，最終狀態一定要寫得進去。

作業裡的資料庫錯誤（例如唯一鍵衝突）會讓 session 進入「交易已失敗」狀態；原本在 finally 裡
直接 commit 寫 status=failed，會丟 PendingRollbackError → 作業永遠停在「執行中」。
"""
from __future__ import annotations

import pytest
from app.models.background_task import BackgroundTask
from app.models.librenms import LibreNMSInstance
from app.services import background_tasks as bt
from sqlalchemy import select


@pytest.mark.anyio
async def test_a_task_whose_session_is_broken_still_ends_as_failed(db_session, monkeypatch) -> None:
    task = BackgroundTask(kind="test.broken", status="pending", trigger="manual", progress=0)
    db_session.add(task)
    await db_session.commit()

    async def runner(sess, t):
        # 兩筆同名的整合 → 唯一鍵衝突 → session 進入交易失敗狀態
        for _ in range(2):
            sess.add(LibreNMSInstance(name="dup-task-final-state", api_url="http://192.0.2.62",
                                      api_token_enc=b"x", api_token_nonce=b"x"))
        await sess.flush()
        return {}

    await bt._run(task.id, runner)
    await db_session.refresh(task)
    assert task.status == "failed", "作業卡在 running：失敗後的最終狀態沒寫進去"
    assert task.finished_at is not None
    assert "IntegrityError" in (task.error or "")


@pytest.mark.anyio
async def test_a_task_that_succeeds_still_ends_as_succeeded(db_session) -> None:
    task = BackgroundTask(kind="test.ok", status="pending", trigger="manual", progress=0)
    db_session.add(task)
    await db_session.commit()

    async def runner(sess, t):
        t.progress = 50
        return {"n": 3}

    await bt._run(task.id, runner)
    await db_session.refresh(task)
    assert (task.status, task.progress, task.summary) == ("succeeded", 100, {"n": 3})
    assert task.finished_at is not None
    row = (await db_session.execute(select(BackgroundTask).where(BackgroundTask.id == task.id))).scalar_one()
    assert row.error is None


@pytest.mark.anyio
async def test_the_final_state_is_written_again_after_a_database_restart(db_session, monkeypatch) -> None:
    """資料庫剛好重新啟動：第一次寫不進去要再試，不然作業永遠「執行中」，等它的畫面也停不下來。"""
    task = BackgroundTask(kind="test.retry", status="running", trigger="manual", progress=0)
    db_session.add(task)
    await db_session.commit()
    real, tries = bt.SessionLocal, []

    def flaky():
        tries.append(1)
        if len(tries) < 3:
            raise ConnectionError("the database system is starting up")
        return real()

    monkeypatch.setattr(bt, "SessionLocal", flaky)
    monkeypatch.setattr(bt, "_FINAL_RETRY", (0, 0, 0))
    await bt._persist_final(task.id, status="succeeded", summary={"n": 1}, error=None)
    await db_session.refresh(task)
    assert (len(tries), task.status, task.summary) == (3, "succeeded", {"n": 1})


@pytest.mark.anyio
async def test_a_summary_that_cannot_be_stored_does_not_keep_the_task_running(db_session, monkeypatch) -> None:
    """摘要寫不進欄位（例如含 NUL 字元）：再試幾次都一樣，至少把結果記下來。"""
    task = BackgroundTask(kind="test.summary", status="running", trigger="manual", progress=0)
    db_session.add(task)
    await db_session.commit()
    monkeypatch.setattr(bt, "_FINAL_RETRY", (0, 0, 0))
    await bt._persist_final(task.id, status="succeeded", error=None, summary={
        "errored": 3, "columns": ["a\x00b", "\ud800"], "ratio": float("nan"), "when": {1, }, "id": task.id})
    await db_session.refresh(task)
    # 失敗筆數要留著：少了它，畫面會把有失敗的匯入講成完成
    assert (task.status, task.progress) == ("succeeded", 100)
    assert task.summary == {"errored": 3, "columns": ["ab", "?"], "ratio": None, "when": [1], "id": str(task.id)}


@pytest.mark.anyio
async def test_a_report_given_up_says_so(db_session, monkeypatch) -> None:
    task = BackgroundTask(kind="test.summary", status="running", trigger="manual", progress=0)
    db_session.add(task)
    await db_session.commit()
    monkeypatch.setattr(bt, "_FINAL_RETRY", (0, 0, 0))
    monkeypatch.setattr(bt, "_storable", lambda v: v)
    await bt._persist_final(task.id, status="succeeded", summary={"errored": 3, "x": "\x00"}, error=None)
    await db_session.refresh(task)
    assert (task.status, task.summary) == ("succeeded", {"summary_unavailable": True})


@pytest.mark.anyio
async def test_an_error_with_a_nul_is_stored(db_session, monkeypatch) -> None:
    task = BackgroundTask(kind="test.summary", status="running", trigger="manual", progress=0)
    db_session.add(task)
    await db_session.commit()
    await bt._persist_final(task.id, status="failed", summary=None, error="ValueError: a\x00b")
    await db_session.refresh(task)
    assert (task.status, task.error) == ("failed", "ValueError: ab")
