/** 硬碟配置代號 → 顯示文字：`4x3.5+2x2.5:NVMe` → 4 × 3.5 吋 + 2 × 2.5 吋 NVMe。不在這裡載入設備圖的描述檔（很大） */
type T = (key: string, args?: Record<string, unknown>) => string;
export const layoutLabel = (key: string, t: T): string => (key === "none" ? t("devices.layout_none") : key.split("+").map((part) => {
  const [, n, size, note] = /^(\d+)x([^:]+)(?::(.+))?$/.exec(part) ?? [];
  if (!n) return part;
  const text = /^[\d.]+$/.test(size) ? t("devices.layout_drives", { n, s: size }) : `${n} × ${size}`;
  return note ? `${text} ${note}` : text;
}).join(" + "));
/** 選單：第一項（空字串）照型號預設；只有一種配置就不用選 */
export const layoutOptions = (all: { key: string }[], t: T) => (all.length < 2 ? [] : [
  { value: "", label: t("devices.front_bezel_default", { s: layoutLabel(all[0].key, t) }) }, ...all.slice(1).map((x) => ({ value: x.key, label: layoutLabel(x.key, t) }))]);
