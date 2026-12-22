/** Cloudflare Tunnel 清單的判斷（純函式）：要注意什麼、搜尋比對哪些欄位。 */
import type { CfTunnel } from "@/api/cloudflare";

export type TunnelWarning = "foreign" | "unserved" | "no_tls_verify";

/** 清單上要標出來的事；中斷由狀態欄表示，不重複列 */
export function tunnelWarnings(t: CfTunnel): TunnelWarning[] {
  const live = t.services.filter((s) => s.serves && s.scheme !== "hello_world" && s.published !== false);
  const out: TunnelWarning[] = [];
  if (t.connectors.some((c) => c.foreign)) out.push("foreign");
  if (t.names.some((n) => n.served === false)) out.push("unserved");
  if (live.some((s) => s.no_tls_verify)) out.push("no_tls_verify");
  return out;
}

export function filterTunnels(list: CfTunnel[], search?: string): CfTunnel[] {
  const q = (search ?? "").trim().toLowerCase();
  if (!q) return list;
  return list.filter((t) => [
    t.name, t.tunnel_id, t.server, t.account, t.host?.ip, t.host?.hostname,
    ...t.connectors.map((c) => c.origin_ip), ...t.names.map((n) => n.name), ...t.routes.map((r) => r.network),
    ...t.services.flatMap((s) => [s.hostname, s.service, s.target?.ip, s.target?.hostname]),
  ].some((v) => (v ?? "").toLowerCase().includes(q)));
}
