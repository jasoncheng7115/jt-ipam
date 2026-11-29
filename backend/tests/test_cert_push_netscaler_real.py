"""憑證推送到真的 NetScaler（scripts/netscaler-test-target 起的 CPX 14.1 與 13.1）。

只在有 JTIPAM_TEST_NETSCALER 時跑，格式：「NITRO https 位址|nsroot 密碼檔」，多台用逗號隔開
（run.sh 最後印出的那行）。走正式的連線路徑（engine.make_http：safe_request、SSRF 檢查），
確認綁定的虛擬伺服器真的換成新憑證、換回去之後又是原本那張。
"""
from __future__ import annotations

import os
from urllib.parse import urlsplit

import pytest

from app.models.cert_push_target import CertPushTarget
from app.services.cert_push import engine
from app.services.cert_push.base import Bundle, Steps
from app.services.cert_push.drivers import NetScalerDriver
from app.services.cert_service import generate_self_signed, validate_bundle

TARGETS = [t for t in os.environ.get("JTIPAM_TEST_NETSCALER", "").split(",") if t]
pytestmark = [pytest.mark.anyio,
              pytest.mark.skipif(not TARGETS, reason="JTIPAM_TEST_NETSCALER not set (scripts/netscaler-test-target)")]


def _signed() -> tuple[str, str, str]:
    """CA 簽出來的葉憑證（NetScaler 連結中繼時會檢查簽發者，不是它簽的會被拒）。回傳 (葉, 私鑰, CA)。"""
    import datetime as dt

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    now = dt.datetime.now(dt.UTC)
    ca_key, key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Example Test CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(minutes=5))
          .not_valid_after(now + dt.timedelta(days=30))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), True).sign(ca_key, hashes.SHA256()))
    leaf = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "adc.example.net")]))
            .issuer_name(ca_name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("adc.example.net")]), False)
            .sign(ca_key, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    return (leaf.public_bytes(pem).decode(), key.private_bytes(pem, serialization.PrivateFormat.PKCS8,
                                                               serialization.NoEncryption()).decode(),
            ca.public_bytes(pem).decode())


def _bundle(chain_ok: bool = True) -> Bundle:
    cert, key, ca = _signed()
    if not chain_ok:
        ca = generate_self_signed("Unrelated CA", ["other.example.net"])[0]
    info = validate_bundle(cert, key)
    return Bundle(cert_name="real-netscaler", fingerprint=info.fingerprint_sha256, cert_pem=cert, chain_pem=ca,
                  key_pem=key)


@pytest.mark.parametrize("spec", TARGETS)
async def test_push_verify_and_roll_back_on_a_real_netscaler(spec: str) -> None:
    url, pwfile = spec.split("|", 1)
    target = CertPushTarget(name="real", kind="netscaler", api_url=url, verify_tls=False, options={"certkey": "site"})
    http = engine.make_http(target, {"api_key": "nsroot", "api_secret": open(pwfile).read().strip()})
    d = NetScalerDriver(http, {"certkey": "site"})
    assert any(c["id"] == "site" and c["in_use"] for c in await d.list_device_certs())
    await d.prepare()
    (label, host, port), = d.verify_endpoints((urlsplit(url).hostname or "", 443), None)
    assert label == "lb-ssl" and host == urlsplit(url).hostname and port == 443
    before = await engine.presented_fingerprint(host, port)
    assert before

    b = _bundle()
    steps = Steps()
    rollback = await d.push(b, steps)
    assert [s["step"] for s in steps.items if s["ok"]][:4] == ["read", "import", "import_chain", "replace"]
    assert await engine.presented_fingerprint(host, port) == b.fingerprint

    # 同一版再推一次：不失敗（排程會一直推到確認成功為止）
    again = Steps()
    await NetScalerDriver(http, {"certkey": "site"}).push(b, again)
    assert all(s["ok"] for s in again.items)

    assert rollback is not None
    await rollback()
    assert await engine.presented_fingerprint(host, port) == before


@pytest.mark.parametrize("spec", TARGETS)
async def test_wrong_chain_is_refused_and_the_old_certificate_stays(spec: str) -> None:
    """中繼憑證不是這張憑證的簽發者：NetScaler 拒絕連結（Issuer certificate mismatch）→ 換回原本的、回報錯誤。"""
    from app.services.cert_push.base import PushError
    url, pwfile = spec.split("|", 1)
    target = CertPushTarget(name="real", kind="netscaler", api_url=url, verify_tls=False, options={"certkey": "site"})
    http = engine.make_http(target, {"api_key": "nsroot", "api_secret": open(pwfile).read().strip()})
    d = NetScalerDriver(http, {"certkey": "site"})
    await d.prepare()
    (_label, host, port), = d.verify_endpoints((urlsplit(url).hostname or "", 443), None)
    before = await engine.presented_fingerprint(host, port)
    with pytest.raises(PushError) as ei:
        await d.push(_bundle(chain_ok=False), Steps())
    assert ei.value.step == "link_chain" and "mismatch" in ei.value.detail.lower()
    assert await engine.presented_fingerprint(host, port) == before
