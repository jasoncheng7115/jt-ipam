/**
 * 清單的自訂欄位欄（GitHub issue #62）：「欄位」選單列出已定義的自訂欄位，勾了就顯示在表格裡，
 * 跟內建欄位一樣能拖拉排序、還原預設（預設不顯示）。子網路、IP、裝置清單共用。
 *
 * 用法：useColumnPrefs 的 allKeys 傳 () => [...內建, ...cf.keys.value]；選單項目加 cf.pickerItems；
 * 欄位定義加 cf.columns（放在操作欄前面）。key 一律 `cf_<名稱>`，不會跟內建欄位撞名。
 */
import { computed, h, ref } from "vue";
import type { DataTableColumn } from "naive-ui";
import { i18n } from "@/i18n";
import type { CustomField } from "@/api/phase3";
import { customFieldLabel, customFieldText, loadCustomFieldDefs } from "@/utils/customFieldDefs";
import { cmpNatural } from "@/utils/sort";

type Row = { custom_fields?: Record<string, unknown> | null };

export function useCustomFieldColumns(objectType: "subnet" | "ip" | "device",
                                      opts: { remoteSort?: boolean } = {}) {
  const defs = ref<CustomField[]>([]);
  void loadCustomFieldDefs(objectType).then((d) => { defs.value = d; }).catch(() => { /* 沒權限讀定義就不顯示 */ });
  const locale = () => String((i18n.global.locale as unknown as { value: string }).value ?? i18n.global.locale);
  const key = (d: CustomField) => `cf_${d.name}`;
  const text = (d: CustomField, r: Row) => customFieldText(d, r.custom_fields?.[d.name]);

  const keys = computed(() => defs.value.map(key));
  const pickerItems = computed(() => defs.value.map((d) => ({ key: key(d), label: customFieldLabel(d, locale()) })));
  const columns = computed(() => defs.value.map((d) => ({
    key: key(d),
    title: customFieldLabel(d, locale()),
    minWidth: 120,
    ellipsis: { tooltip: true },
    render: (r: Row) => text(d, r) || h("span", { style: "opacity:.45" }, "—"),
    // 後端分頁排序的表（IP 清單）不給點欄排序：前端只拿得到這一頁，排出來會誤導
    // 空值排最後（不管升冪降冪都一樣在後面比較好找）
    sorter: opts.remoteSort ? false : (a: Row, b: Row) => {
      const x = text(d, a), y = text(d, b);
      if (!x || !y) return (x ? 0 : 1) - (y ? 0 : 1);
      return cmpNatural(x, y);
    },
    exportValue: (r: Row) => text(d, r),
  }) as DataTableColumn<any> & { exportValue: (r: Row) => string }));
  /** 把自訂欄位插在「操作」欄前面（沒有操作欄就接在最後） */
  function withColumns<T>(cols: T[]): T[] {
    const extra = columns.value as unknown as T[];
    if (!extra.length) return cols;
    const i = cols.findIndex((c) => (c as { key?: unknown }).key === "actions");
    return i < 0 ? [...cols, ...extra] : [...cols.slice(0, i), ...extra, ...cols.slice(i)];
  }
  /** 同上，給「欄位」選單的項目用 */
  function withPickerItems<T extends { key: string }>(items: T[]): T[] {
    const extra = pickerItems.value as unknown as T[];
    const i = items.findIndex((x) => x.key === "actions");
    return i < 0 ? [...items, ...extra] : [...items.slice(0, i), ...extra, ...items.slice(i)];
  }
  return { defs, keys, pickerItems, columns, withColumns, withPickerItems };
}
