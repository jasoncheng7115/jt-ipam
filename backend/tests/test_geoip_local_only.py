"""GeoIP 只查本機的 MaxMind 資料庫：查詢的 IP 不可以送到 MaxMind。

使用者 2026-12-23：「沒有本機 mmdb 時，不可去 MaxMind web service 查」。
以前填了帳號、還沒下載資料庫時，每次查詢都會把 IP 送到 geolite.info。
憑證只用來下載資料庫。
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from app.services import geoip

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def no_outbound(tmp_path, monkeypatch):
    """沒有本機資料庫，而且任何對外連線都算失敗。"""
    monkeypatch.setattr(geoip, "DB_DIR", tmp_path)
    monkeypatch.setattr(geoip, "_reader_cache", {})
    calls: list[str] = []

    async def _deny(method: str, url: str, **_kw):
        calls.append(url)
        raise AssertionError(f"outbound request: {url}")

    monkeypatch.setattr(geoip, "safe_request", _deny)
    return calls


async def test_credentials_without_a_database_never_ask_maxmind(db_session, no_outbound):
    await geoip.set_geoip_config(db_session, account_id="123456", license_key="test-key")
    assert await geoip.geoip_lookup(db_session, "8.8.8.8") == {"ip": "8.8.8.8", "error": "no_local_db"}
    assert no_outbound == []


async def test_without_credentials_it_says_not_configured(db_session, no_outbound):
    assert await geoip.geoip_lookup(db_session, "8.8.8.8") == {"ip": "8.8.8.8", "error": "not_configured"}
    assert no_outbound == []


async def test_the_tools_endpoint_and_the_ai_tool_stay_local(client, auth_headers, db_session, no_outbound):
    await geoip.set_geoip_config(db_session, account_id="123456", license_key="test-key")
    r = await client.get("/api/v1/tools/geoip", params={"ip": "8.8.8.8"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"ip": "8.8.8.8", "error": "no_local_db"}
    assert no_outbound == []
    from app.mcp.tools import TOOLS
    assert "web service" not in TOOLS["geoip_locate"]["description"].lower()


async def test_only_the_paid_isp_database_still_answers(db_session, monkeypatch):
    """只選 GeoIP2-ISP 的站台：檔案在本機，就要從它查出 ASN，不能說沒有資料庫。"""
    isp = SimpleNamespace(isp=lambda _ip: SimpleNamespace(
        autonomous_system_number=64500, autonomous_system_organization="Example Net",
        network="203.0.113.0/24"))
    monkeypatch.setattr(geoip, "_reader", lambda ed: isp if ed == "GeoIP2-ISP" else None)
    out = await geoip.geoip_lookup(db_session, "203.0.113.9")
    assert "error" not in out
    assert (out["asn"], out["as_org"], out["network"]) == (64500, "Example Net", "203.0.113.0/24")


def test_the_lookup_web_service_host_is_gone_from_the_backend():
    hits = [str(p.relative_to(BACKEND)) for p in (BACKEND / "app").rglob("*.py")
            if "geolite.info" in p.read_text(encoding="utf-8")]
    assert hits == []
