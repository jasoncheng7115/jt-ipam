"""IP 頁與裝置頁顯示這台主機的憑證派送資訊（使用者 2026-11-27）。

- 裝了憑證派送代理的主機：IP 詳細資料與裝置整合資料都帶 `cert_delivery.agents`
  （代理對應到這台裝置、或代理最後的來源位址就是這個 IP）。
- 無代理推送目標連的就是這個位址：帶 `cert_delivery.push_targets`（只有管理員，比照推送目標清單）。
- 代理現況是全域讀取：只被授權某個子網路的帳號看得到 IP，但看不到代理。
- 來源位址是 NAT 之後的位址（代理已對應到別台裝置）：不掛到那個位址上。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.models.address import IPAddress
from app.models.cert_push_target import CertPushTarget
from app.models.certificate import CertAgent, Certificate, CertVersion
from app.models.device import Device
from app.models.permission import Permission
from app.models.section import Section
from app.models.subnet import Subnet

pytestmark = pytest.mark.anyio


async def _user(db, *, admin: bool = False):
    from app.core.security import hash_password
    from app.models.user import User
    from app.services.auth import issue_access_token
    u = User(username=f"u-{uuid.uuid4().hex[:6]}", email=f"u-{uuid.uuid4().hex[:6]}@test.local", display_name="u",
             password_hash=hash_password("TestPassword2026!"), auth_provider="local", is_active=True, is_admin=admin)
    db.add(u)
    await db.commit()
    return u, {"Authorization": f"Bearer {issue_access_token(u)}"}


async def _host(db, *, ip: str = "10.66.0.10", hostname: str | None = "web1.example.net"):
    sec = Section(name=f"cd-{uuid.uuid4().hex[:6]}")
    db.add(sec)
    await db.flush()
    sub = Subnet(section_id=sec.id, cidr="10.66.0.0/24")
    db.add(sub)
    await db.flush()
    dev = Device(name=f"web-{uuid.uuid4().hex[:4]}", type="server")
    db.add(dev)
    await db.flush()
    addr = IPAddress(subnet_id=sub.id, ip=ip, device_id=dev.id, hostname=hostname)
    other = IPAddress(subnet_id=sub.id, ip="10.66.0.11", device_id=dev.id)
    db.add_all([addr, other])
    await db.flush()
    return sub, dev, addr, other


async def _cert(db, name: str = "web-cert"):
    now = datetime.now(UTC)
    cert = Certificate(name=f"{name}-{uuid.uuid4().hex[:4]}")
    db.add(cert)
    await db.flush()
    ver = CertVersion(certificate_id=cert.id, fingerprint_sha256="ab" * 32, is_current=True,
                      not_before=now - timedelta(days=1), not_after=now + timedelta(days=40),
                      cert_pem="-----BEGIN CERTIFICATE-----\nx\n-----END CERTIFICATE-----\n",
                      key_enc=b"x", key_nonce=b"n")
    db.add(ver)
    await db.flush()
    return cert, ver


async def test_ip_detail_shows_agent_reporting_from_this_ip(client, auth_headers, db_session) -> None:
    _sub, _dev, addr, _other = await _host(db_session)
    cert, ver = await _cert(db_session)
    seen = datetime.now(UTC) - timedelta(minutes=3)
    db_session.add(CertAgent(name=f"agent-{uuid.uuid4().hex[:4]}", last_source_ip="10.66.0.10", last_seen_at=seen,
                             agent_version="1.4.0", tls_mode="pinned",
                             reported=[{"cert": cert.name, "profile": "nginx", "status": "ok",
                                        "fingerprint": ver.fingerprint_sha256, "applied_at": seen.isoformat()}]))
    await db_session.commit()

    r = await client.get(f"/api/v1/addresses/{addr.id}", headers=auth_headers)
    assert r.status_code == 200, r.text
    cd = r.json()["cert_delivery"]
    assert cd is not None
    [a] = cd["agents"]
    assert a["match"] == "source_ip"
    assert a["agent_version"] == "1.4.0"
    assert a["last_seen_at"] is not None
    [d] = a["deployments"]
    assert d["cert"] == cert.name
    assert d["up_to_date"] is True
    assert 38 <= d["days_remaining"] <= 40


async def test_agent_linked_to_device_shows_on_device_and_its_ips(client, auth_headers, db_session) -> None:
    _sub, dev, addr, other = await _host(db_session)
    db_session.add(CertAgent(name=f"agent-{uuid.uuid4().hex[:4]}", device_id=dev.id, last_source_ip="192.0.2.50"))
    await db_session.commit()

    r = await client.get(f"/api/v1/devices/{dev.id}/integrations", headers=auth_headers)
    assert r.status_code == 200, r.text
    [a] = r.json()["cert_delivery"]["agents"]
    assert a["match"] == "device"
    for ip in (addr, other):
        cd = (await client.get(f"/api/v1/addresses/{ip.id}", headers=auth_headers)).json()["cert_delivery"]
        assert [x["match"] for x in cd["agents"]] == ["device"]


async def test_no_cert_delivery_when_nothing_matches(client, auth_headers, db_session) -> None:
    _sub, dev, addr, _other = await _host(db_session)
    db_session.add(CertAgent(name=f"agent-{uuid.uuid4().hex[:4]}", last_source_ip="10.99.0.1"))
    await db_session.commit()
    assert (await client.get(f"/api/v1/addresses/{addr.id}", headers=auth_headers)).json()["cert_delivery"] is None
    r = await client.get(f"/api/v1/devices/{dev.id}/integrations", headers=auth_headers)
    assert r.json()["cert_delivery"] is None


async def test_nat_source_address_is_not_claimed_by_another_device(client, auth_headers, db_session) -> None:
    """代理對應到 host-b，但回報來源是 NAT 位址（屬於防火牆這台裝置）：防火牆那個 IP 不該顯示這個代理。"""
    _sub, _fw, fw_ip, _other = await _host(db_session, ip="10.66.0.10")
    host_b = Device(name=f"host-b-{uuid.uuid4().hex[:4]}", type="server")
    db_session.add(host_b)
    await db_session.flush()
    db_session.add(CertAgent(name=f"agent-{uuid.uuid4().hex[:4]}", device_id=host_b.id, last_source_ip="10.66.0.10"))
    await db_session.commit()
    assert (await client.get(f"/api/v1/addresses/{fw_ip.id}", headers=auth_headers)).json()["cert_delivery"] is None
    r = await client.get(f"/api/v1/devices/{host_b.id}/integrations", headers=auth_headers)
    assert r.status_code == 200
    # host-b 沒有 IP 記錄也照樣顯示（代理就是對應到它）
    assert [a["match"] for a in r.json()["cert_delivery"]["agents"]] == ["device"]


async def test_push_target_pointing_at_ip_or_hostname(client, auth_headers, db_session) -> None:
    _sub, dev, addr, _other = await _host(db_session, hostname="adc1.example.net")
    cert, ver = await _cert(db_session)
    db_session.add_all([
        CertPushTarget(name=f"by-ip-{uuid.uuid4().hex[:4]}", certificate_id=cert.id, kind="netscaler",
                       api_url="https://10.66.0.10", last_fingerprint=ver.fingerprint_sha256, last_status="ok"),
        CertPushTarget(name=f"by-name-{uuid.uuid4().hex[:4]}", certificate_id=cert.id, kind="fortigate",
                       api_url="https://fw.example.net:8443", verify_endpoint="ADC1.example.net.:443"),
        CertPushTarget(name=f"other-{uuid.uuid4().hex[:4]}", certificate_id=cert.id, kind="fortigate",
                       api_url="https://10.66.0.100"),
    ])
    await db_session.commit()

    cd = (await client.get(f"/api/v1/addresses/{addr.id}", headers=auth_headers)).json()["cert_delivery"]
    got = {t["name"].split("-")[0] + "-" + t["name"].split("-")[1]: t for t in cd["push_targets"]}
    assert set(got) == {"by-ip", "by-name"}
    assert got["by-ip"]["match"] == ["api_url"]
    assert got["by-ip"]["up_to_date"] is True
    assert got["by-name"]["match"] == ["verify_endpoint"]
    assert got["by-ip"]["certificate_name"] == cert.name
    r = await client.get(f"/api/v1/devices/{dev.id}/integrations", headers=auth_headers)
    assert len(r.json()["cert_delivery"]["push_targets"]) == 2


async def test_permissions_follow_the_cert_pages(client, db_session) -> None:
    sub, _dev, addr, _other = await _host(db_session)
    cert, _ver = await _cert(db_session)
    db_session.add(CertAgent(name=f"agent-{uuid.uuid4().hex[:4]}", last_source_ip="10.66.0.10"))
    db_session.add(CertPushTarget(name=f"t-{uuid.uuid4().hex[:4]}", certificate_id=cert.id, kind="netscaler",
                                  api_url="https://10.66.0.10"))
    # 只被授權這個子網路：看得到 IP，看不到全域的代理現況，也看不到推送目標
    scoped, hs = await _user(db_session)
    db_session.add(Permission(object_type="subnet", object_id=sub.id, principal_type="user",
                              principal_id=scoped.id, level="read"))
    # 萬用讀取（唯讀檢視者）：看得到代理，推送目標仍只有管理員
    viewer, hv = await _user(db_session)
    db_session.add_all([Permission(object_type=t, object_id=None, principal_type="user", principal_id=viewer.id, level="read")
                        for t in ("infra", "subnet")])
    await db_session.commit()

    r = await client.get(f"/api/v1/addresses/{addr.id}", headers=hs)
    assert r.status_code == 200, r.text
    assert r.json()["cert_delivery"] is None
    cd = (await client.get(f"/api/v1/addresses/{addr.id}", headers=hv)).json()["cert_delivery"]
    assert len(cd["agents"]) == 1
    assert cd["push_targets"] == []
