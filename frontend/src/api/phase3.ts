/**
 * Phase 3 features API：custom_fields / scan_agents / notifications /
 * nat / anomaly / scan / migration / import_external / advanced
 * (tenancy/contacts/asn/circuits/wireless) / virt / physical。
 */
import { apiClient } from "@/api/client";
import type { Paginated } from "@/api/admin";

// ─────────────────── Custom Fields ───────────────────

export interface CustomField {
  id: string;
  object_type: "subnet" | "ip" | "device";
  name: string;
  label_zh_tw: string | null;
  label_en_us: string | null;
  field_type: string;
  options: Record<string, unknown> | null;
  validation_regex: string | null;
  required: boolean;
  display_order: number;
  created_at: string;
  updated_at: string;
}

export async function listCustomFields(page = 1): Promise<Paginated<CustomField>> {
  const { data } = await apiClient.get<Paginated<CustomField>>("/api/v1/custom-fields", {
    params: { page, page_size: 200 },
  });
  return data;
}
export async function createCustomField(p: Partial<CustomField>): Promise<CustomField> {
  const { data } = await apiClient.post<CustomField>("/api/v1/custom-fields", p);
  return data;
}
export async function updateCustomField(id: string, p: Partial<CustomField>): Promise<CustomField> {
  const { data } = await apiClient.patch<CustomField>(`/api/v1/custom-fields/${id}`, p);
  return data;
}
export async function deleteCustomField(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/custom-fields/${id}`);
}

// ─────────────────── Scan Agents ───────────────────

export interface ScanAgentTool {
  name: string;
  installed: boolean;
  version: string | null;
  probes: string[];
  package: string | null;
}
export interface ScanAgent {
  id: string;
  name: string;
  description: string | null;
  agent_url: string | null;
  enabled: boolean;
  /** 跑在 jt-ipam 主機上的那一個（安裝時自動建立） */
  is_local: boolean;
  auto_create_ips: boolean;
  has_key: boolean;
  agent_version: string | null;
  /** 代理怎麼驗證伺服器（X-Agent-Tls）：pinned / ca / insecure；null＝舊版代理 */
  tls_mode?: string | null;
  server_agent_version: string | null;
  last_source_ip: string | null;
  enabled_probes: string[];
  probe_intervals: Record<string, number> | null;
  available_probes: string[] | null;
  tools: ScanAgentTool[] | null;
  subnet_count: number;
  /** 最近一輪的負載摘要（代理 1.10.0 起回報）；還沒回報過就是 null */
  load?: ScanAgentLoadSummary | null;
  /** 主控台中繼（issue #24 階段二）：管理員允許、上限、代理回報的能力（舊代理＝null）、目前中繼數 */
  relay_allowed?: boolean;
  relay_max_sessions?: number;
  /** 允許中繼的埠（網頁設定，"22,3389,5900-5910"） */
  relay_ports?: string;
  /** 代理回報：enabled＝代理主機沒有否決；ports／max＝代理主機的本機限縮（空／0＝不限） */
  relay_caps?: { enabled: boolean; ports: number[]; max: number; pinned: boolean } | null;
  relay_active?: number;
  last_seen_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}
// 建立 / rotate 時多回一次性 enroll_key
export interface ScanAgentCreated extends ScanAgent { enroll_key: string; }

export type ScanLoadLevel = "ok" | "busy" | "overloaded";
export interface ScanAgentLoadSummary {
  ratio: number; level: ScanLoadLevel; duration_s: number; interval_s: number;
  heavy_backlog: number; truncated: number; coverage_gap?: number; at: string | null;
}
export interface ScanLoadSubnet {
  cidr: string; subnet_id?: string | null; hosts: number; total_hosts?: number; alive: number;
  duration_s: number; per_host_ms: number | null; truncated: boolean;
  /** 分段輪替（代理 1.11.0 起）：這輪是第幾段／共幾段 */
  chunk?: number; rounds?: number;
  /** 兩層掃描（代理 1.18.0 起）：known＝已知位址數；discover_* 是背景探索的段數 */
  mode?: "targets"; known?: number; discover_chunk?: number; discover_rounds?: number;
}
export interface ScanLoadSuggestion { code: string; params: Record<string, unknown> }
export interface ScanAgentLoad {
  agent_id: string;
  last_cycle: Record<string, unknown> | null;
  evaluation: {
    ratio: number; level: ScanLoadLevel; duration_s: number; interval_s: number;
    heavy_backlog: number; heavy_lagging: boolean; truncated: string[];
    subnets: ScanLoadSubnet[]; suggestions: ScanLoadSuggestion[];
  } | null;
  history: { at: string; duration_s: number; interval_s: number; heavy_backlog: number;
             hosts: number | null; alive: number | null }[];
}

/** 負載面板：最近一輪的逐子網路細節、評估與建議、最近幾輪的耗時 */
export async function getScanAgentLoad(id: string): Promise<ScanAgentLoad> {
  const { data } = await apiClient.get<ScanAgentLoad>(`/api/v1/scan-agents/${id}/load`);
  return data;
}

export async function listScanAgents(): Promise<Paginated<ScanAgent>> {
  const { data } = await apiClient.get<Paginated<ScanAgent>>("/api/v1/scan-agents", {
    params: { page: 1, page_size: 200 },
  });
  return data;
}
export async function createScanAgent(p: {
  name: string; description?: string; enabled?: boolean; auto_create_ips?: boolean;
  enabled_probes?: string[]; probe_intervals?: Record<string, number>;
}): Promise<ScanAgentCreated> {
  const { data } = await apiClient.post<ScanAgentCreated>("/api/v1/scan-agents", p);
  return data;
}
export async function rotateScanAgentKey(id: string): Promise<ScanAgentCreated> {
  const { data } = await apiClient.post<ScanAgentCreated>(`/api/v1/scan-agents/${id}/rotate-key`);
  return data;
}
export async function scanNowAgent(id: string): Promise<{ queued: boolean; eta_seconds: number }> {
  const { data } = await apiClient.post(`/api/v1/scan-agents/${id}/scan-now`);
  return data;
}
export async function updateScanAgent(id: string, p: Partial<{
  name: string; description: string; enabled: boolean; auto_create_ips: boolean;
  enabled_probes: string[]; probe_intervals: Record<string, number>;
  relay_allowed: boolean; relay_max_sessions: number; relay_ports: string;
}>): Promise<ScanAgent> {
  const { data } = await apiClient.patch<ScanAgent>(`/api/v1/scan-agents/${id}`, p);
  return data;
}
export async function deleteScanAgent(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/scan-agents/${id}`);
}
export async function getAgentSubnets(id: string): Promise<string[]> {
  const { data } = await apiClient.get<{ subnet_ids: string[] }>(`/api/v1/scan-agents/${id}/subnets`);
  return data.subnet_ids;
}
export interface AgentSubnetItem { id: string; cidr: string; description: string | null; scan_enabled: boolean }
/** 這台代理負責的子網路（CIDR／說明／是否啟用掃描），給代理頁點子網路數字時彈出的清單 */
export async function getAgentSubnetList(id: string): Promise<AgentSubnetItem[]> {
  const { data } = await apiClient.get<{ subnets?: AgentSubnetItem[] }>(`/api/v1/scan-agents/${id}/subnets`);
  return data.subnets ?? [];
}
/** moveFromOtherAgents：要指派的子網路目前由別台代理掃描時，使用者確認過才帶 true（否則後端回 409） */
export async function setAgentSubnets(id: string, subnetIds: string[], moveFromOtherAgents = false): Promise<string[]> {
  const { data } = await apiClient.put<{ subnet_ids: string[] }>(
    `/api/v1/scan-agents/${id}/subnets`, { subnet_ids: subnetIds, move_from_other_agents: moveFromOtherAgents },
  );
  return data.subnet_ids;
}

