"""主機板的背板（I/O 擋板）：組裝的主機，機殼型號只有外殼，網路孔在主機板上。

做法是「挑一個常見的樣子，再改成跟手上那張一樣」：`resources/board_panels.txt` 是幾十種通用的排列；使用者改過的存成站台自己的一種卡。
背板當成機殼的一個插槽（`mb`），安裝、更換、埠的沿用、線跟著走，全部走擴充卡那一套（device_cards）。

一塊背板是一串零件 `{"k": 種類, "x": 左, "y": 上}`，單位 mm、左上角原點、主機板平放在下面；插孔另有 `n`（埠名）、`m`（介面）。
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

FILE = Path(__file__).resolve().parent.parent / "resources" / "board_panels.txt"
#: ATX 規範的背板開口
W, H = 158.75, 44.45
#: 零件的寬高（mm）。改了要一起改 frontend/src/faceplate/board.ts 的 BOARD_SIZE（測試會比對）
SIZE: dict[str, tuple[float, float]] = {
    "rj": (15.6, 13), "sfp": (15, 10), "qsfp": (18.6, 10), "com": (26, 9.4), "ps2": (13, 13), "usb": (14, 6.4), "usb2": (14, 13.6), "usbc": (9, 3.6),
    "hdmi": (15, 5.8), "dp": (16, 5.8), "vga": (26, 9.4), "dvi": (32, 9.4), "audio1": (8, 8), "audio3": (9, 28), "audio5": (19, 28), "wifi": (9, 24), "btn": (6, 6),
    "mdp": (9, 5.6), "esata": (14, 6), "lpt": (53, 9.4), "audio2": (8, 18), "spdif": (8, 8), "dc": (9, 9), "rjc": (15.6, 13),
    "fw": (13, 6.4), "coax": (9, 9),
}
#: 這幾種是連接埠（會建立成裝置的埠），其餘只是畫出來
SOCKETS = ("rj", "sfp", "qsfp", "com", "rjc")
GROUPS = ("desktop", "itx", "workstation", "server", "industrial")
MEDIA: dict[str, dict[str, str]] = {
    "rj": {"1": "1000base-t", "2.5": "2.5gbase-t", "5": "5gbase-t", "10": "10gbase-t", "0.1": "100base-tx"},      # 第一個是新加的孔預設的
    "sfp": {"1": "1000base-x-sfp", "10": "10gbase-x-sfpp", "25": "25gbase-x-sfp28"},
    "qsfp": {"40": "40gbase-x-qsfpp", "100": "100gbase-x-qsfp28"},
    "com": {"": "de-9"},
    "rjc": {"": "rj-45"},      # RJ45 形狀的序列主控台孔，不是網路孔
}
MAX_PARTS, MAX_PORTS = 60, 24
_TOKEN = re.compile(r"(rjc|rj|sfp|qsfp|com)([\d.]*):([A-Za-z0-9+_-]+)|([a-z]+\d?)")
_PAD, _GAP, _BESIDE = 4.0, 7.0, 1.5


def _row_width(row: list[dict[str, Any]]) -> float:
    return sum(SIZE[p["k"]][0] for p in row) + _BESIDE * (len(row) - 1)


def _columns(text: str) -> list[dict[str, Any]]:
    """一欄一欄的描述 → 每個零件的位置：欄與欄平均分開，同一欄靠主機板那一側往上疊。

    欄的後面寫 `@mm` 就從那裡開始（照實機量的）；要寫就每一欄都寫。同一層左右並排的用 `&` 連起來。
    """
    cols: list[list[list[dict[str, Any]]]] = []
    lefts: list[float] = []
    for col in text.split():
        col, _, left = col.partition("@")
        lefts += [float(left)] if left else []
        rows: list[list[dict[str, Any]]] = []
        for row in col.split("/"):
            rows.append([])
            for tok in row.split("&"):
                m = _TOKEN.fullmatch(tok)
                if not m or (m[4] and (m[4] not in SIZE or m[4] in SOCKETS)) or (m[1] and m[2] not in MEDIA[m[1]]):
                    raise ValueError(f"unknown part {tok!r}")
                rows[-1].append({"k": m[4]} if m[4] else {"k": m[1], "n": m[3].replace("_", " "), "m": MEDIA[m[1]][m[2]]})
        cols.append(rows)
    wide = [max(_row_width(r) for r in c) for c in cols]
    gap = min(_GAP, (W - 2 * _PAD - sum(wide)) / max(1, len(cols) - 1))
    if lefts and (len(lefts) != len(cols) or any(b < a + w - 0.5 for a, b, w in zip(lefts, lefts[1:], wide, strict=False))):
        raise ValueError(f"columns out of place: {text}")
    if gap < 0.8 and not lefts:
        raise ValueError(f"too wide: {text}")
    out: list[dict[str, Any]] = []
    x = _PAD
    for i, (c, w) in enumerate(zip(cols, wide, strict=True)):
        x = lefts[i] if lefts else x
        high = [max(SIZE[p["k"]][1] for p in r) for r in c]
        tall = sum(high)
        between = min(3.0, (H - 4 - tall) / max(1, len(c) - 1))
        if between < 0.6:
            raise ValueError(f"too tall: {text}")
        y = H - 2.5 - tall - between * (len(c) - 1)
        for r, rh in zip(c, high, strict=True):
            left = x + (w - _row_width(r)) / 2
            for p in r:
                pw, ph = SIZE[p["k"]]
                out.append({"k": p["k"], "x": round(left, 1), "y": round(y + (rh - ph), 1), **{k: p[k] for k in ("n", "m") if k in p}})
                left += pw + _BESIDE
            y += rh + between
        x += w + gap
    return out


def parse(raw: str) -> dict[str, dict[str, Any]]:
    """範本檔 → {代號: {group, name, panel}}。寫錯就丟 ValueError，測試會抓到。"""
    out: dict[str, dict[str, Any]] = {}
    for n, line in enumerate(raw.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cells = [c.strip() for c in line.split(" ; ")]
        if len(cells) != 4 or cells[0] in out or cells[1] not in GROUPS:
            raise ValueError(f"line {n}: bad or repeated entry {cells[0]}")
        panel = _columns(cells[3])
        if error := problem(panel):
            raise ValueError(f"line {n}: {error}")
        out[cells[0]] = {"group": cells[1], "name": cells[2], "panel": panel}
    return out


def problem(panel: list[dict[str, Any]]) -> str | None:
    """這塊背板哪裡不對（代碼）；沒問題回 None。"""
    names = [p["n"] for p in panel if p["k"] in SOCKETS]
    if len(panel) > MAX_PARTS or len(names) > MAX_PORTS:
        return "board_too_many"
    if len({n.strip().lower() for n in names}) != len(names):
        return "board_port_repeated"
    for p in panel:
        w, h = SIZE[p["k"]]
        if not (-0.1 <= p["x"] <= W - w + 0.1 and -0.1 <= p["y"] <= H - h + 0.1):
            return "board_out_of_plate"
    return None


def clean(panel: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """存進資料庫的樣子：只留該有的欄位，座標到 0.1 mm。零件的順序就是第幾孔。"""
    out = []
    for p in panel:
        one: dict[str, Any] = {"k": p["k"], "x": round(float(p["x"]), 1), "y": round(float(p["y"]), 1)}
        if p["k"] in SOCKETS:
            one |= {"n": str(p["n"]).strip(), "m": p.get("m") or next(iter(MEDIA[p["k"]].values()))}
        out.append(one)
    return out


def ports_of(panel: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """背板上的連接埠，照零件的順序就是第幾孔。"""
    return [{"name": p["n"], "type": "console" if p["k"] in ("com", "rjc") else "network", "media": p["m"]} for p in panel if p["k"] in SOCKETS]


def custom_key(name: str, panel: list[dict[str, Any]]) -> str:
    """同名、同一種排列的共用一筆。"""
    return "custom:mb:" + hashlib.sha256(json.dumps([name, panel], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]


def _index(raw: str) -> dict[str, tuple[str, str, str]]:
    """範本檔 → {代號: (用途, 名稱, 排列)}。有幾千片，排列等要畫的時候才算（全部算一次要好幾秒）。"""
    rows = (line.split(" ; ", 3) for line in raw.splitlines() if line.strip() and not line.startswith("#"))
    return {k.strip(): (group.strip(), name.strip(), text.strip()) for k, group, name, text in rows}


BOARDS = _index(FILE.read_text("utf-8"))


@lru_cache(maxsize=512)
def panel_of(key: str) -> list[dict[str, Any]]:
    """內建的一片主機板的背板。回傳的是共用的，不要改它。"""
    return _columns(BOARDS[key][2])
