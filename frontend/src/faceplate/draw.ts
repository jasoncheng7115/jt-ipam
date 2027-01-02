/**
 * 設備面板圖：一台設備用一行文字描述，這裡負責排版與上色。jt-ipam 自己畫的示意圖：不含照片、不描圖、不放商標，不是原廠的圖。
 *
 *   尺寸            `2U`（19 吋機架）或 `199x166`（桌上型，寬x高 mm）；`180x180@round` 圓的、`180x180@soft` 大圓角的外殼（無線基地台）；`241x132@open` 不畫外殼，整台用下面的零件組出來，`107x305~45x305@open` 是正面與背面大小不同；`220x44@desk` 是非機架式的外形（shapes.ts）
 *   |  分直欄、/  欄內分列、空白  同一列的零件
 *   會撐滿的零件    b4x2 橫放磁碟（欄x列）　v24 直放磁碟　vent 散熱孔　fan2 風扇　slot3 橫的擴充槽　card8 機箱的橫插卡　grip 提把凹槽　name 型號　_ 空白
 *   固定大小的零件  bar led5 pwr usb usbc（小的 USB 主控台孔）usbv rj4 sfp4 qsfp4 stack2 bnc4（同軸）xcode4（M12 X-coded 網路孔）acode（四針的圓形電源座）lc12x2:#2459b8（光纖耦合器，顏色可選，名稱寫在顏色前面 `lc1:network#2459b8`）idc24（110 打線座）rps vga vgav com iec iecl（C19）iece（C8 八字形）iecc（C6 三葉形）nema（美規）nemat（美規 20 A，T 形孔）schuko（歐規）schukod（歐規，斜 45 度）twist（鎖定式）dc（圓孔，`dc7` 是直徑 7 mm）din（四針的圓形直流插座）dct（直流端子台，可寫 #色）dcv（直立、上方有卡榫的兩針直流插座）lcd disp psu psud（直流電源模組）od3（5.25 吋外接槽）fd1（3.5 吋外接槽）slim1（薄型光碟機）slotv2（直的擴充槽，高度撐滿）
 *                   rj6x2 是兩列各六個（交換器上下疊的孔比單排的窄一點）
 *                   hdmi dp usbcv（直的 USB-C）usbb（USB-B）esata sas（SFF-8644）btn（圓按鈕）key（鑰匙孔）lcdw（兩側各兩顆按鈕的寬螢幕）lcdr（紅框、按鈕在下方的螢幕）
 *   材質與色塊      foam（金屬泡棉）mesh（大六角網）ribs（橫條紋）ribsv（直條紋）perf（細孔）solid（素面）：數字是佔的比重，後面可接顏色 `mesh4:#8a8f94`；`ribs36`、`ribsv36`（24 以上）是條紋的條數；
 *                   glow2／glowv2（橫的／直的燈條或飾條，數字是厚度 mm，`glow2:#c8d42a`）；slit12 固定寬度的直條細孔（mm）；pad24 固定寬度的素面直條；panel 放在一列的開頭，給那一列墊一塊底板（`panel:#c9b68a`）；
 *                   plateL／plateR 左右兩側帶長孔握把的金屬板；前蓋板用的 lattice（大六角框，看得到後面，`lattice5` 指定五個）gap8／gapu8（上寬／下寬的梯形開口，看得到後面）slats（斜條孔）diam（菱形孔）hexring（發亮的六角框）
 *   外觀            LOOKS 的名稱，後面可以改顏色：`netblack,body=#18191b,ear=#333,top=#c8d42a`（top／bottom 是上緣／下緣的飾條，rear 是背面的顏色），`foam` 整面是金屬泡棉，`cover` 連兩側的耳朵一起蓋住（前蓋板）
 *                   `feet=6@12-88@30,foot=#17181a` 桌上型設備的腳墊：高 6 mm、中心在寬度的 12 % 與 88 %、每個寬 30 mm；加在尺寸的下面，整台就高 6 mm
 *                   `lids=plain`／`lids=mesh` 是外接槽的蓋板：素面、整片六角孔（沒寫的兩側有卡榫）
 *   零件後面加 `:名稱` 指定插孔接的是哪個埠：`rj:mgmt`、`rj:con` 是管理與主控台埠，其他的寫埠名，`rj1x2:wan1,wan2` 由上到下、由左到右，
 *   同一個孔有兩種叫法用 `+`（`rj:mgmt+eth0`）
 *   插槽      `slot3:pcie1,pcie2,pcie3`（由上到下，名稱是型號規格的 bays 代號）；另有 `ocp`（NDC、OCP、FlexLOM，`ocp70` 是 70 mm 寬）、`boss`（直立的開機碟座）、`nm`（交換器的上行模組，蓋板顏色可選，寫在代號後面 `nm:slot1#f1f1ef`）。
 *             插槽已經用 box 之類畫好的，用 `pciv7@64.6,30,32.8,56`（直的，由左到右 7 槽）或 `pci3`（橫的）標出位置：沒裝卡時什麼都不畫，裝了卡才把卡畫上去
 *             `od3`、`fd1` 是外接槽，不寫代號就由上到下算 od1、od2、od3（要自己指定用 `od1:od2`），裝了磁碟抽取架就畫出它的托盤。
 *             有寫代號的插槽，裝了卡就把卡畫在裡面；`ocp:ocp1=rj4` 是沒記錄裝了什麼、但型號規格列了這些埠時畫的樣子
 *   指定位置  整面以 `at ` 開頭時不排版，每個零件寫 `零件@x,y`（可加 `,寬,高`），數字是占整張圖的百分比、從左上角量：機架式正面含兩側的機架耳，背面只有機箱。
 *             `at name@3,8 rj8x2@12.5,30:lan1,lan2 sfp4@60,45,14 psu2@70,3,29,94`；另有 `box`、`dot`（圓面）、`ring`（方框）、`circ`（圓圈）、`hatch`（斜線飾紋）、`wave`（弧形的上緣）、`sweep`（左緣是弧線的色塊）可以加顏色 `box@0,0,30,100:#c33`；
 *             直接開在面板上的散熱孔 `holes`（圓孔交錯）`grid`（方孔）`dash`（短橫縫）`grille`（四角切掉的方孔，後面是風扇）；`leds10x2` 是一片燈號（欄x列）
 *             組外形用的：`soft20`（圓角方塊，數字是圓角占短邊的百分比）`bow`（兩側微凸的前面板）`orb`（比面板高的圓，上下被切掉，寬是直徑）`lid8`（波浪上蓋，數字是紋路條數）`dome8`（單一弧形的上蓋）`trap`（上寬下窄、底下一道邊的機身）`tab`（上平下圓的舌形護蓋）`petal`（四瓣形）`wedge`（左側的弧形銘牌）
 *             `stick`（圓棒天線，`stickl`／`stickr` 往左／往右傾）`slant`、`slant2`（一邊斜的透明窗：右邊往外斜、左邊往內斜）`blade`（扁平天線）；`stick2`、`blade2` 畫在機身前面、`louver20`（上窄下寬的橫條散熱縫）`can`（直立的圓筒）`tri`（三角形燈）`skew40`／`skewl40`（往右下／左下斜的飾條，數字是占寬度的百分比）`cord6`／`cordl6`（固定的電源線，往右下／左下彎，數字是粗細 mm）`up`／`down`（往右上／右下的斜線）`rocker`（翹板開關）
 *             `ko`（COM 埠的預留敲孔，只有細的外形線，直的橫的照寬高）`cut20`（上方兩角切掉的凸起蓋板，數字是切角占高度的百分比）；`grille0` 是看不到風扇軸心的方孔
 *             `diag56`（右上斜的條紋，切齊方塊的邊，數字是間距的十分之一 mm）`ramp`（直角在右下的三角形色塊）`brush`（直的髮絲紋，不蓋掉底色）；`grid`、`holes`、`dash` 後面接 26 以上的數字是孔距（十分之一 mm）：`grid40` 每 4 mm 一孔、`holes63x2` 是兩列錯開半格的疏孔（列距是孔距的一半）
 *             後寫的 `box` 會蓋住先寫的 `ring`，不會被它的線壓過去
 *             `rjv`（轉 90 度的網路孔，側面直排時用）。網路孔、同軸座與美規插座（nema，沒寫是白的）、USB、序列埠與 VGA 可以指定塑膠或金屬的顏色：`rj4@27,50:#e6c21c`、`rj1@18,50:wan1#2459c8`
 *   方向      插孔與插座的名稱後面加一個符號：`rj8^` 上下顛倒、`rj8x2~` 上下兩列時只有下面那一列顛倒（卡榫朝外）、`iec>` 順時針轉 90 度、`iec<` 逆時針轉 90 度；`iec>@70,20,8,60` 的寬高是轉完之後的
 *   機架耳    外觀後面加 `earholes=2`（1U 兩個孔）、`3` 或 `0`；沒寫照高度
 *   欄寬      一欄的開頭寫 `w126` 就固定成 126 mm 寬
 *
 * 畫的同時算出每個插孔的位置（Plate.sockets），locate.ts 把型號的埠、電源、插座對到插孔，給實體連線圖把線接到孔上。
 *
 * 兩種畫法共用同一份描述：real 擬真（實物的顏色）、line 單色線稿（只描邊，顏色跟著 currentColor）。
 * 同一層、同一種顏色的圖形併成一條 path，所以一台只有二三十個節點，整座機櫃畫滿也不慢。
 */
import { shapeOf, type Region } from "./shapes";
import { BOARD_H, BOARD_SIZE, BOARD_W, isBoardSocket, type BoardPart } from "./board";

export type PlateStyle = "real" | "line";
export interface Shape { d: string; fill: string; stroke?: string; sw?: number }
/** 一個插孔：位置是左上角與寬高，單位 mm，與 w、h 同一個座標系 */
export interface Socket { kind: "rj" | "sfp" | "qsfp" | "sas" | "stack" | "usb" | "com" | "bnc" | "idc" | "iec" | "psu" | "dc" | "rps"; x: number; y: number; w: number; h: number; tag?: string }
/** 一個硬碟槽或外接槽的位置。`group`：同一塊（同一個 b／v／od／fd）的編號連在一起 */
export interface Bay { size: "2.5" | "3.5" | "5.25" | "slim"; external: boolean; group: number; x: number; y: number; w: number; h: number }
/** 可以裝卡的插槽（描述裡有寫代號的）。`upright`：直的槽 */
export interface Slot { key: string; upright: boolean; x: number; y: number; w: number; h: number }
/** 裝在某個插槽裡的卡；`ports` 照第幾孔排。外接槽的抽取架：`drives` 是 `6x2.5`、`ODD`，`span` 是占連續幾槽 */
export interface SlotCard { bay_key: string; height?: string | null; ports: { type?: string | null; media?: string | null }[]; drives?: string | null; span?: number; /** 主機板的背板：零件與位置（board.ts）；顯示卡：擋板上的輸出孔，x 是第幾個、y 是第幾槽 */ panel?: BoardPart[] | null }
/** 卡片上的一個插孔。不放進 sockets：那裡是給型號自己的埠配對用的 */
export interface CardSocket { bay: string; no: number; kind: "rj" | "sfp" | "qsfp" | "sas" | "com"; x: number; y: number; w: number; h: number }
export interface Plate { sockets: Socket[]; bays: Bay[]; slots: Slot[]; cardSockets: CardSocket[]; w: number; h: number; shapes: Shape[]; name: { x: number; y: number; size: number; max: number; fill: string } | null }

interface Look { body: string; ear: string; tray: string; edge: string; dark: string; ring: string; text: string; latch: string; bay: "dell" | "lock" | "grip" | "tab" | "flat"; panelEars?: boolean; tab?: string; hole?: string; top?: string; bottom?: string; rear?: string; foam?: boolean; cover?: boolean; own?: boolean; earholes?: string; /** 外接槽的蓋板：plain 素面、mesh 整片六角孔（沒寫的兩側有卡榫） */ lids?: string }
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
/** 路徑繞一點轉 180 或 90 度。只認得這裡用到的指令：M L H V Q C A 與小寫的相對寫法 */
function spun(d: string, cx: number, cy: number, turn: Turn): string {
  const f = (x: number, y: number): [number, number] => (turn === ">" ? [-y, x] : turn === "<" ? [y, -x] : [-x, -y]);
  let X = 0, Y = 0, sx = 0, sy = 0, out = "";
  const abs = (x: number, y: number) => { const [a, b] = f(x - cx, y - cy); return `${r1(cx + a)} ${r1(cy + b)}`; }, rel = (x: number, y: number) => f(x, y).map(r1).join(" ");
  for (const [, c, args] of d.matchAll(/([a-zA-Z])([^a-zA-Z]*)/g)) {
    const v = (args.match(/-?(?:\d+\.?\d*|\.\d+)/g) ?? []).map(Number), low = c === c.toLowerCase(), k = c.toLowerCase();
    if (k === "z") { out += "z"; X = sx; Y = sy; continue; }
    if (k === "h" || k === "v") {
      for (const n of v) { const [x, y] = k === "h" ? [low ? n : n - X, 0] : [0, low ? n : n - Y]; out += `l${rel(x, y)}`; X += x; Y += y; }
      continue;
    }
    const size = k === "a" ? 7 : k === "q" ? 4 : k === "c" ? 6 : 2;
    for (let i = 0; i + size <= v.length; i += size) {
      const p = v.slice(i, i + size), go = k === "m" && i ? (low ? "l" : "L") : c, at = low ? rel : abs;
      if (k === "a") out += `${go}${turn === "^" ? `${p[0]} ${p[1]}` : `${p[1]} ${p[0]}`} ${p[2]} ${p[3]} ${p[4]} ${at(p[5], p[6])}`;
      else { out += go; for (let j = 0; j < size; j += 2) out += `${j ? " " : ""}${at(p[j], p[j + 1])}`; }
      X = low ? X + p[size - 2] : p[size - 2]; Y = low ? Y + p[size - 1] : p[size - 1];
      if (k === "m" && !i) { sx = X; sy = Y; }
    }
  }
  return out;
}
/** 固定大小零件的 [寬, 高]（mm，一個）；負數＝撐滿，絕對值是分配時的權重 */
const SIZE: Record<string, [number, number]> = {
  bar: [5, 26], led: [4, 5], pwr: [9, 9], usb: [14, 6.4], usbc: [9, 3.6], usbv: [6.4, 14], rj: [15.6, 13], sfp: [15, 10], lc: [11, 11], qsfp: [18.6, 10], stack: [24, 11], bnc: [14.2, 11], xcode: [18, 18], acode: [18, 18], idc: [14.2, 12], rps: [52, 18], lcd: [46, 26], disp: [24, 24], vga: [26, 9.4], vgav: [9.4, 20],
  com: [26, 9.4], iec: [28, 21], iecl: [32, 23], iece: [22, 14], iecc: [24, 20], nema: [26, 21], nemat: [26, 21], schuko: [34, 32], schukod: [34, 32], twist: [32, 32], dc: [13, 13], din: [16, 16], dct: [24, 13], dcv: [6.6, 15.5], psu: [88, 40], psud: [88, 40], slotv: [21, -1], od: [149, 42.5], fd: [103, 26.5], slim: [130, 14],
  mb: [BOARD_W, BOARD_H], rjv: [13, 15.6], rocker: [7.4, 15], ocp: [90, 16], boss: [24, 36], nm: [77, -1], stackv: [18.6, 30],
  hdmi: [15, 5.8], dp: [16, 5.8], usbcv: [4.6, 9.6], usbb: [9, 8.4], esata: [15, 5.4], sas: [18.6, 9], btn: [6, 6], key: [9, 9], lcdw: [96, 27], lcdr: [54, 32], hexring: [46, 46], plateL: [23, -1], plateR: [23, -1],
};
/** 材質與色塊：會撐滿，數字是權重 */
const FILL = new Set(["foam", "mesh", "ribs", "ribsv", "perf", "solid", "lattice", "slats", "diam"]);
/** `:` 後面是顏色、不是插孔名稱的零件 */
const DECOR = new Set(["box", "dot", "ring", "circ", "hatch", "wave", "holes", "grid", "grille", "dash", "sweep", "leds", "soft", "bow", "orb", "lid", "dome", "petal", "wedge", "stick", "stickl", "stickr", "blade", "louver", "trap", "tab", "tri", "ko", "cut", "slant", "gap", "gapu", "cord", "cordl", "skew", "skewl", "up", "down", "can", "diag", "ramp", "brush"]);
/** 上蓋從正面看的輪廓，左半與右半對稱：[占寬度, 占高度]。lid 有兩側與中間三個隆起，dome 只有一個 */
const LID = [[0, 1], [0.03, 0.5], [0.08, 0.18], [0.15, 0.05], [0.21, 0.1], [0.27, 0.24], [0.33, 0.32], [0.41, 0.2], [0.5, 0.04]], DOME = [[0, 1], [0.05, 0.62], [0.11, 0.24], [0.17, 0.05], [0.33, 0.02], [0.5, 0]];
const TINTED = new Set(["fan", ...DECOR, ...FILL, "glow", "glowv", "panel", "name", "lcdw", "hexring", "pad"]);
/** 把顏色調暗（k < 1）或調亮（k > 1） */
const tone = (hex: string, k: number) => `#${[1, 3, 5].map((i) => { const v = parseInt(hex.length === 4 ? hex[(i + 1) / 2].repeat(2) : hex.slice(i, i + 2), 16); return Math.round(Math.max(0, Math.min(255, k > 1 ? v + (255 - v) * (k - 1) : v * k))).toString(16).padStart(2, "0"); }).join("")}`;
/** 裝得了卡的零件：`:` 後面是插槽代號 */
const SLOTS = new Set(["slot", "slotv", "pci", "pciv", "ocp", "boss", "nm", "od", "fd", "mb"]);
type Turn = "^" | "~" | ">" | "<";
/** 可以轉方向的零件：數字是「幾個」的插孔與插座 */
const TURNS = new Set(["rj", "sfp", "qsfp", "usb", "usbc", "usbb", "hdmi", "dp", "esata", "sas", "vga", "com", "iec", "iecl", "iece", "iecc", "nema", "nemat", "schuko", "twist", "dct"]);
/** 散熱孔後面的數字：26 以上是孔距（十分之一 mm），其他的沒有意義，用原本的孔距 */
const gap = (it: { n: number; rows: number }, normal: number): number => (it.n >= 26 && it.rows === 1 ? it.n / 10 : normal);
interface Item { turn?: Turn; slots?: string[]; tags?: string[]; color?: string; kind: string; n: number; rows: number; w: number; h: number }

