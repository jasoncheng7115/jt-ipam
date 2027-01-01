"""源碼審查（2027-01，codex，1.0.44 發版前最後一輪）找到的項目。"""
from __future__ import annotations

import asyncio
import json
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import asyncssh
import pytest
from app.core.security import hash_password
from app.models.address import IPAddress
from app.models.customer import Customer
from app.models.device import Device
from app.models.device_group import DeviceGroup
from app.models.dhcp_sighting import DHCPSighting
from app.models.isoinsight import IsoInsightLease, IsoInsightSource
from app.models.k8s import K8sCidr, K8sCluster, K8sNode
from app.models.librenms import ARPEntry
from app.models.notification import WebhookSubscription
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.user import User
from app.models.virt import ProxmoxInstance, VirtCluster, VirtualMachine, VMInterface
from app.models.vrf import VRF
from app.models.wazuh import WazuhAgent, WazuhInstance
from fastapi import HTTPException

from tests.test_rbac_dns_objects import _user, auth
from tests.test_source_review_2027_01 import _add, _grant, _n
from tests.test_source_review_consoles_2027_01 import _token

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime.now(UTC)


async def _twins(s, cidr: str, ip: str):  # type: ignore[no-untyped-def]
    """兩個單位用同一段網段、同一個 IP。"""
    sec = await _add(s, Section(name=_n("s")))
    c1, c2 = await _add(s, Customer(name=_n("c1")), Customer(name=_n("c2")))
    a, b = await _add(s, Subnet(cidr=cidr, section_id=sec.id, customer_id=c1.id), Subnet(cidr=cidr, section_id=sec.id, customer_id=c2.id))
    ia, ib = await _add(s, IPAddress(ip=ip, subnet_id=a.id), IPAddress(ip=ip, subnet_id=b.id))
    return SimpleNamespace(a=a, b=b, ia=ia, ib=ib, c1=c1, c2=c2, sec=sec)


async def test_a_wazuh_agent_of_another_network_is_not_shown(db_session, client, auth_headers) -> None:
    w = await _twins(db_session, "10.91.0.0/24", "10.91.0.5")
    inst = await _add(db_session, WazuhInstance(name=_n("wz"), api_url="https://wazuh.example:55000", api_user="u", api_password_enc=b"x", api_password_nonce=b"x"))
    common = dict(instance_id=inst.id, ip="10.91.0.5", status="active", os_name="Ubuntu", os_platform="ubuntu", os_version="24.04", last_keep_alive=NOW)
    linked = await _add(db_session, WazuhAgent(agent_id="001", name="theirs", jt_ipam_address_id=w.ib.id, **common))
    dev = await _add(db_session, Device(name=_n("mine"), type="server"))
    w.ia.device_id = dev.id
    await db_session.commit()
    url = f"/api/v1/devices/{dev.id}/integrations"
    assert (await client.get(url, headers=auth_headers)).json()["wazuh"] is None
    from app.services.os_precedence import effective_os
    assert (await effective_os(db_session, w.ia))["os_guess"] is None
    linked.jt_ipam_address_id = None                  # 沒對應到哪一筆：兩個網段都有這個位址，分不出來，一樣不給
    await db_session.commit()
    assert (await client.get(url, headers=auth_headers)).json()["wazuh"] is None
    await db_session.delete(w.ib)
    await db_session.delete(w.b)
    await db_session.commit()                         # 只剩一個網段：照舊
    assert (await client.get(url, headers=auth_headers)).json()["wazuh"]["name"] == "theirs"


async def test_a_narrower_subnet_does_not_make_the_address_its_own(db_session, client, auth_headers) -> None:
    """甲登記 /24、乙登記其中的 /25：乙的比較細，不代表這個位址就是乙的。上層是依範圍自動算的，掛在甲底下也一樣。"""
    from app.services.unmanaged import for_subnet, sole_container
    s1, s2 = await _add(db_session, Section(name=_n("s1")), Section(name=_n("s2")))
    c1, c2 = await _add(db_session, Customer(name=_n("c1")), Customer(name=_n("c2")))
    wide = await _add(db_session, Subnet(cidr="10.94.0.0/24", section_id=s1.id, customer_id=c1.id))
    narrow = await _add(db_session, Subnet(cidr="10.94.0.0/25", section_id=s1.id, customer_id=c2.id, master_subnet_id=wide.id))
    await _add(db_session, ARPEntry(ip="10.94.0.9", mac="00:00:5e:00:53:09", source="librenms", last_seen_at=NOW))

    async def seen() -> tuple[bool, int]:
        await db_session.commit()
        return await sole_container(db_session, narrow.id, "10.94.0.9"), len(await for_subnet(db_session, narrow.id, limited=True))
    assert await seen() == (False, 0)                                    # 不同客戶
    narrow.customer_id, narrow.section_id = c1.id, s2.id
    assert await seen() == (False, 0)                                    # 不同區段
    narrow.section_id = s1.id
    assert await seen() == (True, 1)                                     # 同一個單位
    wide.customer_id, s1.customer_id, narrow.customer_id = None, c1.id, c2.id
    assert await seen() == (False, 0)                                    # 大網段的客戶是從區段繼承的
    narrow.customer_id = None
    assert await seen() == (True, 1)                                     # 兩邊都從同一個區段繼承
    s1.customer_id, narrow.customer_id = None, c2.id
    assert await seen() == (True, 1)                                     # 大網段沒有客戶，沒有別的單位
    wide.customer_id = c1.id
    await db_session.commit()
    # 看得到全部的人沒有外洩的問題，指示計照舊；只有這個子網路權限的帳號看不到
    url = f"/api/v1/addresses/unmanaged?subnet_id={narrow.id}"
    assert [r["ip"] for r in (await client.get(url, headers=auth_headers)).json()] == ["10.94.0.9"]
    u = await _user(db_session, ("subnet", narrow.id))
    r = await client.get(url, headers=auth(u))
    assert r.status_code == 200 and r.json() == []


