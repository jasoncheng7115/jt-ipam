"""裝置型號庫：轉換、隨附資料、只下載有變動的型號、不可信任內容的防護。"""
from __future__ import annotations

import gzip
import json
import re
from decimal import Decimal
from typing import Any

import pytest
from app.models.device_model import DeviceLibraryEntry, DeviceModel
from app.services import device_library as lib
from app.services import device_library_extra as extra
from app.services import device_models as svc
from sqlalchemy import func, select

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _no_extra(request, monkeypatch, tmp_path):
    """數量要對得上的測試不混進自己補的型號；要用的測試自己指定。"""
    if "gh" in request.fixturenames or "db_session" in request.fixturenames:
        monkeypatch.setattr(extra, "EXTRA", tmp_path / "none.txt")

SWITCH = """
manufacturer: Acme
model: Switch {n}
slug: acme-switch-{n}
part_number: SW-{n}
u_height: 1
is_full_depth: false
weight: 10
weight_unit: lb
airflow: front-to-rear
interfaces:
  - name: ge-0/0/1
    type: 1000base-t
    label: "1"
console-ports:
  - name: Console
    type: rj-45
power-ports:
  - name: PSU0
    type: iec-60320-c14
    maximum_draw: 150
"""


def test_convert_keeps_what_the_ipam_needs() -> None:
    e = lib.parse_yaml(SWITCH.format(n=1).encode())
    assert (e["slug"], e["part_number"], e["u_height"]) == ("acme-switch-1", "SW-1", 1.0)
    d = e["data"]
    assert d["weight_kg"] == 4.54 and d["full_depth"] is False and d["airflow"] == "front-to-rear"
    assert [(p["name"], p["type"], p.get("label")) for p in d["ports"]] == [("ge-0/0/1", "network", "1"), ("Console", "console", None)]
    assert d["power"] == [{"name": "PSU0", "media": "iec-60320-c14", "max_w": 150}]


@pytest.mark.parametrize("style", ["mappings", "legacy"])
def test_patch_panel_front_and_rear_are_paired(style: str) -> None:
    doc: dict[str, Any] = {"manufacturer": "Acme", "model": "Panel", "slug": "p", "u_height": 1,
                           "front-ports": [{"name": "1", "type": "8p8c"}], "rear-ports": [{"name": "1", "type": "8p8c"}]}
    if style == "mappings":
        doc["port-mappings"] = [{"front_port": "1", "rear_port": "1"}]
    else:
        doc["front-ports"][0]["rear_port"] = "1"
    ports = lib.convert(doc)["data"]["ports"]
    assert svc.named_ports({"ports": ports}) == [
        {"name": "1", "type": "front", "media": "8p8c", "rear": "1 (rear)"}, {"name": "1 (rear)", "type": "rear", "media": "8p8c"}]


@pytest.mark.parametrize("raw", [
    b"a: &x [1,2]\nb: [*x, *x]\nmanufacturer: a\nmodel: b\nslug: c\n",         # 別名展開炸彈
    b"!!python/object/apply:os.system ['id']", b"- 1", b"manufacturer: a\nmodel: b\n", b"{" * 5000,
    b"manufacturer: a\nmodel: b\nslug: c\nu_height: 500\n"])
def test_bad_or_hostile_yaml_is_refused(raw: bytes) -> None:
    with pytest.raises(ValueError):
        lib.parse_yaml(raw)


def test_bundled_copy_is_complete_and_readable() -> None:
    b = lib.load_bundle(lib.BUNDLED.read_bytes())
    assert len(b["entries"]) > 15000 and len(b["commit"]) == 40
    assert lib._bundled_date() == b["commit_date"]
    by = {e["slug"]: e for e in b["entries"]}
    r650 = by["dell-poweredge-r650"]
    assert r650["u_height"] == 1 and r650["data"]["weight_kg"] == 21
    assert "front_image" not in by["cisco-c9300-48p"]          # 上游的照片不用，圖自己畫


@pytest.mark.parametrize("blob", [b"x", gzip.compress(b"{}"), gzip.compress(json.dumps({"format": 1, "entries": [{}]}).encode())])
def test_broken_library_file_is_refused(blob: bytes) -> None:
    with pytest.raises(lib.LibraryError):
        lib.load_bundle(blob)


