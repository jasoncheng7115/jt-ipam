/**
 * 基本 IPAM 資源 API：VLAN / VRF / Device / Location。
 */
import { apiClient } from "@/api/client";
import type { Paginated } from "@/api/admin";

// VLAN
export interface VLANDomain {
  id: string; name: string; description: string | null;
  created_at: string; updated_at: string;
}
export interface VLAN {
  id: string; domain_id: string; number: number; name: string;
  description: string | null; created_at: string; updated_at: string;
  device_count?: number; port_count?: number; config_port_count?: number; ip_count?: number;
  customer_id: string | null; section_id: string | null;
}
export interface VLANMembers {
  vlan: { id: string; number: number; name: string };
  ports: { device: string; port: string; mac: string | null }[];
  /** 設定上的成員埠（0256）：交換器埠的 PVID / untagged / tagged 有這個 VLAN */
  config_ports?: { device_id: string; device: string; port: string; mode: "access" | "trunk" | null;
                   membership: "untagged" | "tagged" | "pvid" }[];
  subnets: { id: string; cidr: string; ip_count: number }[];
  devices: { id: string; name: string }[];
}
export async function vlanMembers(id: string): Promise<VLANMembers> {
  const { data } = await apiClient.get<VLANMembers>(`/api/v1/vlans/${id}/members`);
  return data;
}
// feature C：掛在 VLAN 上的 LibreNMS 裝置
export interface VLANDevice {
  librenms_device_id: string;
  hostname: string | null;
  primary_ip: string | null;
  source: string;
}
export async function getVlanDevices(vlanId: string): Promise<VLANDevice[]> {
  const { data } = await apiClient.get<VLANDevice[]>(`/api/v1/vlans/${vlanId}/devices`);
  return data;
}
export async function listVLANDomains(): Promise<Paginated<VLANDomain>> {
  const { data } = await apiClient.get<Paginated<VLANDomain>>(
    "/api/v1/vlan-domains", { params: { page: 1, page_size: 200 } });
  return data;
}
export async function listVLANs(
  domain_id?: string,
  filter?: { customer_id?: string; section_id?: string },
): Promise<Paginated<VLAN>> {
  const { data } = await apiClient.get<Paginated<VLAN>>("/api/v1/vlans", {
    params: {
      ...(domain_id ? { domain_id } : {}),
      ...(filter?.customer_id ? { customer_id: filter.customer_id } : {}),
      ...(filter?.section_id ? { section_id: filter.section_id } : {}),
      page: 1, page_size: 500,
    },
  });
  return data;
}
export async function createVLANDomain(name: string, description?: string): Promise<VLANDomain> {
  const { data } = await apiClient.post<VLANDomain>("/api/v1/vlan-domains", { name, description });
  return data;
}
export async function createVLAN(payload: {
  domain_id: string; number: number; name: string; description?: string;
  customer_id?: string | null; section_id?: string | null;
}): Promise<VLAN> {
  const { data } = await apiClient.post<VLAN>("/api/v1/vlans", payload);
  return data;
}
export async function updateVLAN(
  id: string,
  payload: { name?: string; description?: string; customer_id?: string | null; section_id?: string | null },
): Promise<VLAN> {
  const { data } = await apiClient.patch<VLAN>(`/api/v1/vlans/${id}`, payload);
  return data;
}
export async function deleteVLAN(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/vlans/${id}`);
}
export async function updateVLANDomain(
  id: string, payload: { name?: string; description?: string },
): Promise<VLANDomain> {
  const { data } = await apiClient.patch<VLANDomain>(`/api/v1/vlan-domains/${id}`, payload);
  return data;
}
export async function deleteVLANDomain(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/vlan-domains/${id}`);
}

