import { apiClient } from "@/api/client";
import type { Paginated } from "@/types";

// VyOS（HTTPS REST API，唯讀）整合。路徑帶 /api/v1 前綴（baseURL 為 /）。

export interface VyOSRouter {
  id: string;
  name: string;
  /** 例：https://192.0.2.1 */
  api_url: string;
  enabled: boolean;
  verify_tls: boolean;
  /** `/info` 回的版本（顯示用） */
  version: string | null;
  sync_arp: boolean;
  sync_dhcp: boolean;
  sync_rules: boolean;
  sync_nat: boolean;
  sync_vpn: boolean;
  sync_interval_seconds: number;
  description: string | null;
  scope_subnet_ids: string[] | null;
  last_sync_at: string | null;
  last_error: string | null;
}

export interface VyOSWrite {
  name: string;
  api_url: string;
  /** 建立時必填；修改時留空＝不改 */
  api_key?: string;
  enabled?: boolean;
  verify_tls?: boolean;
  sync_arp?: boolean;
  sync_dhcp?: boolean;
  sync_rules?: boolean;
  sync_nat?: boolean;
  sync_vpn?: boolean;
  sync_interval_seconds?: number;
  description?: string;
  scope_subnet_ids?: string[];
}

export interface RouterDiagnosis {
  api_url: string;
  version: string | null;
  ok_count: number;
  checks: { endpoint: string; ok: boolean; rows?: number; error?: string }[];
}

export interface VyOSRule {
  id: string; ruleset: string; number: number; action: string | null; disabled: boolean;
  description: string | null; source: string | null; destination: string | null;
  protocol: string | null; dst_port: string | null;
}

export interface VyOSGroup {
  id: string; name: string; kind: string; members: string[] | null; description: string | null;
}

export async function listVyOS(): Promise<Paginated<VyOSRouter>> {
  const { data } = await apiClient.get<Paginated<VyOSRouter>>("/api/v1/vyos", { params: { page: 1, page_size: 200 } });
  return data;
}
export async function createVyOS(p: VyOSWrite): Promise<VyOSRouter> {
  return (await apiClient.post<VyOSRouter>("/api/v1/vyos", p)).data;
}
export async function updateVyOS(id: string, p: Partial<VyOSWrite>): Promise<VyOSRouter> {
  return (await apiClient.patch<VyOSRouter>(`/api/v1/vyos/${id}`, p)).data;
}
export async function deleteVyOS(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/vyos/${id}`);
}
export async function testVyOS(id: string): Promise<RouterDiagnosis> {
  return (await apiClient.post<RouterDiagnosis>(`/api/v1/vyos/${id}/test`)).data;
}
export async function syncVyOS(id: string): Promise<{ task_id: string }> {
  return (await apiClient.post(`/api/v1/vyos/${id}/sync`)).data;
}
export async function listVyOSRules(id: string): Promise<VyOSRule[]> {
  return (await apiClient.get<{ items: VyOSRule[] }>(`/api/v1/vyos/${id}/rules`)).data.items ?? [];
}
export async function listVyOSGroups(id: string): Promise<VyOSGroup[]> {
  return (await apiClient.get<{ items: VyOSGroup[] }>(`/api/v1/vyos/${id}/groups`)).data.items ?? [];
}
