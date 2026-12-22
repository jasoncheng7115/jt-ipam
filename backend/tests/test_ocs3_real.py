"""OCS Inventory 3.x 整合：對真的 OCS 3.1.0 跑（官方後端映像檔，含一台 2.x 代理與一台 3.x 代理的電腦）。

沒有設定測試靶時整支略過。發版前要跑（TEST_CHECKLIST「OCS 3.x 真機」）：

    bash scripts/ocs-test-target/run.sh           # 起容器、建帳號、讓兩種代理各回報一次，印出下一行
    JTIPAM_TEST_OCS3=http://<容器 IP> JTIPAM_TEST_OCS3_MAC=<3.x 代理的 MAC> OUTBOUND_ALLOW_CIDRS=<容器 IP>/32 \
        pytest tests/test_ocs3_real.py

測試帳號 t-reader 只在內建群組 user 裡，就是文件建議客戶用的那種。
"""
from __future__ import annotations

import os

import pytest
from app.models.ocs import OcsServer
from app.services import ocs as svc

from tests.test_ocs_integration import _mk_ip, _server

pytestmark = pytest.mark.anyio
URL = os.environ.get("JTIPAM_TEST_OCS3") or ""
NATIVE_MAC = os.environ.get("JTIPAM_TEST_OCS3_MAC") or ""
needs = pytest.mark.skipif(not URL, reason="JTIPAM_TEST_OCS3 not set")
LEGACY_MAC = "02:00:5e:00:00:21"


@pytest.fixture(autouse=True)
def _allow_test_target(monkeypatch):
    monkeypatch.setattr("app.core.net_guard.check_target", lambda *a, **k: None)


async def _real(db_session, user: str = "t-reader", password: str = "Test-Only-1!", **kw) -> OcsServer:
    srv = await _server(db_session, **{"base_url": URL, "api_family": "v3", "api_username": user,
                                       "verify_tls": False, **kw})
    svc.set_api_password(srv, password)
    return srv


@needs
async def test_a_view_only_account_syncs_both_agent_generations(db_session) -> None:
    legacy = await _mk_ip(db_session, "192.0.2.21", LEGACY_MAC)
    native = await _mk_ip(db_session, "192.0.2.22", NATIVE_MAC)
    srv = await _real(db_session)
    cost = await svc.sync_instance(db_session, srv)
    assert (cost["computers"], cost["matched_ips"], cost.get("deferred")) == (2, 2, None)
    assert legacy.ocs_agent == "OCS-NG_unified_unix_agent_v2.10.0"
    assert (legacy.ocs_tag, legacy.os_ocs) == ("lab-legacy", "Ubuntu 24.04.5 LTS")
    hw = legacy.ocs_hw
    assert (hw["system"]["vendor"], hw["system"]["model"], hw["system"]["serial"]) == (
        "Example Corp", "Legacy 100", "LEG-0001")
    assert [d["model"] for d in hw["disks"]] == ["Example SSD"]          # loop 裝置不算磁碟
    assert native.ocs_agent.startswith("3.")
    assert native.os_ocs.startswith("Ubuntu 24.04")
    assert native.last_seen_ocs is not None and native.ocs_server_id == srv.id


@needs
async def test_diagnosis_and_each_way_to_get_it_wrong(db_session) -> None:
    d = await svc.diagnose(await _real(db_session))
    assert (d["reachable"], d["computer_count"], d["unsupported_templates"], d["plain_http"]) == (True, 2, {}, True)
    with pytest.raises(svc.OcsError) as e:
        await svc.diagnose(await _real(db_session, password="wrong"))
    assert e.value.code == "ocs_auth_required"
    with pytest.raises(svc.OcsError) as e:
        await svc.diagnose(await _real(db_session, user="t-none"))
    assert e.value.code == "ocs_v3_forbidden"
    # 型別選成 2.x：要說明對方是 3.x，不可以只丟 404
    for call in (svc.diagnose, lambda s: svc.sync_instance(db_session, s)):
        with pytest.raises(svc.OcsError) as e:
            await call(await _real(db_session, api_family="v2"))
        assert e.value.code == "ocs_is_v3"
