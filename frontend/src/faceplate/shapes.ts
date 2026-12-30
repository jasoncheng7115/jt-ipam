/**
 * 非機架式設備的外形：攝影機、基地台、桌上型、導軌式、直立式 PDU……。外形代號由後端匯入型號庫時判斷
 * （services/device_shape.py），這裡畫輪廓，並回傳中間可以放零件（插孔、燈、型號）的範圍；零件的描述在 SPEC。
 * 攝影機的「背面」畫安裝底座與接線尾端：網路孔在尾線上，不在機身上。
 */
import { bagPaths, BAG_SIZE, SEAL, seam } from "./bag";

export interface Art {
  put: (z: number, fill: string, d: string, stroke?: string, sw?: number) => void;
  rect: (x: number, y: number, w: number, h: number, r?: number) => string;
  disc: (cx: number, cy: number, r: number) => string;
  line: (x: number, y: number, dx: number, dy: number) => string;
  hex: (x: number, y: number, w: number, h: number, s: number) => string;
  mono: boolean;
}
export type Region = [x: number, y: number, w: number, h: number];
type Paint = (a: Art, w: number, h: number, rear: boolean) => Region | null;

const WHITE = "#eceeef", SHADE = "#d3d6d9", EDGE = "#8d9399", DARK = "#1b1d20", GLASS = "#0c1016", STEEL = "#aeb3b8";

/** 鏡頭：外圈、玻璃、反光 */
const lens = (a: Art, cx: number, cy: number, r: number) => {
  a.put(4, "#2a2d31", a.disc(cx, cy, r), "#000", 0.8);
  a.put(5, GLASS, a.disc(cx, cy, r * 0.72), "#50565d", 0.8);
  a.put(6, "#23344a", a.disc(cx, cy, r * 0.4), "#0a0d12", 0.6);
  a.put(7, "#ffffff55", a.disc(cx - r * 0.22, cy - r * 0.24, r * 0.12));
};
const leds = (a: Art, cx: number, cy: number, r: number, n: number, size: number) =>
  a.put(5, "#4a1f24", Array.from({ length: n }, (_, i) => { const t = (i / n) * Math.PI * 2 + 0.3; return a.disc(cx + Math.cos(t) * r, cy + Math.sin(t) * r, size); }).join(""), "#1a0c0e", 0.4);
/** 攝影機背面：底座、螺絲孔、尾線；尾線末端是插孔 */
const pigtail = (a: Art, w: number, h: number, round = true): Region => {
  const d = Math.min(w, h) * 0.9, cx = d / 2 + 2, cy = h / 2;
  a.put(1, SHADE, round ? a.disc(cx, cy, d / 2) : a.rect(2, h / 2 - d / 2, d, d, 6), EDGE, 0.8);
  a.put(2, "#6d737a", [0.6, 2.2, 3.7, 5.3].map((t) => a.disc(cx + Math.cos(t) * d * 0.36, cy + Math.sin(t) * d * 0.36, 2)).join(""), "#4a4f55", 0.5);
  a.put(2, "#3a3f45", a.disc(cx, cy, d * 0.12), "#22262a", 0.6);
  const x = cx + d / 2 + 6;
  a.put(3, "none", `M${cx} ${cy}C${cx + d * 0.3} ${cy} ${cx + d * 0.4} ${cy + 6} ${x} ${cy}`, "#2a2d31", 5);
  a.put(1, "#2f3338", a.rect(x, cy - 13, w - x - 2, 26, 3), "#1a1c1f", 0.8);
  return [x + 3, cy - 12, w - x - 8, 24];
};

const SHAPES: Record<string, { size: [number, number]; rearSize?: [number, number]; spec: string; rear: string; look: string; paint: Paint }> = {};
const add = (name: string, w: number, h: number, paint: Paint, spec = "", rear = "@ports dc", look = "plain") => { SHAPES[name] = { size: [w, h], ...(rear === "@ports dc" ? { rearSize: [170, 90] as [number, number] } : {}), spec, rear, look, paint }; };

