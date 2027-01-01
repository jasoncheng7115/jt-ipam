"""源碼審查（2027-01，codex）：登入流程找到、確認成立的十項。"""
from __future__ import annotations

import base64
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.models.user import User, UserGroupMember  # noqa: F401
from app.models.user_session import UserRecoveryCode, UserSession
from app.services import ldap_auth, mfa, sessions, totp
from app.services import saml as saml_service
from sqlalchemy import select

from tests.test_mfa_policy import PASSWORD, _code, _enable_totp, _login, _policy, _user, c  # noqa: F401
from tests.test_session_revocation import _bearer, _refresh_with

V1 = "/api/v1"


def _basic(u: User, pw: str = PASSWORD) -> dict[str, str]:
    return {"Authorization": "Basic " + base64.b64encode(f"{u.username}:{pw}".encode()).decode()}


# ── 相容 API 的登入 ──

async def test_compat_login_does_not_replace_the_second_factor(db_session, c) -> None:  # noqa: F811
    u = await _user(db_session)
    assert (await c.post("/api/phpipam/app/user/", headers=_basic(u))).status_code == 200
    await _enable_totp(db_session, u)
    r = await c.post("/api/phpipam/app/user/", headers=_basic(u))
    assert r.status_code == 403 and "API token" in r.text
    from app.models.audit import AuditLog
    seen = (await db_session.scalars(select(AuditLog).where(AuditLog.object_id == str(u.id), AuditLog.object_type == "auth").order_by(AuditLog.id))).all()
    assert [(x.action, x.diff["reason"]) for x in seen] == [("login_success", "local"), ("login_failed", "second_step_needed")]   # 不會同時記成功與失敗
    must = await _user(db_session)
    await _policy(db_session, "all")
    assert (await c.post("/api/phpipam/app/user/", headers=_basic(must))).status_code == 403
    await _policy(db_session, "off")


async def test_compat_login_shares_the_sign_in_rate_limit(db_session, c, monkeypatch) -> None:  # noqa: F811
    from app.api.phpipam.endpoints import user as ep
    seen = []

    async def fake(request, *, name="default"):  # type: ignore[no-untyped-def]
        seen.append(name)
    monkeypatch.setattr(ep, "limit_per_ip", fake)
    u = await _user(db_session)
    for path in ("/api/phpipam/app/user/", "/api/phpipam/app/user"):
        await c.post(path, headers=_basic(u, "wrong"))
    assert seen == ["auth", "auth"]


def test_nginx_limits_both_spellings_of_the_compat_login() -> None:
    import re
    from pathlib import Path
    for f in ("jt-ipam.conf", "jt-ipam-external-proxy.conf"):
        conf = (Path(__file__).resolve().parents[2] / "deploy/nginx" / f).read_text(encoding="utf-8")
        pat = re.search(r"location ~ (\^/api/phpipam/\S+) \{\s+limit_req zone=login", conf)
        assert pat, f
        assert all(re.search(pat[1], p) for p in ("/api/phpipam/app/user/", "/api/phpipam/app/user")), f
        assert not re.search(pat[1], "/api/phpipam/app/users/"), f


# ── LDAP：用 email 找到的帳號要跟目錄驗過的是同一個人 ──

async def test_ldap_email_never_opens_another_persons_account(db_session, admin_user, monkeypatch) -> None:
    from app.services import auth as auth_mod
    from app.services.system_config import set_ldap_config
    await set_ldap_config(db_session, data={"enabled": True, "server_url": "ldap://192.0.2.10", "base_dn": "dc=example,dc=net",
                                            "user_filter": "(uid={username})"}, updated_by_user_id=admin_user.id)
    x = uuid.uuid4().hex[:6]
    bob = User(username=f"bob{x}@ldap", email=f"alice{x}@example.com", auth_provider="ldap", is_active=True, is_admin=True,
               external_subject=f"uid=bob{x},dc=example,dc=net")
    own = User(username=f"js1{x}@ldap", email=f"john{x}@example.com", auth_provider="ldap", is_active=True,
               external_subject=f"uid=john{x}, dc=example, dc=net")
    local = User(username=f"eve{x}@ldap", email=f"eve{x}@example.com", auth_provider="local", password_hash="x", is_active=True)
    db_session.add_all([bob, own, local])
    await db_session.commit()

    async def fake(cfg, account, password):  # type: ignore[no-untyped-def]
        return ldap_auth.LDAPUserInfo(dn=f"uid={account},dc=example,dc=net", username=account, email=None,
                                      display_name=account, is_admin=False, raw_attrs={})
    monkeypatch.setattr(ldap_auth, "authenticate", fake)

    async def sign_in(name: str) -> User:
        return await auth_mod.authenticate(db_session, username=name, password="pw-irrelevant-2026", realm="ldap",
                                           actor_ip=None, actor_user_agent=None, request_id=None)
    alice = await sign_in(f"alice{x}@example.com")
    assert alice.id != bob.id and alice.username == f"alice{x}@ldap" and not alice.is_admin
    assert (await sign_in(f"john{x}@example.com")).id == own.id          # 目錄裡是同一個人：照舊
    assert (await sign_in(f"bob{x}")).id == bob.id
    # 還沒有對應到目錄項目的帳號：email 一樣也不算同一個人；用帳號名稱登入一次就對應起來
    old = User(username=f"old{x}@ldap", email=f"mail{x}@example.com", auth_provider="ldap", is_active=True)
    db_session.add(old)
    await db_session.commit()
    with pytest.raises(auth_mod.InvalidCredentials):
        await sign_in(f"mail{x}@example.com")
    assert (await sign_in(f"old{x}")).id == old.id and old.external_subject == f"uid=old{x},dc=example,dc=net"
    with pytest.raises(auth_mod.InvalidCredentials):                     # 同名的帳號不是 LDAP 帳號
        await sign_in(f"eve{x}")


