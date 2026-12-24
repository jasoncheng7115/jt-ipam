"""公開 DNS（Cloudflare）紀錄的應用：指向哪個來源站、配上對外開放服務、外部 DNS 解析、設定問題、端點。"""
from __future__ import annotations

import uuid
from typing import Any

import pytest
from app.models.address import IPAddress
from app.models.dns import DNSRecord, DNSServer, DNSZone
from app.models.encrypted_secret import EncryptedSecret
from app.models.external_dns import ExternalDnsResult, IntegrationOwnAddress
from app.models.firewall import OPNsenseFirewall
from app.models.nat import NATTranslation
from app.models.section import Section
from app.models.subnet import Subnet
from app.services import external_dns as ed
from app.services import public_dns as pd
from app.services import public_dns_audit as audit
from app.services.anomaly import _item_fingerprint, detect_dangling_dns
from app.services.fw_lookup import attack_surface
from sqlalchemy import select

pytestmark = pytest.mark.anyio

TUNNEL = "11111111-2222-3333-4444-555555555555"
WAN1, WAN2 = "203.0.113.10", "198.51.100.10"


def R(name, typ, value, proxied=False, zone="example.com") -> pd.PublicRecord:
    return pd.PublicRecord(id=uuid.uuid4(), name=name, type=typ, value=value, proxied=proxied, zone=zone,
                           server_id=uuid.uuid4(), server="cf")


# ── 名稱 → 來源站 ─────────────────────────────────────────────────────

def test_cname_chains_are_followed_and_any_proxied_link_counts() -> None:
    n = pd.build_names([
        R("origin.example.com", "A", WAN1), R("origin.example.com", "AAAA", "2001:db8::10"),
        R("web.example.com", "CNAME", "origin.example.com", proxied=True),
        R("www.example.com", "CNAME", "web.example.com"),
        R("saas.example.com", "CNAME", "shops.vendor.example"),
        R("app.example.com", "CNAME", f"{TUNNEL}.cfargotunnel.com", proxied=True),
        R("loop1.example.com", "CNAME", "loop2.example.com"), R("loop2.example.com", "CNAME", "loop1.example.com"),
        R("*.example.com", "A", WAN1)])
    assert n["www.example.com"].addresses == ["2001:db8::10", WAN1] and n["www.example.com"].proxied
    assert not n["origin.example.com"].proxied
    assert n["saas.example.com"].external == "shops.vendor.example" and not n["saas.example.com"].addresses
    assert n["app.example.com"].tunnel == TUNNEL and n["app.example.com"].external is None
    assert n["loop1.example.com"].addresses == [] and n["loop1.example.com"].external is None
    assert n["*.example.com"].wildcard and not n["www.example.com"].wildcard


def test_a_proxied_name_only_reaches_the_ports_cloudflare_proxies() -> None:
    p = pd.PublicName(name="www", zone="z", server="cf", proxied=True)
    d = pd.PublicName(name="vpn", zone="z", server="cf")
    assert p.reaches([(443, 443)], "tcp") and p.reaches([(8443, 8443)]) and p.reaches(None) and p.reaches([(400, 500)])
    assert not p.reaches([(22, 22)]) and not p.reaches([(3389, 3389)], "tcp") and not p.reaches([(443, 443)], "udp")
    assert d.reaches([(22, 22)]) and d.reaches([(1194, 1194)], "udp")


@pytest.mark.parametrize(("ip", "internal"), [
    ("10.1.2.3", True), ("172.16.0.1", True), ("172.32.0.1", False), ("192.168.200.1", True), ("100.64.0.1", True),
    ("169.254.1.1", True), ("fd00::1", True), ("fe80::1", True), ("203.0.113.1", False), ("2001:db8::1", False),
    ("not-an-ip", False)])
def test_internal_addresses(ip, internal) -> None:
    assert pd.is_internal_address(ip) is internal


# ── 對外開放服務 ──────────────────────────────────────────────────────

