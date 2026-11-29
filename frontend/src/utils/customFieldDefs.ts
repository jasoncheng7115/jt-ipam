/**
 * 自訂欄位的定義（子網路、IP、裝置共用）：表單的輸入框與清單的欄位都從這裡讀。
 * 同一頁可能開好幾次表單、好幾張表：每種物件只讀一次（讀失敗就刪掉，下次再試）。
 */
import { apiClient } from "@/api/client";
import type { CustomField } from "@/api/phase3";

const cache = new Map<string, Promise<CustomField[]>>();

export function loadCustomFieldDefs(kind: string): Promise<CustomField[]> {
  if (!cache.has(kind)) {
    const p = apiClient.get("/api/v1/custom-fields", { params: { object_type: kind, page_size: 500 } })
      .then((r) => (r.data.items as CustomField[]).slice().sort((a, b) => a.display_order - b.display_order
        || a.name.localeCompare(b.name)));
    p.catch(() => cache.delete(kind));
    cache.set(kind, p);
  }
  return cache.get(kind)!;
}

/** 定義改了（自訂欄位頁存檔）時清掉快取 */
export function forgetCustomFieldDefs(): void { cache.clear(); }

export function customFieldLabel(d: CustomField, locale: string): string {
  const zh = String(locale).startsWith("zh");
  return (zh ? d.label_zh_tw : d.label_en_us) || d.label_en_us || d.label_zh_tw || d.name;
}

/** 值轉成清單上顯示（也是匯出）的文字 */
export function customFieldText(d: CustomField, v: unknown): string {
  if (v == null || v === "") return "";
  if (d.field_type === "bool") return v ? "✓" : "✗";
  if (Array.isArray(v)) return v.map((x) => String(x)).join(", ");
  return String(v);
}
