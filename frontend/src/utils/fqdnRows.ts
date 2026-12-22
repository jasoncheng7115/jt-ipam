/**
 * 「對外開放服務」的 FQDN 檢視：把開口照名稱歸戶。
 *
 * 名稱有兩個來源：內部 DNS（指向主機內部位址的名稱，`fqdns`）與公開 DNS（Cloudflare，`public_names`：
 * 網際網路上真的查得到、經過 NAT 或 Tunnel 到得了這個開口的名稱）。同一個名稱兩邊都有就合成一列。
 * 公開 DNS 上有、卻沒有對到任何開口的名稱也要列（代管在外面的服務、Tunnel、設錯的紀錄）；
 * 有套用列篩選時不列 —— 它們不屬於任何一台防火牆。
 */
import type { ExternalDnsName } from "@/api/attackSurface";
import type { CfLogin } from "@/api/cloudflare";

export interface PublicNameRef { name: string; proxied: boolean; address: string | null; ambiguous: boolean; via?: string; login?: CfLogin | null }

/** 開口（IP 檢視的一列）裡 FQDN 檢視用得到的欄位 */
export interface OpeningLike {
  ip: string | null; ip_id?: string; registered: boolean | null; protocol: string | null; portText: string;
  owner: string | null; status: string | null; online: boolean | null;
  firewall: string | null; name: string; fqdns: string[]; publicNames: PublicNameRef[];
}

export interface FqdnTarget { ip: string; ip_id?: string; registered: boolean | null; ambiguous: boolean }

/** 名稱怎麼對外：經過 Cloudflare 代理／Tunnel、直接連到我方、CNAME 到外面、或只在內部 DNS */
export type PublishMode = "tunnel" | "proxied" | "direct" | "external" | "internal";

export interface FqdnBase {
  fqdn: string; targets: FqdnTarget[]; targetText: string;
  ports: string; portCount: number; owner: string | null; status: string | null; online: boolean | null;
  firewalls: string; names: string; key: string; publish: PublishMode; origin: string;
}

export const normName = (n: string) => n.toLowerCase().replace(/\.$/, "");

export function publishMode(ext: ExternalDnsName | undefined): PublishMode {
  const p = ext?.public;
  if (!p) return "internal";
  if (p.tunnel) return "tunnel";
  if (p.proxied) return "proxied";
  return p.external ? "external" : "direct";
}

/** 紀錄裡寫的目的地：來源站位址、Tunnel 或外部主機名稱（經過代理的名稱從外面看不到這個） */
export function originText(ext: ExternalDnsName | undefined): string {
  const p = ext?.public;
  if (!p) return "";
  if (p.tunnel) return p.tunnel_name || p.tunnel;
  return [...p.origin, ...(p.external ? [p.external] : [])].join("、");
}

const uniq = (list: (string | null | undefined)[]) => [...new Set(list.filter((x): x is string => !!x))];

export function buildFqdnRows(
  openings: OpeningLike[], names: Record<string, ExternalDnsName>, opts: { withUnmatched: boolean; search?: string },
): FqdnBase[] {
  const by = new Map<string, { row: OpeningLike; ambiguous: boolean }[]>();
  const add = (n: string, row: OpeningLike, ambiguous: boolean) => {
    const key = normName(n);
    const have = by.get(key) ?? [];
    const same = have.find((x) => x.row === row);
    if (same) same.ambiguous &&= ambiguous;
    else have.push({ row, ambiguous });
    by.set(key, have);
  };
  for (const r of openings) {
    for (const f of r.fqdns) add(f, r, false);
    for (const p of r.publicNames) add(p.name, r, p.ambiguous);
  }
  if (opts.withUnmatched) {
    const q = (opts.search ?? "").trim().toLowerCase();
    for (const [n, e] of Object.entries(names)) {
      if (!e.public || by.has(n)) continue;
      if (q && ![n, originText(e), ...e.addresses].some((v) => v.toLowerCase().includes(q))) continue;
      by.set(n, []);
    }
  }
  return [...by.entries()].map(([fqdn, hits]) => {
    const rs = hits.map((x) => x.row);
    const targets: FqdnTarget[] = [];
    for (const { row, ambiguous } of hits) {
      if (!row.ip) continue;
      const same = targets.find((x) => x.ip === row.ip);
      if (same) same.ambiguous &&= ambiguous;
      else targets.push({ ip: row.ip, ip_id: row.ip_id, registered: row.registered, ambiguous });
    }
    const ports = uniq(rs.map((r) => (r.protocol ? `${r.protocol.toLowerCase()}/` : "") + (r.portText || "—"))).sort();
    const ext = names[fqdn];
    return {
      fqdn, targets, targetText: targets.map((x) => x.ip).join("、"),
      ports: ports.join("、"), portCount: ports.length,
      owner: rs[0]?.owner ?? null, status: rs[0]?.status ?? null, online: rs[0]?.online ?? null,
      firewalls: uniq(rs.map((r) => r.firewall)).join("、"),
      names: uniq(rs.map((r) => r.name)).join("、"),
      key: fqdn, publish: publishMode(ext), origin: originText(ext),
    };
  }).sort((a, b) => a.fqdn.localeCompare(b.fqdn));
}