# ── 第二步的失敗次數、挑戰、一次性驗證碼 ──

async def test_a_correct_password_does_not_reset_wrong_codes(db_session, c) -> None:  # noqa: F811
    u = await _user(db_session)
    t = await _enable_totp(db_session, u)
    for _ in range(5):
        tok = (await _login(c, u)).json()["mfa_token"]
        r = await c.post(f"{V1}/auth/mfa/verify", json={"mfa_token": tok, "code": "000000"})
        assert r.status_code == 401
    await db_session.refresh(u)
    assert u.locked_until is not None
    assert (await _login(c, u)).status_code == 401
    u.locked_until = datetime.now(UTC) - timedelta(seconds=1)             # 鎖定時間過了
    await db_session.commit()
    tok = (await _login(c, u)).json()["mfa_token"]
    assert (await c.post(f"{V1}/auth/mfa/verify", json={"mfa_token": tok, "code": _code(t)})).status_code == 200
    await db_session.refresh(u)
    assert u.failed_login_count == 0 and u.locked_until is None


@pytest.mark.parametrize("what", ["password", "logout"])
async def test_pending_challenges_end_with_a_reset(db_session, c, what: str) -> None:  # noqa: F811
    from app.core.security import hash_password
    await _policy(db_session, "all")
    u = await _user(db_session)
    tok = (await _login(c, u)).json()["mfa_token"]
    assert (await c.post(f"{V1}/auth/mfa/setup/begin", json={"mfa_token": tok})).status_code == 200
    if what == "password":
        u.password_hash = hash_password("AnotherPassword2026!")
    else:
        await sessions.revoke_all(db_session, u, reason="t", cutoff=True)
    await db_session.commit()
    assert (await c.post(f"{V1}/auth/mfa/setup/begin", json={"mfa_token": tok})).status_code == 401
    await _policy(db_session, "off")


async def test_codes_work_once_even_when_sent_twice_at_the_same_time(db_session, c) -> None:  # noqa: F811
    from app.core.db import SessionLocal
    u = await _user(db_session)
    t = await _enable_totp(db_session, u)
    code = (await mfa.regenerate_recovery_codes(db_session, u))[0]
    await db_session.commit()
    async with SessionLocal() as a, SessionLocal() as b:
        ua, ub = await a.get(User, u.id), await b.get(User, u.id)         # 兩個請求都先讀到「還沒用過」
        await b.execute(select(UserRecoveryCode).where(UserRecoveryCode.user_id == u.id))
        now = _code(t)
        assert await totp.verify_code(ua, now) and await mfa.use_recovery_code(a, ua, code)
        await a.commit()
        assert not await totp.verify_code(ub, now)
        assert not await mfa.use_recovery_code(b, ub, code)


# ── 已登入後再輸入密碼的地方 ──

async def test_reauthentication_counts_failures_and_locks(db_session, c) -> None:  # noqa: F811
    u = await _user(db_session)
    tok = (await _login(c, u)).json()["access_token"]
    await _enable_totp(db_session, u)
    bad = {"current_password": "wrong-password-1", "new_password": "AnotherPassword2026!"}
    for i in range(5):
        r = await (c.post(f"{V1}/auth/change-password", headers=_bearer(tok), json=bad) if i % 2 else
                   c.post(f"{V1}/auth/totp/recovery-codes", headers=_bearer(tok), json={"password": "wrong-password-1"}))
        assert r.status_code == 400, r.text
    r = await c.post(f"{V1}/auth/totp/disable", headers=_bearer(tok), json={"password": PASSWORD})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "account_locked"
    await db_session.refresh(u)
    assert u.locked_until is not None and totp.is_enabled(u)


