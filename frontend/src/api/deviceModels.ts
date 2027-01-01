import { ref } from "vue";
import type { PlateModel } from "@/faceplate";
import { apiClient } from "@/api/client";
import { LONG_OP_TIMEOUT_MS } from "@/api/integrations";

export interface ModelPort { name: string; type: string; media?: string | null; label?: string | null; rear?: string | null }
export interface ModelPower { name: string; media?: string | null; label?: string | null; max_w?: number | null }
/** 插槽。`key` 在一個型號裡不重複，`position` 是連接埠名稱範本 {module} 的值，`height` 是全高 fh、半高 lp */
export interface ModelBay { key: string; name: string; kind: "pcie" | "ocp" | "boss" | "uplink" | "od" | "fd" | "mb" | "psu" | "other"; position?: string; side?: "front" | "rear"; height?: "fh" | "lp" }
/** shape（非機架式的外形）、blades（刀鋒槽數）只用來畫圖。bays 以前只存名稱 */
export interface ModelComponents { ports: ModelPort[]; power: ModelPower[]; outlets: ModelPower[]; shape?: string | null; bays?: (string | ModelBay)[] | null; blades?: number | null;
  /** 整台的規劃用電與來源：spec＝原廠寫的最大耗電、psu＝用電源額定估的 */
  watts?: number | null; watts_from?: "spec" | "psu" | null }

/** 型號庫的一筆。`components` 只有單筆查詢才有，清單只有數量 */
export interface LibraryEntry {
  slug: string; manufacturer: string; model: string; part_number: string | null;
  u_height: number; full_depth: boolean | null; airflow: string | null; weight_kg: number | null;
  ports: number; power: number; outlets: number; planning_w?: number | null;
  /** 規格沒列電源，`power` 是電源插槽的數量 */
  power_from_slots?: boolean;
  /** 站台已經加入時，是哪一筆 */
  model_id: string | null;
  components?: ModelComponents;
}
export interface LibraryQuery { q?: string; manufacturer?: string | null; u_height?: number | null; page?: number; limit?: number; sort?: string; desc?: boolean; /** 連完整規格一起回（縮圖用） */ full?: boolean }
export interface LibraryMaker { name: string; models: number; in_use: boolean }
export interface DeviceModel {
  id: string; manufacturer: string; model: string; part_number: string | null; library_slug: string | null;
  customized: boolean; device_type: string | null; u_height: number; full_depth: boolean | null; airflow: string | null;
  weight_kg: number | null; planning_w: number | null; components: ModelComponents;
  has_front_image: boolean; has_rear_image: boolean; notes: string | null; device_count: number; updated_at: string | null;
}
export interface LibraryStatus {
  installed: boolean; models: number; manufacturers: number;
  modules: number; commit: string | null; commit_date: string | null; auto_update: boolean; pending: number;
  checked_at: string | null; last_ok_at: string | null; updated_at: string | null; error: string | null;
  project_url: string; license: string;
  /** jt-ipam 自己補的型號有幾個 */
  extra?: number;
  /** 自動審核沒過、保留原本資料的（最多列 300 個）與總數；kept 是上游一次刪掉一大批、我們先留著的數量 */
  held?: HeldModel[]; held_count?: number; kept?: number;
  /** 第二個來源：jt-ipam 自己補的型號 */
  own_url?: string; own_repo?: string; own_date?: string | null; own_error?: string | null;
}
export type HeldCode = "height" | "ports" | "power" | "outlets" | "bays" | "weight" | "watts" | "correction";
export interface HeldModel {
  slug: string; manufacturer: string; model: string; new: boolean;
  reasons: { code: HeldCode; old: number | null; new: number | null }[];
}
export interface LibraryUpdateResult {
  status: "updated" | "up_to_date" | "disabled" | "error"; models: number; changed?: number; removed?: number; pending?: number; held?: number; kept?: number; error?: string;
}
export interface Suggestion {
  device_id: string; device: string; vendor: string | null; current_model: string | null; u_size: number | null; in_rack: boolean;
  slug: string; manufacturer: string; model: string; part_number: string | null; u_height: number; match: "exact" | "similar";
}
export interface ApplyPlan {
  fields: Record<string, [unknown, unknown]>; u_differs: [number, number] | null;
  ports: string[]; power: string[]; network_ports_skipped: boolean; power_skipped: boolean; power_from_slots: boolean; components_need_admin: boolean;
}
export interface ApplyError { device_id: string; device: string | null; code: string; params: Record<string, unknown> }

const API = "/api/v1/device-models";

/** 要畫圖或看尺寸的型號：先把那個廠牌的描述載入（打包後依廠牌分檔）。載入失敗就照規格自動排 */
async function drawable<T extends { manufacturer: string } | null>(m: T): Promise<T> {
  if (m) try { await (await import("@/faceplate")).loadPlates(m.manufacturer); } catch { /* 斷線：照規格自動排 */ }
  return m;
}