add("cam-bullet", 210, 90, (a, w, h, rear) => {
  if (rear) return pigtail(a, w, h);
  a.put(1, SHADE, `M${w - 52} ${h * 0.5}l18 26h16v-18l-14 -8z` + a.rect(w - 22, h * 0.32, 14, h * 0.56, 3), EDGE, 0.8);         // 支架與底座
  a.put(2, WHITE, a.rect(26, h * 0.2, w - 74, h * 0.44, 12), EDGE, 0.8);
  a.put(3, WHITE, `M10 ${h * 0.14}h${w - 66}q8 0 8 8v4H18q-8 0 -8 -8z`, EDGE, 0.8);                                                // 遮陽罩
  a.put(3, DARK, a.rect(18, h * 0.2, 16, h * 0.44, 5), "#000", 0.6); a.put(4, GLASS, a.rect(16, h * 0.27, 7, h * 0.3, 3), "#50565d", 0.6);
  a.put(3, "none", a.line(w * 0.36, h * 0.24, 0, h * 0.36) + a.line(w * 0.62, h * 0.24, 0, h * 0.36), "#c2c6ca", 1);
  return null;
});
add("cam-dome", 130, 100, (a, w, h, rear) => {
  if (rear) return pigtail(a, w, h);
  a.put(1, WHITE, a.rect(w * 0.12, 6, w * 0.76, h * 0.28, 6), EDGE, 0.8); a.put(1, SHADE, a.rect(w * 0.08, h * 0.3, w * 0.84, h * 0.13, 4), EDGE, 0.8);
  a.put(2, "#3a4048", `M${w * 0.18} ${h * 0.43}h${w * 0.64}a${w * 0.32} ${w * 0.32} 0 0 1 ${-w * 0.64} 0z`, "#15181b", 0.8);
  lens(a, w * 0.5, h * 0.62, w * 0.12); a.put(8, "#ffffff22", `M${w * 0.24} ${h * 0.48}q4 20 18 30l4 -3q-13 -10 -15 -27z`);
  return null;
});
add("cam-turret", 120, 120, (a, w, h, rear) => {
  if (rear) return pigtail(a, w, h);
  a.put(1, WHITE, a.disc(w / 2, h / 2, w * 0.47), EDGE, 0.8); a.put(2, SHADE, a.disc(w / 2, h / 2, w * 0.39), "#b1b6bb", 0.8);
  a.put(3, WHITE, a.disc(w / 2, h / 2, w * 0.34), EDGE, 0.8); a.put(4, DARK, a.disc(w / 2, h / 2, w * 0.25), "#000", 0.6);
  lens(a, w / 2, h * 0.44, w * 0.12); a.put(5, "#dfe3e6", a.rect(w * 0.37, h * 0.61, w * 0.26, h * 0.07, 3), "#6d747b", 0.5);
  return null;
});
add("cam-ptz", 130, 170, (a, w, h, rear) => {
  if (rear) return pigtail(a, w, h);
  a.put(1, SHADE, a.rect(w * 0.36, 4, w * 0.28, h * 0.2, 4), EDGE, 0.8);
  a.put(2, WHITE, `M${w * 0.16} ${h * 0.5}v${-h * 0.12}q0 ${-h * 0.18} ${w * 0.34} ${-h * 0.18}t${w * 0.34} ${h * 0.18}v${h * 0.12}z`, EDGE, 0.8);
  a.put(1, DARK, a.disc(w / 2, h * 0.64, w * 0.33), "#000", 0.8); a.put(6, WHITE, a.rect(w * 0.16, h * 0.45, w * 0.68, h * 0.06, 4), EDGE, 0.8);
  a.put(3, "#2c3035", a.rect(w * 0.36, h * 0.56, w * 0.28, h * 0.26, 8), "#000", 0.6); lens(a, w / 2, h * 0.67, w * 0.12); leds(a, w / 2, h * 0.67, w * 0.2, 8, 2.4);
  return null;
});
add("cam-box", 190, 80, (a, w, h, rear) => {
  if (rear) { a.put(1, "#3a3f45", a.rect(40, 4, 110, h - 8, 5), "#1a1c1f", 0.8); return [44, 8, 102, h - 16]; }
  a.put(1, "#d9dcdf", a.rect(56, h * 0.12, w - 62, h * 0.72, 5), EDGE, 0.8); a.put(2, DARK, a.rect(30, h * 0.2, 28, h * 0.56, 4), "#000", 0.6);
  a.put(2, "#2c3035", a.rect(12, h * 0.15, 20, h * 0.66, 4), "#000", 0.6); a.put(3, "#5a6067", [0, 1, 2, 3].map((i) => a.rect(33 + i * 6, h * 0.24, 2, h * 0.48)).join("")); a.put(3, GLASS, a.rect(8, h * 0.24, 6, h * 0.48, 3), "#50565d", 0.6);
  a.put(2, "#8f959b", a.rect(w * 0.52, h * 0.84, 24, 8, 1), "#6d737a", 0.6);
  return null;
}, "", "_ @ports dc");
add("cam-fisheye", 120, 120, (a, w, h, rear) => {
  if (rear) return pigtail(a, w, h);
  a.put(1, WHITE, a.disc(w / 2, h / 2, w * 0.47), EDGE, 0.8); a.put(2, DARK, a.disc(w / 2, h / 2, w * 0.3), "#000", 0.8); lens(a, w / 2, h / 2, w * 0.13);
  a.put(3, "#5a6067", [0, 1, 2].map((i) => a.disc(w / 2 + (i - 1) * 6, h * 0.86, 1)).join("")); a.put(3, "#6be02f", a.disc(w * 0.5, h * 0.16, 1.6));
  return null;
});
add("cam-cube", 90, 110, (a, w, h, rear) => {
  if (rear) { a.put(1, WHITE, a.rect(8, 4, w - 16, h * 0.76, 14), EDGE, 0.8); return [12, h * 0.42, w - 24, 26]; }
  a.put(1, SHADE, a.rect(w * 0.42, h * 0.76, w * 0.16, h * 0.16) + a.rect(w * 0.2, h * 0.9, w * 0.6, h * 0.07, 4), EDGE, 0.8);
  a.put(2, WHITE, a.rect(8, 4, w - 16, h * 0.76, 14), EDGE, 0.8); a.put(3, DARK, a.rect(16, 12, w - 32, h * 0.6, 10), "#000", 0.6); lens(a, w / 2, h * 0.34, w * 0.18);
  a.put(4, "#4aa8ff", a.disc(w / 2, h * 0.6, 1.8));
  return null;
}, "", "_ @ports dc _");
add("cam-multi", 170, 120, (a, w, h, rear) => {
  if (rear) return pigtail(a, w, h);
  a.put(1, DARK, `M${w * 0.09} ${h * 0.36}h${w * 0.82}q0 ${h * 0.52} ${-w * 0.41} ${h * 0.52}t${-w * 0.41} ${-h * 0.52}z`, "#000", 0.8);
  a.put(2, WHITE, a.rect(w * 0.05, h * 0.1, w * 0.9, h * 0.3, h * 0.12), EDGE, 0.8);
  for (const [t, y] of [[0.21, 0.54], [0.4, 0.63], [0.6, 0.63], [0.79, 0.54]]) { a.put(3, "#2c3035", a.disc(w * t, h * y, w * 0.085), "#4b5259", 0.6); lens(a, w * t, h * y, w * 0.06); }
  return null;
});
/** 雲台定位式：立柱上的旋轉座，兩側各掛一個機身（可見光與熱像） */
add("cam-pos", 170, 170, (a, w, h, rear) => {
  if (rear) return pigtail(a, w, h);
  a.put(1, SHADE, a.rect(w * 0.2, h * 0.34, w * 0.6, h * 0.09) + a.rect(w * 0.38, h * 0.72, w * 0.24, h * 0.24, 4), EDGE, 0.8); a.put(2, WHITE, a.rect(w * 0.36, h * 0.26, w * 0.28, h * 0.48, 8), EDGE, 0.8);
  for (const x of [0.04, 0.66]) {
    a.put(3, WHITE, a.rect(w * x, h * 0.2, w * 0.3, h * 0.36, 7), EDGE, 0.8); a.put(4, DARK, a.rect(w * (x + 0.035), h * 0.24, w * 0.23, h * 0.28, 5), "#000", 0.6);
    lens(a, w * (x + 0.15), h * 0.38, w * 0.085);
  }
  return null;
});
add("cam-pinhole", 150, 70, (a, w, h, rear) => {
  if (rear) return pigtail(a, w, h, false);
  a.put(1, "#3a3f45", a.rect(w * 0.42, 8, w * 0.54, h - 16, 4), "#1a1c1f", 0.8); a.put(2, DARK, a.rect(8, h * 0.3, 22, h * 0.4, 4), "#000", 0.6); a.put(3, GLASS, a.disc(12, h / 2, 4), "#50565d", 0.6);
  a.put(1, "none", `M30 ${h / 2}q18 14 ${w * 0.42 - 30} 0`, "#2a2d31", 3); a.put(2, "#6be02f", a.disc(w * 0.88, h * 0.3, 1.6));
  return null;
});
add("cam", 150, 90, (a, w, h, rear) => {
  if (rear) return pigtail(a, w, h);
  a.put(1, WHITE, a.rect(w * 0.1, h * 0.12, w * 0.8, h * 0.76, h * 0.2), EDGE, 0.8);
  a.put(2, DARK, a.disc(w / 2, h / 2, h * 0.31), "#000", 0.6); lens(a, w / 2, h / 2, h * 0.18); leds(a, w / 2, h / 2, h * 0.25, 10, 1.7);
  return null;
});
add("intercom", 110, 210, (a, w, h, rear) => {
  a.put(1, rear ? "#8f959b" : "#c5c9cd", a.rect(4, 4, w - 8, h - 8, 10), EDGE, 0.8);
  if (rear) return [12, h * 0.62, w - 24, 30];
  a.put(2, DARK, a.rect(12, 14, w - 24, h * 0.42, 6), "#000", 0.6); lens(a, w / 2, h * 0.18, 12); a.put(3, "#33373c", a.hex(w * 0.3, h * 0.32, w * 0.4, 16, 4.5));
  a.put(3, "#eceeef", a.disc(w / 2, h * 0.7, 19), EDGE, 1.4); a.put(4, "#4aa8ff", a.disc(w / 2, h * 0.7, 5));
  return null;
}, "", "_ @ports dc _");
add("reader", 90, 130, (a, w, h, rear) => {
  a.put(1, rear ? "#8f959b" : "#2a2d31", a.rect(4, 4, w - 8, h - 8, 10), "#111", 0.8);
  if (rear) return [8, h * 0.4, w - 16, 26];
  a.put(2, "none", a.disc(w / 2, h * 0.42, 16) + a.disc(w / 2, h * 0.42, 9), "#7fd0ff", 1.6);
  return null;
}, "", "_ @ports dc _");
add("ap", 200, 200, (a, w, h, rear) => {
  a.put(1, rear ? SHADE : WHITE, a.rect(3, 3, w - 6, h - 6, 38), EDGE, 0.8);
  if (rear) { a.put(2, STEEL, a.rect(w * 0.24, h * 0.14, w * 0.52, h * 0.44, 8), EDGE, 0.8); a.put(3, "#5a6067", a.disc(w * 0.34, h * 0.26, 4) + a.disc(w * 0.66, h * 0.26, 4) + a.disc(w * 0.34, h * 0.47, 4) + a.disc(w * 0.66, h * 0.47, 4)); return [16, h * 0.68, w - 32, 30]; }
  a.put(2, "#f6f7f8", a.rect(16, 16, w - 32, h - 32, 32), "#c9cdd1", 0.8); a.put(3, "none", a.disc(w / 2, h / 2, 17), "#4aa8ff", 2);
  return null;
}, "", "_ @ports dc _");
add("dish", 200, 200, (a, w, h, rear) => {
  a.put(1, rear ? SHADE : WHITE, a.disc(w / 2, h / 2, w * 0.47), EDGE, 0.8);
  if (rear) { a.put(2, STEEL, a.rect(w * 0.3, h * 0.26, w * 0.4, h * 0.4, 8), EDGE, 0.8); a.put(1, "#8f959b", a.rect(w * 0.46, h * 0.66, w * 0.08, h * 0.3, 2), "#6d737a", 0.8); return [w * 0.3, h * 0.38, w * 0.4, 26]; }
  a.put(2, "none", a.disc(w / 2, h / 2, w * 0.36) + a.disc(w / 2, h / 2, w * 0.24), "#c9cdd1", 1); a.put(3, WHITE, a.rect(w * 0.4, h * 0.36, w * 0.2, h * 0.28, 10), EDGE, 0.8); a.put(4, "#4aa8ff", a.disc(w / 2, h * 0.58, 1.8));
  return null;
}, "", "_ @ports dc _");
add("panel", 100, 260, (a, w, h, rear) => {
  a.put(1, rear ? SHADE : WHITE, a.rect(3, 3, w - 6, h - 6, 14), EDGE, 0.8);
  if (rear) { a.put(2, STEEL, a.rect(w * 0.2, h * 0.26, w * 0.6, 12, 3) + a.rect(w * 0.2, h * 0.5, w * 0.6, 12, 3), EDGE, 0.8); return [10, h * 0.8, w - 20, 26]; }
  a.put(2, "#6be02f", [0, 1, 2, 3].map((i) => a.disc(w * 0.38 + i * 8, h * 0.9, 1.6)).join(""));
  return null;
}, "", "_ @ports dc _");
const box = (body: string, edge: string, r: number, foot = false): Paint => (a, w, h) => {
  a.put(1, body, a.rect(1, 1, w - 2, h - (foot ? 5 : 2), r), edge, 0.8);
  if (foot) a.put(0, "#111", a.rect(w * 0.08, h - 5, 14, 4, 1) + a.rect(w * 0.92 - 14, h - 5, 14, 4, 1));
  return [6, 4, w - 12, h - (foot ? 11 : 8)];
};
add("desk", 220, 44, box("#33373c", "#111", 4, true), "name led2 / @ports _", "_ @dc");
add("mini", 150, 52, box("#2a2d31", "#111", 7, true), "name / pwr _ usb usb", "@ports _ @dc");
add("inject", 130, 48, box("#d9dcdf", EDGE, 5), "name led1 / @ports _", "_ @dc", "netwhite");
add("din", 74, 150, (a, w, h, rear) => {
  a.put(1, rear ? "#9da3a9" : "#4a5057", a.rect(1, 1, w - 2, h - 2, 3), "#1a1c1f", 0.8);
  if (rear) { a.put(2, STEEL, a.rect(0.5, h * 0.4, w - 1, h * 0.2), EDGE, 0.8); return null; }
  a.put(2, "#2d8f6f", a.rect(8, 3, w - 16, 9, 1), "#16503d", 0.6); a.put(3, "#c9cdd1", [0, 1, 2, 3].map((i) => a.disc(14 + i * ((w - 28) / 3), 7.5, 1.8)).join(""));
  return [5, 16, w - 10, h - 22];
}, "led3 name / @ports / _ @dc", "_");
add("module", 400, 42, (a, w, h) => {
  a.put(1, "#b9bdc1", a.rect(1, 1, w - 2, h - 2, 2), "#5a6067", 0.8);
  a.put(2, "#2f6fb0", a.rect(3, 5, 11, h - 10, 2) + a.rect(w - 14, 5, 11, h - 10, 2), "#173d63", 0.6);
  return [18, 3, w - 36, h - 6];
}, "name vent / @ports _", "vent", "netwhite");
add("tower", 180, 400, (a, w, h, rear) => {
  a.put(1, rear ? "#aeb2b7" : "#1f2124", a.rect(1, 1, w - 2, h - 2, 6), "#000", 0.8);
  return [8, 8, w - 16, h - 16];
}, "name / pwr led2 _ usb usb / vent / vent", "@psu / @ports _ / slot4 / vent");
add("ups", 150, 210, (a, w, h, rear) => {
  a.put(1, rear ? "#2d3033" : "#1f2124", a.rect(1, 1, w - 2, h - 2, 8), "#000", 0.8);
  return [8, 8, w - 16, h - 16];
}, "name / lcd / vent", "@outlets / @in @ports _ / fan1");
add("strip", 900, 52, (a, w, h) => {
  a.put(1, "#1d1f22", a.rect(1, 1, w - 2, h - 2, 3), "#000", 0.8); a.put(2, "#8f959b", a.disc(6, h / 2, 2) + a.disc(w - 6, h / 2, 2));
  return [12, 3, w - 24, h - 6];
}, "@in name | @outlets | lcd @ports", "_");
add("board", 170, 120, (a, w, h, rear) => {
  a.put(1, "#1f6b45", a.rect(1, 1, w - 2, h - 2, 4), "#0d3a24", 0.8);
  a.put(2, "#d7c06a", a.disc(7, 7, 2.6) + a.disc(w - 7, 7, 2.6) + a.disc(7, h - 7, 2.6) + a.disc(w - 7, h - 7, 2.6), "#8a7633", 0.6);
  if (rear) return null;
  a.put(2, "#2a2d31", a.rect(w * 0.36, h * 0.16, 34, 34, 2), "#000", 0.6); a.put(2, "#111", a.rect(w * 0.7, h * 0.12, 6, 44) + a.rect(w * 0.76, h * 0.12, 6, 44)); a.put(3, "#3a3f45", a.rect(w * 0.36 + 6, h * 0.16 + 6, 22, 22, 1));
  return [4, h * 0.56, w - 8, h * 0.4];
}, "@ports _ @dc", "");
add("nas", 200, 166, box("#17191b", "#000", 6), "name / @bays | led4 / _ / pwr", "fan2 / @ports _ / _ @dc");
add("printer", 260, 220, (a, w, h, rear) => {
  a.put(1, "#d9dcdf", a.rect(4, 40, w - 8, h - 44, 8), EDGE, 0.8); a.put(1, "#3a3f45", a.rect(20, 14, w - 40, 30, 6), "#1a1c1f", 0.8);
  if (rear) return [14, h * 0.62, w - 28, 30];
  a.put(2, DARK, a.rect(30, 78, w - 60, 26, 3), "#000", 0.6); a.put(2, "#1f5fa8", a.rect(w * 0.6, 50, 44, 20, 3), "#12365f", 0.6);
  a.put(2, "none", a.line(10, 130, w - 20, 0) + a.line(10, 168, w - 20, 0), "#9aa0a6", 1); a.put(3, "#8f959b", a.rect(w / 2 - 24, 144, 48, 7, 3) + a.rect(w / 2 - 24, 184, 48, 7, 3));
  return [14, 112, w - 28, 12];
}, "name", "_ @ports _ @dc", "netwhite");
add("phone", 200, 190, (a, w, h, rear) => {
  a.put(1, "#23262a", a.rect(4, 4, w - 8, h - 8, 12), "#000", 0.8);
  if (rear) return [14, h * 0.4, w - 28, 30];
  a.put(2, "#34383d", a.rect(12, 14, 36, h - 28, 16), "#111", 0.8); a.put(2, "#1f5fa8", a.rect(62, 18, w - 80, 58, 4), "#0c2440", 0.8);
  a.put(3, "#5a6067", Array.from({ length: 12 }, (_, i) => a.rect(68 + (i % 3) * 26, 92 + Math.floor(i / 3) * 19, 20, 12, 3)).join("") + [0, 1, 2, 3].map((i) => a.rect(152, 92 + i * 19, 28, 12, 3)).join(""));
  return null;
}, "", "_ @ports _ dc");