async def _cf(db, records: list[tuple[str, str, str, bool]], *, zone="example.com", enabled=True, name="cf") -> DNSServer:
    s = DNSServer(name=name, type="cloudflare", enabled=enabled)
    db.add(s)
    await db.flush()
    z = DNSZone(server_id=s.id, name=zone, type="forward")
    db.add(z)
    await db.flush()
    db.add_all([DNSRecord(zone_id=z.id, name=n, type=t, value=v, proxied=p, source="from_dns_pulled")
                for n, t, v, p in records])
    await db.flush()
    return s


async def _host(db, ip="10.20.0.5", cidr="10.20.0.0/24", **kw) -> IPAddress:
    sec = Section(name=f"s-{uuid.uuid4().hex[:6]}")
    db.add(sec)
    await db.flush()
    sn = Subnet(section_id=sec.id, cidr=cidr)
    db.add(sn)
    await db.flush()
    ipa = IPAddress(subnet_id=sn.id, ip=ip, **kw)
    db.add(ipa)
    await db.flush()
    return ipa


async def _fw(db, wans: dict[str, list[str] | None], name="fw-a") -> OPNsenseFirewall:
    fw = OPNsenseFirewall(name=name, api_url="https://192.0.2.1", api_key_enc=b"x", api_key_nonce=b"x",
                          api_secret_enc=b"x", api_secret_nonce=b"x")
    db.add(fw)
    await db.flush()
    db.add_all([IntegrationOwnAddress(source_type="opnsense", source_id=fw.id, instance_name=name, address=a,
                                      interfaces=i) for a, i in wans.items()])
    await db.flush()
    return fw


def _nat(fw, ipa, port, *, iface="WAN", dport=None, proto="tcp", **kw) -> NATTranslation:
    return NATTranslation(type="port_forward", name=f"fwd-{port}", protocol=proto, src_port=port,
                          dst_port=dport or port, dst_ip_id=ipa.id, src_interface=iface,
                          source_origin=f"opnsense:{fw.id}", disabled=False, **kw)


async def _names(db) -> dict[int, list[tuple[Any, ...]]]:
    out: dict[int, list[tuple[Any, ...]]] = {}
    for i in await attack_surface(db):
        assert "_nat" not in i, "內部欄位不可外流"
        out.setdefault(i["port"], []).extend(
            (n["name"], n["proxied"], n["address"], n["ambiguous"]) for n in i.get("public_names", []))
    return out


async def test_nat_openings_get_the_names_of_the_address_on_the_same_interface(db_session) -> None:
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan", "igb0"], WAN2: ["opt1", "wan2"], "10.20.0.1": ["lan"]})
    db_session.add_all([_nat(fw, ipa, 443), _nat(fw, ipa, 22), _nat(fw, ipa, 25, iface="WAN2"),
                        _nat(fw, ipa, 9443, iface="LAN", dport=9443)])
    await _cf(db_session, [("www.example.com", "A", WAN1, True), ("ssh.example.com", "A", WAN1, False),
                           ("mail.example.com", "A", WAN2, False), ("other.example.com", "A", "192.0.2.77", False)])
    got = await _names(db_session)
    assert got[443] == [("ssh.example.com", False, WAN1, False), ("www.example.com", True, WAN1, False)]
    assert got[22] == [("ssh.example.com", False, WAN1, False)], "經過代理的名稱連不到 22"
    assert got[25] == [("mail.example.com", False, WAN2, False)]
    assert got[9443] == [], "LAN 介面上的轉址規則不是對外開口"


async def test_without_interface_data_the_match_is_marked_ambiguous(db_session) -> None:
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: None, WAN2: None})
    db_session.add(_nat(fw, ipa, 443))
    await _cf(db_session, [("www.example.com", "A", WAN1, False), ("mail.example.com", "A", WAN2, False)])
    assert (await _names(db_session))[443] == [("mail.example.com", False, WAN2, True), ("www.example.com", False, WAN1, True)]


