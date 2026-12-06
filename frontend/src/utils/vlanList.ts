/**
 * VLAN 編號清單 → 精簡文字（連續的縮成範圍）：[1, 2, 3, 10, 20, 21] → "1-3, 10, 20-21"。
 * 交換器 trunk 常帶幾十到上百個 VLAN，逐個列會把表格撐爆。
 */
export function formatVlanList(ids: readonly number[] | null | undefined): string {
  const v = [...new Set((ids ?? []).filter((x) => Number.isInteger(x)))].sort((a, b) => a - b);
  const out: string[] = [];
  for (let i = 0; i < v.length; i++) {
    let j = i;
    while (j + 1 < v.length && v[j + 1] === v[j] + 1) j++;
    out.push(j > i ? `${v[i]}-${v[j]}` : String(v[i]));
    i = j;
  }
  return out.join(", ");
}

export interface PortVlan {
  vlan_mode?: string | null;
  pvid?: number | null;
  untagged_vlans?: number[] | null;
  tagged_vlans?: number[] | null;
}

/** 埠有沒有任何 VLAN 資料 */
export function hasPortVlan(p: PortVlan): boolean {
  return !!(p.vlan_mode || p.pvid || p.untagged_vlans?.length || p.tagged_vlans?.length);
}

/** 排序用的鍵：先模式（access < trunk < 只有 PVID < 沒有），再 PVID / 第一個 untagged */
export function portVlanSortKey(p: PortVlan): string {
  const rank = p.vlan_mode === "access" ? 0 : p.vlan_mode === "trunk" ? 1 : p.pvid ? 2 : 3;
  const first = p.pvid ?? p.untagged_vlans?.[0] ?? 0;
  return `${rank}-${String(first).padStart(4, "0")}`;
}
