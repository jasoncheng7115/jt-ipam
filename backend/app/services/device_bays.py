"""裝置的擴充槽與卡片型號（擴充卡）：上游的寫法 → 我們存的樣子。

一個槽存成 `{key, name, kind, position, side, height}`，後三項上游有寫才有（不猜）：
- `key`：這台裝置裡不重複的代號，從位置整理出來（`PCIe-1`、`PCIE1` → `pcie1`）。之後裝卡與畫圖都用它指名是哪一槽。
- `kind`：pcie／ocp（含 NDC、LOM）／boss／uplink（交換器的上行模組）／od（5.25 吋外接槽）／fd（3.5 吋外接槽）／mb（機殼上主機板背板的開口）／psu／other。
- `position`：上游原文，連接埠名稱範本的 `{module}` 要填它。
"""
from __future__ import annotations

import re
from typing import Any

KINDS = ("pcie", "ocp", "boss", "uplink", "od", "fd", "mb", "psu", "other")
MAX_BAYS = 1000

# 記憶卡、記憶體、處理器不是外觀看得到的插槽
_NOT_BAY = re.compile(r"(?:micro)?\s*sd\b|dimm|cpu|memory|ram\b", re.I)
_FAN = re.compile(r"fan|^(?:\d+/)?ft\d|^f\d$|cooling|blower", re.I)
# 電源的判斷跟前端畫圖用的同一套（frontend/src/faceplate/auto.ts 的 bayKind）
_PSU = re.compile(r"^(psu|psm|pem|ps[-# ]?[\dabc]|pwr|power(?! tray)|pm ?\d|ps\d|piu|pdm\d)|^\d+/(?:pt\d-)?p[sm][-\d]", re.I)
_BAY_KIND: list[tuple[str, re.Pattern[str]]] = [
    ("mb", re.compile(r"^motherboard\b", re.I)),
    ("boss", re.compile(r"\bboss", re.I)),
    ("ocp", re.compile(r"\bocp|flex(?:ible)?lom|\ba?lom\b|\br?ndc\b|^[as]iom\b", re.I)),
    ("pcie", re.compile(r"pci", re.I)),
    ("uplink", re.compile(r"network module|uplink|^vim\b|(?:expansion|extension) module", re.I)),
    ("od", re.compile(r"^(?:external )?5\.25", re.I)),
    ("fd", re.compile(r"^external 3\.5", re.I)),
]
#: 位置前面這些字只是種類的別稱，拿掉之後才是第幾槽。`pcie` 由 pci＋e 比對，不另外列：同一段字有兩種拆法，回溯會倍增
_PREFIX = re.compile(r"^(?:psu|psm|pem|pwr|powersupply|power|ps|pm|pci|e|ocp|flexiblelom|flexlom|alom|lom|rndc|ndc|aiom|siom|boss"
                     r"|networkmodule|uplink|vim|expansionmodule|extensionmodule|module|slot|bay)+(?=[a-z]?\d|[a-z]?$)")
_GEN = re.compile(r"gen ?\d", re.I)                     # PCIe-Gen3-2 是第二槽，不是 32
_HEIGHT = re.compile(r"\b(?:(fh|full[- ]?height)|(lp|low[- ]?profile))\b", re.I)
_SIDE = re.compile(r"\b(front|rear)\b", re.I)
_LANES = re.compile(r"\bx\d+\b|\(.*?\)", re.I)
_TAIL = re.compile(r"(?:slot|pci-?e?(?![a-z])|psu|ocp|ndc|lom|#)[ _#-]*([a-z]?\d\w*|[a-z]\b)|(\w+)$", re.I)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def _kind(name: str) -> str:
    if _FAN.search(name) or re.search(r"nvme", name, re.I):
        return "other"
    if _PSU.search(name):
        return "psu"
    return next((k for k, r in _BAY_KIND if r.search(name)), "other")


def _key(name: str, kind: str, position: str) -> str:
    if kind == "other":                       # 風扇、磁碟、線卡：上游的位置常常重複（FAN 1 與模組都寫 1），用名稱
        return _norm(name)
    if not position:
        m = _TAIL.search(_LANES.sub("", _GEN.sub("", _HEIGHT.sub("", name))).strip(" -"))
        position = (m.group(1) or m.group(2)) if m else ""
    return kind + _PREFIX.sub("", _norm(_GEN.sub("", position)))


def parse(raw: Any) -> list[dict[str, Any]]:
    """插槽清單。收上游的 module-bays、舊格式的名稱清單，以及已經整理過的（原樣留著）。"""
    out: list[dict[str, Any]] = []
    used: set[str] = set()
    for x in (raw if isinstance(raw, list) else [])[:MAX_BAYS]:
        x = {"name": x} if isinstance(x, str) else x
        if not isinstance(x, dict):
            continue
        name = str(x.get("name") or "").strip()[:64]
        if not name or _NOT_BAY.match(name):
            continue
        position = str(x.get("position") or "").strip()[:32]
        kind = x["kind"] if x.get("kind") in KINDS else _kind(name)
        if kind == "other" and (now := _kind(name)) in ("od", "fd"):       # 還沒有這兩種的時候存的：代號也重取（那時裝不了東西，沒有人記著）
            kind, x = now, {**x, "key": None}
        stem = str(x.get("key") or _key(name, kind, position) or kind)[:28]
        key, n = stem, 1
        while key in used:
            n += 1
            key = f"{stem}-{n}"
        used.add(key)
        b: dict[str, Any] = {"key": key, "name": name, "kind": kind}
        if position:
            b["position"] = position
        if x.get("side") in ("front", "rear"):
            b["side"] = x["side"]
        elif s := _SIDE.search(name):
            b["side"] = s.group(1).lower()
        if x.get("height") in ("fh", "lp"):
            b["height"] = x["height"]
        elif kind == "pcie" and (h := _HEIGHT.search(f"{name} {position}")):
            b["height"] = "fh" if h.group(1) else "lp"
        out.append(b)
    return out


