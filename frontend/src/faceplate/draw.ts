/**
 * 設備面板圖：一台設備用一行文字描述，這裡負責排版與上色。jt-ipam 自己畫的示意圖：不含照片、不描圖、不放商標，不是原廠的圖。
 *
 *   尺寸            `2U`（19 吋機架）或 `199x166`（桌上型，寬x高 mm）；`220x44@desk` 是非機架式的外形（shapes.ts）
 *   |  分直欄、/  欄內分列、空白  同一列的零件
 *   會撐滿的零件    b4x2 橫放磁碟（欄x列）　v24 直放磁碟　vent 散熱孔　fan2 風扇　slot3 橫的擴充槽　card8 機箱的橫插卡　grip 提把凹槽　name 型號　_ 空白
 *   固定大小的零件  bar led5 pwr usb usbc（小的 USB 主控台孔）usbv rj4 sfp4 qsfp4 stack2 bnc4（同軸）idc24（110 打線座）rps vga vgav com iec iecl（C19）nema（美規）schuko（歐規）twist（鎖定式）dc（圓孔）dct（直流端子台）lcd disp psu psud（直流電源模組）od3（5.25 吋外接槽）fd1（3.5 吋外接槽）slim1（薄型光碟機）slotv2（直的擴充槽，高度撐滿）
 *                   rj6x2 是兩列各六個（交換器上下疊的孔比單排的窄一點）
 *                   hdmi dp usbcv（直的 USB-C）usbb（USB-B）esata sas（SFF-8644）btn（圓按鈕）key（鑰匙孔）lcdw（兩側各兩顆按鈕的寬螢幕）lcdr（紅框、按鈕在下方的螢幕）
 *   材質與色塊      foam（金屬泡棉）mesh（大六角網）ribs（橫條紋）ribsv（直條紋）perf（細孔）solid（素面）：數字是佔的比重，後面可接顏色 `mesh4:#8a8f94`；
 *                   glow2／glowv2（橫的／直的燈條或飾條，數字是厚度 mm，`glow2:#c8d42a`）；slit12 固定寬度的直條細孔（mm）；pad24 固定寬度的素面直條；panel 放在一列的開頭，給那一列墊一塊底板（`panel:#c9b68a`）；
 *                   plateL／plateR 左右兩側帶長孔握把的金屬板；前蓋板用的 lattice（大六角框，看得到後面）slats（斜條孔）diam（菱形孔）hexring（發亮的六角框）
 *   外觀            LOOKS 的名稱，後面可以改顏色：`netblack,body=#18191b,ear=#333,top=#c8d42a`（top／bottom 是上緣／下緣的飾條），`foam` 整面是金屬泡棉，`cover` 連兩側的耳朵一起蓋住（前蓋板）
 *   零件後面加 `:名稱` 指定插孔接的是哪個埠：`rj:mgmt`、`rj:con` 是管理與主控台埠，其他的寫埠名，`rj1x2:wan1,wan2` 由上到下、由左到右，
 *   同一個孔有兩種叫法用 `+`（`rj:mgmt+eth0`）
 *
 * 畫的同時算出每個插孔的位置（Plate.sockets），locate.ts 把型號的埠、電源、插座對到插孔，給實體連線圖把線接到孔上。
 *
 * 兩種畫法共用同一份描述：real 擬真（實物的顏色）、line 單色線稿（只描邊，顏色跟著 currentColor）。
 * 同一層、同一種顏色的圖形併成一條 path，所以一台只有二三十個節點，整座機櫃畫滿也不慢。
 */
import { shapeOf, type Region } from "./shapes";

export type PlateStyle = "real" | "line";
export interface Shape { d: string; fill: string; stroke?: string; sw?: number }
/** 一個插孔：位置是左上角與寬高，單位 mm，與 w、h 同一個座標系 */
export interface Socket { kind: "rj" | "sfp" | "qsfp" | "stack" | "usb" | "com" | "bnc" | "idc" | "iec" | "psu" | "dc" | "rps"; x: number; y: number; w: number; h: number; tag?: string }
/** 一個硬碟槽或外接槽的位置。`group`：同一塊（同一個 b／v／od／fd）的編號連在一起 */
export interface Bay { size: "2.5" | "3.5" | "5.25" | "slim"; external: boolean; group: number; x: number; y: number; w: number; h: number }
export interface Plate { sockets: Socket[]; bays: Bay[]; w: number; h: number; shapes: Shape[]; name: { x: number; y: number; size: number; max: number; fill: string } | null }

interface Look { body: string; ear: string; tray: string; edge: string; dark: string; ring: string; text: string; latch: string; bay: "dell" | "lock" | "grip" | "tab" | "flat"; panelEars?: boolean; tab?: string; hole?: string; top?: string; bottom?: string; foam?: boolean; cover?: boolean; own?: boolean }
const DELL14: Look = { body: "#141518", ear: "#26292d", tray: "#34383d", edge: "#8b9197", dark: "#0a0b0c", ring: "#e8702c", text: "#d8dbde", latch: "#ef7f1a", bay: "dell", panelEars: true };
const SYNO: Look = { body: "#0d0e0f", ear: "#202224", tray: "#2a2c2f", edge: "#494d52", dark: "#060707", ring: "#70767c", text: "#d8dbde", latch: "#2fb59a", bay: "lock" };
/** 伺服器與儲存：網孔磁碟匣，一端是有顏色的扣把（tab） */
const TAB: Look = { body: "#1a1c1e", ear: "#2a2d30", tray: "#2d3033", edge: "#5d6267", dark: "#0b0c0d", ring: "#555a60", text: "#d8dbde", latch: "#7a8087", bay: "tab", panelEars: true, tab: "#565b60" };
/** 網路設備：整面同色，兩側是安裝耳 */
const NET: Look = { ...TAB, panelEars: false, body: "#3b3e42", ear: "#484b50", latch: "#c4423f" };
const LIGHT = { text: "#26292d", hole: "#5f646a", dark: "#2b2e32", ring: "#8a9096" };
const LOOKS: Record<string, Look> = {
  hpe: { ...TAB, latch: "#8e2f3c" }, hpe9: { ...TAB, ear: "#b9bdc1", ring: "#46b04a", tab: "#a93b3b", latch: "#8e2f3c" },
  lenovo: { ...TAB, body: "#2c2e30", ear: "#3a3c3f", tray: "#45484b", edge: "#7b8086", tab: "#2a2c2e", latch: "#e8822c" },
  smc: { ...TAB, ear: "#c3c6c9", tab: "#8a2c36", latch: "#8e2f3c" }, smco: { ...TAB, ear: "#c3c6c9", tab: "#e0902a", latch: "#8e2f3c" },
  ucs: { ...TAB, ...LIGHT, body: "#cfd2d3", ear: "#dadcdd", tab: "#7fb9d6", latch: "#4b9a55" }, black: { ...TAB, panelEars: false }, storage: { ...TAB, tab: "#7c828a" },
  netsilver: { ...NET, ...LIGHT, body: "#c9cbc8", ear: "#c0c2bf" }, netwhite: { ...NET, ...LIGHT, body: "#edeff0", ear: "#e3e5e7" }, netgray: NET,
  netslate: { ...NET, body: "#6a737b", ear: "#747d85", dark: "#23272b", text: "#f0f2f4" }, netblack: { ...NET, body: "#1c1e21", ear: "#2b2e32" },
  ubnt: { ...NET, ...LIGHT, body: "#c3c5c8", ear: "#c3c5c8", tray: "#b6b9bd", edge: "#7d8389", bay: "flat" },
  dell14: DELL14,
  dell15: { ...DELL14, body: "#24272a", ear: "#3b3f44", tray: "#6a6f75", edge: "#a4a9ae", ring: "#3c4045" },
  dell13: { ...DELL14, body: "#1e2023", ear: "#2f3338", tray: "#8c9196", edge: "#d0d3d6", ring: "#555a60" },
  plain: { ...DELL14, body: "#2b2f34", ear: "#3a3f45", tray: "#454b52", ring: "#7b828a", latch: "#6b8fb5", panelEars: false },
  syno: SYNO, synoxs: { ...SYNO, bay: "grip" },
  gold: { ...TAB, panelEars: false, body: "#c9b68a", ear: "#c2b083", tray: "#2d3033", ring: "#6f6140", text: "#2a2414", foam: true },
  dgx: { ...TAB, panelEars: false, body: "#141516", ear: "#c2b083" },
};
/** 外觀欄：名稱後面可以用逗號接要改的顏色 */
function lookFor(spec: string): Look | undefined {
  const [name, ...more] = spec.split(","), base = LOOKS[name];
  if (!base || !more.length) return base;
  const own: Record<string, unknown> = {};
  for (const m of more) { const [k, v] = m.split("="); own[k] = v ?? true; }
  return { ...base, ...own, own: "body" in own } as Look;
}

