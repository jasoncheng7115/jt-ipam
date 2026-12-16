"""本站 SSL 憑證（直接模式）的後端：上傳檢查、暫存、請求與確認（2026-12-15）。

套用程式本身（換檔、重啟、換回）在 test_tls_apply_helper.py；這裡測網頁那一端會不會把不能用的憑證送出去、
會不會在上一次還沒結束時又送一次、以及 nginx 模式不提供（使用者：nginx 走憑證派送）。
"""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, Encoding, NoEncryption, PrivateFormat
from cryptography.x509.oid import NameOID

from app.services import server_cert as svc
from app.services.cert_service import CertError


def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def _cert(subject: str, key, issuer_name: str, issuer_key, *, sans=None, ca=False,
          days=(-1, 90), ips=None) -> x509.Certificate:
    now = datetime.now(UTC)
    b = (x509.CertificateBuilder().subject_name(_name(subject)).issuer_name(_name(issuer_name))
         .public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now + timedelta(days=days[0])).not_valid_after(now + timedelta(days=days[1]))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True))
    names = [x509.DNSName(s) for s in (sans or [])] + [x509.IPAddress(__import__("ipaddress").ip_address(i))
                                                         for i in (ips or [])]
    if names:
        b = b.add_extension(x509.SubjectAlternativeName(names), critical=False)
    return b.sign(issuer_key, hashes.SHA256())


def _pem(c) -> str:
    return c.public_bytes(Encoding.PEM).decode()


def _kpem(k, password: bytes | None = None) -> str:
    enc = BestAvailableEncryption(password) if password else NoEncryption()
    return k.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, enc).decode()


@pytest.fixture
def pki():
    root_k = ec.generate_private_key(ec.SECP256R1())
    root = _cert("Test Root", root_k, "Test Root", root_k, ca=True, days=(-1, 3650))
    int_k = ec.generate_private_key(ec.SECP256R1())
    inter = _cert("Test Intermediate", int_k, "Test Root", root_k, ca=True, days=(-1, 1000))
    leaf_k = ec.generate_private_key(ec.SECP256R1())
    leaf = _cert("ipam.example.com", leaf_k, "Test Intermediate", int_k, sans=["ipam.example.com"])
    return {"root": root, "root_k": root_k, "inter": inter, "int_k": int_k, "leaf": leaf, "leaf_k": leaf_k}


@pytest.fixture(autouse=True)
def direct_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    env = {"BACKEND_TLS_MODE": "direct", "BACKEND_BIND_HOST": "0.0.0.0", "BACKEND_BIND_PORT": "8443",
           "BACKEND_TLS_CERT_FILE": str(tmp_path / "server.crt"), "BACKEND_TLS_KEY_FILE": str(tmp_path / "server.key"),
           "APP_PUBLIC_URL": "https://ipam.example.com:8443"}
    monkeypatch.setattr(svc, "_env", lambda: dict(env))
    monkeypatch.setattr(svc, "STAGE_DIR", tmp_path / "stage")
    monkeypatch.setattr(svc, "STATE_DIR", tmp_path / "state")
    (tmp_path / "stage").mkdir()
    (tmp_path / "state").mkdir()
    return env


def test_leaf_first_chain_without_root(pki) -> None:
    # 上傳的順序亂掉（中繼在前、還附了根）：送出去的是 葉→中繼，根不送
    up = _pem(pki["inter"]) + _pem(pki["leaf"]) + _pem(pki["root"])
    out = svc.check_bundle(up, _kpem(pki["leaf_k"]), None)
    blocks = svc._split_pem_certs(out["fullchain"])
    assert blocks == [_pem(pki["leaf"]).strip(), _pem(pki["inter"]).strip()]
    assert out["summary"]["warnings"] == []
    assert out["summary"]["chain_len"] == 1


def test_missing_intermediate_is_a_warning(pki) -> None:
    out = svc.check_bundle(_pem(pki["leaf"]), _kpem(pki["leaf_k"]), None)
    assert [w["code"] for w in out["summary"]["warnings"]] == ["tls_chain_incomplete"]


