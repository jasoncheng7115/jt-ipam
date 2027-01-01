"""我們自己補的型號：常見、但社群型號庫沒有的廠牌與型號（`app/resources/device_models_extra.txt`）。

一行一個型號（同規格的可以用逗號列好幾個），六到七欄，用「 ; 」分開：

    廠牌 ; 型號[, 型號…] ; U 數 ; 連接埠 ; 電源 ; 插座 ; 其他

- 連接埠：`數量x種類:名稱`，用空格分開。名稱裡的 `{}` 是編號（同名的接著編），`_` 是空格；沒寫名稱用預設的。
  種類見 `MEDIA`；`con`、`de9`、`usbc`、`usbmini`、`usbmicro` 是主控台埠。
- 電源與插座：`2xc14:750`（冒號後面是最大瓦數，可省）、`1xdc`；沒有的寫 `-`。
- 其他：`w=4.5`（公斤）、`half`（半深）、`part=料號`、`shape=nas`（0U 的外形），
  以及畫圖用的 `drives=12`、`sff=4`（2.5 吋抽取槽）、`od=3`（5.25 吋外接槽）、`fd=1`（3.5 吋外接槽）、`slim=1`（薄型光碟機）、`pcie=3`、`cards=8`、`fans=4`、`psus=2`、`blades=16`。
- 開頭是 `#` 的是註解：每一段寫資料來源（原廠規格頁）。

- 開頭是 `#+ ` 的是補充行（見 `parse`）：加上舊版不認得的埠種類，例如 Wi-Fi 4 的 `1xn`。

規格一律照原廠公開的規格頁，查不到的不寫。上游日後有同一個型號時以上游為準。
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from app.services import device_bays

EXTRA = Path(__file__).resolve().parent.parent / "resources" / "device_models_extra.txt"
#: path 的開頭：線上更新時靠它分辨哪些不是上游的
PREFIX = "jt-ipam/"

#: 種類 → (介面類型, 預設名稱)
MEDIA = {
    "f": ("100base-tx", "Ethernet {}"), "g": ("1000base-t", "Ethernet {}"), "m": ("2.5gbase-t", "Ethernet {}"), "m5": ("5gbase-t", "Ethernet {}"),
    "t": ("10gbase-t", "Ethernet {}"), "s": ("1000base-x-sfp", "SFP {}"), "x": ("10gbase-x-sfpp", "SFP+ {}"), "y": ("25gbase-x-sfp28", "SFP28 {}"),
    "q": ("40gbase-x-qsfpp", "QSFP+ {}"), "c": ("100gbase-x-qsfp28", "QSFP28 {}"), "c2": ("200gbase-x-qsfp56", "QSFP56 {}"),
    "d": ("400gbase-x-qsfpdd", "QSFP-DD {}"), "o": ("800gbase-x-osfp", "OSFP {}"),
    "fc8": ("8gfc-sfpp", "FC {}"), "fc16": ("16gfc-sfpp", "FC {}"), "fc32": ("32gfc-sfp28", "FC {}"),
    "ax": ("ieee802.11ax", "wlan{}"), "ac": ("ieee802.11ac", "wlan{}"), "be": ("ieee802.11be", "wlan{}"),
}
CONSOLE = {"con": ("rj-45", "Console"), "de9": ("de-9", "Serial"), "usbc": ("usb-c", "USB Console"),
           "usbmini": ("usb-mini-b", "USB Console"), "usbmicro": ("usb-micro-b", "USB Console")}
POWER = {"c14": "iec-60320-c14", "c20": "iec-60320-c20", "c6": "iec-60320-c6", "c8": "iec-60320-c8", "dc": "dc-terminal", "hard": "hardwired",
         "n515p": "nema-5-15p", "n520p": "nema-5-20p", "l520p": "nema-l5-20p", "l530p": "nema-l5-30p", "l620p": "nema-l6-20p", "l630p": "nema-l6-30p",
         "cee16": "iec-60309-2p-e-6h", "cee32": "iec-60309-2p-e-6h", "pd": "usb-c", "n530p": "nema-5-30p", "n615p": "nema-6-15p", "n620p": "nema-6-20p",
         "l1520p": "nema-l15-20p", "l1530p": "nema-l15-30p", "l2120p": "nema-l21-20p", "l2130p": "nema-l21-30p", "cs8365": "cs8365c",
         "cee16n": "iec-60309-3p-n-e-6h", "cee32n": "iec-60309-3p-n-e-6h", "cee63n": "iec-60309-3p-n-e-6h"}
OUTLET = {"c13": "iec-60320-c13", "c19": "iec-60320-c19", "n515r": "nema-5-15r", "n520r": "nema-5-20r", "l630r": "nema-l6-30r", "schuko": "ita-f"}
#: 機殼上主機板背板的開口。代號固定是 mb1（設備圖的 `mb@…:mb1`）
BOARD_BAY = "Motherboard 1"
_BAYS = {"drives": "Drive Bay {}", "sff": "2.5\" Drive Bay {}", "od": "5.25\" Bay {}", "fd": "External 3.5\" Bay {}", "slim": "Slim Bay {}", "pcie": "PCIe Slot {}", "cards": "Slot {}", "fans": "Fan {}", "psus": "PSU {}"}


def _outlets(name: str, count: int, big: set[int], kind: str = "iec-60320-c19") -> list[dict[str, Any]]:
    """排插的插座：big 是大插座的編號，其餘是 C13。"""
    return [{"name": name.format(i), "media": kind if i in big else "iec-60320-c13"} for i in range(1, count + 1)]


def _at_ie(sfp: int, total: int) -> list[dict[str, Any]]:
    """Allied Telesis IE300／IE340：前 sfp 個是 SFP，其餘是 RJ-45。"""
    return [*({"name": f"port1.0.{i}", "type": "network", "media": "1000base-x-sfp" if i <= sfp else "1000base-t"} for i in range(1, total + 1)),
            {"name": "Console", "type": "console", "media": "rj-45"}]


_PA410R: list[dict[str, Any]] = [
    {"name": "management", "type": "network", "media": "1000base-t"},
    *({"name": f"ethernet1/{i}", "type": "network", "media": "1000base-t"} for i in range(1, 5)),
    *({"name": f"ethernet1/{i}", "type": "network", "media": "1000base-x-sfp"} for i in (5, 6)),
    {"name": "console", "type": "console", "media": "rj-45"},
]
def _nics(media: str, *names: str) -> list[dict[str, Any]]:
    """同一種介面的一組埠；`port{}` 這類名稱後面接編號範圍，例如 `port1-12`。"""
    out: list[str] = []
    for n in names:
        m = re.fullmatch(r"([a-z]+)(\d+)-(\d+)", n)
        out += [f"{m[1]}{i}" for i in range(int(m[2]), int(m[3]) + 1)] if m else [n]
    return [{"name": n, "type": "network", "media": media} for n in out]


_CON: dict[str, Any] = {"name": "Console", "type": "console", "media": "rj-45"}
_FG3300E: list[dict[str, Any]] = [*_nics("1000base-t", "mgmt1", "mgmt2", "port1-12"), *_nics("10gbase-t", "port13-16"),
                                  *_nics("25gbase-x-sfp28", "port17-30", "ha1", "ha2"), *_nics("40gbase-x-qsfpp", "port31-34"), _CON]
#: 上游寫錯的規格：(slug, 上游檔案的雜湊) → 正確的欄位（u_height，或 data 裡的鍵）。查證來源寫在旁邊。
#: 綁定雜湊：上游日後改了那個檔案，就改用上游的，這裡的更正不再套用。
FIXES: dict[tuple[str, str], dict[str, Any]] = {
    # 上游只列三個 PCIe 槽，漏了 NDC 與兩個電源槽：同一個型號庫的背面圖。擋板高度依選配的轉接卡而定，不寫
    ("dell-poweredge-r640", "a2bd0d9080ef867eb4faadbae85212dd068da8fc"): {
        "bays": [{"name": "PSU-1", "position": "1"}, {"name": "PSU-2", "position": "2"}, {"name": "NDC slot 1", "position": "NDC-1"},
                 *({"name": f"PCIe-Gen3 {i}", "position": f"PCIE{i}"} for i in (1, 2, 3))]},
    # 上游漏了第 1、2 槽旁邊直立的 BOSS（開機碟）槽：同一個型號庫的背面圖
    ("dell-poweredge-r750", "5b39634a12b806f7f694e99e040af8f4129ccf58"): {
        "bays": [{"name": "PSU-1", "position": "1"}, {"name": "PSU-2", "position": "2"}, {"name": "BOSS slot 1", "position": "BOSS-1"},
                 {"name": "NUMA 0 - OCP slot 1", "position": "OCP-1"},
                 *({"name": f"NUMA {int(i > 4)} - PCIe slot {i} - {'LP' if i in (3, 6) else 'FH'}", "position": f"PCIe-{i}"} for i in range(1, 9))],
        # 序列埠是選配的擋板，標準背面沒有這個孔（安裝手冊背面圖）
        "ports": [{"name": "Gig-E 1", "type": "network", "media": "1000base-t"}, {"name": "Gig-E 2", "type": "network", "media": "1000base-t"},
                  {"name": "iDRAC9 1", "type": "network", "media": "1000base-t", "label": "iDRAC"}]},
    # SFP 是前幾號、RJ-45 接在後面，上游寫反（同系列的 IE300-12GP 就是 SFP 在前）：ithardwarehub.ca、dataworld.ca 的實機正面照片
    ("allied-telesis-ie300-12gt", "ef1db63c8113772b569fa4f840cb2bb52a7ca14a"): {"ports": _at_ie(4, 12)},
    ("allied-telesis-ie340-12gp", "784555ba8eeeb8a04607929ffab563125dab4638"): {"ports": _at_ie(4, 12)},
    ("allied-telesis-ie340-12gt", "080e8c03f7cf862ee991a61a7280aeee31de09bc"): {"ports": _at_ie(4, 12)},
    ("allied-telesis-ie340-20gp", "db0de0011fac15fc3d6fe1aa2ef79df093bb2365"): {"ports": _at_ie(4, 20)},
    ("allied-telesis-ie340l-18gp", "2c4f0358ec7a23737ce350a43bc2bd7f291ed2ef"): {"ports": _at_ie(2, 18)},
    # 一個 GE WAN 與四個 FE LAN：Cisco IR1101 規格書第 4 頁
    ("cisco-ir1101-k9", "94e245021ffed36fb2d3131741a440912be903bf"): {
        "ports": [{"name": "GigabitEthernet0/0/0", "type": "network", "media": "1000base-t"},
                  *({"name": f"FastEthernet0/0/{i}", "type": "network", "media": "100base-tx"} for i in range(1, 5)),
                  {"name": "Cellular0/1/0", "type": "network", "media": "lte"}, {"name": "con0", "type": "console", "media": "usb-mini-b"}]},
    # 筆記型電腦沒有網路孔（使用手冊表 7）；7070 Micro 有變壓器的圓孔（servethehome.com 的背面照片）；MCore 4 是迷你主機
    ("dell-pro-14-plus-pb14250", "22d71e9068cbd233bc4160b3ecb5e5e1d9f341a4"): {"ports": [{"name": "Wi-Fi", "type": "network", "media": "ieee802.11ax"}]},
    ("dell-optiplex-7070-micro", "2acb4da4fba13e6e3d0314d0dc03456fc63773cf"): {"power": [{"name": "PSU", "media": "dc-terminal"}]},
    ("yealink-mcore-4", "d704b3681bb9544e403d58dd728b54becd945a97"): {"shape": "mini"},
    # 插座的種類與數量，對照原廠規格書的正面圖：cdn.raritan.com、datasheets.servertech.com、P36G18M 規格書第 1 頁、Eaton G3 型錄第 2、3 頁
    ("raritan-px2-5205r", "5f5ff05909ff6f9906ca23f741911df7d94f03b0"): {"u_height": 1.0, "shape": "box", "outlets": _outlets("Outlet {}", 8, {4, 8})},
    ("raritan-px3-5497v", "b0ddebd8342744f0a3ccfd533da00ffb0fda754e"): {"outlets": _outlets("Outlet{}", 24, {6, 12, 18, 24})},
    ("raritan-px3-5516", "e476cb2e4445e1e04dfed24b1a8c532169beb1fb"): {"outlets": _outlets("Outlet {}", 24, {1, 9, 17})},
    ("raritan-px3-5724v", "51299a4cb1e65b918472b3a3b5ac8ccbbc4eb9a6"): {
        "outlets": _outlets("Outlet{}", 36, {1, 2, 7, 8, 13, 14, 19, 20, 25, 26, 31, 32})},
    ("server-technology-pro3x-c3wg36rl-dqje2nt2", "a52a19bcaa6f423635ae4f4d5760ac41bf222812"): {
        "outlets": _outlets("Outlet {}", 36, {n + i for n in range(1, 37, 6) for i in range(3)}, "iec-60320-cx")},
    ("panduit-p36g18m", "f83b8f56b6c501e709825f339ee036646779d4de"): {
        "outlets": [{**o, "name": f"Bank {1 + i // 18} {o['name']}"} for i, o in enumerate(_outlets("Outlet {}", 36, {1, 7, 13, 19, 25, 31}))]},
    ("eaton-ebab05", "91de3978283cf7d2a401f3410dcf3dce47bf0c48"): {
        "outlets": [*_outlets("A{}", 12, {11, 12}), *_outlets("B{}", 12, {11, 12})]},
    ("snr-snr-pdu-20s-16l1", "d579320a980febef2c8028c4189c62713f8d22bf"): {"power": [{"name": "Power Port 1", "media": "iec-60309-p-n-e-6h"}]},
    # 8 個插座；SMT750I 與 SMT750IC 的 USB 是 B 型：Smart-UPS 使用手冊的背面圖（doc.moyo.ua）
    ("apc-smt1000", "b7627b41e8c4467cb216a4221a63aa0edfcc18aa"): {
        "outlets": [{"name": f"Group {g} Outlet {i}", "media": "nema-5-15r"} for g in (1, 2) for i in range(1, 5)]},
    ("apc-smt750i", "3122cc839b15e38b0a72434707c68376ad1c3f96"): {
        "ports": [{"name": "USB", "type": "console", "media": "usb-b"}, {"name": "Serial", "type": "console", "media": "rj-45"}]},
    ("apc-smt750ic", "8120839f7cd205078f131d8a5d8c7408f490fc6e"): {
        "ports": [{"name": "SmartConnect", "type": "network", "media": "1000base-t"}, {"name": "USB", "type": "console", "media": "usb-b"},
                  {"name": "Serial", "type": "console", "media": "rj-45"}]},
    # 四個 1GbE、兩個 10GbE：QNAP TS-1685 硬體手冊第 13 頁；主機板只有兩個網路埠，另有 iDRAC：Dell T310 手冊第 19 頁
    ("qnap-ts-1685-d1521-16g-550w", "57e2754d2a29fcd4c4f27a87f28df15a5f9ca620"): {
        "ports": [*({"name": f"eth{i}", "type": "network", "media": "1000base-t"} for i in range(4)),
                  *({"name": f"eth{i}", "type": "network", "media": "10gbase-t"} for i in (4, 5))]},
    ("dell-poweredge-t310", "d758bb2b9f37b6c5bc989d889bab55abd83be745"): {
        "ports": [*({"name": f"Gig-E {i}", "type": "network", "media": "1000base-t"} for i in (1, 2)),
                  {"name": "iDRAC", "type": "network", "media": "1000base-t"}, {"name": "Serial", "type": "console", "media": "de-9"}]},
    # 兩個 LAN 與一個 IPMI，上游沒寫：anewtech.net 的背面照片
    ("supermicro-as-3015a-i", "eec543979af2aaf127db275a5d57f1a23e3f8b2b"): {
        "ports": [{"name": n, "type": "network", "media": "1000base-t"} for n in ("LAN 1", "LAN 2", "IPMI")]},
    # 刀鋒機箱模組的外部埠，上游沒寫：HPE QuickSpecs 與使用手冊的面板圖
    ("hpe-638526-b21", "93fb854ea451333a8a4915cfddd4b3b6dfd8eb2a"): {
        "ports": [{"name": f"Port X{i}", "type": "network", "media": "10gbase-x-sfpp"} for i in range(1, 11)]},
    ("hpe-691367-b21", "1fc778f3f417e5018d8abe6522b85020b7f3401b"): {
        "ports": [*({"name": f"Port Q{i}", "type": "network", "media": "40gbase-x-qsfpp"} for i in range(1, 5)),
                  *({"name": f"Port X{i}", "type": "network", "media": "10gbase-x-sfpp"} for i in range(1, 9))]},
    # 主機板的 LAN 是 1G，10G 的是 HC1TR 與 HTTR；6028TP-HTR 背面沒有 DB9；X12SCA-5F 兩個 LAN 的速率寫反：Supermicro 主機板手冊
    ("supermicro-sys-2028tp-hc1r", "47c27d70dc14af174f7b0ad7c814693be2d243ee"): {
        "ports": [{"name": n, "type": "network", "media": "1000base-t"} for n in ("IPMI", "LAN 1", "LAN 2")]},
    ("supermicro-sys-6028tp-htr", "d0635476305687be3c752715684423001c1be621"): {
        "ports": [{"name": n, "type": "network", "media": "1000base-t"} for n in ("IPMI", "LAN 1", "LAN 2")]},
    ("supermicro-mbd-x12sca-5f", "cd9ccaadf9a7405e50b46dde212dee0be1c3ce30"): {
        "ports": [{"name": "BMC", "type": "network", "media": "1000base-t"}, {"name": "LAN 1", "type": "network", "media": "1000base-t"},
                  {"name": "LAN 2", "type": "network", "media": "2.5gbase-t"}]},
    # 管理埠是 1000BASE-T，另有 RJ-45 序列埠；電源在機箱上，不在控制器上：NetApp FAS2600、FAS2700 安裝文件的背面圖
    ("netapp-fas2650-ctrl", "3f4234217079a86b2ae7645cb325a47dadc66be9"): {
        "ports": [*({"name": f"e0{c}", "type": "network", "media": "10gbase-x-sfpp"} for c in "abcdef"),
                  {"name": "e0M", "type": "network", "media": "1000base-t"}, {"name": "0a", "type": "network", "media": "other"},
                  {"name": "0b", "type": "network", "media": "other"}, {"name": "console", "type": "console", "media": "usb-micro-b"},
                  {"name": "serial", "type": "console", "media": "rj-45"}]},
    ("netapp-fas2700-controller-10gbase-t", "30326937d1c7a5d8b3e10579cbf49d9369ef2aa9"): {"power": []},
    # 光纖那一側是 SFP 插槽：D-Link DIS-M100G-SW 產品照片；TPE-113GI 的主機是 DC 圓孔，牆插在變壓器上：TRENDnet 產品照片
    ("d-link-dis-m100g-sw", "af66dc68439aa026355cda034824ad6f3a51d8de"): {
        "ports": [{"name": "Ethernet", "type": "network", "media": "1000base-t"}, {"name": "Optic", "type": "network", "media": "1000base-x-sfp"}]},
    ("trendnet-tpe-113gi-a", "b3c04804a71be8244e1dc1bb78eb7a490506b28d"): {"power": [{"name": "Power", "media": "dc-terminal"}]},
    # 變壓器供電，插座是 4 針 DC；另有 mini-USB 主控台：Cisco Firepower 1010 硬體安裝指南的背面圖
    ("cisco-fpr1010-ngfw-k9", "5a13434be1b411a713c799003ed1d156069ba3f7"): {
        "power": [{"name": "PSU", "media": "dc-terminal", "max_w": 115}],
        "ports": [*({"name": f"Ethernet1/{i}", "type": "network", "media": "1000base-t"} for i in range(1, 9)),
                  {"name": "Management1/1", "type": "network", "media": "1000base-t"},
                  {"name": "Console", "type": "console", "media": "rj-45"}, {"name": "USB mini", "type": "console", "media": "usb-mini-b"},
                  {"name": "usb", "type": "console", "media": "usb-a"}]},
    # 高 1U 的機架式路由器（442 x 44 mm），上游寫成 0U：MikroTik RB1200 產品照片與規格
    ("mikrotik-rb1200", "47b7676016d4691c9126869b927fce1a72cbea41"): {"u_height": 1.0, "shape": "box"},
    # 只有 100 Mbps；RB750r2 沒有主控台埠；PowerBox Pro 有一個 SFP：MikroTik 產品頁規格
    ("mikrotik-hap-lite", "b757e38c8c0bd1377895403cb703695a7a48cfa9"): {
        "ports": [{"name": f"ether{i}", "type": "network", "media": "100base-tx"} for i in range(1, 5)]},
    ("mikrotik-rb750r2", "0c4831ccabc01b0c50957ebf8f35a8e3e0a92ad7"): {
        "ports": [{"name": f"ether{i}", "type": "network", "media": "100base-tx"} for i in range(1, 6)]},
    ("mikrotik-powerbox-pro-rb960pgs-pb", "fca802fb81d4f4a7e38a2b09f9c4f969d54405f2"): {
        "ports": [*({"name": f"ether{i}", "type": "network", "media": "1000base-t"} for i in range(1, 6)),
                  {"name": "sfp1", "type": "network", "media": "1000base-x-sfp"}]},
    # 電源是外接變壓器的圓孔，上游寫成 C14：MikroTik 產品照片；DrayTek Vigor2860 使用手冊的背面圖
    ("mikrotik-rb750r3", "6cca88798e1f6397bcfbcb03ab17c5f661af9af4"): {"power": [{"name": "DC", "media": "dc-terminal"}]},
    ("mikrotik-rb951g-2hnd", "ffae47b74b1ba9f2bc39c942a83d2fc04ca09c13"): {"power": [{"name": "power8-30V", "media": "dc-terminal", "max_w": 10}]},
    ("draytek-vigor2860", "969338a8e6cb0167a3736012b2ba83be2b522c84"): {"power": [{"name": "pwr-1", "media": "dc-terminal", "max_w": 24}]},
    # 四個 LAN，沒有獨立的 WAN 埠；6890 LTE 是 WAN 加 LAN 1 到 4；5530 只有三個 LAN；6860 5G 由網路線供電，沒有電源孔：AVM 使用手冊的連接埠圖
    ("avm-fritzbox-7490", "b0e52272d52a7c4bdb01e905cda2e6b41b9ac1f2"): {
        "ports": [{"name": "DSL", "type": "network", "media": "xdsl"}, *({"name": n, "type": "network", "media": "other"} for n in ("FON1", "FON2", "FONS0")),
                  *({"name": f"LAN{i}", "type": "network", "media": "1000base-t"} for i in range(1, 5)),
                  {"name": "WiFi", "type": "network", "media": "ieee802.11ac"}]},
    ("avm-fritzbox-6890-lte", "1d7fa2faaff25f8e9f2071e9c1d2321e043a4bf1"): {
        "ports": [{"name": "DSL", "type": "network", "media": "xdsl"}, *({"name": n, "type": "network", "media": "other"} for n in ("FON", "FONS0")),
                  {"name": "WAN", "type": "network", "media": "1000base-t"},
                  *({"name": f"LAN{i}", "type": "network", "media": "1000base-t"} for i in range(1, 5)),
                  {"name": "WiFi", "type": "network", "media": "ieee802.11ac"}]},
    ("avm-fritzbox-5530-fiber-de", "de143e4a2499a0b849f21add2d831c8a61e59762"): {
        "ports": [{"name": "FIBER", "type": "network", "media": "other"}, {"name": "FON", "type": "network", "media": "other"},
                  {"name": "LAN1", "type": "network", "media": "2.5gbase-t"}, *({"name": f"LAN{i}", "type": "network", "media": "1000base-t"} for i in (2, 3)),
                  {"name": "WiFi", "type": "network", "media": "ieee802.11ax"}]},
    ("avm-fritzbox-6860-5g", "0d503f00f463ec09caa07e4791865f509da243d3"): {"power": []},
    # RJ-45 是 1 到 4、SFP 是 5 到 6，上游寫反；PA-455R-5G 是 8 埠：https://docs.paloaltonetworks.com/content/dam/techdocs/en_US/pdf/hardware/pa-400r/pa-400r-hardware-reference.pdf 第 20 到 39 頁
    ("palo-alto-networks-pa-410r", "3f8c7678389845875708b618b93c8f41f875edd6"): {"ports": _PA410R},
    ("palo-alto-networks-pa-410r-5g", "336b703d91767ac0ccb1cc22415dd94279ae70c1"): {
        "ports": [*_PA410R[:-1], {"name": "cellular1/1", "type": "network", "media": "5g"}, _PA410R[-1]]},
    ("palo-alto-networks-pa-455r-5g", "10f8b308002fa0844daa8d79d1f5beefa4f30a26"): {
        "ports": [{"name": "management", "type": "network", "media": "1000base-t"},
                  *({"name": f"ethernet1/{i}", "type": "network", "media": "1000base-t"} for i in range(1, 9)),
                  {"name": "cellular1/1", "type": "network", "media": "5g"}, {"name": "console", "type": "console", "media": "rj-45"},
                  {"name": "usb-console", "type": "console", "media": "usb-micro-b"}]},
    # 有兩個電源輸入：https://docs.paloaltonetworks.com/content/dam/techdocs/en_US/pdf/hardware/pa-500-series/pa-500-hardware-reference.pdf 第 14 到 37 頁的圖
    ("palo-alto-networks-pa-540", "ab8328eb9447735a85ea2646159ce4161603fbfc"): {
        "power": [{"name": f"PS{i}", "media": "dc-terminal"} for i in (1, 2)]},
    # 電源是外接變壓器的圓孔，上游寫成牆插或固定接線：原廠產品照片（qotom.net、trendnet.com、wellink.ru）與 SNR-ERD-2S 說明書第 7、8 頁
    ("qotom-q330g4", "e06f98390d9808f43977dd26b042ae063f1b7125"): {"power": [{"name": "Power", "media": "dc-terminal"}]},
    ("trendnet-teg-s50g", "99077c6a7f66db452d13547b899b313a53bca858"): {"power": [{"name": "Power", "media": "dc-terminal"}]},
    ("wellink-wiprobe-wpe-108", "e7d2679a2ae91ad58cfad0532539186ab4e01216"): {"shape": "desk", "power": [{"name": "Power", "media": "dc-terminal"}]},
    ("snr-erd-2s", "0e357a235c48c19f78700c23ed5a7d6e5684b076"): {"power": [{"max_w": 15, "name": "PWR", "media": "dc-terminal"}]},
    # 1 個 WAN 加 4 個 LAN，上游多寫一個：TL-WR740N 使用手冊的背面圖
    ("tp-link-tl-wr740nnd-v4", "756affe79ec4cbe05d37aa98c1ec20bc6d5c6ddd"): {
        "ports": [*({"name": f"eth{i}", "type": "network", "media": "100base-tx"} for i in range(1, 5)),
                  {"name": "WAN", "type": "network", "media": "100base-tx"}, {"name": "wifi0", "type": "network", "media": "ieee802.11n"}]},
    # 4 個埠，上游只寫 2 個：原廠產品照片
    ("tp-link-archer-mr550", "c09f41542c98273c46dbf0d304295d1e54dffab9"): {
        "ports": [{"name": f"eth{i}", "type": "network", "media": "1000base-t"} for i in range(4)]},
    # 2 個埠、只能用 PoE 供電：https://static.tenda.com.cn/other/qrcoder/UserFiles/file/20230112/20230112163622_2802.pdf 第 2、3 頁
    ("tenda-i29-ax3000", "b9c2bcfb01d53f6bd32b19954c0217635ea9a142"): {
        "shape": "ap", "power": [], "ports": [{"name": f"eth{i}", "type": "network", "media": "1000base-t"} for i in range(2)]},
    # 主控台是 RJ-45，不是 DB9：上游自己的背面照片
    ("zastava-zastava-150", "088461b0ea6e402abe89f3f0a39ece5a31e858a9"): {
        "ports": [*({"name": f"eth{i}", "type": "network", "media": "1000base-t"} for i in range(6)),
                  {"name": "serial", "type": "console", "media": "rj-45"}]},
    # 主控台是 RJ-45，不是 DB9：https://www.patton.com/manuals/sn4170-um.pdf 第 16 頁、sn4650a.pdf 第 15 頁
    ("patton-sn4170", "7652502973a69368ebd5c17b1af725303db02eac"): {
        "ports": [{"name": "PRI0/0", "type": "network", "media": "other"}, {"name": "Eth0/0", "type": "network", "media": "1000base-tx"},
                  {"name": "Console", "type": "console", "media": "rj-45"}]},
    ("patton-sn4658", "7dcb43f45097c94548878f3d05647f44c0ad6c4f"): {
        "ports": [*({"name": f"BRI{i} port LINE", "type": "network", "media": "xdsl"} for i in range(5)),
                  {"name": "Eth0", "type": "network", "media": "100base-tx"}, {"name": "Console", "type": "console", "media": "rj-45"}]},
    # 串在線上的突波保護器，兩端各一個 RJ-45，不用電源，上游寫成 1U、8 埠：ALL95100_QIG_EN.pdf 第 1 頁
    ("allnet-all95100", "6b2164d5f19715b9a4c1c4145093332ffa7bac26"): {
        "u_height": 0.0, "shape": "desk", "power": [],
        "ports": [{"name": f"eth{i}", "type": "network", "media": "100base-tx"} for i in (1, 2)]},
    # 48 芯是 24 個雙工 LC，上游只寫 12 個：itworld.qa 的產品說明與照片
    ("fs-fhu-fpp48flcsmf", "34d35c8ed2f3c81bda4c8c1cdf43c8450b66c1dd"): {
        "ports": [*({"name": f"Front Port {i}", "type": "front", "media": "lc", "rear": f"Rear Port {i}"} for i in range(1, 25)),
                  *({"name": f"Rear Port {i}", "type": "rear", "media": "lc"} for i in range(1, 25))]},
    # 導軌式，上游寫成 0.5U：sigmasurplus.com 的照片
    ("fs-ies3110-8tf-r", "d6284943ba74bc400f95f5cf7eaaff665d2fe20c"): {"u_height": 0.0, "shape": "din"},
    # 桌上型（200 x 118 x 44 mm）：orientrus.ru 規格
    ("orient-swp-5504poe-2p-ps", "c2be7bb3a56b01c528acd371a86532e199a9dc41"): {"u_height": 0.0, "shape": "desk"},
    # 桌上型；兩個 SFP 是另一款（48-4E1-2FE-2OPT）才有的：原廠產品照片
    ("sprinter-tx-48-2e1-2fe-ac220", "24ee36d24e7b8a8fa1f5565c4575b2633f498fcd"): {
        "u_height": 0.0, "shape": "desk",
        "ports": [*({"name": f"eth-{i}", "type": "network", "media": "100base-tx"} for i in (0, 1)),
                  *({"name": f"e1-port{i}", "type": "network", "media": "e1"} for i in (1, 2)),
                  {"name": "console", "type": "console", "media": "rj-45"}, {"name": "usb", "type": "console", "media": "usb-b"}]},
    # 裝在導軌上的小盒子，上游寫成 1U：GNSS 接收器實機照片
    ("ericsson-gru0401", "1b82d505755c8b3ea76e8770c7930ad19066635d"): {"u_height": 0.0, "shape": "din"},
    # 高 221.5 mm（5U），上游寫成 2U：SEL-2240 Axion 資料表的尺寸圖
    ("schweitzer-engineering-laboratories-sel-2242-10-bay-chassis-backplane", "504d51819de191014bfaeb6312b03fe1c4b99d35"): {"u_height": 5.0},
    ("schweitzer-engineering-laboratories-sel-2242-4-bay-chassis-backplane", "ba5f73ddf8efac4b9439a51f9f0d98eb4658581e"): {"u_height": 5.0},
    # 只有 3U、4U、5U 三種機箱，沒有 2U：SEL-451 資料表
    ("schweitzer-engineering-laboratories-sel-451-5-relay", "4ed26bcc73e9033e1eb0b2f5fdfbb32f5e35d0f4"): {"u_height": 3.0},
    # 桌上型（208 x 40 mm）的無網管交換器，沒有主控台埠：https://xtech.com.br/config/pdfs/3C16791C.pdf 第 1、2 頁
    ("3com-3c16792c", "3177903149890577721b85ef95308a2e27d35110"): {
        "u_height": 0.0, "shape": "desk",
        "ports": [{"name": f"FastEthernet0/{i}", "type": "network", "media": "100base-tx"} for i in range(1, 17)]},
    # 四個上行都是 1G 的 SFP：https://www.al-enterprise.com/-/media/assets/internet/documents/omniswitch-2260-datasheet-en.pdf 表 1
    ("alcatel-lucent-os2260-p24", "f5d974ee71c545642115684d32374aad678be73d"): {
        "ports": [
            *({"name": f"1/{i}", "type": "network", "media": "1000base-t"} for i in range(1, 25)),
            *({"name": f"1/{i}", "type": "network", "media": "1000base-x-sfp"} for i in range(25, 29)),
            {"name": "Console", "type": "console", "media": "rj-45"},
        ]},
    # 48 個 RJ-45，最後四個與四個 SFP 共用，上游只寫了 SFP：8000GS 系列安裝手冊圖 5
    ("allied-telesis-8000gs-48", "e26107dc5465db48902b1fa0c8b026df0989a867"): {
        "ports": [
            *({"name": f"1/g{i}", "type": "network", "media": "1000base-t"} for i in range(1, 49)),
            *({"name": f"1/g{i} (SFP)", "type": "network", "media": "1000base-x-sfp"} for i in range(45, 49)),
            {"name": "Console", "type": "console", "media": "rj-45"},
        ]},
    # 高 2U，上游寫成 1U：NetScaler SDX 14030/14060/14080 硬體文件的正面與背面圖
    ("citrix-sdx-14000", "5a25b0b9c2624beca502e9c160f7e3cc2bea3ef9"): {"u_height": 2.0},
    # 落地型機櫃（寬 250 mm），不能上機架，上游寫成 19U：https://inelt.by/upload/iblock/315/yzxaaa8y4p5vmarhjcenzfloxdfwztlh/SPI-monoblochnyy-10_200-kVA.pdf
    ("inelt-spi-ups-33-010", "00f66ea70af65c46d64e218421671c73277665b1"): {"u_height": 0.0, "shape": "ups"},
    # 主控台是 DB9，不是 RJ-45：https://www.cdw.ca/product/infoblox-trinzic-805-network-management-device/5177432 、Common Criteria vid10624 第 9 頁
    ("infoblox-te-805", "76405144c6ded3b1917f3e26557888efa1de44e4"): {
        "ports": [*({"name": x, "type": "network", "media": "1000base-t"} for x in ("HA", "IPMI", "LAN1", "LAN2", "MGMT")),
                  {"name": "Console", "type": "console", "media": "de-9"}]},
    ("infoblox-te-1410", "b6f0aba11ff19338047bc1b7fb82f17636fb2661"): {
        "ports": [*({"name": x, "type": "network", "media": "1000base-t"} for x in ("LOM", "MGMT", "LAN1", "LAN2", "HA")),
                  {"name": "Console", "type": "console", "media": "de-9"}]},
    ("infoblox-te-1420", "6fece89c34f1a9b38bfcc41b03c24a37b5b44213"): {
        "ports": [*({"name": x, "type": "network", "media": "1000base-t"} for x in ("LOM", "MGMT", "LAN1", "LAN2", "HA")),
                  {"name": "Console", "type": "console", "media": "de-9"}]},
    # 電源是 12 V 外接變壓器，機身上不是 C14：https://www.corporatearmor.com/wp-content/uploads/2021/05/sonicwall-tz-series-gen-6.pdf 第 8 頁
    ("sonicwall-tz250", "314183ae694ae6d88a5e4028facc7b458145f659"): {"power": [{"max_w": 24, "media": "dc-terminal", "name": "PSU"}]},
    ("sonicwall-tz250w", "c73dd2dfb93d80c5f67d040c69964d614b583e50"): {"power": [{"max_w": 24, "media": "dc-terminal", "name": "PSU"}]},
    # 兩顆電源、C20 進線，上游漏列：https://nexthop.ai/downloads/hardware/2511/NH-4010-Product-Datasheet-D001.pdf 、NH-5010-Product-Datasheet-D003.pdf
    ("nexthop-ai-nh-4010-f", "1ec521b64d54de50c5af9fe32c3c3af2d0b7e7b8"): {
        "power": [{"name": f"PSU{i}", "media": "iec-60320-c20"} for i in (1, 2)]},
    ("nexthop-ai-nh-5010-f", "ef649bc39b128c16f9841a31f0c66e51997ea15a"): {
        "power": [{"name": f"PSU{i}", "media": "iec-60320-c20"} for i in (1, 2)]},
    # 出廠就裝好網路管理卡：APC SMX3000HVNC 資料表第 1 頁「Network card pre-installed」
    ("apc-smx3000hvnc", "690cf77d1d3d1c3d71f1db9912c959e0df11f72e"): {
        "ports": [{"name": "Network", "type": "network", "media": "100base-tx"},
                  {"name": "Serial", "type": "console", "media": "rj-45"}, {"name": "USB", "type": "console", "media": "usb-b"}]},
    # 桌上型（253 x 140 mm），電池供電四個、只防突波兩個：https://cdn.blueally.com/apcguard/datasheets/BN450M_datasheet.pdf
    ("apc-bn450m", "bee00014d10b047964ba92e3fa62282619265115"): {"u_height": 0.0, "shape": "desk", "outlets": [
        *({"name": f"Battery + Surge - Outlet {i}", "media": "nema-5-15r"} for i in range(1, 5)),
        *({"name": f"Surge - Outlet {i}", "media": "nema-5-15r"} for i in (1, 2))]},
    # 高 2U：https://cdn.blueally.com/checkfirewalls/datasheets/qls250-lightspeed-firewall-datasheet.pdf
    ("check-point-quantum-lightspeed-qls250", "48b4e15c6ad087dbc157c6cd12f21dd7b0117568"): {"u_height": 2.0},
    # 三款都是 88 mm（2U），上游把前兩款寫成 4U：https://www.purdi.com/wp-content/uploads/2022/03/C400R-insert.pdf
    ("certa-c400r-010-b", "3937e33dd6f3d1e7f0c48aebc89ed8922133475b"): {"u_height": 2.0},
    ("certa-c400r-020-b", "9b607ccc56543b4c68d56e2c56530b999b757f26"): {"u_height": 2.0},
    # 9U：https://www.adtran.com/-/media/adtran/resources/data-sheets/pdfs/ta-5000-chassis-ansi.pdf 第 2 頁
    ("adtran-total-access-5000-23-inch-chassis", "f6503759866feb725655636b84bff94e62e809cb"): {"u_height": 9.0},
    # 六個插座，上游寫成八個：https://www.bachmann24.com/bachmann-19zoll-steckdosenleiste-6x-schuko-geraetevollschutz-1he-333-402
    ("bachmann-6x-power-socket", "7eb91a689a34fcc55937ec02dc03f451ec9c4bfc"): {
        "outlets": [{"name": f"Outlet {i}", "media": "ita-f"} for i in range(1, 7)]},
    # 沒有主控台埠的無網管交換器：D-Link DES-1005C/1008C 資料表第 1、2 頁；DES-1008D 使用手冊第 15、16 頁
    ("d-link-des-1005c", "31f158267309b97845f6938e2ade8ae72c1ae728"): {
        "ports": [{"name": f"Port {i}", "type": "network", "media": "100base-tx"} for i in range(1, 6)]},
    ("d-link-des-1008d", "dd71ff19992f44c99cf8b3cb657828646d09c908"): {
        "ports": [{"name": f"Port {i}", "type": "network", "media": "100base-tx"} for i in range(1, 9)]},
    # 網路卡只有 EATS16N 才有：https://www.widetech.com.tr/wp-content/uploads/2023/09/EATS16-EATS16N-UserManual_EN.pdf 第 4 頁
    ("eaton-eats16", "e709aaf7ef19ea5705afb47db29b17d4bfa861bd"): {
        "ports": [{"name": "RS232", "type": "console", "media": "de-9"}]},
    # 兩個 -48 V 直流進線，沒有交流插座：Ericsson Router 6672 資料表第 1 頁
    ("ericsson-r6672", "03b86299b34be95b6733f611b00804dfb6aec7b0"): {
        "power": [{"name": f"PSU{i}", "media": "dc-terminal"} for i in (1, 2)]},
    # 8 個 RJ-45 加 2 個 SFP，上游照抄了 28 埠那一款：Allied Telesis GS970M 安裝手冊第 12 頁圖 5
    ("allied-telesis-gs970m-10", "9f785a88b767c06783d93f291c5c7bf326d3a79d"): {
        "ports": [
            *({"name": f"port1.0.{i}", "type": "network", "media": "1000base-t"} for i in range(1, 9)),
            *({"name": f"port1.0.{i}", "type": "network", "media": "1000base-x-sfp"} for i in (9, 10)),
            {"name": "Console", "type": "console", "media": "rj-45"},
        ]},
    # 230 V 款：C14 進線、8 個 C13，上游照抄了美規款：APC SMX1000I 資料表第 2 頁
    ("apc-smart-ups-x-1000va-rack-mount-lcd-230v", "a6bcd20c9ca5e13d3ddde418ac4736362172b09c"): {
        "power": [{"name": "Source", "media": "iec-60320-c14"}],
        "outlets": [{"name": f"Outlet {i}", "media": "iec-60320-c13"} for i in range(1, 9)]},
    # 機身是 C20 進線（附 NEMA 5-15P 電源線）：Chatsworth Products 直立與機架電源排插規格書第 4 頁
    ("chatsworth-products-12816-701", "e64d81c7e68886d9a626dc723cf137ec7391bc27"): {
        "power": [{"name": "Input Power", "media": "iec-60320-c20"}]},
    # 有網路與序列管理埠（同 AP7822B），上游漏列：APC AP7811B 規格表第 1 頁
    ("apc-ap7811b", "01c50184c3e2cc2cdff0da6771a2e9c71b2d07b2"): {
        "ports": [{"name": "Management", "type": "network", "media": "100base-tx"},
                  {"name": "Serial", "type": "console", "media": "rj-12"}]},
    # 四個 SFP+，上游寫六個（型號裡的 4S）：Huawei CloudEngine 7800&6800&5800 Hardware Description 圖 2-19
    ("huawei-ce5855-48t4s2q-ei", "349aa6f94ac04bd492cbdecf1a54f5e88bbc6145"): {
        "ports": [
            {"name": "MEth0/0/0", "type": "network", "media": "1000base-t"},
            *({"name": f"GE1/0/{i}", "type": "network", "media": "1000base-t"} for i in range(1, 49)),
            *({"name": f"10GE1/0/{i}", "type": "network", "media": "10gbase-x-sfpp"} for i in range(1, 5)),
            *({"name": f"40GE1/0/{i}", "type": "network", "media": "40gbase-x-qsfpp"} for i in (1, 2)),
            {"name": "console0", "type": "console", "media": "rj-45"},
        ]},
    # 上行是 40G 的 QSFP+，上游寫成 100G：Juniper QFX3000-G QFabric System Hardware Documentation 第 124 頁
    ("juniper-qfx3500-48s4q", "ee1a1fb81695b31807c43111fde748290a81e908"): {
        "ports": [
            *({"name": f"xe-0/0/{i}", "type": "network", "media": "10gbase-x-sfpp"} for i in range(48)),
            *({"name": f"et-0/1/{i}", "type": "network", "media": "40gbase-x-qsfpp"} for i in range(4)),
            {"name": "me0", "type": "network", "media": "1000base-t"},
        ]},
    # 48 個 RJ-45 加 4 個 SFP，上游寫成 50 加 2：HPE OfficeConnect 1920S 資料表（JL386A）第 1 頁
    ("hpe-officeconnect-1920s-48g-4sfp-ppoep", "e095c941c961ae24cf35a8e444ec37f4244e6add"): {
        "ports": [
            *({"name": f"{i}", "type": "network", "media": "1000base-t"} for i in range(1, 49)),
            *({"name": f"{i}", "type": "network", "media": "1000base-x-sfp"} for i in range(49, 53)),
        ]},
    # 只有一個 Console，沒有 Aux：https://www.h3c.com/cn/d_200801/332088_30005_0.htm 圖 1-14、1-15
    ("hpe-s5100-24p-ei", "703adea8b295b5a113ec8ae6fdadc7c471182aae"): {
        "ports": [
            *({"name": f"GigabitEthernet1/0/{i}", "type": "network", "media": "1000base-t"} for i in range(1, 25)),
            *({"name": f"GigabitEthernet1/0/{i}", "type": "network", "media": "1000base-x-sfp"} for i in range(25, 29)),
            {"name": "Console", "type": "console", "media": "rj-45"},
        ],
        "power": [{"name": "PSU", "media": "iec-60320-c14", "max_w": 46}, {"name": "RPS", "media": "dc-terminal"}]},
    # 內建一個網路埠，上游寫兩個：https://dl.dell.com/manuals/all-products/esuprt_ser_stor_net/esuprt_poweredge/poweredge-t110_owner's%20manual_en-us.pdf 第 14 頁
    ("dell-poweredge-t110", "78d2f3bee1617658eed1adebea7b9707e4446743"): {
        "ports": [{"name": "Gig-E 1", "type": "network", "media": "1000base-t"},
                  {"name": "Serial", "type": "console", "media": "de-9"}]},
    # 桌上型外接磁帶機（高 7.7 公分、寬 22.3 公分），不能直接上機櫃，上游寫成 1U：HPE StoreEver LTO-8 Ultrium 30750 資料表第 1 頁
    ("hpe-storeever-lto-ultrium-external-tape-drive", "8822d9623c6c81346ee073da9caed215023b54c3"): {"u_height": 0.0, "shape": "desk"},
    # 四個上行都是 SFP，上游寫成 RJ-45：https://cdn.centralpoint.nl/objects/pdf/5/554/1347640293_1_netwerk-switches-cisco-3750-me-c3750-24te-m.pdf
    ("cisco-me-3750-24te-m", "d80cfd604595f29484169c9a3c83bda8d8db6a3b"): {
        "ports": [
            *({"name": f"FastEthernet1/0/{i}", "media": "100base-tx", "type": "network"} for i in range(1, 25)),
            *({"name": f"GigabitEthernet1/0/{i}", "media": "1000base-x-sfp", "type": "network"} for i in range(1, 3)),
            *({"name": f"GigabitEthernet1/1/{i}", "media": "1000base-x-sfp", "type": "network"} for i in range(1, 3)),
            {"name": "con0", "media": "rj-45", "type": "console"},
        ]},
    # 12 個 RJ-45，上游只寫 10 個：https://cloudcontrolled.uk/wp-content/uploads/2023/11/MS130-Series-Installation-Guide.pdf
    ("cisco-meraki-ms130-12x", "256c1eb812f6eee5cc2939de1881ed46a4ecf877"): {
        "ports": [
            *({"name": f"Port {i}", "type": "network", "media": "1000base-t"} for i in range(1, 9)),
            *({"name": f"Port {i} (mGig)", "type": "network", "media": "2.5gbase-t"} for i in range(9, 13)),
            *({"name": f"SFP+{i}", "type": "network", "media": "10gbase-x-sfpp"} for i in range(1, 3)),
        ]},
    # 2 個 100G 加 6 個 400G，上游少寫 2 個 400G：https://www.ciscolive.com/c/dam/r/ciscolive/global-event/docs/2025/pdf/BRKDCN-2643.pdf 第 8 頁
    ("cisco-n9348y2c6d-se1u", "6bb586dd38159fd2aebf038f95be88eedc49d99c"): {
        "ports": [
            *({"name": f"mgmt{i}", "media": "10gbase-x-sfpp", "type": "network"} for i in range(0, 2)),
            *({"name": f"Ethernet1/{i}", "media": "25gbase-x-sfp28", "type": "network"} for i in range(1, 49)),
            *({"name": f"Ethernet1/{i}", "media": "100gbase-x-qsfp28", "type": "network"} for i in range(49, 51)),
            *({"name": f"Ethernet1/{i}", "media": "400gbase-x-qsfp112", "type": "network"} for i in range(51, 57)),
            {"name": "con 0", "media": "rj-45", "type": "console"},
            {"name": "usb", "media": "usb-c", "type": "console"},
        ]},
    # 電源是外接變壓器，機身上不是 C14：https://gzhls.at/blob/ldb/d/6/6/4/26cda0e823d8982afbeac75c210617ee41ef.pdf 第 148 頁
    ("cisco-c891f-k9", "a5e5ca3ab52b6bcde546c1e15e46811f3e9773c5"): {
        "power": [{"max_w": 60, "media": "dc-terminal", "name": "PSU0"}]},
    # 電源是外接變壓器，機身上不是 C14：https://cdn.blueally.com/securecloudguard/datasheets/secure-firewall-220-ds.pdf 第 4 頁
    ("cisco-csf220-asa-k9", "dac1629b18a3dd5aebfa1c0749166e3422fc5894"): {
        "power": [{"max_w": 20, "media": "dc-terminal", "name": "PSU"}]},
    # 高 7U（4503-E 同尺寸，上游寫 7U），這一筆上游寫成 3U：Cisco Catalyst 4500 系列資料表的 12.25 吋
    ("cisco-ws-c4503", "6f86b0a53b385632f9ad3a2e74c14dabb1bc93b4"): {"u_height": 7.0},
    # 高 1.75 吋（1U），上游寫成 3U：https://www.commoncriteriaportal.org/files/epfiles/st_vid10692-st.pdf 第 13 頁
    ("cisco-ie-4010-4s24p", "ef179f23ca8c9e563dcc0f1b01db192417a21efc"): {"u_height": 1.0},
    # 高 2U，上游寫成 1U：https://csrc.nist.gov/CSRC/media/projects/cryptographic-module-validation-program/documents/security-policies/140sp3232.pdf 圖 11 到 14
    ("cisco-asa5585-x", "7723c8f40aeb09935fb328779914e35f2c141f19"): {"u_height": 2.0},
    # 高 88 mm、12 顆 3.5 吋硬碟：https://www.synology.com/products/RX1217
    ("synology-rx1217", "fdf1f8e20159389c35951173247c6d3485935f85"): {"u_height": 2.0},
    # 高 132.3 mm、16 顆硬碟，上游寫成 1U：https://www.synology.com/en-us/products/RS4021xs+
    ("synology-rs4021xs-plus", "ad926c7a102dbb6607bdab65ee20a516054b8f19"): {
        "u_height": 3.0, "bays": [*(f"Drive Bay {i}" for i in range(1, 17)), "PSU-1", "PSU-2", "PCIe Slot 1", "PCIe Slot 2"]},
    # 四個 RJ-45，不是 SFP：https://www.synology.com/products/RS822+
    ("synology-rs822-plus", "779956111d3849ba56cf05fd20e7fe05b5442f8c"): {
        "ports": [{"name": f"LAN{i}", "type": "network", "media": "1000base-t"} for i in range(1, 5)]},
    # 16 個埠，上游照抄了 8 埠那一款：https://www.rtpro.yamaha.co.jp/SW/index.html
    ("yamaha-swx2110-16g", "6b370fafe1425f22f5e0a27028a6ca3d5ceb0bcc"): {
        "ports": [{"name": f"port1.{i}", "type": "network", "media": "1000base-t"} for i in range(1, 17)]},
    # 24 個都是 SFP，上游只有第 24 個寫對：https://www.cisco.com/c/en/us/products/collateral/switches/catalyst-3850-series-switches/datasheet_c78-720918.html
    ("cisco-ws-c3850-24s", "65349f569e34e9c81137071aafe34db8714ea5cd"): {
        "ports": [{"name": "GigabitEthernet0/0", "type": "network", "media": "1000base-t"},
                  *({"name": f"GigabitEthernet1/0/{i}", "type": "network", "media": "1000base-x-sfp"} for i in range(1, 25)),
                  {"name": "con0", "type": "console", "media": "rj-45"}]},
    # 掛在牆上、天花板或室外的無線基地台，上游寫成 1U
    ("extreme-networks-ap4020-ww", "fe12f84dc383987478e6ecd67a2c5301c928551c"): {"u_height": 0.0, "shape": "ap"},
    ("lancom-ln-1700", "3a61c08f177fbea3046dd04c794d4a32829ad774"): {"u_height": 0.0, "shape": "ap"},
    ("lancom-ln-1700b", "c530fa22ddb49ca6ed083169edec2cb3cbcd3c41"): {"u_height": 0.0, "shape": "ap"},
    ("lancom-ln-1700ue", "82c294e2b66732c140be3e2126a54ca261e79ead"): {"u_height": 0.0, "shape": "ap"},
    ("lancom-ln-1702", "b799db8292928b565f60ce9abba4869a28494d45"): {"u_height": 0.0, "shape": "ap"},
    ("lancom-ln-1702b", "279e4927bbe1c52ad6cda047f67790f654c581b8"): {"u_height": 0.0, "shape": "ap"},
    ("mikrotik-wap-r-ac", "78fcf98d6a7a068c565738329feba268d62d0ede"): {"u_height": 0.0, "shape": "ap"},
    # 口袋大小的路由器，上游寫成 1U：https://www.gl-inet.com/products/gl-ar150/
    ("gl-inet-gl-ar150", "4263c11af5334f3b6140e94948eef669e45ed4c0"): {"u_height": 0.0, "shape": "desk"},
    # Fortinet：對照 docs.fortinet.com 的 QuickStart Guide（正面與背面圖）與 www.fortinet.com 的規格書。
    # 100D 背面只有一個交流電源插座，沒有 RPS 輸入；201E、600D 有 RPS 輸入（201E 與 200E 同一塊背板）
    ("fortinet-fg-100d", "856daeff6694f776f5b0c4969d97c3f67b870ca9"): {"power": [{"name": "PS1", "media": "iec-60320-c14", "max_w": 63}]},
    ("fortinet-fg-201e", "8f572ba3f7aa885b2e30ed20b492317eaab977a9"): {
        "power": [{"name": "PS1", "media": "iec-60320-c14", "max_w": 110}, {"name": "DC Input for RPS", "media": "dc-terminal", "max_w": 110}]},
    ("fortinet-fg-600d", "61837cbbee620e014adf3b003acbedef4267494d"): {
        "power": [{"name": "PS1", "media": "iec-60320-c14", "max_w": 191}, {"name": "DC Input for RPS", "media": "dc-terminal", "max_w": 191}]},
    # 201F 沒有 WAN 埠；601E 與 600E 一樣是兩個可抽換的電源槽（第二顆選配）
    ("fortinet-fg-201f", "9293f78e90b9a4ace4795b717df7fc38effc8427"): {
        "ports": [*_nics("1000base-t", "ha", "mgmt", "port1-16"), *_nics("1000base-x-sfp", "port17-24"), *_nics("10gbase-x-sfpp", "x1-4"),
                  _CON, {"name": "usbport1", "type": "console", "media": "usb-a"}]},
    ("fortinet-fg-601e", "c6f1ddc695bff68f1e71238bab1c29defaf6e4f1"): {
        "power": [], "bays": [{"name": "PS1", "position": "1"}, {"name": "PS2", "position": "2"}]},
    # 2600F：HA 是 SFP+，port1–16 是 10GE；3300E／3301E：port13–16 是 10GE 的 RJ-45、HA 是 SFP28、QSFP+ 是 port31–34，沒有 port35、36
    ("fortinet-fg-2600f", "37db2835e377af173a80644e7332ae6b4d3fb519"): {
        "ports": [*_nics("1000base-t", "mgmt1", "mgmt2"), *_nics("10gbase-x-sfpp", "ha1", "ha2"), *_nics("10gbase-t", "port1-16"),
                  *_nics("25gbase-x-sfp28", "port17-32"), *_nics("100gbase-x-qsfp28", "port33-36"), _CON]},
    ("fortinet-fg-3300e", "93171520968130545138c32493ae34146c65e4db"): {"ports": _FG3300E},
    ("fortinet-fg-3301e", "72189ccc736851cdb30350eca02c871eb01a464b"): {"ports": _FG3300E},
    # 90D 的兩個 WAN 是 RJ-45；548D-FPOE 的主控台是 USB micro-B；FortiAnalyzer 3100G 沒有 IPMI 埠
    ("fortinet-fg-90d", "e7119f66741e19d397bb2b6bdf5cc4799e4abb02"): {"ports": [*_nics("1000base-t", "port1-14", "wan1", "wan2"), _CON]},
    ("fortinet-fs-548d-fpoe", "f0d391b6e67d5f8306e3fdb1279bb56992fe4013"): {
        "ports": [*_nics("1000base-t", "port1-48"), *_nics("10gbase-x-sfpp", "port49-52"), *_nics("40gbase-x-qsfpp", "port53-54"),
                  *_nics("1000base-t", "mgmt"), {"name": "Console", "type": "console", "media": "usb-micro-b"}]},
    ("fortinet-faz-3100g", "978a7980312084080ee8aba2aff7b15165276562"): {
        "ports": [*_nics("1000base-t", "Ethernet1", "Ethernet2"), *_nics("25gbase-x-sfp28", "Ethernet3", "Ethernet4"),
                  {"name": "Console", "type": "console", "media": "de-9"}]},
    # FortiAP：441K／443K 的兩個 LAN 是 10G；23JK 的 WAN 是 10G，另有一個 pass-through 輸出
    **{(slug, sha): {"ports": [*_nics("10gbase-t", "lan1-poe", "lan2-poe"), *_nics("ieee802.15.1", "radio-1"),
                               *_nics("ieee802.11be", "radio-2", "radio-3", "radio-4"), _CON]}
       for slug, sha in (("fortinet-fap-441k", "d66d48c949928077fa3d02b6ae5a561602396438"), ("fortinet-fap-443k", "a2b890da88d59f47b17a070fb88cff1777a2661b"))},
    ("fortinet-fap-23jk", "9f7fb538ac4730802301d1625fbfae5f91edfba4"): {
        "ports": [*_nics("10gbase-t", "wan-poe-in"), *_nics("1000base-t", "lan1", "lan2", "lan3-pse-out", "pt-in", "pt-out"),
                  *_nics("ieee802.15.1", "radio-1"), *_nics("ieee802.11be", "radio-2", "radio-3", "radio-4"), _CON]},
}
_TOKEN = re.compile(r"^(\d{1,3})x([a-z0-9]+)(?::(.+))?$")


def _ports(col: str, media_of: dict[str, tuple[str, str]] = MEDIA) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    net: list[dict[str, Any]] = []
    con: list[dict[str, Any]] = []
    used: dict[str, int] = {}
    for tok in col.split():
        if tok == "-":
            continue
        m = _TOKEN.match(tok)
        kind = m.group(2) if m else ""
        if not m or (kind not in media_of and kind not in CONSOLE):
            raise ValueError(f"unknown port {tok!r}")
        media, default = media_of.get(kind) or CONSOLE[kind]
        name, n = (m.group(3) or default).replace("_", " "), int(m.group(1))
        if n > 1 and "{}" not in name:
            name += " {}"
        for _ in range(n):
            used[name] = used.get(name, 0) + 1
            (net if kind in media_of else con).append({"name": name.replace("{}", str(used[name])), "type": media})
    names = [p["name"] for p in net + con]
    if len(set(names)) != len(names):
        raise ValueError("duplicate port names")
    return net, con


def _power(col: str, kinds: dict[str, str], name: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for tok in col.split():
        if tok == "-":
            continue
        m = _TOKEN.match(tok)
        if not m or m.group(2) not in kinds:
            raise ValueError(f"unknown power connector {tok!r}")
        for _ in range(int(m.group(1))):
            p: dict[str, Any] = {"name": f"{name} {len(out) + 1}", "type": kinds[m.group(2)]}
            if m.group(3):
                p["maximum_draw"] = int(m.group(3))
            out.append(p)
    return out


def parse_line(line: str) -> list[dict[str, Any]]:
    """一行 → 上游格式的型號定義（交給 device_library.convert）。寫錯丟 ValueError。"""
    col = [c.strip() for c in line.split(" ; ")]
    if len(col) not in (6, 7) or not col[0] or not col[1]:
        raise ValueError("expected 6 or 7 columns")
    net, con = _ports(col[3])
    doc: dict[str, Any] = {"manufacturer": col[0], "u_height": float(col[2]), "interfaces": net, "console-ports": con,
                           "power-ports": _power(col[4], POWER, "PSU"), "power-outlets": _power(col[5], OUTLET, "Outlet")}
    bays: list[str] = []
    for opt in col[6].split() if len(col) == 7 else []:
        k, _, v = opt.partition("=")
        if k == "w":
            doc["weight"], doc["weight_unit"] = float(v), "kg"
        elif k == "watts":
            doc["max_watts"] = int(v)
        elif k == "half":
            doc["is_full_depth"] = False
        elif k == "part":
            doc["part_number"] = v
        elif k == "shape":
            doc["shape"] = v
        elif k == "blades":
            doc["device-bays"] = [{"name": f"Bay {i + 1}"} for i in range(int(v))]
        elif k in _BAYS:
            bays += [_BAYS[k].format(i + 1) for i in range(int(v))]
        else:
            raise ValueError(f"unknown option {opt!r}")
    if not net and not con and "PCIe Slot 1" in bays:                # 只有外殼的機殼：連接埠在使用者自己裝的主機板上
        bays.append(BOARD_BAY)
    if bays:
        doc["module-bays"] = [{"name": b} for b in bays]
    out = []
    for model in (m.strip() for m in col[1].split(",")):
        slug = "jt-" + re.sub(r"[^a-z0-9]+", "-", f"{col[0]} {model.replace('+', ' plus ')}".lower()).strip("-")
        out.append({**doc, "model": model, "slug": slug[:120]})
    return out


#: 一行一個型號的更正（多數是少列、多列或寫錯種類的孔）：(slug, 上游檔案的雜湊) → 更正
PATCH_FILE = EXTRA.with_name("device_model_fixes.txt")


def parse_patches(raw: str) -> dict[tuple[str, str], list[str]]:
    out: dict[tuple[str, str], list[str]] = {}
    for n, line in enumerate(raw.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        slug, sha, *ops = (x.strip() for x in line.split(" ; "))
        if (slug, sha) in out or not ops or not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError(f"line {n}: bad or repeated entry {slug}")
        out[slug, sha] = ops
    return out


PATCHES: dict[tuple[str, str], list[str]] = parse_patches(PATCH_FILE.read_text("utf-8")) if PATCH_FILE.is_file() else {}
#: 原廠公布的耗電：slug → (整台最大耗電, 一顆電源的額定)；上游多半沒寫，跟更正分開放
POWER_FILE = EXTRA.with_name("device_model_power.txt")


def parse_watts(raw: str) -> dict[str, tuple[int | None, int | None]]:
    out: dict[str, tuple[int | None, int | None]] = {}
    for n, line in enumerate(raw.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        slug, *w = (x.strip() for x in line.split(" ; "))
        if slug in out or len(w) != 2 or not all(re.fullmatch(r"-|[1-9]\d{0,5}", x) for x in w) or w == ["-", "-"]:
            raise ValueError(f"line {n}: bad or repeated entry {slug}")
        out[slug] = (None if w[0] == "-" else int(w[0]), None if w[1] == "-" else int(w[1]))
    return out


WATTS: dict[str, tuple[int | None, int | None]] = parse_watts(POWER_FILE.read_text("utf-8")) if POWER_FILE.is_file() else {}


def with_watts(slug: str, data: dict[str, Any]) -> dict[str, Any]:
    """補上耗電；資料本來就有的不動。"""
    top, each = WATTS.get(slug) or (None, None)
    out = dict(data)
    if top and not data.get("watts"):
        out["watts"] = top
    if each and data.get("power"):
        out["power"] = [p if p.get("max_w") else {**p, "max_w": each} for p in data["power"]]
    return out


_LISTS = {"network": "ports", "console": "ports", "rear": "ports", "power": "power", "outlet": "outlets", "bay": "bays"}


def _span(text: str) -> list[str]:
    """`eth{1..4}` → eth1、eth2、eth3、eth4；`{1,3}` 是列舉。"""
    m = re.search(r"\{([^{}]*)\}", text)
    if m is None:
        return [text]
    r = re.fullmatch(r"(\d+)\.\.(\d+)", m[1])
    inner = [str(i) for i in range(int(r[1]), int(r[2]) + 1)] if r else m[1].split(",")
    return [x for i in inner for x in _span(text[:m.start()] + i + text[m.end():])]


def _place(items: list[dict[str, Any]], new: dict[str, Any]) -> None:
    """接在同一組、號碼比它小的那一個後面；沒有同組的放最後。"""
    cut = lambda s: (m[1], int(m[2])) if (m := re.fullmatch(r"(.*?)(\d+)", s)) else (s, -1)  # noqa: E731
    stem, no = cut(new["name"])
    same = [(i, cut(x["name"])[1]) for i, x in enumerate(items) if cut(x["name"])[0] == stem]
    before = [i for i, k in same if k < no]
    items.insert(max(before) + 1 if before else same[0][0] if same else len(items), new)


def patch(ops: list[str], u_height: float, data: dict[str, Any]) -> tuple[float, dict[str, Any], list[str]]:
    """照更正改規格，回 (U 數, data, 沒有作用的更正)。套用第二次結果不變。

    - `u = 2`、`kg = 4.5`、`w = 6500`（原廠寫的整台最大耗電）、`psu = 750`（每顆電源的額定，只補沒寫的）、`shape = box`
    - `- 名稱`：拿掉（連接埠、電源、插座、插槽都找）；`- power 名稱` 只在那一種裡找
    - `~ 名稱 => 種類`：改介面種類（`dc-terminal`、`1000base-x-sfp`…）；種類寫 `console/rj-45` 連類型一起改
    - `> 舊名稱 => 新名稱`：改名
    - `+ 類型 名稱 => 種類`：加上去；類型是 network、console、rear、power、outlet、bay（bay 不寫種類）
    名稱可以寫 `{1..48}` 或 `{1,3,5}` 代表好幾個；依序套用。
    """
    out, idle = {**data}, []
    for k in ("ports", "power", "outlets", "bays"):
        out[k] = [{"name": x} if isinstance(x, str) else dict(x) for x in out.get(k) or []]
    for op in ops:
        did = False
        if m := re.fullmatch(r"(u|kg|w|psu|shape) = (\S+)", op):
            did = True
            if m[1] == "u":
                u_height = float(m[2])
            elif m[1] == "w":
                out["watts"] = int(m[2])
            elif m[1] == "psu":
                out["power"] = [p if p.get("max_w") else {**p, "max_w": int(m[2])} for p in out["power"]]
            else:
                out["weight_kg" if m[1] == "kg" else "shape"] = float(m[2]) if m[1] == "kg" else m[2]
        elif m := re.fullmatch(r"([-~>+]) (?:(network|console|rear|power|outlet|bay) )?(.+?)(?: => (.+))?", op):
            kinds, to = [_LISTS[m[2]]] if m[2] else ["ports", "power", "outlets", "bays"], m[4]
            if (not m[2] or bool(to) == (m[2] == "bay")) if m[1] == "+" else (m[1] in "~>") != bool(to):
                raise ValueError(f"cannot read {op!r}")
            renamed = _span(to) if to and m[1] == ">" else []
            for i, name in enumerate(_span(m[3])):
                if m[1] == "+":
                    items = out[kinds[0]]
                    if any(x["name"] == name and x.get("media") == to for x in items):
                        continue
                    _place(items, {"name": name} if m[2] == "bay" else {"name": name, "media": to} if m[2] in ("power", "outlet") else {"name": name, "type": m[2], "media": to})
                    did = True
                    continue
                for k in kinds:
                    hit = [x for x in out[k] if x["name"] == name and (m[2] not in ("network", "console", "rear") or x.get("type") == m[2])]
                    if m[1] == "-":
                        out[k] = [x for x in out[k] if not any(x is h for h in hit)]
                    for x in hit:
                        if m[1] == ">":
                            x["name"] = renamed[i]
                        elif m[1] == "~" and to:
                            kind, _, media = to.rpartition("/")
                            x["media"] = media
                            if kind:
                                x["type"] = kind
                    did = did or bool(hit)
        else:
            raise ValueError(f"cannot read {op!r}")
        if not did:
            idle.append(op)
    out["bays"] = device_bays.parse(out["bays"])
    return u_height, {k: v for k, v in out.items() if v or k in data}, idle


def digest(raw: bytes) -> str:
    """型號檔與更正表任一個改了就不同。"""
    return hashlib.sha256(raw + repr(FIXES).encode() + repr(PATCHES).encode() + repr(WATTS).encode()).hexdigest()[:16]


_REVISION = re.compile(rb"^# revision: (\d{4}-\d{2}-\d{2})\.(\d{1,3}) ([0-9a-f]{16})$", re.M)


def checksum(raw: bytes) -> str:
    """版本那一行以外的內容；下載不完整或改了忘記換版本都看得出來。"""
    return hashlib.sha256(_REVISION.sub(b"", raw)).hexdigest()[:16]


def revision(raw: bytes) -> tuple[str, int] | None:
    """型號檔的版本（日期、當天第幾次）。沒寫、或跟內容對不上就是 None。"""
    m = _REVISION.search(raw)
    if m is None or m[3].decode() != checksum(raw):
        return None
    return m[1].decode(), int(m[2])


def stamp(raw: bytes, day: str) -> bytes:
    """改過型號檔之後換上新版本（CLI 的 stamp）。內容沒變就不動。"""
    if revision(raw):
        return raw
    m = _REVISION.search(raw)
    n = int(m[2]) + 1 if m and m[1].decode() == day else 1
    line = f"# revision: {day}.{n} ".encode()
    body = raw if m else b"# revision: 2000-01-01.1 " + b"0" * 16 + b"\n" + raw
    return _REVISION.sub(line + checksum(body).encode(), body, count=1)


#: 1.0.38 以前不認得的埠種類，只能寫在 `#+` 行：那些版本讀到不認得的代碼會整份清單都不收，`#` 開頭則當註解略過
LATER_MEDIA = {"n": ("ieee802.11n", "wlan{}")}


def parse(raw: str) -> list[dict[str, Any]]:
    """`#+ 廠牌 ; 型號[, 型號…] ; 連接埠` 是補充行：幫前面已經寫過的型號加上舊版不認得的埠。"""
    docs: list[dict[str, Any]] = []
    for i, line in enumerate(raw.splitlines(), 1):
        if not line.strip() or (line.startswith("#") and not line.startswith("#+ ")):
            continue
        try:
            if line.startswith("#+ "):
                maker, models, ports = (c.strip() for c in line[3:].split(" ; "))
                for model in (m.strip() for m in models.split(",")):
                    doc = next((d for d in docs if (d["manufacturer"], d["model"]) == (maker, model)), None)
                    if doc is None:
                        raise ValueError(f"{maker} {model} is not listed above")
                    doc["interfaces"] = [*doc["interfaces"], *_ports(ports, LATER_MEDIA)[0]]
            else:
                docs += parse_line(line)
        except ValueError as exc:
            raise ValueError(f"line {i}: {exc}") from exc
    return docs
