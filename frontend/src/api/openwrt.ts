import { apiClient } from "@/api/client";
import type { Paginated } from "@/types";
import type { RouterDiagnosis } from "@/api/vyos";

// OpenWrt（LuCI 的 ubus JSON-RPC，唯讀）整合。路徑帶 /api/v1 前綴（baseURL 為 /）。

export interface OpenWrtRouter {
  id: string;
  name: string;
  /** LuCI 的網址（例：https://192.0.2.1）；/ubus 自動加上 */
  api_url: string;
  username: string;
  enabled: boolean;
  verify_tls: boolean;
  version: string | null;
  sync_arp: boolean;
  sync_dhcp: boolean;
  sync_rules: boolean;
  sync_nat: boolean;
  sync_interval_seconds: number;
  description: string | null;
  scope_subnet_ids: string[] | null;
  last_sync_at: string | null;
  last_error: string | null;
}

export interface OpenWrtWrite {
  name: string;
  api_url: string;
  username: string;
  /** 建立時必填；修改時留空＝不改 */
  password?: string;
  enabled?: boolean;
  verify_tls?: boolean;
  sync_arp?: boolean;
  sync_dhcp?: boolean;
  sync_rules?: boolean;
  sync_nat?: boolean;
  sync_interval_seconds?: number;
  description?: string;
  scope_subnet_ids?: string[];
}

export interface OpenWrtRule {
  id: string; section: string; position: number | null; name: string | null; target: string | null;
  disabled: boolean; src_zone: string | null; dest_zone: string | null; source: string | null;
  destination: string | null; proto: string | null; dest_port: string | null;
}

export interface OpenWrtIPSet {
  id: string; name: string; match: string | null; members: string[] | null;
}

export async function listOpenWrt(): Promise<Paginated<OpenWrtRouter>> {
  const { data } = await apiClient.get<Paginated<OpenWrtRouter>>("/api/v1/openwrt", { params: { page: 1, page_size: 200 } });
  return data;
}
export async function createOpenWrt(p: OpenWrtWrite): Promise<OpenWrtRouter> {
  return (await apiClient.post<OpenWrtRouter>("/api/v1/openwrt", p)).data;
}
export async function updateOpenWrt(id: string, p: Partial<OpenWrtWrite>): Promise<OpenWrtRouter> {
  return (await apiClient.patch<OpenWrtRouter>(`/api/v1/openwrt/${id}`, p)).data;
}
export async function deleteOpenWrt(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/openwrt/${id}`);
}
export async function testOpenWrt(id: string): Promise<RouterDiagnosis> {
  return (await apiClient.post<RouterDiagnosis>(`/api/v1/openwrt/${id}/test`)).data;
}
export async function syncOpenWrt(id: string): Promise<{ task_id: string }> {
  return (await apiClient.post(`/api/v1/openwrt/${id}/sync`)).data;
}
export async function listOpenWrtRules(id: string): Promise<OpenWrtRule[]> {
  return (await apiClient.get<{ items: OpenWrtRule[] }>(`/api/v1/openwrt/${id}/rules`)).data.items ?? [];
}
export async function listOpenWrtIPSets(id: string): Promise<OpenWrtIPSet[]> {
  return (await apiClient.get<{ items: OpenWrtIPSet[] }>(`/api/v1/openwrt/${id}/ipsets`)).data.items ?? [];
}
