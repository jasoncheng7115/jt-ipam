"""本站 SSL 憑證：網頁上傳更換，失敗自動換回（使用者 2026-12-15）。

只處理直接模式（BACKEND_TLS_MODE=direct，uvicorn 自己終結 TLS）。nginx 模式的憑證歸 nginx 管，
使用者定案「nginx 的用我們本身的憑證派送就好了」：頁面只引導去裝派送代理，不碰 nginx。

分工：
  * 這裡（jtipam、沙箱內）：解析與檢查上傳的憑證、組好完整憑證鏈、放進暫存區、送出請求、讀狀態。
  * scripts/jt-ipam-tls-apply.py（root，由 jt-ipam-tls-apply.path 觸發）：備份 → 換檔 → 重啟後端 →
    實際連線比對指紋 → 等管理員確認；任何一步失敗或逾時沒確認就換回舊憑證。
後端沒有權限寫 /etc/jt-ipam/tls、也不能重啟自己，所以一定要有那個 root 端的小程式。

暫存區 /var/lib/jt-ipam/tls-apply（jtipam 可寫）：
  <id>/cert.pem、<id>/key.pem   檢查過的完整憑證鏈與未加密私鑰（0600，套用完即刪；放超過 1 小時也刪）
  request.json                  {"id", "kind": "apply"|"restore", "confirm_seconds", "by"}
  confirm.json / rollback.json  {"id", "by"}：管理員在網頁上按的「確認保留」／「立即換回」
狀態 /var/lib/jt-ipam-tls（root 擁有，群組 jtipam 可讀）：status.json、backups.json。
"""
from __future__ import annotations

import asyncio
import importlib.util
import ipaddress
import json
import os
import re
import shutil
import tempfile
import time
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

from app.core.config import get_settings
from app.core.ui_error import UiError
from app.services.cert_service import _split_pem_certs, analyze_chain, validate_bundle

STAGE_DIR = Path("/var/lib/jt-ipam/tls-apply")
STATE_DIR = Path("/var/lib/jt-ipam-tls")
HELPER_INSTALLED = Path("/usr/local/libexec/jt-ipam-tls-apply")
HELPER_SOURCE = Path(__file__).resolve().parents[3] / "scripts" / "jt-ipam-tls-apply.py"

MAX_UPLOAD = 256 * 1024
STAGE_TTL = 3600
CONFIRM_CHOICES = (120, 300, 600, 900)
EXPIRES_SOON_DAYS = 30
#: 請求寫出去多久還沒被接手，就當作套用程式沒在跑
HELPER_PICKUP_SECONDS = 20
ACTIVE_PHASES = ("applying", "awaiting_confirm", "rolling_back")
TERMINAL_PHASES = ("confirmed", "rolled_back", "rollback_failed", "refused")


class ServerTlsError(UiError):
    """更換本站憑證失敗（訊息給使用者看）。"""


@lru_cache(maxsize=1)
def helper() -> ModuleType:
    """root 端套用程式本身（只用標準函式庫）：路徑判斷只寫一份，頁面跟實際套用看到的一定一樣。"""
    src = HELPER_SOURCE if HELPER_SOURCE.exists() else HELPER_INSTALLED
    spec = importlib.util.spec_from_file_location("jt_ipam_tls_apply", src)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {src}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _env() -> dict[str, str]:
    s = get_settings()
    return {
        "BACKEND_TLS_MODE": s.backend_tls_mode,
        "BACKEND_BIND_HOST": s.backend_bind_host,
        "BACKEND_BIND_PORT": str(s.backend_bind_port),
        "BACKEND_TLS_CERT_FILE": s.backend_tls_cert_file or "/etc/jt-ipam/tls/server.crt",
        "BACKEND_TLS_KEY_FILE": s.backend_tls_key_file or "/etc/jt-ipam/tls/server.key",
        "APP_PUBLIC_URL": str(s.app_public_url),
    }


def public_host() -> str:
    return str(helper()._host_of(_env()["APP_PUBLIC_URL"]))


# ── 憑證檢查 ─────────────────────────────────────────────────────────────────