// ─────────────────── Webhooks ───────────────────

export interface Webhook {
  id: string;
  name: string;
  target_url: string;
  events: string[];
  enabled: boolean;
  failure_count: number;
  last_attempt_at: string | null;
  last_success_at: string | null;
  last_error: string | null;
  headers: Record<string, string> | null;
}
export interface WebhookCreated extends Omit<Webhook, "failure_count" | "last_attempt_at" | "last_success_at" | "last_error" | "headers"> {
  secret: string;
}

export async function listWebhooks(): Promise<Paginated<Webhook>> {
  const { data } = await apiClient.get<Paginated<Webhook>>("/api/v1/webhooks", {
    params: { page: 1, page_size: 100 },
  });
  return data;
}
export async function createWebhook(p: {
  name: string; target_url: string; events?: string[];
  headers?: Record<string, string>;
}): Promise<WebhookCreated> {
  const { data } = await apiClient.post<WebhookCreated>("/api/v1/webhooks", p);
  return data;
}
export async function deleteWebhook(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/webhooks/${id}`);
}

// ─────────────────── NAT ───────────────────

export interface NAT {
  id: string;
  name: string;
  type: string;
  src_ip_id: string | null;
  dst_ip_id: string | null;
  /** 清單才帶：位址與裝置的文字（表格不靠只載第一頁的選單找名稱，issue #58） */
  src_ip?: string | null;
  dst_ip?: string | null;
  /** 規則對外的位址（防火牆上寫的那一個）；別名或介面位址時是 null，看 dst_alias */
  ext_address?: string | null;
  device_name?: string | null;
  src_port: number | null;
  dst_port: number | null;
  src_interface: string | null;
  protocol: string;
  device_id: string | null;
  description: string | null;
  // OPNsense 完整欄位
  disabled: boolean;
  no_rdr: boolean;
  ip_version: string;
  src_not: boolean;
  dst_not: boolean;
  src_port_to: number | null;
  dst_port_to: number | null;
  log: boolean;
  category: string | null;
  nat_reflection: string | null;
  pool_options: string | null;
  filter_rule: string | null;
  src_alias: string | null;
  dst_alias: string | null;
  src_port_alias: string | null;
  dst_port_alias: string | null;
  redirect_alias: string | null;
  created_at: string;
  updated_at: string;
  source_origin: string | null;
  source_kind: string | null;
  source_firewall_id: string | null;
  source_label: string | null;
  source_firewall_name?: string | null;
  external_id: string | null;
}

export async function bulkDeleteNATs(
  ids: string[],
): Promise<{ deleted: number; failed: number; errors: any[] }> {
  const { data } = await apiClient.post("/api/v1/nat/bulk-delete", { ids });
  return data;
}

export async function listNATs(
  params: {
    page?: number;
    deviceId?: string;
    ipId?: string;
    sourceKind?: string | string[];
    sourceFirewallId?: string;
  } = {},
): Promise<Paginated<NAT>> {
  const { data } = await apiClient.get<Paginated<NAT>>("/api/v1/nat", {
    params: {
      page: params.page ?? 1,
      page_size: 200,
      device_id: params.deviceId,
      ip_id: params.ipId,
      source_kind: params.sourceKind,
      source_firewall_id: params.sourceFirewallId,
    },
    // 陣列以重複 key 序列化 (source_kind=a&source_kind=b)，對齊 FastAPI list[str]
    paramsSerializer: { indexes: null },
  });
  return data;
}
export async function createNAT(p: Partial<NAT>): Promise<NAT> {
  const { data } = await apiClient.post<NAT>("/api/v1/nat", p);
  return data;
}
export async function updateNAT(id: string, p: Partial<NAT>): Promise<NAT> {
  const { data } = await apiClient.patch<NAT>(`/api/v1/nat/${id}`, p);
  return data;
}
export async function deleteNAT(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/nat/${id}`);
}

// ─────────────────── Anomaly ───────────────────

export interface AnomalyReport {
  ip_conflicts: any[];
  mac_drifts: any[];
  /** 參考用的換埠（虛擬機遷移、隨機 MAC 漫遊、上行路徑變更）：不通知、不算總數 */
  mac_drift_reference?: any[];
  ghost_ips: any[];
  unauthorized_ips: any[];
  /** 未授權 IP 總數：清單最多列 1,000 筆（最近看到的在前），超過時這裡比清單長度大 */
  unauthorized_total?: number;
  rogue_dhcp: any[];
  external_exposure: any[];
  dangling_dns: any[];
  /** 公開 DNS（Cloudflare）的設定問題 */
  public_dns?: Record<string, any>[];
  duplicate_ip_records: any[];
  suspicious_changes: any[];
  fw_rule_rot: any[];
  arp_only_liveness: any[];
  stale_device_links: any[];
  mac_flapping?: Record<string, any>[];
  identity_changes?: Record<string, any>[];
  k8s_conflicts?: Record<string, any>[];
  /** 同一台主機多張網卡回應同一個 IP（2026-10-09 從 IP 衝突分出來） */
  arp_flux?: Record<string, any>[];
  /** 兩個子網段混在同一個二層 */
  l2_subnet_bleed?: Record<string, any>[];
  /** DNS 比對群組各台的紀錄不一樣（持續超過寬限時間；2026-10-10） */
  dns_compare_mismatch?: Record<string, any>[];
}