/** 沒給關鍵字就是瀏覽：照廠牌、型號排 */
export async function browseLibrary(params: LibraryQuery): Promise<{ items: LibraryEntry[]; total: number }> {
  return (await apiClient.get(`${API}/library`, { params })).data;
}
export async function listLibraryMakers(): Promise<LibraryMaker[]> {
  return (await apiClient.get(`${API}/library/manufacturers`)).data.items;
}
export async function getLibraryEntry(slug: string): Promise<LibraryEntry> {
  return drawable((await apiClient.get<LibraryEntry>(`${API}/library/entry/${encodeURIComponent(slug)}`)).data);
}
/** 型號庫的規格，拿來畫圖或看尺寸；查不到回 null */
export async function libraryPlate(slug: string): Promise<PlateModel | null> {
  try { const e = await getLibraryEntry(slug); return { ...e, components: e.components! }; } catch { return null; }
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

/** 零食包：上傳的圖印到包裝上（皺摺、封口、亮面）。其他型號原樣回傳 */
async function wrapped(id: string, side: "front" | "rear", photo: Blob): Promise<Blob> {
  const m = await cachedDeviceModel(id), kind = m && (await import("@/faceplate")).bagOf(m);
  return (kind && (await (await import("@/faceplate/bag")).printOnBag(photo, kind, side === "rear"))) || photo;
}
/** 換掉或移除型號的圖，並丟掉畫面上記著的舊圖與舊規格 */
export async function changeModelImage(id: string, side: "front" | "rear", file: File | null): Promise<void> {
  if (file) await uploadModelImage(id, side, file); else await deleteModelImage(id, side);
  forgetModelImage(id); forgetDeviceModel(id);
}

/** 照片要帶登入權杖才拿得到，不能直接當 <img src>。同一張只抓一次；換照片後用 forgetModelImage 丟掉舊的 */
const images = new Map<string, Promise<string | null>>();
export function modelImageUrl(id: string, side: "front" | "rear"): Promise<string | null> {
  const key = `${id}/${side}`;
  let p = images.get(key);
  if (!p) {
    p = apiClient.get<Blob>(`${API}/${id}/image/${side}`, { responseType: "blob" })
      .then(async (r) => URL.createObjectURL(await wrapped(id, side, r.data))).catch(() => { images.delete(key); return null; });
    images.set(key, p);
  }
  return p;
}
/** 換過圖就加一：畫面上正在顯示的照片（ModelPhoto）跟著重抓。同一面換第二張時型號的更新時間不會變，不能只看它 */
export const imageRevision = ref(0);
export function forgetModelImage(id: string): void {
  imageRevision.value++;
  for (const side of ["front", "rear"]) {
    const p = images.get(`${id}/${side}`);
    images.delete(`${id}/${side}`);
    void p?.then((u) => { if (u) URL.revokeObjectURL(u); });
  }
}

/** 同一時間要的型號併成一個請求：一整排機櫃有上百種型號，一種一個請求會被頻率限制（429）擋下，圖就少了一大半 */
const BATCH = 100;
type Asked = Map<string, { ok: (m: DeviceModel | null) => void; fail: (e: unknown) => void }>;
let queue: Asked | null = null;
function readModel(id: string): Promise<DeviceModel | null> {
  return new Promise((ok, fail) => {
    if (!queue) {
      const mine: Asked = new Map();
      queue = mine;
      setTimeout(() => {
        queue = null;
        const all = [...mine.keys()];
        for (let i = 0; i < all.length; i += BATCH) {
          const ids = all.slice(i, i + BATCH);
          apiClient.get<{ items: DeviceModel[] }>(`${API}/by-ids`, { params: { ids } }).then(({ data }) => {
            const got = new Map(data.items.map((m) => [m.id, m]));
            for (const one of ids) mine.get(one)!.ok(got.get(one) ?? null);
          }).catch((e) => { for (const one of ids) mine.get(one)!.fail(e); });
        }
      }, 0);
    }
    queue.set(id, { ok, fail });
  });
}
/** 機櫃圖要畫設備圖：同一個型號只讀一次。改過規格後用 forgetDeviceModel 丟掉舊的 */
const models = new Map<string, Promise<DeviceModel | null>>();
export function cachedDeviceModel(id: string): Promise<DeviceModel | null> {
  let p = models.get(id);
  if (!p) models.set(id, p = readModel(id).then(drawable<DeviceModel | null>).catch(() => { models.delete(id); return null; }));
  return p;
}
export function forgetDeviceModel(id: string): void { models.delete(id); }