def test_host_mismatch_is_a_warning(pki) -> None:
    other_k = ec.generate_private_key(ec.SECP256R1())
    other = _cert("other.example.com", other_k, "Test Intermediate", pki["int_k"], sans=["other.example.com"])
    out = svc.check_bundle(_pem(other) + _pem(pki["inter"]) + _pem(pki["root"]), _kpem(other_k), None)
    assert out["summary"]["warnings"] == [{"code": "tls_host_mismatch", "params": {"host": "ipam.example.com"}}]


@pytest.mark.parametrize(("host", "sans", "ips", "ok"), [
    ("ipam.example.com", ["*.example.com"], [], True),
    ("a.b.example.com", ["*.example.com"], [], False),       # 萬用字元只配一層
    ("example.com", ["*.example.com"], [], False),
    ("IPAM.example.com.", ["ipam.example.com"], [], True),
    ("192.168.123.10", ["ipam.example.com"], ["192.168.123.10"], True),
    ("192.168.123.11", ["192.168.123.11"], [], False),            # IP 要寫在 IP SAN，DNS SAN 不算
])
def test_host_covered(host, sans, ips, ok) -> None:
    k = ec.generate_private_key(ec.SECP256R1())
    assert svc.host_covered(host, _cert("x", k, "x", k, sans=sans, ips=ips)) is ok


def test_expired_and_not_yet_valid_are_refused() -> None:
    k = ec.generate_private_key(ec.SECP256R1())
    old = _cert("ipam.example.com", k, "ipam.example.com", k, sans=["ipam.example.com"], days=(-90, -1))
    with pytest.raises(svc.ServerTlsError) as e:
        svc.check_bundle(_pem(old), _kpem(k), None)
    assert e.value.code == "tls_cert_expired"
    future = _cert("ipam.example.com", k, "ipam.example.com", k, sans=["ipam.example.com"], days=(5, 90))
    with pytest.raises(svc.ServerTlsError) as e:
        svc.check_bundle(_pem(future), _kpem(k), None)
    assert e.value.code == "tls_cert_not_yet_valid"


def test_self_signed_and_expiring_soon_are_warnings() -> None:
    k = ec.generate_private_key(ec.SECP256R1())
    c = _cert("ipam.example.com", k, "ipam.example.com", k, sans=["ipam.example.com"], days=(-1, 10))
    codes = [w["code"] for w in svc.check_bundle(_pem(c), _kpem(k), None)["summary"]["warnings"]]
    assert codes == ["tls_self_signed", "tls_expires_soon"]


def test_weak_or_unsupported_keys_are_refused() -> None:
    k = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    c = _cert("ipam.example.com", k, "ipam.example.com", k, sans=["ipam.example.com"])
    with pytest.raises(svc.ServerTlsError) as e:
        svc.check_bundle(_pem(c), _kpem(k), None)
    assert e.value.code == "tls_key_weak"
    ek = ed25519.Ed25519PrivateKey.generate()
    c2 = x509.CertificateBuilder().subject_name(_name("x")).issuer_name(_name("x")).public_key(ek.public_key()) \
        .serial_number(1).not_valid_before(datetime.now(UTC) - timedelta(days=1)) \
        .not_valid_after(datetime.now(UTC) + timedelta(days=9)).sign(ek, None)
    with pytest.raises(svc.ServerTlsError) as e:
        svc.check_bundle(_pem(c2), _kpem(ek), None)
    assert e.value.code == "tls_key_type_unsupported"


def test_key_that_does_not_match(pki) -> None:
    with pytest.raises(CertError) as e:
        svc.check_bundle(_pem(pki["leaf"]), _kpem(pki["int_k"]), None)
    assert e.value.code == "cert_key_mismatch"