async def test_kubernetes_records_follow_the_network_of_the_reader(db_session, admin_user) -> None:
    from app.services import k8s
    from app.services.investigate import collect_dossier
    w = await _twins(db_session, "10.92.0.0/24", "10.92.0.5")
    cl = await _add(db_session, K8sCluster(name=_n("k8s-theirs"), api_url="https://k8s.example", pod_network_routable=True))
    await _add(db_session, K8sNode(cluster_id=cl.id, name="node-theirs", ip="10.92.0.5"), K8sCidr(cluster_id=cl.id, kind="pod", cidr="10.92.0.0/25", routable=True))
    u = await _user(db_session)
    await _grant(db_session, u, "subnet", w.a.id)
    assert "node-theirs" not in json.dumps(await collect_dossier(db_session, user=u, ip="10.92.0.5"), default=str)
    assert "node-theirs" in json.dumps(await collect_dossier(db_session, user=admin_user, ip="10.92.0.5"), default=str)
    assert (await k8s.by_ip(db_session, w.ia.id, user=u))["pod_networks"] == []
    assert len((await k8s.by_ip(db_session, w.ia.id, user=admin_user))["pod_networks"]) == 1


async def test_dhcp_sightings_in_the_ip_history_follow_the_subnet(db_session, admin_user) -> None:
    from app.mcp.tools import get_ip_history
    w = await _twins(db_session, "10.93.0.0/24", "10.93.0.1")
    await _add(db_session, DHCPSighting(subnet_id=w.b.id, server_ip="10.93.0.1", server_mac="52:54:00:00:93:01", first_seen_at=NOW, last_seen_at=NOW))
    u = await _user(db_session)
    await _grant(db_session, u, "subnet", w.a.id)
    assert "52:54:00:00:93:01" not in json.dumps(await get_ip_history(db_session, user=u, ip="10.93.0.1"), default=str)
    assert "52:54:00:00:93:01" in json.dumps(await get_ip_history(db_session, user=admin_user, ip="10.93.0.1"), default=str)


async def test_a_mac_does_not_lead_to_the_vm_of_another_customer(db_session, admin_user) -> None:
    from app.services.pve_console import resolve_pve_target
    w = await _twins(db_session, "10.94.0.0/24", "10.94.0.5")
    cl = await _add(db_session, VirtCluster(name=_n("pve"), type="proxmox", customer_id=w.c2.id))
    await _add(db_session, ProxmoxInstance(cluster_id=cl.id, api_url="https://pve.example:8006", auth_username="u@pve", auth_token_id="t", enabled=True))
    vm = await _add(db_session, VirtualMachine(name="vm", cluster_id=cl.id, legacy_vmid=101, node="n1"))
    await _add(db_session, VMInterface(vm_id=vm.id, name="net0", mac="52:54:00:00:94:05"))
    for ip in (w.ia, w.ib):
        ip.mac = "52:54:00:00:94:05"
    free = await _add(db_session, Subnet(cidr="10.95.0.0/24", section_id=w.sec.id))
    loose = await _add(db_session, IPAddress(ip="10.95.0.5", subnet_id=free.id, mac="52:54:00:00:94:05"))
    u = await _user(db_session)
    for s in (w.a, free):
        await _grant(db_session, u, "subnet", s.id)
    assert await resolve_pve_target(db_session, w.ia, user=u) is None
    assert (await resolve_pve_target(db_session, w.ib, user=admin_user)).vmid == 101            # 同一個單位的照舊
    assert await resolve_pve_target(db_session, loose, user=u) is None                          # IP 沒有單位：看得到叢集的人才給
    assert (await resolve_pve_target(db_session, loose, user=admin_user)).vmid == 101
    clone = await _add(db_session, VirtualMachine(name="clone", cluster_id=cl.id, legacy_vmid=102, node="n1"))
    await _add(db_session, VMInterface(vm_id=clone.id, name="net0", mac="52:54:00:00:94:05"))
    assert await resolve_pve_target(db_session, w.ib, user=admin_user) is None                  # 兩台 VM 同一張網卡位址：不猜


async def test_group_size_counts_only_visible_members(db_session, client, auth_headers) -> None:
    from tests.test_rbac_dns_objects import auth
    g = await _add(db_session, DeviceGroup(name=_n("g"), kind="stack"))
    d1, _d2 = await _add(db_session, Device(name=_n("d1"), type="switch", group_id=g.id), Device(name=_n("d2"), type="switch", group_id=g.id))
    u = await _user(db_session)
    await _grant(db_session, u, "device", d1.id)
    for h, n in ((auth(u), 1), (auth_headers, 2)):
        assert (await client.get(f"/api/v1/devices/{d1.id}", headers=h)).json()["group"]["member_count"] == n
        rows = (await client.get("/api/v1/devices?page_size=100", headers=h)).json()["items"]
        assert next(r for r in rows if r["id"] == str(d1.id))["group"]["member_count"] == n