/** 這個配色的左右兩欄是不是做在機架耳上（伺服器的電源鍵、燈號） */
export const panelEars = (look: string): boolean => !!lookFor(look)?.panelEars;

const r1 = (v: number) => Math.round(v * 10) / 10;
/** 固定大小零件的 [寬, 高]（mm，一個）；負數＝撐滿，絕對值是分配時的權重 */
const SIZE: Record<string, [number, number]> = {
  bar: [5, 26], led: [4, 5], pwr: [9, 9], usb: [14, 6.4], usbc: [9, 3.6], usbv: [6.4, 14], rj: [15.6, 13], sfp: [15, 10], qsfp: [18.6, 10], stack: [24, 11], bnc: [14.2, 11], idc: [14.2, 12], rps: [52, 18], lcd: [46, 26], disp: [24, 24], vga: [26, 9.4], vgav: [9.4, 20],
  com: [26, 9.4], iec: [28, 21], iecl: [32, 23], nema: [26, 21], schuko: [34, 32], twist: [32, 32], dc: [13, 13], dct: [24, 13], psu: [88, 40], psud: [88, 40], slotv: [21, -1], od: [149, 42.5], fd: [103, 26.5], slim: [130, 14],
  hdmi: [15, 5.8], dp: [16, 5.8], usbcv: [4.6, 9.6], usbb: [9, 8.4], esata: [15, 5.4], sas: [18.6, 9], btn: [6, 6], key: [9, 9], lcdw: [96, 27], lcdr: [54, 32], hexring: [46, 46], plateL: [23, -1], plateR: [23, -1],
};
/** 材質與色塊：會撐滿，數字是權重 */
const FILL = new Set(["foam", "mesh", "ribs", "ribsv", "perf", "solid", "lattice", "slats", "diam"]);
/** `:` 後面是顏色、不是插孔名稱的零件 */
const TINTED = new Set([...FILL, "glow", "glowv", "panel", "name", "lcdw", "hexring", "pad"]);
/** 把顏色調暗（k < 1）或調亮（k > 1） */
const tone = (hex: string, k: number) => `#${[1, 3, 5].map((i) => { const v = parseInt(hex.length === 4 ? hex[(i + 1) / 2].repeat(2) : hex.slice(i, i + 2), 16); return Math.round(Math.max(0, Math.min(255, k > 1 ? v + (255 - v) * (k - 1) : v * k))).toString(16).padStart(2, "0"); }).join("")}`;
interface Item { tags?: string[]; color?: string; kind: string; n: number; rows: number; w: number; h: number }

function parse(full: string): Item {
  const [tok, tag] = full.split(":"), it = part(tok);
  if (tag && TINTED.has(it.kind)) return { ...it, color: tag };
  return tag ? { ...it, tags: tag.toLowerCase().split(",") } : it;
}
function part(tok: string): Item {
  const m = /^([a-zA-Z_]+?)(\d+)?(?:x(\d+))?$/.exec(tok);
  if (!m) throw new Error(`faceplate: ${tok}`);
  const kind = m[1], n = Number(m[2] ?? 1), rows = Number(m[3] ?? 1), s = SIZE[kind];
  if (FILL.has(kind)) return { kind, n, rows, w: -n, h: -n };
  if (kind === "glow") return { kind, n, rows, w: -1, h: n };
  if (kind === "glowv") return { kind, n, rows, w: n, h: -1 };
  if (kind === "slit" || kind === "pad") return { kind, n, rows, w: n, h: -1 };
  if (kind === "panel") return { kind, n, rows, w: 0, h: 1 };
  if (!s) return { kind, n, rows, w: kind === "name" ? -0.6 * n : -1, h: kind === "name" ? 7 : kind === "b" ? -rows : kind === "v" ? -3 : kind === "fan" ? -2 : kind === "card" ? -1.2 * n : -1 };
  if (kind === "led" || kind === "od" || kind === "fd" || kind === "slim") return { kind, n, rows, w: s[0], h: s[1] * n };
  return { kind, n, rows, w: (rows > 1 && (kind === "rj" || kind === "sfp") ? 14.2 : s[0]) * n, h: s[1] * rows + rows - 1 };
}
/** 分配一段長度：正數是固定大小，負數照權重分剩下的 */
function share(sizes: number[], total: number, gap: number): [number, number][] {
  const fixed = sizes.reduce((a, b) => a + Math.max(b, 0), 0) + gap * (sizes.length - 1), weight = sizes.reduce((a, b) => a - Math.min(b, 0), 0);
  const flex = sizes.filter((x) => x < 0).length, room = Math.max(total * 0.2, total - 2 * flex), k = fixed > room ? room / fixed : 1;       // 排不下就等比縮小
  let at = weight ? 0 : Math.max(0, (total - fixed * k) / 2);
  return sizes.map((s) => { const len = s < 0 ? (total - fixed * k) * (-s / weight) : s * k, p: [number, number] = [at, len]; at += len + gap * k; return p; });
}
/** 一列要多寬、多高。空白（_）與凹槽（grip）只填空，不會把欄位撐開 */
const filler = (i: Item) => i.kind === "_" || i.kind === "grip";
function rowW(row: Item[]): number {
  if (row.every(filler)) return 0;
  return row.some((i) => i.w < 0) ? -1 : row.reduce((a, i) => a + i.w, 0) + 3 * (row.length - 1);
}
function rowH(row: Item[]): number {
  const real = row.filter((i) => i.kind !== "_");
  return real.length ? (real.some((i) => i.h < 0) ? Math.min(...real.map((i) => i.h)) : Math.max(...real.map((i) => i.h))) : -1;
}
const colW = (rows: Item[][]): number => { const ws = rows.map(rowW); return ws.some((x) => x < 0) ? -1 : Math.max(...ws) || -1; };

const METAL = "#c3c7cb", METAL_EDGE = "#6d7278", HOLE = "#08090a";

/** 19 吋機架（mm）：面板含機架耳的總寬、機箱本身的寬、孔位中心到中心 */
export const PANEL_W = 482.6, CHASSIS_W = 440, HOLE_SPACING = 465.1;