def host_covered(host: str, cert: x509.Certificate) -> bool:
    """憑證的 SAN（沒有 SAN 才看 CN）是否涵蓋這個主機名稱／IP；萬用字元只配一層。"""
    host = host.lower().rstrip(".")
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        dns = [d.lower().rstrip(".") for d in san.get_values_for_type(x509.DNSName)]
        ips = [str(i) for i in san.get_values_for_type(x509.IPAddress)]
    except x509.ExtensionNotFound:
        cn = cert.subject.get_attributes_for_oid(x509.oid.NameOID.COMMON_NAME)
        dns, ips = ([str(cn[0].value).lower()] if cn else []), []
    try:
        return str(ipaddress.ip_address(host)) in ips
    except ValueError:
        pass
    for name in dns:
        if name == host:
            return True
        if name.startswith("*.") and "." in host and host.split(".", 1)[1] == name[2:]:
            return True
    return False


def _self_signed(c: x509.Certificate) -> bool:
    return c.subject == c.issuer


def _load_key(key_pem: str, password: str | None) -> Any:
    try:
        return serialization.load_pem_private_key(key_pem.encode(), password=password.encode() if password else None)
    except TypeError as exc:
        # 有密碼卻沒給，或給了密碼但私鑰沒加密
        if password:
            return serialization.load_pem_private_key(key_pem.encode(), password=None)
        raise ServerTlsError("私鑰有密碼保護，請輸入私鑰密碼", code="tls_key_password_required") from exc
    except ValueError as exc:
        if password and "ENCRYPTED" in key_pem:
            raise ServerTlsError("私鑰密碼不對", code="tls_key_password_wrong") from exc
        raise ServerTlsError(f"私鑰無法解析：{exc}", code="cert_bad_key", reason=str(exc)) from exc