async def test_the_external_address_of_the_nat_wins_over_the_interface(db_session) -> None:
    ipa = await _host(db_session)
    ext = await _host(db_session, WAN2, "198.51.100.0/24")
    fw = await _fw(db_session, {WAN1: ["wan"], WAN2: ["wan"]})
    db_session.add(_nat(fw, ipa, 443, src_ip_id=ext.id))
    await _cf(db_session, [("www.example.com", "A", WAN1, False), ("mail.example.com", "A", WAN2, False)])
    assert (await _names(db_session))[443] == [("mail.example.com", False, WAN2, False)]


async def test_disabled_public_dns_is_not_used(db_session) -> None:
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add(_nat(fw, ipa, 443))
    await _cf(db_session, [("www.example.com", "A", WAN1, False)], enabled=False)
    assert (await _names(db_session))[443] == []
    assert not await pd.configured(db_session)


# ── 外部 DNS 解析 ─────────────────────────────────────────────────────

CF_EDGE = "104.16.1.1"


def _ans(*a, rcode="NOERROR", auth=False) -> dict[str, Any]:
    return {"resolver": "r", "rcode": rcode, "a": list(a), "aaaa": [], "cname": None, "ttl": 60,
            "authoritative": auth, "error": None}


def _pub(**kw) -> pd.PublicName:
    return pd.PublicName(name="www.example.com", zone="example.com", server="cf", **{"proxied": True, **kw})


OWN = {WAN1: ed.OwnAddress(label="fw-a（opnsense）", firewall="fw-a")}


@pytest.mark.parametrize(("public", "answers", "fws", "status"), [
    (_pub(addresses=[WAN1]), [_ans(CF_EDGE)], {"fw-a"}, "proxied"),
    # 每個解析器拿到不同的 Cloudflare 位址是正常的
    (_pub(addresses=[WAN1]), [_ans(CF_EDGE), _ans("104.16.2.2")], {"fw-a"}, "proxied"),
    (_pub(addresses=[WAN1]), [_ans(CF_EDGE)], set(), "no_path"),
    (_pub(addresses=["192.0.2.200"]), [_ans(CF_EDGE)], set(), "foreign"),
    (_pub(tunnel=TUNNEL), [_ans(CF_EDGE)], set(), "proxied"),
    (_pub(external="shops.vendor.example"), [_ans(CF_EDGE)], set(), "foreign"),
    # 沒有代理：查到的就是紀錄的值
    (_pub(proxied=False, addresses=[WAN1]), [_ans(WAN1)], {"fw-a"}, "consistent"),
    (_pub(proxied=False, addresses=[WAN1]), [_ans(WAN1)], set(), "no_path"),
    (_pub(proxied=False, addresses=[WAN1]), [_ans(WAN1), _ans("192.0.2.9")], {"fw-a"}, "mismatch"),
    (_pub(addresses=[WAN1]), [_ans(rcode="NXDOMAIN")], {"fw-a"}, "not_public"),
    (_pub(addresses=[WAN1]), [_ans(rcode="TIMEOUT")], {"fw-a"}, "query_failed"),
    (_pub(addresses=[WAN1]), [], {"fw-a"}, "not_checked"),
    # 內部名稱沒有防火牆資訊時維持原本的判斷
    (None, [_ans(WAN1)], set(), "consistent"),
])
def test_external_status(public, answers, fws, status) -> None:
    assert ed.classify(answers, own=OWN, ranges=[], row_firewalls=fws, public=public)["status"] == status