// VRF
export interface VRF {
  id: string; name: string; rd: string | null; description: string | null;
  allow_overlap: boolean; created_at: string; updated_at: string;
}
export async function listVRFs(): Promise<Paginated<VRF>> {
  const { data } = await apiClient.get<Paginated<VRF>>("/api/v1/vrfs", {
    params: { page: 1, page_size: 200 },
  });
  return data;
}
export async function createVRF(payload: {
  name: string; rd?: string | null; description?: string; allow_overlap?: boolean;
}): Promise<VRF> {
  const { data } = await apiClient.post<VRF>("/api/v1/vrfs", payload);
  return data;
}
export async function updateVRF(
  id: string, payload: { name?: string; rd?: string | null; description?: string; allow_overlap?: boolean },
): Promise<VRF> {
  const { data } = await apiClient.patch<VRF>(`/api/v1/vrfs/${id}`, payload);
  return data;
}
export async function deleteVRF(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/vrfs/${id}`);
}

// Device
/** 遠端管理介面（iDRAC、iLO、IPMI、vPro…）的連結；ip_id 有值＝從 IP 記錄對到的。 */
export interface DeviceMgmtLink {
  url: string; text: string; hostname?: string | null; source: "manual" | "ip"; ip_id: string | null;
  kind: "idrac" | "ilo" | "xcc" | "cimc" | "irmc" | "ipmi" | "amt" | "kvm" | "other";
}
export type DeviceLifecycle = "planned" | "active" | "stock" | "retired";
export type DeviceDue = "soon" | "expired" | "missing";
export interface DeviceAssetFields {
  side_mount?: "left" | "right" | "top" | null; side_col?: number; side_u?: number | null; side_len?: number | null; side_flip?: boolean;
  rack_slot?: number; rack_slot_span?: number; rack_vslot?: number; rack_vslot_span?: number; rack_ears?: boolean; on_edge?: boolean; front_bezel?: boolean | null; front_layout?: string | null; rear_layout?: string | null; mgmt_address?: string | null; lifecycle?: DeviceLifecycle; asset_tag?: string | null;
  purchased_on?: string | null; warranty_until?: string | null; support_until?: string | null; expires_on?: string | null; replace_months?: number | null;
}
export interface Device {
  /** 虛擬機還是實體機（後端依虛擬機清單推導，不是可編輯欄位） */
  is_virtual?: boolean;
  id: string; name: string; type: string;
  fqdn: string | null;
  ip?: string | null;     // 由清單 endpoint 解析 primary_ip 填入
  ip_address_id?: string | null;   // 有對應的 IPAddress → IP 欄可點進該位址
  ip_match_id?: string | null;   // 有相符但未連結的 IPAddress → 可一鍵關聯
  vendor: string | null; model: string | null; serial: string | null;
  location_id: string | null; rack_id: string | null;
  u_position: number | null; u_size: number | null;
  rack_face?: "front" | "rear" | null;
  rack_side?: "full" | "left" | "right" | null;
  description: string | null;
  customer_id: string | null;
  /** 裝置型號（/device-models）；null＝沒有連型號 */
  device_model_id?: string | null;
  /** 資產生命週期；日期是 YYYY-MM-DD */
  side_mount?: "left" | "right" | "top" | null; side_col?: number; side_u?: number | null; side_len?: number | null; side_flip?: boolean;
  rack_slot?: number; rack_slot_span?: number; rack_vslot?: number; rack_vslot_span?: number; rack_ears?: boolean; on_edge?: boolean; front_bezel?: boolean | null; front_layout?: string | null; rear_layout?: string | null; mgmt_address?: string | null; mgmt_links?: DeviceMgmtLink[] | null; lifecycle: DeviceLifecycle; asset_tag: string | null;
  purchased_on: string | null; warranty_until: string | null; support_until: string | null; expires_on: string | null; replace_months: number | null;
  /** 裝置群組（堆疊／HA／叢集）摘要；不在群組裡是 null */
  group?: DeviceGroupSummary | null;
  created_at: string; updated_at: string;
  custom_fields?: Record<string, unknown> | null;
}
export interface DeviceGroupSummary {
  id: string; name: string; kind: string;
  role: string | null; order: number | null;
  member_count: number;
  /** 這台是不是群組的代表裝置（共用 IP 掛在它上面） */
  representative: boolean;
}
export async function listDevices(
  params?: { page?: number; pageSize?: number; q?: string; subnetId?: string | null;
            lifecycle?: DeviceLifecycle | null; due?: DeviceDue | null; modelId?: string | null },
): Promise<Paginated<Device>> {
  const { data } = await apiClient.get<Paginated<Device>>("/api/v1/devices", {
    params: {
      page: params?.page ?? 1,
      page_size: params?.pageSize ?? 200,
      // 伺服器端搜尋：畫面只載得下一頁，只在已載入的資料上過濾的話，
      // 超過一頁的站台會「列表看不到、用名字也搜不到」（客戶回報過）
      q: params?.q || undefined,
      subnet_id: params?.subnetId || undefined,
      lifecycle: params?.lifecycle || undefined, due: params?.due || undefined,
      model_id: params?.modelId || undefined,
    },
  });
  return data;
}

// feature C：裝置的 VLAN 清單 (主要來自 LibreNMS)
export interface DeviceVLAN {
  vlan_id: string;
  number: number;
  name: string;
  source: string;
  last_seen_at: string;
}
/** 依 id 取單一裝置。
 *
 *  名稱顯示**不可以**只靠 `listDevices()` 的那份清單：它預設只拿一頁（200 筆），
 *  剛建立或排序落在後面的裝置就會查不到，畫面只好退回顯示一段 UUID。
 *  實機遇過：依建議建立裝置之後，IP 詳細資料的「裝置」欄顯示 `a392af8f…`。
 */
export async function getDevice(id: string): Promise<Device> {
  const { data } = await apiClient.get<Device>(`/api/v1/devices/${id}`);
  return data;
}

export async function getDeviceVlans(deviceId: string): Promise<DeviceVLAN[]> {
  const { data } = await apiClient.get<DeviceVLAN[]>(`/api/v1/devices/${deviceId}/vlans`);
  return data;
}
// 連結到此裝置的 LibreNMS 資料
export interface DeviceLibreNMS {
  hostname: string | null; sysname: string | null; primary_ip: string | null;
  hardware: string | null; os: string | null; version: string | null;
  serial: string | null; uptime: number | null; status: string | null;
  last_seen_at: string | null; url: string | null;
}
export async function getDeviceLibrenms(deviceId: string): Promise<DeviceLibreNMS | null> {
  const { data } = await apiClient.get<DeviceLibreNMS | null>(`/api/v1/devices/${deviceId}/librenms`);
  return data;
}
export async function createDevice(payload: {
  name: string; type?: string; vendor?: string | null; model?: string | null;
  serial?: string | null; description?: string; fqdn?: string | null;
  location_id?: string | null; rack_id?: string | null;
  u_position?: number | null; u_size?: number | null; device_model_id?: string | null;
  customer_id?: string | null; custom_fields?: Record<string, unknown>;
} & DeviceAssetFields): Promise<Device> {
  const { data } = await apiClient.post<Device>("/api/v1/devices", payload);
  return data;
}
export async function updateDevice(
  id: string,
  payload: Partial<{ name: string; type: string; vendor: string | null; model: string | null;
                     serial: string | null; description: string; fqdn: string | null;
                     location_id: string | null; rack_id: string | null;
                     u_position: number | null; u_size: number | null;
                     customer_id: string | null; device_model_id: string | null; custom_fields: Record<string, unknown> }> & DeviceAssetFields,
): Promise<Device> {
  const { data } = await apiClient.patch<Device>(`/api/v1/devices/${id}`, payload);
  return data;
}
export async function deleteDevice(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/devices/${id}`);
}
export async function bulkDeviceLifecycle(ids: string[], fields: Omit<DeviceAssetFields, "asset_tag">):
  Promise<{ updated: number; failed: number; errors: { id: string; name?: string; error: string }[] }> {
  const { data } = await apiClient.post("/api/v1/devices/bulk-lifecycle", { ids, ...fields });
  return data;
}
export async function bulkDeleteDevices(ids: string[]): Promise<{ deleted: number; failed: number; errors: any[] }> {
  const { data } = await apiClient.post("/api/v1/devices/bulk-delete", { ids });
  return data;
}