class FakeGitHub:
    """假的上游：檔案清單加內容；記錄抓了哪些檔案。"""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.commit = "a" * 40
        self.files: dict[str, bytes] = {}
        self.fetched: list[str] = []
        self.tamper: set[str] = set()
        self.down = False
        self.truncated = False
        monkeypatch.setattr(lib, "_get_json", self.get_json)
        monkeypatch.setattr(lib, "fetch_raw", self.fetch_raw)
        monkeypatch.setattr(lib, "MIN_ENTRIES", 2)

    async def get_json(self, url: str, *, max_bytes: int) -> Any:
        if self.down:
            raise lib.LibraryError("cannot reach GitHub: timeout")
        if "/commits/" in url:
            return {"sha": self.commit, "commit": {"committer": {"date": "2030-01-01T00:00:00Z"}}}
        return {"truncated": self.truncated, "tree": [
            {"type": "blob", "path": p, "sha": lib.blob_sha(c)} for p, c in self.files.items()]}

    async def fetch_raw(self, commit: str, path: str, *, max_bytes: int) -> bytes:
        self.fetched.append(path)
        return self.files.get(path, b"\x89PNG\r\n\x1a\nxx") + (b"#" if path in self.tamper else b"")

    def put(self, n: int, extra: str = "") -> str:
        p = f"device-types/Acme/sw{n}.yaml"
        self.files[p] = (SWITCH.format(n=n) + extra).encode()
        return p


@pytest.fixture
async def gh(monkeypatch, db_session):
    monkeypatch.setattr(lib, "BUNDLED", lib.BUNDLED.with_name("missing"))
    g = FakeGitHub(monkeypatch)
    for i in range(4):
        g.put(i)
    return g


async def _slugs(s) -> list[str]:
    return sorted((await s.execute(select(DeviceLibraryEntry.slug))).scalars())


async def test_update_downloads_only_what_changed(gh, db_session) -> None:
    out = await lib.check_and_update(db_session)
    assert (out["status"], out["changed"], out["models"]) == ("updated", 4, 4)
    gh.fetched.clear()
    assert (await lib.check_and_update(db_session))["status"] == "up_to_date" and gh.fetched == []

    gh.commit = "c" * 40
    changed = gh.put(1, "comments: new\n")
    del gh.files["device-types/Acme/sw3.yaml"]
    out = await lib.check_and_update(db_session)
    assert gh.fetched == [changed] and (out["changed"], out["removed"]) == (1, 1)
    assert await _slugs(db_session) == ["acme-switch-0", "acme-switch-1", "acme-switch-2"]


async def test_moved_file_keeps_the_model(gh, db_session) -> None:
    await lib.check_and_update(db_session)
    gh.commit = "d" * 40
    gh.files["device-types/Acme/renamed.yaml"] = gh.files.pop("device-types/Acme/sw2.yaml")
    await lib.check_and_update(db_session)
    assert "acme-switch-2" in await _slugs(db_session)


async def test_content_that_does_not_match_the_listed_hash_is_not_stored(gh, db_session) -> None:
    gh.tamper.add("device-types/Acme/sw2.yaml")
    out = await lib.check_and_update(db_session)
    assert out["pending"] == 1 and "acme-switch-2" not in await _slugs(db_session)
    gh.tamper.clear()                                     # 版本沒變，但上次有沒抓到的：要再試
    assert (await lib.check_and_update(db_session))["status"] == "updated"
    assert "acme-switch-2" in await _slugs(db_session)


async def test_broken_file_is_not_downloaded_every_week(gh, db_session) -> None:
    gh.files["device-types/Acme/bad.yaml"] = b"nope"
    await lib.check_and_update(db_session)
    gh.commit, gh.fetched = "e" * 40, []
    await lib.check_and_update(db_session)
    assert gh.fetched == []


@pytest.mark.parametrize("problem", ["down", "truncated", "few"])
async def test_failed_update_leaves_the_library_alone(gh, db_session, problem, monkeypatch) -> None:
    await lib.check_and_update(db_session)
    gh.commit = "f" * 40
    if problem == "few":
        gh.files = {}
    else:
        setattr(gh, problem, True)
    out = await lib.check_and_update(db_session)
    assert out["status"] == "error" and out["models"] == 4
    st = await lib.status(db_session)
    assert st["error"] and st["last_ok_at"] and st["commit"] == "a" * 40


async def test_auto_update_can_be_turned_off_but_the_button_still_works(gh, db_session) -> None:
    await lib.set_auto_update(db_session, False)
    assert (await lib.check_and_update(db_session))["status"] == "disabled" and gh.fetched == []
    assert (await lib.check_and_update(db_session, force=True))["status"] == "updated"