async def test_isoinsight_sources_follow_the_visible_leases(db_session, admin_user) -> None:
    from app.services.isoinsight.queries import query_leases
    w = await _twins(db_session, "10.96.0.0/24", "10.96.0.5")
    a, b = await _add(db_session, *(IsoInsightSource(name=_n(n), base_url="https://iso.example", username="u", password_enc=b"x", password_nonce=b"x") for n in "ab"))
    await _add(db_session, *(IsoInsightLease(source_id=s.id, ip="10.96.0.5", subnet_id=n.id, first_observed_at=NOW, lease_observed_at=NOW) for s, n in ((a, w.a), (b, w.b))))
    u, nobody = await _user(db_session), await _user(db_session)
    await _grant(db_session, u, "subnet", w.a.id)
    assert [s["id"] for s in (await query_leases(db_session, user=u))["sources"]] == [a.id]
    assert (await query_leases(db_session, user=nobody))["sources"] == []
    assert {s["id"] for s in (await query_leases(db_session, user=admin_user))["sources"]} >= {a.id, b.id}


async def test_warroom_header_names_only_what_the_viewer_may_see(db_session, admin_user) -> None:
    from app.api.v1.endpoints.warroom import _scope_summary
    w = await _twins(db_session, "10.97.0.0/24", "10.97.0.5")
    cfg = {"scope": {"customers": [str(w.c1.id), str(w.c2.id)], "sections": [], "subnets": [str(w.a.id), str(w.b.id)]}}
    u = await _user(db_session)
    assert await _scope_summary(db_session, cfg, u) == {"names": [], "more": 0}
    await _grant(db_session, u, "subnet", w.a.id)
    assert await _scope_summary(db_session, cfg, u) == {"names": ["10.97.0.0/24"], "more": 0}
    full = await _scope_summary(db_session, cfg, admin_user)
    assert len(full["names"]) == 2 and full["more"] == 2


async def test_a_read_only_token_gets_no_private_key_and_no_webhook_header(db_session, client, auth_headers, admin_user) -> None:
    from tests.test_cert_agents_api import _cert_with_version
    from app.models.certificate import CertVersion
    from sqlalchemy import select
    cid, *_ = await _cert_with_version(client, auth_headers)
    vid = await db_session.scalar(select(CertVersion.id).where(CertVersion.certificate_id == uuid.UUID(cid)))
    raw, _t = await _token(db_session, admin_user, ["read"])
    ro, url = {"Authorization": f"Bearer {raw}"}, f"/api/v1/certificates/{cid}/versions/{vid}/file?fmt="
    for fmt in ("key", "combined", "pfx"):
        assert (await client.get(url + fmt, headers=ro)).status_code == 403, fmt
        assert (await client.get(url + fmt, headers=auth_headers)).status_code == 200, fmt
    for fmt in ("cert", "fullchain", "der"):
        assert (await client.get(url + fmt, headers=ro)).status_code == 200, fmt
    await _add(db_session, WebhookSubscription(name=_n("wh"), target_url="https://hook.example/x", events=["*"], secret_enc=b"x", secret_nonce=b"x",
                                               headers={"Authorization": "Bearer hook-secret-value"}))
    r = await client.get("/api/v1/webhooks", headers=ro)
    assert r.status_code == 200 and "hook-secret-value" not in r.text and '"Authorization":"***"' in r.text.replace(" ", "")


async def test_every_export_format_is_either_public_or_guarded() -> None:
    """之後多了新格式、忘了分類：預設當成含私鑰。"""
    from app.api.v1.endpoints.certificates import _PUBLIC_FORMATS
    src = (ROOT / "backend/app/services/cert_service.py").read_text(encoding="utf-8").split("def export_cert_file(", 1)[1].split("\ndef ", 1)[0]
    assert set(re.findall(r'fmt == "(\w+)"', src)) - _PUBLIC_FORMATS == {"key", "combined", "pfx"}


async def test_failures_sent_at_the_same_time_are_all_counted(db_session, session_factory) -> None:
    from app.services.auth import locked_now, register_failure
    u = User(username=_n("u"), email="u@example.com", password_hash=hash_password("x" * 16), auth_provider="local", is_active=True)
    await _add(db_session, u)

    async def fail(barrier: asyncio.Barrier) -> None:
        async with session_factory() as s:
            mine = await s.get(User, u.id)
            await barrier.wait()                  # 大家都先讀到一樣的次數
            await register_failure(s, mine, actor_ip="203.0.113.9")
            await s.commit()
    b = asyncio.Barrier(5)
    await asyncio.gather(*(fail(b) for _ in range(5)))
    stale = u.locked_until
    assert stale is None and await locked_now(db_session, u)


