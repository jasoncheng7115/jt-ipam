/** Cloudflare 網域的 TLS 與公開 DNS 異動：畫面與匯出共用的判斷（純函式）。 */
import type { CfFeature, CfTunnel, CfZone, CfZoneFeature, DnsChange, DnsChangeState } from "@/api/cloudflare";
import { loginText, serviceLogin } from "@/utils/cloudflareAccess";

type Tr = (key: string, params?: Record<string, unknown>) => string;

export type ZoneWarning = "off" | "plaintext" | "uncovered" | "expiring";

export const SSL_TONE: Record<string, "success" | "warning" | "error" | "default"> = {
  off: "error", flexible: "error", full: "default", strict: "success", origin_pull: "success" };
const SSL_MODES = Object.keys(SSL_TONE);

export function zoneWarnings(z: CfZone): ZoneWarning[] {
  const out: ZoneWarning[] = [];
  if (z.names && z.ssl_mode === "off") out.push("off");               // 訪客那一段就沒有加密，經 Tunnel 的名稱也一樣
  if (z.origin_names && z.ssl_mode === "flexible") out.push("plaintext");
  if (z.uncovered.length) out.push("uncovered");
  if (z.expiring.length) out.push("expiring");
  return out;
}
/** 還接受 TLS 1.0／1.1（Cloudflare 的預設值） */
export const oldTls = (z: CfZone) => z.min_tls_version === "1.0" || z.min_tls_version === "1.1";
export const sslText = (z: CfZone, t: Tr) =>
  !z.ssl_mode ? t("cf_tunnel.unknown") : SSL_MODES.includes(z.ssl_mode) ? t(`cf_zone.ssl_${z.ssl_mode}`) : z.ssl_mode;
export const daysLeft = (iso: string, now = Date.now()) => Math.floor((new Date(iso).getTime() - now) / 86_400_000);

export function filterZones(list: CfZone[], search?: string): CfZone[] {
  const q = (search ?? "").trim().toLowerCase();
  if (!q) return list;
  return list.filter((z) => [z.zone, z.server, z.ssl_mode, ...z.uncovered, ...z.expiring,
                             ...z.certs.flatMap((c) => [...c.hosts, c.issuer])]
    .some((v) => (v ?? "").toLowerCase().includes(q)));
}

/** 讀不到的原因是少了哪一項權限：設定與憑證分開給，只缺一項時要講得出是哪一項 */
export function missingZoneParts(f: CfZoneFeature): ("settings" | "certs")[] {
  if (!f.denied_zones) return [];
  return (["settings", "certs"] as const).filter((k) => !f[k]);
}

/** 哪些選用的資料讀不到：代碼與參數交給畫面翻譯 */
export interface FeatureNotice { type: "info" | "warning"; key: string; params: Record<string, unknown>; code?: string }
export function featureNotice(name: string, f: CfFeature | null, sep: string): FeatureNotice | null {
  if (!f) return { type: "info", key: "not_synced", params: { name } };
  if (!f.ok) {
    return f.code === "cloudflare_denied" || !f.code
      ? { type: "warning", key: "denied", params: { name } } : { type: "warning", key: "reason", params: { name }, code: f.code };
  }
  if (f.denied_accounts?.length) return { type: "warning", key: "denied_accounts", params: { name, accounts: f.denied_accounts.join(sep) } };
  return f.problems?.length ? { type: "warning", key: "partial", params: { name } } : null;
}

// ── 公開 DNS 異動 ──

/** 異動前後的值；列不下的講還有幾個。整個網域新增或移除時是紀錄數 */
export function stateText(s: DnsChangeState | null, t: Tr): string {
  if (!s) return "";
  if (s.records != null) return t("cf_changes.records", { n: s.records });
  return [...(s.values ?? []), ...(s.more ? [t("cf_changes.more", { n: s.more })] : [])].join(t("cf_tunnel.list_sep"));
}
/** 有沒有經過代理：只有前後不一樣時才值得說 */
export function proxyChanged(c: DnsChange): "on" | "off" | null {
  if (!c.before || !c.after || c.before.proxied === c.after.proxied || c.after.proxied == null) return null;
  return c.after.proxied ? "on" : "off";
}
export const changeName = (c: DnsChange, t: Tr) => (c.type === "ZONE" ? t("cf_changes.whole_zone", { zone: c.zone }) : c.name);

// ── 匯出 ──

export interface Grid { cols: string[]; rows: string[][] }

export function zoneGrid(list: CfZone[], t: Tr, fmt: (v: string) => string): Grid {
  const yes = (v: boolean | null) => (v == null ? t("cf_tunnel.unknown") : v ? t("common.yes") : t("common.no"));
  return {
    cols: ["zone", "ssl", "min_tls", "https", "expires", "warnings", "names", "server"].map((k) => t(`cf_zone.col_${k}`))
      .concat([t("cf_zone.uncovered"), t("cf_zone.expiring")]),
    rows: list.map((z) => [z.zone, sslText(z, t), z.min_tls_version ?? t("cf_tunnel.unknown"), yes(z.always_use_https),
                           z.expires_at ? fmt(z.expires_at) : "", zoneWarnings(z).map((w) => t(`cf_zone.warn_${w}`)).join(t("cf_tunnel.list_sep")),
                           String(z.names), z.server, z.uncovered.join(t("cf_tunnel.list_sep")), z.expiring.join(t("cf_tunnel.list_sep"))]),
  };
}

/** 一條服務一列；沒有服務的 tunnel 也留一列，不然匯出看不到它 */
export function tunnelGrid(list: CfTunnel[], t: Tr): Grid {
  const status = (s: string) => (["healthy", "degraded", "down", "inactive", "unknown"].includes(s) ? t(`cf_tunnel.status_${s}`) : s);
  const head = (x: CfTunnel) => [x.name, status(x.status)];
  const tail = (x: CfTunnel) => [[x.host?.ip, x.host?.hostname].filter(Boolean).join(" "), x.server];
  return {
    cols: ["tunnel", "status", "name", "service", "target", "access", "host", "server"].map((k) => t(`cf_tunnel.col_${k}`)),
    rows: list.flatMap((x) => (x.services.length ? x.services.map((s) => [
      ...head(x), (s.names.length ? s.names : [s.hostname ?? "*"]).map((n) => n + (s.path ?? "")).join(t("cf_tunnel.list_sep")), s.service,
      [s.target?.ip, s.target?.hostname].filter(Boolean).join(" "), s.serves ? loginText(serviceLogin(s), t) : "", ...tail(x)])
      : [[...head(x), x.config_ok ? "" : t("cf_tunnel.unknown"), "", "", "", ...tail(x)]])),
  };
}

export function changeGrid(list: DnsChange[], t: Tr, fmt: (v: string) => string): Grid {
  return {
    cols: ["at", "change", "name", "type", "before", "after", "proxy", "server"].map((k) => t(`cf_changes.col_${k}`)),
    rows: list.map((c) => {
      const p = proxyChanged(c);
      return [fmt(c.at), t(`cf_changes.${c.change}`), changeName(c, t), c.type === "ZONE" ? "" : c.type,
              stateText(c.before, t), stateText(c.after, t), p ? t(`cf_changes.proxy_${p}`) : "", c.server];
    }),
  };
}
