import { apiClient } from "@/api/client";
import type { BoardPart } from "@/faceplate/board";
import type { RackGroupInfo } from "@/utils/rackGroups";
import type { FloorObjectType } from "@/utils/floorplan";
import type { RackStat } from "@/utils/floorStyle";
import type { SideMount, TopMount } from "@/utils/sideMount";

/** 機架型態。以 U 計：rack / industrial / lackrack；其餘以「層」計。desk（辦公桌）固定兩層：1＝桌下、2＝桌面。 */
export type RackKind = "rack" | "industrial" | "shelf" | "wire_shelf" | "wood_shelf"
  | "angle_shelf" | "kallax" | "lackrack" | "desk";
/** 表面顏色（各型態可用的見 utils/rackFinish.ts） */
export type RackFinish = "gray" | "black" | "white" | "galvanized" | "black_brown" | "oak" | "brown"
  | `${"light" | "walnut" | "white" | "black"}_${"white" | "black" | "gray"}`;
/** 辦公桌的桌腳：固定或升降；null＝固定 */
export type RackLegType = "fixed" | "adjustable";

export interface RackDeviceSlot {
  rack_slot?: number;
  rack_slot_span?: number;
  device_id: string;
  name: string;
  type: string;
  vendor: string | null;
  model: string | null;
  u_position: number;
  u_size: number;
  primary_ip: string | null;
  rack_face?: "front" | "rear" | null;
  rack_side?: "full" | "left" | "right";
  /** 裝置群組（堆疊／HA／叢集）：機櫃圖用同色括線把同組成員框起來 */
  group?: RackGroupInfo | null;
  /** 層架同一層裡的上下位置：由層板往上，一層 60 格 */
  rack_vslot?: number; rack_vslot_span?: number;
  /** 有沒有裝機架耳（安裝托架） */
  rack_ears?: boolean;
  /** 桌上型設備立起來擺：圖轉 90 度 */
  on_edge?: boolean;
  /** 可拆的前蓋板：null＝照型號預設 */
  front_bezel?: boolean | null; front_layout?: string | null; rear_layout?: string | null;
  /** 連了型號：full_depth＝機身整櫃深；front / rear＝這一面有沒有上傳照片 */
  photo?: { id: string; full_depth?: boolean | null; front: boolean; rear: boolean; /** 選用的裝置型號（廠牌 型號） */ name?: string } | null;
  /** 裝了哪些擴充卡 */
  cards?: { id: string; bay_key: string; kind: string; height: string | null; name: string; ports: { type: string | null; media: string | null }[]; /** 磁碟抽取架 */ drives?: string | null; span?: number; /** 主機板的背板 */ panel?: BoardPart[] | null }[];
}

/** 直立裝在側邊走線空間的裝置（長條 PDU）：不佔 U 位 */
export interface RackSideDevice extends SideMount {
  device_id: string; name: string; type: string; vendor: string | null; model: string | null; primary_ip: string | null; photo?: RackDeviceSlot["photo"];
}

export interface RackTopDevice extends Omit<TopMount, "rack_face"> {
  device_id: string; name: string; type: string; vendor: string | null; model: string | null; primary_ip: string | null; rack_face: "front" | "rear"; photo?: RackDeviceSlot["photo"];
}

export interface RackReservationSlot {
  id: string; name: string; u_position: number; u_size: number;
  /** null＝前後都留 */
  rack_face: "front" | "rear" | null; expires_at: string | null; planning_w: number | null;
}

