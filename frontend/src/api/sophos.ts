import { apiClient } from "@/api/client";
import type { Paginated } from "@/types";

// Sophos Firewall（SFOS XML API，唯讀）整合。路徑帶 /api/v1 前綴（baseURL 為 /）。

export interface SophosFirewall {
  id: string;
  name: string;
  /** 例：https://192.0.2.1:4444 */
  api_url: string;
  username: string;
  enabled: boolean;
  verify_tls: boolean;
  /** 回應帶的 API 版本（顯示用） */
  api_version: string | null;
  sync_arp: boolean;
  sync_rules: boolean;
  sync_nat: boolean;
  sync_hosts: boolean;
  sync_vpn: boolean;
  sync_interval_seconds: number;
  description: string | null;
  scope_subnet_ids: string[] | null;
  last_sync_at: string | null;
  last_error: string | null;
}

export interface SophosWrite {
  name: string;
  api_url: string;
  username: string;
  /** 建立時必填；修改時留空＝不改 */
  password?: string;
  enabled?: boolean;
  verify_tls?: boolean;
  sync_arp?: boolean;
  sync_rules?: boolean;
  sync_nat?: boolean;
  sync_hosts?: boolean;
  sync_vpn?: boolean;
  sync_interval_seconds?: number;
  description?: string;
  scope_subnet_ids?: string[];
}

/** 連線診斷：先登入，再逐實體回報是否可讀與筆數 */
export interface SophosDiagnosis {
  api_url: string;
  api_version: string | null;
  ok_count: number;
  checks: { endpoint: string; ok: boolean; rows?: number; error?: string }[];
}

export interface SophosRule {
  id: string; name: string; position: number | null; policy_type: string | null;
  action: string | null; disabled: boolean | null;
  source_zones: string | null; dest_zones: string | null;
  source: string | null; destination: string | null; service: string | null; description: string | null;
}

export interface SophosHostObject {
  id: string; name: string; kind: string; obj_type: string | null; value: string | null;
  members: string[] | null; description: string | null;
}

export async function listSophos(): Promise<Paginated<SophosFirewall>> {
  const { data } = await apiClient.get<Paginated<SophosFirewall>>("/api/v1/sophos", {
    params: { page: 1, page_size: 200 },
  });
  return data;
}

export async function createSophos(p: SophosWrite): Promise<SophosFirewall> {
  const { data } = await apiClient.post<SophosFirewall>("/api/v1/sophos", p);
  return data;
}

export async function updateSophos(id: string, p: Partial<SophosWrite>): Promise<SophosFirewall> {
  const { data } = await apiClient.patch<SophosFirewall>(`/api/v1/sophos/${id}`, p);
  return data;
}

export async function deleteSophos(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/sophos/${id}`);
}

export async function testSophos(id: string): Promise<SophosDiagnosis> {
  const { data } = await apiClient.post<SophosDiagnosis>(`/api/v1/sophos/${id}/test`);
  return data;
}

export async function syncSophos(id: string): Promise<{ task_id: string }> {
  const { data } = await apiClient.post(`/api/v1/sophos/${id}/sync`);
  return data;
}

export async function listSophosRules(id: string): Promise<SophosRule[]> {
  const { data } = await apiClient.get<{ items: SophosRule[] }>(`/api/v1/sophos/${id}/rules`);
  return data.items ?? [];
}

export async function listSophosHosts(id: string): Promise<SophosHostObject[]> {
  const { data } = await apiClient.get<{ items: SophosHostObject[] }>(`/api/v1/sophos/${id}/hosts`);
  return data.items ?? [];
}