/** 零食包（放在機器上祈求平安的那一種）：自己設計的綠色包裝，不仿任何品牌，也不寫字。想換成真的那一包，請使用者自己上傳照片 */
const BAG = { body: "#2f9e4d", side: "#23803b", seal: "#278c43", line: "#1b6a30", cream: "#fdf6dc", puff: "#f3c65a", crust: "#c98d25" };
add("snack", ...BAG_SIZE.snack, (a, w, h, rear) => {
  const s = SEAL, { body, seals } = bagPaths("snack", w, h), puffs: [number, number, number][] = [[0.39, 0.5, 9], [0.53, 0.45, 10], [0.63, 0.54, 8.5], [0.47, 0.58, 10], [0.58, 0.64, 7.5], [0.37, 0.61, 7]];
  a.put(1, BAG.body, body, BAG.line, 1);
  a.put(2, BAG.seal, seals, BAG.line, 0.8);
  a.put(3, "none", [5, 8.5, 12].map((y) => a.line(9, y, w - 18, 0) + a.line(9, h - y, w - 18, 0)).join(""), BAG.side, 1);
  a.put(3, BAG.side, `M${w - 14} ${s}q9 ${h * 0.4} 0 ${h - 2 * s}h7q9 ${-h * 0.45} 0 ${-(h - 2 * s)}z`);                                                    // 右邊的陰影、左邊的亮面與封口下的皺摺
  a.put(3, "#ffffff3d", `M13 ${s + 6}q-7 ${h * 0.38} 0 ${h - 2 * s - 12}h7q-6 ${-h * 0.4} 0 ${-(h - 2 * s - 12)}z`);
  a.put(4, "none", [0.22, 0.4, 0.62, 0.8].map((t, i) => `M${w * t} ${s + 1}q${i % 2 ? 3 : -3} 7 0 ${12 + (i % 3) * 3}M${w * (1 - t)} ${h - s - 1}q${i % 2 ? -3 : 3} -7 0 ${-12 - (i % 3) * 3}`).join(""), BAG.side, 1.6);
  if (rear) {
    a.put(4, BAG.seal, a.rect(w * 0.46, s, w * 0.08, h - 2 * s), BAG.line, 0.7);                                                                             // 背面中間的直封口與成分欄（不寫字）
    a.put(5, BAG.cream, a.rect(w * 0.13, h * 0.36, w * 0.28, h * 0.36, 2) + a.rect(w * 0.59, h * 0.6, w * 0.27, h * 0.12, 2), BAG.line, 0.7);
    a.put(6, "none", Array.from({ length: 8 }, (_, i) => a.line(w * 0.16, h * (0.4 + i * 0.04), w * (i % 3 === 2 ? 0.14 : 0.22), 0)).join(""), "#8a9a86", 1.2);
    a.put(6, "#2b2f33", [0, 3, 5, 9, 11, 15, 18, 20, 24, 27, 31].map((x, i) => a.rect(w * 0.615 + x, h * 0.62, i % 3 ? 1.2 : 2, h * 0.08)).join(""));
    return null;
  }
  a.put(5, BAG.cream, `M${w * 0.5} ${h * 0.36}C${w * 0.86} ${h * 0.34} ${w * 0.9} ${h * 0.5} ${w * 0.84} ${h * 0.62}S${w * 0.62} ${h * 0.77} ${w * 0.46} ${h * 0.75}S${w * 0.1} ${h * 0.68} ${w * 0.14} ${h * 0.53}S${w * 0.3} ${h * 0.37} ${w * 0.5} ${h * 0.36}z`, "#d9cfa6", 1);
  puffs.forEach(([x, y, r], i) => { a.put(6 + (i % 2) * 2, BAG.puff, a.disc(w * x, h * y, r), BAG.crust, 1); a.put(7 + (i % 2) * 2, "#fff3c4", a.disc(w * x - r * 0.3, h * y - r * 0.35, r * 0.28)); });
  a.put(5, "#8bd45f", a.rect(w * 0.2, h * 0.2, w * 0.6, h * 0.055, 5) + a.rect(w * 0.3, h * 0.275, w * 0.4, h * 0.03, 3));                                    // 該寫品名的地方只留色塊
  return null;
}, "", "");
/** 同一包平放：從封口那一端看過去，兩面往中間收，中間一條封口 */
add("snack-flat", ...BAG_SIZE["snack-flat"], (a, w, h, rear) => {
  const m = seam(h), { body, seals } = bagPaths("snack-flat", w, h, rear);
  a.put(1, BAG.body, body, BAG.line, 1);
  a.put(2, "#ffffff3d", `M${w * 0.16} ${h * 0.24}Q${w * 0.24} ${h * 0.1} ${w * 0.38} ${h * 0.1}H${w * 0.6}q-${w * 0.2} ${h * 0.05} -${w * 0.42} ${h * 0.18}z`);
  a.put(2, BAG.side, `M${w * 0.14} ${h * 0.82}H${w * 0.86}Q${w * 0.8} ${h - 2} ${w * 0.72} ${h - 2}H${w * 0.28}Q${w * 0.2} ${h - 2} ${w * 0.14} ${h * 0.82}z`);
  a.put(3, "none", [0.14, 0.24, 0.35, 0.47, 0.58, 0.69, 0.79, 0.88].map((t, i) => `M${w * t} ${m - 4}q${(0.5 - t) * 12} -5 ${(0.5 - t) * 16} ${-8 - (i % 3) * 2}M${w * t} ${m + 4}q${(0.5 - t) * 9} 3 ${(0.5 - t) * 12} ${6 + (i % 2) * 2}`).join(""), BAG.side, 1.4);
  a.put(4, BAG.seal, seals, BAG.line, 0.8);
  a.put(5, "none", a.line(5, m - 1.4, w - 10, 0) + a.line(5, m + 1.2, w - 10, 0), BAG.side, 0.9);
  return null;
}, "", "");

export const shapeNames = Object.keys(SHAPES);
export const shapeOf = (name: string) => SHAPES[name];