async def test_models_in_use_follow_the_library_unless_edited(gh, db_session) -> None:
    await lib.check_and_update(db_session)
    a = await svc.use_library_entry(db_session, "acme-switch-0")
    b = await svc.use_library_entry(db_session, "acme-switch-1")
    b.customized, b.weight_kg = True, Decimal("9")
    gh.commit = "1" * 40
    for n in (0, 1):
        gh.files[f"device-types/Acme/sw{n}.yaml"] = SWITCH.format(n=n).replace("weight: 10", "weight: 20").encode()
    await lib.check_and_update(db_session)
    assert a.weight_kg == Decimal("9.07") and b.weight_kg == Decimal("9")
    # 上游刪掉的型號：站台用的那一筆留著
    gh.commit = "2" * 40
    del gh.files["device-types/Acme/sw0.yaml"]
    await lib.check_and_update(db_session)
    assert await db_session.get(DeviceModel, a.id) is not None


async def test_offline_host_uses_the_bundled_copy_and_a_file(db_session, monkeypatch, tmp_path) -> None:
    async def no_net(*a: Any, **k: Any) -> Any:
        raise lib.LibraryError("cannot reach GitHub: no route")
    monkeypatch.setattr(lib, "_get_json", no_net)
    out = await lib.check_and_update(db_session)
    assert out["status"] == "error" and out["imported"] and out["models"] > 15000
    assert not await lib.ensure_bundled(db_session)            # 已經裝了同一份：不重匯
    row = lib._row(lib.parse_yaml(SWITCH.format(n=9).encode()), path="device-types/x.yaml", sha="0" * 40)
    monkeypatch.setattr(lib, "MIN_ENTRIES", 1)
    await lib.install_bundle(db_session, lib.dump_bundle([row], commit="3" * 40, commit_date="2031-01-01T00:00:00Z"), source="file")
    assert await db_session.scalar(select(func.count()).select_from(DeviceLibraryEntry)) == 1
    assert not await lib.ensure_bundled(db_session)            # 匯入的比隨附的新：不被隨附的蓋回去


def test_template_names_are_expanded() -> None:
    """上游名稱裡的堆疊與插槽變數照單機的樣子填，不可以把大括號帶進連接埠名稱。"""
    d = lib.convert({"manufacturer": "A", "model": "B", "slug": "a-b",
                     "interfaces": [{"name": "GigabitEthernet{vc_position:1}/0/1"}, {"name": "ge-{vc_position:0}/0/0"}, {"name": "SAS {module}0"}],
                     "front-ports": [{"name": "F{vc_position}", "rear_port": "R{vc_position}"}]})
    assert [p["name"] for p in d["data"]["ports"]] == ["GigabitEthernet1/0/1", "ge-0/0/0", "SAS 10", "F1"]
    assert d["data"]["ports"][3]["rear"] == "R1"


def test_bundled_copy_has_no_template_names() -> None:
    text = json.dumps(lib.load_bundle(lib.BUNDLED.read_bytes())["entries"])
    assert "{vc_position" not in text and "{module}" not in text