async def test_radius_checks_the_account_that_was_selected(db_session, monkeypatch) -> None:
    from app.services import auth, radius_auth
    u = await _add(db_session, User(username=_n("alice"), email=f"{_n('bob')}@example.com", auth_provider="radius", is_active=True))
    seen: list[str] = []

    async def ok(username: str, password: str) -> bool:
        seen.append(username)
        return True
    monkeypatch.setattr(radius_auth, "authenticate", ok)
    monkeypatch.setattr(auth, "get_settings", lambda: SimpleNamespace(radius_enabled=True))
    got = await auth.authenticate(db_session, username=u.email, password="x", actor_ip=None, actor_user_agent=None, request_id=None)
    assert got.id == u.id and seen == [u.username]


async def test_the_phpipam_api_uses_the_rate_of_the_token(db_session, client, admin_user, monkeypatch) -> None:
    from app.api.phpipam import helpers
    raw, tok = await _token(db_session, admin_user, ["read"])
    used: list[str] = []

    async def limit(bucket: str) -> None:
        used.append(bucket)
        raise HTTPException(429, detail="slow down")
    monkeypatch.setattr(helpers, "limit_api_token", limit)
    assert (await client.get("/api/phpipam/x/sections/", headers={"token": raw})).status_code == 429 and used == [f"api_token:{tok.id}"]


async def test_logout_passes_the_browser_check_from_another_origin(client) -> None:
    from app.core.config import get_settings
    origin = (get_settings().cors_origins or ["http://127.0.0.1:5173"])[0]
    r = await client.options("/api/v1/auth/logout", headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                                             "Access-Control-Request-Headers": "x-requested-with"})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("bad", [{"n": 2**24}, {"n": 12345}, {"r": 4096}, {"p": 64}])
def test_key_derivation_settings_in_a_file_are_bounded(tmp_path: Path, bad: dict[str, int]) -> None:
    from app.services import backup_crypt
    from app.services.system_transfer import crypto
    args = {"n": 2**15, "r": 8, "p": 1, **bad}
    with pytest.raises(crypto.TransferCryptoError):
        crypto._derive_key("x" * 12, b"s" * 16, **args)
    with pytest.raises(backup_crypt.BackupCryptError):
        backup_crypt._key("x" * 12, b"s" * 16, **args)


async def test_an_unreadable_backup_passphrase_is_a_failure_not_plain_text(db_session, monkeypatch) -> None:
    from app.cli import backup_encrypt
    from app.models.system_setting import SystemSetting
    from app.services.system_config import BACKUP_ENC_KEY, get_backup_encryption, set_backup_encryption
    assert (await get_backup_encryption(db_session))["unreadable"] is False
    await set_backup_encryption(db_session, "a long passphrase", updated_by=None)
    row = await db_session.get(SystemSetting, BACKUP_ENC_KEY)
    row.value = {**row.value, "passphrase_enc": "v1:AAAA:AAAA"}
    await db_session.commit()
    cfg = await get_backup_encryption(db_session)
    assert cfg["unreadable"] is True and cfg["enabled"] is False

    async def broken() -> str | None:
        raise backup_encrypt.PassphraseUnreadable(backup_encrypt.UNREADABLE)
    monkeypatch.setattr(backup_encrypt, "_passphrase", broken)
    assert await asyncio.to_thread(backup_encrypt._stream, "2027-01-01") not in (0, backup_encrypt.NOT_CONFIGURED)


def test_restoring_over_old_files_does_not_keep_their_permissions(tmp_path: Path) -> None:
    from app.services import backup_crypt as bc
    src = tmp_path / "2027-01-01"
    src.mkdir()
    (src / "backend.env").write_text("SECRET=1\n")
    enc = bc.encrypt_dir(src, tmp_path / "b.jtbak", "a long passphrase")
    dest, other = tmp_path / "out", tmp_path / "other"
    (dest / "2027-01-01").mkdir(parents=True)
    other.write_text("untouched")
    (dest / "2027-01-01" / "backend.env").write_text("old")
    (dest / "2027-01-01" / "backend.env").chmod(0o644)
    bc.decrypt_file(enc, dest, "a long passphrase")
    got = dest / "2027-01-01" / "backend.env"
    assert got.read_text() == "SECRET=1\n" and got.stat().st_mode & 0o777 == 0o600
    got.unlink()
    got.symlink_to(other)
    with pytest.raises(bc.BackupCryptError):
        bc.decrypt_file(enc, dest, "a long passphrase")
    assert other.read_text() == "untouched"


def test_password_logins_never_load_the_keys_of_the_service_account() -> None:
    """asyncssh 的 client_keys 不給或給空清單，都會去載入 ~/.ssh/id_*；只有 None 才是不用金鑰。"""
    from app.services.ssh_tunnel import password_auth_options, pinned_connect_options
    o = password_auth_options("pw")
    assert o["client_keys"] is None and "publickey" not in o["preferred_auth"]
    assert pinned_connect_options("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGb9ECWmEzf6FQbrBZ9w7lshQhqowtrbLDFw4rXAxZuE")["config"] is None
    for p in (ROOT / "backend/app").rglob("*.py"):
        src = p.read_text(encoding="utf-8")
        if "asyncssh.connect(" not in src:
            continue
        assert not re.search(r'client_keys["\']?\]?\s*=\s*\[\]', src), f"{p}: 空清單等於載入預設金鑰"
        if p.name != "draytek.py":
            assert not re.search(r'kw\["password"\]\s*=|password=password', src), f"{p}: 用 password_auth_options"


