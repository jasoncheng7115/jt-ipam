/** 主機板的背板（I/O 擋板）：零件的大小與位置。畫在機殼的開口裡（draw.ts 的 `mb`），選板與改板的視窗也用同一份。 */
export type BoardKind = "rj" | "sfp" | "qsfp" | "com" | "ps2" | "usb" | "usb2" | "usbc" | "hdmi" | "dp" | "vga" | "dvi" | "audio1" | "audio3" | "audio5" | "wifi" | "btn" | "mdp" | "esata" | "lpt" | "audio2" | "spdif" | "dc" | "rjc" | "fw" | "coax";
/** `x`、`y`：左上角（mm），主機板平放在下面、左邊是鍵盤滑鼠那一端。連接埠另有名稱與介面 */
export interface BoardPart { k: BoardKind; x: number; y: number; n?: string; m?: string }
export const BOARD_W = 158.75, BOARD_H = 44.45;
/** 寬、高（mm）。與後端 board_panels.py 的 SIZE 相同（測試會比對）。順序就是「加上」那一排按鈕的順序 */
export const BOARD_SIZE: Record<BoardKind, [number, number]> = {
  rj: [15.6, 13], sfp: [15, 10], qsfp: [18.6, 10], com: [26, 9.4], rjc: [15.6, 13],
  usb: [14, 6.4], usb2: [14, 13.6], usbc: [9, 3.6], ps2: [13, 13], fw: [13, 6.4], esata: [14, 6], lpt: [53, 9.4],
  hdmi: [15, 5.8], dp: [16, 5.8], mdp: [9, 5.6], vga: [26, 9.4], dvi: [32, 9.4],
  audio1: [8, 8], audio2: [8, 18], audio3: [9, 28], audio5: [19, 28], spdif: [8, 8], coax: [9, 9], wifi: [9, 24], btn: [6, 6], dc: [9, 9],
};
/** 會登錄成連接埠的零件；其他只是畫出來 */
export const BOARD_SOCKETS: BoardKind[] = ["rj", "sfp", "qsfp", "com", "rjc"];
export const isBoardSocket = (k: BoardKind): boolean => BOARD_SOCKETS.includes(k);
/** 每一種連接埠可以選的介面 → 顯示的名稱 */
export const BOARD_MEDIA: Partial<Record<BoardKind, [string, string][]>> = {
  rj: [["1000base-t", "1G"], ["2.5gbase-t", "2.5G"], ["5gbase-t", "5G"], ["10gbase-t", "10G"], ["100base-tx", "100M"]],
  sfp: [["1000base-x-sfp", "1G"], ["10gbase-x-sfpp", "10G"], ["25gbase-x-sfp28", "25G"]],
  qsfp: [["40gbase-x-qsfpp", "40G"], ["100gbase-x-qsfp28", "100G"]], com: [["de-9", "DE-9"]], rjc: [["rj-45", "RJ45"]],
};
/** 新加的連接埠先給一個沒用過的名稱 */
export function nextPortName(k: BoardKind, parts: BoardPart[]): string {
  const base = { rj: "LAN", sfp: "SFP", qsfp: "QSFP", com: "COM", rjc: "COM" }[k as "rj"] ?? "Port", used = new Set(parts.map((p) => p.n?.trim().toLowerCase()));
  for (let i = 1; ; i++) if (!used.has(`${base} ${i}`.toLowerCase())) return `${base} ${i}`;
}
/** 留在背板裡、對齊 0.5 mm */
export function keepIn(k: BoardKind, x: number, y: number): { x: number; y: number } {
  const [w, h] = BOARD_SIZE[k], fit = (v: number, max: number) => Math.round(Math.min(Math.max(v, 0), max) * 2) / 2;
  return { x: Math.min(fit(x, BOARD_W - w), Math.floor((BOARD_W - w) * 10) / 10), y: Math.min(fit(y, BOARD_H - h), Math.floor((BOARD_H - h) * 10) / 10) };
}
const tenth = (v: number) => Math.round(v * 10) / 10;
/** 對齊線：從哪裡畫到哪裡（mm） */
export interface Guide { x1: number; y1: number; x2: number; y2: number }
/** 一個方向的對齊：大小差不多的對正中間，差很多的（音源孔旁邊的網路孔）也可以對齊兩端。一樣近時跟離得近的零件對齊 */
function lineUp(at: number, size: number, across: number, others: { at: number; size: number; across: number }[], near: number): number | null {
  let best: number | null = null, cost = Infinity;
  for (const o of others) for (const f of Math.abs(o.size - size) <= 3 ? [0.5] : [0.5, 0, 1]) {
    const to = o.at + (o.size - size) * f, off = Math.abs(to - at), c = off + Math.abs(o.across - across) * 0.005 + (f === 0.5 ? 0 : 1);                  // 對齊兩端只在沒有中線可以對時用
    if (off <= near && c < cost) { best = to; cost = c; }
  }
  return best;
}
/** 拖拉時靠近別的零件的中線或邊緣就貼齊（`near` mm 以內），並說明跟誰對齊；沒有對象就照 0.5 mm 的格子 */
export function snapPart(k: BoardKind, x: number, y: number, others: BoardPart[], near = 1.5): { x: number; y: number; guides: Guide[] } {
  const [w, h] = BOARD_SIZE[k], free = keepIn(k, x, y), box = others.map((p) => ({ x: p.x, y: p.y, w: BOARD_SIZE[p.k][0], h: BOARD_SIZE[p.k][1] }));
  const inside = (v: number | null, max: number) => (v !== null && v >= 0 && v <= max ? tenth(v) : null);
  const sx = inside(lineUp(x, w, y + h / 2, box.map((b) => ({ at: b.x, size: b.w, across: b.y + b.h / 2 })), near), BOARD_W - w), sy = inside(lineUp(y, h, x + w / 2, box.map((b) => ({ at: b.y, size: b.h, across: b.x + b.w / 2 })), near), BOARD_H - h);
  const at = { x: sx ?? free.x, y: sy ?? free.y }, guides: Guide[] = [];
  for (const f of [0.5, 0, 1]) {
    const vx = at.x + w * f, on = sx === null ? [] : box.filter((b) => Math.abs(b.x + b.w * f - vx) < 0.06), hy = at.y + h * f, row = sy === null ? [] : box.filter((b) => Math.abs(b.y + b.h * f - hy) < 0.06);
    if (on.length && !guides.some((g) => g.x1 === g.x2)) guides.push({ x1: vx, x2: vx, y1: Math.min(at.y, ...on.map((b) => b.y)), y2: Math.max(at.y + h, ...on.map((b) => b.y + b.h)) });
    if (row.length && !guides.some((g) => g.y1 === g.y2)) guides.push({ y1: hy, y2: hy, x1: Math.min(at.x, ...row.map((b) => b.x)), x2: Math.max(at.x + w, ...row.map((b) => b.x + b.w)) });
  }
  return { ...at, guides };
}
const hits = (a: BoardPart, b: BoardPart) => { const [aw, ah] = BOARD_SIZE[a.k], [bw, bh] = BOARD_SIZE[b.k]; return a.x < b.x + bw - 0.2 && b.x < a.x + aw - 0.2 && a.y < b.y + bh - 0.2 && b.y < a.y + ah - 0.2; };
/** 疊在一起的零件是第幾個（存得進去，但提醒使用者） */
export const overlapping = (parts: BoardPart[]): Set<number> => new Set(parts.flatMap((a, i) => (parts.some((b, j) => i !== j && hits(a, b)) ? [i] : [])));
/** 新零件放哪裡：由左到右、靠主機板那一側找第一個空的位置；都滿了就放中間 */
export function freeSpot(k: BoardKind, parts: BoardPart[]): { x: number; y: number } {
  const [w, h] = BOARD_SIZE[k];
  for (let y = BOARD_H - h - 2.5; y >= 1; y -= 3) for (let x = 4; x <= BOARD_W - w - 1; x += 2) if (!parts.some((p) => hits({ k, x, y }, p))) return keepIn(k, x, y);
  return keepIn(k, (BOARD_W - w) / 2, (BOARD_H - h) / 2);
}
