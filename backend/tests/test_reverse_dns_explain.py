"""反解（PTR）名稱要說得出原因（使用者 2026-12-24）。

一台主機改過名，PTR 還是舊名字：畫面只寫「掃描代理：<舊名>」，在 jt-ipam 裡查不出為什麼。
其實那筆 PTR 早就從 DNS 同步進來了，只是沒有跟主機名稱連起來。
"""
from __future__ import annotations

import uuid

import pytest
from app.core.security import hash_password
from app.models.address import IPAddress
from app.models.dns import DNSRecord, DNSServer, DNSZone
from app.models.permission import Permission
from app.models.scan_agent import ScanAgent
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.user import User
from app.services.hostname import apply_observation
from app.services.hostname_reports import HostnameRun
from app.services.investigate import collect_dossier
from app.services.reverse_dns import explain_reverse_name

IP = "198.51.100.86"
PTR = "86.100.51.198.in-addr.arpa"


async def _ip(s) -> IPAddress:
    sec = Section(name=f"rd-{uuid.uuid4().hex[:6]}")
    s.add(sec)
    await s.flush()
    sub = Subnet(section_id=sec.id, cidr="198.51.100.0/24")
    s.add(sub)
    await s.flush()
    ip = IPAddress(subnet_id=sub.id, ip=IP)
    s.add(ip)
    await s.flush()
    return ip


async def _dns(s, *, name="dc-a", kind="univention_ucs", records=(), zone="example.test") -> DNSServer:
    srv = DNSServer(name=name, type=kind, api_url="https://192.0.2.53")
    s.add(srv)
    await s.flush()
    fwd = DNSZone(server_id=srv.id, name=zone, type="forward")
    rev = DNSZone(server_id=srv.id, name="100.51.198.in-addr.arpa", type="reverse")
    s.add_all([fwd, rev])
    await s.flush()
    for n, t, v in records:
        s.add(DNSRecord(zone_id=(rev if t == "PTR" else fwd).id, name=n, type=t, value=v, source="from_dns_pulled",
                        consistency_state="dns_only", name_norm=n.lower().rstrip("."), value_norm=v.lower().rstrip(".")))
    await s.flush()
    return srv


OTHER = ("other.example.test", "A", "198.51.100.9")


async def test_ptr_without_forward_names_the_record_and_server(db_session):
    for n in ("dc-a", "dc-b"):
        await _dns(db_session, name=n, records=[(PTR, "PTR", "old-1.example.test"), OTHER])
    r = await explain_reverse_name(db_session, ip=IP, name="old-1.example.test.", current="app7")
    assert r["ptr"] == PTR
    assert r["servers"] == ["dc-a", "dc-b"]
    assert (r["forward"], r["forward_ips"], r["problem"]) == ("missing", [], "no_forward")


async def test_ptr_whose_name_belongs_to_another_ip(db_session):
    await _dns(db_session, records=[(PTR, "PTR", "old-1.example.test"), ("old-1.example.test", "A", "198.51.100.40")])
    r = await explain_reverse_name(db_session, ip=IP, name="old-1.example.test", current="app7")
    assert (r["forward"], r["forward_ips"], r["problem"]) == ("elsewhere", ["198.51.100.40"], "elsewhere")


async def test_ptr_that_also_resolves_back_is_not_a_problem(db_session):
    """兩個名字都對（服務名與主機名）：說明來源就好，不要叫人去刪。"""
    await _dns(db_session, records=[(PTR, "PTR", "web.example.test"), ("web.example.test", "A", IP)])
    r = await explain_reverse_name(db_session, ip=IP, name="web.example.test", current="app7")
    assert (r["forward"], r["problem"]) == ("match", None)


@pytest.mark.parametrize("current", ["old-1", "OLD-1.example.test.", None])
async def test_same_name_is_not_a_problem(db_session, current):
    await _dns(db_session, records=[(PTR, "PTR", "old-1.example.test"), OTHER])
    r = await explain_reverse_name(db_session, ip=IP, name="old-1.example.test", current=current)
    assert r["problem"] is None


@pytest.mark.parametrize(("records", "name"), [
    ([(PTR, "PTR", "old-1.elsewhere.test"), OTHER], "old-1.elsewhere.test"),          # 那個網域不歸 jt-ipam 讀
    ([(PTR, "PTR", "old-1.lab.example.test"), OTHER], "old-1.lab.example.test"),      # 可能是委派出去的子網域
    ([(PTR, "PTR", "old-1.example.test"), ("*.example.test", "A", "198.51.100.5")], "old-1.example.test"),
    ([(PTR, "PTR", "old-1.example.test"), ("old-1.example.test", "CNAME", "x.example.test"), OTHER],
     "old-1.example.test"),
    ([(PTR, "PTR", "old-1.example.test")], "old-1.example.test"),                      # 正解區域是空的：可能沒讀到
    ([(PTR, "PTR", "old-1")], "old-1"),
])
async def test_unsure_is_said_as_unsure(db_session, records, name):
    await _dns(db_session, records=records)
    r = await explain_reverse_name(db_session, ip=IP, name=name, current="app7")
    assert (r["forward"], r["problem"]) == ("unknown", None)


