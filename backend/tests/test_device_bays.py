"""擴充槽與卡片型號：上游的名稱與位置 → 我們存的樣子（擴充卡第一階段）。"""
from __future__ import annotations

import time

import pytest
from app.services import device_bays as bays


def _one(name: str, position: str | None = None) -> dict:
    return bays.parse([{"name": name, **({"position": position} if position else {})}])[0]


@pytest.mark.parametrize(("name", "position", "want"), [
    # Dell R740
    ("NUMA 0 - PCIe slot 3 - FH", "PCIe-3", {"key": "pcie3", "kind": "pcie", "height": "fh"}),
    ("NUMA 0 - PCIe slot 6 - LP", "PCIe-6", {"key": "pcie6", "kind": "pcie", "height": "lp"}),
    ("NUMA 0 - NDC slot 1", "NDC-1", {"key": "ocp1", "kind": "ocp"}),
    ("PSU-2", "2", {"key": "psu2", "kind": "psu"}),
    # Cisco C9300
    ("Network Module", "1", {"key": "uplink1", "kind": "uplink", "position": "1"}),
    ("PS-A", "A", {"key": "psua", "kind": "psu"}),
    ("FAN 2", "2", {"key": "fan2", "kind": "other"}),
    # 其他寫法
    ("OCP 1 (3.0)", None, {"key": "ocp1", "kind": "ocp"}), ("Embedded LOM", None, {"key": "ocp", "kind": "ocp"}),
    ("PCIE1", None, {"key": "pcie1", "kind": "pcie"}),
    ("PCIe-4 LP x16", None, {"key": "pcie4", "kind": "pcie", "height": "lp"}),
    ("Riser 2 - PCIe slot 5", None, {"key": "pcie5", "kind": "pcie"}),
    ("Riser PCIe-Gen3 2", "PCIe-Gen3-2", {"key": "pcie2", "kind": "pcie"}), ("PSU A2", "PSU A2", {"key": "psua2", "kind": "psu"}),
    ("OCP3", "OCP3", {"key": "ocp3", "kind": "ocp"}), ("FlexLOM", "FlexLOM", {"key": "ocp", "kind": "ocp"}),
    ("BOSS", None, {"key": "boss", "kind": "boss"}), ("Power Supply 1", "1", {"key": "psu1", "kind": "psu"}),
    ("1/PM2", "1/PM2", {"key": "psu1pm2", "kind": "psu"}), ("Power Tray Slot 1", "1", {"key": "powertrayslot1", "kind": "other"}),
    ("Drive Bay 3", None, {"key": "drivebay3", "kind": "other"}), ("Front PCIe slot 1", "1", {"key": "pcie1", "kind": "pcie", "side": "front"}),
])
def test_a_slot_gets_a_stable_key_and_kind(name: str, position: str | None, want: dict) -> None:
    b = _one(name, position)
    assert b["name"] == name and {k: b.get(k) for k in want} == want
    assert ("height" in b) == ("height" in want)                       # 上游沒寫高度就不填，不猜


def test_keys_are_unique_and_old_names_still_work() -> None:
    got = bays.parse(["PSU1", "PSU1", {"name": "Slot 1", "position": "1"}, {"name": "x" * 200}, {"name": ""}, 3])
    assert [b["key"] for b in got][:3] == ["psu1", "psu1-2", "slot1"]
    assert len(got) == 4 and len(got[3]["name"]) == 64 and len(got[3]["key"]) <= 32
    # 已經整理過的再整理一次不變：匯出再匯入、重複更新都靠這個
    assert bays.parse(got) == got


def test_memory_cards_and_chips_are_not_slots() -> None:
    assert bays.parse([{"name": n} for n in ("microSD", "DIMM A1", "CPU 1", "RAM")]) == []


@pytest.mark.parametrize(("comp", "names"), [
    ({"power": [], "bays": ["PSU-1", "PSU-2", "Fan 1"]}, ["PSU-1", "PSU-2"]),
    ({"power": [{"name": "Main"}], "bays": ["PSU-1", "PSU-2"]}, ["Main"]),               # 規格有寫電源就照規格
    ({"power": []}, []), ({}, []),
])
def test_power_ports_come_from_the_slots_when_none_are_listed(comp: dict, names: list[str]) -> None:
    assert [p["name"] for p in bays.power_of(comp)] == names