export interface RackDiagram {
  rack_id: string;
  name: string;
  u_height: number;
  location_id: string | null;
  numbering?: "top-down" | "bottom-up";
  face?: "front" | "rear";
  /** 對外公開這個機櫃的示意圖（給別的系統用 <img> 嵌入）。預設關 */
  expose_svg?: boolean;
  /** issue #30：rack＝標準機櫃（列＝U）、shelf＝層架（列＝層） */
  kind?: RackKind;
  /** 表面顏色（沒有顏色選項的型態是 null） */
  finish?: RackFinish | null;
  /** 辦公桌的桌腳（其他型態是 null） */
  leg_type?: RackLegType | null;
  /** 辦公桌有沒有輪子 */
  casters?: boolean | null;
  /** 後端依機櫃實體尺寸算好的繪製大小（層架非標準寬/層高才畫得對） */
  render_width_px?: number;
  render_row_px?: number;
  /** 每一層的高度 px，由第 1 層起算 */
  render_row_px_list?: number[];
  /** 每一列**底下**那片板的厚度 px，由上往下（畫面順序，含開放頂端那一列）。
   *  KALLAX 的外框比內隔板厚、LackRack 疊幾張就有幾片桌面；其他型態是均一值。 */
  render_board_px_list?: number[];
  /** 最上面那一列之上的厚度 px（LackRack 的桌面） */
  render_top_px?: number;
  /** KALLAX 有幾欄、直的內隔板多寬 px */
  render_cols?: number;
  render_divider_px?: number;
  devices: RackDeviceSlot[];
  side_devices?: RackSideDevice[];
  /** 放在機櫃頂端的裝置 */
  top_devices?: RackTopDevice[];
  conflicts: Record<string, unknown>[];
  /** 還沒過期的預留 */
  reservations?: RackReservationSlot[];
}

export async function getRackDiagram(id: string): Promise<RackDiagram> {
  const { data } = await apiClient.get<RackDiagram>(`/api/v1/racks/${id}/diagram`);
  return data;
}

// ─────────────────── 機房平面圖 ───────────────────
export interface Rack {
  id: string;
  name: string;
  u_height: number;
  kind?: RackKind;
  finish?: RackFinish | null;
  leg_type?: RackLegType | null;
  /** 辦公桌有沒有輪子 */
  casters?: boolean | null;
  width_mm: number | null;
  row_height_mm?: number | null;
  /** 逐層高度（mm），由第 1 層起算；null＝整台用 row_height_mm */
  level_heights?: number[] | null;
  board_mm?: number | null;
  floor_mm?: number | null;
  depth_mm: number | null;
  location_id: string | null;
  location_name?: string | null;
  description: string | null;
  seq?: number | null;
  device_count?: number;
  numbering?: "top-down" | "bottom-up";
  face?: "front" | "rear";
  /** 對外公開這個機櫃的示意圖（給別的系統用 <img> 嵌入）。預設關 */
  expose_svg?: boolean;
  pos_x: number | null;
  pos_y: number | null;
  pos_rot: number;
  pos_w: number | null;
  pos_h: number | null;
}

export async function listRacksByLocation(locationId: string): Promise<Rack[]> {
  const { data } = await apiClient.get<{ items: Rack[] }>("/api/v1/racks", {
    params: { location_id: locationId, page: 1, page_size: 500 },
  });
  return data.items;
}

/** 取機房平面圖底圖（需授權）→ 原檔與顯示用的 object URL，呼叫端用完要 revokeObjectURL。 */
export async function getFloorplanImage(locationId: string): Promise<{ blob: Blob; url: string }> {
  const { data } = await apiClient.get<Blob>(
    `/api/v1/locations/${locationId}/floorplan`, { responseType: "blob" },
  );
  return { blob: data, url: URL.createObjectURL(data) };
}
export async function getFloorplanObjectURL(locationId: string): Promise<string> {
  return (await getFloorplanImage(locationId)).url;
}