@pytest.mark.parametrize(("maker", "model", "u", "extra", "shape"), [
    ("Dahua", "IPC-HFW5541E-ZE", 0, {}, "cam-bullet"), ("Dahua", "IPC-HDW5459H-ZE", 0, {}, "cam-turret"), ("Dahua", "SD59225U-HNI", 0, {}, "cam-ptz"),
    ("Hikvision", "DS-2CD2347G2-L", 0, {}, "cam-turret"), ("Hikvision", "DS-2CD2T85G1-I8", 0, {}, "cam-bullet"), ("Hikvision", "DS-2CD2143G2-I", 0, {}, "cam-dome"),
    ("Nobody", "Mystery 1", 0, {"comments": "[page](https://example.com/bullet-cameras/x)"}, "cam-bullet"), ("Nobody", "Mystery 2", 0, {}, "cam"),
    ("Cisco", "Aironet 1832I-E", 0, {"interfaces": [{"name": "Gi0", "type": "1000base-t"}, {"name": "Dot11Radio0", "type": "ieee802.11ac"}]}, "ap"),
    ("APC", "AP8941", 0, {"power-outlets": [{"name": str(i), "type": "iec-60320-c13"} for i in range(24)]}, "strip"),
    ("Dell", "PowerEdge M620", 0, {"subdevice_role": "child"}, "module"), ("Netgear", "GS308v3", 0, {"interfaces": [{"name": str(i), "type": "1000base-t"} for i in range(8)]}, "desk"),
    ("IndigoVision", "HD Minidome BX400 Internal", 0, {}, "cam-dome"), ("TKH Security", "BC950", 0, {}, "cam-box"), ("APC", "BX1500M", 0, {}, "ups"),
    ("Fujitsu", "Primergy BX924 S4", 0, {"subdevice_role": "child"}, "module"), ("ASUS", "PRIME Z590-P WIFI", 0, {"subdevice_role": "child"}, "board"),
    ("Allied Telesis", "IE300-12GP", 0, {}, "din"), ("Google", "WiFi AC-1304", 0, {}, "ap"), ("Motorola", "MB8611", 0, {}, "desk"),
    ("IceWhale", "ZimaBoard", 0, {}, "mini"), ("Ubiquiti", "PoE 48", 0, {}, "inject"), ("Genetec", "AutoVu SharpV", 0, {}, "cam-box"),
    ("Dahua", "IPC-HFW5541E-ZE", 1, {}, None), ("i-PRO", "WV-SC588A", 0, {}, "cam-ptz"), ("APC", "SC420I", 0, {}, "ups"), ("MikroTik", "LHG 5", 0, {"interfaces": [{"name": "wlan1", "type": "ieee802.11ac"}, {"name": "ether1", "type": "100base-tx"}]}, "dish"),
])
def test_shape_of_models_that_are_not_rack_mounted(maker: str, model: str, u: int, extra: dict[str, Any], shape: str | None) -> None:
    doc = {"manufacturer": maker, "model": model, "slug": "x", "u_height": u, "interfaces": [{"name": "eth0", "type": "100base-tx"}], **extra}
    assert lib.convert(doc)["data"].get("shape") == shape


def test_slots_are_kept_but_memory_cards_are_not() -> None:
    doc = {"manufacturer": "Acme", "model": "Srv", "slug": "srv", "u_height": 2, "device-bays": [{"name": "Blade 1"}, {"name": "Blade 2"}],
           "module-bays": [{"name": n} for n in ("PSU1", "PCIe1", "microSD", "DIMM A1", "CPU 1")]}
    d = lib.convert(doc)["data"]
    assert d["bays"] == ["PSU1", "PCIe1"]
    assert d["blades"] == 2
    assert lib.components_of(d, "Acme Box", 1)["bays"] == ["PSU1", "PCIe1"]
    assert "shape" not in lib.components_of(d, "Acme Box", 1)


def test_files_from_the_first_format_are_still_accepted() -> None:
    e = {"slug": "a", "path": "device-types/a.yaml", "blob_sha": "0", "manufacturer": "Dahua", "model": "IPC-HFW1", "u_height": 0,
         "data": {"ports": [{"name": "eth0", "type": "network", "media": "100base-tx"}], "power": [], "outlets": []}}
    body = {"format": 1, "commit": "c", "entries": [e]}
    assert lib.load_bundle(gzip.compress(json.dumps(body).encode()))["entries"][0]["data"]["shape"] == "cam-bullet"
    with pytest.raises(lib.LibraryError):
        lib.load_bundle(gzip.compress(json.dumps({**body, "format": 99}).encode()))


# ───────────────────────── 自己補的型號 ─────────────────────────

LINE = "Acme ; Box 24, Box 24P ; 1 ; 24xg:GE{} 2xx:TE{} 1xcon 1xusbc ; 2xc14:150 ; - ; w=4.5 half drives=4 psus=2"


def test_an_extra_model_line_becomes_a_model() -> None:
    a, b = (lib.convert(d) for d in extra.parse_line(LINE))
    assert (a["slug"], a["model"], b["slug"], a["u_height"]) == ("jt-acme-box-24", "Box 24", "jt-acme-box-24p", 1.0)
    d = a["data"]
    assert [p["name"] for p in d["ports"]][22:] == ["GE23", "GE24", "TE1", "TE2", "Console", "USB Console"]
    assert d["power"][1] == {"name": "PSU 2", "media": "iec-60320-c14", "max_w": 150}
    assert d["weight_kg"] == 4.5 and d["full_depth"] is False
    assert d["bays"] == ["Drive Bay 1", "Drive Bay 2", "Drive Bay 3", "Drive Bay 4", "PSU 1", "PSU 2"]