@pytest.mark.parametrize(("doc", "kind"), [
    ({"manufacturer": "Dell", "model": "DDJKY", "comments": "Intel X710 Quad Port 10GbE Direct Attach SFP+ Adapter, PCIe Full Height", "interfaces": [{"name": "p1"}]}, "pcie"),
    ({"manufacturer": "Dell", "model": "6JKXY", "comments": "Broadcom 2x10G SFP+ OCP 3.0", "interfaces": [{"name": "p1"}]}, "ocp"),
    ({"manufacturer": "Dell", "model": "R887V", "comments": "Mellanox 25GbE 2P ConnectX4LX RNDC", "interfaces": [{"name": "p1"}]}, "ocp"),
    ({"manufacturer": "Cisco", "model": "C9300-NM-8X", "interfaces": [{"name": "Te"}]}, "uplink"),
    ({"manufacturer": "Dell", "model": "4V8KD", "comments": "750W", "power-ports": [{"name": "PSU"}]}, "psu"),
    ({"manufacturer": "Huawei", "model": "PAC-600WA-B", "profile": "Power supply"}, "psu"),
    ({"manufacturer": "Nvidia", "model": "Quadro P400", "profile": "Expansion card"}, "pcie"),
    ({"manufacturer": "Cisco", "model": "SFP-10G-SR", "profile": "Transceiver", "interfaces": [{"name": "x"}]}, "other"),
    ({"manufacturer": "Juniper", "model": "JNP-FAN-2RU", "profile": "Fan"}, "other"),
    ({"manufacturer": "Intel", "model": "X710-DA2", "comments": "[Datasheet](https://example.com/x)", "interfaces": [{"name": "p1"}]}, "pcie"),
    ({"manufacturer": "Supermicro", "model": "Add-on Card AOC-STGF-i2S", "interfaces": [{"name": "p1"}]}, "pcie"),
    ({"manufacturer": "Supermicro", "model": "Add-on Card AOC-ATG-i4S", "interfaces": [{"name": "p1"}]}, "ocp"),
    ({"manufacturer": "Cisco", "model": "A9K-MPA-4X10GE", "comments": "Modular Port Adapter", "interfaces": [{"name": "p1"}]}, "other"),
    ({"manufacturer": "Dell", "model": "KXXNJ", "comments": "fan module, normal airflow (I/O to PSU)"}, "other"),
    ({"manufacturer": "Panduit", "model": "Fiber Adapter Panel", "front-ports": [{"name": "1"}], "rear-ports": [{"name": "1"}]}, "other"),
    ({"manufacturer": "Cisco", "model": "N77-M312CQ-26L", "interfaces": [{"name": "x"}]}, "other"),
])
def test_kind_of_a_card(doc: dict, kind: str) -> None:
    assert bays.convert_module(doc)["kind"] == kind


def test_a_card_keeps_its_name_templates_and_description() -> None:
    m = bays.convert_module({
        "manufacturer": "Cisco", "model": "C9300-NM-2Q", "part_number": "C9300-NM-2Q", "weight": 1, "weight_unit": "kg",
        "comments": "[Data Sheet](https://example.com/x) of the module",
        "interfaces": [{"name": "FortyGigabitEthernet{vc_position:1}/{module}/1", "type": "40gbase-x-qsfpp"}],
        "power-ports": []})
    assert m["slug"] == "cisco-c9300-nm-2q" and m["data"]["description"] == "Data Sheet of the module"
    assert m["data"]["ports"] == [{"name": "FortyGigabitEthernet{vc_position:1}/{module}/1", "type": "network", "media": "40gbase-x-qsfpp"}]
    psu = bays.convert_module({"manufacturer": "Dell", "model": "X", "power-ports": [{"name": "PSU", "type": "iec-60320-c14", "maximum_draw": 750}]})
    assert psu["data"]["power"] == [{"name": "PSU", "media": "iec-60320-c14", "max_w": 750}]
    with pytest.raises(ValueError):
        bays.convert_module({"manufacturer": "Dell"})


def test_a_long_repetitive_bay_name_is_handled_at_once() -> None:
    """`pcie` 只能有一種拆法：以前也能拆成 pci＋e，名稱裡重複越多次、比對時間就倍增。"""
    start = time.perf_counter()
    assert bays._PREFIX.sub("", "pcie" * 5000 + "!") == "pcie" * 5000 + "!"
    assert time.perf_counter() - start < 2
    for text, left in (("pcie3", "3"), ("pcieslot2", "2"), ("pci1", "1"), ("e4", "4"), ("ocp", ""), ("slotpciea", "a")):
        assert bays._PREFIX.sub("", text) == left