/** `ears`：正面有沒有機架耳。背面看到的只有機箱，一律沒有耳朵 */
export function drawPlate(size: string, look: string, spec: string, side: "front" | "rear" = "front", style: PlateStyle = "real", ears = true): Plate {
  const mono = style === "line";
  const u = /^(\d+)U$/.exec(size), box = /^(\d+)x(\d+)(?:@([a-z-]+))?$/.exec(size), c = lookFor(look);
  if ((!u && !box) || !c) throw new Error(`faceplate: ${size} ${look}`);
  const eared = !!u && side === "front" && ears;
  const shape = box?.[3] ? shapeOf(box[3]) : null, own = side === "rear" ? shape?.rearSize : undefined;
  const w = eared ? PANEL_W : u ? CHASSIS_W : own?.[0] ?? Number(box![1]), h = u ? r1(Number(u[1]) * 44.45 - 0.8) : own?.[1] ?? Number(box![2]);
  const sheet = side === "rear" && !!u;                           // 機架式的背面是裸露的金屬板
  // 網路設備整台同色的（黑、白、灰）背面也是那個顏色；彩色的只有前面板，背面是金屬
  const own3 = /^#(..)(..)(..)$/.exec(c.body)?.slice(1).map((x) => parseInt(x, 16)) ?? [0, 0, 255], back = /^(?:net|ubnt)\w*,.*body=/.test(look) && Math.max(...own3) - Math.min(...own3) < 26 ? c.body : "#aeb2b7";
  const layers: Map<string, Shape>[] = [];
  const put = (z: number, fill: string, d: string, stroke = "", sw = 0.5) => {
    if (mono) { if (fill.length > 7) return; z = 0; fill = "none"; stroke = "currentColor"; sw = 1; }      // 半透明的亮線在線稿裡沒有意義
    const layer = (layers[z] ??= new Map()), key = `${fill}|${stroke}|${sw}`, had = layer.get(key);
    if (had) had.d += d; else layer.set(key, stroke ? { d, fill, stroke, sw } : { d, fill });
  };
  const rect = (x: number, y: number, ww: number, hh: number, r = 0) => {
    const q = r1(Math.min(r, ww / 2, hh / 2));
    return q > 0 ? `M${r1(x + q)} ${r1(y)}h${r1(ww - 2 * q)}q${q} 0 ${q} ${q}v${r1(hh - 2 * q)}q0 ${q} ${-q} ${q}h${r1(2 * q - ww)}q${-q} 0 ${-q} ${-q}v${r1(2 * q - hh)}q0 ${-q} ${q} ${-q}z`
      : `M${r1(x)} ${r1(y)}h${r1(ww)}v${r1(hh)}h${r1(-ww)}z`;
  };
  const disc = (cx: number, cy: number, radius: number) => {
    const r = r1(radius), t = r1(2 * r);                          // 直徑用捨入後的半徑算，兩者對不上弧線會被壓扁
    return `M${r1(cx - r)} ${r1(cy)}a${r} ${r} 0 1 0 ${t} 0a${r} ${r} 0 1 0 ${-t} 0`;
  };
  const line = (x: number, y: number, dx: number, dy: number) => `M${r1(x)} ${r1(y)}l${r1(dx)} ${r1(dy)}`;
  /** 線稿的散熱孔只畫短橫線，密密麻麻的孔描邊會糊成一片 */
  const dashes = (x: number, y: number, ww: number, hh: number) => {
    const cols = Math.max(1, Math.floor(ww / 8)), rows = Math.max(1, Math.floor(hh / 7));
    let d = ""; for (let r = 0; r < rows; r++) for (let i = 0; i < cols; i++) d += line(x + (i + 0.5) * (ww / cols) - 1.8, y + (r + 0.5) * (hh / rows), 3.6, 0);
    return d;
  };
  /** 蜂巢孔 */
  const hex = (x: number, y: number, ww: number, hh: number, s: number) => {
    if (mono) return dashes(x, y, ww, hh);
    const cols = Math.floor(ww / s - 0.5), rows = Math.floor(hh / (s * 0.9)), k = r1(s * 0.4), e = r1(s * 0.23);
    let d = "";
    for (let r = 0; r < rows; r++) for (let i = 0; i < cols; i++) {
      const px = x + (ww - cols * s - s / 2) / 2 + i * s + (r % 2 ? s / 2 : 0) + s / 2, py = y + (hh - rows * s * 0.9) / 2 + (r + 0.5) * s * 0.9;
      d += `M${r1(px)} ${r1(py - k - 0.1)}l${k} ${e}v${r1(2 * e)}l${-k} ${e}l${-k} ${-e}v${r1(-2 * e)}z`;
    }
    return d;
  };
  /** 金屬泡棉：亮色的骨架，中間是大小不一的暗孔。孔的位置用固定的亂數，每次畫都一樣；面積大的機器孔畫大一點，節點數不會跟著長 */
  const foam = (x: number, y: number, ww: number, hh: number, base: string) => {
    put(1, base, rect(x, y, ww, hh, 2), tone(base, 0.55), 0.6);
    if (mono) { put(2, "none", dashes(x, y, ww, hh)); return; }
    const s = Math.max(2.6, Math.sqrt((ww * hh) / 2600)), cols = Math.floor((ww - 1) / s), rows = Math.floor((hh - 1) / s), d = ["", "", ""];
    const rnd = (a: number, b: number) => { const v = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return v - Math.floor(v); };
    for (let r = 0; r < rows; r++) for (let i = 0; i < cols; i++) {
      const cx = x + (ww - cols * s) / 2 + (i + 0.5 + (rnd(i, r) - 0.5) * 0.5) * s, cy = y + (hh - rows * s) / 2 + (r + 0.5 + (rnd(r, i + 50) - 0.5) * 0.5) * s, q = s * (0.36 + rnd(i + 9, r) * 0.18), t = rnd(r + 7, i) * 1.2;
      d[Math.floor(rnd(i, r + 31) * 3)] += [0, 1, 2, 3, 4].map((k) => { const a = t + k * 1.2566, m = q * (0.75 + rnd(i * 5 + k, r) * 0.45); return `${k ? "L" : "M"}${r1(cx + Math.cos(a) * m)} ${r1(cy + Math.sin(a) * m)}`; }).join("") + "z";
    }
    [0.25, 0.42, 0.62].forEach((k, i) => put(2, tone(base, k), d[i]));
  };
  /** 前蓋板的大六角網：亮的邊框、暗的孔 */
  const mesh = (x: number, y: number, ww: number, hh: number, base: string) => {
    put(1, base, rect(x, y, ww, hh, 1.5), tone(base, 0.5), 0.6);
    if (mono) { put(2, "none", dashes(x, y, ww, hh)); return; }
    const s = Math.max(8, Math.min(16, hh / 4)); put(2, tone(base, 0.2), hex(x + 1, y + 1, ww - 2, hh - 2, s)); put(3, tone(base, 0.32), hex(x + 1, y + 2.2, ww - 2, hh - 2, s * 0.62 > 6 ? s : s));
  };
  const squares = (x: number, y: number, ww: number, hh: number, s: number, g: number) => {
    if (mono) return dashes(x, y, ww, hh);
    const cols = Math.max(1, Math.floor((ww + g) / (s + g))), rows = Math.max(1, Math.floor((hh + g) / (s + g)));
    let d = "";
    for (let r = 0; r < rows; r++) for (let i = 0; i < cols; i++)
      d += rect(x + (ww - cols * (s + g) + g) / 2 + i * (s + g), y + (hh - rows * (s + g) + g) / 2 + r * (s + g), s, s);
    return d;
  };
  const fan = (x: number, y: number, ww: number, hh: number, ring: string) => {
    const r = Math.min(ww, hh) / 2 - 1.5, cx = x + ww / 2, cy = y + hh / 2, pt = (a: number, q: number) => `${r1(cx + Math.cos(a) * r * q)} ${r1(cy + Math.sin(a) * r * q)}`;
    put(2, "#0c0d0f", disc(cx, cy, r), ring, 1);
    let d = ""; for (let i = 0; i < 7; i++) { const a = i * 0.898; d += `M${pt(a, 0.3)}Q${pt(a + 0.12, 0.7)} ${pt(a + 0.4, 0.92)}L${pt(a + 0.95, 0.92)}Q${pt(a + 0.62, 0.6)} ${pt(a + 0.6, 0.3)}z`; }
    put(3, "#2c3035", d);
    put(4, "none", disc(cx, cy, r * 0.8) + disc(cx, cy, r * 0.58), ring, 0.8);
    put(4, "#3b4046", disc(cx, cy, r * 0.34), ring, 0.6);
  };
  /** 直流電源的端子台：兩個螺絲孔 */
  const terminal = (x: number, y: number, ww: number, hh: number) => {
    put(3, "#2e7d4f", rect(x, y, ww, hh, 1.2), "#1c4f32");
    put(4, "#c9cdd1", [0.3, 0.7].map((a) => disc(x + ww * a, y + hh / 2, Math.min(ww * 0.12, hh * 0.3))).join(""), "#5a6067");
  };
  const iec = (x: number, y: number, ww: number, hh: number) => {
    put(3, "#1a1c1f", rect(x, y, ww, hh, 1.6), "#50555b");
    put(4, "#040405", `M${r1(x + ww * 0.16)} ${r1(y + hh * 0.84)}v${r1(-hh * 0.44)}l${r1(ww * 0.17)} ${r1(-hh * 0.22)}h${r1(ww * 0.34)}l${r1(ww * 0.17)} ${r1(hh * 0.22)}v${r1(hh * 0.44)}z`, "#43484e");
    put(5, "#d9dcdf", [[0.5, 0.34], [0.32, 0.55], [0.68, 0.55]].map(([a, b]) => rect(x + ww * a - 0.8, y + hh * b, 1.6, hh * 0.18)).join(""));
  };
  /** 別種形狀的插座：C19 三個橫孔、美規兩直一圓、歐規圓凹槽兩圓孔、鎖定式三道弧 */
  const outlet = (kind: string, x: number, y: number, ww: number, hh: number) => {
    const cx = x + ww / 2, cy = y + hh / 2, r = Math.min(ww, hh) / 2 - 1;
    put(3, "#1a1c1f", rect(x, y, ww, hh, 1.6), "#50555b");
    if (kind === "iecl") {
      put(4, "#040405", rect(x + ww * 0.1, y + hh * 0.16, ww * 0.8, hh * 0.68, 2), "#43484e");
      put(5, "#d9dcdf", [[0.5, 0.26], [0.27, 0.56], [0.73, 0.56]].map(([a, b]) => rect(x + ww * a - 2.4, y + hh * b, 4.8, 1.6)).join(""));
    } else if (kind === "nema") {
      put(4, "#e4e2da", rect(x + ww * 0.12, y + hh * 0.1, ww * 0.76, hh * 0.8, 3), "#43484e");
      put(5, HOLE, rect(cx - r * 0.5, y + hh * 0.24, 1.7, hh * 0.28) + rect(cx + r * 0.5 - 1.7, y + hh * 0.24, 1.7, hh * 0.28) + disc(cx, y + hh * 0.7, hh * 0.09));
    } else {
      put(4, "#040405", disc(cx, cy, r), "#5a6067", 0.8);
      if (kind === "schuko") { put(5, "#d9dcdf", disc(cx - r * 0.42, cy, 1.7) + disc(cx + r * 0.42, cy, 1.7)); put(5, "#a7adb3", rect(cx - 1.6, cy - r, 3.2, r * 0.3) + rect(cx - 1.6, cy + r * 0.7, 3.2, r * 0.3)); }
      else put(5, "#d9dcdf", rect(cx - 0.9, cy - r * 0.72, 1.8, r * 0.4) + rect(cx - r * 0.62, cy + r * 0.1, 1.8, r * 0.44) + rect(cx + r * 0.62 - 1.8, cy + r * 0.1, 1.8, r * 0.44));
    }
  };
  /** 面：填色、上緣一條淡亮線 */
  const face = (z: number, x: number, y: number, ww: number, hh: number, fill: string, edge: string, r = 1) => {
    put(z, fill, rect(x, y, ww, hh, r), edge, 0.5); put(z + 1, "#ffffff26", rect(x + 1, y + 0.4, ww - 2, 0.8));
  };
  const LED = "#6be02f";

  const bay = (x: number, y: number, ww: number, hh: number, upright: boolean) => {
    face(1, x, y, ww, hh, c.tray, c.bay === "dell" ? c.edge : "#000", 1);
    if (c.bay === "flat") return;
    if (c.bay === "tab") {
      const t = upright ? Math.min(14, hh * 0.2) : Math.min(16, ww * 0.16), gw = upright ? ww - 2.8 : ww - t - 5, gh = upright ? hh - t - 5 : hh - 3;
      put(2, c.dark, rect(x + 1.4, y + 1.5, gw, gh, 0.8)); put(3, "#43484d", hex(x + 1.8, y + 2, gw - 0.8, gh - 1, gh > 20 && !upright ? 5 : 3.6));
      const [tx, ty, tw, th] = upright ? [x + 2, y + hh - t - 1.6, ww - 4, t] : [x + ww - t - 1.6, y + 2, t, hh - 4];
      put(3, c.tab!, rect(tx, ty, tw, th, 1), "#0c0d0e"); put(4, "#ffffff33", upright ? rect(tx + 1.5, ty + th * 0.4, tw - 3, 1.2) : rect(tx + tw * 0.4, ty + 1.5, 1.2, th - 3));
      put(4, LED, upright ? rect(x + 2.4, y + hh - t - 4, 1.8, 1.4) : rect(x + ww - t - 4, y + 3, 1.4, 1.8));
      return;
    }
    if (c.bay === "dell" && !upright) {
      const k = Math.min(hh, 22), vx = x + k + 2, vw = ww - k - 2 - ww * 0.17;
      put(2, c.dark, rect(x + 1, y + 1.5, k, hh - 3, 0.8) + rect(vx, y + 1.5, vw, hh - 3, 0.8));
      put(3, LED, rect(x + 2, y + hh * 0.26, 1.6, 1.6) + rect(x + 2, y + hh * 0.62, 1.6, 1.6));
      put(3, "#17191b", disc(x + k * 0.58, y + hh / 2, Math.min(4, hh * 0.22)), c.ring, 1.5);
      put(3, "#3f444a", hex(vx + 1, y + 2, vw - 2, hh - 4, hh > 20 ? 5 : 4));
      put(3, "none", line(x + ww * 0.86, y + hh * 0.36, ww * 0.1, 0) + line(x + ww * 0.86, y + hh * 0.56, ww * 0.07, 0), c.text, 0.9);
    } else if (c.bay === "dell") {
      put(2, c.dark, rect(x + 1.2, y + 1.4, ww - 2.4, hh - 2.8, 1)); 
      put(3, LED, rect(x + ww * 0.25, y + 3, 1.6, 1.6) + rect(x + ww * 0.65, y + 3, 1.6, 1.6));
      put(3, "#17191b", disc(x + ww / 2, y + 11, 3.4), c.ring, 1.5);
      put(3, "#3f444a", hex(x + 1.8, y + 18, ww - 3.6, hh - 33, 4));
      put(3, "#cfd2d5", rect(x + 4, y + hh - 12, ww - 8, 8, 0.6)); put(4, "none", line(x + 5.5, y + hh - 9.4, ww - 11, 0) + line(x + 5.5, y + hh - 7, ww - 12, 0), "#33373c", 0.8);
    } else if (upright) {                                            // Synology 桌上型：直立托盤，下方有鎖
      put(2, "#ffffff14", rect(x + 1.4, y + 2, 1, hh - 4));
      put(3, "#0b0c0d", disc(x + ww / 2, y + hh * 0.77, 3), c.ring, 0.9); put(4, "#a7adb3", rect(x + ww / 2 - 0.6, y + hh * 0.77 - 1.6, 1.2, 3.2));
      put(3, "#8b9096", rect(x + ww / 2 - 0.5, y + hh * 0.9, 1, 4));
    } else if (c.bay === "lock") {                                    // RS1221+ 這類：左側進氣縫、中間有鎖
      put(2, c.dark, [0.2, 0.44, 0.68].map((q) => rect(x + 3, y + hh * q, 20, hh * 0.13, 0.8)).join(""));
      put(2, "#1f2123", rect(x + 27, y + 3, ww - 31, hh - 6, 1.4), "#44484d");
      put(3, "#0b0c0d", disc(x + ww * 0.5, y + hh / 2, 3.6), c.ring, 0.9); put(4, "#a7adb3", rect(x + ww * 0.5 - 0.6, y + hh / 2 - 1.9, 1.2, 3.8));
    } else {                                                          // RS3621xs+ 這類：左邊按壓扣、右邊把手、下緣燈條
      put(2, "#17181a", rect(x + 2.4, y + 2.6, ww - 4.8, hh - 8, 1.2));
      put(3, "#33363a", rect(x + 4.4, y + 4.4, 14, hh - 11.6, 1), "#5a5f65"); put(3, "#0a0b0c", rect(x + ww - 23, y + 4.2, 17, hh - 11.2, 1.4), "#3c4045");
      put(3, "#0b0c0d", disc(x + 30, y + hh / 2 - 1.4, 2.4), "#5a5f65", 0.7); put(3, LED, rect(x + 9, y + hh - 3.8, 7, 1.5, 0.6));
    }
  };

  const sockets: Socket[] = [], bays: Bay[] = [];
  let groups = 0;
  const socket = (kind: Socket["kind"], x: number, y: number, ww: number, hh: number) => sockets.push({ kind, x: r1(x), y: r1(y), w: r1(ww), h: r1(hh) });
  const paint = (it: Item, x: number, y: number, ww: number, hh: number): void => {
    if (it.tags) {
      const at = sockets.length;
      paint({ ...it, tags: undefined }, x, y, ww, hh);
      sockets.slice(at).forEach((p, i) => { if (it.tags![i]) p.tag = it.tags![i]; });
      return;
    }
    if (it.rows > 1 && it.h > 0) {                                    // 上下疊的孔：一列一列畫，編號是先上後下、再往右
      const f = Math.min(it.h, hh), top = y + (hh - f) / 2, at = sockets.length;
      for (let r = 0; r < it.rows; r++) paint({ ...it, rows: 1, h: SIZE[it.kind][1] }, x, top + r * (f / it.rows), ww, f / it.rows);
      const made = sockets.splice(at);
      for (let i = 0; i < it.n; i++) for (let r = 0; r < it.rows; r++) if (made[r * it.n + i]) sockets.push(made[r * it.n + i]);
      return;
    }
    const fh = it.h > 0 && it.kind !== "psu" && it.kind !== "psud" ? Math.min(it.h, hh) : hh, fy = y + (hh - fh) / 2, one = ww / it.n, each = (f: (px: number, i: number) => void) => { for (let i = 0; i < it.n; i++) f(x + i * one, i); };
    switch (it.kind) {
      case "b": case "v": {
        const group = groups++, up = it.kind === "v", bh = hh / it.rows, big = up ? one > 24 : one >= 95 && !(u && Number(u[1]) === 1 && it.rows > 1);
        for (let r = 0; r < it.rows; r++) each((px) => { bay(px + 0.6, y + r * bh + 0.6, one - 1.2, bh - 1.2, up); bays.push({ size: big ? "3.5" : "2.5", external: false, group, x: r1(px + 0.6), y: r1(y + r * bh + 0.6), w: r1(one - 1.2), h: r1(bh - 1.2) }); });
        break;
      }
      case "od": case "fd": case "slim": {                                          // 5.25 吋、3.5 吋外接槽：一格一片蓋板，兩側有卡榫
        const group = groups++, bh = hh / it.n;
        for (let r = 0; r < it.n; r++) {
          const Y = y + r * bh + 0.6, H = bh - 1.2;
          face(1, x + 0.6, Y, ww - 1.2, H, c.tray, "#000", 1);
          if (it.kind === "slim") put(2, "#5a6067", rect(x + ww - 16, Y + H / 2 - 1.2, 9, 2.4, 1));
          else put(2, "none", rect(x + 4, Y + 3, ww - 8, H - 6, 1), "#00000066", 0.7); put(3, "#0b0c0d", rect(x + 6, Y + H / 2 - 2.5, 1.6, 5) + rect(x + ww - 7.6, Y + H / 2 - 2.5, 1.6, 5));
          bays.push({ size: it.kind === "od" ? "5.25" : it.kind === "fd" ? "3.5" : "slim", external: true, group, x: r1(x + 0.6), y: r1(Y), w: r1(ww - 1.2), h: r1(H) });
        }
        break;
      }
      case "slit": put(2, tone(c.body, 0.35), squares(x + 1, y + 2, ww - 2, hh - 4, 1.7, 1.3)); break;
      case "foam": foam(x, y, ww, hh, it.color ?? "#c9b68a"); break;
      case "mesh": mesh(x, y, ww, hh, it.color ?? "#8a8f94"); break;
      case "lattice": {                                                                // 前蓋板的大六角框：看得到後面的硬碟，框與框之間用橫桿連著
        const base = it.color ?? "#a89c88", k = Math.max(1, Math.round(ww / (hh * 1.06))), step = ww / k, R = step * 0.41, cy = y + hh / 2, H = hh * 0.45, sw = Math.max(1.8, Math.min(5, hh * 0.055));
        put(1, "#0b0c0e", rect(x, y, ww, hh, 2), "#000", 0.6); put(2, "#24272b", Array.from({ length: Math.floor(ww / 15) }, (_, i) => rect(x + 4 + i * 15, y + 3, 11, hh - 6, 1)).join("")); put(2, "#0d0e10", Array.from({ length: Math.floor(ww / 15) }, (_, i) => rect(x + 6 + i * 15, y + hh * 0.2, 7, hh * 0.6)).join(""));
        const at = Array.from({ length: k }, (_, i) => x + (i + 0.5) * step);
        put(3, "none", at.map((cx) => `M${r1(cx - R)} ${r1(cy)}L${r1(cx - R / 2)} ${r1(cy - H)}h${r1(R)}L${r1(cx + R)} ${r1(cy)}L${r1(cx + R / 2)} ${r1(cy + H)}h${r1(-R)}z`).join("") + at.slice(1).map((cx) => `M${r1(cx - step + R)} ${r1(cy)}H${r1(cx - R)}`).join("") + `M${r1(x)} ${r1(cy)}H${r1(at[0] - R)}M${r1(at[k - 1] + R)} ${r1(cy)}H${r1(x + ww)}`, base, sw);
        put(4, "none", at.map((cx) => `M${r1(cx - R / 2)} ${r1(cy - H - sw * 0.25)}h${r1(R)}`).join(""), "#ffffff66", 0.6); break;
      }
      case "slats": { const base = it.color ?? c.body, n = Math.max(3, Math.floor((ww - 8) / 7.5)), s = (ww - 8) / n, lean = Math.min(hh * 0.35, 9), top = y + hh * 0.2, len = hh * 0.6;      // 斜條散熱孔
        put(1, base, rect(x, y, ww, hh, 1), tone(base, 0.6), 0.6); put(2, tone(base, base > "#8" ? 0.45 : 0.3), Array.from({ length: n - 1 }, (_, i) => `M${r1(x + 4 + i * s + lean)} ${r1(top)}h${r1(s * 0.5)}l${r1(-lean)} ${r1(len)}h${r1(-s * 0.5)}z`).join("")); put(3, "#ffffff22", rect(x + 1, y + 0.8, ww - 2, 0.9)); break; }
      case "diam": { const base = it.color ?? "#b9bbbd", dw = 13, dh = 7, cols = Math.max(1, Math.floor((ww - 6) / dw)), rows = Math.max(1, Math.floor((hh - 4) / (dh / 2)) - 1);                 // 菱形孔
        let d = ""; for (let r = 0; r < rows; r++) for (let i = 0; i < cols - (r % 2); i++) { const cx = x + (ww - cols * dw) / 2 + (i + 0.5 + (r % 2) / 2) * dw, cy = y + (hh - (rows + 1) * (dh / 2)) / 2 + ((r + 1) * dh) / 2; d += `M${r1(cx - 4.6)} ${r1(cy)}l4.6 -2.3l4.6 2.3l-4.6 2.3z`; }
        put(1, base, rect(x, y, ww, hh, 1), tone(base, 0.6), 0.6); put(2, "#17191c", d); break; }
      case "hexring": { const q = Math.min(ww, fh) / 2 - 2.5, cx = x + ww / 2, cy = fy + fh / 2, col = it.color ?? "#ef6a1f", pts = [0, 1, 2, 3, 4, 5].map((i) => `${i ? "L" : "M"}${r1(cx + Math.cos((i * Math.PI) / 3) * q)} ${r1(cy + Math.sin((i * Math.PI) / 3) * q)}`).join("") + "z";     // 前蓋板正中間發亮的六角框
        put(3, "none", pts, `${col}55`, 6); put(4, "none", pts, col, 2.6); break; }
      case "pad": case "solid": put(1, it.color ?? c.body, rect(x, y, ww, hh, 1.5), tone(it.color ?? c.body, 0.6), 0.6); put(2, "#ffffff22", rect(x + 1.5, y + 0.8, ww - 3, 0.8)); break;
      case "perf": put(1, it.color ?? c.dark, rect(x, y, ww, hh, 1.5), tone(it.color ?? c.dark, 0.6), 0.6); put(2, tone(it.color ?? "#5a6067", 0.35), hex(x + 1.5, y + 1.5, ww - 3, hh - 3, Math.max(4, Math.sqrt((ww * hh) / 1200)))); break;
      case "ribs": case "ribsv": { const base = it.color ?? c.tray, up = it.kind === "ribsv", len = up ? ww : hh, k = Math.max(3, Math.min(60, Math.round(len / (len > 200 ? 7 : 5)))), g = len / k;
        put(1, base, rect(x, y, ww, hh, 1.5), tone(base, 0.55), 0.6); put(2, tone(base, 0.4), Array.from({ length: k }, (_, i) => (up ? rect(x + (i + 0.55) * g, y + 1, g * 0.4, hh - 2) : rect(x + 1, y + (i + 0.55) * g, ww - 2, g * 0.4))).join("")); break; }
      case "glow": case "glowv": put(3, it.color ?? "#2f9bff", rect(x, y, ww, hh, 0.8)); put(4, "#ffffff40", it.kind === "glow" ? rect(x + 1, y + 0.3, Math.max(1, ww - 2), Math.min(0.6, hh / 2)) : rect(x + 0.3, y + 1, Math.min(0.6, ww / 2), Math.max(1, hh - 2))); break;
      case "plateL": case "plateR": { const sw = 9.5, sx = it.kind === "plateL" ? x + 2.6 : x + ww - 2.6 - sw; put(3, tone(c.body, 1.12), rect(x, y + 1, ww, hh - 2, 4), tone(c.body, 0.5), 0.7); put(4, "#ffffff44", rect(x + 3, y + 1.6, ww - 6, 0.8)); put(4, tone(c.body, 0.28), rect(sx, y + 3, sw, hh - 6, sw / 2), tone(c.body, 0.45), 0.9); put(5, tone(c.body, 0.62), rect(sx + 1.4, y + 6, 1.4, Math.max(1, hh - 12), 0.7)); break; }
      case "hdmi": each((px) => { const X = px + 0.4, k = one - 0.8; put(2, METAL, `M${r1(X)} ${r1(fy)}h${r1(k)}v${r1(fh * 0.6)}l${r1(-k * 0.13)} ${r1(fh * 0.4)}h${r1(-k * 0.74)}l${r1(-k * 0.13)} ${r1(-fh * 0.4)}z`, METAL_EDGE); put(3, HOLE, `M${r1(X + 1)} ${r1(fy + 0.9)}h${r1(k - 2)}v${r1(fh * 0.42)}l${r1(-k * 0.11)} ${r1(fh * 0.28)}h${r1(2 - k + k * 0.22)}l${r1(-k * 0.11)} ${r1(-fh * 0.28)}z`); put(4, "#8b9096", rect(X + k * 0.24, fy + fh * 0.36, k * 0.52, 0.9)); }); break;
      case "dp": each((px) => { const X = px + 0.4, k = one - 0.8; put(2, METAL, `M${r1(X)} ${r1(fy)}h${r1(k)}v${r1(fh)}h${r1(2.4 - k)}l-2.4 -2.4z`, METAL_EDGE); put(3, HOLE, `M${r1(X + 1)} ${r1(fy + 1)}h${r1(k - 2)}v${r1(fh - 2)}h${r1(4 - k)}l-2 -2z`); put(4, "#8b9096", rect(X + k * 0.22, fy + fh * 0.4, k * 0.56, 0.9)); }); break;
      case "usbcv": each((px) => { const X = px + (one - 3.8) / 2; socket("usb", X, fy, 3.8, fh); put(3, METAL, rect(X, fy, 3.8, fh, 1.8), METAL_EDGE); put(4, HOLE, rect(X + 0.9, fy + 1.2, 2, fh - 2.4, 0.9)); }); break;
      case "usbb": each((px) => { put(2, METAL, rect(px + 0.4, fy, one - 0.8, fh, 0.6), METAL_EDGE); put(3, HOLE, rect(px + 1.4, fy + 1, one - 2.8, fh - 2, 1.2)); put(4, "#2f7bd6", rect(px + one / 2 - 1.7, fy + fh * 0.36, 3.4, fh * 0.34)); }); break;
      case "esata": each((px) => { put(2, METAL, rect(px + 0.4, fy, one - 0.8, fh, 0.6), METAL_EDGE); put(3, HOLE, rect(px + 1.4, fy + 1, one - 2.8, fh - 2)); put(4, "#8b9096", rect(px + 3.4, fy + fh * 0.44, one - 6.8, 0.9)); }); break;
      case "sas": each((px) => { put(2, METAL, rect(px + 0.4, fy, one - 0.8, fh, 0.6), METAL_EDGE); put(3, HOLE, rect(px + 1.6, fy + 1.2, one - 3.2, fh - 2.6)); put(4, "#2f7bd6", rect(px + 2.4, fy + fh - 1.6, one - 4.8, 1)); }); break;
      case "btn": each((px) => { put(2, "#1c1e21", disc(px + one / 2, fy + fh / 2, fh * 0.46), "#6d7278"); put(3, "#3a3f45", disc(px + one / 2, fy + fh / 2, fh * 0.26)); }); break;
      case "key": put(2, "#a7adb3", disc(x + ww / 2, fy + fh / 2, fh * 0.46), "#4a4f55"); put(3, "#15171a", disc(x + ww / 2, fy + fh * 0.4, fh * 0.13) + rect(x + ww / 2 - 0.7, fy + fh * 0.4, 1.4, fh * 0.32)); break;
      case "lcdw": put(2, "#101215", rect(x, fy, ww, fh, 2.4), "#565c63"); put(3, it.color ?? "#2946c8", rect(x + 16, fy + 4.5, ww - 32, fh - 9, 0.8), "#0a0c12"); put(4, "#ffffff22", rect(x + 17, fy + 5.2, ww - 34, 2)); put(3, "#1d2024", [x + 8, x + ww - 8].map((cx) => disc(cx, fy + fh * 0.28, 4) + disc(cx, fy + fh * 0.72, 4)).join(""), "#c9cdd1", 0.8);
        put(4, "#c9cdd1", [x + 8, x + ww - 8].map((cx) => [0.28, 0.72].map((q) => `M${r1(cx - 1.5)} ${r1(fy + fh * q + 1.1)}l1.5 -2.4l1.5 2.4z`).join("")).join("")); break;
      case "lcdr": put(2, "#c23a40", rect(x, fy, ww, fh, 2.6), "#7d1d22"); put(3, "#8f9b86", rect(x + 4, fy + 4, ww - 8, fh * 0.42, 0.8), "#2b2f28"); put(3, "#cfd2d5", [0, 1, 2, 3].map((k) => disc(x + 7.5 + k * ((ww - 15) / 3), fy + fh * 0.78, 3)).join(""), "#7d1d22"); break;
      case "vent": if (sheet) put(2, "#17191c", squares(x, y, ww, hh, 4.6, 1.5)); else { put(1, c.dark, rect(x, y, ww, hh, 1)); put(2, "#33373c", hex(x + 1, y + 1, ww - 2, hh - 2, 5)); } break;
      case "fan": each((px) => fan(px, y, one, hh, sheet ? "#7d838a" : "#565b61")); break;
      case "slot": each((_px, i) => { const sh = hh / it.n; put(2, "#9da2a7", rect(x, y + i * sh + 0.8, ww, sh - 1.6, 1.4), METAL_EDGE); put(3, "#17191c", squares(x + 5, y + i * sh + 2.4, ww - 10, sh - 4.8, 2.8, 1.1)); }); break;
      case "card": each((_px, i) => { const sh = hh / it.n; face(1, x, y + i * sh + 0.5, ww, sh - 1, sheet ? "#c9cdd1" : c.tray, sheet ? METAL_EDGE : c.edge); put(2, c.latch, rect(x + 1.5, y + i * sh + 2.5, 5, sh - 5, 1) + rect(x + ww - 6.5, y + i * sh + 2.5, 5, sh - 5, 1)); put(3, "#33373c", hex(x + 12, y + i * sh + sh * 0.25, ww - 24, sh * 0.5, 4.4)); }); break;
      case "slotv": each((px) => { put(2, "#9da2a7", rect(px + 1, y, one - 2, hh, 1.4), METAL_EDGE); put(3, "#17191c", squares(px + 3, y + 5, one - 6, hh - 10, 2.8, 1.1)); }); break;
      case "grip": put(2, c.dark, rect(x + 3, y + 1, ww - 6, hh - 1, 3), "#4a4f55"); break;
      case "name": name = { x: r1(x + 2), y: r1(y + hh / 2), size: r1(Math.min(8, hh)), max: r1(ww - 4), fill: mono ? "currentColor" : it.color ?? c.text }; break;
      case "bar": put(2, "#dfe9f4", rect(x + ww / 2 - 1.7, fy, 3.4, fh, 1.6)); put(3, "#2f9bff", rect(x + ww / 2 - 1.7, fy, 3.4, fh / 2, 1.6)); break;
      case "led": for (let i = 0; i < it.n; i++) put(3, LED, rect(x + ww / 2 - 1.3, fy + (i + 0.5) * (fh / it.n) - 0.7, 2.6, 1.4, 0.6)); break;
      case "pwr": { const cx = x + ww / 2, cy = fy + fh / 2, dell = c.bay === "dell" || c.bay === "tab", q = fh * 0.24; put(2, "#0d0e10", dell ? disc(cx, cy, fh * 0.46) : rect(cx - fh * 0.46, fy + fh * 0.04, fh * 0.92, fh * 0.92, 1.8), "#5a5f65");
        put(3, "none", `M${r1(cx - q * 0.7)} ${r1(cy - q * 0.7)}a${r1(q)} ${r1(q)} 0 1 0 ${r1(q * 1.4)} 0` + line(cx, cy - q * 1.25, 0, q), dell ? LED : "#4aa8ff", 0.9); break; }
      case "rj": each((px, i) => { const X = px + 0.4; socket("rj", X, fy, one - 0.8, fh); put(2, METAL, rect(X, fy, one - 0.8, fh, 0.6), METAL_EDGE); put(3, HOLE, `M${r1(X + 2)} ${r1(fy + fh - 1.6)}v${r1(3.4 - fh + 1.6)}h2.8v-1.6h${r1(one - 10.4)}v1.6h2.8v${r1(fh - 5)}z`);
        put(4, "none", Array.from({ length: 7 }, (_, k) => line(X + 3.6 + k * 1.3, fy + fh - 1.9, 0, -2.2)).join(""), "#c79a3a", 0.5); put(4, LED, rect(X + 0.9, fy + 0.8, 2.6, 1.4)); put(4, i % 2 ? LED : "#e6a21c", rect(X + one - 4.3, fy + 0.8, 2.6, 1.4)); }); break;
      case "sfp": case "qsfp": case "stack": each((px) => { socket(it.kind as "sfp", px + 0.4, fy, one - 0.8, fh); put(2, METAL, rect(px + 0.4, fy, one - 0.8, fh, 0.5), METAL_EDGE); put(3, HOLE, rect(px + 1.5, fy + 1.2, one - 3, fh - 3)); put(4, "#666c73", rect(px + 3.4, fy + fh - 3.4, one - 6.8, 1.4)); }); break;
      case "bnc": each((px) => { const cx = px + one / 2, cy = fy + fh / 2, r = Math.min(one, fh) / 2 - 0.5; socket("bnc", cx - r, cy - r, 2 * r, 2 * r); put(2, METAL, disc(cx, cy, r), METAL_EDGE); put(3, "#e4e2da", disc(cx, cy, r * 0.62), METAL_EDGE); put(4, HOLE, disc(cx, cy, r * 0.22)); }); break;
      case "idc": each((px) => { socket("idc", px + 0.4, fy, one - 0.8, fh); put(2, "#d9dcdf", rect(px + 0.4, fy, one - 0.8, fh, 0.6), METAL_EDGE); put(3, HOLE, [0, 1, 2, 3].map((k) => rect(px + 1.8 + k * ((one - 3.6) / 4) + 0.5, fy + 2, 1.2, fh - 4)).join("")); }); break;
      case "usb": each((px) => { socket("usb", px + 0.4, fy, one - 0.8, fh); put(2, METAL, rect(px + 0.4, fy, one - 0.8, fh, 0.5), METAL_EDGE); put(3, HOLE, rect(px + 1.4, fy + 1, one - 2.8, fh - 2)); put(4, "#2f7bd6", rect(px + 2, fy + 1.5, one - 4, 2)); }); break;
      case "usbc": each((px) => { const X = px + 0.2, k = one - 0.4; socket("usb", X, fy, k, fh); put(2, METAL, rect(X, fy, k, fh, 1.8), METAL_EDGE); put(3, HOLE, rect(X + 1.2, fy + 0.9, k - 2.4, fh - 1.8, 0.9)); }); break;
      case "usbv": socket("usb", x + (ww - 6.4) / 2, fy, 6.4, fh); put(2, METAL, rect(x + (ww - 6.4) / 2, fy, 6.4, fh, 0.5), METAL_EDGE); put(3, HOLE, rect(x + (ww - 6.4) / 2 + 1, fy + 1, 4.4, fh - 2)); put(4, "#2f7bd6", rect(x + (ww - 6.4) / 2 + 1.5, fy + 1.7, 2, fh - 3.4)); break;
      case "vgav": put(2, METAL, rect(x, fy, ww, fh, 1.8), METAL_EDGE); put(3, "#2360b8", rect(x + 1.6, fy + 3.4, ww - 3.2, fh - 6.8, 1.2), "#22262b"); break;
      case "vga": case "com": if (it.n > 1) { each((px) => paint({ ...it, n: 1 }, px + 0.5, y, one - 1, hh)); break; } { if (it.kind === "com") socket("com", x, fy, ww, fh); put(2, METAL, rect(x, fy, ww, fh, 1.8), METAL_EDGE); put(3, it.kind === "vga" ? "#2360b8" : "#158a83", `M${r1(x + 4.6)} ${r1(fy + 1.4)}h${r1(ww - 9.2)}l-1.6 ${r1(fh - 2.8)}h${r1(12.4 - ww)}z`, "#22262b");
        put(3, "#7a8087", disc(x + 2.2, fy + fh / 2, 1.1) + disc(x + ww - 2.2, fy + fh / 2, 1.1)); put(4, "#0c0e10", [0, 1, 2, 3, 4].map((k) => disc(x + ww / 2 + (k - 2) * 2.4, fy + fh * 0.38, 0.5) + disc(x + ww / 2 + (k - 2) * 2.4, fy + fh * 0.62, 0.5)).join("")); break; }
      case "iec": each((px) => { socket("iec", px + 0.5, fy, one - 1, fh); iec(px + 0.5, fy, one - 1, fh); }); break;
      case "iecl": case "nema": case "schuko": case "twist": each((px) => { socket("iec", px + 0.5, fy, one - 1, fh); outlet(it.kind, px + 0.5, fy, one - 1, fh); }); break;
      case "rps": socket("rps", x, fy, ww, fh); put(2, "#17191c", rect(x, fy, ww, fh, 1.4), "#50555b"); put(3, "#050607", Array.from({ length: 10 }, (_, k) => rect(x + 4 + k * ((ww - 8) / 10), fy + 4, 2.6, 3.4) + rect(x + 4 + k * ((ww - 8) / 10), fy + fh - 7.4, 2.6, 3.4)).join("")); break;
      case "lcd": put(2, "#0b0c0e", rect(x, fy, ww, fh, 1.6), "#4a4f55"); put(3, "#1f5fa8", rect(x + 4, fy + 3, ww - 8, fh * 0.46, 0.8)); put(3, "#5a6067", [0, 1, 2, 3].map((k) => rect(x + 5 + k * ((ww - 10) / 4), fy + fh * 0.72, (ww - 10) / 4 - 2, 3, 1)).join("")); break;
      case "disp": put(2, "#10131c", rect(x + (ww - fh) / 2, fy, fh, fh, 2), "#4a4f55"); put(3, "none", disc(x + ww / 2, fy + fh / 2, fh * 0.24), "#4d8df0", 1.4); break;
      case "dct": each((px) => { socket("dc", px + 0.4, fy, one - 0.8, fh); terminal(px + 0.4, fy, one - 0.8, fh); }); break;
      case "dc": socket("dc", x + ww / 2 - 5.4, fy + fh / 2 - 5.4, 10.8, 10.8); put(3, "#060708", disc(x + ww / 2, fy + fh / 2, 5.4), "#858b92", 1.4); put(4, "#c9cdd1", disc(x + ww / 2, fy + fh / 2, 1.4)); break;
      case "psu": case "psud": each((px) => { const ih = Math.min(21, hh * 0.6), X = px + 1, pw = one - 2; face(1, X, y, pw, hh, "#d2d5d8", METAL_EDGE); put(3, c.latch, rect(X + 1.6, y + hh * 0.28, 5.4, hh * 0.44, 0.8)); socket("psu", X + 8.6, y + (hh - ih) / 2, 26, ih); (it.kind === "psu" ? iec : terminal)(X + 8.6, y + (hh - ih) / 2, 26, ih); fan(X + 37, y, pw - 38, hh, "#9ba1a7"); }); break;
    }
  };

  let name = null as Plate["name"];
  const panel = eared && !!c.panelEars && !c.cover;                             // 伺服器：電源鍵、燈號做在兩側的耳朵上，左右兩欄就是耳朵
  const ear = eared && !panel && !c.cover ? (PANEL_W - CHASSIS_W) / 2 : 0;
  let area: Region | null = null;
  if (shape) area = shape.paint({ put, rect, disc, line, hex, mono }, w, h, side === "rear");
  else put(0, sheet ? back : c.body, rect(ear + 0.3, 0.3, w - 2 * ear - 0.6, h - 0.6, u ? (ear ? 0 : 2) : 6), "#000", 0.6);
  if (ear) for (const right of [false, true]) {                     // 耳朵從機箱兩側往外伸，長孔對著機櫃的孔位
    const at = (PANEL_W - HOLE_SPACING) / 2, cx = right ? w - at : at;
    face(0, right ? w - ear - 0.3 : 0.3, 0.3, ear, h - 0.6, c.ear, "#000", 2);
    put(2, c.hole ?? "#e9ebed", (h > 60 ? [9, h - 9] : [h / 2]).map((ey) => rect(cx - 5, ey - 3, 10, 6, 3)).join(""));
  }
  if (shape && !area) return { sockets, bays, w, h, shapes: layers.flatMap((l) => (l ? [...l.values()] : [])), name };
  const x0 = area ? area[0] : ear ? ear + 2.5 : u ? 3 : 7, y0 = area ? area[1] : u ? 2 : 8, iw = area ? area[2] : w - 2 * x0, ih = area ? area[3] : h - 2 * y0;
  if (box && !shape && !c.foam) { put(1, c.hole || c.own ? c.body : side === "front" ? "#1b1d1f" : "#202225", rect(3, 4, w - 6, h - 8, 4), c.hole ? "#9aa0a6" : c.own ? tone(c.body, 0.6) : "#000"); }
  if (c.foam && !sheet) foam(ear ? ear + 1 : u ? 1 : 4, u ? 1 : 2, w - 2 * (ear ? ear + 1 : u ? 1 : 4), h - (u ? 2 : 4), c.body);
  for (const [fill, at] of [[c.top, 1], [c.bottom, h - 4.6]] as [string | undefined, number][]) if (fill && side === "front") put(2, fill, rect(ear + 0.8, at, w - 2 * ear - 1.6, 3.2, 0.6));
  const all = spec.split("|"), cols = (u && side === "front" && !ears && c.panelEars && all.length > 2 ? all.slice(1, -1) : all).map((t) => t.split("/").map((row) => row.trim().split(/\s+/).filter(Boolean).map(parse)));
  share(cols.map((rows, i) => (panel && (!i || i === cols.length - 1) ? 22 : colW(rows))), iw, 3).forEach(([cx, cw], ci) => {
    if (panel && (!ci || ci === cols.length - 1)) face(0, ci ? w - 26.3 : 0.3, 0.3, 26, h - 0.6, c.ear, "#000", 2);
    const rows = cols[ci];
    share(rows.map(rowH), ih, 2).forEach(([ry, rh], ri) => {
      const base = rows[ri].find((i) => i.kind === "panel");
      if (base) { rows[ri] = rows[ri].filter((i) => i !== base); put(2, base.color ?? c.body, rect(x0 + cx + 1, y0 + ry - 1, cw - 2, rh + 2, 4), tone(base.color ?? c.body, 0.55), 0.8); put(3, "#ffffff30", rect(x0 + cx + 4, y0 + ry - 0.6, cw - 8, 0.8)); }
      share(rows[ri].map((i) => i.w), cw, 3).forEach(([px, pw], k) => paint(rows[ri][k], x0 + cx + px, y0 + ry, pw, rh));
    });
  });
  return { sockets, bays, w, h, shapes: layers.flatMap((l) => (l ? [...l.values()] : [])), name };
}