// Location
export interface Location {
  id: string; name: string;
  address: string | null; latitude: number | null; longitude: number | null;
  description: string | null;
  floor_plan_path: string | null;
  /** 房間寬、深（mm）：平面圖依這個畫成真實比例；null＝沒設定 */
  room_width_mm: number | null; room_depth_mm: number | null;
  rack_count?: number; device_count?: number;
  created_at: string; updated_at: string;
}
export type MapProvider = "builtin" | "osm" | "google";
export async function getMapProvider(): Promise<MapProvider> {
  try {
    const { data } = await apiClient.get<{ provider: string }>("/api/v1/system/map-provider");
    return (["builtin", "osm", "google"].includes(data.provider) ? data.provider : "builtin") as MapProvider;
  } catch { return "builtin"; }
}
export async function setMapProvider(provider: MapProvider): Promise<void> {
  await apiClient.put("/api/v1/system/map-provider", { provider });
}

/** 一個候選的上線判定證據來源。 */
export interface LivenessSource {
  key: string;
  /** 證據會不會過期 —— 不會過期的勾了就等於「看過一次就永遠上線」 */
  aging: boolean;
  /** 這個站台真的有這個整合 */
  configured: boolean;
}
export interface LivenessConfig {
  minutes: number;
  sources: string[];
  /** 後端算好的候選清單（只含這個站台有的整合，加上已勾選的） */
  available: LivenessSource[];
}

