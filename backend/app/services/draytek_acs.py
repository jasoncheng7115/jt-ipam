"""VigorACS 3：REST 清冊（Beta，**依原廠文件實作、尚未實機驗證**）。

依據：DrayTek 的「RESTful Web Service API for DrayTek ACS 3」FAQ（faq.draytek.com.au）。Basic Auth over HTTPS，
ACS 系統參數 EnableWebServices 要打開、帳號要開 API 服務；文件列的角色是 System Administrator 或 Group Administrator
（裝置清冊），讀參數（cpes/parameterValues）只列 System Administrator。

# 只打這三支（READ_CALLS，守門測試看著）

    GET  /RestfulWebService/rest[/{group}]/devices?treeType=1|2     清冊：deviceName、deviceId、deviceSerialNumber、connectionRequestUrl
    GET  /RestfulWebService/rest[/{group}]/devices/offlineDevice    離線清單（文件沒有回應範例：認不出的格式就當「未知」）
    POST /RestfulWebService/rest[/{group}]/cpes/parameterValues     讀 TR-069 參數（GetParameterValues；選用、預設關閉）

`networks` 的回應帶帳號密碼、`users`／`groups`／`provisions`／PATCH／DELETE 會改設定：一律不呼叫。
SOAP（WSDL 在 /ACSServer/services/ACSSOAP?wsdl）這一版不做：公開文件沒有 WSDL 與封包格式，猜的不可靠。

# 狀態不混用（規格第 1、4 節）

- ACS 回報的裝置不代表 jt-ipam 連得到它，也不建立任何上線證據。
- 離線清單讀到、裝置不在裡面 → `not_listed_offline`，**不等於在線**；離線清單沒讀到 → `unknown`。
- 清冊只有完整成功（回一個 JSON 陣列）才把消失的裝置標成 `not_in_inventory`（列保留，不刪歷史）。
"""

from __future__ import annotations

import base64
import json
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safe_http import UnsafeOutboundURL, safe_request, transport_detail
from app.core.security import decrypt_secret, encrypt_secret
from app.core.ui_error import UiError
from app.models.draytek import DrayTekACS, DrayTekACSDevice


class DrayTekACSError(UiError, RuntimeError):
    """與 VigorACS 溝通時的錯誤。"""


#: (方法, 相對路徑)：jt-ipam 只會打這三支
READ_CALLS: tuple[tuple[str, str], ...] = (
    ("GET", "/devices"),
    ("GET", "/devices/offlineDevice"),
    ("POST", "/cpes/parameterValues"),
)

#: 讀參數只讀這幾個（文件與 TR-069 的標準名稱；不讀整棵樹）。WAN 位址的實例編號不保證是 1：拿不到就留空
PARAMETERS = {
    "model": "InternetGatewayDevice.DeviceInfo.ModelName",
    "firmware": "InternetGatewayDevice.DeviceInfo.SoftwareVersion",
    "uptime": "InternetGatewayDevice.DeviceInfo.UpTime",
    "wan_ip": "InternetGatewayDevice.WANDevice.1.WANConnectionDevice.1.WANIPConnection.1.ExternalIPAddress",
}
_TIMEOUT = 20.0


def _aad(acs_id: uuid.UUID) -> bytes:
    return f"draytek_acs:{acs_id}:password".encode()


def encrypt_password(acs_id: uuid.UUID, password: str) -> tuple[bytes, bytes]:
    return encrypt_secret(password, aad=_aad(acs_id))


def _password(a: DrayTekACS) -> str:
    return decrypt_secret(a.password_enc, a.password_nonce, aad=_aad(a.id)).decode("utf-8")


def _url(a: DrayTekACS, path: str) -> str:
    group = f"/{quote(a.group_name.strip(), safe='')}" if (a.group_name or "").strip() else ""
    return f"{a.base_url.rstrip('/')}/RestfulWebService/rest{group}{path}"


async def _call(a: DrayTekACS, method: str, path: str, *, params: dict[str, Any] | None = None,
                body: Any = None) -> Any:
    assert (method, path) in READ_CALLS, (method, path)          # 唯讀：只准這三支
    token = base64.b64encode(f"{a.username}:{_password(a)}".encode()).decode()
    headers = {"Authorization": f"Basic {token}", "Accept": "application/json", "Content-Type": "application/json"}
    try:
        resp = await safe_request(method, _url(a, path), params=params,
                                  content=json.dumps(body).encode() if body is not None else None,
                                  headers=headers, timeout=_TIMEOUT, verify=a.verify_tls, max_redirects=0)
    except UnsafeOutboundURL as exc:
        raise DrayTekACSError(f"SSRF guard rejected URL: {exc}", code="draytek_acs_ssrf", reason=str(exc)[:200]) from exc
    except httpx.HTTPError as exc:
        raise DrayTekACSError(f"transport: {transport_detail(exc)}", code="draytek_acs_transport",
                              reason=transport_detail(exc)) from exc
    if resp.status_code == 401:
        raise DrayTekACSError("401：帳號密碼錯誤，或帳號沒有開 API 服務", code="draytek_acs_unauthorized")
    if resp.status_code == 403:
        raise DrayTekACSError(f"403：這個帳號沒有 {path} 的權限", code="draytek_acs_forbidden", path=path)
    if resp.status_code == 404:
        raise DrayTekACSError(f"404：{path} 不存在（REST API 沒開，或群組名稱不對）", code="draytek_acs_not_found",
                              path=path)
    if resp.status_code >= 400:
        snippet = " ".join(resp.text[:120].split())
        raise DrayTekACSError(f"HTTP {resp.status_code}：{snippet}", code="draytek_acs_http",
                              status=resp.status_code, snippet=snippet)
    try:
        return json.loads(resp.text)
    except ValueError as exc:
        snippet = " ".join(resp.text[:120].split())
        raise DrayTekACSError(f"回應不是 JSON：{snippet!r}", code="draytek_acs_not_json", snippet=snippet) from exc


