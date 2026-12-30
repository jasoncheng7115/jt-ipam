/** 裝置的資產生命週期：狀態與保固、停止支援日期的判讀（規則與後端 services/device_lifecycle 相同）。 */
import type { DeviceLifecycle } from "@/api/basic";

export const LIFECYCLES: DeviceLifecycle[] = ["planned", "active", "stock", "retired"];
export const LIFECYCLE_TAG: Record<DeviceLifecycle, "info" | "success" | "default" | "warning"> = {
  planned: "info", active: "success", stock: "warning", retired: "default",
};
export const SOON_DAYS = 90;
/** 到期日（要定期更換的東西）30 天前才提醒 */
export const EXPIRY_SOON_DAYS = 30;

/** 從 `from`（沒給就是今天）往後 n 個月的日期；那個月沒有這一天就用月底 */
export function nextExpiry(months: number, from?: string | null, now = new Date()): string {
  const [y, m, d] = from ? from.split("-").map(Number) : [now.getFullYear(), now.getMonth() + 1, now.getDate()];
  const last = new Date(Date.UTC(y, m - 1 + months + 1, 0)).getUTCDate();
  return new Date(Date.UTC(y, m - 1 + months, Math.min(d, last))).toISOString().slice(0, 10);
}

/** 距離今天（使用者所在時區）幾天；過去是負數。日期是 YYYY-MM-DD。 */
export function daysUntil(day: string, now = new Date()): number {
  const [y, m, d] = day.split("-").map(Number);
  return Math.round((Date.UTC(y, m - 1, d) - Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())) / 86_400_000);
}

export interface DueInfo { days: number; level: "ok" | "soon" | "expired"; key: string }
/** 顯示用：剩幾天、過期多久。已除役的不強調。 */
export function dueInfo(day: string | null | undefined, lifecycle?: DeviceLifecycle, now = new Date(), soon = SOON_DAYS): DueInfo | null {
  if (!day) return null;
  const days = daysUntil(day, now);
  const level = lifecycle === "retired" ? "ok" : days < 0 ? "expired" : days <= soon ? "soon" : "ok";
  return { days: Math.abs(days), level, key: days < 0 ? "devices.due_expired" : days === 0 ? "devices.due_today" : "devices.due_left" };
}