export async function getOnlineGrace(): Promise<LivenessConfig> {
  try {
    const { data } = await apiClient.get<LivenessConfig>("/api/v1/system/online-grace");
    return {
      minutes: Number(data.minutes) || 30,
      sources: Array.isArray(data.sources) ? data.sources : ["scanner", "librenms"],
      available: Array.isArray(data.available) ? data.available : [],
    };
  } catch { return { minutes: 30, sources: ["scanner", "librenms"], available: [] }; }
}
export async function setOnlineGrace(minutes: number, sources: string[]): Promise<void> {
  await apiClient.put("/api/v1/system/online-grace", { minutes, sources });
}

export async function getIpCooldown(): Promise<number> {
  try {
    const { data } = await apiClient.get<{ days: number }>("/api/v1/system/ip-cooldown");
    return Number(data.days) || 0;
  } catch { return 30; }
}
export async function setIpCooldown(days: number): Promise<void> {
  await apiClient.put("/api/v1/system/ip-cooldown", { days });
}

/** 憑證到期通知的**全域預設**天數（每張憑證仍可各自覆寫）。 */
export async function getCertExpiryDays(): Promise<number> {
  try {
    const { data } = await apiClient.get<{ days: number }>("/api/v1/system/cert-expiry-alert");
    return Number(data.days) || 21;
  } catch { return 21; }
}
export async function setCertExpiryDays(days: number): Promise<void> {
  await apiClient.put("/api/v1/system/cert-expiry-alert", { days });
}

/** 升級後的代理自動改成驗證 jt-ipam（先試 CA、不行就釘選憑證）。預設開。 */
export async function getAgentAutoPin(): Promise<boolean> {
  const { data } = await apiClient.get<{ enabled: boolean }>("/api/v1/system/agent-auto-pin");
  return !!data.enabled;
}
export async function setAgentAutoPin(enabled: boolean): Promise<void> {
  await apiClient.put("/api/v1/system/agent-auto-pin", { enabled });
}

export type RackNameAlign = "left" | "center" | "right";
export async function getRackNameAlign(): Promise<RackNameAlign> {
  try {
    const { data } = await apiClient.get<{ align: string }>("/api/v1/system/rack-name-align");
    return (["left", "center", "right"].includes(data.align) ? data.align : "left") as RackNameAlign;
  } catch { return "left"; }
}
export async function setRackNameAlign(align: RackNameAlign): Promise<void> {
  await apiClient.put("/api/v1/system/rack-name-align", { align });
}

export interface GeoIPDb { edition: string; present: boolean; size: number | null; built_at: string | null; }
export interface GeoIPConfig {
  account_id: string | null; has_key: boolean;
  editions: string[]; auto_update: boolean; frequency: string;
  last_update_at: string | null; last_error: string | null;
  dbs: GeoIPDb[]; all_editions: string[]; frequencies: string[];
}
export interface GeoIPConfigPatch {
  account_id?: string | null; license_key?: string | null;
  editions?: string[]; auto_update?: boolean; frequency?: string;
}
export async function getGeoipConfig(): Promise<GeoIPConfig> {
  const { data } = await apiClient.get<GeoIPConfig>("/api/v1/system/geoip");
  return data;
}
export async function setGeoipConfig(patch: GeoIPConfigPatch): Promise<GeoIPConfig> {
  const { data } = await apiClient.put<GeoIPConfig>("/api/v1/system/geoip", patch);
  return data;
}
export async function updateGeoipDbNow(): Promise<{ result: any; config: GeoIPConfig }> {
  const { data } = await apiClient.post("/api/v1/system/geoip/update");
  return data;
}