async def test_a_session_id_alone_cannot_end_the_session(db_session, c) -> None:  # noqa: F811
    u = await _user(db_session)
    tok = (await _login(c, u)).json()["access_token"]
    first = c.cookies[sessions.REFRESH_COOKIE]
    sid = first.split(".", 1)[0]
    assert (await _refresh_with(c, f"{sid}.not-a-token-of-this-site")).status_code == 401
    u2 = await _user(db_session)
    c.cookies.clear()
    await _login(c, u2)                                                   # 這個站台發的、但屬於別的工作階段
    assert (await _refresh_with(c, f"{sid}.{c.cookies[sessions.REFRESH_COOKIE].split('.', 1)[1]}")).status_code == 401
    assert (await c.get(f"{V1}/auth/me", headers=_bearer(tok))).status_code == 200
    # 真的發過的舊權杖過了寬限再拿來：照舊撤銷
    second = (await _refresh_with(c, first)).cookies[sessions.REFRESH_COOKIE]
    assert (await _refresh_with(c, second)).status_code == 200
    row = await db_session.get(UserSession, uuid.UUID(sid), populate_existing=True)
    row.rotated_at = datetime.now(UTC) - timedelta(minutes=5)
    await db_session.commit()
    assert (await _refresh_with(c, first)).status_code == 401
    await db_session.refresh(row)
    assert row.revoked_reason == "refresh_reuse"


async def test_password_reset_on_the_command_line_signs_everyone_out(db_session, c, monkeypatch) -> None:  # noqa: F811
    from app.cli import bootstrap
    from app.core.db import SessionLocal
    monkeypatch.setattr(bootstrap, "SessionLocal", SessionLocal)
    u = await _user(db_session, admin=True)
    tok = (await _login(c, u)).json()["access_token"]
    assert await bootstrap._create_admin(u.username, u.email, "AnotherPassword2026!", True) == 0
    assert (await c.get(f"{V1}/auth/me", headers=_bearer(tok))).status_code == 401


# ── SAML：回應要對得上這個瀏覽器發起的登入，而且只能用一次 ──

@pytest.fixture
def idp(monkeypatch):  # type: ignore[no-untyped-def]
    """一個真的會簽章的身分提供者。"""
    from app.core import rate_limit
    used: dict[str, bytes] = {}

    class FakeRedis:
        async def set(self, k, v, *, nx, ex):  # type: ignore[no-untyped-def]
            return None if k in used else used.setdefault(k, v) and True
    monkeypatch.setattr(rate_limit, "_redis_client", FakeRedis)
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    from onelogin.saml2.constants import OneLogin_Saml2_Constants as K
    from onelogin.saml2.utils import OneLogin_Saml2_Utils as Utils
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name, now = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "idp")]), datetime.now(UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=2)).sign(key, hashes.SHA256()))
    pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    kpem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    body = "".join(pem.splitlines()[1:-1])
    md = (f'<EntityDescriptor xmlns="urn:oasis:names:tc:SAML:2.0:metadata" entityID="https://idp.example.com/saml"><IDPSSODescriptor '
          f'protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol"><KeyDescriptor use="signing"><KeyInfo xmlns="http://www.w3.org/2000/09/xmldsig#">'
          f'<X509Data><X509Certificate>{body}</X509Certificate></X509Data></KeyInfo></KeyDescriptor><SingleSignOnService '
          f'Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect" Location="https://idp.example.com/sso"/></IDPSSODescriptor></EntityDescriptor>')
    monkeypatch.setenv("SAML_ENABLED", "true")
    monkeypatch.setenv("SAML_IDP_METADATA_XML", md)
    from app.core.config import get_settings
    get_settings.cache_clear()
    saml_service._idp_cache.clear()

    def answer(acs: str, audience: str, user: str, request_id: str | None) -> str:
        def ts(d: int) -> str:
            return (datetime.now(UTC) + timedelta(seconds=d)).strftime("%Y-%m-%dT%H:%M:%SZ")
        irt = f' InResponseTo="{request_id}"' if request_id else ""
        aid, rid = "_a" + uuid.uuid4().hex, "_r" + uuid.uuid4().hex
        a = (f'<saml:Assertion xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" ID="{aid}" Version="2.0" IssueInstant="{ts(0)}">'
             f'<saml:Issuer>https://idp.example.com/saml</saml:Issuer><saml:Subject><saml:NameID Format="urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress">{user}</saml:NameID>'
             f'<saml:SubjectConfirmation Method="urn:oasis:names:tc:SAML:2.0:cm:bearer"><saml:SubjectConfirmationData NotOnOrAfter="{ts(300)}" Recipient="{acs}"{irt}/>'
             f'</saml:SubjectConfirmation></saml:Subject><saml:Conditions NotBefore="{ts(-60)}" NotOnOrAfter="{ts(300)}"><saml:AudienceRestriction><saml:Audience>{audience}</saml:Audience>'
             f'</saml:AudienceRestriction></saml:Conditions><saml:AuthnStatement AuthnInstant="{ts(0)}" SessionIndex="s1"><saml:AuthnContext><saml:AuthnContextClassRef>'
             f'urn:oasis:names:tc:SAML:2.0:ac:classes:Password</saml:AuthnContextClassRef></saml:AuthnContext></saml:AuthnStatement><saml:AttributeStatement>'
             f'<saml:Attribute Name="uid"><saml:AttributeValue>{user.split("@")[0]}</saml:AttributeValue></saml:Attribute></saml:AttributeStatement></saml:Assertion>')
        signed = Utils.add_sign(a, kpem, pem, sign_algorithm=K.RSA_SHA256, digest_algorithm=K.SHA256)
        signed = signed.decode() if isinstance(signed, bytes) else signed
        signed = signed.split("?>", 1)[-1] if signed.startswith("<?xml") else signed
        xml = (f'<samlp:Response xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" ID="{rid}" Version="2.0" '
               f'IssueInstant="{ts(0)}" Destination="{acs}"{irt}><saml:Issuer>https://idp.example.com/saml</saml:Issuer><samlp:Status>'
               f'<samlp:StatusCode Value="urn:oasis:names:tc:SAML:2.0:status:Success"/></samlp:Status>{signed}</samlp:Response>')
        return base64.b64encode(xml.encode()).decode()
    yield answer
    get_settings.cache_clear()
    saml_service._idp_cache.clear()


