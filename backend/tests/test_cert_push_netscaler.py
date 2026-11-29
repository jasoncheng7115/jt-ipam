"""憑證推送到 NetScaler ADC（含 NetScaler WAF：同一台設備、同一套 SSL 虛擬伺服器）。

使用者 2026-11-26：「NetScaler ADC 和 NetScaler WAF 憑證派送可以支援這兩個嗎」，版本不確定、確定是地端。
走 NITRO REST（13.1 / 14.1 相同）。模擬設備的行為照 NetScaler CPX 14.1-73.30 實測：
- 上傳已存在的檔名回 409、errorcode 1642（同一版重推）
- 查不存在的 certkey 回 errorcode 1540；憑證與私鑰不配回 1538
- update 會自動解掉原本的 CA 連結（新憑證不是那個 CA 簽的時）→ 每次都要重連
- 同一張 CA 已經以別的名稱存在：409、273「Resource already exists [certkeyName Contents, <名稱>]」
- 重複連結回 409、273
"""
from __future__ import annotations

import base64
import json as _json
from typing import Any

import pytest

from app.services.cert_push.base import Bundle, PushError, Steps
from app.services.cert_push.drivers import NetScalerDriver
from app.services.cert_service import generate_self_signed, validate_bundle

pytestmark = pytest.mark.anyio


def _bundle(name: str = "www-example", cn: str = "www.example.com", chain: str = "") -> Bundle:
    cert, key = generate_self_signed(cn, [cn])
    info = validate_bundle(cert, key)
    return Bundle(cert_name=name, fingerprint=info.fingerprint_sha256, cert_pem=cert, chain_pem=chain, key_pem=key)


def _ca() -> str:
    return generate_self_signed("Example Intermediate CA", ["ca.example.com"])[0]


class Resp:
    def __init__(self, status: int, body: Any) -> None:
        self.status_code = status
        self._body = body
        self.text = body if isinstance(body, str) else _json.dumps(body)

    def json(self) -> Any:
        return self._body


def _err(status: int, code: int, message: str) -> Resp:
    return Resp(status, {"errorcode": code, "message": message, "severity": "ERROR"})


OK = {"errorcode": 0, "message": "Done", "severity": "NONE"}


