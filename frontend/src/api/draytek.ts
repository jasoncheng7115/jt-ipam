import { apiClient } from "@/api/client";
import type { Paginated } from "@/types";

// DrayTek Vigor（SSH 常數查詢指令）與 VigorACS 3（REST 清冊）整合。依原廠文件實作、尚未實機驗證（Beta）。

export interface DatasetStatus {
  status: string;
  count?: number | null;
  at?: string | null;
  error?: string | null;
  /** 版型認不出來／不完整時，路由器的原始輸出（最多 8000 字），給管理員複製回報 */
  sample?: string | null;
}

export interface DrayTekRouter {
  id: string;
  name: string;
  host: string;
  port: number;
  username: string;
  enabled: boolean;
  host_key_fingerprint: string | null;
  ssh_ack_by: string | null;
  ssh_ack_at: string | null;
  ssh_ack_version: number | null;
  warning_version: number;
  /** 為什麼不採集；null＝可以採集 */
  blocked_reason: "host_key_unverified" | "warning_not_acknowledged" | "denied" | "host_key_changed" | null;
  model: string | null;
  firmware: string | null;
  serial: string | null;
  sync_ports: boolean;
  sync_vlans: boolean;
  sync_nat: boolean;
  sync_arp: boolean;
  sync_dhcp: boolean;
  sync_vpn: boolean;
  sync_interval_seconds: number;
  description: string | null;
  scope_subnet_ids: string[] | null;
  dataset_status: Record<string, DatasetStatus> | null;
  last_sync_at: string | null;
  last_error: string | null;
}

export interface DrayTekRouterWrite {
  name?: string;
  host?: string;
  port?: number;
  username?: string;
  /** 建立時必填；修改時留空＝不改 */
  password?: string;
  /** 核對過的主機金鑰（POST /draytek/host-key 的 known_host） */
  host_key?: string;
  acknowledge_warning?: boolean;
  enabled?: boolean;
  sync_ports?: boolean;
  sync_vlans?: boolean;
  sync_nat?: boolean;
  sync_arp?: boolean;
  sync_dhcp?: boolean;
  sync_vpn?: boolean;
  sync_interval_seconds?: number;
  description?: string;
  scope_subnet_ids?: string[];
}

export interface HostKey { known_host: string; fingerprint: string; key_type: string }

export interface DrayTekDiagnosis {
  host?: string;
  base_url?: string;
  model?: string | null;
  firmware?: string | null;
  serial?: string | null;
  ok_count: number;
  checks: { endpoint: string; ok: boolean; status: string; rows?: number | null; error?: string | null }[];
}

export interface DrayTekVLAN {
  id: string; vlan_index: number; vid: number | null; enabled: boolean; global_enabled: boolean | null;
  priority: number | null; members: string[]; subnet: string | null; last_sync_at: string | null;
}

export interface DrayTekPort {
  id: string; port: string; link: string | null; speed: string | null; duplex: string | null; last_sync_at: string | null;
}

export interface DrayTekACS {
  id: string;
  name: string;
  base_url: string;
  username: string;
  verify_tls: boolean;
  group_name: string | null;
  tree_type: number;
  read_parameters: boolean;
  enabled: boolean;
  sync_interval_seconds: number;
  description: string | null;
  dataset_status: Record<string, DatasetStatus> | null;
  last_sync_at: string | null;
  last_error: string | null;
}

export interface DrayTekACSWrite {
  name?: string;
  base_url?: string;
  username?: string;
  password?: string;
  verify_tls?: boolean;
  group_name?: string | null;
  tree_type?: number;
  read_parameters?: boolean;
  enabled?: boolean;
  sync_interval_seconds?: number;
  description?: string;
}

export interface DrayTekACSDevice {
  id: string; acs_device_id: number; device_name: string | null; serial: string | null; reported_ip: string | null;
  acs_state: "offline" | "not_listed_offline" | "unknown" | "not_in_inventory"; model: string | null;
  firmware: string | null; wan_ip: string | null; uptime_seconds: number | null; parameters_at: string | null;
  device_id: string | null; first_seen_at: string | null; last_seen_at: string | null;
}

const BASE = "/api/v1/draytek";

export async function listDrayTek(): Promise<Paginated<DrayTekRouter>> {
  return (await apiClient.get<Paginated<DrayTekRouter>>(BASE, { params: { page: 1, page_size: 200 } })).data;
}
// 後端給路由器 30 秒（DrayOS 的舊式金鑰交換慢），逾時再用 group1 優先試一次（有些韌體不然就卡住）＝最多 60 秒；
// 前端要等得更久，連不到或逾時的原因才送得到畫面，不然一律變成「連線失敗」（客戶 2026-12-14）
export async function fetchDrayTekHostKey(host: string, port: number): Promise<HostKey> {
  return (await apiClient.post<HostKey>(`${BASE}/host-key`, { host, port }, { timeout: 75_000 })).data;
}
export async function createDrayTek(p: DrayTekRouterWrite): Promise<DrayTekRouter> {
  return (await apiClient.post<DrayTekRouter>(BASE, p)).data;
}
export async function updateDrayTek(id: string, p: DrayTekRouterWrite): Promise<DrayTekRouter> {
  return (await apiClient.patch<DrayTekRouter>(`${BASE}/${id}`, p)).data;
}
export async function deleteDrayTek(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/${id}`);
}
export async function testDrayTek(id: string): Promise<DrayTekDiagnosis> {
  return (await apiClient.post<DrayTekDiagnosis>(`${BASE}/${id}/test`)).data;
}
export async function syncDrayTek(id: string): Promise<{ task_id: string }> {
  return (await apiClient.post(`${BASE}/${id}/sync`)).data;
}
export async function listDrayTekVLANs(id: string): Promise<DrayTekVLAN[]> {
  return (await apiClient.get<{ items: DrayTekVLAN[] }>(`${BASE}/${id}/vlans`)).data.items ?? [];
}
export async function listDrayTekPorts(id: string): Promise<DrayTekPort[]> {
  return (await apiClient.get<{ items: DrayTekPort[] }>(`${BASE}/${id}/ports`)).data.items ?? [];
}

export async function listDrayTekACS(): Promise<Paginated<DrayTekACS>> {
  return (await apiClient.get<Paginated<DrayTekACS>>(`${BASE}/acs`, { params: { page: 1, page_size: 200 } })).data;
}
export async function createDrayTekACS(p: DrayTekACSWrite): Promise<DrayTekACS> {
  return (await apiClient.post<DrayTekACS>(`${BASE}/acs`, p)).data;
}
export async function updateDrayTekACS(id: string, p: DrayTekACSWrite): Promise<DrayTekACS> {
  return (await apiClient.patch<DrayTekACS>(`${BASE}/acs/${id}`, p)).data;
}
export async function deleteDrayTekACS(id: string): Promise<void> {
  await apiClient.delete(`${BASE}/acs/${id}`);
}
export async function testDrayTekACS(id: string): Promise<DrayTekDiagnosis> {
  return (await apiClient.post<DrayTekDiagnosis>(`${BASE}/acs/${id}/test`)).data;
}
export async function syncDrayTekACS(id: string): Promise<{ task_id: string }> {
  return (await apiClient.post(`${BASE}/acs/${id}/sync`)).data;
}
export async function listDrayTekACSDevices(id: string): Promise<DrayTekACSDevice[]> {
  return (await apiClient.get<{ items: DrayTekACSDevice[] }>(`${BASE}/acs/${id}/devices`)).data.items ?? [];
}