def test_encrypted_key_needs_its_password(pki) -> None:
    enc = _kpem(pki["leaf_k"], b"s3cret")
    with pytest.raises(svc.ServerTlsError) as e:
        svc.check_bundle(_pem(pki["leaf"]), enc, None)
    assert e.value.code == "tls_key_password_required"
    with pytest.raises(svc.ServerTlsError) as e:
        svc.check_bundle(_pem(pki["leaf"]), enc, None, key_password="wrong")
    assert e.value.code == "tls_key_password_wrong"
    out = svc.check_bundle(_pem(pki["leaf"]), enc, None, key_password="s3cret")
    # 寫給 uvicorn 的私鑰不帶密碼（uvicorn 啟動時沒有人能輸入）
    assert "ENCRYPTED" not in out["key"]
    serialization.load_pem_private_key(out["key"].encode(), None)


def test_stage_request_confirm_flow(pki, tmp_path: Path) -> None:
    b = svc.check_bundle(_pem(pki["leaf"]) + _pem(pki["inter"]), _kpem(pki["leaf_k"]), None)
    sid = svc.stage(b)
    d = tmp_path / "stage" / sid
    assert oct(d.stat().st_mode & 0o777) == "0o700"
    assert all(oct((d / n).stat().st_mode & 0o777) == "0o600" for n in ("cert.pem", "key.pem"))
    assert svc.staged_summary(sid)["fingerprint_sha256"] == b["summary"]["fingerprint_sha256"]

    aid = svc.request("apply", sid=sid, confirm_seconds=300, by="admin")
    assert aid == sid
    req = json.loads((tmp_path / "stage" / "request.json").read_text())
    assert req == {"id": sid, "kind": "apply", "confirm_seconds": 300, "by": "admin"}
    # 套用程式還沒接手前不可以再送一次
    with pytest.raises(svc.ServerTlsError) as e:
        svc.request("apply", sid=sid, confirm_seconds=300, by="admin")
    assert e.value.code == "tls_apply_busy"

    # 套用程式接手、換好、在等確認
    (tmp_path / "stage" / "request.json").unlink()
    (tmp_path / "state" / "status.json").write_text(json.dumps(
        {"id": sid, "phase": "awaiting_confirm", "deadline": 0, "backup": "/root/only"}))
    assert "backup" not in svc.read_status()
    with pytest.raises(svc.ServerTlsError) as e:
        svc.answer("confirm", "0" * 32, by="admin")      # 別次的 id
    assert e.value.code == "tls_not_awaiting"
    svc.answer("confirm", sid, by="admin")
    assert json.loads((tmp_path / "stage" / "confirm.json").read_text()) == {"id": sid, "by": "admin"}
    with pytest.raises(svc.ServerTlsError) as e:
        svc.request("apply", sid=sid, confirm_seconds=300, by="admin")
    assert e.value.code == "tls_apply_busy"


def test_confirm_window_must_be_one_of_the_choices(pki) -> None:
    sid = svc.stage(svc.check_bundle(_pem(pki["leaf"]), _kpem(pki["leaf_k"]), None))
    with pytest.raises(svc.ServerTlsError) as e:
        svc.request("apply", sid=sid, confirm_seconds=5, by="admin")
    assert e.value.code == "tls_confirm_seconds_invalid"


def test_bad_stage_id_is_rejected() -> None:
    for bad in ("../../etc", "x" * 32, ""):
        with pytest.raises(svc.ServerTlsError) as e:
            svc.staged_summary(bad)
        assert e.value.code == "tls_stage_not_found"


def test_restore_needs_a_backup_that_differs_from_the_current(pki, tmp_path: Path) -> None:
    with pytest.raises(svc.ServerTlsError) as e:
        svc.request("restore", sid=None, confirm_seconds=300, by="admin")
    assert e.value.code == "tls_no_backup"
    (tmp_path / "server.crt").write_text(_pem(pki["leaf"]))
    cur = pki["leaf"].fingerprint(hashes.SHA256()).hex()
    # 唯一的備份就是目前這張（例如上一次被換回）：沒有東西可還原，畫面也不給按鈕
    (tmp_path / "state" / "backups.json").write_text(json.dumps([{"name": "x", "at": 1, "fingerprint": cur}]))
    assert svc.restorable() is False
    with pytest.raises(svc.ServerTlsError) as e:
        svc.request("restore", sid=None, confirm_seconds=300, by="admin")
    assert e.value.code == "tls_no_backup"
    (tmp_path / "state" / "backups.json").write_text(json.dumps([{"name": "w", "at": 0, "fingerprint": "ab"},
                                                                 {"name": "x", "at": 1, "fingerprint": cur}]))
    assert svc.restorable() is True
    aid = svc.request("restore", sid=None, confirm_seconds=300, by="admin")
    assert json.loads((tmp_path / "stage" / "request.json").read_text())["kind"] == "restore"
    assert len(aid) == 32


