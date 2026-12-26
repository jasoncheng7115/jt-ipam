"""我們自己補的型號：常見、但社群型號庫沒有的廠牌與型號（`app/resources/device_models_extra.txt`）。

一行一個型號（同規格的可以用逗號列好幾個），六到七欄，用「 ; 」分開：

    廠牌 ; 型號[, 型號…] ; U 數 ; 連接埠 ; 電源 ; 插座 ; 其他

- 連接埠：`數量x種類:名稱`，用空格分開。名稱裡的 `{}` 是編號（同名的接著編），`_` 是空格；沒寫名稱用預設的。
  種類見 `MEDIA`；`con`、`de9`、`usbc`、`usbmini`、`usbmicro` 是主控台埠。
- 電源與插座：`2xc14:750`（冒號後面是最大瓦數，可省）、`1xdc`；沒有的寫 `-`。
- 其他：`w=4.5`（公斤）、`half`（半深）、`part=料號`、`shape=nas`（0U 的外形），
  以及畫圖用的 `drives=12`、`pcie=3`、`cards=8`、`fans=4`、`psus=2`、`blades=16`。
- 開頭是 `#` 的是註解：每一段寫資料來源（原廠規格頁）。

規格一律照原廠公開的規格頁，查不到的不寫。上游日後有同一個型號時以上游為準。
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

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
         "cee16": "iec-60309-2p-e-6h", "cee32": "iec-60309-2p-e-6h"}
OUTLET = {"c13": "iec-60320-c13", "c19": "iec-60320-c19", "n515r": "nema-5-15r", "n520r": "nema-5-20r", "l630r": "nema-l6-30r"}
_BAYS = {"drives": "Drive Bay {}", "pcie": "PCIe Slot {}", "cards": "Slot {}", "fans": "Fan {}", "psus": "PSU {}"}
_TOKEN = re.compile(r"^(\d{1,3})x([a-z0-9]+)(?::(.+))?$")


def _ports(col: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    net: list[dict[str, Any]] = []
    con: list[dict[str, Any]] = []
    used: dict[str, int] = {}
    for tok in col.split():
        if tok == "-":
            continue
        m = _TOKEN.match(tok)
        kind = m.group(2) if m else ""
        if not m or (kind not in MEDIA and kind not in CONSOLE):
            raise ValueError(f"unknown port {tok!r}")
        media, default = MEDIA.get(kind) or CONSOLE[kind]
        name, n = (m.group(3) or default).replace("_", " "), int(m.group(1))
        if n > 1 and "{}" not in name:
            name += " {}"
        for _ in range(n):
            used[name] = used.get(name, 0) + 1
            (net if kind in MEDIA else con).append({"name": name.replace("{}", str(used[name])), "type": media})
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
    if bays:
        doc["module-bays"] = [{"name": b} for b in bays]
    out = []
    for model in (m.strip() for m in col[1].split(",")):
        slug = "jt-" + re.sub(r"[^a-z0-9]+", "-", f"{col[0]} {model.replace('+', ' plus ')}".lower()).strip("-")
        out.append({**doc, "model": model, "slug": slug[:120]})
    return out


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()[:16]


def parse(raw: str) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    for i, line in enumerate(raw.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        try:
            docs += parse_line(line)
        except ValueError as exc:
            raise ValueError(f"line {i}: {exc}") from exc
    return docs