async def test_no_dns_integration_still_gives_the_ptr_name(db_session):
    r = await explain_reverse_name(db_session, ip="2001:db8::1", name="old-1.example.test", current="app7")
    assert r["ptr"].endswith(".ip6.arpa")
    assert (r["servers"], r["forward"], r["problem"]) == ([], "unknown", None)


async def test_dns_already_changed_since_the_scan(db_session):
    """DNS 已經改好、代理還沒再掃：不要再叫人去改那筆。"""
    await _dns(db_session, records=[(PTR, "PTR", "app7.example.test"), OTHER])
    r = await explain_reverse_name(db_session, ip=IP, name="old-1.example.test", current="app7")
    assert (r["servers"], r["now"], r["problem"]) == ([], ["app7.example.test"], "changed")


async def test_public_dns_is_not_used(db_session):
    await _dns(db_session, kind="cloudflare", records=[(PTR, "PTR", "old-1.example.test"), OTHER])
    r = await explain_reverse_name(db_session, ip=IP, name="old-1.example.test", current="app7")
    assert (r["servers"], r["forward"]) == ([], "unknown")


async def _reported(s) -> IPAddress:
    ip = await _ip(s)
    await _dns(s, records=[(PTR, "PTR", "old-1.example.test"), OTHER])
    agent = ScanAgent(name="agent-1", enroll_key_hash="z" * 64, enabled=True)
    s.add(agent)
    await s.flush()
    await apply_observation(s, ip=ip, source="manual", hostname="app7")
    run = HostnameRun(s, source="scanner", origin=f"scanner:{agent.id}")
    run.report(ip, "old-1.example.test")
    await run.finish(complete=False)
    await s.commit()
    return ip


async def _dept(s, subnet_id) -> tuple[User, str]:
    pw = "TestPassword2026!"
    u = User(username=f"d-{uuid.uuid4().hex[:8]}", email=f"{uuid.uuid4().hex[:8]}@t.local", display_name="D",
             password_hash=hash_password(pw), auth_provider="local", is_active=True, is_admin=False)
    s.add(u)
    await s.flush()
    s.add(Permission(object_type="subnet", object_id=subnet_id, principal_type="user", principal_id=u.id, level="read"))
    await s.commit()
    return u, pw


async def test_api_and_dossier_carry_the_same_explanation(client, db_session, auth_headers, admin_user):
    ip = await _reported(db_session)
    body = (await client.get(f"/api/v1/addresses/{ip.id}/hostname-sources", headers=auth_headers)).json()
    obs = {o["source"]: o for o in body["observations"]}
    assert obs["scanner"]["reverse_dns"]["problem"] == "no_forward"
    assert "reverse_dns" not in obs["manual"]

    d = await collect_dossier(db_session, user=admin_user, ip=IP)
    row = next(h for h in d["hostname_sources"] if h["source"] == "scanner")
    assert row["reverse_dns"] == obs["scanner"]["reverse_dns"]
    c = next(c for c in d["conflicts"] if c["code"] == "ptr_no_forward")
    assert c["params"] == {"name": "old-1.example.test", "ptr": PTR, "servers": "dc-a", "ips": "", "now": ""}


async def test_ptr_ignore_silences_the_warning(db_session, admin_user):
    ip = await _reported(db_session)
    ip.ptr_ignore = True
    await db_session.commit()
    d = await collect_dossier(db_session, user=admin_user, ip=IP)
    assert not [c for c in d["conflicts"] if c["code"].startswith("ptr_")]


async def test_department_user_does_not_see_dns_details(client, db_session):
    """DNS 是全域基礎設施：沒有全域讀取權限的人看得到名字，看不到是哪台 DNS 的哪一筆。"""
    ip = await _reported(db_session)
    u, pw = await _dept(db_session, ip.subnet_id)
    d = await collect_dossier(db_session, user=u, ip=IP)
    assert d["found"]
    assert "reverse_dns" not in str(d)
    assert "dc-a" not in str(d)
    tok = (await client.post("/api/v1/auth/login",
                             json={"username": u.username, "password": pw, "realm": "local"})).json()["access_token"]
    r = await client.get(f"/api/v1/addresses/{ip.id}/hostname-sources", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert "reverse_dns" not in r.text
    assert "old-1.example.test" in r.text
