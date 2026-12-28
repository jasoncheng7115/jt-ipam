/** 直立裝在機櫃側邊走線空間的裝置（長條 PDU）：不佔 U 位。左右從安裝的那一面看，畫面、匯出共用這一份。 */
import { usesLevels } from "./rackSlots";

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
export const sideText = (d: SideMount, t: T): string => t("devices.side_at", { side: t(`devices.side_${d.side_mount}`), n: d.side_col + 1, a: d.side_u, b: d.side_u + d.side_len - 1 });