def test_extra_chassis_line_lists_its_external_bays() -> None:
    doc = extra.parse_line("Acme ; IPC 1 ; 4 ; - ; 1xc14:300 ; - ; od=2 fd=1 slim=1 sff=2 pcie=15")[0]
    assert [b["name"] for b in doc["module-bays"]][:6] == [
        '5.25" Bay 1', '5.25" Bay 2', 'External 3.5" Bay 1', "Slim Bay 1", '2.5" Drive Bay 1', '2.5" Drive Bay 2']


@pytest.mark.parametrize("line", ["Acme ; Box ; 1 ; 24xzz ; - ; -", "Acme ; Box ; 1 ; - ; 1xfoo ; -", "Acme ; Box ; 1", "Acme ; Box ; 1 ; - ; - ; - ; what=1"])
def test_a_wrong_extra_line_is_refused(line: str) -> None:
    with pytest.raises(ValueError):
        extra.parse(line)


def test_extra_models_are_valid_and_not_in_the_library_already() -> None:
    _mark, rows = lib._extra_rows()
    slugs = [r["slug"] for r in rows]
    assert len(set(slugs)) == len(slugs)
    known = {lib.norm(e["manufacturer"] + e["model"]) for e in lib.load_bundle(lib.BUNDLED.read_bytes())["entries"]}
    assert [r["slug"] for r in rows if lib.norm(r["manufacturer"] + r["model"]) in known] == []


async def test_extra_models_survive_updates_and_give_way_to_the_library(gh, db_session, monkeypatch, tmp_path) -> None:
    f = tmp_path / "extra.txt"
    f.write_text("Acme ; Box, Switch 1 ; 1 ; 4xg ; 1xdc ; -\n")
    monkeypatch.setattr(extra, "EXTRA", f)
    r = await lib.check_and_update(db_session)
    assert r["status"] == "updated"
    slugs = set((await db_session.execute(select(DeviceLibraryEntry.slug))).scalars())
    assert "jt-acme-box" in slugs and "jt-acme-switch-1" not in slugs             # 上游已經有 Switch 1
    st = await lib.status(db_session)
    assert st["extra"] == 1
    gh.commit = "f" * 40 if hasattr(gh, "commit") else None
    await lib.check_and_update(db_session, force=True)
    assert await db_session.scalar(select(func.count()).select_from(DeviceLibraryEntry).where(DeviceLibraryEntry.slug == "jt-acme-box")) == 1


def test_rs4021xs_plus_is_3u_with_16_bays() -> None:
    fix = next(f for (slug, _sha), f in extra.FIXES.items() if slug == "synology-rs4021xs-plus")
    assert (fix["u_height"], sum(b.startswith("Drive Bay") for b in fix["bays"])) == (3.0, 16)


def test_light_desktop_devices_listed_as_1u_are_marked() -> None:
    """上游常把放在桌上的小機器寫成 1U：很輕、孔不多的標成 box，圖就不畫成 19 吋寬。"""
    b = {e["slug"]: e for e in lib.load_bundle(lib.BUNDLED.read_bytes())["entries"]}
    def shape(slug: str) -> str | None:
        e = b[slug]
        return lib.components_of(e["data"], f"{e['manufacturer']} {e['model']}", e["u_height"]).get("shape")
    assert [shape(s) for s in ("fortinet-fg-70g", "ubiquiti-er-x")] == ["box", "box"]
    # 沒有重量資料，靠系列名稱判斷
    assert [shape(s) for s in ("fortinet-fg-80f", "sonicwall-tz270")] == ["box", "box"]
    # 重的、埠多的、型號寫明上架的都不是
    assert [shape(s) for s in ("cisco-c9300-48p", "dell-poweredge-r650", "mikrotik-rb2011uias-rm")] == [None, None, None]