def check_bundle(cert_pem: str, key_pem: str, chain_pem: str | None, *,
                 key_password: str | None = None) -> dict[str, Any]:
    """檢查上傳的憑證，回傳 {fullchain, key, summary}。不能用的丟 ServerTlsError／CertError。

    錯誤（擋下）：解析不了、私鑰不成對、已過期或還沒生效、RSA 小於 2048、瀏覽器不支援的金鑰類型。
    警告（顯示給管理員，仍可套用）：主機名稱不符、憑證鏈不完整、自簽、快到期。
    憑證鏈缺中繼時用系統信任庫補（公信 CA 的中繼憑證）；送給瀏覽器的鏈只放中繼，不放根。
    """
    key = _load_key(key_pem, key_password)
    if not isinstance(key, (rsa.RSAPrivateKey, ec.EllipticCurvePrivateKey)):
        raise ServerTlsError("只支援 RSA 與 ECDSA 私鑰（瀏覽器不接受其他類型）", code="tls_key_type_unsupported")
    if isinstance(key, rsa.RSAPrivateKey) and key.key_size < 2048:
        raise ServerTlsError(f"RSA 金鑰只有 {key.key_size} 位元，至少要 2048", code="tls_key_weak",
                             bits=key.key_size)
    key_out = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode()

    # 葉憑證要放第一張：上傳的檔案有時是「中繼在前」，依私鑰找出葉憑證
    blocks = _split_pem_certs(cert_pem) + _split_pem_certs(chain_pem or "")
    certs = [x509.load_pem_x509_certificate(b.encode()) for b in blocks] if blocks else []
    pub = key.public_key().public_bytes(Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    leaf_i = next((i for i, c in enumerate(certs) if c.public_key().public_bytes(
        Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo) == pub), 0)
    if certs:
        blocks.insert(0, blocks.pop(leaf_i))
        certs.insert(0, certs.pop(leaf_i))
    info = validate_bundle("".join(blocks[:1]), key_out, "".join(blocks[1:]) or None)
    leaf = certs[0]

    now = datetime.now(UTC)
    if info.not_after <= now:
        raise ServerTlsError(f"憑證已於 {info.not_after.date()} 過期", code="tls_cert_expired",
                             date=str(info.not_after.date()))
    if info.not_before > now:
        raise ServerTlsError(f"憑證要到 {info.not_before.date()} 才生效", code="tls_cert_not_yet_valid",
                             date=str(info.not_before.date()))

    warnings: list[dict[str, Any]] = []
    host = public_host()
    if host and not host_covered(host, leaf):
        warnings.append({"code": "tls_host_mismatch", "params": {"host": host}})
    intermediates = [b for b, c in zip(blocks[1:], certs[1:], strict=True) if not _self_signed(c)]
    chain_completed = False
    if _self_signed(leaf):
        warnings.append({"code": "tls_self_signed", "params": {}})
    else:
        ana = analyze_chain(blocks[0], "".join(blocks[1:]) or None)
        if ana["complete"]:
            built = [x509.load_pem_x509_certificate(b.encode()) for b in _split_pem_certs(ana["built_chain_pem"])]
            served = [c.public_bytes(Encoding.PEM).decode() for c in built if not _self_signed(c)]
            chain_completed = len(served) > len(intermediates)
            intermediates = served
        else:
            warnings.append({"code": "tls_chain_incomplete", "params": {}})
    days = info.days_remaining
    if days < EXPIRES_SOON_DAYS:
        warnings.append({"code": "tls_expires_soon", "params": {"days": days}})

    fullchain = "".join(p if p.endswith("\n") else p + "\n" for p in [blocks[0], *intermediates])
    summary = {
        "fingerprint_sha256": info.fingerprint_sha256, "subject": info.subject, "issuer": info.issuer,
        "not_before": info.not_before.isoformat(), "not_after": info.not_after.isoformat(),
        "days_remaining": days, "domains": info.domains, "chain_len": len(intermediates),
        "chain_completed": chain_completed, "key_type": _key_type(key), "host": host, "warnings": warnings,
    }
    return {"fullchain": fullchain, "key": key_out, "summary": summary}


def _key_type(key: Any) -> str:
    if isinstance(key, rsa.RSAPrivateKey):
        return f"RSA {key.key_size}"
    return f"ECDSA {key.curve.name}"


def describe_pem(pem: str) -> dict[str, Any] | None:
    blocks = _split_pem_certs(pem)
    if not blocks:
        return None
    c = x509.load_pem_x509_certificate(blocks[0].encode())
    try:
        dns = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        dns = []
    host = public_host()
    return {
        "fingerprint_sha256": c.fingerprint(hashes.SHA256()).hex(), "subject": c.subject.rfc4514_string(),
        "issuer": c.issuer.rfc4514_string(), "not_before": c.not_valid_before_utc.isoformat(),
        "not_after": c.not_valid_after_utc.isoformat(),
        "days_remaining": (c.not_valid_after_utc - datetime.now(UTC)).days, "domains": dns,
        "self_signed": _self_signed(c), "chain_len": len(blocks) - 1,
        "host_covered": host_covered(host, c) if host else True,
    }


# ── 暫存區與請求 ─────────────────────────────────────────────────────────────

def _atomic_write(path: Path, data: str, mode: int = 0o600) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _clean_stale_stages() -> None:
    cutoff = time.time() - STAGE_TTL
    for d in STAGE_DIR.iterdir():
        if d.is_dir() and not d.is_symlink() and len(d.name) == 32 and d.stat().st_mtime < cutoff:
            shutil.rmtree(d, ignore_errors=True)


def stage(bundle: dict[str, Any]) -> str:
    if not STAGE_DIR.is_dir():
        raise ServerTlsError("更換憑證的元件沒有安裝（請執行升級）", code="tls_helper_missing")
    _clean_stale_stages()
    sid = uuid.uuid4().hex
    d = STAGE_DIR / sid
    d.mkdir(mode=0o700)
    _atomic_write(d / "cert.pem", bundle["fullchain"])
    _atomic_write(d / "key.pem", bundle["key"])
    _atomic_write(d / "summary.json", json.dumps(bundle["summary"], ensure_ascii=False))
    return sid


def _stage_path(sid: str) -> Path:
    """暫存區裡的這次上傳：只收 32 個十六進位字元，正規化後一定要落在暫存區底下（CodeQL #69 / #70）。"""
    base = os.path.normpath(str(STAGE_DIR))
    full = os.path.normpath(os.path.join(base, sid))
    if not re.fullmatch(r"[0-9a-f]{32}", sid) or not full.startswith(base + os.sep):
        raise ServerTlsError("找不到這次上傳（可能已過期，請重新上傳）", code="tls_stage_not_found")
    return Path(full)


def staged_summary(sid: str) -> dict[str, Any]:
    p = _stage_path(sid) / "summary.json"
    try:
        return dict(json.loads(p.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        raise ServerTlsError("找不到這次上傳（可能已過期，請重新上傳）", code="tls_stage_not_found") from exc


def discard(sid: str) -> None:
    staged_summary(sid)
    shutil.rmtree(_stage_path(sid), ignore_errors=True)


def read_status() -> dict[str, Any]:
    try:
        st = json.loads((STATE_DIR / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(st, dict):
        return {}
    st.pop("backup", None)           # root 端的路徑，畫面用不到
    return st


def read_backups() -> list[dict[str, Any]]:
    try:
        out = json.loads((STATE_DIR / "backups.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return out if isinstance(out, list) else []


def restorable() -> bool:
    """有沒有一份跟目前使用中不同的舊憑證（「還原上一張」要換回的那張）。"""
    cur = _describe_file(_env()["BACKEND_TLS_CERT_FILE"])
    cur_fp = cur["fingerprint_sha256"] if cur else ""
    return any(b.get("fingerprint") and b.get("fingerprint") != cur_fp for b in read_backups())


def pending_request() -> dict[str, Any] | None:
    p = STAGE_DIR / "request.json"
    try:
        req = json.loads(p.read_text(encoding="utf-8"))
        return {**req, "age": max(0, round(time.time() - p.stat().st_mtime))}
    except (OSError, ValueError):
        return None


def _busy() -> bool:
    return read_status().get("phase") in ACTIVE_PHASES or pending_request() is not None


def request(kind: str, *, sid: str | None, confirm_seconds: int, by: str) -> str:
    """寫出 request.json，回傳這次套用的 id。"""
    if target_problem():
        raise ServerTlsError("這台不是直接模式，不能從這裡換憑證", code="tls_mode_not_direct")
    if confirm_seconds not in CONFIRM_CHOICES:
        raise ServerTlsError("確認時限不正確", code="tls_confirm_seconds_invalid")
    if _busy():
        raise ServerTlsError("上一次更換還沒結束", code="tls_apply_busy")
    if kind == "apply":
        assert sid is not None
        staged_summary(sid)
        aid = sid
    else:
        if not restorable():
            raise ServerTlsError("沒有可以還原的舊憑證", code="tls_no_backup")
        aid = uuid.uuid4().hex
    _atomic_write(STAGE_DIR / "request.json",
                  json.dumps({"id": aid, "kind": kind, "confirm_seconds": confirm_seconds, "by": by}))
    return aid


def answer(action: str, aid: str, by: str) -> None:
    """管理員在網頁上按「確認保留」或「立即換回」。"""
    st = read_status()
    if st.get("id") != aid or st.get("phase") != "awaiting_confirm":
        raise ServerTlsError("這次更換已經不在等待確認", code="tls_not_awaiting")
    name = "confirm.json" if action == "confirm" else "rollback.json"
    _atomic_write(STAGE_DIR / name, json.dumps({"id": aid, "by": by}))


def cancel_pending() -> None:
    """套用程式一直沒接手（例如路徑單元沒啟用）：把請求收回，不留一個之後才突然生效的請求。"""
    (STAGE_DIR / "request.json").unlink(missing_ok=True)


# ── 總覽 ─────────────────────────────────────────────────────────────────────

def target_problem() -> str | None:
    try:
        helper().target(_env())
    except helper().Refused as exc:
        return str(exc.code)
    return None


def helper_installed() -> bool:
    return HELPER_INSTALLED.exists() and STAGE_DIR.is_dir() and os.access(STAGE_DIR, os.W_OK)


async def served_fingerprint() -> str | None:
    """實際連到本機 TLS 埠拿到的憑證指紋（跟檔案比，看重啟後是不是真的換上了）。"""
    try:
        t = helper().target(_env())
    except helper().Refused:
        return None
    try:
        fp, _code = await asyncio.wait_for(asyncio.to_thread(helper().probe, t["host"], t["port"], t["sni"], 3), 5)
    except Exception:   # 連不上只是少一個欄位
        return None
    return str(fp)


def _describe_file(path: str) -> dict[str, Any] | None:
    try:
        return describe_pem(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


async def overview() -> dict[str, Any]:
    env = _env()
    problem = target_problem()
    current = await asyncio.to_thread(_describe_file, env["BACKEND_TLS_CERT_FILE"])
    cert_readable = current is not None
    served = await served_fingerprint() if env["BACKEND_TLS_MODE"] == "direct" else None
    status = read_status()
    pend = pending_request()
    return {
        "mode": env["BACKEND_TLS_MODE"], "supported": problem is None, "problem": problem,
        "helper_installed": helper_installed(),
        "cert_file": env["BACKEND_TLS_CERT_FILE"], "key_file": env["BACKEND_TLS_KEY_FILE"],
        "port": int(env["BACKEND_BIND_PORT"]), "public_host": public_host(),
        "current": current, "cert_readable": cert_readable, "served_fingerprint": served,
        "status": status, "pending": pend,
        "helper_stalled": bool(pend and pend["age"] > HELPER_PICKUP_SECONDS),
        "backups": read_backups(), "restorable": await asyncio.to_thread(restorable), "confirm_choices": list(CONFIRM_CHOICES), "now": int(time.time()),
    }