class FakeNetScaler:
    def __init__(self, *, peer: bool = False, unsaved: bool = False) -> None:
        self.files: dict[str, str] = {}
        self.certkeys: dict[str, dict[str, Any]] = {
            "www": {"cert": "old.crt", "key": "old.key", "link": "old-ca", "subject": " CN=www.example.com",
                    "issuer": " CN=Old CA", "notbefore": "Jan  1 00:00:00 2026 GMT", "notafter": "Dec 31 00:00:00 2026 GMT"},
            "old-ca": {"cert": "old-ca.crt", "key": None, "link": None, "subject": " CN=Old CA", "issuer": " CN=Old CA",
                       "notbefore": "Jan  1 00:00:00 2020 GMT", "notafter": "Jan  1 00:00:00 2030 GMT"},
        }
        self.files.update({"old.crt": "OLDCERT", "old.key": "OLDKEY", "old-ca.crt": "OLDCA"})
        self.bindings = {"www": ["lb-www"]}
        self.vservers = {"lb-www": ("lbvserver", "198.51.100.20", 443)}
        self.peer, self.configchanged = peer, unsaved
        self.saves = 0
        self.ha_syncs = 0
        self.calls: list[tuple[str, str, str]] = []
        self.fail_update: tuple[int, str] | None = None

    async def __call__(self, method: str, path: str, *, json: Any = None, params: dict | None = None,
                       content: bytes | None = None, headers: dict | None = None, timeout: float = 30.0) -> Resp:
        action = (params or {}).get("action", "")
        self.calls.append((method, path, action))
        p = path.removeprefix("/nitro/v1/config/")
        if p == "systemfile" and method == "POST":
            f = json["systemfile"]
            assert f["filelocation"] == "/nsconfig/ssl/" and f["fileencoding"] == "BASE64"
            if f["filename"] in self.files:
                return _err(409, 1642, "Cannot create output file. File already exists")
            self.files[f["filename"]] = base64.b64decode(f["filecontent"]).decode()
            return Resp(201, {})
        if p == "sslcertkey" and method == "GET":
            return Resp(200, {**OK, "sslcertkey": [self._row(n) for n in self.certkeys]})
        if p.startswith("sslcertkey/") and method == "GET":
            name = p.split("/", 1)[1]
            if name not in self.certkeys:
                return _err(599, 1540, "Certificate does not exist")
            return Resp(200, {**OK, "sslcertkey": [self._row(name)]})
        if p.startswith("sslcertkey/") and method == "DELETE":
            self.certkeys.pop(p.split("/", 1)[1], None)
            return Resp(200, OK)
        if p == "sslcertkey" and method == "POST":
            body = json["sslcertkey"]
            name = body["certkey"]
            if action == "":
                if name in self.certkeys:
                    return _err(409, 273, "Resource already exists")
                content_ = self.files.get(body["cert"])
                for other, ck in self.certkeys.items():
                    if self.files.get(ck["cert"]) == content_:
                        return _err(409, 273, f"Resource already exists [certkeyName Contents, {other}]")
                self.certkeys[name] = {"cert": body["cert"], "key": body.get("key"), "link": None,
                                       "subject": " CN=new", "issuer": " CN=new", "notbefore": "", "notafter": ""}
                self.configchanged = True
                return Resp(201, {})
            if name not in self.certkeys:
                return _err(599, 1540, "Certificate does not exist")
            ck = self.certkeys[name]
            if action == "update":
                if self.fail_update:
                    return _err(599, *self.fail_update)
                if body["cert"] not in self.files or body["key"] not in self.files:
                    return _err(599, 1540, "No such file")
                ck.update(cert=body["cert"], key=body["key"], link=None)     # 實測：update 會解掉舊的 CA 連結
                self.configchanged = True
                return Resp(200, OK)
            if action == "link":
                if ck["link"] == body["linkcertkeyname"]:
                    return _err(409, 273, "Resource already exists")
                ck["link"] = body["linkcertkeyname"]
                self.configchanged = True
                return Resp(200, OK)
            if action == "unlink":
                if not ck["link"]:
                    return _err(599, 1545, "Certificate does not have any CA link")
                ck["link"] = None
                return Resp(200, OK)
        if p.startswith("sslcertkey_binding/") and method == "GET":
            name = p.split("/", 1)[1]
            rows = [{"certkey": name, "servername": v, "version": 2} for v in self.bindings.get(name, [])]
            return Resp(200, {**OK, "sslcertkey_binding": [{"certkey": name, "sslcertkey_sslvserver_binding": rows}]})
        if p == "sslcertkey_sslvserver_binding" and method == "GET":
            rows = [{"certkey": n, "servername": v} for n, vs in self.bindings.items() for v in vs]
            return Resp(200, {**OK, "sslcertkey_sslvserver_binding": rows})
        for vtype in ("lbvserver", "csvserver", "vpnvserver", "authenticationvserver"):
            if p.startswith(f"{vtype}/") and method == "GET":
                name = p.split("/", 1)[1]
                v = self.vservers.get(name)
                if v is None:
                    return _err(599, 258, "No such resource")
                if v[0] != vtype:
                    return _err(599, 478, "Vserver type mismatch.")
                return Resp(200, {**OK, vtype: [{"name": name, "ipv46": v[1], "port": v[2]}]})
        if p == "nsconfig" and method == "GET":
            return Resp(200, {**OK, "nsconfig": {"configchanged": self.configchanged}})
        if p == "nsconfig" and method == "POST" and action == "save":
            self.saves += 1
            self.configchanged = False
            return Resp(200, OK)
        if p == "hanode" and method == "GET":
            nodes = [{"id": "0", "state": "Primary", "hastatus": "UP"}]
            if self.peer:
                nodes.append({"id": "1", "state": "Secondary", "hastatus": "UP", "hasync": "SUCCESS"})
            return Resp(200, {**OK, "hanode": nodes})
        if p == "hafiles" and method == "POST" and action == "sync":
            assert json == {"hafiles": {"mode": ["ssl"]}}
            self.ha_syncs += 1
            return Resp(200, OK)
        return _err(404, 258, f"unexpected {method} {path} {action}")

    def _row(self, name: str) -> dict[str, Any]:
        ck = self.certkeys[name]
        row = {"certkey": name, "cert": ck["cert"], "subject": ck["subject"], "issuer": ck["issuer"],
               "clientcertnotbefore": ck["notbefore"], "clientcertnotafter": ck["notafter"], "status": "Valid"}
        if ck["key"]:
            row["key"] = ck["key"]
        if ck["link"]:
            row["linkcertkeyname"] = ck["link"]
        return row


async def _push(dev: FakeNetScaler, bundle: Bundle, **opt: Any):
    d = NetScalerDriver(dev, {"certkey": "www", **opt})
    await d.prepare()
    steps = Steps()
    rb = await d.push(bundle, steps)
    return d, steps, rb


async def test_replaces_the_certkey_content_and_keeps_its_bindings() -> None:
    dev = FakeNetScaler()
    b = _bundle()
    _d, steps, rb = await _push(dev, b)
    name = b.device_name(31)
    ck = dev.certkeys["www"]
    assert ck["cert"] == f"{name}.crt" and ck["key"] == f"{name}.key"
    assert dev.files[f"{name}.crt"].strip() == b.cert_pem.strip()
    assert dev.bindings == {"www": ["lb-www"]}, "綁定不動：替換的是 certkey 的內容"
    assert dev.saves == 1
    assert [s["step"] for s in steps.items if s["ok"]] == ["read", "import", "replace", "save_config"]
    # 換回去：回到原本的檔案、重連原本的 CA、再存一次
    assert rb is not None
    await rb()
    assert ck["cert"] == "old.crt" and ck["key"] == "old.key" and ck["link"] == "old-ca"
    assert dev.saves == 2