def test_nginx_mode_cannot_request(pki, direct_env, monkeypatch: pytest.MonkeyPatch) -> None:
    sid = svc.stage(svc.check_bundle(_pem(pki["leaf"]), _kpem(pki["leaf_k"]), None))
    monkeypatch.setattr(svc, "_env", lambda: {**direct_env, "BACKEND_TLS_MODE": "nginx"})
    assert svc.target_problem() == "tls_mode_not_direct"
    with pytest.raises(svc.ServerTlsError) as e:
        svc.request("apply", sid=sid, confirm_seconds=300, by="admin")
    assert e.value.code == "tls_mode_not_direct"


async def test_overview_reads_the_current_file(pki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "server.crt").write_text(_pem(pki["leaf"]) + _pem(pki["inter"]))

    async def _served() -> str:
        return "ab" * 32
    monkeypatch.setattr(svc, "served_fingerprint", _served)
    ov = await svc.overview()
    assert ov["mode"] == "direct" and ov["supported"] is True and ov["problem"] is None
    assert ov["current"]["fingerprint_sha256"] == pki["leaf"].fingerprint(hashes.SHA256()).hex()
    assert ov["current"]["chain_len"] == 1 and ov["current"]["host_covered"] is True
    assert ov["served_fingerprint"] == "ab" * 32
    assert ov["port"] == 8443 and ov["public_host"] == "ipam.example.com"


def test_stale_pending_request_is_reported(pki, tmp_path: Path) -> None:
    import os
    import time
    sid = svc.stage(svc.check_bundle(_pem(pki["leaf"]), _kpem(pki["leaf_k"]), None))
    svc.request("apply", sid=sid, confirm_seconds=300, by="admin")
    p = tmp_path / "stage" / "request.json"
    old = time.time() - 60
    os.utime(p, (old, old))
    assert svc.pending_request()["age"] >= 59
    svc.cancel_pending()
    assert svc.pending_request() is None


# ── API ─────────────────────────────────────────────────────────────────────

async def _user_headers(s, *, admin: bool) -> dict:
    import uuid

    from app.core.security import hash_password
    from app.models.user import User
    from app.services.auth import issue_access_token
    u = User(username=f"u-{uuid.uuid4().hex[:6]}", email=f"u-{uuid.uuid4().hex[:6]}@test.local", display_name="u",
             password_hash=hash_password("TestPassword2026!"), auth_provider="local", is_active=True, is_admin=admin)
    s.add(u)
    await s.commit()
    return {"Authorization": f"Bearer {issue_access_token(u)}"}


async def _actions(db_session) -> list[str]:
    from sqlalchemy import select

    from app.models.audit import AuditLog
    rows = (await db_session.execute(select(AuditLog).order_by(AuditLog.id))).scalars().all()
    return [r.action for r in rows if (r.diff or {}).get("target") == "server_cert"]


@pytest.mark.anyio
async def test_api_is_admin_only(client, db_session) -> None:
    h = await _user_headers(db_session, admin=False)
    assert (await client.get("/api/v1/system/server-cert", headers=h)).status_code == 403
    assert (await client.post("/api/v1/system/server-cert/apply", headers=h,
                              json={"stage_id": "a" * 32})).status_code == 403
    assert (await client.post("/api/v1/system/server-cert/prepare", headers=h)).status_code == 403


