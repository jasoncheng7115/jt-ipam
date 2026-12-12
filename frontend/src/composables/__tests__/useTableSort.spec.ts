/**
 * autoSort 要依「畫面上顯示的值」排序（GitHub issue #64）。
 *
 * NAT 的來源 IP／目的 IP／裝置欄，key 是 src_ip_id／dst_ip_id／device_id，畫面顯示的卻是
 * src_ip／dst_ip／device_name；autoSort 拿 row[key] 比，比到的是 UUID，點標題後順序像亂的。
 * 欄位可以用 `sortValue` 指定要比的值；key 是 *_id、畫面顯示別的東西的欄位一定要寫（下面的守門）。
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";
import { autoSort } from "../useTableSort";

type Row = Record<string, unknown>;

function sortRows(col: any, rows: Row[]): Row[] {
  return [...rows].sort((a, b) => col.sorter(a, b));
}

describe("autoSort sortValue", () => {
  const rows: Row[] = [
    { src_ip_id: "f3c1", src_ip: "10.0.0.20" },
    { src_ip_id: "0a9e", src_ip: "10.0.0.3" },
    { src_ip_id: null, src_ip: null, src_alias: "lan_net" },
    { src_ip_id: "7b22", src_ip: "10.0.0.100" },
  ];

  it("compares the displayed value, IP-aware, not the id", () => {
    const [col] = autoSort<Row>([
      { title: "src", key: "src_ip_id", sortValue: (r: Row) => r.src_ip ?? r.src_alias } as any,
    ]) as any[];
    expect(sortRows(col, rows).map((r) => r.src_ip ?? r.src_alias))
      .toEqual(["10.0.0.3", "10.0.0.20", "10.0.0.100", "lan_net"]);
  });

  it("does not pass sortValue on to the table column", () => {
    const [col] = autoSort<Row>([{ title: "src", key: "src_ip_id", sortValue: (r: Row) => r.src_ip } as any]) as any[];
    expect("sortValue" in col).toBe(false);
  });

  it("empty displayed values go last", () => {
    const [col] = autoSort<Row>([{ title: "d", key: "device_id", sortValue: (r: Row) => r.device_name } as any]) as any[];
    const out = sortRows(col, [{ device_name: null }, { device_name: "sw-b" }, { device_name: "sw-a" }]);
    expect(out.map((r) => r.device_name)).toEqual(["sw-a", "sw-b", null]);
  });

  it("a column with its own sorter is left alone", () => {
    const own = () => 0;
    const [col] = autoSort<Row>([{ title: "x", key: "a_id", sorter: own } as any]) as any[];
    expect(col.sorter).toBe(own);
  });
});

// ── 守門：用 autoSort 的表格，key 是 *_id 而畫面顯示別的東西的欄位，要寫 sortValue 或 sorter ──
// 例外：畫面顯示的就是那個值本身（代理編號、OCS 編號、規則編號、RustDesk ID、K8s providerID、客戶頁的子網路 id）。
const SHOWS_ITSELF = new Set([
  "views/WazuhAdmin.vue:agent_id",
  "views/OcsAdmin.vue:ocs_id",
  "views/FortiGateFirewallView.vue:rule_id",
  "views/RustDeskAdmin.vue:rustdesk_id",
  "components/K8sClusterPanel.vue:provider_id",
  "views/CustomerDetail.vue:subnet_id",      // 畫面顯示的就是 subnet_id 前 8 碼
]);

function vueFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    if (statSync(p).isDirectory()) return n === "__tests__" ? [] : vueFiles(p);
    return p.endsWith(".vue") ? [p] : [];
  });
}

/** 從 `key: "x_id"` 往外找包住它的那個物件字面值（括號配對），回傳整段文字。 */
function enclosingObject(src: string, at: number): string | null {
  let depth = 0;
  let start = -1;
  for (let i = at; i >= 0; i--) {
    const ch = src[i];
    if (ch === "}") depth++;
    else if (ch === "{") {
      if (depth === 0) { start = i; break; }
      depth--;
    }
  }
  if (start < 0) return null;
  depth = 0;
  for (let i = start; i < src.length; i++) {
    if (src[i] === "{") depth++;
    else if (src[i] === "}") {
      depth--;
      if (depth === 0) return src.slice(start, i + 1);
    }
  }
  return null;
}

describe("autoSort tables: id-keyed columns sort by what they show", () => {
  it("every rendered *_id column declares sortValue or sorter", () => {
    const root = join(__dirname, "..", "..");
    const bad: string[] = [];
    for (const f of vueFiles(root)) {
      const src = readFileSync(f, "utf8");
      if (!src.includes("autoSort")) continue;
      const rel = relative(root, f);
      for (const m of src.matchAll(/\bkey:\s*["']([a-z0-9_]+_id)["']/g)) {
        const obj = enclosingObject(src, m.index!);
        // 只看表格欄位（有 title 與 render）；匯出欄位清單（key＋label）不算
        if (!obj || !/\btitle\s*:/.test(obj) || !/\brender\s*:/.test(obj)) continue;
        if (/\bsortValue\s*:|\bsorter\s*:/.test(obj)) continue;
        if (SHOWS_ITSELF.has(`${rel}:${m[1]}`)) continue;
        bad.push(`${rel}:${m[1]}`);
      }
    }
    expect(bad, "這些欄位排序會比到 id（UUID），請加 sortValue: (r) => 畫面顯示的值").toEqual([]);
  });
});