export async function listLocations(): Promise<Paginated<Location>> {
  const { data } = await apiClient.get<Paginated<Location>>("/api/v1/locations", {
    params: { page: 1, page_size: 200 },
  });
  return data;
}
export async function createLocation(payload: {
  name: string; address?: string | null; description?: string;
  latitude?: number | null; longitude?: number | null;
}): Promise<Location> {
  const { data } = await apiClient.post<Location>("/api/v1/locations", payload);
  return data;
}
export async function updateLocation(
  id: string,
  payload: Partial<{ name: string; address: string | null; description: string;
    latitude: number | null; longitude: number | null }>,
): Promise<Location> {
  const { data } = await apiClient.patch<Location>(`/api/v1/locations/${id}`, payload);
  return data;
}
export async function deleteLocation(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/locations/${id}`);
}

// Rack
export interface Rack {
  id: string; name: string; location_id: string | null;
  u_height: number; kind?: string; description: string | null;
  created_at: string; updated_at: string;
}
export async function listRacks(): Promise<Paginated<Rack>> {
  const { data } = await apiClient.get<Paginated<Rack>>("/api/v1/racks", {
    params: { page: 1, page_size: 500 },
  });
  return data;
}

// ─────────────────── bulk-delete helpers ───────────────────
export interface BulkDeleteResult {
  deleted: number;
  failed: number;
  errors: { id: string; error: string }[];
}
async function _bulk(url: string, ids: string[]): Promise<BulkDeleteResult> {
  const { data } = await apiClient.post<BulkDeleteResult>(url, { ids });
  return data;
}
export const bulkDeleteVLANs = (ids: string[]) => _bulk("/api/v1/vlans/bulk-delete", ids);
export const bulkDeleteVLANDomains = (ids: string[]) => _bulk("/api/v1/vlan-domains/bulk-delete", ids);
export const bulkDeleteVRFs = (ids: string[]) => _bulk("/api/v1/vrfs/bulk-delete", ids);
export const bulkDeleteLocations = (ids: string[]) => _bulk("/api/v1/locations/bulk-delete", ids);
export const bulkDeleteRacks = (ids: string[]) => _bulk("/api/v1/racks/bulk-delete", ids);

// ─────────────────── 機房詳情（交接包 physical-v1.2） ───────────────────
// 有效位置：裝置在機櫃裡就算機櫃的機房，沒入櫃才算裝置自己的；記錄不一致的列成位置衝突
export async function getLocation(id: string): Promise<Location> {
  return (await apiClient.get<Location>(`/api/v1/locations/${id}`)).data;
}
export interface LocationSummary {
  location_id: string; racks: number; ips: number; has_floor_plan: boolean;
  devices: { total: number; racked: number; unracked: number };
  power: { known_total_w: number; completeness: { known: number; included: number } | null; unknown_devices: number; partial: boolean };
  pending: { unracked: number; load_unknown: number; location_conflicts: number; rack_location_unset: number };
  rack_list: { id: string; name: string; devices: number; known_total_w: number; completeness: { known: number; included: number } | null }[];
}
export type LocationDeviceFilter = "all" | "racked" | "unracked" | "conflict" | "rack_location_unset";
export interface LocationDevice {
  id: string; name: string; type: string; status: "racked" | "unracked" | "conflict" | "rack_location_unset";
  rack_id: string | null; rack: string | null; recorded_location: string | null; counted_location: string | null;
  ips: { id: string; ip: string }[];
}
export interface LocationCabling {
  total: number; in_room: number; cross_room: number; unknown: number; truncated?: boolean;
  /** a / b：「裝置@埠」文字（匯出用）；a_device_id / a_device / a_port：畫面做成連結（看不到的裝置是 null） */
  items: { id: string; label: string | null; kind: "in_room" | "cross_room" | "unknown"; a: string | null; b: string | null;
           a_device_id: string | null; a_device: string | null; a_port: string | null;
           b_device_id: string | null; b_device: string | null; b_port: string | null; other_location: string | null }[];
  by_rack: { id: string; rack: string; cables: number }[];
}
export async function getLocationSummary(id: string): Promise<LocationSummary> {
  return (await apiClient.get<LocationSummary>(`/api/v1/locations/${id}/summary`)).data;
}
export type LocationDeviceSort = "name" | "rack" | "status" | "ips";
export async function getLocationDevices(id: string, params: { filter?: LocationDeviceFilter; q?: string; page?: number; page_size?: number;
                                                               sort?: LocationDeviceSort; order?: "asc" | "desc" }):
  Promise<{ total: number; items: LocationDevice[] }> {
  return (await apiClient.get(`/api/v1/locations/${id}/devices`, { params })).data;
}
export async function getLocationPower(id: string): Promise<any> {
  return (await apiClient.get(`/api/v1/locations/${id}/power-summary`)).data;
}
export async function getLocationCabling(id: string): Promise<LocationCabling> {
  return (await apiClient.get<LocationCabling>(`/api/v1/locations/${id}/cabling`)).data;
}
