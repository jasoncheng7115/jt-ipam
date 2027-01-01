/**
 * 辦公桌（kind＝desk）的外觀：桌面、橫樑、桌腳、走線槽與手控器。
 *
 * 只有圖形，單位 mm，原點是桌面左上角（y 往下）。畫面、匯出與接線圖用這份；對外嵌入的 SVG 是後端
 * `services/rack_desk.py` 的同一份算式，兩邊都跟 `__tests__/deskShapes.json` 比對。改尺寸兩邊一起改。
 * 升降桌改高度時外管長度不變，內管與中管一起伸出來。
 */
export interface DeskShape { k: string; x: number; y: number; w: number; h: number; r: number; fill: string; line: string | null }

export const DESK_BEAM_MM = 62, DESK_FOOT_MM = 30, DESK_CASTOR_MM = 50, /** 沒有輪子時腳座下面的調整墊 */ DESK_PAD_MM = 10;
/** 升降柱最下面那一節（外管）的長度；上面兩節平均分配剩下的高度 */
export const DESK_TUBE_MM = 390;
const TUBE_W = [82, 72, 62], LEG = 50;
const FLOOR = "#aab1ba", DARK = "#1d1f23", DARK_LINE = "#4a4e55", KEYS = "#8b919a", DISPLAY = "#7fd6ff";

/** 寬 w、桌面離地 h、桌面厚 t 的辦公桌，由後往前排的方塊 */
export function deskShapes(w: number, h: number, t: number, legs: string | null | undefined, c: Record<string, string>, face: "front" | "rear" = "front", casters = false): DeskShape[] {
  const out: DeskShape[] = [];
  const box = (k: string, x: number, y: number, bw: number, bh: number, fill: string, line: string | null = null, r = 0) => { if (bw > 0 && bh > 0) out.push({ k, x, y, w: bw, h: bh, r, fill, line }); };
  const { frame, shade, line } = c, rear = face === "rear", lift = legs === "adjustable";
  const mid = Math.min(Math.max(w * 0.15, 110), 230);             // 升降柱中心離桌邊多遠
  const under = casters ? DESK_CASTOR_MM : DESK_PAD_MM;             // 腳座下面多高：輪子或調整墊
  const wheel = (cx: number) => { box("desk-wheel", cx - 24, h - 46, 48, 46, DARK, DARK_LINE, 23); box("desk-wheel", cx - 9, h - 32, 18, 18, KEYS, null, 9); };
  let beam: number, x0: number, x1: number;
  box("desk-floor", 0, h, w, 3, FLOOR);
  if (lift) {
    const foot = h - under - DESK_FOOT_MM;               // 腳座的上緣
    beam = t + DESK_BEAM_MM;
    const room = foot - beam, tube = Math.min(DESK_TUBE_MM, room), slide = (room - tube) / 2;      // 中管、內管各露出多少
    if (rear) box("desk-cable", w - mid - 62, beam, 9, h - beam, DARK);
    for (const cx of [mid, w - mid]) {
      for (const [bw, y, bh] of [[TUBE_W[2], t, DESK_BEAM_MM + slide], [TUBE_W[1], beam + slide, slide], [TUBE_W[0], foot - tube, tube]]) {
        if (bh <= 0) continue;
        box("desk-tube", cx - bw / 2, y, bw, bh, frame, line);
        box("desk-shade", cx + bw / 2 - 14, y, 12, bh, shade);
        if (y > t) box("desk-collar", cx - bw / 2, y, bw, 7, shade, line);
      }
      if (casters) wheel(cx);
      else for (const x of [cx - 42, cx + 20]) box("desk-glide", x, h - under - 1, 22, under + 1, DARK);
      box("desk-foot", cx - 50, foot, 100, DESK_FOOT_MM, frame, line, 7);
      box("desk-shade", cx - 44, h - under - 9, 88, 6, shade);
    }
    box("desk-plate", mid - 96, t, w - 2 * mid + 192, 16, frame, line);
    x0 = mid - 50; x1 = w - mid + 50;
  } else {
    beam = t + 50;
    for (const x of [24, w - 24 - LEG]) {
      const end = casters ? DESK_CASTOR_MM - 6 : 12;                // 桌腳離地：輪子或腳墊
      if (casters) wheel(x + LEG / 2); else box("desk-glide", x + 8, h - 12, LEG - 16, 12, DARK);
      box("desk-leg", x, t, LEG, h - t - end, frame, line);
      box("desk-shade", x + LEG - 12, t, 10, h - t - end, shade);
    }
    if (rear) box("desk-cable", w - 24 - LEG - 20, beam, 9, h - beam, DARK);
    x0 = 24 + LEG; x1 = w - 24 - LEG;
  }
  box("desk-beam", x0, t, x1 - x0, beam - t, frame, line);
  box("desk-shade", x0 + 2, beam - 11, x1 - x0 - 4, 9, shade);
  if (lift) for (const cx of [x0 + 74, x1 - 74]) box("desk-bolt", cx - 7, t + 22, 14, 14, DARK, null, 7);
  if (rear) {
    // 走線槽掛在橫樑下面：兩個吊架、一條露出來的線、一排長孔的槽
    // 升降桌的控制盒在兩支柱子之間的左邊，槽從它右邊開始
    const tx = lift ? mid + 200 : w * 0.22, tw = (lift ? w - mid - 84 : w * 0.78) - tx, n = Math.floor((tw - 24) / 46);
    for (const x of [tx + 30, tx + tw - 42]) box("desk-hanger", x, beam, 12, 24, shade, line);
    box("desk-cable", tx + 8, beam + 10, tw - 16, 14, DARK, null, 5);
    box("desk-tray", tx, beam + 20, tw, 62, frame, line, 4);
    for (let i = 0; i < n; i++) for (const y of [34, 56]) box("desk-slot", tx + tw / 2 + (i - n / 2) * 46 + 8, beam + y, 30, 12, shade, line, 6);
    if (lift) box("desk-box", mid + 54, beam, 128, 34, DARK, DARK_LINE, 4);
  }
  box("desk-top", 0, 0, w, t, c.wood, c.rim, 3);
  [0.34, 0.56, 0.76].forEach((y, i) => box("desk-grain", 6 + w * 0.07 * i, t * y, w * (0.9 - 0.13 * i) - 12, 1.4, c.grain));
  box("desk-edge", 2, t - 4, w - 4, 3, c.rim);
  if (lift && !rear) {
    // 手控器在右邊前緣：螢幕＋四顆按鍵
    const x = w - 200;
    box("desk-control", x, t, 148, 30, DARK, DARK_LINE, 8);
    box("desk-display", x + 14, t + 9, 34, 12, DISPLAY, null, 2);
    for (let i = 0; i < 4; i++) box("desk-key", x + 62 + i * 19, t + 10, 11, 11, KEYS, null, 5.5);
  }
  return out;
}

/** 換成 SVG。`k`＝每 mm 幾 px、（x, y）＝桌面左上角 */
export function deskSvg(shapes: DeskShape[], k: number, x: number, y: number): string {
  const n = (v: number) => Number(v.toFixed(2));
  return shapes.map((s) => `<rect class="${s.k}" x="${n(x + s.x * k)}" y="${n(y + s.y * k)}" width="${n(s.w * k)}" height="${n(s.h * k)}"${s.r ? ` rx="${n(s.r * k)}"` : ""} fill="${s.fill}"${s.line ? ` stroke="${s.line}" stroke-width="0.8"` : ""}/>`).join("");
}
