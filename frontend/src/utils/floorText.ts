/** 平面圖上的數字怎麼寫（圖上空間小，1000 W 以上用 kW）。 */
import type { RackStat } from "@/utils/floorStyle";
import { usagePct } from "@/utils/floorStyle";

const short = (n: number) => String(Math.round(n * 10) / 10);
export const watts = (w: number): string => (w >= 1000 ? `${short(w / 1000)} kW` : `${Math.round(w)} W`);
/** 級距：0–1 kW、250–500 W */
export const wattRange = (a: number, b: number): string =>
  b >= 1000 ? `${short(a / 1000)}–${short(b / 1000)} kW` : `${Math.round(a)}–${Math.round(b)} W`;
export const usageText = (s: RackStat): string => `${s.used} / ${s.rows}${s.unit === "u" ? " U" : ""}`;
export const usagePercent = (s: RackStat): string => `${Math.round(usagePct(s))}%`;
export const metres = (mm: number): string => String(Math.round(mm / 10) / 100);
/** 有裝置、但一台都沒填用電：不可以寫成 0 W */
export const noPower = (s: RackStat): boolean => !s.known_total_w && !!s.completeness && s.completeness.included > 0 && s.completeness.known === 0;