class _FakeSftp:
    def __init__(self, uid: int, gid: int, may: set[tuple[int, int]]) -> None:
        self.owner, self.may = (uid, gid), may

    async def stat(self, _p: str) -> SimpleNamespace:
        return SimpleNamespace(uid=self.owner[0], gid=self.owner[1], permissions=0o600)

    async def chown(self, _p: str, uid: int, gid: int) -> None:
        if (uid, gid) not in self.may:
            raise asyncssh.SFTPPermissionDenied("no")
        self.owner = (uid, gid)


@pytest.mark.parametrize(("may", "mode", "owner"), [
    ({(0, 33)}, 0o640, (0, 33)),            # root：擁有者與群組都設得回去
    ({(1000, 33)}, 0o640, (1000, 33)),      # 屬於那個群組：至少群組設得回去
    (set(), 0o644, (1000, 1000)),           # 設不回去，但群組沒有比別人多看到什麼
    (set(), 0o640, None),                   # 設不回去而且會變成另一群人讀得到：不取代
])
async def test_overwriting_a_file_keeps_its_group(may: set[tuple[int, int]], mode: int, owner: tuple[int, int] | None) -> None:
    from app.services.sftp import SftpError, UploadTarget, _keep_group
    sftp, t = _FakeSftp(1000, 1000, may), UploadTarget("/f", "/.f", True, mode, uid=0, gid=33)
    if owner is None:
        with pytest.raises(SftpError):
            await _keep_group(sftp, t)
    else:
        await _keep_group(sftp, t)
        assert sftp.owner == owner


def test_virtual_displays_need_a_cookie() -> None:
    from app.services import rdp_freerdp as r
    path = r._xauthority()
    data = Path(path).read_bytes()
    assert os.stat(path).st_mode & 0o077 == 0 and b"MIT-MAGIC-COOKIE-1" in data and r._xauthority() == path
    assert r._x_env(":100")["XAUTHORITY"] == path and os.environ["XAUTHORITY"] == path
    src = Path(r.__file__).read_text(encoding="utf-8")
    assert '"-auth", await asyncio.to_thread(_xauthority)' in src and "dict(os.environ, DISPLAY" not in src.split("def _x_env", 1)[1].split("\n\n\n", 1)[1]


def test_installers_make_the_config_private_before_the_key_goes_in() -> None:
    sh = (ROOT / "agent/jt-ipam-cert-agent-installer.sh").read_text(encoding="utf-8")
    assert sh.index('( umask 077; : > "$CONF" )') < sh.index('cat > "$CONF" <<EOF')
    ps = (ROOT / "agent/jt-ipam-cert-agent-installer.ps1").read_text(encoding="utf-8")
    body = ps.split('Write-Step "Creating directories"', 1)[1]
    assert body.index("Protect-DataDir") < body.index("Test-Path -LiteralPath $CONFIG_PATH")       # 先收好資料夾，才讀既有的設定
    assert body.index("Protect-Config") < body.index("-Value $config ")


# ── 資源用量與部署 ──


def _agent(name: str):  # type: ignore[no-untyped-def]
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"final_{name}", ROOT / "agent" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def test_a_slow_validation_pattern_is_stopped() -> None:
    from app.services.custom_field import CustomFieldError, _matches
    assert await _matches("f", r"^[A-Z]{2}-\d+$", "TW-12") is True
    assert await _matches("f", r"^(\d{1,3}\.){3}\d{1,3}$", "10.1.2.3") is True            # 群組重複：走子行程，結果一樣
    assert await _matches("f", r"^(\d{1,3}\.){3}\d{1,3}$", "10.1.2") is False
    t0 = asyncio.get_running_loop().time()
    # 故意寫的慢規則。拆開來放：寫成一整串的話，靜態分析會把它當成產品真的會用的規則而發出警示
    for parts, value in ((("^(", r"\w|\w\w", ")+", "$"), "a" * 60 + "!"),
                         (("^(", "a+", ")+", "$"), "a" * 20_000),
                         (("(?x)", "^( a+ )", " +", "$"), "a" * 60 + "!"),            # 空白隔開括號與次數，也要走限時的那條路
                         (("a?",) * 40 + ("a",) * 40, "a" * 40)):
        with pytest.raises(CustomFieldError, match="too long"):
            await _matches("f", "".join(parts), value)
    assert asyncio.get_running_loop().time() - t0 < 20


def test_a_long_column_name_in_a_workbook_is_not_computed() -> None:
    from app.services.xlsx_read import _CELL_REF
    assert _CELL_REF.match("XFD1048576") and not _CELL_REF.match("A" * 4000 + "1")