export async function runAnomalyScan(): Promise<AnomalyReport> {
  const { data } = await apiClient.post<AnomalyReport>("/api/v1/anomalies/scan");
  return data;
}

/** 上一次偵測的結果（手動或排程）。`live`（上線狀態）是現在算的，不是當時的快照。 */
export interface LastAnomalyReport {
  report: AnomalyReport | null;
  at: string | null;
  trigger: "manual" | "schedule" | null;
}
export async function getLastAnomalyReport(): Promise<LastAnomalyReport> {
  const { data } = await apiClient.get<LastAnomalyReport>("/api/v1/anomalies/last");
  return data;
}

// ─────────────────── Migration ───────────────────

export interface MappingStat { object_type: string; count: number; }

export async function migrationStatus(): Promise<MappingStat[]> {
  const { data } = await apiClient.get<MappingStat[]>("/api/v1/migration/phpipam/status");
  return data;
}
export async function migrationSync(p: {
  mysql_url: string; on_conflict: "skip" | "overwrite"; dry_run: boolean;
}): Promise<unknown> {
  const { data } = await apiClient.post("/api/v1/migration/phpipam/sync", p);
  return data;
}

export interface MigrationConfig {
  mysql_via: "socket" | "tcp"; mysql_socket_path: string;
  host: string; port: number; username: string | null; database: string;
  ssh_host: string | null; ssh_port: number; ssh_username: string | null;
  ssh_known_host: string | null; has_private_key: boolean;
}
export async function getMigrationConfig(): Promise<MigrationConfig> {
  const { data } = await apiClient.get<MigrationConfig>("/api/v1/migration/phpipam/config");
  return data;
}
export async function saveMigrationConfig(p: Record<string, unknown>): Promise<MigrationConfig> {
  const { data } = await apiClient.put<MigrationConfig>("/api/v1/migration/phpipam/config", p);
  return data;
}

// ─────────────────── RIPE / TWNIC import ───────────────────

// ── RIPE / TWNIC 網段匯入 ──
// 線上查詢走 RDAP（RIPE 直連；TWNIC 由 APNIC 轉到 twnic.rdap.apnic.net —— TWNIC 是
// APNIC 底下的 NIR）。RDAP 只查得到「IP/CIDR → 網段」，查不到 handle，所以另有一條
// 「貼上 whois 文字」給 handle 之類的查詢用。
export type RdapSource = "ripe" | "twnic";

export interface ImportPlan {
  cidr: string;
  description: string | null;
  country: string | null;
  netname: string | null;
}
export interface RdapNetworkInfo {
  handle: string | null;
  name: string | null;
  country: string | null;
  type: string | null;
  status: string[];
  remarks: string[];
  entities: { handle: string | null; roles: string[]; name: string | null }[];
  source_url: string | null;
}
export interface ImportPreview { count: number; plans: ImportPlan[]; network?: RdapNetworkInfo }
export interface ImportResult {
  inserted: number; skipped: number; total_plans: number;
  errored: { cidr: string; error: string }[]; source_url?: string;
}

export async function rdapPreview(payload: { source: RdapSource; query: string }): Promise<ImportPreview> {
  const { data } = await apiClient.post("/api/v1/import/rdap/preview", payload);
  return data;
}
export async function rdapCommit(payload: { source: RdapSource; query: string; section_id: string }): Promise<ImportResult> {
  const { data } = await apiClient.post("/api/v1/import/rdap/commit", payload);
  return data;
}
export async function whoisPreview(payload: { text: string }): Promise<ImportPreview> {
  const { data } = await apiClient.post("/api/v1/import/whois/preview", payload);
  return data;
}
export async function whoisCommit(payload: { text: string; section_id: string }): Promise<ImportResult> {
  const { data } = await apiClient.post("/api/v1/import/whois/commit", payload);
  return data;
}

// ─────────────────── Advanced (Phase 3): Tenancy / Contacts / ASN / Circuits / Wireless ───────────────────

export interface Tenant { id: string; name: string; tenant_group_id: string | null; description: string | null; created_at: string; updated_at: string; }
export interface TenantGroup { id: string; name: string; description: string | null; created_at: string; updated_at: string; }
export interface ASN { id: string; number: number; rir: string | null; description: string | null; tenant_id: string | null; created_at: string; updated_at: string; }
export interface Provider { id: string; name: string; asn: number | null; account_number: string | null; portal_url: string | null; noc_contact: string | null; description: string | null; }
export interface CircuitType { id: string; name: string; description: string | null; created_at: string; updated_at: string; }
export interface Circuit { id: string; cid: string; provider_id: string; type_id: string; status: string; monthly_fee_cents: number | null; commit_rate_kbps: number | null; up_kbps: number | null; down_kbps: number | null; install_date: string | null; contract_end_date: string | null; ip_address: string | null; gateway: string | null; netmask: string | null; dns_servers: string | null; device_id: string | null; description: string | null; created_at: string; updated_at: string; }
export interface ContactGroup { id: string; name: string; description: string | null; created_at: string; updated_at: string; }
export interface ContactRole { id: string; name: string; description: string | null; builtin_key: string | null; }
export interface Contact { id: string; name: string; email: string | null; phone: string | null; group_id: string | null; description: string | null; created_at: string; updated_at: string; }
export interface WirelessSSID {
  id: string; ssid: string; description: string | null; auth_type: string | null; vlan_id: string | null;
  tenant_id: string | null; vlan_label?: string | null; tenant_name?: string | null;
}
export interface WirelessLink {
  id: string; name: string; a_device_id: string | null; b_device_id: string | null; ssid: string | null;
  distance_m: number | null; description: string | null; a_device_name?: string | null; b_device_name?: string | null;
}