async def test_public_names_are_queried_and_shown_without_configuring_domains(db_session, admin_user, monkeypatch) -> None:
    asked: list[str] = []
    answers = {"www.example.com": [CF_EDGE], "vpn.example.com": [WAN1]}

    async def resolve(name, settings):
        asked.append(name)
        return [ed.Answer("cf", "NOERROR", a=answers.get(name, []))]
    notified: list[Any] = []

    async def notify(session, **kw):
        notified.append(kw)
        return 1
    monkeypatch.setattr(ed, "resolve_name", resolve)
    monkeypatch.setattr("app.services.notification.notify_admins_event", notify)
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add(_nat(fw, ipa, 443))
    await _cf(db_session, [("www.example.com", "A", WAN1, True), ("vpn.example.com", "A", WAN1, False),
                           ("*.example.com", "A", WAN1, False),
                           ("app.example.com", "CNAME", f"{TUNNEL}.cfargotunnel.com", True)])
    await ed.save_settings(db_session, {"resolvers": [{"name": "cf", "address": "192.0.2.53"}], "public_domains": [],
                                        "query_authoritative": False}, user_id=admin_user.id)
    await db_session.commit()
    assert (await ed.run_round(db_session))["names"] == 3
    assert sorted(asked) == ["app.example.com", "vpn.example.com", "www.example.com"], "萬用名稱不查"

    v = await ed.view(db_session)
    assert v["configured"] and v["has_public_dns"] and not v["names_truncated"]
    www = v["names"]["www.example.com"]
    assert www["status"] == "proxied"
    assert www["public"] == {"server": "cf", "zone": "example.com", "proxied": True, "wildcard": False, "tunnel": None,
                             "tunnel_name": None, "tunnel_up": None, "login": None,
                             "external": None, "origin": [WAN1], "origin_owners": {WAN1: "fw-a（opnsense）"}}
    assert v["names"]["vpn.example.com"]["status"] == "consistent"
    assert v["names"]["*.example.com"]["status"] == "not_checked"

    # Cloudflare 自己換位址不是變動；沒有代理的換了才是
    answers.update({"www.example.com": ["104.16.9.9"], "vpn.example.com": ["192.0.2.9"]})
    assert (await ed.run_round(db_session))["changed"] == 1
    assert [h in str(notified) for h in ("vpn.example.com", "www.example.com")] == [True, False]


# ── 設定問題 ──────────────────────────────────────────────────────────

async def _kinds(db) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for f in await audit.findings(db):
        out.setdefault(f["kind"], []).append(f)
        assert f["kind"] in audit.KINDS and f["detail"] and f["detail_key"] == f"anomaly.pdns.{f['kind']}"
    return out


async def test_internal_addresses_and_exposed_origins(db_session) -> None:
    await _cf(db_session, [("nas.example.com", "A", "192.168.200.5", False), ("www.example.com", "A", WAN1, True),
                           ("ftp.example.com", "A", WAN1, False), ("old.example.com", "CNAME", "ftp.example.com", False),
                           ("alone.example.com", "A", WAN2, False)])
    k = await _kinds(db_session)
    assert [(x["name"], x["value"]) for x in k["internal_address"]] == [("nas.example.com", "192.168.200.5")]
    assert [(x["value"], x["names"], x["name"]) for x in k["origin_exposed"]] == [
        (WAN1, ["ftp.example.com", "old.example.com"], "www.example.com")]
    assert "mail_no_spf" not in k, "不收信的網域不檢查"
    fp = _item_fingerprint(k["origin_exposed"][0])
    await _cf(db_session, [("extra.example.net", "A", WAN1, False)], zone="example.net", name="cf2")
    assert _item_fingerprint((await _kinds(db_session))["origin_exposed"][0]) == fp, "多一個名稱不該再通知一次"


async def test_a_cname_whose_target_is_gone(db_session) -> None:
    await _cf(db_session, [("shop.example.com", "CNAME", "gone.vendor.example", False),
                           ("blog.example.com", "CNAME", "alive.vendor.example", False),
                           ("slow.example.com", "CNAME", "slow.vendor.example", False),
                           ("never.example.com", "CNAME", "x.vendor.example", False)])

    def res(name, resolver, rcode, a=()):
        return ExternalDnsResult(fqdn=name, resolver=resolver, rcode=rcode, a=list(a), aaaa=[], authoritative=False)
    db_session.add_all([res("shop.example.com", "r1", "NXDOMAIN"), res("shop.example.com", "r2", "NXDOMAIN"),
                        res("blog.example.com", "r1", "NOERROR", ["192.0.2.80"]),
                        res("slow.example.com", "r1", "NXDOMAIN"), res("slow.example.com", "r2", "TIMEOUT")])
    await db_session.flush()
    assert [(x["name"], x["value"]) for x in (await _kinds(db_session))["dangling_cname"]] == [
        ("shop.example.com", "gone.vendor.example")]


