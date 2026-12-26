import { apiClient } from "@/api/client";
import { LONG_OP_TIMEOUT_MS } from "@/api/integrations";

export interface ModelPort { name: string; type: string; media?: string | null; label?: string | null; rear?: string | null }
export interface ModelPower { name: string; media?: string | null; label?: string | null; max_w?: number | null }
/** shape（非機架式的外形）、bays（插槽名稱）、blades（刀鋒槽數）只用來畫圖 */
export interface ModelComponents { ports: ModelPort[]; power: ModelPower[]; outlets: ModelPower[]; shape?: string | null; bays?: string[] | null; blades?: number | null }

/** 型號庫的一筆。`components` 只有單筆查詢才有，清單只有數量 */
export interface LibraryEntry {
  slug: string; manufacturer: string; model: string; part_number: string | null;
  u_height: number; full_depth: boolean | null; airflow: string | null; weight_kg: number | null;
  ports: number; power: number; outlets: number;
  /** 站台已經加入時，是哪一筆 */
  model_id: string | null;
  components?: ModelComponents;
}
export interface LibraryQuery { q?: string; manufacturer?: string | null; u_height?: number | null; page?: number; limit?: number; sort?: string; desc?: boolean }
export interface LibraryMaker { name: string; models: number; in_use: boolean }
export interface DeviceModel {
  id: string; manufacturer: string; model: string; part_number: string | null; library_slug: string | null;
  customized: boolean; device_type: string | null; u_height: number; full_depth: boolean | null; airflow: string | null;
  weight_kg: number | null; planning_w: number | null; components: ModelComponents;
  has_front_image: boolean; has_rear_image: boolean; notes: string | null; device_count: number; updated_at: string | null;
}
export interface LibraryStatus {
  installed: boolean; models: number; manufacturers: number;
  commit: string | null; commit_date: string | null; auto_update: boolean; pending: number;
  checked_at: string | null; last_ok_at: string | null; updated_at: string | null; error: string | null;
  project_url: string; license: string;
  /** jt-ipam 自己補的型號有幾個 */
  extra?: number;
}
export interface LibraryUpdateResult {
  status: "updated" | "up_to_date" | "disabled" | "error"; models: number; changed?: number; removed?: number; pending?: number; error?: string;
}
export interface Suggestion {
  device_id: string; device: string; vendor: string | null; current_model: string | null; u_size: number | null; in_rack: boolean;
  slug: string; manufacturer: string; model: string; part_number: string | null; u_height: number; match: "exact" | "similar";
}
export interface ApplyPlan {
  fields: Record<string, [unknown, unknown]>; u_differs: [number, number] | null;
  ports: string[]; power: string[]; network_ports_skipped: boolean; power_skipped: boolean; components_need_admin: boolean;
}
export interface ApplyError { device_id: string; device: string | null; code: string; params: Record<string, unknown> }

const API = "/api/v1/device-models";

