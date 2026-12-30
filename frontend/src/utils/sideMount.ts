/** 直立裝在機櫃側邊走線空間的裝置（長條 PDU）：不佔 U 位。左右從安裝的那一面看，畫面、匯出共用這一份。 */
import { RACK_SLOTS, slotNotation, usesLevels } from "./rackSlots";

export interface SideMount { side_mount: "left" | "right"; side_col: number; side_u: number; side_len: number; side_flip: boolean; rack_face: "front" | "rear" }
/** 側邊有走線空間的型態 */
export const hasSideChannel = (kind: string | null | undefined): boolean => !usesLevels(kind) && kind !== "lackrack";
/** 市售直立 PDU 多為 56 mm 寬；1U 44.45 mm。跟設備區同一個水平比例（482.6 mm＝250 px） */
export const SIDE_DEVICE_PX = (56 * 250) / 482.6;
export const U_MM = 44.45;

export interface SideBox<T> { d: T; x: number; w: number; y: number; h: number; ghost: boolean }
interface Row { u: number; y: number; h: number; board: number }
/** 每一台畫在哪裡。x 從左側走線空間的外緣算起，`inner` 是兩側走線空間之間的寬度；裝在另一面的左右對調（ghost）。 */
export function sideBoxes<T extends SideMount>(devices: T[], rows: Row[], side: number, inner: number, view: "front" | "rear"): SideBox<T>[] {
  if (side <= 0 || !devices.length || !rows.length) return [];
  const out: SideBox<T>[] = [];
  for (const d of devices) {
    const ghost = d.rack_face !== view, left = (d.side_mount === "left") !== ghost;
    const cols = 1 + Math.max(...devices.filter((o) => o.side_mount === d.side_mount && o.rack_face === d.rack_face).map((o) => o.side_col));
    const w = Math.min(SIDE_DEVICE_PX, side / cols), mine = rows.filter((r) => r.u >= d.side_u && r.u < d.side_u + d.side_len);
    if (!mine.length) continue;
    const y = Math.min(...mine.map((r) => r.y)), bottom = Math.max(...mine.map((r) => r.y + r.h - r.board));
    out.push({ d, ghost, w, y, h: bottom - y, x: left ? side - (d.side_col + 1) * w : side + inner + d.side_col * w });
  }
  return out;
}
type T = (key: string, args?: Record<string, unknown>) => string;
/** 不佔 U 位的裝置在哪裡：直立在側邊，或放在機櫃頂端 */
export const sideText = (d: SideMount | (Omit<TopMount, "u_size"> & { side_mount: "top" }), t: T): string => d.side_mount === "top" ? [t("devices.mount_top"), slotNotation(d)].filter(Boolean).join(" ") : t("devices.side_at", { side: t(`devices.side_${d.side_mount}`), n: d.side_col + 1, a: d.side_u, b: d.side_u + d.side_len - 1 });

/** 放在機櫃頂端的裝置（零食包、小主機）：不佔 U 位，左右用橫向格位，從 `rack_face` 那一面看 */
export interface TopMount { rack_face: string; rack_slot: number; rack_slot_span: number; u_size: number }
/** 每 mm 幾 px，跟機櫃圖一樣：水平 482.6 mm＝250 px，垂直 1U＝28 px */
const MM_X = 250 / 482.6, MM_Y = 28 / U_MM;
export interface TopBox<T> { d: T; x: number; w: number; h: number; /** 看到的是它的背面 */ back: boolean }
/** 畫在哪裡：x 從設備區左緣算起，底部貼著頂板。知道實際尺寸（mm）就照實際大小、置中在它的格位裡，不知道的畫滿格位、幾 U 高 */
export function topBoxes<T extends TopMount>(devices: T[], colW: number, view: "front" | "rear", sizeOf: (d: T) => { w: number; h: number } | null | undefined): TopBox<T>[] {
  return devices.map((d) => {
    const back = d.rack_face !== view, at = back ? RACK_SLOTS - d.rack_slot - d.rack_slot_span : d.rack_slot, left = (at / RACK_SLOTS) * colW, span = (d.rack_slot_span / RACK_SLOTS) * colW, mm = sizeOf(d);
    if (!mm) return { d, back, x: left + 1, w: Math.max(2, span - 2), h: d.u_size * 28 };
    const k = Math.min(1, span / (mm.w * MM_X)), w = mm.w * MM_X * k;
    return { d, back, x: left + (span - w) / 2, w, h: mm.h * MM_Y * k };
  });
}