async def test_corrections_apply_only_to_the_exact_upstream_file(db_session, monkeypatch) -> None:
    """上游寫錯的規格由我們更正；綁定檔案雜湊，上游日後改過就用上游的。"""
    monkeypatch.setattr(lib, "MIN_ENTRIES", 1)
    await lib.ensure_bundled(db_session)
    get = lambda slug: db_session.get(DeviceLibraryEntry, slug, populate_existing=True)  # noqa: E731
    assert float((await get("synology-rx1217")).u_height) == 2
    e = await get("synology-rs822-plus")
    assert [p["media"] for p in e.data["ports"]] == ["1000base-t"] * 4 and e.data["power"] and e.data["weight_kg"] == 6.4
    assert [p["media"] for p in (await get("cisco-ws-c3850-24s")).data["ports"]][1:25] == ["1000base-x-sfp"] * 24
    ap = await get("lancom-ln-1700")                                       # 掛牆的無線基地台不佔機櫃高度，也不畫機櫃耳
    assert float(ap.u_height) == 0 and ap.data["shape"] == "ap"
    e = await get("synology-rx1217")
    e.blob_sha, e.u_height = "0" * 40, 3
    await db_session.flush()
    await lib._apply_extra(db_session)
    assert float((await get("synology-rx1217")).u_height) == 3


def test_corrections_name_models_that_exist() -> None:
    have = {(e["slug"], e["blob_sha"]) for e in lib.load_bundle(lib.BUNDLED.read_bytes())["entries"]}
    assert set(extra.FIXES) <= have                  # 上游改過之後，過時的更正要拿掉


async def test_outlines_of_an_installed_library_follow_the_rules(db_session, monkeypatch) -> None:
    """外形是匯入時存下的；規則改過之後，已經裝好的也要跟著更正，不必等上游那個檔案有變動。"""
    from app.services import device_shape
    await lib.ensure_bundled(db_session)
    rows = {"allied-telesis-ie300-12gp": "din", "motorola-mb8611": "desk"}
    got = {e.slug: e for e in (await db_session.execute(select(DeviceLibraryEntry).where(
        DeviceLibraryEntry.model.in_(["IE300-12GP", "MB8611"])))).scalars()}
    assert sorted(e.data["shape"] for e in got.values()) == sorted(rows.values())
    assert await lib.ensure_bundled(db_session) is False            # 規則沒變，不重做
    for e in got.values():
        e.data = {**e.data, "shape": "cam"}
    await db_session.flush()
    monkeypatch.setattr(device_shape, "FIRST_MARK", "changed")
    assert await lib.ensure_bundled(db_session) is True
    db_session.expire_all()
    again = (await db_session.execute(select(DeviceLibraryEntry.data).where(
        DeviceLibraryEntry.model.in_(["IE300-12GP", "MB8611"])))).scalars().all()
    assert sorted(d["shape"] for d in again) == sorted(rows.values())


async def test_only_the_extra_file_changed(db_session, monkeypatch, tmp_path) -> None:
    f = tmp_path / "extra.txt"
    f.write_text("Acme ; Box ; 1 ; 4xg ; 1xdc ; -\n")
    monkeypatch.setattr(extra, "EXTRA", f)
    monkeypatch.setattr(lib, "MIN_ENTRIES", 1)
    assert await lib.ensure_bundled(db_session) and not await lib.ensure_bundled(db_session)
    before = await lib._count(db_session)
    f.write_text("Acme ; Box, Box 2 ; 1 ; 4xg ; 1xdc ; -\n")
    assert await lib.ensure_bundled(db_session)
    assert await lib._count(db_session) == before + 1


def test_one_spelling_per_maker() -> None:
    """上游同一家廠牌有好幾種寫法（Netgear 與 NETGEAR）：匯入後只剩一種，廠牌清單才不會分成兩家。"""
    rows = lib.load_bundle(lib.BUNDLED.read_bytes())["entries"] + lib._extra_rows()[1]
    seen: dict[str, set[str]] = {}
    for r in rows:
        seen.setdefault(re.sub(r"[^a-z0-9]", "", r["manufacturer"].lower()), set()).add(r["manufacturer"])
    assert {k: v for k, v in seen.items() if len(v) > 1} == {}
    assert lib.maker_name("asrockrack") == "ASRock Rack" and lib.maker_name("Cisco") == "Cisco"


async def test_makers_of_an_installed_library_are_merged(db_session, monkeypatch) -> None:
    await lib.ensure_bundled(db_session)
    e = await db_session.scalar(select(DeviceLibraryEntry).where(DeviceLibraryEntry.manufacturer == "GL.iNet").limit(1))
    slug, e.manufacturer = e.slug, "GL-iNet"
    await lib._put_state(db_session, extra="old")
    await db_session.commit()
    assert await lib.ensure_bundled(db_session) is True
    db_session.expire_all()
    assert (await db_session.get(DeviceLibraryEntry, slug)).manufacturer == "GL.iNet"
