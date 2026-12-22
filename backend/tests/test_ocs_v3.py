"""OCS Inventory 3.x：讀後端 API、整理成 2.x 的形狀、套到既有 IP（客戶 2026-12-22：3.1.0 只剩 404）。

假的 OCS 照官方 3.1.0 映像檔實測的行為做：登入換 Token、LimitOffset 分頁、範本 → 區段 → 欄位只有編號。
欄位的值取自真實代理（Linux 3.1.0、Linux 2.10）與 Windows 代理的原始碼，位址與名稱都換掉了。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from app.models.ip_hostname import IPHostnameObservation
from app.models.ocs import OcsServer
from app.services import ocs as svc
from app.services import ocs_v3
from sqlalchemy import select

from tests.test_ocs_integration import _mk_ip, _srv

pytestmark = pytest.mark.anyio

NOW = datetime.now(UTC).replace(microsecond=0)


def _ts(ago: timedelta) -> str:
    return (NOW - ago).strftime("%Y-%m-%dT%H:%M:%S+0000")


#: 範本名稱 → 區段名稱 → 欄位名稱
TEMPLATES: dict[str, dict[str, list[str]]] = {
    "Legacy": {
        "NETWORKS": ["DESCRIPTION", "TYPE", "MAC ADDRESS", "IP ADDRESS"],
        "BIOS": ["MANUFACTURER", "MODEL", "SERIAL NUMBER", "TYPE"],
        "HARDWARE": ["NAME", "MEMORY", "SERVICE PACK"], "MEMORIES": ["CAPACITY", "CAPTION", "TYPE", "SPEED"],
        "STORAGES": ["NAME", "MODEL", "TYPE", "DISK SIZE (MB)"], "ACCOUNTINFO": ["KEY NAME", "KEY VALUE"],
        "SOFTWARES": ["NAME"],
    },
    "Linux (Debian based)": {
        "NETWORKS": ["DESCRIPTION", "TYPE", "MAC ADDRESS", "IP ADDRESS"],
        "BIOS": ["MANUFACTURER", "MODEL", "SERIAL NUMBER", "MOTHERBOARD_MANUFACTURER"],
        "CPUS": ["TYPE", "CORES NUMBER", "LOGICAL CPUS", "FREQUENCY"],
        "MEMORIES": ["CAPACITY", "CAPTION", "TYPE", "SPEED"],
        "STORAGES": ["NAME", "MODEL", "TYPE", "DISK SIZE"], "VIDEOS": ["NAME", "CHIPSET", "MEMORY"],
    },
    "Windows": {"NETWORKS": ["DESCRIPTION", "TYPE", "MAC ADDRESS", "IP ADDRESS"],
                "STORAGES": ["NAME", "MODEL", "DISK SIZE"], "MEMORIES": ["CAPACITY"]},
    "SNMP Generic": {"SYSTEM": ["NAME"], "INTERFACES": ["MAC ADDRESS"], "IP": ["IP ADDRESS"]},
}


class FakeOcs3:
    """只做 jt-ipam 用得到的端點；`before` 可以在某個請求前改資料，模擬讀取途中有電腦回報。"""

    def __init__(self) -> None:
        self.password = "right"
        self.tokens: set[str] = set()
        self.calls: list[tuple[str, str]] = []
        self.auth_headers: list[str | None] = []
        self.forbidden: str | None = None
        self.before: Any = None
        self.assets: list[dict[str, Any]] = []
        self.rows: list[dict[str, Any]] = []
        self._next = 100
        # 每一套的編號都不同：從一個怪數字開始，寫死編號的程式會對不上
        self.templates = []
        for name, secs in TEMPLATES.items():
            self.templates.append({"id": self._id(), "name": name, "sections": [
                {"id": self._id(), "name": s, "fields": [{"id": self._id(), "name": f} for f in fields]}
                for s, fields in secs.items()]})

    def _id(self) -> int:
        self._next += 7
        return self._next

    def add(self, name: str, template: str, sections: dict[str, list[dict[str, Any]]], *,
            ago: timedelta = timedelta(hours=2), **base: Any) -> int:
        tpl = next(t for t in self.templates if t["name"] == template)
        aid = max((a["id"] for a in self.assets), default=0) + 1
        self.assets.append({"id": aid, "name": name, "description": None, "serial": None, "osname": "Ubuntu",
                            "osversion": "24.04", "agent": "3.1.0", "template": tpl["id"],
                            "last_update": _ts(ago), **base})
        self.write_sections(aid, sections)
        return aid

    def write_sections(self, aid: int, sections: dict[str, list[dict[str, Any]]]) -> None:
        asset = next(a for a in self.assets if a["id"] == aid)
        tpl = next(t for t in self.templates if t["id"] == asset["template"])
        for sname, rows in sections.items():
            sec = next(s for s in tpl["sections"] if s["name"] == sname)
            fid = {f["name"]: f["id"] for f in sec["fields"]}
            for row in rows:
                rid = max((r["id"] for r in self.rows), default=0) + 1
                self.rows.append({"id": rid, "base": aid, "template_section": sec["id"], "fields": [
                    {"id": self._id(), "inventory_section": rid, "template_field": fid[k], "value": v}
                    for k, v in row.items()]})

    async def request(self, method: str, url: str, *, client: Any = None, headers: Any = None,
                      json: Any = None, **kw: Any) -> httpx.Response:
        u = urlsplit(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        self.calls.append((method, u.path))
        self.auth_headers.append((headers or {}).get("Authorization"))
        if self.before:
            self.before(self, u.path, q)

        def reply(code: int, body: Any) -> httpx.Response:
            return httpx.Response(code, json=body, request=httpx.Request(method, url),
                                  headers={"Date": NOW.strftime("%a, %d %b %Y %H:%M:%S GMT")})

        if u.path == "/api-auth/token":
            if json.get("password") != self.password:
                return reply(400, {"non_field_errors": ["Unable to log in with provided credentials."]})
            token = uuid.uuid4().hex
            self.tokens.add(token)
            return reply(200, {"token": token})
        token = ((headers or {}).get("Authorization") or "").removeprefix("Token ")
        if token not in self.tokens:
            return reply(401, {"detail": "Invalid token."})
        if u.path == "/api-auth/token/logout":
            self.tokens.discard(token)
            return reply(204, None)
        assert method == "GET", "除了登入 / 登出之外只能讀"
        if u.path == self.forbidden:
            return reply(403, {"detail": "You do not have permission to perform this action."})
        if u.path == "/templates/":
            return reply(200, self.templates)
        if u.path == "/asset/bases/":
            rows = [a for a in self.assets if "template" not in q or a["template"] == int(q["template"])]
        elif u.path == "/asset/sections/":
            rows = [r for r in self.rows
                    if "template_section" not in q or r["template_section"] == int(q["template_section"])]
        else:
            return reply(404, None)
        order = q.get("ordering", "id")
        rows = sorted(rows, key=lambda r: r[order.lstrip("-")], reverse=order.startswith("-"))
        off, lim = int(q.get("offset", 0)), int(q["limit"])
        return reply(200, {"count": len(rows), "next": "http://10.0.0.1/internal", "previous": None,
                           "results": rows[off:off + lim]})


class _Client:
    async def __aenter__(self): return self
    async def __aexit__(self, *e): return False


@pytest.fixture
def fake(monkeypatch) -> FakeOcs3:
    f = FakeOcs3()
    monkeypatch.setattr(ocs_v3, "safe_request", f.request)
    monkeypatch.setattr(ocs_v3, "safe_client", lambda *a, **k: _Client())
    monkeypatch.setattr(svc, "safe_client", lambda *a, **k: _Client())
    monkeypatch.setattr(ocs_v3, "_auth", lambda s: (s.api_username, s.api_password_enc or "right"))
    return f


async def _server(session, **kw: Any) -> OcsServer:
    s = OcsServer(name=f"ocs-{uuid.uuid4().hex[:6]}", source_type="rest",
                  **{"base_url": "http://192.0.2.10:8081", "api_family": "v3", "api_username": "jtipam", "enabled": True, **kw})
    session.add(s)
    await session.flush()
    return s


def _net(mac: str, ip: Any, name: str = "ens18", kind: str = "ethernet") -> dict[str, Any]:
    return {"DESCRIPTION": name, "TYPE": kind, "MAC ADDRESS": mac, "IP ADDRESS": ip}


LINUX = {
    "BIOS": [{"MANUFACTURER": "Dell Inc.", "MODEL": "PowerEdge R650", "SERIAL NUMBER": "7ABCDE1",
              "MOTHERBOARD_MANUFACTURER": "Dell Inc."}],
    "CPUS": [{"TYPE": "Xeon Gold", "CORES NUMBER": "16", "LOGICAL CPUS": 32, "FREQUENCY": "2000 MHz"}],
    "MEMORIES": [{"CAPACITY": "16 GB", "CAPTION": "DIMM 0", "TYPE": "DDR4", "SPEED": "3200 MT/s"},
                 {"CAPACITY": "16 GB", "CAPTION": "DIMM 1", "TYPE": "DDR4", "SPEED": "3200 MT/s"}],
    "STORAGES": [{"NAME": "sda", "MODEL": "PERC H755", "TYPE": "disk", "DISK SIZE": "400G"}],
    "VIDEOS": [{"NAME": "Device 1234", "CHIPSET": "VGA", "MEMORY": "16 MB"}],
}


# ─────────────────── 轉換 ───────────────────

def test_native_linux_asset_becomes_the_2x_shape() -> None:
    c = ocs_v3.to_computer(
        {"name": "web1", "description": "Ubuntu 24.04.4 LTS", "serial": "7ABCDE1", "osname": "Ubuntu",
         "osversion": "24.04", "agent": "3.1.0", "last_update": "2026-12-22T08:00:04+0000", "accountinfo": {"Tag": "IT"}},
        {"NETWORKS": [_net("aa:bb:cc:00:00:01", "198.51.100.1"), _net("aa:bb:cc:00:00:01", "fe80::1"),
                      _net("00:00:00:00:00:00", "127.0.0.1", "lo", "loopback")],
         "MEMORIES": LINUX["MEMORIES"], "CPUS": LINUX["CPUS"], "STORAGES": LINUX["STORAGES"], "VIDEOS": LINUX["VIDEOS"]})
    hw = c["hardware"]
    assert svc.parse_os(hw)[0] == "Ubuntu 24.04.4 LTS"
    assert svc.lastdate_of(hw, "Asia/Taipei") == datetime(2026, 12, 22, 8, 0, 4, tzinfo=UTC)   # 時區只給 2.x 用
    assert hw["MEMORY"] == 32768
    assert svc.ocs_agent_of(hw) == "3.1.0" and svc.ocs_tag_of(c) == "IT"
    assert [n["IPADDRESS"] for n in svc.usable_nics(c["networks"])] == ["198.51.100.1", "fe80::1"]
    s = svc.hardware_summary(c)
    assert s["memory"]["total_mb"] == 32768
    assert c["storages"][0]["DISKSIZE"] == 429497                                                # 400 GiB，十進位 MB
    assert c["cpus"][0]["SPEED"] == 2000 and c["memories"][0]["SPEED"] == 3200


@pytest.mark.parametrize(("size", "mb"), [("400G", 429497), ("931,5G", 976), (953869, 1000204), ("", None), (None, None),
                                          ("1.8T", 1979121)])
def test_native_disk_sizes_are_binary_units(size: Any, mb: int | None) -> None:
    assert ocs_v3._disk_mb({"DISK SIZE": size}) == mb


def test_legacy_disk_sizes_stay_decimal_megabytes() -> None:
    assert ocs_v3._disk_mb({"DISK SIZE (MB)": "429496.7296"}) == 429496
    assert ocs_v3._disk_mb({"DISK SIZE (MB)": "0000"}) is None


def test_windows_arrays_and_dashed_macs() -> None:
    c = ocs_v3.to_computer(
        {"name": "PC-1", "osname": "Microsoft Windows 11 Pro", "osversion": "10.0.26100", "description": "",
         "last_update": "2026-12-22T08:00:04+0000"},
        {"NETWORKS": [_net("AA-BB-CC-00-00-02", ["198.51.100.2", "fe80::2"], "Intel(R) Ethernet", "Ethernet")]})
    assert [(n["MACADDR"], n["IPADDRESS"]) for n in svc.usable_nics(c["networks"])] == [
        ("AA-BB-CC-00-00-02", "198.51.100.2"), ("AA-BB-CC-00-00-02", "fe80::2")]
    assert svc.parse_os(c["hardware"])[0] == "Microsoft Windows 11 Pro 10.0.26100"


@pytest.mark.parametrize(("base", "sections", "os_name"), [
    # 2.x 代理：說明是核心日期、完整名稱在 SERVICE PACK
    ({"osname": "Ubuntu 24.04", "osversion": "24.04", "description": "x86_64/00-03-00 05:42:54"},
     {"HARDWARE": [{"SERVICE PACK": "Ubuntu 24.04.5 LTS"}]}, "Ubuntu 24.04.5 LTS"),
    # 說明被人改成別的東西：不可以拿來當 OS
    ({"osname": "Ubuntu", "osversion": "24.04", "description": "放在 3 樓的測試機"}, {}, "Ubuntu 24.04"),
    ({"osname": "Ubuntu 24.04", "osversion": "24.04", "description": None}, {}, "Ubuntu 24.04"),
])
def test_os_name_comes_from_the_right_field(base: dict, sections: dict, os_name: str) -> None:
    assert svc.parse_os(ocs_v3.to_computer(base, sections)["hardware"])[0] == os_name


def test_virtual_interfaces_are_recognised_by_name() -> None:
    names = ["docker0", "br-53eeffd3ee5c", "veth56365b9", "virbr0", "tap100i0", "fwbr100i0", "wg0", "lo",
             "ens18", "vmbr0", "bond0", "eth0", "br0", "Local Area Connection"]
    rows = ocs_v3._networks([_net("aa:bb:cc:00:00:01", "198.51.100.1", n) for n in names])
    assert [r["DESCRIPTION"] for r in rows if not r["VIRTUALDEV"]] == [
        "ens18", "vmbr0", "bond0", "eth0", "br0", "Local Area Connection"]


def test_generated_serials_are_not_real_ones() -> None:
    assert ocs_v3.to_computer({"serial": "OCS-GEN-AB12"}, {})["bios"] == []
    assert svc.bios_asset(ocs_v3.to_computer({"serial": "7ABCDE1"}, {})["bios"])["serial"] == "7ABCDE1"


@pytest.mark.parametrize(("web", "url"), [
    ("http://ocs.example", "http://ocs.example/ocsreports/inventory/asset/7"),
    ("http://ocs.example/ocsreports", "http://ocs.example/ocsreports/inventory/asset/7"),
    ("http://ocs.example/ocsreports/inventory/asset?x=1", "http://ocs.example/ocsreports/inventory/asset/7"),
    (None, None),
])
def test_link_to_the_ocs3_web_page(web: str | None, url: str | None) -> None:
    assert ocs_v3.asset_url(web, 7) == url


# ─────────────────── 同步 ───────────────────

async def test_sync_writes_the_matched_ip(fake, db_session) -> None:
    server = await _server(db_session)
    ip = await _mk_ip(db_session, "198.51.100.41", "aa:bb:cc:00:00:41")
    aid = fake.add("web1", "Linux (Debian based)",
                   {"NETWORKS": [_net("aa:bb:cc:00:00:41", "198.51.100.41")], **LINUX},
                   description="Ubuntu 24.04.4 LTS")
    fake.add("other", "Linux (Debian based)", {"NETWORKS": [_net("aa:bb:cc:00:0f:0f", "198.51.100.9")]})
    cost = await svc.sync_instance(db_session, server)
    assert (ip.ocs_id, ip.ocs_server_id, ip.os_ocs, ip.ocs_agent) == (aid, server.id, "Ubuntu 24.04.4 LTS", "3.1.0")
    assert ip.last_seen_ocs == NOW - timedelta(hours=2)
    assert ip.ocs_hw["system"]["serial"] == "7ABCDE1"
    assert (cost["mode"], cost["computers"], cost["matched_ips"]) == ("full", 2, 1)
    assert server.detected_version == "3.x" and server.last_error is None and server.last_incremental_epoch is None
    # Token 用完要登出；帳密只給登入端點
    assert fake.tokens == set() and fake.calls[-1] == ("POST", "/api-auth/token/logout")
    assert all(h is None or h.startswith("Token ") for h in fake.auth_headers)
    # 不需要的大區段（軟體）不抓
    assert not any(p.startswith("/asset/software") for _m, p in fake.calls)


async def test_rows_that_move_while_paging_are_not_lost(fake, db_session, monkeypatch) -> None:
    """讀第二頁之前，第一頁的電腦重新回報：舊列刪掉、後面的往前移。後面的電腦不可以漏掉。"""
    monkeypatch.setattr(ocs_v3, "_PAGE_SECTIONS", 4)
    server = await _server(db_session)
    ips = [await _mk_ip(db_session, f"198.51.100.{i}", f"aa:bb:cc:00:01:{i:02x}") for i in range(1, 13)]
    for i in range(1, 13):
        fake.add(f"pc{i}", "Linux (Debian based)", {"NETWORKS": [_net(f"aa:bb:cc:00:01:{i:02x}", f"198.51.100.{i}")]})
    done: list[int] = []

    def rewrite(f: FakeOcs3, path: str, q: dict[str, str]) -> None:
        if path == "/asset/sections/" and int(q["offset"]) and not done:
            done.append(1)
            f.assets[0]["last_update"] = _ts(timedelta(0))
            f.assets[1]["last_update"] = _ts(timedelta(0))
            f.rows = [r for r in f.rows if r["base"] not in (1, 2)]
            f.write_sections(1, {"NETWORKS": [_net("aa:bb:cc:00:01:01", "198.51.100.1")]})
            f.write_sections(2, {"NETWORKS": [_net("aa:bb:cc:00:01:02", "198.51.100.2")]})

    fake.before = rewrite
    cost = await svc.sync_instance(db_session, server)
    assert done and [ip.ocs_id for ip in ips[2:]] == list(range(3, 13))
    # 讀到一半的兩台這一輪不碰，下一輪補上
    assert cost["deferred"] == 2 and ips[0].ocs_id is None


async def test_a_page_that_never_settles_is_an_error_not_a_partial_result(fake, db_session, monkeypatch) -> None:
    monkeypatch.setattr(ocs_v3, "_PAGE_SECTIONS", 4)
    server = await _server(db_session)
    for i in range(1, 13):
        fake.add(f"pc{i}", "Linux (Debian based)", {"NETWORKS": [_net(f"aa:bb:cc:00:01:{i:02x}", f"198.51.100.{i}")]})

    def churn(f: FakeOcs3, path: str, q: dict[str, str]) -> None:
        if path == "/asset/sections/":
            top = max(r["id"] for r in f.rows)
            for n, r in enumerate(f.rows):
                r["id"] = top + n + 1

    fake.before = churn
    with pytest.raises(svc.OcsError) as e:
        await svc.sync_instance(db_session, server)
    assert e.value.code == "ocs_v3_unstable"


async def test_a_computer_reporting_right_now_keeps_its_data(fake, db_session) -> None:
    """代理回報時先改資產、再重建區段：這個空檔讀到的是一台沒有網卡的電腦，不可以當成它不見了。"""
    server = await _server(db_session)
    ip = await _mk_ip(db_session, "198.51.100.41", "aa:bb:cc:00:00:41")
    await _mk_ip(db_session, "198.51.100.42", "aa:bb:cc:00:00:42")
    a = fake.add("web1", "Linux (Debian based)", {"NETWORKS": [_net("aa:bb:cc:00:00:41", "198.51.100.41")]})
    fake.add("web2", "Linux (Debian based)", {"NETWORKS": [_net("aa:bb:cc:00:00:42", "198.51.100.42")]})
    await svc.sync_instance(db_session, server)
    await db_session.flush()
    fake.rows = [r for r in fake.rows if r["base"] != a]
    fake.assets[0]["last_update"] = _ts(timedelta(seconds=3))
    cost = await svc.sync_instance(db_session, server)
    await db_session.flush()
    assert ip.ocs_id == a and ip.os_ocs == "Ubuntu 24.04"
    assert cost["deferred"] == 1 and "cleared_ips" not in cost
    names = (await db_session.execute(select(IPHostnameObservation.hostname).where(
        IPHostnameObservation.ip_id == ip.id))).scalars().all()
    assert names == ["web1"]
    # 真的從 OCS 刪掉就要清
    fake.assets = [x for x in fake.assets if x["id"] != a]
    assert (await svc.sync_instance(db_session, server))["cleared_ips"] == 1
    assert ip.ocs_id is None and ip.ocs_server_id is None


async def test_nothing_is_cleared_when_no_network_card_was_read(fake, db_session) -> None:
    server = await _server(db_session)
    ip = await _mk_ip(db_session, "198.51.100.41", "aa:bb:cc:00:00:41")
    fake.add("web1", "Linux (Debian based)", {"NETWORKS": [_net("aa:bb:cc:00:00:41", "198.51.100.41")]})
    await svc.sync_instance(db_session, server)
    await db_session.flush()
    fake.rows = []
    await svc.sync_instance(db_session, server)
    assert ip.ocs_id == 1


async def test_the_most_recently_updated_duplicate_wins(fake, db_session) -> None:
    """2.x 代理換成 3.x 代理：OCS 裡是兩筆資產、同一張網卡。以最近回報的那一筆為準。"""
    server = await _server(db_session)
    ip = await _mk_ip(db_session, "198.51.100.41", "aa:bb:cc:00:00:41")
    nets = {"NETWORKS": [_net("aa:bb:cc:00:00:41", "198.51.100.41")]}
    new = fake.add("web1", "Linux (Debian based)", nets, ago=timedelta(hours=1))
    fake.add("web1", "Legacy", nets, ago=timedelta(days=3), agent="OCS-NG_unified_unix_agent_v2.10.0")
    await svc.sync_instance(db_session, server)
    assert (ip.ocs_id, ip.ocs_agent) == (new, "3.1.0")


async def test_templates_without_a_network_section_are_counted(fake, db_session) -> None:
    server = await _server(db_session)
    fake.add("switch", "SNMP Generic", {"INTERFACES": [{"MAC ADDRESS": "aa:bb:cc:00:00:51"}]})
    fake.add("switch2", "SNMP Generic", {})
    cost = await svc.sync_instance(db_session, server)
    assert cost["unsupported_templates"] == {"SNMP Generic": 2} and cost["computers"] == 2


async def test_two_ocs_servers_with_the_same_computer_number(fake, db_session) -> None:
    """編號只在同一套 OCS 裡唯一：各自的清理不可以動到對方的，電腦清單也不可以併成一台。"""
    one, two = await _server(db_session), await _server(db_session)
    a = await _mk_ip(db_session, "198.51.100.41", "aa:bb:cc:00:00:41")
    b = await _mk_ip(db_session, "198.51.100.42", "aa:bb:cc:00:00:42")
    fake.add("web1", "Linux (Debian based)", {"NETWORKS": [_net("aa:bb:cc:00:00:41", "198.51.100.41")]})
    await svc.sync_instance(db_session, one)
    await db_session.flush()
    fake.assets, fake.rows = [], []
    fake.add("web2", "Linux (Debian based)", {"NETWORKS": [_net("aa:bb:cc:00:00:42", "198.51.100.42")]})
    await svc.sync_instance(db_session, two)
    await db_session.flush()
    assert (a.ocs_id, b.ocs_id) == (1, 1)
    assert (a.ocs_server_id, b.ocs_server_id) == (one.id, two.id)
    assert len([g for g in await svc.list_agents(db_session) if g["ocs_id"] == 1]) == 2
    # 多套、都沒有設範圍：自己的還是清得掉（以前完全不清）
    fake.assets, fake.rows = [], []
    fake.add("web3", "Linux (Debian based)", {"NETWORKS": [_net("aa:bb:cc:00:00:43", "198.51.100.43")]})
    await svc.sync_instance(db_session, two)
    assert (a.ocs_id, b.ocs_id) == (1, None)


async def test_an_expired_token_is_renewed_once(fake, db_session) -> None:
    server = await _server(db_session)
    fake.add("web1", "Linux (Debian based)", {"NETWORKS": [_net("aa:bb:cc:00:00:41", "198.51.100.41")]})
    hits: list[int] = []

    def expire(f: FakeOcs3, path: str, q: dict[str, str]) -> None:
        if path == "/asset/sections/":
            hits.append(1)
            if len(hits) == 1:
                f.tokens.clear()

    fake.before = expire
    await svc.sync_instance(db_session, server)
    assert fake.calls.count(("POST", "/api-auth/token")) == 2
    fake.before = lambda f, path, q: f.tokens.clear() if path != "/api-auth/token" else None
    with pytest.raises(svc.OcsError) as e:
        await svc.sync_instance(db_session, server)
    assert e.value.code == "ocs_auth_required"


# ─────────────────── 錯誤與診斷 ───────────────────

async def test_wrong_password_and_missing_permission_say_so(fake, db_session) -> None:
    fake.password = "changed"
    for run in (svc.diagnose(_srv(api_family="v3")), svc.sync_instance(db_session, _srv(api_family="v3"))):
        with pytest.raises(svc.OcsError) as e:
            await run
        assert e.value.code == "ocs_auth_required"
    fake.password, fake.forbidden = "right", "/asset/sections/"
    with pytest.raises(svc.OcsError) as e:
        await svc.diagnose(_srv(api_family="v3"))
    assert e.value.code == "ocs_v3_forbidden" and "/asset/sections/" in str(e.value)


async def test_ocs3_needs_credentials(monkeypatch) -> None:
    monkeypatch.setattr(ocs_v3, "safe_client", lambda *a, **k: _Client())
    with pytest.raises(svc.OcsError) as e:
        await svc.diagnose(_srv(api_family="v3", api_username=None))
    assert e.value.code == "ocs_v3_needs_login"


@pytest.mark.parametrize(("login", "listid", "code"), [
    ((405, "<html>"), (200, "<!doctype html>"), "ocs_v3_not_api"),       # 填成網頁介面的網址
    ((200, "<!doctype html>"), (200, "<!doctype html>"), "ocs_v3_not_api"),
    ((404, "<html>"), (401, "<html>"), "ocs_is_v2"),                     # 其實是 2.x
    ((404, "<html>"), (200, "[]"), "ocs_is_v2"),
    ((502, "<html>"), (502, "<html>"), "ocs_v3_http"),                   # 後端沒起來
])
async def test_a_wrong_address_is_explained(monkeypatch, login, listid, code) -> None:
    async def fake_request(method, url, **kw):
        status, body = login if method == "POST" else listid
        if method == "GET":
            assert "Authorization" not in (kw.get("headers") or {})
        return httpx.Response(status, text=body, request=httpx.Request(method, url))

    monkeypatch.setattr(ocs_v3, "safe_request", fake_request)
    monkeypatch.setattr(ocs_v3, "safe_client", lambda *a, **k: _Client())
    monkeypatch.setattr(ocs_v3, "_auth", lambda s: ("u", "p"))
    with pytest.raises(svc.OcsError) as e:
        await svc.diagnose(_srv(api_family="v3"))
    assert e.value.code == code


async def test_the_password_is_never_sent_after_a_redirect(monkeypatch) -> None:
    seen: list[dict[str, Any]] = []

    async def fake_request(method, url, **kw):
        seen.append(kw)
        return httpx.Response(302, headers={"location": "https://elsewhere.example/"},
                              request=httpx.Request(method, url))

    monkeypatch.setattr(ocs_v3, "safe_request", fake_request)
    monkeypatch.setattr(ocs_v3, "safe_client", lambda *a, **k: _Client())
    monkeypatch.setattr(ocs_v3, "_auth", lambda s: ("u", "p"))
    with pytest.raises(svc.OcsError) as e:
        await svc.diagnose(_srv(api_family="v3"))
    assert "elsewhere.example" in str(e.value)
    assert all(kw["follow_redirects"] is False for kw in seen)


async def test_diagnosis_reports_what_can_be_read(fake) -> None:
    fake.add("web1", "Linux (Debian based)", {})
    fake.add("switch", "SNMP Generic", {})
    out = await svc.diagnose(_srv(api_family="v3"))
    assert (out["reachable"], out["computer_count"], out["incremental"], out["plain_http"]) == (True, 2, False, True)
    assert out["unsupported_templates"] == {"SNMP Generic": 1}
    assert fake.tokens == set()


# ─────────────────── 設定 ───────────────────

async def test_switching_generation_drops_the_old_computer_numbers(client, auth_headers, db_session) -> None:
    """2.x 的電腦編號在 3.x 是別台電腦：換 API 類型時收回舊資料，不然「在 OCS 檢視」會開錯。"""
    h = auth_headers
    r = await client.post("/api/v1/ocs", headers=h, json={"name": "ocs-sw", "base_url": "http://192.0.2.10/"})
    assert r.status_code == 201 and r.json()["api_family"] == "v2"
    sid = r.json()["id"]
    ip = await _mk_ip(db_session, "198.51.100.41", "aa:bb:cc:00:00:41")
    ip.ocs_id, ip.ocs_server_id, ip.last_seen_ocs, ip.os_ocs = 5, uuid.UUID(sid), NOW, "Ubuntu"
    await db_session.commit()
    r = await client.patch(f"/api/v1/ocs/{sid}", headers=h, json={"name": "ocs-sw2"})
    await db_session.refresh(ip)
    assert ip.ocs_id == 5
    r = await client.patch(f"/api/v1/ocs/{sid}", headers=h, json={
        "api_family": "v3", "base_url": "http://192.0.2.10:8081/", "web_url": "http://192.0.2.10/"})
    assert r.status_code == 200, r.text
    assert (r.json()["api_family"], r.json()["base_url"], r.json()["web_url"]) == (
        "v3", "http://192.0.2.10:8081", "http://192.0.2.10")
    await db_session.refresh(ip)
    assert (ip.ocs_id, ip.ocs_server_id, ip.last_seen_ocs, ip.os_ocs) == (None, None, None, None)


async def test_deleting_the_integration_takes_its_data_along(client, auth_headers, db_session) -> None:
    h = auth_headers
    sid = (await client.post("/api/v1/ocs", headers=h,
                             json={"name": "ocs-del", "base_url": "http://192.0.2.10/"})).json()["id"]
    ip = await _mk_ip(db_session, "198.51.100.41", "aa:bb:cc:00:00:41")
    ip.ocs_id, ip.ocs_server_id, ip.os_ocs = 5, uuid.UUID(sid), "Ubuntu"
    await db_session.commit()
    assert (await client.delete(f"/api/v1/ocs/{sid}", headers=h)).status_code == 204
    await db_session.refresh(ip)
    assert ip.ocs_id is None and ip.os_ocs is None


async def test_the_device_card_links_to_the_right_server(client, auth_headers, db_session) -> None:
    from app.models.device import Device
    v2 = await _server(db_session, api_family="v2", base_url="http://192.0.2.20")
    v3 = await _server(db_session, web_url="http://192.0.2.10")
    dev = Device(name="web1")
    db_session.add(dev)
    await db_session.flush()
    ip = await _mk_ip(db_session, "198.51.100.41", "aa:bb:cc:00:00:41", device_id=dev.id)
    ip.ocs_id, ip.last_seen_ocs = 7, NOW
    for srv, url in ((v2, "http://192.0.2.20/ocsreports/index.php?function=computer&systemid=7"),
                     (v3, "http://192.0.2.10/ocsreports/inventory/asset/7")):
        ip.ocs_server_id = srv.id
        await db_session.commit()
        r = await client.get(f"/api/v1/devices/{dev.id}/integrations", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["ocs"]["url"] == url