def power_of(comp: dict[str, Any] | None) -> list[dict[str, Any]]:
    """這個型號的電源埠：規格有列就照規格；沒列、但有電源插槽（可抽換的電源）就一槽一個。"""
    comp = comp or {}
    if comp.get("power"):
        return list(comp["power"])
    return [{"name": b["name"]} for b in parse(comp.get("bays")) if b["kind"] == "psu"]


# ───────────────────────── 卡片型號（上游的 module-types） ─────────────────────────

_LINK = re.compile(r"!?\[([^\]]*)\]\s*\([^)]*\)|https?://\S+")
_PSU_CARD = re.compile(r"power supply|\bpsu\b|\bpwr\b", re.I)
_CARD_KIND: list[tuple[str, re.Pattern[str]]] = [
    ("boss", re.compile(r"\bboss\b", re.I)),
    ("ocp", re.compile(r"\bocp|flex(?:ible)?lom|\ba?lom\b|\br?ndc\b|\d+flr\b|\br-?nic\b|network daughter|\b[as]iom\b|(?:advanced|super) i/o module|\baoc-[am]", re.I)),
    ("uplink", re.compile(r"\bnm-|network module|uplink module|-vim-", re.I)),
    ("pcie", re.compile(r"pci[- ]?e|pci express|\bpcie?\b|\baoc-|\bnic\b|netxtreme|connectx|\bhba\b|smart array", re.I)),
]
#: 路由器的介面卡（SPA、MPA、MDA）與工業交換器的模組不是 PCIe 卡
_LINE_CARD = re.compile(r"(?:shared|modular) port|media dependent|\b(?:spa|mpa|a9k)-|^ruggedcom", re.I)
#: 只賣網路卡、說明常常只寫 Datasheet 的廠牌
_NIC_MAKERS = {"10gtek", "broadcom corporation", "chelsio communications", "emulex", "intel", "mellanox", "nvidia", "qlogic"}
#: 名稱只寫 Adapter 的網路卡（HPE Ethernet 10Gb 2-port 530T Adapter）；光纖面板、電源轉接也叫 Adapter
_NIC = re.compile(r"^(?!.*(?:\bkit\b|power|\bto\b)).*\badapt(?:e?r)\b", re.I)


def _card_kind(doc: dict[str, Any], text: str) -> str:
    profile = str(doc.get("profile") or "")
    if profile in ("Transceiver", "Fan", "CPU", "Memory", "Hard disk"):
        return "other"
    nets = bool(doc.get("interfaces"))
    if profile == "Power supply" or (not nets and (doc.get("power-ports") or (_PSU_CARD.search(text) and not _FAN.search(text)))):
        return "psu"
    maker = str(doc.get("manufacturer") or "").strip().lower()
    if doc.get("front-ports") or doc.get("rear-ports") or _LINE_CARD.search(f"{maker} {text}"):
        return "other"
    kind = next((k for k, r in _CARD_KIND if r.search(text)), None)
    return kind or ("pcie" if profile in ("Expansion card", "GPU") or (nets and (maker in _NIC_MAKERS or _NIC.search(text))) else "other")


def convert_module(doc: Any) -> dict[str, Any]:
    """上游的一份卡片定義 → 我們存的樣子。名稱裡的 `{vc_position}`、`{module}` 保留，裝上去時才知道要填什麼。"""
    from app.services import device_library as lib
    if not isinstance(doc, dict):
        raise ValueError("not a mapping")
    maker, model = (str(doc.get(k) or "").strip() for k in ("manufacturer", "model"))
    if not maker or not model:
        raise ValueError("manufacturer and model are required")
    maker = lib.maker_name(maker)
    ports, power = lib.ports_of(doc, plain=False)
    note = _LINK.sub(lambda m: m.group(1) or "", str(doc.get("description") or doc.get("comments") or ""))
    data: dict[str, Any] = {"ports": ports, "power": power}
    if note := " ".join(note.split())[:200]:
        data["description"] = note
    if w := lib.weight_of(doc):
        data["weight_kg"] = w
    if doc.get("airflow"):
        data["airflow"] = str(doc["airflow"])[:32]
    if doc.get("profile"):
        data["profile"] = str(doc["profile"])[:32]
    slug = re.sub(r"[^a-z0-9]+", "-", f"{maker} {model}".replace("+", " plus ").lower()).strip("-")
    return {"slug": slug[:160], "manufacturer": maker[:128], "model": model[:255],
            "part_number": str(doc.get("part_number") or "").strip()[:128] or None,
            "kind": _card_kind(doc, f"{model} {note}"), "data": data}