/** 沒給關鍵字就是瀏覽：照廠牌、型號排 */
export async function browseLibrary(params: LibraryQuery): Promise<{ items: LibraryEntry[]; total: number }> {
  return (await apiClient.get(`${API}/library`, { params })).data;
}
export async function listLibraryMakers(): Promise<LibraryMaker[]> {
  return (await apiClient.get(`${API}/library/manufacturers`)).data.items;
}
export async function getLibraryEntry(slug: string): Promise<LibraryEntry> {
  return (await apiClient.get(`${API}/library/entry/${encodeURIComponent(slug)}`)).data;
}
export async function getLibraryStatus(): Promise<LibraryStatus> {
  return (await apiClient.get(`${API}/library/status`)).data;
}
export async function updateLibrary(): Promise<{ result: LibraryUpdateResult; status: LibraryStatus }> {
  return (await apiClient.post(`${API}/library/update`, null, { timeout: LONG_OP_TIMEOUT_MS })).data;
}
export async function setLibraryAutoUpdate(auto_update: boolean): Promise<LibraryStatus> {
  return (await apiClient.put(`${API}/library/settings`, { auto_update })).data;
}
export async function listDeviceModels(q = "", page = 1, pageSize = 500): Promise<{ items: DeviceModel[]; total: number }> {
  return (await apiClient.get(API, { params: { q, page, page_size: pageSize } })).data;
}
export async function getDeviceModel(id: string): Promise<DeviceModel> {
  return (await apiClient.get(`${API}/${id}`)).data;
}
export async function createDeviceModel(body: Record<string, unknown>): Promise<DeviceModel> {
  return (await apiClient.post(API, body)).data;
}
export async function updateDeviceModel(id: string, body: Record<string, unknown>): Promise<DeviceModel> {
  return (await apiClient.patch(`${API}/${id}`, body)).data;
}
export async function resetDeviceModel(id: string): Promise<DeviceModel> {
  return (await apiClient.post(`${API}/${id}/reset`)).data;
}
export async function deleteDeviceModel(id: string): Promise<void> {
  await apiClient.delete(`${API}/${id}`);
}
/** 選用型號庫的型號（站台已經有就回現有的） */
export async function useLibraryModel(slug: string): Promise<DeviceModel> {
  return (await apiClient.post(`${API}/from-library`, { slug })).data;
}
export async function applyDeviceModel(deviceId: string, body: Record<string, unknown>): Promise<ApplyPlan> {
  return (await apiClient.post(`/api/v1/devices/${deviceId}/apply-model`, body)).data;
}
export async function listSuggestions(): Promise<Suggestion[]> {
  return (await apiClient.get(`${API}/suggestions`)).data.items;
}
export async function applySuggestions(items: { device_id: string; slug: string }[]): Promise<{ applied: number; errors: ApplyError[] }> {
  return (await apiClient.post(`${API}/suggestions/apply`, { items }, { timeout: LONG_OP_TIMEOUT_MS })).data;
}
export async function uploadModelImage(id: string, side: "front" | "rear", file: File): Promise<DeviceModel> {
  const form = new FormData();
  form.append("file", file);
  return (await apiClient.post(`${API}/${id}/image/${side}`, form, { headers: { "Content-Type": "multipart/form-data" } })).data;
}
export async function deleteModelImage(id: string, side: "front" | "rear"): Promise<void> {
  await apiClient.delete(`${API}/${id}/image/${side}`);
}

/** 從各整合回報的硬體資料找型號（只查不寫）。`seen`：各來源的原文，對不到時拿來說明看到了什麼 */
export type DetectSource = "ocs" | "librenms" | "snmp" | "typed";
export interface DetectFrom { device_id?: string; ip_id?: string; vendor?: string; model?: string }
export interface DetectResult {
  items: { entry: LibraryEntry; source: DetectSource; text: string; match: "exact" | "similar" }[];
  seen: { source: DetectSource; text: string }[];
}
export async function detectDeviceModel(from: DetectFrom): Promise<DetectResult> {
  const params = Object.fromEntries(Object.entries(from).filter(([, v]) => v));
  return (await apiClient.get(`${API}/detect`, { params })).data;
}

/** 照片要帶登入權杖才拿得到，不能直接當 <img src>。同一張只抓一次；換照片後用 forgetModelImage 丟掉舊的 */
const images = new Map<string, Promise<string | null>>();
export function modelImageUrl(id: string, side: "front" | "rear"): Promise<string | null> {
  const key = `${id}/${side}`;
  let p = images.get(key);
  if (!p) {
    p = apiClient.get<Blob>(`${API}/${id}/image/${side}`, { responseType: "blob" })
      .then((r) => URL.createObjectURL(r.data)).catch(() => { images.delete(key); return null; });
    images.set(key, p);
  }
  return p;
}
export function forgetModelImage(id: string): void {
  for (const side of ["front", "rear"]) {
    const p = images.get(`${id}/${side}`);
    images.delete(`${id}/${side}`);
    void p?.then((u) => { if (u) URL.revokeObjectURL(u); });
  }
}

/** 機櫃圖要畫設備圖：同一個型號只讀一次。改過規格後用 forgetDeviceModel 丟掉舊的 */
const models = new Map<string, Promise<DeviceModel | null>>();
export function cachedDeviceModel(id: string): Promise<DeviceModel | null> {
  let p = models.get(id);
  if (!p) models.set(id, p = getDeviceModel(id).catch(() => { models.delete(id); return null; }));
  return p;
}
export function forgetDeviceModel(id: string): void { models.delete(id); }