async function getList<T>(url: string): Promise<T[]> {
  // 逐頁抓完整清單（後端 page_size 上限 500）→ 超過 500 筆（如 592 台 VM）也不會被截斷
  const PAGE = 500;
  const out: T[] = [];
  for (let page = 1; page <= 1000; page++) {
    const { data } = await apiClient.get<Paginated<T> | { items: T[]; total?: number }>(url, {
      params: { page, page_size: PAGE },
    });
    const items = ("items" in data && Array.isArray(data.items)) ? data.items : [];
    out.push(...items);
    const total = (data as { total?: number }).total;
    if (items.length < PAGE || (typeof total === "number" && out.length >= total)) break;
  }
  return out;
}

export const Advanced = {
  tenants: () => getList<Tenant>("/api/v1/tenants"),
  tenantGroups: () => getList<TenantGroup>("/api/v1/tenant-groups"),
  asns: () => getList<ASN>("/api/v1/asns"),
  providers: () => getList<Provider>("/api/v1/providers"),
  circuitTypes: () => getList<CircuitType>("/api/v1/circuit-types"),
  createCircuitType: (name: string) =>
    apiClient.post<CircuitType>("/api/v1/circuit-types", { name }).then((r) => r.data),
  circuits: () => getList<Circuit>("/api/v1/circuits"),
  contactGroups: () => getList<ContactGroup>("/api/v1/contact-groups"),
  contactRoles: () => getList<ContactRole>("/api/v1/contact-roles"),
  contacts: () => getList<Contact>("/api/v1/contacts"),
  ssids: () => getList<WirelessSSID>("/api/v1/wireless/ssids"),
  links: () => getList<WirelessLink>("/api/v1/wireless/links"),
  createContactRole: (name: string) =>
    apiClient.post<ContactRole>("/api/v1/contact-roles", { name }).then((r) => r.data),
  deleteContactRole: (id: string) => apiClient.delete(`/api/v1/contact-roles/${id}`),
  assignContact: (body: { contact_id: string; role_id: string | null; object_type: ContactObjectType;
                          object_id: string; priority?: number }) =>
    apiClient.post("/api/v1/contact-assignments", body).then((r) => r.data),
  patchAssignment: (id: string, body: { role_id?: string | null; priority?: number }) =>
    apiClient.patch(`/api/v1/contact-assignments/${id}`, body).then((r) => r.data),
  deleteAssignment: (id: string) => apiClient.delete(`/api/v1/contact-assignments/${id}`),
  circuitDetail: (id: string) =>
    apiClient.get<CircuitDetail>(`/api/v1/circuits/${id}/detail`).then((r) => r.data),
  addCircuitAddress: (id: string, body: { target: string; role: CircuitAddressRole; note?: string | null }) =>
    apiClient.post(`/api/v1/circuits/${id}/addresses`, body).then((r) => r.data),
  deleteCircuitAddress: (id: string, linkId: string) =>
    apiClient.delete(`/api/v1/circuits/${id}/addresses/${linkId}`),
  convertLegacyAddresses: (id: string) =>
    apiClient.post<{ created: { id: string; role: string; value: string }[];
                     skipped: { value: string; role: string; reason: string }[] }>(
      `/api/v1/circuits/${id}/addresses/from-legacy`).then((r) => r.data),
  deviceLease: (deviceId: string) =>
    apiClient.get<DeviceLease | null>(`/api/v1/devices/${deviceId}/lease`).then((r) => r.data),
  putDeviceLease: (deviceId: string, body: { provider_id: string | null; circuit_id: string | null;
                                            return_required: boolean; return_due: string | null; note: string | null }) =>
    apiClient.put<DeviceLease>(`/api/v1/devices/${deviceId}/lease`, body).then((r) => r.data),
  deleteDeviceLease: (deviceId: string) => apiClient.delete(`/api/v1/devices/${deviceId}/lease`),
  vpnDetail: (id: string) => apiClient.get<VpnDetail>(`/api/v1/vpn-tunnels/${id}/detail`).then((r) => r.data),
};

export interface VpnDetail {
  tunnel: { id: string; name: string; type: string; status: string; a_endpoint: string | null; b_endpoint: string | null;
            remote_name?: string | null; a_networks?: string[] | null; b_networks?: string[] | null;
            encryption_algo: string | null; auth_algo: string | null; pairing_method: string | null;
            description: string | null; source_origin: string | null };
  a_device: { id: string; name: string } | null;
  b_device: { id: string; name: string } | null;
  contacts: AssignedContact[];
  /** 只看得到某幾台防火牆的帳號：電路與聯絡人不給，畫面不要說成「沒有」 */
  limited?: boolean;
  carriers: { side: "a" | "b"; endpoint: string; circuit: { id: string; cid: string; status: string };
              provider: string | null }[];
}

// ── 電路詳細資料（聯絡人、WAN 位址、租用設備）──
export type ContactObjectType = "provider" | "circuit" | "vpn_tunnel" | "device" | "location" | "customer"
  | "section" | "subnet";
export type CircuitAddressRole = "wan" | "gateway" | "peer";
export interface AssignedContact {
  id: string; priority: number;
  contact: { id: string; name: string; title: string | null; phone: string | null; email: string | null;
             address: string | null; description: string | null };
  role: { id: string; name: string; builtin_key: string | null } | null;
}
export interface CircuitWanIp {
  id: string; ip: string; state: string | null; hostname: string | null; description: string | null;
  effective_status: string | null; device: { id: string; name: string | null } | null; nat_count: number;
  last_seen: string | null; last_seen_source: string | null; signals: number;
}
export interface CircuitAddressLink {
  id: string; role: CircuitAddressRole; note: string | null; hidden: boolean;
  subnet: { id: string; cidr: string; description: string | null } | null;
  ips: CircuitWanIp[]; usable: number | null; registered: number | null;
}
export interface DeviceLease {
  id: string; device_id: string; provider: { id: string; name: string } | null;
  circuit: { id: string; cid: string } | null; return_required: boolean; return_due: string | null; note: string | null;
}
export interface CircuitDetail {
  circuit: { id: string; cid: string; status: string; description: string | null; install_date: string | null;
             contract_end_date: string | null; monthly_fee_cents: number | null; commit_rate_kbps: number | null;
             up_kbps: number | null; down_kbps: number | null; ip_address: string | null; gateway: string | null;
             netmask: string | null; dns_servers: string | null };
  provider: { id: string; name: string; asn: number | null; account_number: string | null; portal_url: string | null;
              noc_contact: string | null } | null;
  type: { id: string; name: string } | null;
  device: { id: string; name: string } | null;
  contacts: { circuit: AssignedContact[]; provider: AssignedContact[] };
  addresses: CircuitAddressLink[];
  leases: { id: string; device: { id: string; name: string }; return_required: boolean; return_due: string | null;
            note: string | null }[];
}

