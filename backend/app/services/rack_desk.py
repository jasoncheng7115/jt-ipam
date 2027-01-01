"""辦公桌（kind＝desk）的外觀：桌面、橫樑、桌腳、走線槽與手控器。

只有圖形，單位 mm，原點是桌面左上角（y 往下）。`desk_shapes` 與前端 `utils/deskFrame.ts` 的
`deskShapes` 是同一份算式：畫面、匯出、接線圖用前端那份，對外嵌入的 SVG 用這份；兩邊都跟
`frontend/src/utils/__tests__/deskShapes.json` 比對（tests/test_rack_desk.py、deskFrame.test.ts）。

尺寸取市售升降桌與固定腳辦公桌規格表上常見的值：桌面 25mm、三節式升降柱外管 80×50（由下往上
一節比一節細）、橫樑 60mm、腳座離地含輪子 80mm（沒有輪子時是 10mm 的調整墊）、固定腳 50×50 方管。升降桌改高度時外管長度不變，
內管與中管一起伸出來。
"""
from __future__ import annotations

from typing import Any

DESK_BEAM_MM = 62.0
DESK_FOOT_MM = 30.0
DESK_CASTOR_MM = 50.0
#: 沒有輪子時腳座下面的調整墊
DESK_PAD_MM = 10.0
#: 升降柱最下面那一節（外管）的長度；上面兩節平均分配剩下的高度
DESK_TUBE_MM = 390.0
#: 三節由下往上的寬度
DESK_TUBE_W_MM = (82.0, 72.0, 62.0)
DESK_LEG_MM = 50.0

FLOOR_COLOR = "#aab1ba"
DARK, DARK_LINE, KEYS, DISPLAY = "#1d1f23", "#4a4e55", "#8b919a", "#7fd6ff"


def desk_shapes(w: float, h: float, t: float, legs: str | None, c: dict[str, str],
                face: str = "front", casters: bool = False) -> list[dict[str, Any]]:
    """寬 w、桌面離地 h、桌面厚 t 的辦公桌，由後往前排的方塊：{k, x, y, w, h, r, fill, line}。"""
    out: list[dict[str, Any]] = []

    def box(k: str, x: float, y: float, bw: float, bh: float, fill: str, line: str | None = None, r: float = 0.0) -> None:
        if bw > 0 and bh > 0:
            out.append({"k": k, "x": x, "y": y, "w": bw, "h": bh, "r": r, "fill": fill, "line": line})

    frame, shade, line = c["frame"], c["shade"], c["line"]
    rear = face == "rear"
    lift = legs == "adjustable"
    mid = min(max(w * 0.15, 110.0), 230.0)               # 升降柱中心離桌邊多遠
    under = DESK_CASTOR_MM if casters else DESK_PAD_MM   # 腳座下面多高：輪子或調整墊
    box("desk-floor", 0, h, w, 3, FLOOR_COLOR)

    def wheel(cx: float) -> None:
        box("desk-wheel", cx - 24, h - 46, 48, 46, DARK, DARK_LINE, 23)
        box("desk-wheel", cx - 9, h - 32, 18, 18, KEYS, None, 9)

    if lift:
        foot = h - under - DESK_FOOT_MM         # 腳座的上緣
        beam = t + DESK_BEAM_MM
        room = foot - beam
        tube = min(DESK_TUBE_MM, room)
        slide = (room - tube) / 2                        # 中管、內管各露出多少
        if rear:
            box("desk-cable", w - mid - 62, beam, 9, h - beam, DARK)
        for cx in (mid, w - mid):
            for bw, y, bh in ((DESK_TUBE_W_MM[2], t, DESK_BEAM_MM + slide),
                              (DESK_TUBE_W_MM[1], beam + slide, slide),
                              (DESK_TUBE_W_MM[0], foot - tube, tube)):
                if bh <= 0:
                    continue
                box("desk-tube", cx - bw / 2, y, bw, bh, frame, line)
                box("desk-shade", cx + bw / 2 - 14, y, 12, bh, shade)
                if y > t:
                    box("desk-collar", cx - bw / 2, y, bw, 7, shade, line)
            if casters:
                wheel(cx)
            else:
                for x in (cx - 42, cx + 20):
                    box("desk-glide", x, h - under - 1, 22, under + 1, DARK)
            box("desk-foot", cx - 50, foot, 100, DESK_FOOT_MM, frame, line, 7)
            box("desk-shade", cx - 44, h - under - 9, 88, 6, shade)
        box("desk-plate", mid - 96, t, w - 2 * mid + 192, 16, frame, line)
        x0, x1 = mid - 50, w - mid + 50
    else:
        beam = t + 50.0
        for x in (24.0, w - 24 - DESK_LEG_MM):
            end = DESK_CASTOR_MM - 6 if casters else 12.0    # 桌腳離地：輪子或腳墊
            if casters:
                wheel(x + DESK_LEG_MM / 2)
            else:
                box("desk-glide", x + 8, h - 12, DESK_LEG_MM - 16, 12, DARK)
            box("desk-leg", x, t, DESK_LEG_MM, h - t - end, frame, line)
            box("desk-shade", x + DESK_LEG_MM - 12, t, 10, h - t - end, shade)
        if rear:
            box("desk-cable", w - 24 - DESK_LEG_MM - 20, beam, 9, h - beam, DARK)
        x0, x1 = 24 + DESK_LEG_MM, w - 24 - DESK_LEG_MM
    box("desk-beam", x0, t, x1 - x0, beam - t, frame, line)
    box("desk-shade", x0 + 2, beam - 11, x1 - x0 - 4, 9, shade)
    if lift:
        for cx in (x0 + 74, x1 - 74):
            box("desk-bolt", cx - 7, t + 22, 14, 14, DARK, None, 7)
    if rear:
        # 走線槽掛在橫樑下面：兩個吊架、一條露出來的線、一排長孔的槽
        # 升降桌的控制盒在兩支柱子之間的左邊，槽從它右邊開始
        tx = mid + 200 if lift else w * 0.22
        tw = (w - mid - 84 if lift else w * 0.78) - tx
        for x in (tx + 30, tx + tw - 42):
            box("desk-hanger", x, beam, 12, 24, shade, line)
        box("desk-cable", tx + 8, beam + 10, tw - 16, 14, DARK, None, 5)
        box("desk-tray", tx, beam + 20, tw, 62, frame, line, 4)
        n = int((tw - 24) // 46)
        for i in range(n):
            for y in (34, 56):
                box("desk-slot", tx + tw / 2 + (i - n / 2) * 46 + 8, beam + y, 30, 12, shade, line, 6)
        if lift:
            box("desk-box", mid + 54, beam, 128, 34, DARK, DARK_LINE, 4)
    box("desk-top", 0, 0, w, t, c["wood"], c["rim"], 3)
    for i, y in enumerate((0.34, 0.56, 0.76)):
        box("desk-grain", 6 + w * 0.07 * i, t * y, w * (0.9 - 0.13 * i) - 12, 1.4, c["grain"])
    box("desk-edge", 2, t - 4, w - 4, 3, c["rim"])
    if lift and not rear:
        # 手控器在右邊前緣：螢幕＋四顆按鍵
        x = w - 200
        box("desk-control", x, t, 148, 30, DARK, DARK_LINE, 8)
        box("desk-display", x + 14, t + 9, 34, 12, DISPLAY, None, 2)
        for i in range(4):
            box("desk-key", x + 62 + i * 19, t + 10, 11, 11, KEYS, None, 5.5)
    return out