async def _start(c) -> tuple[str, str]:  # noqa: F811
    """發起登入 → （請求編號, Cookie）。"""
    import re
    import zlib
    from urllib.parse import parse_qs, urlparse
    c.cookies.clear()
    # 從別的名稱開的網頁：先轉到 ACS 用的那個主機再開始（流程的 Cookie 只屬於發起的主機），只轉一次
    r = await c.get("https://alias.example.com/api/v1/auth/saml/login", params={"return_to": "/subnets"})
    to = urlparse(r.headers["location"])
    assert r.status_code == 302 and to.path.endswith("/auth/saml/login") and to.hostname != "alias.example.com" and "jt_saml_flow" not in r.cookies
    assert parse_qs(to.query) == {"return_to": ["/subnets"], "canonical": ["true"]}
    r = await c.get(r.headers["location"])
    assert r.status_code == 302, r.text
    jar = r.headers["set-cookie"].lower()
    assert "samesite=none" in jar and "secure" in jar and "httponly" in jar       # 跨站的 POST 才帶得到
    xml = zlib.decompress(base64.b64decode(parse_qs(urlparse(r.headers["location"]).query)["SAMLRequest"][0]), -15).decode()
    return re.search(r'\bID="([^"]+)"', xml)[1], r.cookies["jt_saml_flow"]


async def test_saml_answers_only_the_browser_that_asked_and_only_once(db_session, c, idp) -> None:  # noqa: F811
    import re
    md = (await c.get(f"{V1}/auth/saml/metadata")).text
    acs, sp = re.search(r'AssertionConsumerService[^>]*Location="([^"]+)"', md)[1], re.search(r'entityID="([^"]+)"', md)[1]
    who = f"u{uuid.uuid4().hex[:8]}@example.com"

    async def post(resp: str, cookie: str | None):
        c.cookies.clear()
        from urllib.parse import urlparse
        host = urlparse(acs).netloc
        return await c.post(f"https://{host}{urlparse(acs).path}", data={"SAMLResponse": resp},
                            headers={"Cookie": f"jt_saml_flow={cookie}"} if cookie else {})
    mine, jar = await _start(c)
    other, other_jar = await _start(c)
    good = idp(acs, sp, who, mine)
    for resp, cookie in ((good, None), (good, other_jar), (idp(acs, sp, who, None), jar)):   # 別的瀏覽器、別次登入、沒有對應的請求
        r = await post(resp, cookie)
        assert r.status_code == 401, r.text
    assert (await db_session.scalar(select(User.id).where(User.external_subject == who))) is None
    r = await post(good, jar)
    assert r.status_code in (302, 303) and "jt_refresh" in r.headers.get("set-cookie", ""), r.text
    r = await post(good, jar)
    assert r.status_code == 401 and r.json()["detail"]["code"] == "saml_replayed"
    # 從身分提供者的入口網站點進來：轉去發起正常的登入，不直接登入
    r = await post(idp(acs, sp, who, None), None)
    assert r.status_code == 303 and r.headers["location"] == "login" and "jt_refresh" not in r.headers.get("set-cookie", "")
    assert other != mine
