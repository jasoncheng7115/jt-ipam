"""VigorACS 3 REST 清冊（services/draytek_acs.py）。

回應照 DrayTek 的「RESTful Web Service API for DrayTek ACS 3」FAQ 的範例格式（devices 的
connectionRequestUrl／deviceName／deviceId 與文件列的 deviceSerialNumber；parameterValues 的
parameterList／excludeParameterList），**不是實機**；離線清單文件沒有範例，測的是「認不出就當未知」。
"""
from __future__ import annotations

import base64
import json
import uuid
from typing import Any

import httpx
import pytest
from app.models.device import Device
from app.models.draytek import DrayTekACS, DrayTekACSDevice
from app.services import draytek_acs as svc
from sqlalchemy import select

pytestmark = pytest.mark.anyio

DEVICES = [
    {"connectionRequestUrl": "http://192.0.2.10:8069/cwm/CRN.html", "deviceName": "2927_HQ", "deviceId": 5,
     "deviceSerialNumber": "001DAA653288"},
    {"connectionRequestUrl": "http://192.0.2.20:8069/cwm/CRN.html", "deviceName": "AP903_Lobby", "deviceId": 7,
     "deviceSerialNumber": "001DAA001122"},
]


class FakeACS:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any]] = []
        self.offline: Any = [{"deviceId": 7, "deviceName": "AP903_Lobby"}]
        self.param_status = 200
        self.devices: Any = DEVICES

    async def __call__(self, method: str, url: str, **kw: Any) -> httpx.Response:
        path = url.split("/RestfulWebService/rest", 1)[1]
        body = json.loads(kw["content"]) if kw.get("content") else None
        self.calls.append((method, path, body))
        auth = kw["headers"]["Authorization"]
        if auth != "Basic " + base64.b64encode(b"acs-api:acs-pass").decode():
            return httpx.Response(401, text="Unauthorized")
        if path.endswith("/devices/offlineDevice"):
            return httpx.Response(200, json=self.offline)
        if path.endswith("/devices"):
            return httpx.Response(200, json=self.devices)
        if path.endswith("/cpes/parameterValues"):
            if self.param_status != 200:
                return httpx.Response(self.param_status, text="Forbidden")
            return httpx.Response(200, json={"parameterList": [
                {"name": "InternetGatewayDevice.DeviceInfo.ModelName", "value": "Vigor2927"},
                {"name": "InternetGatewayDevice.DeviceInfo.SoftwareVersion", "value": "4.4.5"},
                {"name": "InternetGatewayDevice.DeviceInfo.UpTime", "value": "86400"}],
                "excludeParameterList": [
                    "InternetGatewayDevice.WANDevice.1.WANConnectionDevice.1.WANIPConnection.1.ExternalIPAddress"]})
        raise AssertionError(path)


@pytest.fixture
def fake(monkeypatch) -> FakeACS:
    f = FakeACS()
    monkeypatch.setattr(svc, "safe_request", f)
    return f


async def _acs(db, **kw: Any) -> DrayTekACS:
    a = DrayTekACS(name=f"acs-{uuid.uuid4().hex[:6]}", base_url="https://acs.example.com:8443",
                   username="acs-api", password_enc=b"x", password_nonce=b"x", **kw)
    db.add(a)
    await db.flush()
    a.password_enc, a.password_nonce = svc.encrypt_password(a.id, "acs-pass")
    await db.flush()
    return a


def test_only_read_calls() -> None:
    assert set(svc.READ_CALLS) == {("GET", "/devices"), ("GET", "/devices/offlineDevice"),
                                   ("POST", "/cpes/parameterValues")}
    for path in ("/networks", "/users", "/groups", "/provisions/cpeSetParameter", "/cpes/reboot"):
        assert all(p != path for _m, p in svc.READ_CALLS)


