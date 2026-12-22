"""LLM 供應商選錯時要直接講（客戶 2026-12-15：選 Ollama 卻填 LiteLLM 的網址，畫面只有「HTTP 404」）。"""
from __future__ import annotations

import pytest

from app.services import ai as ai_mod
from app.services.system_config import set_llm_config


class _Resp:
    def __init__(self, status: int, data=None) -> None:
        self.status_code, self._data = status, data
        self.text = "" if data is None else str(data)

    def json(self):
        if self._data is None:
            raise ValueError("not json")
        return self._data


OPENAI = {"data": [{"id": "qwen3"}], "object": "list"}
OLLAMA = {"models": [{"name": "qwen3"}]}


def _server(monkeypatch, answers: dict[str, _Resp]) -> list[tuple[str, dict]]:
    """依網址結尾回答；沒列的一律 404。"""
    seen: list[tuple[str, dict]] = []

    async def _fake(method, url, **kw):
        seen.append((url, kw.get("headers") or {}))
        return next((r for end, r in answers.items() if url.endswith(end)), _Resp(404, {"detail": "Not Found"}))

    monkeypatch.setattr(ai_mod, "safe_request", _fake)
    return seen


async def test_ollama_selected_but_the_server_speaks_openai(db_session, monkeypatch):
    await set_llm_config(db_session, enabled=True, provider="ollama", url="https://llm.example.test/v1")
    _server(monkeypatch, {"llm.example.test/v1/models": _Resp(200, OPENAI)})
    with pytest.raises(ai_mod.AIUpstream) as e:
        await ai_mod.raw_chat(db_session, "hi")
    assert e.value.code == "ai_server_is_openai"
    assert "404" in str(e.value)                       # 底層原文留著


async def test_a_gateway_that_wants_a_key_counts_too(db_session, monkeypatch):
    """LiteLLM 沒帶金鑰時 /v1/models 回 401：路徑存在，就是 OpenAI 相容的。"""
    await set_llm_config(db_session, enabled=True, provider="ollama", url="https://llm.example.test/v1")
    seen = _server(monkeypatch, {"/v1/models": _Resp(401, {"error": "no key"})})
    with pytest.raises(ai_mod.AIUpstream) as e:
        await ai_mod.raw_chat(db_session, "hi")
    assert e.value.code == "ai_server_is_openai"
    assert not any("Authorization" in h for _, h in seen)


async def test_openai_selected_but_the_server_is_ollama(db_session, monkeypatch):
    await set_llm_config(db_session, enabled=True, provider="openai", url="http://llm.example.test:11434",
                         api_key="sk-secret-value")
    seen = _server(monkeypatch, {"/api/tags": _Resp(200, OLLAMA)})
    with pytest.raises(ai_mod.AIUpstream) as e:
        await ai_mod.raw_chat(db_session, "hi")
    assert e.value.code == "ai_server_is_ollama"
    assert all("Authorization" not in h for u, h in seen if u.endswith("/api/tags"))


async def test_a_missing_model_is_not_a_wrong_provider(db_session, monkeypatch):
    """Ollama 找不到模型也回 404：自己的模型清單讀得到，就不是供應商選錯。"""
    await set_llm_config(db_session, enabled=True, provider="ollama", url="http://llm.example.test:11434")
    _server(monkeypatch, {"/api/tags": _Resp(200, OLLAMA), "/v1/models": _Resp(200, OPENAI),
                          "/api/chat": _Resp(404, {"error": "model 'x' not found"})})
    with pytest.raises(ai_mod.AIUpstream) as e:
        await ai_mod.raw_chat(db_session, "hi")
    assert e.value.code == "ai_upstream_error" and "not found" in str(e.value)


async def test_neither_kind_of_server_keeps_the_plain_error(db_session, monkeypatch):
    await set_llm_config(db_session, enabled=True, provider="ollama", url="http://www.example.test")
    _server(monkeypatch, {"/v1/models": _Resp(200)})   # 網頁伺服器什麼路徑都回 200 的 HTML
    with pytest.raises(ai_mod.AIUpstream) as e:
        await ai_mod.raw_chat(db_session, "hi")
    assert e.value.code == "ai_upstream_error"


async def test_other_errors_do_not_probe(db_session, monkeypatch):
    await set_llm_config(db_session, enabled=True, provider="ollama", url="http://llm.example.test:11434")
    seen = _server(monkeypatch, {"/api/chat": _Resp(500, {"error": "boom"}), "/v1/models": _Resp(200, OPENAI)})
    with pytest.raises(ai_mod.AIUpstream) as e:
        await ai_mod.raw_chat(db_session, "hi")
    assert e.value.code == "ai_upstream_error" and len(seen) == 1


async def test_the_embedding_server_is_judged_on_its_own(db_session, monkeypatch):
    """嵌入模型在另一台：對話那台是對的，不可以叫人去改供應商。"""
    await set_llm_config(db_session, enabled=True, provider="ollama", url="http://chat.example.test:11434",
                         embedding_base_url="http://embed.example.test:8000")
    _server(monkeypatch, {"embed.example.test:8000/v1/models": _Resp(200, OPENAI)})
    with pytest.raises(ai_mod.AIUpstream) as e:
        await ai_mod.embed(db_session, "x")
    assert e.value.code == "ai_embedding_server_other_kind"
    res = await ai_mod.probe_embedding(db_session)
    assert res["ok"] is False and res["error_code"] == "ai_embedding_server_other_kind"

    await set_llm_config(db_session, embedding_base_url="", url="http://embed.example.test:8000")
    with pytest.raises(ai_mod.AIUpstream) as e:
        await ai_mod.embed(db_session, "x")
    assert e.value.code == "ai_server_is_openai"


async def test_settings_page_and_thinking_check(client, auth_headers, db_session, monkeypatch):
    from app.api.v1.endpoints import system_settings as ep
    await set_llm_config(db_session, enabled=True, provider="ollama", url="https://llm.example.test/v1")
    await db_session.commit()
    _server(monkeypatch, {"/v1/models": _Resp(200, OPENAI)})
    monkeypatch.setattr(ep, "safe_request", ai_mod.safe_request)
    d = (await client.get("/api/v1/system/llm/models", headers=auth_headers)).json()
    assert d["models"] == [] and d["error_detail"]["code"] == "ai_server_is_openai"
    out = await ai_mod.probe_thinking(db_session)
    assert out["ok"] is False and out["error_code"] == "ai_server_is_openai"


async def test_the_chat_stream_says_it_to_everyone(db_session, monkeypatch):
    """一般帳號只看得到代碼，不附位址與原文；管理員附原文。"""
    await set_llm_config(db_session, enabled=True, provider="ollama", url="https://llm.example.test/v1")
    _server(monkeypatch, {"/v1/models": _Resp(200, OPENAI)})
    err = await ai_mod.upstream_error(await _cfg(db_session), 404, "Not Found")
    ev = ai_mod.ai_error_event(err, admin=False)
    assert ev["code"] == "ai_server_is_openai" and ev["params"] == {}
    assert "404" in ai_mod.ai_error_event(err, admin=True)["params"]["reason"]


async def _cfg(session):
    from app.services.system_config import get_llm_config
    return await get_llm_config(session)