export async function uploadFloorplan(locationId: string, file: File): Promise<void> {
  const form = new FormData();
  form.append("file", file);
  await apiClient.post(`/api/v1/locations/${locationId}/floorplan`, form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
}

export async function deleteFloorplan(locationId: string): Promise<void> {
  await apiClient.delete(`/api/v1/locations/${locationId}/floorplan`);
}

export async function setRackPositions(
  locationId: string,
  positions: { id: string; pos_x: number; pos_y: number; pos_rot: number; pos_w?: number | null; pos_h?: number | null }[],
  revision?: string | null,
): Promise<{ updated: number; revision?: string }> {
  // revision：載入時拿到的版本；別人剛存過會回 409 floorplan_conflict，不會靜靜蓋掉
  const { data } = await apiClient.put<{ updated: number; revision?: string }>(
    `/api/v1/locations/${locationId}/rack-positions`, { positions, ...(revision ? { revision } : {}) },
  );
  return data;
}

/** 房間物件：x / y 中心、w / h 轉正時的寬深，都是 0..1（相對房間或底圖） */
export interface FloorObject {
  id: string; type: FloorObjectType; x: number; y: number; w: number; h: number; rot: number; label: string | null; flip?: boolean;
}
export interface FloorLayout {
  /** 版本：機櫃座標、房間、物件與底圖算出來的，存檔時帶回去 */
  revision: string;
  /** 房間大小（mm）；null＝還沒設定 */
  room: { width_mm: number; depth_mm: number } | null;
  objects: FloorObject[]; plan_opacity: number | null; has_floor_plan: boolean;
}
export async function getFloorLayout(locationId: string): Promise<FloorLayout> {
  return (await apiClient.get<FloorLayout>(`/api/v1/locations/${locationId}/layout`)).data;
}
/** 整份平面配置一起存（positions 是完整擺放狀態，沒列到的機櫃會變回未擺放）；別人剛存過回 409 floorplan_conflict */
export async function saveFloorLayout(locationId: string, body: {
  positions: { id: string; pos_x: number; pos_y: number; pos_rot: number; pos_w: number | null; pos_h: number | null }[];
  room: FloorLayout["room"]; objects: FloorObject[]; plan_opacity: number | null; revision: string | null;
}): Promise<{ updated: number; revision: string }> {
  return (await apiClient.put<{ updated: number; revision: string }>(`/api/v1/locations/${locationId}/rack-positions`, body)).data;
}
/** 每個機櫃的使用率、電力、離線與異常（平面圖上色與摘要用） */
export async function getFloorStats(locationId: string): Promise<{ racks: RackStat[]; alerts_visible: boolean }> {
  return (await apiClient.get<{ racks: RackStat[]; alerts_visible: boolean }>(`/api/v1/locations/${locationId}/floor-stats`)).data;
}


// ─────────────────── 對外嵌入設定（admin）───────────────────
export interface RackEmbedConfig {
  enabled: boolean;
  /** 權杖不再隨設定回傳：按「顯示」才另外取（後端留稽核） */
  token_set: boolean;
  token_expires_at: string | null;
}

export async function getRackEmbedConfig(): Promise<RackEmbedConfig> {
  const { data } = await apiClient.get<RackEmbedConfig>("/api/v1/system/rack-embed");
  return data;
}

/** 取嵌入權杖明文（組 <img> 網址用）；每次呼叫後端都留稽核。 */
export async function revealRackEmbedToken(): Promise<string> {
  const { data } = await apiClient.get<{ token: string }>("/api/v1/system/rack-embed/token");
  return data.token;
}

export async function setRackEmbedConfig(
  enabled: boolean, regenerate_token = false, token_days = 365,
): Promise<RackEmbedConfig> {
  const { data } = await apiClient.put<RackEmbedConfig>(
    "/api/v1/system/rack-embed", { enabled, regenerate_token, token_days },
  );
  return data;
}

/** 給外部系統嵌入的完整網址（含 token）。注意：這串等同一把鑰匙，別貼到公開的地方。 */
export function rackEmbedUrl(rackId: string, token: string): string {
  const base = window.location.origin;
  return `${base}/api/v1/racks/${rackId}/embed.svg?token=${encodeURIComponent(token)}`;
}

// ─────────────────── 層數調整（插入／刪除一層，裝置整批移位） ───────────────────
export interface RackLevelMove { device_id: string; name: string; u_size: number; from: number; to: number }
export interface RackLevelBlocker { device_id: string; name: string; u_position: number; u_size: number; reason: string }
export interface RackLevelPlan {
  op: "insert" | "remove";
  at: number;
  rack_id: string;
  old_height: number;
  new_height: number;
  moves: RackLevelMove[];
  blockers: RackLevelBlocker[];
  /** 照著送回來就能還原（插入與刪除互為反操作） */
  undo: { op: "insert" | "remove"; at: number; height_mm: number | null } | null;
}

/** `dryRun` 只算不做：預覽與實際執行走後端同一段程式，所以預覽看到什麼就會發生什麼。 */
export async function rackLevelOp(
  rackId: string,
  body: { op: "insert" | "remove"; at: number; height_mm?: number | null; dry_run?: boolean },
): Promise<RackLevelPlan> {
  const { data } = await apiClient.post<RackLevelPlan>(`/api/v1/racks/${rackId}/levels`, body);
  return data;
}