@pytest.mark.anyio
async def test_api_upload_apply_confirm(client, auth_headers, db_session, pki, tmp_path: Path,
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    async def _served() -> None:
        return None
    monkeypatch.setattr(svc, "served_fingerprint", _served)
    files = {"cert_file": ("c.pem", _pem(pki["leaf"]) + _pem(pki["inter"])),
             "chain_file": ("root.pem", _pem(pki["root"])),
             "key_file": ("k.pem", _kpem(pki["leaf_k"], b"pw")), "key_password": (None, "pw")}
    r = await client.post("/api/v1/system/server-cert/prepare", headers=auth_headers, files=files)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["warnings"] == [] and "key" not in body and "fullchain" not in body   # 私鑰不回傳
    sid = body["stage_id"]

    r = await client.post("/api/v1/system/server-cert/apply", headers=auth_headers,
                          json={"stage_id": sid, "confirm_seconds": 300})
    assert r.status_code == 200, r.text
    r = await client.post("/api/v1/system/server-cert/apply", headers=auth_headers,
                          json={"stage_id": sid, "confirm_seconds": 300})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "tls_apply_busy"

    # 套用程式接手並換好
    (tmp_path / "stage" / "request.json").unlink()
    (tmp_path / "state" / "status.json").write_text(json.dumps({"id": sid, "kind": "apply",
                                                                "phase": "awaiting_confirm", "deadline": 9e9}))
    r = await client.post("/api/v1/system/server-cert/confirm", headers=auth_headers, json={"id": sid})
    assert r.status_code == 200, r.text
    # 套用程式收到確認、結束 → 第一次讀到結果時補一筆稽核，之後不重複
    (tmp_path / "state" / "status.json").write_text(json.dumps({"id": sid, "kind": "apply", "phase": "confirmed"}))
    for _ in range(2):
        r = await client.get("/api/v1/system/server-cert", headers=auth_headers)
        assert r.status_code == 200 and r.json()["status"]["phase"] == "confirmed"
    assert await _actions(db_session) == ["server_cert_upload", "server_cert_apply", "server_cert_confirm",
                                          "server_cert_result"]


@pytest.mark.anyio
async def test_api_rejects_a_bad_upload_with_a_code(client, auth_headers, pki) -> None:
    files = {"cert_file": ("c.pem", _pem(pki["leaf"])), "key_file": ("k.pem", _kpem(pki["int_k"]))}
    r = await client.post("/api/v1/system/server-cert/prepare", headers=auth_headers, files=files)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "cert_key_mismatch"
    r = await client.post("/api/v1/system/server-cert/prepare", headers=auth_headers,
                          files={"cert_file": ("c.pem", "x" * (svc.MAX_UPLOAD + 10)), "key_file": ("k.pem", "y")})
    assert r.status_code == 413


@pytest.mark.anyio
async def test_api_pfx_upload(client, auth_headers, pki) -> None:
    from cryptography.hazmat.primitives.serialization import pkcs12
    pfx = pkcs12.serialize_key_and_certificates(b"x", pki["leaf_k"], pki["leaf"], [pki["inter"]],
                                                BestAvailableEncryption(b"pfxpw"))
    r = await client.post("/api/v1/system/server-cert/prepare", headers=auth_headers,
                          files={"pfx_file": ("a.pfx", pfx), "pfx_password": (None, "pfxpw")})
    assert r.status_code == 200, r.text
    assert r.json()["chain_len"] == 1


@pytest.mark.anyio
async def test_api_nginx_mode_refuses_upload(client, auth_headers, pki, direct_env,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(svc, "_env", lambda: {**direct_env, "BACKEND_TLS_MODE": "nginx"})
    r = await client.get("/api/v1/system/server-cert", headers=auth_headers)
    assert r.status_code == 200 and r.json()["supported"] is False and r.json()["problem"] == "tls_mode_not_direct"
    files = {"cert_file": ("c.pem", _pem(pki["leaf"])), "key_file": ("k.pem", _kpem(pki["leaf_k"]))}
    r = await client.post("/api/v1/system/server-cert/prepare", headers=auth_headers, files=files)
    assert r.status_code == 409
