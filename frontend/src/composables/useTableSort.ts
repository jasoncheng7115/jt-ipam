/**
 * 給 NDataTable columns 自動補 default sorter — 任何 column 沒寫 sorter 都會被加上。
 *
 * 規則：
 *   - selection / expand 欄不動
 *   - 沒 key 的欄不動
 *   - 已有 sorter 的欄不動 (包括 'default')
 *   - 有 `sortValue: (row) => 值` 的欄：比那個值（key 是 *_id、畫面顯示名稱或 IP 的欄位一定要寫，
 *     不然比到的是 UUID，GitHub issue #64；`__tests__/useTableSort.spec.ts` 守門）
 *   - 數字 → 數字比；其它 → String localeCompare
 *   - null / undefined 排到最後
 *
 * 用法：
 *   const cols = autoSort<MyRow>([
 *     { type: "selection" },
 *     { title: "name", key: "name" },          // 自動補 sorter
 *     { title: "age", key: "age", sorter: (a,b)=>a.age-b.age },  // 維持自訂
 *   ]);
 */
import type { DataTableColumns } from "naive-ui";
import { cmpNatural } from "@/utils/sort";

/** 表格欄位，可另外指定排序用的值（見上方 sortValue） */
export type SortableColumn<T> = DataTableColumns<T>[number] & { sortValue?: (row: T) => unknown };

export function autoSort<T = any>(cols: SortableColumn<T>[]): DataTableColumns<T> {
  return cols.map((col: any) => {
    if (!col || typeof col !== "object") return col;
    // sortValue 只給這裡用，不傳給 NDataTable
    const { sortValue, ...c } = col;
    if (c.type === "selection" || c.type === "expand") return c;
    if (c.sorter !== undefined && c.sorter !== null) return c;
    if (!c.key) return c;
    // 操作欄不排序：加 sorter 會多出排序箭頭，擠到標題（如「操作」）換行
    if (c.key === "actions" || (typeof c.className === "string" && c.className.includes("col-actions"))) {
      return c;
    }
    const key = c.key as string;
    const value: (r: any) => unknown = typeof sortValue === "function" ? sortValue : (r: any) => r?.[key];
    return {
      ...c,
      sorter: (a: any, b: any) => {
        const av = value(a);
        const bv = value(b);
        if (av == null && bv == null) return 0;
        if (av == null) return 1;   // null 排到後面
        if (bv == null) return -1;
        if (typeof av === "number" && typeof bv === "number") return av - bv;
        if (av instanceof Date && bv instanceof Date) return av.getTime() - bv.getTime();
        // 字串：自然序（IP / 含數字字串依數值排，而非逐字元）
        return cmpNatural(av, bv);
      },
    };
  });
}