def _tgz(files: dict[str, bytes]) -> bytes:
    import io
    import tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_geoip_archives_are_bounded(tmp_path: Path, monkeypatch) -> None:
    from app.services import geoip
    dest = tmp_path / "x.mmdb.tmp"
    assert geoip._extract_mmdb(_tgz({"d/README.txt": b"hi", "d/GeoLite2-City.mmdb": b"DB" * 5000}), dest) == 10_000 and dest.read_bytes() == b"DB" * 5000
    assert geoip._extract_mmdb(_tgz({"d/README.txt": b"hi"}), dest) is None
    monkeypatch.setattr(geoip, "_MAX_MMDB", 1_000_000)
    dest.unlink()
    for files in ({"d/x.mmdb": bytes(3_000_000)}, {"d/pad.bin": bytes(3_000_000), "d/x.mmdb": b"1"}):
        with pytest.raises(OSError, match="too large"):
            geoip._extract_mmdb(_tgz(files), dest)
        assert not dest.exists()
    sparse = (b"d/x.mmdb".ljust(100, b"\0") + b"0000644\0" + b"0000000\0" * 2 + b"%011o\0" % 512 + b"0" * 11 + b"\0" + b" " * 8 + b"S"
              + bytes(100) + b"ustar  \0").ljust(386, b"\0") + b"%011o\0" % (900_000 - 512) + b"%011o\0" % 512
    sparse = sparse.ljust(483, b"\0") + b"%011o\0" % 900_000
    sparse = sparse.ljust(512, b"\0")
    sparse = sparse[:148] + b"%06o\0 " % sum(sparse) + sparse[156:]
    import gzip
    with pytest.raises(OSError, match="too large"):
        geoip._extract_mmdb(gzip.compress(sparse + b"x" * 512 + bytes(1024)), dest)
    assert not dest.exists()
    with pytest.raises(OSError, match="too many"):
        geoip._extract_mmdb(_tgz({f"d/{i}": b"" for i in range(60)}), dest)


@pytest.mark.parametrize("name", ["jt_ipam_agent", "jt_ipam_rustdesk_agent", "jt_ipam_relay"])
def test_agents_do_not_follow_a_redirect_to_another_server(name: str) -> None:
    import threading
    import urllib.request
    from http.server import BaseHTTPRequestHandler, HTTPServer
    seen: list[str | None] = []
    places: list[str] = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/ok":
                seen.append(self.headers.get("X-Agent-Key"))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
                return
            self.send_response(302)
            self.send_header("Location", places[int(self.path[1:])])
            self.end_headers()

        def log_message(self, *_a: object) -> None: ...
    a, b = HTTPServer(("127.0.0.1", 0), H), HTTPServer(("127.0.0.1", 0), H)
    for s in (a, b):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        mod, pa, pb = _agent(name), a.server_port, b.server_port

        def get(path: str) -> bytes:
            req = urllib.request.Request(f"http://127.0.0.1:{pa}{path}", headers={"X-Agent-Key": "k"})  # noqa: S310
            with mod._urlopen(req, 5) as r:
                return r.read()
        places += [f"http://127.0.0.1:{pa}/ok", f"http://127.0.0.1:{pb}/ok", f"http://localhost:{pa}/ok"]
        assert get("/0") == b"ok" and seen == ["k"]
        for to in ("/1", "/2"):
            with pytest.raises(mod.urllib.error.HTTPError, match="refused"):
                get(to)
        assert seen == ["k"]
        req = urllib.request.Request("https://ipam.example/x")  # noqa: S310
        h = mod._SafeRedirect()
        with pytest.raises(mod.urllib.error.HTTPError):
            h.redirect_request(req, None, 302, "", {}, "http://ipam.example/x")
        req = urllib.request.Request("http://ipam.example/x")  # noqa: S310
        assert h.redirect_request(req, None, 302, "", {}, "https://ipam.example/x") is not None
    finally:
        for s in (a, b):
            s.shutdown()
            s.server_close()


def test_an_snmp_walk_stops_at_a_size_limit(monkeypatch) -> None:
    import sys
    mod = _agent("jt_ipam_agent")
    monkeypatch.setattr(mod, "SNMP_MAX_BYTES", 200_000)
    code = "import sys\nwhile True: sys.stdout.write('.1.3.6.1.2.1.1.5.0 = STRING: ' + 'x'*50000 + '\\n')"
    rows, state, why = mod._SnmpSession._exec([sys.executable, "-c", code], dict(os.environ), 20, 150_000)
    assert state == "partial" and why == "output limit reached" and 1 <= len(rows) <= 6