// ─────────────────── 裝置電源埠（PSU → 插座） ───────────────────
export interface DevicePowerPort {
  id: string;
  device_id: string;
  name: string;
  outlet_id: string | null;
  outlet_label: string | null;
  /** PSU 額定容量（不是耗電量，也不是整機負載） */
  max_watts: number | null;
  rating_confirmed_at?: string | null;
  normal_share_pct?: number | null;
  description: string | null;
}
export async function listDevicePowerPorts(deviceId: string): Promise<DevicePowerPort[]> {
  const { data } = await apiClient.get<DevicePowerPort[]>("/api/v1/device-power-ports", {
    params: { device_id: deviceId },
  });
  return data;
}
export async function createDevicePowerPort(p: {
  device_id: string; name: string; outlet_id?: string | null; max_watts?: number | null; description?: string | null;
}): Promise<DevicePowerPort> {
  const { data } = await apiClient.post<DevicePowerPort>("/api/v1/device-power-ports", p);
  return data;
}
export async function updateDevicePowerPort(id: string, p: {
  name?: string; outlet_id?: string | null; max_watts?: number | null; description?: string | null;
  rating_confirmed?: boolean;
}): Promise<DevicePowerPort> {
  const { data } = await apiClient.patch<DevicePowerPort>(`/api/v1/device-power-ports/${id}`, p);
  return data;
}
export async function deleteDevicePowerPort(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/device-power-ports/${id}`);
}

// ─────────────────── 裝置的規劃電力（交接包 physical-v1.2） ───────────────────
export type PowerBasis = "manual_estimate" | "vendor_reference" | "measurement_reference";
export type SupplyMode = "unknown" | "single" | "shared" | "active_standby" | "custom";
export type FailoverCapability = "unknown" | "confirmed_full_load" | "insufficient";
export interface PowerProfilePort {
  id: string; name: string; max_watts: number | null; legacy_rating: boolean; normal_share_pct: number | null;
  allocated_w: number | null; outlet_id: string | null; outlet_label: string | null; outlet_path: string | null;
  feed_id: string | null; feed: string | null;
}
export interface PowerProfile {
  device_id: string; revision: number; planning_input_w: number | null; value_basis: PowerBasis | null;
  confirmed_at: string | null; notes: string | null; supply_mode: SupplyMode; failover_capability: FailoverCapability;
  primary_port_id: string | null; include_in_planning: boolean; exclude_reason: string | null;
  ports: PowerProfilePort[]; share_total: number | null;
  preview: { by_feed: { feed_id: string; feed: string; watts: number }[]; unassigned_w: number; allocation_unknown_w: number };
  issues: string[];
  wiring: { distinct_feeds: number; same_feed: boolean; unconnected: string[]; upstream_independence: string };
}
export interface PowerProfileWrite {
  revision: number; planning_input_w: number | null; value_basis: PowerBasis | null; notes: string | null;
  supply_mode: SupplyMode; failover_capability: FailoverCapability; primary_port_id: string | null;
  include_in_planning: boolean; exclude_reason: string | null;
  ports: { id: string; normal_share_pct: number | null }[];
}
export async function getPowerProfile(deviceId: string): Promise<PowerProfile> {
  return (await apiClient.get<PowerProfile>(`/api/v1/devices/${deviceId}/power-profile`)).data;
}
export async function putPowerProfile(deviceId: string, body: PowerProfileWrite): Promise<PowerProfile> {
  return (await apiClient.put<PowerProfile>(`/api/v1/devices/${deviceId}/power-profile`, body)).data;
}

// ─────────────────── Virt ───────────────────

export interface VirtCluster { id: string; name: string; type: string | null; is_standalone: boolean; description: string | null; }
export interface VirtualMachine { id: string; name: string; cluster_id: string | null; node: string | null; kind: string | null; status: string | null; ips: string[]; macs: string[]; bridges: string[];
  /** IP 字串 → IPAM 位址 id。重疊網段下分不出是哪一筆時後端不會給。 */
  ip_links?: Record<string, string>;
  /** 平台沒回報 IP、同步時用網卡 MAC 比對到的 IPAM 位址 */
  ips_by_mac?: string[];
  os_name?: string | null; }
export interface ProxmoxInstance { id: string; name: string | null; api_url: string; extra_api_urls: string[]; node: string | null; auth_username: string; auth_token_id: string; verify_tls: boolean; sync_interval_seconds: number; enabled: boolean; scope_subnet_ids?: string[] | null; last_sync_at: string | null; last_error: string | null; }

export interface ProxmoxWrite {
  name?: string;
  cluster_id?: string; api_url: string; extra_api_urls?: string[];
  auth_username: string; auth_token_id: string; token_secret?: string;
  verify_tls?: boolean; enabled?: boolean; sync_interval_seconds?: number;
  scope_subnet_ids?: string[] | null;
  /** 信任虛擬化取得的 IP：IPAM 沒有時自動建立（預設關） */
  auto_create_ips?: boolean;
}

export const Virt = {
  clusters: () => getList<VirtCluster>("/api/v1/virt/clusters"),
  vms: () => getList<VirtualMachine>("/api/v1/virt/vms"),
  proxmox: () => getList<ProxmoxInstance>("/api/v1/virt/proxmox"),
  syncProxmox: async (id: string): Promise<{ task_id: string }> => {
    const { data } = await apiClient.post(`/api/v1/virt/proxmox/${id}/sync`,
      undefined, { timeout: 300_000 });
    return data;
  },
  testProxmox: async (id: string) => {
    const { data } = await apiClient.post(`/api/v1/virt/proxmox/${id}/test`,
      undefined, { timeout: 60_000 });
    return data;
  },
  createCluster: async (p: { name: string; type?: string; description?: string; customer_id?: string | null }) => {
    const { data } = await apiClient.post<VirtCluster>("/api/v1/virt/clusters", p);
    return data;
  },
  updateCluster: async (id: string, p: { name?: string; description?: string; customer_id?: string | null }) => {
    const { data } = await apiClient.patch<VirtCluster>(`/api/v1/virt/clusters/${id}`, p);
    return data;
  },
  deleteCluster: async (id: string) => {
    await apiClient.delete(`/api/v1/virt/clusters/${id}`);
  },
  createProxmox: async (p: ProxmoxWrite) => {
    const { data } = await apiClient.post<ProxmoxInstance>("/api/v1/virt/proxmox", p);
    return data;
  },
  updateProxmox: async (id: string, p: Partial<ProxmoxWrite>) => {
    const { data } = await apiClient.patch<ProxmoxInstance>(`/api/v1/virt/proxmox/${id}`, p);
    return data;
  },
  deleteProxmox: async (id: string) => {
    await apiClient.delete(`/api/v1/virt/proxmox/${id}`);
  },
};

// ─────────────────── Physical ───────────────────

export interface Cable {
  id: string; type: string; status: string; description: string | null;
  /** manual＝人建的；auto＝依證據自動建立（佈線自動推斷） */
  source?: "manual" | "auto"; evidence?: CableEvidence | null; verified_at?: string | null;
}
/** 自動推斷的依據：kind 是哪一種證據，其餘欄位依種類而定 */
export interface CableEvidence {
  kind: string; source?: string; switch_port?: string; macs?: string[]; mac_count?: number;
  local_port?: string; remote_sysname?: string; remote_port?: string; a_port?: string; b_port?: string;
}
export interface CableInferenceConfig {
  enabled: boolean; last_run_at: string | null;
  last_summary: { created: number; refreshed: number; retired: number; conflicts: number; suggested: number;
                  ports_created: number; ports_removed?: number; confirmed_manual?: number } | null;
}
export interface CableSuggestion {
  id: string; kind: string; reason: string | null; status: "open" | "dismissed"; evidence: CableEvidence | null;
  a_port_id: string; b_port_id: string; a_device_id: string | null; b_device_id: string | null;
  a_end: string | null; b_end: string | null; first_seen_at: string; last_seen_at: string; dismissed_at: string | null;
}
export interface PowerPanel { id: string; name: string; location_id: string | null; }
export interface PowerFeed {
  id: string; name: string; panel_id: string; voltage_v?: number; amperage_a?: number; phase?: "single" | "three";
  supply_type?: "ac" | "dc"; rack_id?: string | null; description?: string | null;
  /** 規劃容量（人工確認，null＝未設定）與警戒 %；不用電壓 × 電流推算 */
  planning_capacity_w?: number | null; warning_pct?: number; capacity_basis?: string | null;
  /** 負載（清單才有）：整條迴路已知的規劃分配；partial＝有裝置的負載或分攤未知 */
  allocated_w?: number | null; partial?: boolean | null; unknown_devices?: number | null;
  utilization_pct?: number | null; status?: PowerStatus | null; devices?: number | null; racks?: number | null;
}
/** no_capacity：沒設規劃容量；incomplete：低於警戒但資料不完整（不給「安全」） */
export type PowerStatus = "no_capacity" | "over" | "warn" | "incomplete" | "ok";
export interface RackPowerFeed {
  id: string; name: string; panel: string; voltage_v: number; amperage_a: number; phase: "single" | "three";
  supply_type: "ac" | "dc"; planning_capacity_w: number | null; warning_pct: number; capacity_basis: string | null;
  rack_allocated_w: number; full_allocated_w: number; partial: boolean; unknown_devices: number;
  devices: number; racks: number; utilization_pct: number | null; status: PowerStatus;
  phase_balance_checked: boolean | null;
}
export interface RackPowerDevice {
  id: string; name: string; included: boolean; exclude_reason: string | null; load_w: number | null; basis: string | null;
  allocations: { port: string; feed_id: string | null; feed: string | null; watts: number | null; cross_rack: boolean }[];
  unassigned_w: number; allocation_unknown_w: number; issues: string[];
}
export interface RackPower {
  rack_id: string; computed_at: string;
  known_total_w: number; assigned_w: number; unassigned_w: number; allocation_unknown_w: number;
  completeness: { known: number; included: number } | null; unknown_devices: number; partial: boolean;
  feeds: RackPowerFeed[]; devices: RackPowerDevice[];
}
export interface PowerOutlet { id: string; name: string; feed_id: string; }
/** 迴路失效模擬：每台受影響裝置只有四種結果；存活迴路的負載從頭重算 */
export type FailureOutcome = "transferable" | "loses_power" | "insufficient_capacity" | "undetermined";
export interface PowerFailurePreview {
  computed_at: string;
  failed_feeds: { id: string; name: string; panel: string }[];
  counts: Record<FailureOutcome, number>;
  lost_load_w: number; lost_unknown_devices: number;
  devices: {
    id: string; name: string; rack_id: string | null; included: boolean; load_w: number | null;
    outcome: FailureOutcome; reason: string | null; supplies: number; failed_supplies: string[];
    to_feeds: { id: string; name: string }[]; surviving_feeds: string[];
  }[];
  feeds: {
    id: string; name: string; panel: string; planning_capacity_w: number | null; warning_pct: number;
    before_w: number; before_partial: boolean; after_w: number; added_w: number; partial: boolean;
    unknown_devices: number; incoming_devices: number; utilization_pct: number | null; status: PowerStatus;
  }[];
  assumptions: string[];
}
export interface VPNTunnel {
  id: string; name: string; type: string; status: string;
  a_device_id: string | null; b_device_id: string | null;
  a_endpoint: string | null; b_endpoint: string | null;
  /** 遠端站點名稱（例如 DrayTek LAN-to-LAN 設定檔名稱） */
  remote_name?: string | null;
  /** 本端 / 遠端網段 */
  a_networks?: string[] | null; b_networks?: string[] | null;
  encryption_algo: string | null; auth_algo: string | null; description: string | null;
  pairing_method?: string | null; a_device_name?: string | null; b_device_name?: string | null;
  peered?: boolean;
  /** 防火牆同步來的（`fortigate:<id>` 之類）唯讀；手動建立的是 null */
  source_origin?: string | null;
}
export type VPNTunnelWrite = Pick<VPNTunnel, "name" | "type" | "status" | "a_device_id" | "b_device_id"
  | "a_endpoint" | "b_endpoint" | "encryption_algo" | "auth_algo" | "description">;

export interface PhysicalCheckSection<T> { total: number; items: T[] }
export interface PhysicalCheck {
  total: number; limit: number;
  ports_multi_cable: PhysicalCheckSection<{ device_id: string; device: string; port_id: string; port: string; cables: string[] }>;
  outlets_multi_psu: PhysicalCheckSection<{ outlet_id: string; outlet: string; ports: string[] }>;
  asymmetric_peers: PhysicalCheckSection<{ device_id: string; device: string; port_id: string; port: string; peer: string; peer_points_to: string | null }>;
  incomplete_cables: PhysicalCheckSection<{ cable_id: string; cable: string; reason: "one_end" | "missing_port" }>;
  legacy_outlet_links: PhysicalCheckSection<{ outlet_id: string; outlet: string; device_id: string; device: string; reason: "no_psu" | "psu_of_other_device" }>;
}
export interface DevicePort {
  id: string; device_id: string; name: string; type: string;
  peer_port_id: string | null; position: number | null; description: string | null;
  link?: string | null; mac_address?: string | null;
  /** 接在這個埠的線（有多條時優先已接線的） */
  cable_id?: string | null; cable_label?: string | null; cable_status?: string | null;
  /** auto＝佈線自動推斷建立的線 */
  cable_source?: "manual" | "auto" | null;
  /** OUI 廠商（後端依 MAC 前綴查） */
  mac_vendor?: string | null;
  /** 埠的 VLAN 設定（0256，SNMP / MikroTik / LibreNMS 回報；只有 PVID 時 vlan_mode 是 null） */
  vlan_mode?: "access" | "trunk" | null;
  pvid?: number | null;
  untagged_vlans?: number[] | null;
  tagged_vlans?: number[] | null;
  vlan_source?: string | null;
  vlan_seen_at?: string | null;
  /** 屬於哪張擴充卡的第幾孔；card_slot 例：PCIe3-1 */
  card_id?: string | null;
  card_port?: number | null;
  card_slot?: string | null;
}
export interface TraceNode {
  port_id?: string; port_name?: string; port_type?: string;
  device_id?: string; device_name?: string;
  object_type?: string; object_id?: string;
}
export interface TraceHop {
  cable_id: string | null; cable_label: string | null; cable_type: string | null;
  cable_color: string | null; to: TraceNode | null; internal?: boolean;
  /** cable：實體線；panel_passthrough：面板正背面；logical_bridge：bridge ↔ NIC（不是線） */
  kind?: "cable" | "panel_passthrough" | "logical_bridge";
  /** 自動推斷的線（auto）帶出依據 */
  source?: "manual" | "auto" | null; evidence?: CableEvidence | null;
}
/** 為什麼停下來（交接包 physical-v1.2 CABLING.md） */
export type TraceStop = "end" | "unpaired_panel_port" | "no_connected_cable" | "ambiguous" | "loop" | "limit"
  | "external_end" | "missing_port" | "no_permission" | "cable_missing_end";
export interface PortTrace {
  start: TraceNode; nodes: TraceNode[]; hops: TraceHop[];
  segments?: { kind: string; from_port_id: string; to_port_id: string | null; cable_id: string | null;
               cable_label: string | null; status: string | null }[];
  stop_reason?: TraceStop; stop_port?: TraceNode | null; candidates?: string[] | null;
  cable_count?: number; truncated?: boolean;
}

export const Physical = {
  cables: () => getList<Cable>("/api/v1/cables"),
  panels: () => getList<PowerPanel>("/api/v1/power-panels"),
  feeds: () => getList<PowerFeed>("/api/v1/power-feeds"),
  outlets: () => getList<PowerOutlet>("/api/v1/power-outlets"),
  vpns: () => getList<VPNTunnel>("/api/v1/vpn-tunnels"),
  async createVpn(p: VPNTunnelWrite): Promise<VPNTunnel> {
    const { data } = await apiClient.post<VPNTunnel>("/api/v1/vpn-tunnels", p);
    return data;
  },
  async updateVpn(id: string, p: VPNTunnelWrite): Promise<VPNTunnel> {
    const { data } = await apiClient.patch<VPNTunnel>(`/api/v1/vpn-tunnels/${id}`, p);
    return data;
  },
  async deleteVpn(id: string): Promise<void> { await apiClient.delete(`/api/v1/vpn-tunnels/${id}`); },
  async ports(deviceId: string): Promise<DevicePort[]> {
    const { data } = await apiClient.get<DevicePort[]>("/api/v1/device-ports", { params: { device_id: deviceId } });
    return data;
  },
  async createPort(p: Partial<DevicePort> & { device_id: string; name: string }): Promise<DevicePort> {
    const { data } = await apiClient.post<DevicePort>("/api/v1/device-ports", p);
    return data;
  },
  async updatePort(id: string, p: Partial<DevicePort> & { replace_peer?: boolean }): Promise<DevicePort> {
    const { data } = await apiClient.patch<DevicePort>(`/api/v1/device-ports/${id}`, p);
    return data;
  },
  async deletePort(id: string): Promise<void> { await apiClient.delete(`/api/v1/device-ports/${id}`); },
  async importPorts(deviceId: string): Promise<{ imported: number; removed?: number; pruned?: number;
    found: number; linked_librenms: number; source: string }> {
    const { data } = await apiClient.post("/api/v1/device-ports/import", null, { params: { device_id: deviceId } });
    return data;
  },
  async tracePort(id: string, firstCableId?: string): Promise<PortTrace> {
    const { data } = await apiClient.get<PortTrace>(`/api/v1/ports/${id}/trace`,
      { params: firstCableId ? { first_cable_id: firstCableId } : undefined });
    return data;
  },
  async createPanel(p: { name: string; location_id?: string | null; description?: string | null }): Promise<PowerPanel> {
    const { data } = await apiClient.post<PowerPanel>("/api/v1/power-panels", p);
    return data;
  },
  async previewFailure(feedIds: string[]): Promise<PowerFailurePreview> {
    return (await apiClient.get<PowerFailurePreview>("/api/v1/power-scenarios/preview", {
      params: { feed_id: feedIds }, paramsSerializer: { indexes: null } })).data;
  },
  async rackPower(rackId: string): Promise<RackPower> {
    return (await apiClient.get<RackPower>(`/api/v1/racks/${rackId}/power`)).data;
  },
  async createFeed(p: { panel_id: string; name: string; description?: string | null; voltage_v?: number;
                        amperage_a?: number; phase?: string; supply_type?: string; rack_id?: string | null }): Promise<PowerFeed> {
    const { data } = await apiClient.post<PowerFeed>("/api/v1/power-feeds", p);
    return data;
  },
  async createOutlet(p: { feed_id?: string | null; label: string; rack_id?: string | null; device_id?: string | null; description?: string | null }): Promise<PowerOutlet> {
    const { data } = await apiClient.post<PowerOutlet>("/api/v1/power-outlets", p);
    return data;
  },
  async updatePanel(id: string, p: Record<string, any>): Promise<void> { await apiClient.patch(`/api/v1/power-panels/${id}`, p); },
  async deletePanel(id: string): Promise<void> { await apiClient.delete(`/api/v1/power-panels/${id}`); },
  async updateFeed(id: string, p: Record<string, any>): Promise<void> { await apiClient.patch(`/api/v1/power-feeds/${id}`, p); },
  async deleteFeed(id: string): Promise<void> { await apiClient.delete(`/api/v1/power-feeds/${id}`); },
  async updateOutlet(id: string, p: Record<string, any>): Promise<void> { await apiClient.patch(`/api/v1/power-outlets/${id}`, p); },
  async deleteOutlet(id: string): Promise<void> { await apiClient.delete(`/api/v1/power-outlets/${id}`); },
  // 連線：一條 cable + 兩端一次建好（同一個交易；以前三支 API，一端失敗就留下半條線）
  async connectPorts(aPortId: string, bPortId: string, opts: { type?: string; color?: string; label?: string; length_m?: number;
                                                                status?: string; description?: string } = {}): Promise<void> {
    await apiClient.post<Cable>("/api/v1/cables/connect", {
      a_port_id: aPortId, b_port_id: bPortId,
      type: opts.type ?? null, color: opts.color ?? null, label: opts.label ?? null,
      length_m: opts.length_m ?? null, status: opts.status ?? "connected", description: opts.description ?? null,
    });
  },
  /** 佈線與供電的既有問題（只讀，管理員） */
  async physicalCheck(): Promise<PhysicalCheck> {
    const { data } = await apiClient.get<PhysicalCheck>("/api/v1/physical-check");
    return data;
  },
  async updateCable(id: string, patch: { type?: string | null; label?: string | null; color?: string | null; length_m?: number | null; description?: string | null; status?: string }): Promise<void> {
    await apiClient.patch(`/api/v1/cables/${id}`, patch);
  },
  async deleteCable(id: string): Promise<void> {
    await apiClient.delete(`/api/v1/cables/${id}`);
  },
  // 佈線自動推斷（管理員）
  async cableInference(): Promise<CableInferenceConfig> {
    return (await apiClient.get<CableInferenceConfig>("/api/v1/cables/inference")).data;
  },
  async setCableInference(enabled: boolean): Promise<CableInferenceConfig> {
    return (await apiClient.put<CableInferenceConfig>("/api/v1/cables/inference", { enabled })).data;
  },
  async runCableInference(): Promise<NonNullable<CableInferenceConfig["last_summary"]>> {
    return (await apiClient.post("/api/v1/cables/inference/run", null, { timeout: 120_000 })).data;
  },
  async cableSuggestions(status: "open" | "dismissed" = "open"): Promise<{ items: CableSuggestion[]; total: number }> {
    return (await apiClient.get("/api/v1/cables/suggestions", { params: { status, page_size: 500 } })).data;
  },
  async acceptCableSuggestion(id: string, replace = false): Promise<void> {
    await apiClient.post(`/api/v1/cables/suggestions/${id}/accept`, null, { params: replace ? { replace: true } : undefined });
  },
  async dismissCableSuggestion(id: string): Promise<void> { await apiClient.post(`/api/v1/cables/suggestions/${id}/dismiss`); },
  async restoreCableSuggestion(id: string): Promise<void> { await apiClient.post(`/api/v1/cables/suggestions/${id}/restore`); },
};

/** 異常偵測的排程設定（管理員）。形狀與巡檢排程一致；`interval` 是每隔 N 分鐘。 */
export interface AnomalySchedule {
  schedule_enabled: boolean;
  times: string[];
  frequency: "daily" | "weekly" | "monthly" | "interval";
  weekdays: number[];
  month_day: number;
  interval_minutes: number;
  last_run_at: string | null;
}

export async function getAnomalySchedule(): Promise<AnomalySchedule> {
  const { data } = await apiClient.get<AnomalySchedule>("/api/v1/anomalies/schedule");
  return data;
}

export async function updateAnomalySchedule(
  patch: Partial<Omit<AnomalySchedule, "last_run_at">>,
): Promise<AnomalySchedule> {
  const { data } = await apiClient.put<AnomalySchedule>("/api/v1/anomalies/schedule", patch);
  return data;
}

/** 可以逐 IP 忽略的異常類別（由後端決定，前端不要自己再寫一份）。 */
export async function listIgnorableCategories(): Promise<{ categories: string[] }> {
  const { data } = await apiClient.get<{ categories: string[] }>("/api/v1/anomalies/ignorable");
  return data;
}

/** 把某個 IP 的某一類異常標記為忽略（會合併既有的忽略項目）。 */
export async function ignoreAnomalyForIp(
  ipId: string, category: string, existing: string[] = [],
): Promise<{ ip_id: string; categories: string[] }> {
  const categories = Array.from(new Set([...existing, category]));
  const { data } = await apiClient.put(`/api/v1/anomalies/ignore/${ipId}`, { categories });
  return data;
}