def _host(url: str | None) -> str | None:
    try:
        return (urlsplit(url or "").hostname or "").strip() or None
    except ValueError:
        return None


def parse_devices(data: Any) -> list[dict[str, Any]] | None:
    """清冊回應 → 裝置列；不是陣列（或元素看不出 deviceId）＝格式未知，回 None。"""
    if not isinstance(data, list):
        return None
    out = []
    for d in data:
        if not isinstance(d, dict) or not isinstance(d.get("deviceId"), int):
            return None
        out.append({"acs_device_id": d["deviceId"], "device_name": (d.get("deviceName") or None),
                    "serial": (d.get("deviceSerialNumber") or None),
                    "connection_request_url": d.get("connectionRequestUrl") or None,
                    "reported_ip": _host(d.get("connectionRequestUrl")), "raw": d})
    return out


def parse_offline(data: Any) -> set[int] | None:
    """離線清單：文件沒有回應範例。認得的只有「裝置物件的陣列」（同清冊的 deviceId），其他回 None（未知）。"""
    if isinstance(data, dict):
        for key in ("data", "devices", "offlineDevices"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if not isinstance(data, list):
        return None
    ids: set[int] = set()
    for d in data:
        if not isinstance(d, dict) or not isinstance(d.get("deviceId"), int):
            return None
        ids.add(d["deviceId"])
    return ids


async def read_parameters(a: DrayTekACS, serial: str) -> dict[str, Any]:
    data = await _call(a, "POST", "/cpes/parameterValues",
                       body={"serialnumber": serial, "parameterNameList": list(PARAMETERS.values())})
    values = {p.get("name"): p.get("value") for p in (data.get("parameterList") or []) if isinstance(p, dict)} \
        if isinstance(data, dict) else {}
    uptime = str(values.get(PARAMETERS["uptime"]) or "").strip()
    return {"model": (str(values.get(PARAMETERS["model"]) or "").strip() or None),
            "firmware": (str(values.get(PARAMETERS["firmware"]) or "").strip() or None),
            "uptime_seconds": int(uptime) if uptime.isdigit() else None,
            "wan_ip": (str(values.get(PARAMETERS["wan_ip"]) or "").strip() or None)}


def _mark(status: dict[str, Any], ds: str, state: str, *, count: int | None = None, error: str | None = None) -> None:
    prev = status.get(ds) or {}
    now = datetime.now(UTC).isoformat()
    status[ds] = {"status": state, "at": now, "error": error,
                  "count": count if state == "ok" else prev.get("count"),
                  "ok_at": now if state == "ok" else prev.get("ok_at")}


async def _link_device(session: AsyncSession, serial: str | None, name: str | None) -> uuid.UUID | None:
    """對應 jt-ipam 裝置：同序號優先，其次同名；多筆相同（歧義）就不自動對應，交給管理員。"""
    from app.models.device import Device
    for col, val in ((Device.serial, serial), (Device.name, name)):
        if not val:
            continue
        ids = (await session.execute(select(Device.id).where(func.lower(col) == val.lower()).limit(2))).scalars().all()
        if len(ids) == 1:
            return ids[0]
        if len(ids) > 1:
            return None
    return None


async def sync_instance(session: AsyncSession, a: DrayTekACS) -> dict[str, Any]:
    status: dict[str, Any] = dict(a.dataset_status or {})
    counts: dict[str, Any] = {}
    now = datetime.now(UTC)
    try:
        devices = parse_devices(await _call(a, "GET", "/devices", params={"treeType": a.tree_type}))
    except DrayTekACSError as exc:
        state = "denied" if exc.code in ("draytek_acs_unauthorized", "draytek_acs_forbidden") else "error"
        _mark(status, "inventory", state, error=str(exc)[:200])
        a.dataset_status, a.last_sync_at, a.last_error = status, now, str(exc)[:500]
        raise
    if devices is None:
        _mark(status, "inventory", "format_unknown", error="devices response is not a list of devices")
        a.dataset_status, a.last_sync_at = status, now
        a.last_error = "清冊回應的格式認不出來"
        return {"errors": {"inventory": "format_unknown"}}

    offline: set[int] | None = None
    try:
        offline = parse_offline(await _call(a, "GET", "/devices/offlineDevice"))
        _mark(status, "offline", "ok" if offline is not None else "format_unknown",
              count=len(offline) if offline is not None else None,
              error=None if offline is not None else "offlineDevice response not recognised")
    except DrayTekACSError as exc:
        _mark(status, "offline", "denied" if exc.code == "draytek_acs_forbidden" else "error", error=str(exc)[:200])

    existing = {d.acs_device_id: d for d in (await session.execute(
        select(DrayTekACSDevice).where(DrayTekACSDevice.acs_id == a.id))).scalars().all()}
    seen: set[int] = set()
    rows: dict[int, DrayTekACSDevice] = {}
    for d in devices:
        seen.add(d["acs_device_id"])
        row = existing.get(d["acs_device_id"]) or DrayTekACSDevice(acs_id=a.id, acs_device_id=d["acs_device_id"],
                                                                   first_seen_at=now)
        row.device_name = (d["device_name"] or "")[:255] or None
        row.serial = (d["serial"] or "")[:128] or None
        row.connection_request_url = d["connection_request_url"]
        row.reported_ip = (d["reported_ip"] or "")[:64] or None
        row.raw = d["raw"]
        row.last_seen_at = now
        row.acs_state = ("unknown" if offline is None
                         else "offline" if d["acs_device_id"] in offline else "not_listed_offline")
        row.device_id = row.device_id or await _link_device(session, row.serial, row.device_name)
        if row.id is None:
            session.add(row)
        rows[d["acs_device_id"]] = row
    for dev_id, row in existing.items():                      # 完整成功的清冊才走到這裡
        if dev_id not in seen:
            row.acs_state = "not_in_inventory"
    _mark(status, "inventory", "ok", count=len(devices))
    counts["inventory"] = len(devices)

    if a.read_parameters:
        read = 0
        state, err = "ok", None
        for row in rows.values():
            if not row.serial:
                continue
            try:
                vals = await read_parameters(a, row.serial)
            except DrayTekACSError as exc:
                state = "denied" if exc.code == "draytek_acs_forbidden" else "partial"
                err = str(exc)[:200]
                if state == "denied":
                    break                                       # 權限不足：每一台都會一樣，不要逐台再試
                continue
            row.model = (vals["model"] or "")[:64] or row.model
            row.firmware = (vals["firmware"] or "")[:64] or row.firmware
            row.uptime_seconds = vals["uptime_seconds"]
            row.wan_ip = (vals["wan_ip"] or "")[:64] or None
            row.parameters_at = now
            read += 1
        _mark(status, "parameters", state, count=read, error=err)
        counts["parameters"] = read

    a.dataset_status = status
    a.last_sync_at = now
    failed = {k: v["status"] for k, v in status.items() if v.get("status") != "ok"}
    a.last_error = ("部分資料集未完成：" + "；".join(f"{k}: {v}" for k, v in failed.items())) if failed else None
    if failed:
        counts["errors"] = failed
    return counts


async def diagnose(a: DrayTekACS) -> dict[str, Any]:
    """測試：清冊（筆數）、離線清單、（有開的話）讀一台的參數。認證錯直接丟錯。"""
    checks: list[dict[str, Any]] = []
    devices = parse_devices(await _call(a, "GET", "/devices", params={"treeType": a.tree_type}))
    checks.append({"endpoint": "inventory", "ok": devices is not None, "status": "ok" if devices is not None
                   else "format_unknown", "rows": len(devices) if devices is not None else None, "error": None})
    try:
        off = parse_offline(await _call(a, "GET", "/devices/offlineDevice"))
        checks.append({"endpoint": "offline", "ok": off is not None, "status": "ok" if off is not None
                       else "format_unknown", "rows": len(off) if off is not None else None, "error": None})
    except DrayTekACSError as exc:
        checks.append({"endpoint": "offline", "ok": False, "status": "error", "rows": None, "error": str(exc)[:200]})
    if a.read_parameters:
        serial = next((d["serial"] for d in (devices or []) if d["serial"]), None)
        if serial is None:
            checks.append({"endpoint": "parameters", "ok": False, "status": "not_provided", "rows": None,
                           "error": "no device with a serial number"})
        else:
            try:
                vals = await read_parameters(a, serial)
                checks.append({"endpoint": "parameters", "ok": True, "status": "ok",
                               "rows": sum(1 for v in vals.values() if v is not None), "error": None})
            except DrayTekACSError as exc:
                checks.append({"endpoint": "parameters", "ok": False,
                               "status": "denied" if exc.code == "draytek_acs_forbidden" else "error",
                               "rows": None, "error": str(exc)[:200]})
    return {"base_url": a.base_url, "checks": checks, "ok_count": sum(1 for c in checks if c["ok"])}

