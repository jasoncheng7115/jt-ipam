import { apiClient } from "@/api/client";
import type { Paginated } from "@/types";

// FortiGate 整合。路徑帶 /api/v1 前綴（baseURL 為 /）。

export interface FortiGateFirewall {
  id: string;
  name: string;
  api_url: string;
  enabled: boolean;
  verify_tls: boolean;
  vdoms: string[] | null;
  sync_dhcp: boolean;
  sync_dhcp_ranges: boolean;
  sync_arp: boolean;
  sync_vpn: boolean;
  sync_policies: boolean;
  sync_nat: boolean;
  sync_addresses: boolean;
  sync_sdwan: boolean;
  sync_interval_seconds: number;
  description: string | null;
  scope_subnet_ids: string[] | null;
  last_sync_at: string | null;
  last_error: string | null;
}

export interface FortiGateWrite {
  name: string;
  api_url: string;
  api_token?: string;
  enabled?: boolean;
  verify_tls?: boolean;
  vdoms?: string[] | null;
  sync_dhcp?: boolean;
  sync_dhcp_ranges?: boolean;
  sync_arp?: boolean;
  sync_vpn?: boolean;
  sync_policies?: boolean;
  sync_nat?: boolean;
  sync_addresses?: boolean;
  sync_sdwan?: boolean;
  sync_interval_seconds?: number;
  description?: string;
  scope_subnet_ids?: string[];
}

/** 連線診斷：逐端點回報是否可讀與筆數 */
export interface FortiGateDiagnosis {
  api_url: string;
  vdoms: string[];
  /** 裝置自己回報的模式：no-vdom / split-vdom / multi-vdom（讀不到為 null） */
  vdom_mode?: string | null;
  /** 這次查詢有沒有指定 VDOM 範圍。false＝沒開 VDOM 或問不到，請求不帶 vdom 參數 */
  vdom_scoped?: boolean;
  ok_count: number;
  checks: {
    endpoint: string; ok: boolean; rows?: number; error?: string;
    /** 帶 VDOM 失敗、改成不帶就成功 —— 代表 VDOM 範圍設錯了，不是端點不存在 */
    without_vdom?: boolean; vdom_error?: string;
  }[];
}

export interface FortiGatePolicy {
  id: string; vdom: string; policyid: string; name: string | null;
  status: string | null; action: string | null;
  srcintf: string | null; dstintf: string | null;
  srcaddr: string | null; dstaddr: string | null;
  service: string | null; nat: boolean | null; comments: string | null;
}

export interface FortiGateAddressObject {
  id: string; vdom: string; name: string; kind: string;
  obj_type: string | null; value: string | null;
  members: string[] | null; comment: string | null;
}

export async function listFortiGate(): Promise<Paginated<FortiGateFirewall>> {
  const { data } = await apiClient.get<Paginated<FortiGateFirewall>>("/api/v1/fortigate", {
    params: { page: 1, page_size: 200 },
  });
  return data;
}

export async function createFortiGate(p: FortiGateWrite): Promise<FortiGateFirewall> {
  const { data } = await apiClient.post<FortiGateFirewall>("/api/v1/fortigate", p);
  return data;
}

export async function updateFortiGate(id: string, p: Partial<FortiGateWrite>): Promise<FortiGateFirewall> {
  const { data } = await apiClient.patch<FortiGateFirewall>(`/api/v1/fortigate/${id}`, p);
  return data;
}

export async function deleteFortiGate(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/fortigate/${id}`);
}

export async function testFortiGate(id: string): Promise<FortiGateDiagnosis> {
  const { data } = await apiClient.post<FortiGateDiagnosis>(`/api/v1/fortigate/${id}/test`);
  return data;
}

export async function syncFortiGate(id: string): Promise<{ task_id: string }> {
  const { data } = await apiClient.post(`/api/v1/fortigate/${id}/sync`);
  return data;
}

export async function listFortiGatePolicies(id: string, vdom?: string): Promise<FortiGatePolicy[]> {
  const { data } = await apiClient.get<{ items: FortiGatePolicy[] }>(
    `/api/v1/fortigate/${id}/policies`, { params: vdom ? { vdom } : undefined });
  return data.items ?? [];
}

export async function listFortiGateAddresses(id: string, vdom?: string): Promise<FortiGateAddressObject[]> {
  const { data } = await apiClient.get<{ items: FortiGateAddressObject[] }>(
    `/api/v1/fortigate/${id}/addresses`, { params: vdom ? { vdom } : undefined });
  return data.items ?? [];
}

// SD-WAN（0255，Beta：依 Fortinet 文件實作、尚未實機驗證）
export interface FortiGateSdwanMember {
  id: string; vdom: string; seq_num: number; interface: string | null; zone: string | null;
  gateway: string | null; source: string | null; priority: number | null; cost: number | null;
  weight: number | null; enabled: boolean; comment: string | null; last_sync_at: string | null;
}
export interface FortiGateSdwanHealth {
  id: string; vdom: string; name: string; interface: string; parent: string | null; server: string | null;
  protocol: string | null; sla_targets: { id: number | null; latency: number | null; jitter: number | null;
    packetloss: number | null }[];
  /** up／down；null＝FortiOS 沒回報狀態（不是 down） */
  status: string | null; latency_ms: number | null; jitter_ms: number | null; packet_loss: number | null;
  sla_met: number[]; session_count: number | null; tx_bandwidth: number | null; rx_bandwidth: number | null;
  state_changed_at: string | null; last_sync_at: string | null;
}
export interface FortiGateSdwanRule {
  id: string; vdom: string; rule_id: number; name: string | null; mode: string | null; enabled: boolean;
  src: string | null; dst: string | null; members: string[]; health_checks: string[]; last_sync_at: string | null;
}
export interface FortiGateSdwan {
  members: FortiGateSdwanMember[]; health: FortiGateSdwanHealth[]; rules: FortiGateSdwanRule[];
}

export async function getFortiGateSdwan(id: string, vdom?: string): Promise<FortiGateSdwan> {
  const { data } = await apiClient.get<FortiGateSdwan>(
    `/api/v1/fortigate/${id}/sdwan`, { params: vdom ? { vdom } : undefined });
  return data;
}
