/** 型號 → 設備圖。models.txt 有寫的照那一行畫；沒有的依規格（U 數、連接埠、電源）排一張簡單的。 */
import type { ModelComponents } from "@/api/deviceModels";
import raw from "./models.txt?raw";
import { autoSpec, portKind } from "./auto";
import { finder, parseCatalog } from "./catalog";
import { drawPlate, type Plate, type PlateStyle } from "./draw";

export interface PlateModel { manufacturer: string; model: string; u_height: number; device_type?: string | null; components: ModelComponents }
/** 站台與型號庫的型號名稱找設備圖描述 */
const ALL = parseCatalog(raw);
export const ENTRIES = ALL.filter((e) => e.size);
/** 只寫了正面磁碟槽的型號 */
export const FACES = ALL.filter((e) => !e.size);
const find = finder(ENTRIES), faceOf = finder(FACES);
const TWO_PSU = /psu2|psu \/ psu/;
const drawn = (m: { manufacturer: string; model: string; u_height?: number; components?: PlateModel["components"] }) => {
  const e = find(`${m.manufacturer} ${m.model}`);
  if (!e || !/^\d+U$/.test(e.size) || m.u_height === undefined) return e;
  if (Math.ceil(m.u_height) !== parseInt(e.size)) return null;                              // 高度對不上（0U 是機箱裡的模組、同系列也有別種機箱）就不套
  // 同系列有單電源與備援電源兩種（RS2418+ 與 RS2418RP+）：規格只有一個電源、也沒有另一個電源槽時只畫一個
  const c = m.components;
  return c?.power.length === 1 && !(c.bays ?? []).some((b) => /psu|power/i.test(b)) && TWO_PSU.test(e.rear) ? { ...e, rear: e.rear.replace(TWO_PSU, "psu") } : e;
};

export { autoSpec, portKind };
export const isDrawn = (m: { manufacturer: string; model: string }) => !!drawn(m) || !!faceOf(`${m.manufacturer} ${m.model}`);
/** 這個型號要畫的描述：寫好的、或依規格排的 */
export const specOf = (m: PlateModel) => drawn(m) ?? autoSpec(m, faceOf(`${m.manufacturer} ${m.model}`)?.front);
/** 同一種設備在一排機櫃裡會出現很多次，畫過就留著 */
const plates = new Map<string, Plate>();
export function plateOf(m: PlateModel, side: "front" | "rear", style: PlateStyle, ears = true): Plate {
  const s = specOf(m);
  const key = `${s.size};${s.look};${side};${style};${ears};${s[side]}`, had = plates.get(key);
  if (had) return had;
  if (plates.size > 300) plates.clear();
  const p = drawPlate(s.size, s.look, s[side], side, style, ears);
  plates.set(key, p);
  return p;
}
