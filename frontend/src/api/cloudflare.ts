/** Cloudflare：Tunnel 發布的內部服務、Access 登入、網域的 TLS 與公開 DNS 的異動（唯讀，由公開 DNS 的整合同步；2026-12-23）。 */
import { apiClient } from "@/api/client";

/** 從外面連要不要先登入（Cloudflare Access）。partial＝只有部分路徑；dns_only＝有應用程式，但名稱沒有經過代理，擋不到 */
export type LoginKind = "login" | "service" | "everyone" | "bypass" | "partial" | "none" | "dns_only";
export interface CfLogin { kind: LoginKind; app: string | null; paths: { path: string; kind: LoginKind; app: string }[] }

export interface CfHost {
  ip_id: string; ip: string; hostname: string | null; subnet_id: string; device_id: string | null;
}
export interface CfConnector {
  id: string; version: string | null; arch: string | null; origin_ip: string | null; colos: string[]; since: string | null;
  /** 從哪台防火牆出去；`foreign`＝不是從我方已知的公網位址連出去的 */
  firewall: string | null; foreign: boolean;
}
export interface CfService {
  hostname: string | null; path: string | null; service: string; scheme: string; host: string | null; port: number | null;
  /** false＝固定回應（http_status），不會送到內部 */
  serves: boolean; no_tls_verify: boolean;
  /** cloudflared 自己也檢查 Access 登入（保護來源站） */
  access_required: boolean;
  /** 不用登入就連得到；null＝不知道（token 讀不到 Access） */
  open_to_all: boolean | null; login: CfLogin | null;
  /** 公開 DNS 上有沒有名稱用到它；null＝不知道 */
  published: boolean | null; names: string[];
  resolved_by: "address" | "dns" | "hostname" | "tunnel_host" | "ambiguous" | null; target: CfHost | null;
  /** 對到了內部主機，但這個帳號沒有權限看那筆 IP */
  target_hidden: boolean;
}
export interface CfTunnel {
  id: string; tunnel_id: string; name: string; status: string; up: boolean | null;
  server_id: string; server: string; account: string | null;
  config_source: string | null; config_ok: boolean;
  active_at: string | null; inactive_at: string | null; last_seen_at: string | null;
  host: CfHost | null; host_hidden: boolean; host_by: "manual" | "connector" | "name" | null;
  connectors: CfConnector[]; services: CfService[];
  routes: { network: string; comment: string | null; virtual_network: string | null }[];
  names: { name: string; served: boolean | null }[];
}
export interface CfProblem { what: string; code: string; [param: string]: unknown }
/** 這個整合的 token 讀不讀得到 tunnel（權限是選用的） */
export interface CfFeature {
  ok: boolean; code?: string; checked_at?: string; tunnels?: number; apps?: number; partial?: boolean;
  denied_accounts?: string[]; problems?: CfProblem[];
}
/** 網域的 TLS：設定與憑證是兩項各自選用的權限 */
export interface CfZoneFeature extends CfFeature {
  settings?: boolean; certs?: boolean; zones?: number; read?: number; denied_zones?: number;
}
export interface CfServer { id: string; name: string; last_sync_at: string | null; tunnel: CfFeature | null; access: CfFeature | null }
export interface CfTunnelList { tunnels: CfTunnel[]; servers: CfServer[] }

export async function listTunnels(): Promise<CfTunnelList> {
  const { data } = await apiClient.get<CfTunnelList>("/api/v1/cloudflare/tunnels");
  return data;
}

export interface CfCert { type: string | null; status: string; hosts: string[]; issuer: string | null; expires_at: string | null }
/** 一個網域在 Cloudflare 邊緣的加密設定與憑證；null＝讀不到，不代表沒有設定 */
export interface CfZone {
  zone: string; server: string; ssl_mode: string | null; min_tls_version: string | null; always_use_https: boolean | null;
  settings_at: string | null; certs_at: string | null; certs: CfCert[];
  /** 經過代理的名稱數；其中有來源站的（不含 Tunnel） */
  names: number; origin_names: number;
  /** 名稱實際在用的憑證裡最早到期的；快到期的名稱；沒有憑證涵蓋的名稱 */
  expires_at: string | null; expiring: string[]; uncovered: string[];
}
export interface CfZoneServer { id: string; name: string; zone_tls: CfZoneFeature | null }
export interface CfZoneList { zones: CfZone[]; servers: CfZoneServer[] }
export async function listCfZones(): Promise<CfZoneList> {
  const { data } = await apiClient.get<CfZoneList>("/api/v1/cloudflare/zones");
  return data;
}

/** 異動前後的樣子：一個名稱同類型的所有值；`records`＝整個網域新增或移除時的紀錄數 */
export interface DnsChangeState { values?: string[]; proxied?: boolean; more?: number; records?: number }
export interface DnsChange {
  id: string; at: string; server: string; zone: string; name: string; type: string;
  change: "added" | "changed" | "removed"; before: DnsChangeState | null; after: DnsChangeState | null;
}
export interface DnsChangePage { total: number; keep_days: number; items: DnsChange[] }
export async function listDnsChanges(p: { q?: string; limit: number; offset: number; sort?: string; order?: "asc" | "desc" }): Promise<DnsChangePage> {
  const { data } = await apiClient.get<DnsChangePage>("/api/v1/cloudflare/dns-changes",
                                                      { params: { ...p, q: p.q?.trim() || undefined } });
  return data;
}

/** 指定 cloudflared 跑在哪台；null＝改回自動判斷。Cloudflare 上什麼都不會改。 */
export async function setTunnelHost(id: string, hostIpId: string | null): Promise<CfTunnel> {
  const { data } = await apiClient.patch<CfTunnel>(`/api/v1/cloudflare/tunnels/${id}`, { host_ip_id: hostIpId });
  return data;
}