async def test_chain_is_created_linked_and_a_repush_is_idempotent() -> None:
    dev = FakeNetScaler()
    b = _bundle(chain=_ca())
    await _push(dev, b)
    link = dev.certkeys["www"]["link"]
    assert link and link.startswith("jtipam-ca-")
    assert dev.certkeys[link]["key"] is None
    # 同一版再推一次：檔案已存在、CA 已存在、已連結 → 都不算失敗
    _d, steps, _rb = await _push(dev, b)
    assert all(s["ok"] for s in steps.items)
    assert dev.certkeys["www"]["link"] == link


async def test_existing_ca_under_another_name_is_reused() -> None:
    dev = FakeNetScaler()
    ca = _ca()
    dev.files["their-ca.crt"] = ca.strip() + "\n"
    dev.certkeys["their-ca"] = {"cert": "their-ca.crt", "key": None, "link": None, "subject": " CN=x",
                                "issuer": " CN=x", "notbefore": "", "notafter": ""}
    await _push(dev, _bundle(chain=ca))
    assert dev.certkeys["www"]["link"] == "their-ca"


async def test_other_peoples_unsaved_changes_are_not_saved() -> None:
    """設備上本來就有未儲存的變更：存檔會把別人的半成品一起寫進開機設定 → 不存、講清楚。"""
    dev = FakeNetScaler(unsaved=True)
    _d, steps, rb = await _push(dev, _bundle())
    assert dev.saves == 0
    assert any(s.get("warn") and s.get("code") == "certpush_netscaler_unsaved_changes" for s in steps.items)
    await rb()
    assert dev.saves == 0


async def test_save_can_be_turned_off() -> None:
    dev = FakeNetScaler()
    await _push(dev, _bundle(), save_config=False)
    assert dev.saves == 0


async def test_ha_peer_gets_the_files_before_the_update() -> None:
    dev = FakeNetScaler(peer=True)
    await _push(dev, _bundle())
    assert dev.ha_syncs == 1
    sync_at = dev.calls.index(("POST", "/nitro/v1/config/hafiles", "sync"))
    update_at = dev.calls.index(("POST", "/nitro/v1/config/sslcertkey", "update"))
    assert sync_at < update_at


async def test_missing_certkey_is_created_and_rolled_back_by_removing_it() -> None:
    dev = FakeNetScaler()
    d = NetScalerDriver(dev, {"certkey": "api-new"})
    await d.prepare()
    steps = Steps()
    rb = await d.push(_bundle(), steps)
    assert "api-new" in dev.certkeys and dev.bindings.get("api-new") is None
    assert any(s["step"] == "create" and s["ok"] for s in steps.items)
    await rb()
    assert "api-new" not in dev.certkeys


async def test_device_error_stops_at_that_step_and_does_not_save() -> None:
    dev = FakeNetScaler()
    dev.fail_update = (1538, "Certificate and private key do not match")
    d = NetScalerDriver(dev, {"certkey": "www"})
    await d.prepare()
    with pytest.raises(PushError) as ei:
        await d.push(_bundle(), Steps())
    assert ei.value.step == "replace" and "do not match" in ei.value.detail
    assert dev.saves == 0 and dev.certkeys["www"]["cert"] == "old.crt"


async def test_verify_endpoints_are_the_bound_virtual_servers() -> None:
    dev = FakeNetScaler()
    dev.bindings["www"].append("cs-www")
    dev.vservers["cs-www"] = ("csvserver", "198.51.100.21", 8443)
    d = NetScalerDriver(dev, {"certkey": "www"})
    await d.prepare()
    assert d.verify_endpoints(("192.0.2.10", 443), None) == [
        ("lb-www", "198.51.100.20", 443), ("cs-www", "198.51.100.21", 8443)]
    assert d.unverifiable(None) == []
    # 填了確認位址就用它（VIP 在 NAT 後面、jt-ipam 連不到內部位址時）
    assert d.verify_endpoints(("192.0.2.10", 443), ("www.example.com", 443)) == [("service", "www.example.com", 443)]


async def test_unbound_certkey_cannot_be_verified_without_an_address() -> None:
    dev = FakeNetScaler()
    d = NetScalerDriver(dev, {"certkey": "api-new"})
    await d.prepare()
    assert d.verify_endpoints(("192.0.2.10", 443), None) == []
    assert d.unverifiable(None) == ["vserver"]


async def test_lists_server_certificates_with_their_use_and_dates() -> None:
    dev = FakeNetScaler()
    rows = await NetScalerDriver(dev, {}).list_device_certs()
    assert [r["id"] for r in rows] == ["www"], "沒有私鑰的 CA 不列（不能拿來替換）"
    r = rows[0]
    assert r["in_use"] is True and r["subject"] == "CN=www.example.com" and r["issuer"] == "CN=Old CA"
    assert r["valid_to"].startswith("2026-12-31")


def test_auth_headers_are_nitro_user_and_password() -> None:
    from app.services.cert_push.engine import _auth_headers
    assert _auth_headers("netscaler", {"api_key": "jtipam", "api_secret": "s3cret"}) == {
        "X-NITRO-USER": "jtipam", "X-NITRO-PASS": "s3cret"}
