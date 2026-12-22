"""嵌入模型輸出太長時，請 OpenAI 相容的服務直接輸出資料庫要的維度（使用者 2026-12-15 同意）。

Qwen3-Embedding 這類模型支援截短的輸出，但只有 /v1/embeddings 的 `dimensions` 參數能要求。
原本維度就對的模型不送這個參數：不支援的服務會拒絕整個請求。
"""
from __future__ import annotations

import pytest

from app.services import ai as ai_mod
from app.services.system_config import set_llm_config


class _Resp:
    def __init__(self, status: int, dim: int = 0, text: str = "") -> None:
        self.status_code, self._dim, self.text = status, dim, text

    def json(self):
        return {"data": [{"embedding": [0.1] * self._dim}]}


@pytest.fixture(autouse=True)
def _forget():
    ai_mod._SHORTEN_EMBEDDING.clear()
    yield
    ai_mod._SHORTEN_EMBEDDING.clear()


async def _setup(session, monkeypatch, answer):
    await set_llm_config(session, enabled=True, provider="openai", url="http://llm.example.test:8000",
                         embedding_model="big-embed")
    sent: list[dict] = []

    async def _fake(method, url, **kw):
        sent.append(dict(kw["json"]))
        return answer(kw["json"])

    monkeypatch.setattr(ai_mod, "safe_request", _fake)
    return sent


async def test_a_model_of_the_right_size_never_sees_the_parameter(db_session, monkeypatch):
    sent = await _setup(db_session, monkeypatch, lambda b: _Resp(200, 768))
    assert len(await ai_mod.embed(db_session, "x")) == 768
    assert [("dimensions" in b) for b in sent] == [False]


async def test_a_longer_model_is_asked_for_the_right_size_and_remembered(db_session, monkeypatch):
    sent = await _setup(db_session, monkeypatch, lambda b: _Resp(200, b.get("dimensions", 4096)))
    assert len(await ai_mod.embed(db_session, "x")) == 768
    assert len(await ai_mod.embed(db_session, "y")) == 768
    assert [b.get("dimensions") for b in sent] == [None, 768, 768]        # 第二次直接帶，不再多問一次
    res = await ai_mod.probe_embedding(db_session)
    assert res["ok"] is True and res["dim"] == 768 and res["shortened"] is True


@pytest.mark.parametrize("second", [
    _Resp(400, text="Model does not support matryoshka representation"),
    _Resp(200, 4096),                                                      # 忽略參數
    _Resp(500, text="boom"),
])
async def test_a_service_that_cannot_shorten_reports_the_real_size(db_session, monkeypatch, second):
    await _setup(db_session, monkeypatch, lambda b: second if "dimensions" in b else _Resp(200, 4096))
    with pytest.raises(ai_mod.EmbeddingDimMismatch) as e:
        await ai_mod.embed(db_session, "x")
    assert e.value.params == {"got": 4096, "expected": 768}


async def test_a_model_that_is_too_short_is_not_asked(db_session, monkeypatch):
    sent = await _setup(db_session, monkeypatch, lambda b: _Resp(200, 384))
    with pytest.raises(ai_mod.EmbeddingDimMismatch):
        await ai_mod.embed(db_session, "x")
    assert len(sent) == 1


async def test_a_remembered_parameter_that_stops_working_is_forgotten(db_session, monkeypatch):
    """換了伺服器版本之後不收這個參數：退回不帶參數問一次，不是一直失敗。"""
    shorten = {"on": True}

    def answer(b):
        if "dimensions" in b:
            return _Resp(200, 768) if shorten["on"] else _Resp(400, text="unknown field dimensions")
        return _Resp(200, 4096 if shorten["on"] else 768)
    await _setup(db_session, monkeypatch, answer)
    assert len(await ai_mod.embed(db_session, "x")) == 768
    shorten["on"] = False
    assert len(await ai_mod.embed(db_session, "x")) == 768