@pytest.mark.parametrize(("txt", "dmarc", "expected"), [
    ([], [], {"mail_no_spf", "mail_no_dmarc"}),
    (['"v=spf1 include:_spf.vendor.example ~all"'], [("TXT", '"v=DMARC1; p=reject"')], set()),
    (['v=spf1 ip4:203.0.113.0/24 -all'], [("CNAME", "example.com.dmarc.vendor.example")], set()),
    (['"v=spf1 a mx " "+all"'], [("TXT", "v=DMARC1; p=none")], {"spf_permissive"}),
    (['"v=spf1 all"'], [("TXT", "something else")], {"spf_permissive", "mail_no_dmarc"}),
    (['"google-site-verification=abc"'], [("TXT", "v=DMARC1; p=none")], {"mail_no_spf"}),
])
async def test_mail_authentication(db_session, txt, dmarc, expected) -> None:
    await _cf(db_session, [("example.com", "MX", "10 mail.example.com", False),
                           *[("example.com", "TXT", t, False) for t in txt],
                           *[("_dmarc.example.com", t, v, False) for t, v in dmarc]])
    assert set(await _kinds(db_session)) == expected


async def test_domains_that_refuse_mail_and_subzones_with_a_parent_policy(db_session) -> None:
    await _cf(db_session, [("nomail.example", "MX", "0 .", False)], zone="nomail.example")
    assert await _kinds(db_session) == {}
    await _cf(db_session, [("_dmarc.example.com", "TXT", "v=DMARC1; p=reject", False)], name="cf2")
    await _cf(db_session, [("sub.example.com", "MX", "10 mail.example.com", False),
                           ("sub.example.com", "TXT", "v=spf1 mx -all", False)], zone="sub.example.com", name="cf3")
    assert await _kinds(db_session) == {}


async def test_public_records_are_not_dangling_dns(db_session) -> None:
    """指向代管服務或防火牆公網位址的公開紀錄不會登記在 IPAM，不是懸空。"""
    await _cf(db_session, [("www.example.com", "A", "192.0.2.200", False)])
    assert await detect_dangling_dns(db_session) == []


# ── 端點 ──────────────────────────────────────────────────────────────

async def _internal(db, records: list[tuple[str, str]]) -> DNSServer:
    s = DNSServer(name="ns1", type="bind9")
    db.add(s)
    await db.flush()
    z = DNSZone(server_id=s.id, name="example.com", type="forward")
    db.add(z)
    await db.flush()
    db.add_all([DNSRecord(zone_id=z.id, name=n, type="A", value=v, source="from_dns_pulled",
                          consistency_state="dns_only") for n, v in records])
    await db.flush()
    return s


async def test_record_list_marks_public_records(client, auth_headers, db_session) -> None:
    await _fw(db_session, {WAN1: ["wan"]})
    await _cf(db_session, [("www.example.com", "A", WAN1, True)])
    await _internal(db_session, [("gone.example.com", "10.9.9.9")])
    await db_session.commit()
    r = await client.get("/api/v1/dns/records", headers=auth_headers)
    assert r.status_code == 200, r.text
    rows = {x["name"]: x for x in (r.json()["items"] if isinstance(r.json(), dict) else r.json())}
    www = rows["www.example.com"]
    assert (www["public"], www["proxied"], www["target_owner"]) == (True, True, "fw-a（opnsense）")
    assert rows["gone.example.com"]["public"] is False

    missing = await client.get("/api/v1/dns/records?missing_ip=true", headers=auth_headers)
    names = [x["name"] for x in (missing.json()["items"] if isinstance(missing.json(), dict) else missing.json())]
    assert {"www.example.com", "gone.example.com"} & set(names) == {"gone.example.com"}