function parse(full: string): Item {
  const [tok, tag] = full.split(":"), it = part(tok);
  if (tag && (TINTED.has(it.kind) || (it.kind === "dct" && tag.startsWith("#")))) return { ...it, color: tag };
  if (tag && (it.kind === "lc" || (tag.includes("#") && /^(?:rjv?|bnc|nemat?|usbv?|com|vga)$/.test(it.kind)))) { const [names, hex] = tag.split("#"); return { ...it, color: hex && `#${hex}`, tags: names ? names.toLowerCase().replace(/~/g, "/").split(",") : undefined }; }
  if (tag && it.kind === "nm" && tag.includes("#")) { const [key, hex] = tag.split("#"); return { ...it, slots: key.toLowerCase().split(","), color: `#${hex}` }; }
  if (tag && SLOTS.has(it.kind)) return { ...it, slots: tag.toLowerCase().split(","), h: /^(?:slot|pci)$/.test(it.kind) ? -it.n : it.h };
  return tag ? { ...it, tags: tag.toLowerCase().replace(/~/g, "/").split(",") } : it;
}
function part(full: string): Item {
  const turn = /[\^~<>]$/.exec(full)?.[0] as Turn | undefined, tok = turn ? full.slice(0, -1) : full;
  if (!turn) return untwisted(tok);
  const it = untwisted(tok), side = turn === ">" || turn === "<";
  if (!TURNS.has(it.kind) || (turn === "~" && it.rows < 2)) throw new Error(`faceplate: ${full}`);
  return side ? { ...it, turn, w: SIZE[it.kind][1] * it.n, h: SIZE[it.kind][0] * it.rows + it.rows - 1 } : { ...it, turn };
}
function untwisted(tok: string): Item {
  const m = /^([a-zA-Z_]+?)(\d+)?(?:x(\d+))?$/.exec(tok);
  if (!m) throw new Error(`faceplate: ${tok}`);
  const kind = m[1], n = Number(m[2] ?? 1), rows = Number(m[3] ?? 1), s = SIZE[kind];
  if (FILL.has(kind)) return { kind, n, rows, w: -n, h: -n };
  if (DECOR.has(kind)) return { kind, n, rows, w: -1, h: -1 };
  if (kind === "glow") return { kind, n, rows, w: -1, h: n };
  if (kind === "glowv") return { kind, n, rows, w: n, h: -1 };
  if (kind === "slit" || kind === "pad") return { kind, n, rows, w: n, h: -1 };
  if (kind === "w") return { kind, n, rows, w: 0, h: 0 };
  if (kind === "dc" && n > 3) return { kind, n, rows, w: n + 2, h: n + 2 };
  if (kind === "ocp") return { kind, n: 1, rows, w: m[2] ? n : s[0], h: s[1] };
  if (kind === "panel") return { kind, n, rows, w: 0, h: 1 };
  if (!s) return { kind, n, rows, w: kind === "name" ? -0.6 * n : -1, h: kind === "name" ? 7 : kind === "b" ? -rows : kind === "v" ? -3 : kind === "fan" ? -2 : kind === "card" ? -1.2 * n : -1 };
  if (kind === "led" || kind === "rjv" || kind === "od" || kind === "fd" || kind === "slim") return { kind, n, rows, w: s[0], h: s[1] * n };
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
/** 一列裡最高的插孔 */
const holeH = (row: Item[]): number => Math.max(0, ...row.filter((i) => /^(rj|sfp|qsfp|lc|stack|usb|com)$/.test(i.kind)).map((i) => i.h));
const colW = (rows: Item[][]): number => { const ws = rows.map(rowW); return ws.some((x) => x < 0) ? -1 : Math.max(...ws) || -1; };

/** 卡片的埠 → 插孔的大類 */
export function cardConnector(p: SlotCard["ports"][number]): CardSocket["kind"] {
  const m = (p.media ?? "").toLowerCase();
  return m === "de-9" ? "com" : p.type === "sas" || m.includes("sff-8644") ? "sas" : /qsfp|osfp|cfp/.test(m) ? "qsfp" : /sfp|gfc|base-x/.test(m) ? "sfp" : "rj";
}
/** 擋板的長度（mm）：全高、半高。孔放不下時縮小，`crowded` 給畫面提示 */
const BRACKET = 120, BRACKET_LP = 79;
/** `od2`、占兩槽 → [od2, od3] */
export function spanned(key: string, span = 1): string[] {
  const m = /^(.*?)(\d+)$/.exec(key);
  return m ? Array.from({ length: span }, (_, i) => `${m[1]}${Number(m[2]) + i}`) : [key];
}
/** 抽取架的托盤怎麼排：[欄, 列]。`W`、`H` 是占用的面板（mm，橫放時） */
export function cageGrid(drives: string, W: number, H: number): [number, number] {
  const n = Number(/^\d+/.exec(drives)?.[0] ?? 1), size = drives.slice(drives.indexOf("x") + 1);
  if (size === "M.2") return [n, 1];
  // 3.5 吋一顆高 26 mm：一槽疊一顆、兩槽三顆、三槽四顆；疊不下的是直立並排（三槽裝五顆）
  if (size === "3.5") return n <= Math.floor((Math.max(1, Math.round((H / W) * 3.5)) * 42.5) / 26.1) ? [1, n] : [n, 1];
  const cols = size === "2.5" && n > 2 && W > 120 ? 2 : 1;
  return [cols, Math.ceil(n / cols)];
}
export function crowded(card: SlotCard, height: string | null | undefined): boolean {
  const room = ((height ?? card.height) === "lp" ? BRACKET_LP : BRACKET) - 8, k = card.ports.map(cardConnector);
  return k.reduce((a, c) => a + SIZE[c][0], 0) > room;
}

const METAL = "#c3c7cb", METAL_EDGE = "#6d7278", HOLE = "#08090a";

/** 19 吋機架（mm）：面板含機架耳的總寬、機箱本身的寬、孔位中心到中心 */
export const PANEL_W = 482.6, CHASSIS_W = 440, HOLE_SPACING = 465.1;

/** `ears`：正面有沒有機架耳。背面看到的只有機箱，一律沒有耳朵 */
function drawBody(size: string, look: string, spec: string, side: "front" | "rear" = "front", style: PlateStyle = "real", ears = true, cards: SlotCard[] = [], behind: Shape[] | null = null): Plate {
  const mono = style === "line";
  const u = /^(\d+)U$/.exec(size), box = /^(\d+)x(\d+)(?:~(\d+)x(\d+))?(?:@([a-z-]+))?$/.exec(size), c = lookFor(look);
  if ((!u && !box) || !c) throw new Error(`faceplate: ${size} ${look}`);
  const eared = !!u && side === "front" && ears;
  const shape = box?.[5] ? shapeOf(box[5]) : null, own = side !== "rear" ? undefined : box?.[3] ? [Number(box[3]), Number(box[4])] : shape?.rearSize;
  const curve = box?.[5] === "round" ? 0.5 : box?.[5] === "soft" ? 0.2 : 0, open = box?.[5] === "open";          // 圓形、圓角的外殼（無線基地台）
  const w = eared ? PANEL_W : u ? CHASSIS_W : own?.[0] ?? Number(box![1]), h = u ? r1(Number(u[1]) * 44.45 - 0.8) : own?.[1] ?? Number(box![2]);
  const sheet = side === "rear" && !!u;                           // 機架式的背面是裸露的金屬板
  // 網路設備整台同色的（黑、白、灰）背面也是那個顏色；彩色的只有前面板，背面是金屬
  const own3 = /^#(..)(..)(..)$/.exec(c.body)?.slice(1).map((x) => parseInt(x, 16)) ?? [0, 0, 255], back = c.rear ? c.rear : /^(?:net|ubnt)\w*,.*body=/.test(look) && Math.max(...own3) - Math.min(...own3) < 26 ? c.body : "#aeb2b7";
  const layers: Map<string, Shape>[] = [], seen: [number, number][][] = [];
  let spin: { x: number; y: number; turn: Turn } | null = null, lift = 0;            // lift：整塊畫在別的東西上面（主機板的背板）
  const put = (z: number, fill: string, d: string, stroke = "", sw = 0.5) => {
    if (spin) d = spun(d, spin.x, spin.y, spin.turn);
    if (mono) { if (fill.length > 7) return; z = 0; fill = "none"; stroke = "currentColor"; sw = 1; }      // 半透明的亮線在線稿裡沒有意義
    else z += lift;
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
  const oval = (cx: number, cy: number, a: number, b: number) => `M${r1(cx - a)} ${r1(cy)}a${r1(a)} ${r1(b)} 0 1 0 ${r1(2 * r1(a))} 0a${r1(a)} ${r1(b)} 0 1 0 ${r1(-2 * r1(a))} 0`;
  const line = (x: number, y: number, dx: number, dy: number) => `M${r1(x)} ${r1(y)}l${r1(dx)} ${r1(dy)}`;
  /** 通過各點中間的平滑曲線 */
  const smooth = (p: number[][], closed = false) => {
    const mid = (a: number[], b: number[]) => `${r1((a[0] + b[0]) / 2)} ${r1((a[1] + b[1]) / 2)}`, at = (a: number[]) => `${r1(a[0])} ${r1(a[1])}`, n = p.length;
    if (closed) return `M${mid(p[n - 1], p[0])}` + p.map((a, i) => `Q${at(a)} ${mid(a, p[(i + 1) % n])}`).join("") + "z";
    return `M${at(p[0])}` + p.slice(1, -1).map((a, i) => `Q${at(a)} ${i === n - 3 ? at(p[n - 1]) : mid(a, p[i + 2])}`).join("");
  };
  /** 線稿的散熱孔只畫短橫線，密密麻麻的孔描邊會糊成一片 */
  const dashes = (x: number, y: number, ww: number, hh: number) => {
    const cols = Math.max(1, Math.floor(ww / 8)), rows = Math.max(1, Math.floor(hh / 7));
    let d = ""; for (let r = 0; r < rows; r++) for (let i = 0; i < cols; i++) d += line(x + (i + 0.5) * (ww / cols) - 1.8, y + (r + 0.5) * (hh / rows), 3.6, 0);
    return d;
  };
  /** 蜂巢孔 */
  const hex = (x: number, y: number, ww: number, hh: number, s: number, lead = 0.9) => {
    if (mono) return dashes(x, y, ww, hh);
    const cols = Math.floor(ww / s - 0.5), rows = Math.floor(hh / (s * lead)), k = r1(s * (lead < 0.9 ? 0.23 : 0.4)), e = r1(s * (lead < 0.9 ? 0.13 : 0.23));
    let d = "";
    for (let r = 0; r < rows; r++) for (let i = 0; i < cols; i++) {
      const px = x + (ww - cols * s - s / 2) / 2 + i * s + (r % 2 ? s / 2 : 0) + s / 2, py = y + (hh - rows * s * lead) / 2 + (r + 0.5) * s * lead;
      d += `M${r1(px)} ${r1(py - k - 0.1)}l${k} ${e}v${r1(2 * e)}l${-k} ${e}l${-k} ${-e}v${r1(-2 * e)}z`;
    }
    return d;
  };
  /** 金屬泡棉：亮色的骨架，中間是大小不一的暗孔。孔的位置用固定的亂數，每次畫都一樣；面積大的機器孔畫大一點，節點數不會跟著長 */
  const foam = (x: number, y: number, ww: number, hh: number, base: string) => {
    put(1, base, rect(x, y, ww, hh, 2), tone(base, 0.55), 0.6);
    if (mono) { put(2, "none", dashes(x, y, ww, hh)); return; }
    const s = Math.max(1.7, Math.sqrt((ww * hh) / 3600)), cols = Math.floor((ww - 1) / s), rows = Math.floor((hh - 1) / s), d = ["", "", ""];
    const rnd = (a: number, b: number) => { const v = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return v - Math.floor(v); };
    for (let r = 0; r < rows; r++) for (let i = 0; i < cols; i++) {
      const cx = x + (ww - cols * s) / 2 + (i + 0.5 + (rnd(i, r) - 0.5) * 0.5) * s, cy = y + (hh - rows * s) / 2 + (r + 0.5 + (rnd(r, i + 50) - 0.5) * 0.5) * s, q = s * (0.42 + rnd(i + 9, r) * 0.16), t = rnd(r + 7, i) * 1.2;
      d[Math.floor(rnd(i, r + 31) * 3)] += [0, 1, 2, 3, 4].map((k) => { const a = t + k * 1.2566, m = q * (0.75 + rnd(i * 5 + k, r) * 0.45); return `${k ? "L" : "M"}${r1(cx + Math.cos(a) * m)} ${r1(cy + Math.sin(a) * m)}`; }).join("") + "z";
    }
    [0.25, 0.42, 0.62].forEach((k, i) => put(1, tone(base, k), d[i]));      // 跟底色同一層：後面寫的面板、把手才蓋得住孔洞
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
  const terminal = (x: number, y: number, ww: number, hh: number, color = "#2e7d4f") => {
    put(3, color, rect(x, y, ww, hh, 1.2), color === "#2e7d4f" ? "#1c4f32" : "#5a6067");
    put(4, "#c9cdd1", [0.3, 0.7].map((a) => disc(x + ww * a, y + hh / 2, Math.min(ww * 0.12, hh * 0.3))).join(""), "#5a6067");
  };
  /** 插座的開口照實物的比例畫，放在量到的外框正中間；外框寫得太扁或太窄時不跟著變形 */
  const fitted = (x: number, y: number, ww: number, hh: number, low: number, high: number) => {
    const w1 = Math.min(ww, hh * high), h1 = Math.min(hh, ww / low); return [x + (ww - w1) / 2, y + (hh - h1) / 2, w1, h1] as const;
  };
  const iec = (x: number, y: number, ww: number, hh: number) => {
    put(3, "#1a1c1f", rect(x, y, ww, hh, 1.6), "#50555b"); [x, y, ww, hh] = fitted(x, y, ww, hh, 1.15, 1.5);
    put(4, "#040405", `M${r1(x + ww * 0.16)} ${r1(y + hh * 0.84)}v${r1(-hh * 0.44)}l${r1(ww * 0.17)} ${r1(-hh * 0.22)}h${r1(ww * 0.34)}l${r1(ww * 0.17)} ${r1(hh * 0.22)}v${r1(hh * 0.44)}z`, "#43484e");
    put(5, "#d9dcdf", [[0.5, 0.34], [0.32, 0.55], [0.68, 0.55]].map(([a, b]) => rect(x + ww * a - 0.8, y + hh * b, 1.6, hh * 0.18)).join(""));
  };
  /** 別種形狀的插座：C19 三個橫孔、美規兩直一圓、歐規圓凹槽兩圓孔、鎖定式三道弧 */
  const outlet = (kind: string, x: number, y: number, ww: number, hh: number, face = "#e4e2da") => {
    const cx = x + ww / 2, cy = y + hh / 2, r = Math.min(ww, hh) / 2 - 1;
    put(3, "#1a1c1f", kind === "twist" ? disc(cx, cy, r + 1) : rect(x, y, ww, hh, 1.6), "#50555b"); [x, y, ww, hh] = kind === "iecl" ? fitted(x, y, ww, hh, 1.2, 1.55) : kind === "iece" ? fitted(x, y, ww, hh, 1.6, 1.9) : fitted(x, y, ww, hh, 0.8, 1.3);
    if (kind === "iecl") {
      put(4, "#040405", rect(x + ww * 0.1, y + hh * 0.16, ww * 0.8, hh * 0.68, 2), "#43484e");
      put(5, "#d9dcdf", [[0.5, 0.26], [0.27, 0.56], [0.73, 0.56]].map(([a, b]) => rect(x + ww * a - 2.4, y + hh * b, 4.8, 1.6)).join(""));
    } else if (kind === "iece" || kind === "iecc") {
      const R = kind === "iece" ? hh * 0.42 : Math.min(ww, hh) * 0.25, X = x + ww / 2, Y = y + hh / 2, dx = kind === "iece" ? ww * 0.5 - R - ww * 0.05 : R * 0.95;
      const at: [number, number][] = kind === "iece" ? [[X - dx, Y], [X + dx, Y]] : [[X - dx, Y - R * 0.6], [X + dx, Y - R * 0.6], [X, Y + R * 0.9]];
      put(4, "#040405", at.map(([a, b]) => disc(a, b, R)).join("") + (kind === "iece" ? rect(X - dx, Y - R * 0.72, dx * 2, R * 1.44) : ""));
      put(5, "#d9dcdf", at.map(([a, b]) => disc(a, b, Math.max(0.9, R * 0.26))).join(""));
    } else if (kind === "nema" || kind === "nemat") {
      put(4, face, rect(x + ww * 0.12, y + hh * 0.1, ww * 0.76, hh * 0.8, 3), face < "#8" ? "#5f656c" : "#43484e");
      put(5, HOLE, rect(cx - r * 0.5, y + hh * 0.24, 1.7, hh * 0.28) + rect(cx + r * 0.5 - 1.7, y + hh * 0.24, 1.7, hh * 0.28) + disc(cx, y + hh * 0.7, hh * 0.09)
        + (kind === "nemat" ? rect(cx - r * 0.5 - 2, y + hh * 0.24 + hh * 0.14 - 0.8, 2.2, 1.6) : ""));          // 20 A：左邊那一孔是橫的 T 形
    } else {
      put(4, "#040405", disc(cx, cy, r), "#5a6067", 0.8);
      if (kind === "schuko") { put(5, "#d9dcdf", disc(cx - r * 0.42, cy, 1.7) + disc(cx + r * 0.42, cy, 1.7)); put(5, "#a7adb3", rect(cx - 1.6, cy - r, 3.2, r * 0.3) + rect(cx - 1.6, cy + r * 0.7, 3.2, r * 0.3)); }
      else if (kind === "schukod") {                                      // 斜 45 度裝的歐規插座：接地片在右上與左下
        const q = r * 0.297, e = r * 0.6, t = r * 0.09, f = r * 0.71; put(5, "#d9dcdf", disc(cx - q, cy - q, 1.7) + disc(cx + q, cy + q, 1.7));
        put(5, "#a7adb3", [-1, 1].map((k) => `M${r1(cx + k * (e - t))} ${r1(cy - k * (e + t))}L${r1(cx + k * (e + t))} ${r1(cy - k * (e - t))}L${r1(cx + k * (f + t * 0.6))} ${r1(cy - k * (f - t))}L${r1(cx + k * (f - t))} ${r1(cy - k * (f + t * 0.6))}z`).join(""));
      }
      else {                                                            // 鎖定式：三道同心的弧形開口
        const q = r * 0.6, arc = (from: number, to: number) => { const at = (deg: number) => `${r1(cx + Math.cos((deg * Math.PI) / 180) * q)} ${r1(cy + Math.sin((deg * Math.PI) / 180) * q)}`; return `M${at(from)}A${r1(q)} ${r1(q)} 0 0 1 ${at(to)}`; };
        put(5, "none", arc(-118, -62) + arc(5, 55) + arc(125, 175), "#d9dcdf", 1.6);
      }
    }
  };
  /** 外框線（ring）畫在色塊的上一層。後寫的色塊跨過先寫的框線時往上疊一層，框線才不會壓在它上面；疊在這種色塊裡的也跟著往上 */
  const frames: number[][] = [], raised: number[][] = [];
  const level = (x: number, y: number, ww: number, hh: number): number => {
    const within = ([a, b, p, q]: number[], [e, f, g, h]: number[]) => a >= e - 0.5 && b >= f - 0.5 && a + p <= e + g + 0.5 && b + q <= f + h + 0.5, me = [x, y, ww, hh];
    const meets = ([a, b, p, q]: number[]) => Math.min(a + p, x + ww) - Math.max(a, x) > 0.5 && Math.min(b + q, y + hh) - Math.max(b, y) > 0.5;
    if (!raised.some((b) => within(me, b)) && !frames.some((f) => meets(f) && !within(me, f) && !within(f, me))) return 1;
    raised.push(me); return 2;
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

  const sockets: Socket[] = [], bays: Bay[] = [], slots: Slot[] = [], cardSockets: CardSocket[] = [];
  let groups = 0;
  /**
   * 裝在槽裡的卡：擋板（實物長度，最長到槽的邊），上面的孔照第幾孔排；直的槽由上往下。
   * 直插的卡從後面看，電路板在左、元件面朝右（主機板平放、插槽在 I/O 擋板右邊），孔跟著卡轉 90 度：網路孔的卡榫與燈號在電路板那一側（左），接點在右。
   * 網卡的電路板多半是半高的，裝在全高擋板上時孔集中在靠主機板的下半部。
   */
  const card = (it: SlotCard, bay: string, kind: string, x: number, y: number, ww: number, hh: number, row = 0) => {
    const up = hh > ww && kind !== "nm", nm = kind === "nm", tower = !up && !nm && h > w * 1.2, len = Math.min(up ? hh : ww, nm ? ww : BRACKET), thick = Math.min(up ? ww : hh, nm ? hh : 18.4);
    const X = up ? x + (ww - thick) / 2 : x, Y = up ? y : y + (hh - thick) / 2, W = up ? thick : len, H = up ? len : thick, k = it.ports.map(cardConnector);
    if (!nm) put(2, "#9da2a7", rect(x, y, ww, hh, 1.2), METAL_EDGE);                                                   // 槽比擋板長：露出來的是機箱的框
    face(2, X + 0.4, Y + 0.4, W - 0.8, H - 0.8, "#dde0e3", METAL_EDGE, 1.2);
    if (nm) { put(4, "#1c1e21", hex(X + 5, Y + 3, W - 10, 7, 5)); put(4, "#2b2e32", disc(X + 4, Y + 13, 1.8) + disc(X + W - 4, Y + 13, 1.8)); }
    else { put(4, "#2b2e32", up ? disc(X + W / 2, Y + 3, 1.3) : disc(tower ? X + W - 3 : X + 3, Y + H / 2, 1.3)); }                       // 固定螺絲
    const outs = nm ? [] : (it.panel ?? []).filter((p) => p.y === row).sort((a, b) => a.x - b.x);
    if (outs.length) {                                                                                              // 顯示卡：從鎖螺絲那一端排輸出孔，剩下的是散熱孔
      // 橫放、螺絲在左、元件面朝上的樣子排好再轉：直的槽順時針 90 度，立著的機箱 180 度
      const cx = X + W / 2, cy = Y + H / 2, sizes = outs.map((p) => BOARD_SIZE[p.k]), sum = sizes.reduce((a, [w1]) => a + w1, 0), room = len - 16, f = Math.min(1, (room - 2 * (outs.length - 1)) / sum), gap = Math.min(7, outs.length > 1 ? (room - sum * f) / (outs.length - 1) : 0);
      spin = up ? { x: cx, y: cy, turn: ">" } : tower ? { x: cx, y: cy, turn: "^" } : null;
      let at = cx - len / 2 + 9; const from = sockets.length;
      outs.forEach((p, i) => { const pw = sizes[i][0] * f, ph = Math.min(sizes[i][1], thick - 2); io(p.k, at, cy - ph / 2 + 1, pw, ph, f); at += pw + gap; });
      const left = cx + len / 2 - 5 - at;
      if (left > 12) put(4, "#17191c", hex(at, cy - thick / 2 + 2.5, left, thick - 5, 4));
      spin = null; sockets.length = from; return;
    }
    if (!k.length || row) {                                                                                                // 沒有網路孔的卡（顯示卡、開機碟）：只有散熱孔
      put(4, "#17191c", up ? hex(X + 3, Y + 8, W - 6, H - 14, 4) : hex(X + 8, Y + 2.5, W - 14, H - 5, 4)); return;
    }
    const pad = nm ? 4 : 5, room = (up ? H : W) - pad - 3, two = nm && k.length % 2 === 0 && k.length > (k[0] === "qsfp" ? 2 : 4), step = two ? 2 : 1;
    const top = nm ? Y + 14 : Y, tall = nm ? H - 16 : H, sum = k.reduce((a, c, i) => (i % step ? a : a + SIZE[c][0] + 1), 0), f = Math.min(1, room / sum);
    let at = (up ? Y : X) + pad + (nm ? (room - sum * f) / 2 : up ? Math.max(0, room - sum * f - (H > 100 ? 13 : 4)) : 0);
    k.forEach((c, i) => {
      const [sw, sh] = SIZE[c], w1 = up ? Math.min(sh, W - 1.6) : sw * f, h1 = up ? sw * f : Math.min(sh, two ? tall / 2 - 1 : tall - 1.6);
      const px = up ? X + (W - w1) / 2 : at, py = up ? at : two ? top + (i % 2) * (tall / 2) + (tall / 2 - h1) / 2 : top + (tall - h1) / 2, from = sockets.length;
      paint({ kind: c, n: 1, rows: 1, w: w1, h: h1, turn: up ? (c === "rj" ? "<" : ">") : undefined }, px, py, w1, h1);
      const made = sockets.splice(from)[0];
      cardSockets.push({ bay, no: i + 1, kind: c, x: made?.x ?? r1(px + 0.4), y: made?.y ?? r1(py), w: made?.w ?? r1(w1 - 0.8), h: made?.h ?? r1(h1) });
      if (i % step === step - 1) at += (sw + 1) * f;
    });
  };
  /** 一個輸入輸出孔（主機板的背板、顯示卡的擋板）：左上角與大小，`f` 是縮放 */
  const io = (kind: BoardPart["k"], px: number, py: number, pw: number, ph: number, f: number) => {
    const mid = px + pw / 2, r = 3.1 * f;
    const jack = (jx: number, jy: number, color: string) => { put(3, color, disc(jx, jy, r), "#5d6267", 0.4); put(4, HOLE, disc(jx, jy, r * 0.5)); };
    const one = (what: string, oy: number, oh: number) => paint({ kind: what, n: 1, rows: 1, w: pw, h: oh }, px, oy, pw, oh);
    if (kind === "usb2") { one("usb", py, ph * 0.47); one("usb", py + ph * 0.53, ph * 0.47); }
    else if (kind === "ps2") { put(2, METAL, rect(px, py, pw, ph, 1.5), METAL_EDGE); put(3, "#6b56a5", `M${r1(mid)} ${r1(py + ph / 2 - pw * 0.42)}a${r1(pw * 0.42)} ${r1(pw * 0.42)} 0 0 0 0 ${r1(pw * 0.84)}z`); put(3, "#3f9a6a", `M${r1(mid)} ${r1(py + ph / 2 - pw * 0.42)}a${r1(pw * 0.42)} ${r1(pw * 0.42)} 0 0 1 0 ${r1(pw * 0.84)}z`); put(4, HOLE, [[-0.18, -0.12], [0.18, -0.12], [-0.2, 0.1], [0.2, 0.1], [-0.08, 0.22], [0.08, 0.22]].map(([a, b]) => disc(mid + a * pw, py + ph / 2 + b * pw, 0.7 * f)).join("")); }
    else if (kind === "dvi") { put(2, METAL, rect(px, py, pw, ph, 1.6), METAL_EDGE); put(3, "#e9ebed", rect(px + pw * 0.13, py + 1.2 * f, pw * 0.74, ph - 2.4 * f, 1), "#7a8087"); put(4, HOLE, [0, 1, 2].flatMap((a) => Array.from({ length: 8 }, (_, i) => disc(px + pw * 0.2 + i * pw * 0.056, py + ph * (0.28 + a * 0.22), 0.45 * f))).join("") + rect(px + pw * 0.71, py + ph * 0.46, pw * 0.11, 0.8 * f)); }
    else if (kind === "mdp") { put(2, METAL, `M${r1(px)} ${r1(py)}h${r1(pw)}v${r1(ph * 0.55)}l${r1(-pw * 0.16)} ${r1(ph * 0.45)}h${r1(-pw * 0.68)}l${r1(-pw * 0.16)} ${r1(-ph * 0.45)}z`, METAL_EDGE); put(3, HOLE, `M${r1(px + f)} ${r1(py + f)}h${r1(pw - 2 * f)}v${r1(ph * 0.34)}l${r1(-pw * 0.13)} ${r1(ph * 0.3)}h${r1(2 * f - pw * 0.74)}l${r1(-pw * 0.13)} ${r1(-ph * 0.3)}z`); put(4, "#8b9096", rect(px + pw * 0.28, py + ph * 0.4, pw * 0.44, 0.8 * f)); }
    else if (kind === "audio1") jack(mid, py + ph / 2, "#26292d");
    else if (kind === "audio2") ["#57b26a", "#e08bb0"].forEach((k, i) => jack(mid, py + ph * (i + 0.5) / 2, k));
    else if (kind === "spdif") { put(3, "#26292d", rect(mid - r * 1.15, py + ph / 2 - r * 1.15, r * 2.3, r * 2.3, 0.8), "#5d6267", 0.4); put(4, "#8d2f2a", rect(mid - r * 0.45, py + ph / 2 - r * 0.45, r * 0.9, r * 0.9)); }
    // IEEE 1394a 六針：一端是弧角的長孔，中間一片接點；RCA 同軸音源：橘色的圈
    else if (kind === "fw") { put(2, METAL, rect(px, py, pw, ph, 0.8), METAL_EDGE); put(3, HOLE, `M${r1(px + 1.4 * f)} ${r1(py + 1.1 * f)}h${r1(pw - 4.6 * f)}l${r1(1.8 * f)} ${r1((ph - 2.2 * f) / 2)}l${r1(-1.8 * f)} ${r1((ph - 2.2 * f) / 2)}h${r1(4.6 * f - pw)}z`); put(4, "#8b9096", rect(px + 3 * f, py + ph * 0.4, pw - 8 * f, ph * 0.2)); }
    else if (kind === "coax") { put(3, "#e0791f", disc(mid, py + ph / 2, r * 1.35), "#8a4a12", 0.4); put(4, METAL, disc(mid, py + ph / 2, r * 0.9), METAL_EDGE, 0.3); put(5, HOLE, disc(mid, py + ph / 2, r * 0.4)); }
    else if (kind === "lpt") { put(2, METAL, rect(px, py, pw, ph, 1.6), METAL_EDGE); put(3, "#a8527c", `M${r1(px + pw * 0.12)} ${r1(py + 1 * f)}h${r1(pw * 0.76)}l${r1(-1.6 * f)} ${r1(ph - 2 * f)}h${r1(3.2 * f - pw * 0.76)}z`, "#5d3148"); put(4, HOLE, [0, 1].flatMap((a) => Array.from({ length: 13 - a }, (_, i) => disc(px + pw * (0.17 + a * 0.027) + i * pw * 0.055, py + ph * (0.36 + a * 0.28), 0.55 * f))).join("")); put(3, "#8b9096", disc(px + pw * 0.06, py + ph / 2, 1.5 * f) + disc(px + pw * 0.94, py + ph / 2, 1.5 * f)); }
    else if (kind === "audio3") ["#4d8fd6", "#57b26a", "#e08bb0"].forEach((k, i) => jack(mid, py + ph * (i + 0.5) / 3, k));
    else if (kind === "audio5") { ["#e39a3b", "#26292d"].forEach((k, i) => jack(px + pw * 0.25, py + ph * (i + 0.5) / 3, k)); put(3, "#26292d", rect(px + pw * 0.25 - r, py + ph * 5 / 6 - r, 2 * r, 2 * r, 0.8), "#5d6267", 0.4); put(4, "#8d2f2a", rect(px + pw * 0.25 - r * 0.4, py + ph * 5 / 6 - r * 0.4, r * 0.8, r * 0.8)); ["#4d8fd6", "#57b26a", "#e08bb0"].forEach((k, i) => jack(px + pw * 0.75, py + ph * (i + 0.5) / 3, k)); }
    else if (kind === "wifi") [0.22, 0.78].forEach((k) => { put(3, "#c9a24a", disc(mid, py + ph * k, 3.6 * f), "#8a6d2c", 0.5); put(4, "#e9d9a6", disc(mid, py + ph * k, 1.9 * f)); put(5, HOLE, disc(mid, py + ph * k, 0.7 * f)); });
    else if (kind === "rjc") paint({ kind: "rj", n: 1, rows: 1, w: pw, h: ph, color: "#8fb9dc" }, px, py, pw, ph);              // 序列主控台：同一種孔，用淡藍色的框跟網路孔分開
    else one(kind, py, ph);
  };
  /** 主機板的背板，照實際大小放在開口中間。開口是直的（機箱立著）就整塊順時針轉 90 度：主機板在左、鍵盤滑鼠那一端在上 */
  const board = (panel: BoardPart[], bay: string, x: number, y: number, ww: number, hh: number) => {
    const up = hh > ww, f = Math.min(1, (up ? hh : ww) / BOARD_W, (up ? ww : hh) / BOARD_H), cx = x + ww / 2, cy = y + hh / 2, W = BOARD_W * f, H = BOARD_H * f, X = cx - W / 2, Y = cy - H / 2;
    let no = 0;
    lift = 12; if (up) spin = { x: cx, y: cy, turn: ">" };
    put(1, "#d4d7da", rect(X, Y, W, H, 1), METAL_EDGE); put(2, "#ffffff40", rect(X + 1, Y + 0.6, W - 2, 0.8));
    for (const p of panel) {
      const [pw, ph] = BOARD_SIZE[p.k].map((v) => v * f), px = X + p.x * f, py = Y + p.y * f, from = sockets.length;
      io(p.k, px, py, pw, ph, f);
      const made = sockets.splice(from)[0];
      if (!isBoardSocket(p.k)) continue;
      no++;
      const q = made ?? { x: px, y: py, w: pw, h: ph };
      cardSockets.push({ bay, no, kind: (p.k === "rjc" ? "rj" : p.k) as CardSocket["kind"], ...(up ? { x: r1(cx - (q.y + q.h - cy)), y: r1(cy + (q.x - cx)), w: q.h, h: q.w } : { x: q.x, y: q.y, w: q.w, h: q.h }) });
    }
    lift = 0; spin = null;
  };
  /** 外接槽：先記著位置，全部畫完再畫抽取架（可能占好幾格）。沒寫代號的照種類由上到下編號 */
  const outer: { key: string; x: number; y: number; w: number; h: number }[] = [], cages = cards.filter((k) => /^(?:od|fd)\d/.test(k.bay_key));
  const under = new Set(cages.filter((k) => k.drives).flatMap((k) => spanned(k.bay_key, k.span)));
  /** 占好幾槽的卡（顯示卡）：同一塊擋板，第一槽起連續的槽一起畫。位置不相鄰的槽照原本畫 */
  const roomy: { key: string; kind: string; x: number; y: number; w: number; h: number; blank: () => void }[] = [], big = cards.filter((k) => /^pcie\d/.test(k.bay_key) && (k.span ?? 1) > 1);
  const taken = new Set(big.flatMap((k) => spanned(k.bay_key, k.span)));
  const spread = () => {
    const done = new Set<string>();
    for (const c of big) {
      let last: (typeof roomy)[number] | undefined;
      spanned(c.bay_key, c.span).forEach((key, row) => {
        const o = roomy.find((k) => k.key === key), had = last;
        if (!o || (row && !had) || cards.some((k) => k !== c && k.bay_key === key)) { last = undefined; return; }
        if (had) {
          const up = o.h > o.w, [near, far] = up ? [Math.abs(o.x - had.x) - had.w, Math.abs(o.y - had.y)] : [Math.abs(o.y - had.y) - had.h, Math.abs(o.x - had.x)];
          if (near > 8 || far > 4) { last = undefined; return; }
          // 同一塊擋板：兩槽中間的縫補起來
          if (up) put(3, "#dde0e3", rect(Math.min(o.x + o.w, had.x + had.w) - 1.4, o.y + 4, near + 2.8, Math.min(o.h, BRACKET) - 8)); else put(3, "#dde0e3", rect(o.x + 4, Math.min(o.y + o.h, had.y + had.h) - 1.4, Math.min(o.w, BRACKET) - 8, near + 2.8));
        }
        done.add(key); card(c, key, o.kind, o.x, o.y, o.w, o.h, row); last = o;
      });
    }
    for (const o of roomy) if (!done.has(o.key)) o.blank();
  };
  const cage = (what: string, x: number, y: number, W: number, H: number) => {
    // 直立的槽（機箱立起來放）把整個抽取架轉 90 度：在橫的座標裡排，再換回來
    const up = H > W * 1.2, L = up ? H : W, T = up ? W : H;
    const R = (a: number, b: number, ww: number, hh: number, r = 0) => (up ? rect(x + b, y + H - a - ww, hh, ww, r) : rect(x + a, y + b, ww, hh, r));
    const P = (a: number, b: number, radius: number) => (up ? disc(x + b, y + H - a, radius) : disc(x + a, y + b, radius));
    const X = (a: number, b: number, ww: number, hh: number, s: number) => (up ? hex(x + b, y + H - a - ww, hh, ww, s) : hex(x + a, y + b, ww, hh, s));
    put(1, "#17191c", R(0, 0, L, T, 1.2), "#000", 0.6);
    if (what === "ODD") {
      put(2, "#26292d", R(3, T * 0.12, L - 6, T * 0.5, 1), "#4a4f55"); put(3, "#ffffff22", R(4, T * 0.14, L - 8, 0.8));
      put(3, "#3a3f45", R(L - 20, T * 0.72, 12, 4, 1), "#6a7077"); put(3, LED, R(L - 27, T * 0.76, 3, 1.6)); return;
    }
    if (!/^\d/.test(what)) {                                                       // 讀卡機、USB 前置面板、風扇控制器、小螢幕、抽屜
      put(2, "#212427", R(2, T * 0.08, L - 4, T * 0.84, 1), "#4a4f55", 0.5);
      const mid = T / 2, usb = (a: number, n: number) => { for (let i = 0; i < n; i++) { put(3, METAL, R(a + i * 17, mid - 3, 13.5, 6, 0.6), METAL_EDGE, 0.5); put(4, "#060708", R(a + i * 17 + 1, mid - 2, 11.5, 4)); put(5, "#2f6fd0", R(a + i * 17 + 2, mid - 1.7, 9.5, 1.5)); } };
      const slit = (a: number, b: number, ww: number) => { put(3, "#050607", R(a, b, ww, 2.6, 0.5), "#6a7077", 0.5); };
      if (what === "READER") { const s = L * 0.5; slit(L * 0.07, T * 0.24, s * 0.8); slit(L * 0.07, T * 0.48, s * 0.46); slit(L * 0.07 + s * 0.54, T * 0.48, s * 0.26); slit(L * 0.07, T * 0.72, s * 0.8); usb(L * 0.66, L > 120 ? 2 : 1); put(3, LED, R(L - 6, mid - 0.8, 2.4, 1.6, 0.3)); }
      else if (what === "USB") { usb(L * 0.08, L > 120 ? 4 : 2); const a = L * 0.08 + (L > 120 ? 72 : 38); put(3, "#050607", R(a, mid - 1.6, 9, 3.2, 1.6), METAL, 0.9); for (const [i, c] of ["#57b26a", "#e08bb0"].entries()) { put(3, c, P(a + 18 + i * 10, mid, 2.9)); put(4, HOLE, P(a + 18 + i * 10, mid, 1.5)); } }
      else if (what === "FAN") { const n = L > 120 ? 5 : 4, r = Math.min(T * 0.3, 8); for (let i = 0; i < n; i++) { const a = (L * (i + 0.5)) / n; put(3, "#101214", P(a, mid, r), "#7b8188", 0.7); put(4, "#3a3f45", P(a, mid, r * 0.62)); put(5, "#e9ebed", R(a - 0.5, mid - r * 0.56, 1, r * 0.5)); } }
      else if (what === "LCD") { put(3, "#071a24", R(L * 0.08, T * 0.18, L * 0.6, T * 0.64, 0.8), "#5b6168", 0.5); for (let i = 0; i < 4; i++) { put(4, "#58c7e8", R(L * (0.12 + i * 0.14), T * 0.3, L * 0.09, T * 0.1, 0.4)); put(4, "#2b6f86", R(L * (0.12 + i * 0.14), T * 0.55, L * 0.06, T * 0.08, 0.4)); } for (let i = 0; i < 3; i++) put(3, "#4a4f55", P(L * (0.76 + i * 0.08), mid, 2.6), "#8d9298", 0.4); }
      else { put(3, "#2b2f33", R(4, T * 0.14, L - 8, T * 0.72, 1), "#5b6168", 0.5); put(4, "#0c0d0e", R(L * 0.36, T * 0.66, L * 0.28, T * 0.14, 1)); }
      return;
    }
    // 照實物：2.5 吋左邊是有孔的提把、右邊是鎖與扣把、下緣兩顆燈；3.5 吋是黑色拉絲提把、中間一塊鎖牌、燈在最右邊
    const n = Number(/^\d+/.exec(what)?.[0] ?? 1), size = what.slice(what.indexOf("x") + 1), [cols, rows] = cageGrid(what, L, T), narrow = L > 120 && ((size === "2.5" && n === 2) || (size === "M.2" && n <= 4));
    const x0 = narrow ? L * 0.24 : 1.4, wide = narrow ? L * 0.52 : L - 2.8 - (size === "3.5" && cols === 1 ? 8 : 0), cw = wide / cols, ch = (T - 2.4) / rows, lamp = (a: number, b: number, color: string) => put(5, color, R(a, b, 2.6, 1.1, 0.3));
    const lock = (a: number, b: number, r: number) => { put(4, "#8d9298", P(a, b, r), "#2a2d30", 0.5); put(5, "#4a4f55", P(a, b, r * 0.45)); };
    for (let i = 0; i < n; i++) {
      const a = x0 + Math.floor(i / rows) * cw + 0.4, b = 1.2 + (i % rows) * ch + 0.3, ww = cw - 0.8, hh = ch - 0.6;
      put(2, "#25282b", R(a, b, ww, hh, 0.8), "#5b6168", 0.5);
      if (size === "3.5") {
        const up = hh > ww, [l, t] = up ? [hh, ww] : [ww, hh], at = (u: number, v: number, uw: number, vh: number, r = 0) => (up ? R(a + v, b + u, vh, uw, r) : R(a + u, b + v, uw, vh, r));
        put(3, "#060708", at(l * 0.15, t * 0.14, l * 0.15, t * 0.72, 0.6)); put(3, "#1b1d20", at(l * 0.31, t * 0.14, l * 0.62, t * 0.72, 0.6)); put(4, "#111315", at(l * 0.44, t * 0.27, l * 0.25, t * 0.46, 0.8), "#b9bec3", 0.6);
        if (up) lock(a + t / 2, b + l * 0.485, t * 0.13); else lock(a + l * 0.485, b + t / 2, t * 0.15);
        lamp(up ? a + ww / 2 - 1.3 : L - 6, up ? b + hh - 1.6 : b + hh / 2, LED);
      } else if (hh > ww) {                                                          // M.2：直的小抽取匣
        put(3, "#33373b", R(a + ww * 0.12, b + hh * 0.06, ww * 0.76, hh * 0.86, 0.8), "#0c0d0e"); put(4, "#08090a", R(a + ww * 0.38, b + hh * 0.2, ww * 0.24, hh * 0.2, 0.6)); lock(a + ww / 2, b + hh * 0.52, ww * 0.14);
      } else {
        const grip = ww * 0.65, r = Math.min(3.2, hh * 0.3);
        put(3, "#050607", hh > 13 ? X(a + 2.5, b + 1.6, grip - 4, hh - 3.4, 3.4) : [0, 1, 2, 3].map((k) => R(a + 3 + (k * (grip - 5)) / 4, b + hh * 0.36, (grip - 5) / 4 - 2, hh * 0.26, 0.8)).join(""));
        put(3, "#34383c", R(a + grip, b + 0.6, ww - grip - 0.8, hh - 1.2, 0.8), "#0c0d0e"); lock(a + ww - r - 2, b + hh * 0.46, r); lamp(a + grip + 1, b + hh - 1.8, LED); lamp(a + grip + 4.4, b + hh - 1.8, "#f0a030");
      }
    }
  };
  const socket = (kind: Socket["kind"], x: number, y: number, ww: number, hh: number) => sockets.push({ kind, x: r1(x), y: r1(y), w: r1(ww), h: r1(hh) });
  /** 整面畫完：把抽取架畫進外接槽，並交出每一槽的位置（占好幾槽的合成一塊） */
  const fill = (): Slot[] => {
    spread();
    const gone = new Set<string>();
    for (const o of outer) {
      if (gone.has(o.key)) continue;
      const mine = cages.find((k) => k.bay_key === o.key), all = mine ? outer.filter((p) => spanned(o.key, mine.span).includes(p.key)) : [o];
      const X = Math.min(...all.map((p) => p.x)), Y = Math.min(...all.map((p) => p.y)), W = Math.max(...all.map((p) => p.x + p.w)) - X, H = Math.max(...all.map((p) => p.y + p.h)) - Y;
      for (const p of all) gone.add(p.key);
      if (mine?.drives) cage(mine.drives, X, Y, W, H);
      slots.push({ key: o.key, upright: H > W * 1.2, x: r1(X), y: r1(Y), w: r1(W), h: r1(H) });
    }
    return slots;
  };
  const paint = (it: Item, x: number, y: number, ww: number, hh: number): void => {
    // C13、C19 這類插座是橫的長方形；量到的外框是直的，實物就是轉了 90 度裝的
    if (/^iecl?$/.test(it.kind) && !it.turn && !it.tags && it.rows < 2 && ww / it.n < Math.min(it.h, hh) * 0.9) { paint({ ...it, turn: ">", h: Math.min(it.h, hh) }, x, y, ww, hh); return; }
    if (it.turn && !it.tags && it.rows < 2) {                         // 一個一個畫正的，再繞自己的中心轉
      const one = ww / it.n, fh = Math.min(it.h, hh), cy = y + hh / 2, side = it.turn !== "^";
      for (let i = 0; i < it.n; i++) {
        const cx = x + (i + 0.5) * one, [bw, bh] = side ? [fh, one] : [one, fh], at = sockets.length;
        spin = { x: cx, y: cy, turn: it.turn };
        paint({ ...it, turn: undefined, n: 1, w: bw, h: bh }, cx - bw / 2, cy - bh / 2, bw, bh);
        spin = null;
        if (side) for (const p of sockets.slice(at)) Object.assign(p, { x: r1(cx - p.h / 2), y: r1(cy - p.w / 2), w: p.h, h: p.w });
      }
      return;
    }
    if (it.slots && it.kind !== "od" && it.kind !== "fd") {
      const up = /v$/.test(it.kind), n = up || /^(?:slot|pci)$/.test(it.kind) ? it.n : 1, fh = it.h > 0 ? Math.min(it.h, hh) : hh, fy = y + (hh - fh) / 2;
      for (let i = 0; i < n; i++) {
        const [key, inside] = (it.slots[i] ?? "").split("="), [sx, sy, sw, sh] = up ? [x + (i * ww) / n, fy, ww / n, fh] : [x, fy + (i * fh) / n, ww, fh / n];
        const mine = key ? cards.find((k) => k.bay_key === key) : undefined, hint = inside && part(inside);
        if (key) slots.push({ key, upright: up || (it.kind === "mb" && sh > sw), x: r1(sx), y: r1(sy), w: r1(sw), h: r1(sh) });
        if (it.kind === "mb") { if (mine?.panel) board(mine.panel, key, sx, sy, sw, sh); else if (it.n > 1) put(2, "#17181a", rect(sx, sy, sw, sh, 1), METAL_EDGE); }
        else if (taken.has(key)) roomy.push({ key, kind: it.kind, x: sx, y: sy, w: sw, h: sh, blank: () => (mine ? card(mine, key, it.kind, sx, sy, sw, sh) : paint({ ...it, slots: undefined, n: 1 }, sx, sy, sw, sh)) });
        else if (mine) card(mine, key, it.kind, sx, sy, sw, sh);
        else if (hint && /^(rj|sfp|qsfp)$/.test(hint.kind)) { put(2, "#b4b9be", rect(sx, sy, sw, sh, 1), METAL_EDGE); const full = Math.min(hint.w * 1.25, sw - 4); paint(hint, sx + (sw - full) / 2, sy, full, sh); }
        else paint({ ...it, slots: undefined, n: 1 }, sx, sy, sw, sh);
      }
      return;
    }
    if (it.tags) {
      const at = sockets.length;
      paint({ ...it, tags: undefined }, x, y, ww, hh);
      sockets.slice(at).forEach((p, i) => { if (it.tags![i]) p.tag = it.tags![i]; });
      return;
    }
    if (it.rows > 1 && it.h > 0) {                                    // 上下疊的孔：一列一列畫，編號是先上後下、再往右
      const f = Math.min(it.h, hh), top = y + (hh - f) / 2, at = sockets.length;
      for (let r = 0; r < it.rows; r++) paint({ ...it, turn: it.turn === "~" ? (r % 2 ? "^" : undefined) : it.turn, rows: 1, h: it.turn === ">" || it.turn === "<" ? f / it.rows : SIZE[it.kind][1] }, x, top + r * (f / it.rows), ww, f / it.rows);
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
          const key = it.kind === "slim" ? null : it.slots?.[r] ?? `${it.kind}${outer.filter((o) => o.key.startsWith(it.kind)).length + 1}`;
          if (key) outer.push({ key, x: x + 0.6, y: Y, w: ww - 1.2, h: H });
          bays.push({ size: it.kind === "od" ? "5.25" : it.kind === "fd" ? "3.5" : "slim", external: true, group, x: r1(x + 0.6), y: r1(Y), w: r1(ww - 1.2), h: r1(H) });
          if (key && under.has(key)) continue;                                       // 蓋板拆掉、換成抽取架
          face(1, x + 0.6, Y, ww - 1.2, H, c.tray, "#000", 1);
          if (it.kind === "slim") { if (!c.lids) put(2, "#5a6067", rect(x + ww - 16, Y + H / 2 - 1.2, 9, 2.4, 1)); }
          else if (c.lids === "mesh") put(2, tone(c.tray, 0.3), hex(x + 5, Y + 3, ww - 10, H - 6, 5.6));
          else if (!c.lids) put(2, "none", rect(x + 4, Y + 3, ww - 8, H - 6, 1), "#00000066", 0.7);
          if (!c.lids) put(3, "#0b0c0d", rect(x + 6, Y + H / 2 - 2.5, 1.6, 5) + rect(x + ww - 7.6, Y + H / 2 - 2.5, 1.6, 5));
        }
        break;
      }
      case "slit": put(2, tone(c.body, 0.35), squares(x + 1, y + 2, ww - 2, hh - 4, 1.7, 1.3)); break;
      case "foam": foam(x, y, ww, hh, it.color ?? "#c9b68a"); break;
      case "mesh": mesh(x, y, ww, hh, it.color ?? "#8a8f94"); break;
      case "lattice": {                                                                // 前蓋板的大六角框：看得到後面的硬碟，框與框之間用橫桿連著
        const base = it.color ?? "#a89c88", k = it.n > 1 ? it.n : Math.max(1, Math.round(ww / (hh * 1.06))), step = ww / k, R = step * (it.n > 1 ? 0.35 : 0.41), cy = y + hh / 2, H = hh * 0.45, sw = Math.max(1.8, Math.min(5, hh * 0.055));
        if (behind && !mono) seen.push([[x, y], [x + ww, y], [x + ww, y + hh], [x, y + hh]]); else put(1, "#0b0c0e", rect(x, y, ww, hh, 2), "#000", 0.6);
        const at = Array.from({ length: k }, (_, i) => x + (i + 0.5) * step);
        put(3, "none", at.map((cx) => `M${r1(cx - R)} ${r1(cy)}L${r1(cx - R / 2)} ${r1(cy - H)}h${r1(R)}L${r1(cx + R)} ${r1(cy)}L${r1(cx + R / 2)} ${r1(cy + H)}h${r1(-R)}z`).join("") + at.slice(1).map((cx) => `M${r1(cx - step + R)} ${r1(cy)}H${r1(cx - R)}`).join("") + `M${r1(x)} ${r1(cy)}H${r1(at[0] - R)}M${r1(at[k - 1] + R)} ${r1(cy)}H${r1(x + ww)}`, base, sw);
        put(4, "none", at.map((cx) => `M${r1(cx - R / 2)} ${r1(cy - H - sw * 0.25)}h${r1(R)}`).join(""), "#ffffff66", 0.6); break;
      }
      case "skew": case "skewl": {                                                     // 斜的飾條（平行四邊形）：由左上往右下（skewl 由右上往左下），數字是飾條占寬度的百分比
        const q = (ww * (it.n > 1 ? it.n : 40)) / 100, base = it.color ?? c.body, pts = it.kind === "skew" ? [[x, y], [x + q, y], [x + ww, y + hh], [x + ww - q, y + hh]] : [[x + ww - q, y], [x + ww, y], [x + q, y + hh], [x, y + hh]];
        put(2, base, pts.map(([a, b], i) => `${i ? "L" : "M"}${r1(a)} ${r1(b)}`).join("") + "z", tone(base, 0.62), 0.5); break; }
      case "cord": case "cordl": {                                                     // 固定的電源線：從上端的護套往下彎（cordl 往左下），數字是線的粗細 mm
        const [a, b] = it.kind === "cord" ? [x, x + ww] : [x + ww, x], base = it.color ?? "#1b1c1e", path = `M${r1(a)} ${r1(y)}Q${r1(a + (b - a) * 0.72)} ${r1(y + hh * 0.42)} ${r1(b)} ${r1(y + hh)}`;
        put(6, "none", path, base, it.n > 1 ? it.n : 6); put(7, "none", path, tone(base, 1.6), 1); break; }
      case "gap": case "gapu": {                                                       // 前蓋板的梯形開口（gap 上寬下窄、gapu 下寬上窄，數字是兩側各往內縮百分之幾）：看得到後面的硬碟
        const q = (ww * (it.n > 1 ? it.n : 8)) / 100, up = it.kind === "gapu", pts: [number, number][] = up ? [[x + q, y], [x + ww - q, y], [x + ww, y + hh], [x, y + hh]] : [[x, y], [x + ww, y], [x + ww - q, y + hh], [x + q, y + hh]];
        const d = pts.map(([a, b], i) => `${i ? "L" : "M"}${r1(a)} ${r1(b)}`).join("") + "z";
        if (behind && !mono) { seen.push(pts); put(1, "none", d, "#0b0c0e", 0.8); } else put(1, "#0b0c0e", d, "#000", 0.6);
        break; }
      case "slats": { const base = it.color ?? c.body, n = Math.max(3, Math.floor((ww - 8) / 7.5)), s = (ww - 8) / n, lean = Math.min(hh * 0.35, 9), top = y + hh * 0.2, len = hh * 0.6;      // 斜條散熱孔
        put(1, base, rect(x, y, ww, hh, 1), tone(base, 0.6), 0.6); put(2, tone(base, base > "#8" ? 0.45 : 0.3), Array.from({ length: n - 1 }, (_, i) => `M${r1(x + 4 + i * s + lean)} ${r1(top)}h${r1(s * 0.5)}l${r1(-lean)} ${r1(len)}h${r1(-s * 0.5)}z`).join("")); put(3, "#ffffff22", rect(x + 1, y + 0.8, ww - 2, 0.9)); break; }
      case "diam": { const base = it.color ?? "#b9bbbd", dw = 13, dh = 7, cols = Math.max(1, Math.floor((ww - 6) / dw)), rows = Math.max(1, Math.floor((hh - 4) / (dh / 2)) - 1);                 // 菱形孔
        let d = ""; for (let r = 0; r < rows; r++) for (let i = 0; i < cols - (r % 2); i++) { const cx = x + (ww - cols * dw) / 2 + (i + 0.5 + (r % 2) / 2) * dw, cy = y + (hh - (rows + 1) * (dh / 2)) / 2 + ((r + 1) * dh) / 2; d += `M${r1(cx - 4.6)} ${r1(cy)}l4.6 -2.3l4.6 2.3l-4.6 2.3z`; }
        put(1, base, rect(x, y, ww, hh, 1), tone(base, 0.6), 0.6); put(2, "#17191c", d); break; }
      case "hexring": { const q = Math.min(ww, fh) / 2 - 2.5, cx = x + ww / 2, cy = fy + fh / 2, col = it.color ?? "#ef6a1f", pts = [0, 1, 2, 3, 4, 5].map((i) => `${i ? "L" : "M"}${r1(cx + Math.cos((i * Math.PI) / 3) * q)} ${r1(cy + Math.sin((i * Math.PI) / 3) * q)}`).join("") + "z";     // 前蓋板正中間發亮的六角框
        put(3, "none", pts, `${col}55`, 6); put(4, "none", pts, col, 2.6); break; }
      case "box": put(level(x, y, ww, hh), it.color ?? c.body, rect(x, y, ww, hh, 1), tone(it.color ?? c.body, 0.62), 0.5); break;
      case "ring": frames.push([x, y, ww, hh]); put(2, "none", rect(x, y, ww, hh, Math.min(ww, hh) * 0.12), it.color ?? c.edge, 1); break;
      case "ko": {                                                                     // D-sub 的預留敲孔：六角形的開口、兩端是螺絲孔，只看得到沖壓的細線
        const up = hh > ww, l = up ? hh : ww, t = up ? ww : hh, a = l * 0.15, k = t * 0.22, m = t * 0.17, e = l * 0.05, pts = [[a, k], [a + k, 0], [l - a - k, 0], [l - a, k], [l - a, t / 2 - m], [l - e, t / 2 - m], [l, t / 2], [l - e, t / 2 + m], [l - a, t / 2 + m], [l - a, t - k], [l - a - k, t], [a + k, t], [a, t - k], [a, t / 2 + m], [e, t / 2 + m], [0, t / 2], [e, t / 2 - m], [a, t / 2 - m]];
        put(2, "none", pts.map(([u1, v1], i) => `${i ? "L" : "M"}${r1(x + (up ? v1 : u1))} ${r1(y + (up ? u1 : v1))}`).join("") + "z", it.color ?? tone(c.body, 0.5), 0.5); break; }
      case "cut": { const q = r1((hh * (it.n > 1 ? it.n : 20)) / 100), base = it.color ?? c.body;                                      // 上方兩角切掉的凸起蓋板
        put(1, base, `M${r1(x)} ${r1(y + hh)}V${r1(y + q)}L${r1(x + q)} ${r1(y)}H${r1(x + ww - q)}L${r1(x + ww)} ${r1(y + q)}V${r1(y + hh)}z`, tone(base, 0.55), 0.6); put(2, "#ffffff26", rect(x + q, y + 0.5, ww - 2 * q, 0.8)); break; }
      case "circ": put(2, "none", oval(x + ww / 2, y + hh / 2, ww / 2, hh / 2), it.color ?? c.edge, 1); break;
      case "dot": put(level(x, y, ww, hh), it.color ?? c.dark, oval(x + ww / 2, y + hh / 2, ww / 2, hh / 2), tone(it.color ?? c.dark, 0.6), 0.5); break;
      case "hatch": { const lean = hh * 0.7, step = Math.max(3.4, hh * 0.62), k = step * 0.52, cnt = Math.max(1, Math.floor((ww - lean) / step)); let d = ""; for (let i = 0; i < cnt; i++) d += `M${r1(x + i * step)} ${r1(y + hh)}l${r1(lean)} ${r1(-hh)}h${r1(k)}l${r1(-lean)} ${r1(hh)}z`; put(2, it.color ?? c.dark, d); break; }
      case "holes": put(2, it.color ?? "#1a1c1f", it.n >= 26 && it.rows === 2 ? hex(x, y, ww, hh, it.n / 10, 0.5) : hex(x, y, ww, hh, gap(it, 4.6))); break;
      case "grid": { const q = gap(it, 0); put(2, it.color ?? "#1a1c1f", squares(x, y, ww, hh, q ? q * 0.66 : 5, q ? q * 0.34 : 1.6)); break; }
      case "diag": {                                                                   // 45 度的條紋：每一條切齊方塊的四邊
        const q = gap(it, 5.6) * (mono ? 3 : 1), pt = (u: number, v: number) => `${r1(x + u)} ${r1(y + v)}`, low = (k: number) => pt(k - Math.min(hh, k), Math.min(hh, k)), high = (k: number) => pt(Math.min(ww, k), k - Math.min(ww, k)); let d = "";
        for (let a = q * 0.5; a < ww + hh; a += q * Math.SQRT2) {
          const b = Math.min(ww + hh, a + q * 0.68);
          d += `M${low(a)}L${high(a)}${a < ww && b > ww ? `L${pt(ww, 0)}` : ""}L${high(b)}L${low(b)}${a < hh && b > hh ? `L${pt(0, hh)}` : ""}z`;
        }
        put(level(x, y, ww, hh), it.color ?? c.dark, d); break;
      }
      case "brush": {                                                                  // 直的髮絲紋：深淺兩種半透明的細線，位置用固定的亂數
        const d = ["", ""], rnd = (a: number) => { const v = Math.sin(a * 91.7 + 3.1) * 43758.5453; return v - Math.floor(v); }, k = Math.min(160, Math.floor(ww / 0.9));
        for (let i = 0; i < k; i++) { const from = rnd(i) < 0.5 ? 0 : rnd(i + 500) * 0.5, to = rnd(i + 900) < 0.5 ? 1 : 0.55 + rnd(i + 1300) * 0.45; d[rnd(i + 1700) < 0.5 ? 0 : 1] += rect(x + ((i + 0.2) * ww) / k, y + hh * from, 0.3 + rnd(i + 2100) * 0.4, hh * (to - from)); }
        const z = level(x, y, ww, hh); put(z, "#ffffff10", d[0]); put(z, "#0000002e", d[1]); break;
      }
      case "ramp": put(level(x, y, ww, hh), it.color ?? c.body, `M${r1(x)} ${r1(y + hh)}L${r1(x + ww)} ${r1(y)}V${r1(y + hh)}z`); break;
      case "dash": { const q = gap(it, 8.4), len = it.n >= 26 ? q * 0.84 : 4.8, tall = it.n >= 26 ? q * 0.3 : 1.8, cols = Math.max(1, Math.round(ww / q)), rows = Math.max(it.n >= 26 ? 1 : 2, Math.round(hh / (q / 2))); let d = ""; for (let r = 0; r < rows; r++) for (let i = 0; i < cols; i++) d += rect(x + ((i + 0.5) * ww) / cols - len / 2, y + ((r + 0.5) * hh) / rows - tall / 2, len, tall, tall / 2); put(2, it.color ?? "#1a1c1f", d); break; }
      case "grille": {                                                                 // 風扇前面的方孔：四個角切掉，中間看得到風扇軸心
        const cols = Math.max(3, Math.round(ww / 6.6)), rows = Math.max(3, Math.round(hh / 6.6)), a = ww / cols, b = hh / rows; let d = "", hub = "";
        for (let r = 0; r < rows; r++) for (let i = 0; i < cols; i++) {
          const u1 = Math.abs((i + 0.5) / cols - 0.5) * 2, v1 = Math.abs((r + 0.5) / rows - 0.5) * 2;
          if (u1 * u1 + v1 * v1 > (it.n ? 1.32 : 1.2)) continue;
          const one = rect(x + i * a + 0.7, y + r * b + 0.7, a - 1.4, b - 1.4, 0.4); if (it.n && u1 * u1 + v1 * v1 < 0.16) hub += one; else d += one;
        }
        put(2, it.color ?? "#1a1c1f", d); put(2, "#6d7278", hub); break;
      }
      case "leds": put(3, it.color ?? "#4fae4a", Array.from({ length: it.n * it.rows }, (_, k) => rect(x + ((k % it.n) + 0.5) * (ww / it.n) - 1.1, y + (Math.floor(k / it.n) + 0.5) * (hh / it.rows) - 1.1, 2.2, 2.2, 0.4)).join("")); break;
      case "sweep": put(1, it.color ?? c.dark, `M${r1(x)} ${r1(y + hh)}c${r1(ww * 0.09)} ${r1(-hh * 0.18)} ${r1(ww * 0.08)} ${r1(-hh)} ${r1(ww * 0.3)} ${r1(-hh)}h${r1(ww * 0.7)}v${r1(hh)}z`); break;
      case "wave": put(1, it.color ?? "#c9cdd1", `M${r1(x)} ${r1(y + hh)}v${r1(-hh * 0.45)}q${r1(ww * 0.03)} ${r1(-hh * 0.5)} ${r1(ww * 0.12)} ${r1(-hh * 0.45)}q${r1(ww * 0.14)} ${r1(hh * 0.12)} ${r1(ww * 0.38)} 0q${r1(ww * 0.24)} ${r1(hh * 0.12)} ${r1(ww * 0.38)} 0q${r1(ww * 0.09)} ${r1(-hh * 0.05)} ${r1(ww * 0.12)} ${r1(hh * 0.45)}v${r1(hh * 0.45)}z`, tone(it.color ?? "#c9cdd1", 0.55), 0.6); break;
      case "soft": put(level(x, y, ww, hh), it.color ?? c.body, rect(x, y, ww, hh, (Math.min(ww, hh) * (it.n > 1 ? it.n : 16)) / 100), tone(it.color ?? c.body, 0.62), 0.6); break;
      case "orb": { const R = ww / 2, k = Math.sqrt(Math.max(0, R * R - (hh * hh) / 4)), X = x + R;                        // 比面板高的圓，上下被面板邊緣切掉（寬是直徑）
        put(1, it.color ?? c.body, `M${r1(X - k)} ${r1(y)}H${r1(X + k)}A${r1(R)} ${r1(R)} 0 0 1 ${r1(X + k)} ${r1(y + hh)}H${r1(X - k)}A${r1(R)} ${r1(R)} 0 0 1 ${r1(X - k)} ${r1(y)}z`); break; }
      case "bow": put(1, it.color ?? c.body, `M${r1(x + ww * 0.024)} ${r1(y)}H${r1(x + ww * 0.976)}Q${r1(x + ww)} ${r1(y + hh * 0.4)} ${r1(x + ww)} ${r1(y + hh * 0.72)}L${r1(x + ww * 0.984)} ${r1(y + hh)}H${r1(x + ww * 0.016)}L${r1(x)} ${r1(y + hh * 0.72)}Q${r1(x)} ${r1(y + hh * 0.4)} ${r1(x + ww * 0.024)} ${r1(y)}z`, tone(it.color ?? c.body, 0.62), 0.6); break;
      case "trap": put(1, it.color ?? c.body, `M${r1(x)} ${r1(y)}H${r1(x + ww)}L${r1(x + ww * 0.978)} ${r1(y + hh * 0.93)}H${r1(x + ww * 0.97)}V${r1(y + hh)}H${r1(x + ww * 0.03)}V${r1(y + hh * 0.93)}H${r1(x + ww * 0.022)}z`, tone(it.color ?? c.body, 0.62), 0.6); put(2, tone(it.color ?? c.body, 0.8), rect(x + ww * 0.03, y + hh * 0.93, ww * 0.94, hh * 0.07 - 0.3)); break;
      case "tab": { const q = Math.min(ww / 2, hh); put(1, it.color ?? c.body, `M${r1(x)} ${r1(y)}H${r1(x + ww)}V${r1(y + hh - q)}A${r1(ww / 2)} ${r1(q)} 0 0 1 ${r1(x)} ${r1(y + hh - q)}z`, tone(it.color ?? c.body, 0.78), 0.6); break; }
      case "lid": case "dome": {                                                      // 紋路順著輪廓往下，越靠近前緣越平
        const base = it.color ?? c.body, half = it.kind === "lid" ? LID : DOME, all = [...half, ...half.slice(0, -1).reverse().map(([a, b]) => [1 - a, b])], lines = mono ? Math.min(2, it.n) : it.n;
        put(1, base, `${smooth(all.map(([a, b]) => [x + a * ww, y + b * hh]))}z`, tone(base, 0.62), 0.6);
        let d = ""; for (let i = 1; i <= lines; i++) { const t = (i / (lines + 1)) * (it.kind === "dome" ? 0.62 : 0.78), inset = 0.17 * (1 - t) ** 2.2 + 0.012; d += smooth(all.slice(3, -3).map(([a, b]) => [x + ww * (inset + ((a - 0.15) / 0.7) * (1 - 2 * inset)), y + hh * (t + b * (1 - t) * 0.8)])); }
        if (d) put(2, "none", d, tone(base, base < "#8" ? 1.22 : 0.8), 0.7); break;
      }
      case "petal": put(1, it.color ?? c.body, smooth(Array.from({ length: 32 }, (_, i) => { const a = (i / 32) * 2 * Math.PI, q = 0.86 + 0.14 * Math.cos(4 * a); return [x + (ww / 2) * (1 + q * Math.cos(a)), y + (hh / 2) * (1 + q * Math.sin(a))]; }), true), tone(it.color ?? c.body, 0.62), 0.9); break;
      case "wedge": { const base = it.color ?? "#e3e5e7", edge = (t: number) => `C${r1(x + ww * 0.86)} ${r1(y + hh * 0.3)} ${r1(x + ww * 0.75)} ${r1(y + hh * 0.62)} ${r1(x + ww * t)} ${r1(y + hh)}`;
        put(1, base, `M${r1(x)} ${r1(y)}H${r1(x + ww)}${edge(0.72)}H${r1(x)}z`, tone(base, 0.6), 0.5); put(2, "#00000022", rect(x + 0.4, y + hh * 0.82, ww * 0.735, hh * 0.18 - 0.4)); break; }
      case "stick": case "stickl": case "stickr": {
        const base = it.color ?? c.body, z = it.n > 1 ? 3 : 1, lean = it.kind === "stick" ? 0 : it.kind === "stickl" ? -1 : 1, foot = lean ? Math.min(ww * 0.8, hh * 0.14) : ww, room = ww - foot, bx = lean < 0 ? x + ww - foot : x, at = (t: number, k: number) => [bx + foot / 2 + lean * (room + foot * 0.2) * (1 - t) + (foot / 2) * k, y + hh * t] as const, pt = (t: number, k: number) => at(t, k).map(r1).join(" ");
        put(z, base, `M${pt(1, -1)}L${pt(0.46, -0.8)}L${pt(0.45, -0.56)}L${pt(0.03, -0.42)}Q${pt(0, 0)} ${pt(0.03, 0.42)}L${pt(0.45, 0.56)}L${pt(0.46, 0.8)}L${pt(1, 1)}z`, tone(base, base < "#8" ? 1.35 : 0.62), 0.6);
        put(z + 1, "none", [0.46, 0.76, 0.8].map((t) => `M${pt(t, -0.86)}L${pt(t, 0.86)}`).join(""), tone(base, base < "#8" ? 1.35 : 0.75), 0.6); break;
      }
      case "blade": { const base = it.color ?? c.body, line2 = tone(base, base < "#8" ? 1.35 : 0.75), z = it.n > 1 ? 3 : 1; put(z, base, `M${r1(x + ww * 0.08)} ${r1(y + hh)}L${r1(x + ww * 0.12)} ${r1(y + ww * 0.4)}Q${r1(x + ww * 0.14)} ${r1(y)} ${r1(x + ww / 2)} ${r1(y)}Q${r1(x + ww * 0.86)} ${r1(y)} ${r1(x + ww * 0.88)} ${r1(y + ww * 0.4)}L${r1(x + ww * 0.92)} ${r1(y + hh)}z`, tone(base, base < "#8" ? 1.35 : 0.62), 0.6); put(z + 1, "none", line(x + ww * 0.1, y + hh * 0.84, ww * 0.8, 0) + line(x + ww * 0.32, y + ww * 0.6, 0, hh * 0.72), line2, 0.6); break; }
      case "louver": { const k = Math.max(4, mono ? Math.ceil(it.n / 2) : it.n); put(2, "none", Array.from({ length: k }, (_, i) => { const t = i / (k - 1), q = (ww / 2) * (0.16 + 0.84 * t ** 0.62), Y = y + hh * t; return `M${r1(x + ww / 2 - q)} ${r1(Y)}q${r1(q)} ${r1(q * 0.06)} ${r1(2 * q)} 0`; }).join(""), it.color ?? "#5a6067", 1.3); break; }
      case "can": { const base = it.color ?? c.body, q = ww * 0.075, a = `a${r1(ww / 2)} ${r1(q)} 0 0`; put(1, base, `M${r1(x)} ${r1(y + q)}${a} 1 ${r1(ww)} 0V${r1(y + hh - q)}${a} 1 ${r1(-ww)} 0z`, tone(base, 0.62), 0.6);
        put(2, tone(base, 0.86), oval(x + ww / 2, y + q, ww * 0.485, q * 0.94), tone(base, 0.62), 0.5); put(3, base, oval(x + ww / 2, y + q, ww * 0.36, q * 0.7), tone(base, 0.62), 0.5); break; }
      case "slant": put(2, it.color ?? "#2b1518", it.n > 1 ? `M${r1(x)} ${r1(y)}H${r1(x + ww)}V${r1(y + hh)}H${r1(x + ww * 0.755)}z` : `M${r1(x)} ${r1(y)}H${r1(x + ww * 0.565)}L${r1(x + ww)} ${r1(y + hh)}H${r1(x)}z`, "#0c0d0e", 0.6); break;      // 一邊斜的透明窗：1 右邊往外斜、2 左邊往內斜
      case "tri": put(2, it.color ?? "#5a6067", `M${r1(x)} ${r1(y + hh)}L${r1(x + ww / 2)} ${r1(y)}L${r1(x + ww)} ${r1(y + hh)}z`); break;
      case "up": put(2, "none", line(x, y + hh, ww, -hh), it.color ?? "#a9aeb3", 0.8); break;
      case "down": put(2, "none", line(x, y, ww, hh), it.color ?? "#a9aeb3", 0.8); break;
      case "rocker": { const tall = fh >= ww; put(2, "#17191c", rect(x, fy, ww, fh, 0.8), "#5a5f65", 0.6); put(3, "#2c3035", tall ? rect(x + 1, fy + fh / 2, ww - 2, fh / 2 - 1, 0.6) : rect(x + 1, fy + 1, ww / 2 - 1, fh - 2, 0.6));
        put(4, "none", tall ? line(x + ww / 2, fy + fh * 0.28, 0, fh * 0.16) + disc(x + ww / 2, fy + fh * 0.72, Math.min(ww * 0.22, fh * 0.12)) : line(x + ww * 0.66, fy + fh / 2, ww * 0.16, 0) + disc(x + ww * 0.28, fy + fh / 2, Math.min(fh * 0.22, ww * 0.12)), "#e8eaec", 0.8); break; }
      case "pad": case "solid": put(1, it.color ?? c.body, rect(x, y, ww, hh, 1.5), tone(it.color ?? c.body, 0.6), 0.6); put(2, "#ffffff22", rect(x + 1.5, y + 0.8, ww - 3, 0.8)); break;
      case "perf": put(1, it.color ?? c.dark, rect(x, y, ww, hh, 1.5), tone(it.color ?? c.dark, 0.6), 0.6); put(2, tone(it.color ?? "#5a6067", 0.35), hex(x + 1.5, y + 1.5, ww - 3, hh - 3, Math.max(4, Math.sqrt((ww * hh) / 1200)))); break;
      case "ribs": case "ribsv": { const base = it.color ?? c.tray, up = it.kind === "ribsv", len = up ? ww : hh, k = it.n >= 24 ? it.n : Math.max(3, Math.min(60, Math.round(len / (len > 200 ? 7 : 5)))), g = len / k;
        put(1, base, rect(x, y, ww, hh, 1.5), tone(base, 0.55), 0.6); put(2, tone(base, 0.4), Array.from({ length: k }, (_, i) => (up ? rect(x + (i + 0.55) * g, y + 1, g * 0.4, hh - 2) : rect(x + 1, y + (i + 0.55) * g, ww - 2, g * 0.4))).join("")); break; }
      case "glow": case "glowv": put(3, it.color ?? "#2f9bff", rect(x, y, ww, hh, 0.8)); put(4, "#ffffff40", it.kind === "glow" ? rect(x + 1, y + 0.3, Math.max(1, ww - 2), Math.min(0.6, hh / 2)) : rect(x + 0.3, y + 1, Math.min(0.6, ww / 2), Math.max(1, hh - 2))); break;
      case "plateL": case "plateR": { const sw = 9.5, sx = it.kind === "plateL" ? x + 2.6 : x + ww - 2.6 - sw; put(3, tone(c.body, 1.12), rect(x, y + 1, ww, hh - 2, 4), tone(c.body, 0.5), 0.7); put(4, "#ffffff44", rect(x + 3, y + 1.6, ww - 6, 0.8)); put(4, tone(c.body, 0.28), rect(sx, y + 3, sw, hh - 6, sw / 2), tone(c.body, 0.45), 0.9); put(5, tone(c.body, 0.62), rect(sx + 1.4, y + 6, 1.4, Math.max(1, hh - 12), 0.7)); break; }
      case "hdmi": each((px) => { const X = px + 0.4, k = one - 0.8; put(2, METAL, `M${r1(X)} ${r1(fy)}h${r1(k)}v${r1(fh * 0.6)}l${r1(-k * 0.13)} ${r1(fh * 0.4)}h${r1(-k * 0.74)}l${r1(-k * 0.13)} ${r1(-fh * 0.4)}z`, METAL_EDGE); put(3, HOLE, `M${r1(X + 1)} ${r1(fy + 0.9)}h${r1(k - 2)}v${r1(fh * 0.42)}l${r1(-k * 0.11)} ${r1(fh * 0.28)}h${r1(2 - k + k * 0.22)}l${r1(-k * 0.11)} ${r1(-fh * 0.28)}z`); put(4, "#8b9096", rect(X + k * 0.24, fy + fh * 0.36, k * 0.52, 0.9)); }); break;
      case "dp": each((px) => { const X = px + 0.4, k = one - 0.8; put(2, METAL, `M${r1(X)} ${r1(fy)}h${r1(k)}v${r1(fh)}h${r1(2.4 - k)}l-2.4 -2.4z`, METAL_EDGE); put(3, HOLE, `M${r1(X + 1)} ${r1(fy + 1)}h${r1(k - 2)}v${r1(fh - 2)}h${r1(4 - k)}l-2 -2z`); put(4, "#8b9096", rect(X + k * 0.22, fy + fh * 0.4, k * 0.56, 0.9)); }); break;
      case "usbcv": each((px) => { const X = px + (one - 3.8) / 2; socket("usb", X, fy, 3.8, fh); put(3, METAL, rect(X, fy, 3.8, fh, 1.8), METAL_EDGE); put(4, HOLE, rect(X + 0.9, fy + 1.2, 2, fh - 2.4, 0.9)); }); break;
      case "usbb": each((px) => { socket("usb", px + 0.4, fy, one - 0.8, fh); put(2, METAL, rect(px + 0.4, fy, one - 0.8, fh, 0.6), METAL_EDGE); put(3, HOLE, rect(px + 1.4, fy + 1, one - 2.8, fh - 2, 1.2)); put(4, "#2f7bd6", rect(px + one / 2 - 1.7, fy + fh * 0.36, 3.4, fh * 0.34)); }); break;
      case "esata": each((px) => { put(2, METAL, rect(px + 0.4, fy, one - 0.8, fh, 0.6), METAL_EDGE); put(3, HOLE, rect(px + 1.4, fy + 1, one - 2.8, fh - 2)); put(4, "#8b9096", rect(px + 3.4, fy + fh * 0.44, one - 6.8, 0.9)); }); break;
      case "sas": each((px) => { socket("sas", px + 0.4, fy, one - 0.8, fh); put(2, METAL, rect(px + 0.4, fy, one - 0.8, fh, 0.6), METAL_EDGE); put(3, HOLE, rect(px + 1.6, fy + 1.2, one - 3.2, fh - 2.6)); put(4, "#2f7bd6", rect(px + 2.4, fy + fh - 1.6, one - 4.8, 1)); }); break;
      case "btn": each((px) => { put(2, "#1c1e21", disc(px + one / 2, fy + fh / 2, fh * 0.46), "#6d7278"); put(3, "#3a3f45", disc(px + one / 2, fy + fh / 2, fh * 0.26)); }); break;
      case "key": put(2, "#a7adb3", disc(x + ww / 2, fy + fh / 2, fh * 0.46), "#4a4f55"); put(3, "#15171a", disc(x + ww / 2, fy + fh * 0.4, fh * 0.13) + rect(x + ww / 2 - 0.7, fy + fh * 0.4, 1.4, fh * 0.32)); break;
      case "lcdw": put(2, "#101215", rect(x, fy, ww, fh, 2.4), "#565c63"); put(3, it.color ?? "#2946c8", rect(x + 16, fy + 4.5, ww - 32, fh - 9, 0.8), "#0a0c12"); put(4, "#ffffff22", rect(x + 17, fy + 5.2, ww - 34, 2)); put(3, "#1d2024", [x + 8, x + ww - 8].map((cx) => disc(cx, fy + fh * 0.28, 4) + disc(cx, fy + fh * 0.72, 4)).join(""), "#c9cdd1", 0.8);
        put(4, "#c9cdd1", [x + 8, x + ww - 8].map((cx) => [0.28, 0.72].map((q) => `M${r1(cx - 1.5)} ${r1(fy + fh * q + 1.1)}l1.5 -2.4l1.5 2.4z`).join("")).join("")); break;
      case "lcdr": put(2, "#c23a40", rect(x, fy, ww, fh, 2.6), "#7d1d22"); put(3, "#8f9b86", rect(x + 4, fy + 4, ww - 8, fh * 0.42, 0.8), "#2b2f28"); put(3, "#cfd2d5", [0, 1, 2, 3].map((k) => disc(x + 7.5 + k * ((ww - 15) / 3), fy + fh * 0.78, 3)).join(""), "#7d1d22"); break;
      case "vent": if (sheet) put(2, "#17191c", squares(x, y, ww, hh, 4.6, 1.5)); else { put(1, c.dark, rect(x, y, ww, hh, 1)); put(2, "#33373c", hex(x + 1, y + 1, ww - 2, hh - 2, 5)); } break;
      case "fan": each((px) => {                                                       // 有寫顏色＝可抽換的風扇模組：彩色框（紅、藍標示風向）、蜂巢網、中間一條把手
        if (!it.color) { fan(px, y, one, hh, sheet ? "#7d838a" : "#565b61"); return; }
        const q = Math.min(4, one * 0.06), bar = Math.min(6, one * 0.1);
        put(2, it.color, rect(px + 0.6, y, one - 1.2, hh, 1.4), tone(it.color, 0.6), 0.6); put(3, "#cdd0d3", rect(px + 0.6 + q, y + q, one - 1.2 - 2 * q, hh - 2 * q, 1));
        put(4, "#1c1e21", hex(px + 1.6 + q, y + q + 1, one - 3.2 - 2 * q, hh - 2 * q - 2, 4.6)); put(4, it.color, rect(px + (one - bar) / 2, y + q, bar, hh - 2 * q));
      }); break;
      case "slot": each((_px, i) => { const sh = hh / it.n; put(2, "#9da2a7", rect(x, y + i * sh + 0.8, ww, sh - 1.6, 1.4), METAL_EDGE); put(3, "#17191c", squares(x + 5, y + i * sh + 2.4, ww - 10, sh - 4.8, 2.8, 1.1)); }); break;
      case "card": each((_px, i) => { const sh = hh / it.n; face(1, x, y + i * sh + 0.5, ww, sh - 1, sheet ? "#c9cdd1" : c.tray, sheet ? METAL_EDGE : c.edge); put(2, c.latch, rect(x + 1.5, y + i * sh + 2.5, 5, sh - 5, 1) + rect(x + ww - 6.5, y + i * sh + 2.5, 5, sh - 5, 1)); put(3, "#33373c", hex(x + 12, y + i * sh + sh * 0.25, ww - 24, sh * 0.5, 4.4)); }); break;
      case "pci": case "pciv": break;                                 // 插槽已經用別的零件畫好，這裡只標出位置
      case "slotv": each((px) => { put(2, "#9da2a7", rect(px + 1, y, one - 2, hh, 1.4), METAL_EDGE); put(3, "#17191c", squares(px + 3, y + 5, one - 6, hh - 10, 2.8, 1.1)); }); break;
      case "ocp": put(2, "#9da2a7", rect(x, fy, ww, fh, 1.2), METAL_EDGE); put(3, "#17191c", squares(x + 6, fy + 2.6, ww - 12, fh - 5.2, 2.8, 1.1)); break;
      case "boss": put(2, "#b4b9be", rect(x, fy, ww, fh, 1.2), METAL_EDGE); for (const k of [0, 1]) { const q = ww / 2; put(3, "#8d9399", rect(x + k * q + 1.6, fy + 2, q - 3.2, fh - 4, 1), "#4a4f55"); put(4, "#17191c", squares(x + k * q + 3, fy + fh * 0.45, q - 6, fh * 0.4, 1.7, 0.9)); } break;
      case "nm": face(2, x, y, ww, hh, it.color ?? "#d0d3d5", METAL_EDGE, 1); put(4, "#1c1e21", hex(x + 14, y + 4, ww - 28, 9, 5.2)); put(4, "#2b2e32", disc(x + 6, y + 8, 2.6) + disc(x + ww - 6, y + 8, 2.6), "#6d7278"); break;      // 空的上行模組：蓋板，兩側是手轉螺絲
      case "stackv": socket("stack", x, fy, ww, fh); put(2, METAL, rect(x, fy, ww, fh, 0.8), METAL_EDGE); put(3, HOLE, [0, 1, 2].map((k) => rect(x + 2, fy + 3 + k * ((fh - 5) / 3), ww - 4, (fh - 5) / 3 - 2, 0.6)).join("")); put(4, "#666c73", [0, 1, 2].map((k) => rect(x + 4, fy + 2.2 + (k + 0.4) * ((fh - 5) / 3), ww - 8, 1.2)).join("")); break;
      case "grip": put(2, c.dark, rect(x + 3, y + 1, ww - 6, hh - 1, 3), "#4a4f55"); break;
      case "name": name = { x: r1(x + 2), y: r1(y + hh / 2), size: r1(Math.min(8, hh)), max: r1(ww - 4), fill: mono ? "currentColor" : it.color ?? c.text }; break;
      case "bar": put(2, "#dfe9f4", rect(x + ww / 2 - 1.7, fy, 3.4, fh, 1.6)); put(3, "#2f9bff", rect(x + ww / 2 - 1.7, fy, 3.4, fh / 2, 1.6)); break;
      case "led": for (let i = 0; i < it.n; i++) put(3, LED, rect(x + ww / 2 - 1.3, fy + (i + 0.5) * (fh / it.n) - 0.7, 2.6, 1.4, 0.6)); break;
      case "pwr": { const cx = x + ww / 2, cy = fy + fh / 2, dell = c.bay === "dell" || c.bay === "tab", q = fh * 0.24; put(2, "#0d0e10", dell ? disc(cx, cy, fh * 0.46) : rect(cx - fh * 0.46, fy + fh * 0.04, fh * 0.92, fh * 0.92, 1.8), "#5a5f65");
        put(3, "none", `M${r1(cx - q * 0.7)} ${r1(cy - q * 0.7)}a${r1(q)} ${r1(q)} 0 1 0 ${r1(q * 1.4)} 0` + line(cx, cy - q * 1.25, 0, q), dell ? LED : "#4aa8ff", 0.9); break; }
      case "rj": each((px, i) => { const X = px + 0.4; socket("rj", X, fy, one - 0.8, fh); put(2, it.color ?? METAL, rect(X, fy, one - 0.8, fh, 0.6), it.color ? tone(it.color, 0.6) : METAL_EDGE); const w = one - 4.8, sh = Math.min(2.8, w * 0.27), pitch = Math.min(1.2, (w - 1.6) / 7);      // 開口、上方兩肩與八個接點都跟著孔寬，窄的孔接點才不會跑出去
        put(3, HOLE, `M${r1(X + 2)} ${r1(fy + fh - 1.6)}v${r1(3.4 - fh + 1.6)}h${r1(sh)}v-1.6h${r1(w - 2 * sh)}v1.6h${r1(sh)}v${r1(fh - 5)}z`);
        put(4, "none", Array.from({ length: 8 }, (_, k) => line(X + 2 + w / 2 + (k - 3.5) * pitch, fy + fh - 1.9, 0, -2.2)).join(""), "#c79a3a", Math.min(0.5, pitch * 0.45)); if (it.color) return; put(4, LED, rect(X + 0.9, fy + 0.8, 2.6, 1.4)); put(4, i % 2 ? LED : "#e6a21c", rect(X + one - 4.3, fy + 0.8, 2.6, 1.4)); }); break;
      case "rjv": { const tall = hh / it.n; for (let i = 0; i < it.n; i++) { const Y = y + i * tall + 0.4, k = tall - 0.8; socket("rj", x, Y, ww, k); put(2, it.color ?? METAL, rect(x, Y, ww, k, 0.6), it.color ? tone(it.color, 0.6) : METAL_EDGE);
        put(3, HOLE, `M${r1(x + ww - 1.6)} ${r1(Y + 2)}h${r1(5 - ww)}v2.8h-1.6v${r1(k - 9.6)}h1.6v2.8h${r1(ww - 5)}z`); put(4, "none", Array.from({ length: 7 }, (_, j) => line(x + ww - 1.9, Y + 3.4 + (j * (k - 6.8)) / 6, -2.2, 0)).join(""), "#c79a3a", 0.5); } break; }
      case "sfp": case "qsfp": case "stack": each((px) => { socket(it.kind as "sfp", px + 0.4, fy, one - 0.8, fh); put(2, METAL, rect(px + 0.4, fy, one - 0.8, fh, 0.5), METAL_EDGE); put(3, HOLE, rect(px + 1.5, fy + 1.2, one - 3, fh - 3)); put(4, "#666c73", rect(px + 3.4, fy + fh - 3.4, one - 6.8, 1.4)); }); break;
      case "lc": each((px) => { const X = px + 0.4, k = one - 0.8, body = it.color ?? "#2459b8"; socket("sfp", X, fy, k, fh); put(2, body, rect(X, fy, k, fh, 0.8), tone(body, 0.6)); for (const q of [0.12, 0.54]) put(3, HOLE, rect(X + k * q, fy + fh * 0.28, k * 0.34, fh * 0.44, 0.5)); }); break;
      case "xcode": case "acode": each((px) => {                                             // 圓形工業接頭：六角螺帽、金屬圈、黑芯與針腳
        const cx = px + one / 2, cy = fy + fh / 2, r = Math.min(one, fh) / 2, net = it.kind === "xcode", pins = net ? 8 : 4, at = net ? 0.4 : 0.3;
        socket(net ? "bnc" : "dc", cx - r, cy - r, 2 * r, 2 * r);
        put(2, METAL, `${[0, 1, 2, 3, 4, 5].map((i) => `${i ? "L" : "M"}${r1(cx + Math.cos(((i + 0.5) * Math.PI) / 3) * r)} ${r1(cy + Math.sin(((i + 0.5) * Math.PI) / 3) * r)}`).join("")}z`, METAL_EDGE);
        put(3, "#dfe1e3", disc(cx, cy, r * 0.84), METAL_EDGE); put(4, HOLE, disc(cx, cy, r * 0.68));
        put(5, net ? "#4b4e52" : "#c9a24a", Array.from({ length: pins }, (_, i) => { const t = ((i + 0.5) * 2 * Math.PI) / pins; return disc(cx + Math.cos(t) * r * at, cy + Math.sin(t) * r * at, r * (net ? 0.08 : 0.1)); }).join(""));
        if (net) put(5, "none", line(cx - r * 0.5, cy, r, 0) + line(cx, cy - r * 0.5, 0, r), "#a9acaf", r1(Math.max(0.4, r * 0.08)));
      }); break;
      case "bnc": each((px) => { const cx = px + one / 2, cy = fy + fh / 2, r = Math.min(one, fh) / 2 - 0.5; socket("bnc", cx - r, cy - r, 2 * r, 2 * r); put(2, it.color ?? METAL, disc(cx, cy, r), it.color ? tone(it.color, 0.6) : METAL_EDGE); put(3, "#e4e2da", disc(cx, cy, r * 0.62), METAL_EDGE); put(4, HOLE, disc(cx, cy, r * 0.22)); }); break;
      case "idc": each((px) => { socket("idc", px + 0.4, fy, one - 0.8, fh); put(2, "#d9dcdf", rect(px + 0.4, fy, one - 0.8, fh, 0.6), METAL_EDGE); put(3, HOLE, [0, 1, 2, 3].map((k) => rect(px + 1.8 + k * ((one - 3.6) / 4) + 0.5, fy + 2, 1.2, fh - 4)).join("")); }); break;
      case "usb": each((px) => { socket("usb", px + 0.4, fy, one - 0.8, fh); put(2, METAL, rect(px + 0.4, fy, one - 0.8, fh, 0.5), METAL_EDGE); put(3, HOLE, rect(px + 1.4, fy + 1, one - 2.8, fh - 2)); put(4, it.color ?? "#2f7bd6", rect(px + 2, fy + 1.5, one - 4, 2)); }); break;
      case "usbc": each((px) => { const X = px + 0.2, k = one - 0.4; socket("usb", X, fy, k, fh); put(2, METAL, rect(X, fy, k, fh, 1.8), METAL_EDGE); put(3, HOLE, rect(X + 1.2, fy + 0.9, k - 2.4, fh - 1.8, 0.9)); }); break;
      case "usbv": socket("usb", x + (ww - 6.4) / 2, fy, 6.4, fh); put(2, METAL, rect(x + (ww - 6.4) / 2, fy, 6.4, fh, 0.5), METAL_EDGE); put(3, HOLE, rect(x + (ww - 6.4) / 2 + 1, fy + 1, 4.4, fh - 2)); put(4, it.color ?? "#2f7bd6", rect(x + (ww - 6.4) / 2 + 1.5, fy + 1.7, 2, fh - 3.4)); break;
      case "vgav": put(2, METAL, rect(x, fy, ww, fh, 1.8), METAL_EDGE); put(3, "#2360b8", rect(x + 1.6, fy + 3.4, ww - 3.2, fh - 6.8, 1.2), "#22262b"); break;
      case "vga": case "com": if (it.n > 1) { each((px) => paint({ ...it, n: 1 }, px + 0.5, y, one - 1, hh)); break; } { const side = Math.min(4.6, ww * 0.18), step = Math.min(2.4, (ww - 2 * side - 4.2) / 4.4), pin = Math.min(0.5, step * 0.21);      // 畫得窄的時候針孔跟著縮，不會跑出接頭
        if (it.kind === "com") socket("com", x, fy, ww, fh); put(2, METAL, rect(x, fy, ww, fh, 1.8), METAL_EDGE); put(3, it.color ?? (it.kind === "vga" ? "#2360b8" : "#158a83"), `M${r1(x + side)} ${r1(fy + 1.4)}h${r1(ww - 2 * side)}l-1.6 ${r1(fh - 2.8)}h${r1(2 * side + 3.2 - ww)}z`, "#22262b");
        put(3, "#7a8087", disc(x + side * 0.48, fy + fh / 2, Math.min(1.1, side * 0.24)) + disc(x + ww - side * 0.48, fy + fh / 2, Math.min(1.1, side * 0.24))); put(4, "#0c0e10", [0, 1, 2, 3, 4].map((k) => disc(x + ww / 2 + (k - 2) * step, fy + fh * 0.38, pin) + disc(x + ww / 2 + (k - 2) * step, fy + fh * 0.62, pin)).join("")); break; }
      case "iec": each((px) => { socket("iec", px + 0.5, fy, one - 1, fh); iec(px + 0.5, fy, one - 1, fh); }); break;
      case "iecl": case "iece": case "iecc": case "nema": case "nemat": case "schuko": case "schukod": case "twist": each((px) => { socket("iec", px + 0.5, fy, one - 1, fh); outlet(it.kind, px + 0.5, fy, one - 1, fh, it.color); }); break;
      case "rps": socket("rps", x, fy, ww, fh); put(2, "#17191c", rect(x, fy, ww, fh, 1.4), "#50555b"); put(3, "#050607", Array.from({ length: 10 }, (_, k) => rect(x + 4 + k * ((ww - 8) / 10), fy + 4, 2.6, 3.4) + rect(x + 4 + k * ((ww - 8) / 10), fy + fh - 7.4, 2.6, 3.4)).join("")); break;
      case "lcd": put(2, "#0b0c0e", rect(x, fy, ww, fh, 1.6), "#4a4f55"); put(3, "#1f5fa8", rect(x + 4, fy + 3, ww - 8, fh * 0.46, 0.8)); put(3, "#5a6067", [0, 1, 2, 3].map((k) => rect(x + 5 + k * ((ww - 10) / 4), fy + fh * 0.72, (ww - 10) / 4 - 2, 3, 1)).join("")); break;
      case "disp": put(2, "#10131c", rect(x + (ww - fh) / 2, fy, fh, fh, 2), "#4a4f55"); put(3, "none", disc(x + ww / 2, fy + fh / 2, fh * 0.24), "#4d8df0", 1.4); break;
      case "dct": each((px) => { socket("dc", px + 0.4, fy, one - 0.8, fh); terminal(px + 0.4, fy, one - 0.8, fh, it.color); }); break;
      case "dcv": socket("dc", x, fy, ww, fh); put(2, "#17191c", rect(x, fy, ww, fh, 0.8), "#6d7278"); put(3, "#3a3f45", rect(x + 1, fy + 0.8, ww - 2, fh * 0.2, 0.4)); put(3, "#050607", rect(x + 1, fy + fh * 0.32, ww - 2, fh * 0.28, 0.6) + rect(x + 1, fy + fh * 0.65, ww - 2, fh * 0.28, 0.6)); put(4, "#c9cdd1", rect(x + ww / 2 - 0.9, fy + fh * 0.42, 1.8, 1.6) + rect(x + ww / 2 - 0.9, fy + fh * 0.75, 1.8, 1.6)); break;
      case "dc": case "din": { const r = it.kind === "din" ? Math.min(ww, fh) / 2 : it.n > 3 ? it.n / 2 : 5.4; socket("dc", x + ww / 2 - r, fy + fh / 2 - r, 2 * r, 2 * r); put(3, "#060708", disc(x + ww / 2, fy + fh / 2, r), "#858b92", Math.min(1.4, r * 0.26)); put(4, "#c9cdd1", it.kind === "din" ? [-1, 1].flatMap((a) => [-1, 1].map((b) => disc(x + ww / 2 + a * r * 0.32, fy + fh / 2 + b * r * 0.32, r * 0.13))).join("") : disc(x + ww / 2, fy + fh / 2, r1(r * 0.26))); break; }
      case "psu": case "psud": each((px) => { const ih = Math.min(21, hh * 0.6), X = px + 1, pw = one - 2; face(1, X, y, pw, hh, "#d2d5d8", METAL_EDGE); put(3, c.latch, rect(X + 1.6, y + hh * 0.28, 5.4, hh * 0.44, 0.8)); socket("psu", X + 8.6, y + (hh - ih) / 2, 26, ih); (it.kind === "psu" ? iec : terminal)(X + 8.6, y + (hh - ih) / 2, 26, ih); fan(X + 37, y, pw - 38, hh, "#9ba1a7"); }); break;
    }
  };

  let name = null as Plate["name"];
  /** 蓋板鏤空的地方看得到後面的硬碟：機身挖洞，後面墊這一台真正的正面，再壓暗 */
  const through = (): Shape[] => {
    const own = layers.flatMap((l) => (l ? [...l.values()] : []));
    if (!behind || !seen.length) return own;
    const body = layers[0]?.values().next().value;
    const path = (pts: [number, number][]) => pts.map(([a, b], i) => `${i ? "L" : "M"}${r1(a)} ${r1(b)}`).join("") + "z";
    if (body) body.d += seen.map((p) => path([...p].reverse())).join("");
    return [...behind, { d: seen.map(path).join(""), fill: "#00000073" }, ...own];
  };
  const panel = eared && !!c.panelEars && !c.cover;                             // 伺服器：電源鍵、燈號做在兩側的耳朵上，左右兩欄就是耳朵
  const ear = eared && !panel && !c.cover ? (PANEL_W - CHASSIS_W) / 2 : 0;
  let area: Region | null = null;
  if (shape) area = shape.paint({ put, rect, disc, line, hex, mono }, w, h, side === "rear");
  else if (!open) put(0, sheet ? back : side === "rear" ? c.rear ?? c.body : c.body, curve === 0.5 ? oval(w / 2, h / 2, w / 2 - 0.4, h / 2 - 0.4) : rect(ear + 0.3, 0.3, w - 2 * ear - 0.6, h - 0.6, curve ? Math.min(w, h) * curve : u ? (ear ? 0 : 2) : 6), curve ? "#8b9197" : "#000", 0.6);
  if (ear) for (const right of [false, true]) {                     // 耳朵從機箱兩側往外伸，長孔對著機櫃的孔位
    const at = (PANEL_W - HOLE_SPACING) / 2, cx = right ? w - at : at;
    face(0, right ? w - ear - 0.3 : 0.3, 0.3, ear, h - 0.6, c.ear, "#000", 2);
    put(2, c.hole ?? "#e9ebed", (c.earholes ? ({ 0: [], 1: [h / 2], 2: h > 60 ? [9, h - 9] : [h / 2 - 14, h / 2 + 14] } as Record<string, number[]>)[c.earholes] ?? [h / 2 - 15.9, h / 2, h / 2 + 15.9] : h > 60 ? [9, h - 9] : [h / 2]).map((ey) => rect(cx - 5, ey - 3, 10, 6, 3)).join(""));
  }
  if (shape && !area) return { sockets, bays, slots: fill(), cardSockets, w, h, shapes: layers.flatMap((l) => (l ? [...l.values()] : [])), name };
  if (/^\s*at\s/.test(spec)) {
    const rack = !!u && side === "front", full = rack ? PANEL_W : w, off = rack && !eared ? (PANEL_W - CHASSIS_W) / 2 : 0;
    if (panel) for (const right of [false, true]) face(0, right ? w - 22.3 : 0.3, 0.3, 22, h - 0.6, c.ear, "#000", 2);
    for (const tok of spec.trim().split(/\s+/).slice(1)) {
      const m = /^([^@:]+)@(-?[\d.]+),(-?[\d.]+)(?:,([\d.]+))?(?:,([\d.]+))?(?::(.+))?$/.exec(tok);
      if (!m) throw new Error(`faceplate: ${tok}`);
      const it = parse(m[6] ? `${m[1]}:${m[6]}` : m[1]), pct = (v: string | undefined, of: number) => (v === undefined ? undefined : (Number(v) / 100) * of);
      const ww = pct(m[4], full) ?? (it.w > 0 ? it.w : it.kind === "name" ? full * 0.3 : full * 0.1), hh = pct(m[5], h) ?? (it.h > 0 ? it.h : h * 0.3), x = pct(m[2], full)! - off;
      if (x + ww > 0.5 && x < w - 0.5) paint(m[5] && it.h > 0 && it.kind !== "led" ? { ...it, h: hh } : it, x, pct(m[3], h)!, ww, hh);
    }
    return { sockets, bays, slots: fill(), cardSockets, w, h, shapes: through(), name };
  }
  const all = spec.split("|"), cols = (u && side === "front" && !ears && c.panelEars && all.length > 2 ? all.slice(1, -1) : all).map((t) => t.split("/").map((row) => row.trim().split(/\s+/).filter(Boolean).map(parse)));
  const wide = cols.map((rows) => (rows[0][0]?.kind === "w" ? rows[0].shift()!.n : 0));      // 固定欄寬
  // 矮的桌上型設備：上下留白讓給插孔，不把插孔壓扁
  const tall = Math.max(...cols.map((rows) => rows.reduce((a, row) => a + Math.max(rowH(row), holeH(row), 2), 2 * (rows.length - 1))));
  const pad = Math.max(2.5, Math.min(8, (h - tall) / 2)), rim = Math.min(4, pad - 1);
  const x0 = area ? area[0] : ear ? ear + 2.5 : u ? 3 : 7, y0 = area ? area[1] : u ? 2 : pad, iw = area ? area[2] : w - 2 * x0, ih = area ? area[3] : h - 2 * y0;
  if (box && !shape && !curve && !open && !c.foam) { put(1, c.hole || c.own ? c.body : side === "front" ? "#1b1d1f" : "#202225", rect(3, rim, w - 6, h - 2 * rim, 4), c.hole ? "#9aa0a6" : c.own ? tone(c.body, 0.6) : "#000"); }
  if (c.foam && !sheet) foam(ear ? ear + 1 : u ? 1 : 4, u ? 1 : 2, w - 2 * (ear ? ear + 1 : u ? 1 : 4), h - (u ? 2 : 4), c.body);
  for (const [fill, at] of [[c.top, 1], [c.bottom, h - 4.6]] as [string | undefined, number][]) if (fill && side === "front") put(2, fill, rect(ear + 0.8, at, w - 2 * ear - 1.6, 3.2, 0.6));
  share(cols.map((rows, i) => (panel && (!i || i === cols.length - 1) ? 22 : wide[i] || colW(rows))), iw, 3).forEach(([cx, cw], ci) => {
    if (panel && (!ci || ci === cols.length - 1)) face(0, ci ? w - 26.3 : 0.3, 0.3, 26, h - 0.6, c.ear, "#000", 2);
    const rows = cols[ci];
    // 會撐滿的一列分到的高度不夠放插孔時，改成插孔的高度
    const hs = rows.map(rowH), first = share(hs, ih, 2);
    share(hs.map((v, i) => (v < 0 && first[i][1] < holeH(rows[i]) ? holeH(rows[i]) : v)), ih, 2).forEach(([ry, rh], ri) => {
      const base = rows[ri].find((i) => i.kind === "panel");
      if (base) { const [by, bh] = side === "rear" && rows.length === 1 ? [y0, ih] : [y0 + ry, rh];                                  // 背面整格只有一列：底板鋪滿
        rows[ri] = rows[ri].filter((i) => i !== base); put(2, base.color ?? c.body, rect(x0 + cx + 1, by - 1, cw - 2, bh + 2, 4), tone(base.color ?? c.body, 0.55), 0.8); put(3, "#ffffff30", rect(x0 + cx + 4, by - 0.6, cw - 8, 0.8)); }
      share(rows[ri].map((i) => i.w), cw, 3).forEach(([px, pw], k) => paint(rows[ri][k], x0 + cx + px, y0 + ry, pw, rh));
    });
  });
  return { sockets, bays, slots: fill(), cardSockets, w, h, shapes: through(), name };
}

/** 外觀欄裡腳墊的部分（蓋上前蓋板時，腳墊還是機身的） */
export const feetOf = (look: string): string => look.split(",").filter((x) => /^(?:feet|foot)=/.test(x)).map((x) => `,${x}`).join("");
/** 畫一面。桌上型設備有腳墊（`feet=`）的，畫在機身下面並算進高度：疊放、放進層架時才不會少算 */
export function drawPlate(...a: Parameters<typeof drawBody>): Plate {
  const p = drawBody(...a), [size, look, , side, style] = a, m = /(?:^|,)feet=([\d.]+)@([\d.]+(?:-[\d.]+)*)@([\d.]+)/.exec(look);
  if (!m || /U$/.test(size)) return p;
  const tall = Number(m[1]), wide = Number(m[3]), fill = /(?:^|,)foot=(#[0-9a-f]{3,6})/i.exec(look)?.[1] ?? "#17181a", line = style === "line";
  // 機身底下多畫 1.5 mm：外殼的底邊有圓角，中間才不會露出縫
  const d = m[2].split("-").map((v) => { const x = ((side === "rear" ? 100 - Number(v) : Number(v)) / 100) * p.w - wide / 2; return `M${r1(x)} ${r1(p.h - 1.5)}h${r1(wide)}l${r1(-Math.min(2, wide / 6))} ${r1(tall + 1.5)}h${r1(2 * Math.min(2, wide / 6) - wide)}z`; }).join("");
  return { ...p, h: r1(p.h + tall), shapes: [line ? { d, fill: "none", stroke: "currentColor", sw: 1 } : { d, fill, stroke: tone(fill.length === 4 ? `#${[...fill.slice(1)].map((x) => x + x).join("")}` : fill, 0.6), sw: 0.4 }, ...p.shapes] };
}
/** 單獨畫一塊主機板的背板（選板與改板的視窗）：整張圖的大小，與背板在裡面的左上角（mm） */
export const BOARD_VIEW = { w: 163, h: 49, x: (163 - BOARD_W) / 2, y: (49 - BOARD_H) / 2 };
export function drawBoard(panel: BoardPart[]): Plate {
  const { w, h, x, y } = BOARD_VIEW, at = [x / w, y / h, BOARD_W / w, BOARD_H / h].map((v) => (v * 100).toFixed(4)).join(",");
  return drawBody(`${w}x${h}`, "black,body=#3a3d40", `at mb@${at}:mb1`, "rear", "real", true, [{ bay_key: "mb1", ports: [], panel }]);
}