async def test_a_large_body_is_refused_before_it_is_parsed(client) -> None:
    r = await client.post("/api/v1/auth/login", content=b"x" * (1024 * 1024 + 1), headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["detail"]["code"] == "request_too_large"
    assert "content-security-policy" in {k.lower() for k in r.headers}

    async def chunks():  # type: ignore[no-untyped-def]
        for _ in range(20):                                # 沒有 Content-Length 的也一樣
            yield b"y" * 100_000
    r = await client.post("/api/v1/auth/login", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413, r.text
    assert (await client.post("/api/v1/auth/login", json={"username": "nobody", "password": "x" * 12})).status_code == 401


def test_the_installer_keeps_secrets_and_service_code_apart() -> None:
    sh = (ROOT / "scripts/jt-ipam.sh").read_text(encoding="utf-8")
    assert sh.index('( umask 077; : > "$ENV_FILE" )') < sh.index('cat > "$ENV_FILE" <<EOF')
    # 服務帳號擁有的執行環境，不可以用 root 直接執行
    for line in sh.splitlines():
        if re.search(r'"\$(bd|BACKEND_DIR)/\.venv/bin/python" -c', line):
            assert "sudo -u" in line, line


def test_docker_keeps_uploaded_files_in_a_volume() -> None:
    import yaml
    d = yaml.safe_load((ROOT / "deploy/docker/docker-compose.yml").read_text(encoding="utf-8"))
    assert "appdata" in d["volumes"]
    for svc in ("backend", "sync"):
        assert "appdata:/var/lib/jt-ipam" in d["services"][svc]["volumes"]
    for f in ("update.sh", "offline-import.sh"):
        sh = (ROOT / "deploy/docker" / f).read_text(encoding="utf-8")
        assert sh.index("save_app_files") < sh.index("dc up -d") < sh.index("restore_app_files")


def test_windows_agent_creates_private_files_in_one_step() -> None:
    """私鑰檔不可以先建空檔、設權限、再開一次來寫：中間可以被換掉。"""
    ps = (ROOT / "agent/jt_ipam_cert_agent.ps1").read_text(encoding="utf-8")
    body = ps.split("function Write-JtFile {", 1)[1].split("\nfunction ", 1)[0]
    assert "New-PrivateFileStream" in body and "WriteAllBytes" not in body and "CreateNew" in body
    assert "CreateNew" in ps.split("function New-PrivateFileStream {", 1)[1].split("\n}", 1)[0]


def test_installers_do_not_send_the_key_or_take_code_over_a_redirect() -> None:
    for f in ("jt-ipam-cert-agent-installer.sh", "jt-ipam-rustdesk-agent-installer.sh", "jt-ipam-agent-installer.sh"):
        sh = (ROOT / "agent" / f).read_text(encoding="utf-8")
        for line in sh.splitlines():
            if re.search(r"(curl|CURL_OPTS=\() ?-fsSL", line) and "echo" not in line and not re.match(r"\s*#|\s*Remove:", line):
                assert "--proto-redir =https" in line, f"{f}: {line.strip()}"
            if "X-Agent-Key" in line and "curl" in line:
                assert "--no-location" in line, f"{f}: {line.strip()}"


async def test_the_system_check_counts_an_unreadable_backup_passphrase(db_session, monkeypatch) -> None:
    from app.services import self_check, system_config

    async def timer(*_a: object, **_k: object) -> dict[str, str]:
        return {"LoadState": "loaded"}

    async def cfg(_s: object) -> dict[str, object]:
        return {"enabled": False, "unreadable": True, "set_at": None}
    monkeypatch.setattr(self_check, "_systemctl_show", timer)
    monkeypatch.setattr(system_config, "get_backup_encryption", cfg)
    c = await self_check._backup_encryption_check(db_session)
    assert c is not None and c.status == "bad"
    rep = self_check.Report([c])
    assert rep.bad == 1 and "[FAIL]" in rep.as_text()


def test_install_commands_follow_only_https_redirects() -> None:
    ts = (ROOT / "frontend/src/composables/useAgentTrust.ts").read_text(encoding="utf-8")
    assert ts.count("-fsSL") == ts.count("${HTTPS_ONLY}") == 3
    vue = (ROOT / "frontend/src/views/Certificates.vue").read_text(encoding="utf-8")
    sh = (ROOT / "agent/jt-ipam-rustdesk-agent-installer.sh").read_text(encoding="utf-8")
    assert sh.count("curl -fsSL") == sh.count("curl -fsSL --proto-redir =https") == 3
    assert vue.count("iwr -UseBasicParsing") == vue.count("iwr -UseBasicParsing -MaximumRedirection 0 -ErrorAction Stop") == 2
    ps = (ROOT / "agent/jt-ipam-cert-agent-installer.ps1").read_text(encoding="utf-8")
    assert all("@noRedirect" in ln for ln in ps.splitlines() if "Invoke-WebRequest" in ln)


async def test_free_addresses_skip_what_is_used_in_the_same_vrf_only(db_session) -> None:
    """配發問的是有沒有人在用：同一個 VRF 裡登記在誰名下都算，別的 VRF 的同一個位址不算。"""
    from app.services.subnet import seen_in_use
    vrf = await _add(db_session, VRF(name=_n("vrf")))
    sec = await _add(db_session, Section(name=_n("s")))
    c1, c2 = await _add(db_session, Customer(name=_n("c1")), Customer(name=_n("c2")))
    wide = await _add(db_session, Subnet(cidr="10.96.0.0/16", section_id=sec.id, customer_id=c1.id))
    narrow = await _add(db_session, Subnet(cidr="10.96.1.0/24", section_id=sec.id, customer_id=c2.id))
    await _add(db_session, ARPEntry(ip="10.96.1.1", mac="00:00:5e:00:53:0a", source="librenms", last_seen_at=NOW))
    await db_session.commit()
    assert await seen_in_use(db_session, narrow) == ["10.96.1.1"]
    # 登記在上層名下的目擊，配發下層時一樣算有人在用；反過來也是
    await _add(db_session, ARPEntry(ip="10.96.1.2", mac="00:00:5e:00:53:0b", source="firewall", subnet_id=wide.id, last_seen_at=NOW))
    await _add(db_session, ARPEntry(ip="10.96.1.3", mac="00:00:5e:00:53:0c", source="firewall", subnet_id=narrow.id, last_seen_at=NOW))
    await db_session.commit()
    assert await seen_in_use(db_session, narrow) == ["10.96.1.1", "10.96.1.2", "10.96.1.3"]
    assert "10.96.1.3" in await seen_in_use(db_session, wide)
    wide.vrf_id = vrf.id
    await db_session.commit()
    assert await seen_in_use(db_session, narrow) == ["10.96.1.3"]


async def test_the_kind_in_an_investigation_follows_the_reader(db_session, client, auth_headers) -> None:
    """調查頁「這是什麼設備」的依據也會帶出型號與作業系統：別的單位的大網段裡那台的資料不給。"""
    from app.models.librenms import LibreNMSDevice, LibreNMSInstance
    sec = await _add(db_session, Section(name=_n("s")))
    c1, c2 = await _add(db_session, Customer(name=_n("c1")), Customer(name=_n("c2")))
    await _add(db_session, Subnet(cidr="10.97.0.0/16", section_id=sec.id, customer_id=c1.id))
    narrow = await _add(db_session, Subnet(cidr="10.97.1.0/24", section_id=sec.id, customer_id=c2.id))
    ipa = await _add(db_session, IPAddress(subnet_id=narrow.id, ip="10.97.1.5"))
    inst = await _add(db_session, LibreNMSInstance(name=_n("l"), api_url="https://lnms.example.test", api_token_enc=b"x", api_token_nonce=b"x"))
    await _add(db_session, LibreNMSDevice(instance_id=inst.id, legacy_device_id=97, hostname="fw", primary_ip="10.97.1.5",
                                          type="firewall", os="fortigate", hardware="FGT_EXAMPLE", last_seen_at=NOW))
    u = await _user(db_session, ("subnet", narrow.id))
    await db_session.commit()
    url = "/api/v1/investigate?ip=10.97.1.5"
    full, part = (await client.get(url, headers=auth_headers)), (await client.get(url, headers=auth(u)))
    assert full.status_code == part.status_code == 200, full.text
    assert "librenms" in full.text and "fortigate" in full.text
    assert str(ipa.id) in part.text and "fortigate" not in part.text and "librenms:" not in part.text


async def test_a_virtual_machine_is_matched_by_address_only_when_it_is_clear_whose_it_is(db_session, client, auth_headers) -> None:
    """IP 與裝置的詳細資料：重疊網段裡另一邊的虛擬機不給只看得到這一邊的帳號（MAC 對到的不受影響）。"""
    w = await _twins(db_session, "10.98.0.0/24", "10.98.0.5")
    a, ia = w.a, w.ia
    dev = await _add(db_session, Device(name=_n("d"), primary_ip_id=ia.id))
    ia.device_id = dev.id
    cl = await _add(db_session, VirtCluster(name=_n("cl"), type="proxmox"))
    vm = await _add(db_session, VirtualMachine(name="other-vm", cluster_id=cl.id, legacy_vmid=98))
    nic = await _add(db_session, VMInterface(vm_id=vm.id, name="net0", primary_ip="10.98.0.5"))
    u = await _user(db_session, ("subnet", a.id), ("device", dev.id))
    await db_session.commit()
    for url in (f"/api/v1/addresses/{ia.id}", f"/api/v1/devices/{dev.id}"):
        full, part = (await client.get(url, headers=auth_headers)), (await client.get(url, headers=auth(u)))
        assert full.status_code == part.status_code == 200, part.text
        assert full.json()["virt_vm"]["vm"] == "other-vm" and part.json()["virt_vm"] is None, url
    ia.mac, nic.mac = "00:00:5e:00:53:98", "00:00:5e:00:53:98"
    await db_session.commit()
    assert (await client.get(f"/api/v1/addresses/{ia.id}", headers=auth(u))).json()["virt_vm"]["vm"] == "other-vm"


async def test_the_stored_kind_does_not_come_from_another_network(db_session) -> None:
    """定期偵測寫進記錄的類型：兩邊登記同一段網路時，不採用只靠 IP 對到的 LibreNMS 設備。"""
    from app.models.librenms import LibreNMSDevice, LibreNMSInstance
    from app.services.device_identity import apply_summary
    w = await _twins(db_session, "10.99.0.0/24", "10.99.0.5")
    b, ia = w.b, w.ia
    inst = await _add(db_session, LibreNMSInstance(name=_n("l"), api_url="https://lnms.example.test", api_token_enc=b"x", api_token_nonce=b"x"))
    await _add(db_session, LibreNMSDevice(instance_id=inst.id, legacy_device_id=99, hostname="fw", primary_ip="10.99.0.5",
                                          type="firewall", os="fortigate", last_seen_at=NOW))
    await db_session.commit()
    await apply_summary(db_session, ia, {"device_type": "server"}, source="scheduled")
    assert ia.device_kind == "server"
    b.archived_at = NOW
    await db_session.commit()
    await apply_summary(db_session, ia, {"device_type": "server"}, source="scheduled")
    assert ia.device_kind == "firewall"


async def test_the_customer_of_an_address_may_come_from_the_section(db_session) -> None:
    from app.services.unmanaged import owner_of
    c1, c2 = await _add(db_session, Customer(name=_n("c1")), Customer(name=_n("c2")))
    sec = await _add(db_session, Section(name=_n("s"), customer_id=c1.id))
    sub = await _add(db_session, Subnet(cidr="10.95.0.0/24", section_id=sec.id))
    assert await owner_of(db_session, sub.id) == c1.id and await owner_of(db_session, sub.id, c2.id) == c2.id