async def test_public_and_internal_dns_cannot_share_a_compare_group(client, auth_headers, db_session) -> None:
    cf, ns = await _cf(db_session, []), await _internal(db_session, [])
    await db_session.commit()
    r = await client.post("/api/v1/dns/compare-groups", headers=auth_headers,
                          json={"name": "mix", "server_ids": [str(cf.id), str(ns.id)]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "dns_compare_group_public"


async def test_switching_to_cloudflare_drops_the_old_api_url(client, auth_headers, db_session) -> None:
    """改成 Cloudflare 之後，token 不可以送到原本那台 DNS 的網址。"""
    s = DNSServer(name="pdns", type="powerdns", api_url="https://192.0.2.8:8081")
    db_session.add(s)
    await db_session.commit()
    r = await client.patch(f"/api/v1/dns/servers/{s.id}", headers=auth_headers,
                           json={"type": "cloudflare", "api_key": "t" * 40})
    assert r.status_code == 200, r.text
    await db_session.refresh(s)
    assert s.api_url is None


async def test_cloudflare_needs_its_own_token(client, auth_headers, db_session) -> None:
    """沒貼 token 不能存；換類型時舊伺服器的金鑰不能留給新伺服器用（兩個方向都是）。"""
    r = await client.post("/api/v1/dns/servers", headers=auth_headers, json={"name": "cf-none", "type": "cloudflare"})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "cloudflare_incomplete", r.text
    r = await client.post("/api/v1/dns/servers", headers=auth_headers, json={
        "name": "pdns-switch", "type": "powerdns", "api_url": "https://pdns.example.com:8081", "api_key": "old-key"})
    sid = r.json()["id"]
    r = await client.patch(f"/api/v1/dns/servers/{sid}", headers=auth_headers, json={"type": "cloudflare"})
    assert r.status_code == 422, r.text
    r = await client.patch(f"/api/v1/dns/servers/{sid}", headers=auth_headers, json={"type": "cloudflare", "api_key": "cf-token"})
    assert r.status_code == 200, r.text
    r = await client.patch(f"/api/v1/dns/servers/{sid}", headers=auth_headers, json={
        "type": "powerdns", "api_url": "https://pdns.example.com:8081"})
    assert r.status_code == 200, r.text
    left = (await db_session.execute(select(EncryptedSecret).where(EncryptedSecret.object_id == uuid.UUID(sid)))).all()
    assert left == []


async def test_domains_only_on_cloudflare_are_suggested(client, auth_headers, db_session) -> None:
    from app.models.domain import Domain
    db_session.add(Domain(name="example.com"))
    for z in ("example.com", "sub.example.com", "example.net"):
        await _cf(db_session, [], zone=z, name=f"cf-{z}")
    await _internal(db_session, [])
    await db_session.commit()
    r = await client.get("/api/v1/domains/suggestions", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"names": ["example.net"], "total": 1}


# ── 其他用到 DNS 紀錄的地方 ────────────────────────────────────────────

async def test_names_that_reach_a_host_from_the_internet(db_session) -> None:
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"], WAN2: ["wan2"]})
    db_session.add_all([_nat(fw, ipa, 443), _nat(fw, ipa, 8443), _nat(fw, ipa, 22, iface="WAN2"),
                        NATTranslation(type="port_forward", name="off", protocol="tcp", src_port=25, dst_port=25,
                                       dst_ip_id=ipa.id, src_interface="WAN2", source_origin=f"opnsense:{fw.id}",
                                       disabled=True)])
    await _cf(db_session, [("www.example.com", "A", WAN1, True), ("mail.example.com", "A", WAN2, False),
                           ("int.example.com", "A", "10.20.0.5", False), ("else.example.com", "A", "192.0.2.77", False)])
    got = [(n["name"], n["via"], n["ports"], n["proxied"]) for n in
           await pd.names_for_host(db_session, "10.20.0.5", ipa.id)]
    assert got == [("int.example.com", "direct", [], False), ("mail.example.com", "nat", [22], False),
                   ("www.example.com", "nat", [443, 8443], True)]


async def test_change_impact_lists_public_records_and_names_behind_nat(db_session, admin_user) -> None:
    from tests.test_change_impact_engine import _run
    ipa = await _host(db_session)
    wan = await _host(db_session, WAN1, "203.0.113.0/24")
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add(_nat(fw, ipa, 443))
    await _cf(db_session, [("www.example.com", "A", WAN1, True), ("vpn.example.com", "A", WAN1, False)])
    res = await _run(db_session, admin_user, wan, "203.0.113.99")
    assert sorted((f.rule_id, f.params["name"]) for f in res.findings if f.rule_id.startswith("dns.")) == [
        ("dns.public_origin", "www.example.com"), ("dns.public_record", "vpn.example.com")]
    res = await _run(db_session, admin_user, ipa, "10.20.0.99")
    found = sorted((f.rule_id, f.params["name"], f.params["ports"]) for f in res.findings if f.rule_id.startswith("dns."))
    assert found == [("dns.public_name", "vpn.example.com", "443"), ("dns.public_name", "www.example.com", "443")]


async def test_kubernetes_host_names_are_not_compared_with_public_dns(db_session) -> None:
    from app.services.k8s import dns_answers
    s = await _cf(db_session, [("shop.example.com", "A", WAN1, True)])
    from sqlalchemy import update
    await db_session.execute(update(DNSRecord).values(name_norm="shop.example.com"))
    assert await dns_answers(db_session, {"shop.example.com"}) == {}
    s.type = "bind9"
    await db_session.flush()
    assert await dns_answers(db_session, {"shop.example.com"}) == {"shop.example.com": {WAN1}}


async def test_ai_tools_answer_with_public_names(db_session, admin_user) -> None:
    from app.mcp import tools
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add(_nat(fw, ipa, 443))
    await _cf(db_session, [("www.example.com", "A", WAN1, True), ("saas.example.com", "CNAME", "x.vendor.example", False)])
    await _internal(db_session, [("gone.example.com", "10.9.9.9")])
    await db_session.commit()
    s = await tools.list_attack_surface(db_session, user=admin_user, fqdn="www.example.com")
    assert [(i["ip"], i["port"], i["public_names"][0]["name"]) for i in s["items"]] == [("10.20.0.5", 443, "www.example.com")]
    assert s["external_dns"]["www.example.com"]["public"]["proxied"] is True
    s = await tools.list_attack_surface(db_session, user=admin_user, fqdn="saas.example.com")
    assert s["items"] == [] and s["external_dns"]["saas.example.com"]["public"]["external"] == "x.vendor.example"

    recs = {r["name"]: r for r in (await tools.list_dns_records(db_session, user=admin_user))["records"]}
    assert recs["www.example.com"]["public_dns"] and "consistency_state" not in recs["www.example.com"]
    assert recs["gone.example.com"]["consistency_state"] == "dns_only"
    missing = await tools.list_dns_records(db_session, user=admin_user, missing_ip=True)
    assert [r["name"] for r in missing["records"]] == ["gone.example.com"]
    look = await tools.dns_lookup(db_session, user=admin_user, name="www.example")
    assert look["records"][0]["proxied"] is True
    c = await tools.check_dns_consistency(db_session, user=admin_user)
    assert c["total"] == 1 and [x["server"] for x in c["by_server"]] == ["ns1"]


async def test_run_endpoint_needs_only_a_resolver_when_public_dns_is_there(client, auth_headers, db_session, admin_user) -> None:
    await ed.save_settings(db_session, {"resolvers": [{"name": "r", "address": "192.0.2.53"}], "public_domains": []},
                           user_id=admin_user.id)
    await db_session.commit()
    r = await client.post("/api/v1/anomalies/attack-surface/external-dns/run", headers=auth_headers)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "ext_dns_not_configured"


async def test_dossier_and_triage_mention_the_public_names(db_session, admin_user) -> None:
    from app.services.investigate import _sec_public_names
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add(_nat(fw, ipa, 443))
    await _cf(db_session, [("www.example.com", "A", WAN1, True)])

    class C:
        session, ip = db_session, "10.20.0.5"
    C.ipa = ipa  # type: ignore[attr-defined]
    assert [n["name"] for n in await _sec_public_names(C)] == ["www.example.com"]  # type: ignore[arg-type]