async def test_inventory_offline_states_and_group_path(db_session, fake) -> None:
    a = await _acs(db_session, group_name="Branch Group")
    counts = await svc.sync_instance(db_session, a)
    await db_session.flush()
    assert counts["inventory"] == 2 and "errors" not in counts
    rows = {d.acs_device_id: d for d in (await db_session.execute(
        select(DrayTekACSDevice).where(DrayTekACSDevice.acs_id == a.id))).scalars()}
    assert rows[7].acs_state == "offline"
    assert rows[5].acs_state == "not_listed_offline"        # 不在離線清單 ≠ 在線
    assert rows[5].reported_ip == "192.0.2.10" and rows[5].serial == "001DAA653288"
    assert fake.calls[0][1] == "/Branch%20Group/devices"       # 群組放在路徑裡，不當成全域
    assert all(m != "POST" for m, _p, _b in fake.calls)       # 讀參數預設關閉


async def test_unrecognised_offline_list_is_unknown(db_session, fake) -> None:
    fake.offline = {"result": "something else"}
    a = await _acs(db_session)
    await svc.sync_instance(db_session, a)
    await db_session.flush()
    rows = (await db_session.execute(select(DrayTekACSDevice).where(DrayTekACSDevice.acs_id == a.id))).scalars().all()
    assert {r.acs_state for r in rows} == {"unknown"}
    assert a.dataset_status["offline"]["status"] == "format_unknown"


async def test_parameters_when_enabled_and_forbidden_keeps_inventory(db_session, fake) -> None:
    a = await _acs(db_session, read_parameters=True)
    await svc.sync_instance(db_session, a)
    await db_session.flush()
    hq = (await db_session.execute(select(DrayTekACSDevice).where(
        DrayTekACSDevice.acs_id == a.id, DrayTekACSDevice.acs_device_id == 5))).scalars().one()
    assert (hq.model, hq.firmware, hq.uptime_seconds, hq.wan_ip) == ("Vigor2927", "4.4.5", 86400, None)
    body = next(b for m, p, b in fake.calls if m == "POST")
    assert body["serialnumber"] in ("001DAA653288", "001DAA001122") and len(body["parameterNameList"]) == 4

    fake.param_status = 403
    counts = await svc.sync_instance(db_session, a)
    assert a.dataset_status["parameters"]["status"] == "denied" and counts["inventory"] == 2
    posts = [c for c in fake.calls if c[0] == "POST"]
    assert len(posts) == 3                                     # 第二輪第一台就 403：不逐台再試


async def test_disappeared_device_is_marked_not_deleted(db_session, fake) -> None:
    a = await _acs(db_session)
    await svc.sync_instance(db_session, a)
    fake.devices = DEVICES[:1]
    await svc.sync_instance(db_session, a)
    await db_session.flush()
    ap = (await db_session.execute(select(DrayTekACSDevice).where(
        DrayTekACSDevice.acs_id == a.id, DrayTekACSDevice.acs_device_id == 7))).scalars().one()
    assert ap.acs_state == "not_in_inventory"                 # 歷史保留


async def test_bad_inventory_response_changes_nothing(db_session, fake) -> None:
    a = await _acs(db_session)
    await svc.sync_instance(db_session, a)
    fake.devices = {"error": "oops"}
    counts = await svc.sync_instance(db_session, a)
    await db_session.flush()
    assert counts == {"errors": {"inventory": "format_unknown"}}
    assert a.dataset_status["inventory"]["count"] == 2        # 保留上一次成功的筆數
    rows = (await db_session.execute(select(DrayTekACSDevice).where(DrayTekACSDevice.acs_id == a.id))).scalars().all()
    assert {r.acs_state for r in rows} == {"offline", "not_listed_offline"}


async def test_wrong_password(db_session, fake) -> None:
    a = await _acs(db_session)
    a.password_enc, a.password_nonce = svc.encrypt_password(a.id, "wrong")
    with pytest.raises(svc.DrayTekACSError) as exc:
        await svc.sync_instance(db_session, a)
    assert exc.value.code == "draytek_acs_unauthorized"
    assert a.dataset_status["inventory"]["status"] == "denied"


async def test_device_link_by_serial_then_unique_name(db_session, fake) -> None:
    dev = Device(name="hq-router", type="router", serial="001DAA653288")
    db_session.add(dev)
    await db_session.flush()
    a = await _acs(db_session)
    await svc.sync_instance(db_session, a)
    await db_session.flush()
    hq = (await db_session.execute(select(DrayTekACSDevice).where(
        DrayTekACSDevice.acs_id == a.id, DrayTekACSDevice.acs_device_id == 5))).scalars().one()
    assert hq.device_id == dev.id
