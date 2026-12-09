"""出站 HTTPS 也信任作業系統的憑證庫（客戶 2026-12-09：nginx＋LiteLLM，jtdt 抓得到模型、jt-ipam 抓不到）。

httpx 的 `verify=True` 只用 certifi 內建的公開 CA，`trust_env=False` 又不讀 SSL_CERT_FILE：
客戶用 update-ca-certificates 裝進系統的內部 CA，jt-ipam 一律不認，同一個網址 jtdt（truststore，
系統憑證庫）連得上、jt-ipam 卻是 CERTIFICATE_VERIFY_FAILED。現在驗證時用「系統憑證庫＋certifi」：
原本信任的照樣信任（不會因為主機少裝 ca-certificates 而變壞），系統裡多裝的內部 CA 也算數。

測試用 SSL_CERT_FILE 代表「系統憑證庫」：OpenSSL 的預設路徑本來就先看它（同一份系統設定）。
"""
from __future__ import annotations

import datetime as _dt
import ipaddress
import json
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from app.core import safe_http
from app.core.config import get_settings
from app.core.safe_http import GuardedTransport, safe_request, system_trust_context
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def _internal_ca_and_leaf(tmp_path):
    """內部 CA 簽一張 llm.internal.test 的伺服器憑證（跟企業內部 CA 一樣：CA 不在 certifi 裡）。"""
    now = _dt.datetime.now(_dt.UTC)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Example Internal CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number())
          .not_valid_before(now - _dt.timedelta(minutes=5)).not_valid_after(now + _dt.timedelta(days=30))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
          .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                       content_commitment=False, key_encipherment=False, data_encipherment=False,
                                       key_agreement=False, encipher_only=False, decipher_only=False), True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), False)
          .sign(ca_key, hashes.SHA256()))
    key = ec.generate_private_key(ec.SECP256R1())
    leaf = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "llm.internal.test")]))
            .issuer_name(ca_name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - _dt.timedelta(minutes=5)).not_valid_after(now + _dt.timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("llm.internal.test")]), False)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), False)
            .sign(ca_key, hashes.SHA256()))
    ca_pem = ca.public_bytes(serialization.Encoding.PEM)
    cf, kf, bundle = tmp_path / "leaf.pem", tmp_path / "leaf.key", tmp_path / "os-bundle.pem"
    cf.write_bytes(leaf.public_bytes(serialization.Encoding.PEM) + ca_pem)
    kf.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()))
    bundle.write_bytes(ca_pem)
    return str(cf), str(kf), str(bundle)


class _LiteLLMish:
    """HTTPS 的 /v1/models（LiteLLM 前面的 nginx 用內部 CA 的憑證）。"""

    def __init__(self, certfile: str, keyfile: str) -> None:
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"data": [{"id": "gpt-oss-120b", "owned_by": "litellm"}]}).encode())

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(certfile, keyfile)
        self.httpd.socket = ctx.wrap_socket(self.httpd.socket, server_side=True)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()


@pytest.fixture
def llm(monkeypatch, tmp_path):
    cf, kf, bundle = _internal_ca_and_leaf(tmp_path)
    s = _LiteLLMish(cf, kf)
    monkeypatch.setenv("OUTBOUND_ALLOW_CIDRS", "127.0.0.1/32")
    get_settings.cache_clear()
    lo = [ipaddress.ip_address("127.0.0.1")]
    monkeypatch.setattr(safe_http, "_resolve", lambda h: lo)

    async def aresolve(host, port):
        return lo
    monkeypatch.setattr(safe_http, "_aresolve", aresolve)
    safe_http._tls_ctx_cache.clear()
    yield s, bundle
    s.close()
    safe_http._tls_ctx_cache.clear()
    get_settings.cache_clear()


@pytest.mark.anyio
async def test_internal_ca_in_the_os_store_is_trusted(llm, monkeypatch) -> None:
    s, bundle = llm
    monkeypatch.setenv("SSL_CERT_FILE", bundle)          # 客戶把內部 CA 裝進系統憑證庫
    r = await safe_request("GET", f"https://llm.internal.test:{s.port}/v1/models", timeout=10.0)
    assert r.status_code == 200 and r.json()["data"][0]["id"] == "gpt-oss-120b"


@pytest.mark.anyio
async def test_internal_ca_not_installed_is_still_refused(llm, monkeypatch) -> None:
    s, _bundle = llm
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    with pytest.raises(Exception) as ei:
        await safe_request("GET", f"https://llm.internal.test:{s.port}/v1/models", timeout=10.0)
    assert "CERTIFICATE_VERIFY_FAILED" in repr(ei.value) or "certificate verify failed" in str(ei.value).lower()


def test_public_cas_from_certifi_stay_trusted() -> None:
    # 系統少裝 ca-certificates 的主機，以前靠 certifi 驗得過的公開憑證不能變成驗不過
    import certifi
    safe_http._tls_ctx_cache.clear()
    ctx = system_trust_context(http2=False)
    with open(certifi.where(), "rb") as f:
        n_certifi = f.read().count(b"-----BEGIN CERTIFICATE-----")
    assert ctx.cert_store_stats()["x509_ca"] >= n_certifi
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname


def test_context_is_cached_per_alpn_and_verify_false_untouched() -> None:
    # 建一份 context 要上百毫秒（每個請求都建 client）；httpcore 每條連線會改 ALPN，所以依 http2 分開快取
    safe_http._tls_ctx_cache.clear()
    a, b = system_trust_context(http2=True), system_trust_context(http2=True)
    c = system_trust_context(http2=False)
    assert a is b and a is not c
    t = GuardedTransport(verify=True, http2=True)
    assert t._pool._ssl_context is a
    off = GuardedTransport(verify=False)
    assert off._pool._ssl_context.verify_mode == ssl.CERT_NONE
