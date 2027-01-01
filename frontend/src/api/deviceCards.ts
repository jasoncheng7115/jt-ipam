/** 裝置上的擴充卡：看插槽、安裝、拆下、更換、換槽、埠對應。`dry_run` 只回會發生什麼 */
import { apiClient } from "@/api/client";
import type { BoardPart } from "@/faceplate/board";

/** od、fd：5.25 吋、3.5 吋外接槽，裝磁碟抽取架；mb：機殼上主機板背板的開口 */
export type BayKind = "pcie" | "ocp" | "boss" | "uplink" | "od" | "fd" | "mb";
export const isDriveBay = (kind?: BayKind | null): boolean => kind === "od" || kind === "fd";
export interface CardPortSpec { name: string; type?: string | null; media?: string | null }
export interface CardModel {
  id: string | null; manufacturer: string; model: string; part_number: string | null; kind: BayKind; height: "fh" | "lp" | null;
  ports: CardPortSpec[]; customized: boolean; description: string | null;
  /** 抽取架裝什麼（`6x2.5`、`ODD`；null＝面板上看不到）與占連續幾槽 */
  drives: string | null; span: number;
  /** 選卡清單才有：站台裝了幾張、內建卡的代號、型號庫的代號 */
  /** 主機板的背板：零件與位置；`group` 是內建範本的用途 */
  panel?: BoardPart[] | null; group?: string;
  used?: number; builtin?: string; library?: string;
  /** 哪一類的卡（顯示卡、RJ45…）；外接槽的配件沒有 */
  type?: CardType;
}
export interface CardCable { id: string; label: string | null; status: string; far: string | null }
export interface CardPort { id: string; no: number; name: string; type: string; mac_address: string | null; origin: string | null; cables: CardCable[] }
export interface InstalledCard { id: string; serial: string | null; notes: string | null; card: CardModel; ports: CardPort[] }
export interface DeviceBay {
  key: string; name: string; label: string; kind: BayKind; side: "front" | "rear" | null; height: "fh" | "lp" | null; position: string | null;
  /** 型號已經沒有這個槽，但卡還記著 */
  missing: boolean; card: InstalledCard | null;
  /** 被前一槽的抽取架蓋住：那個抽取架的名稱；`room` 是從這一槽起連續空著幾槽（自己這一槽裝著的不算擋路） */
  covered_by: string | null; room: number;
}
/** `span`：PCIe 卡實際占幾槽，沒給就照卡片的規格 */
export type CardSource = ({ card_model_id: string } | { library: string } | { builtin: string }) & { span?: number } | { custom: { ports: number; media: string; height?: "fh" | "lp" | null } } | { custom: { drives: number; size: string; span?: number } } | { custom: { name: string; panel: BoardPart[] } };
export interface ExistingPort { id: string; name: string; mac_address: string | null; origin: string | null; cabled: boolean }
export interface CardPlan {
  card_id?: string; slot: string; card: CardModel;
  ports: { no: number; name: string; default_name?: string; type: string; media?: string | null; action: "create" | "map" | "keep"; port_id: string | null }[];
  released: { port_id: string; name: string; action: "delete" | "unlink"; reason: "cable" | "peer" | "integration" | "existing" | null; cables: CardCable[] }[];
  cables_deleted: CardCable[]; renamed: { port_id: string; from: string; to: string }[]; name_kept: string[]; connector_changed: string[];
  existing?: ExistingPort[]; mac_hints?: ExistingPort[][];
}
export interface PortPick { no: number; port_id: string | null }

const at = (deviceId: string, cardId?: string, act?: string) => `/api/v1/devices/${deviceId}/cards${cardId ? `/${cardId}` : ""}${act ? `/${act}` : ""}`;

export async function listDeviceCards(deviceId: string): Promise<{ device_model_id: string | null; bays: DeviceBay[] }> {
  return (await apiClient.get(at(deviceId))).data;
}
export async function installCard(deviceId: string, body: { bay_key: string; card: CardSource; serial?: string | null; notes?: string | null; ports?: PortPick[]; dry_run?: boolean }): Promise<CardPlan> {
  return (await apiClient.post(at(deviceId), body)).data;
}
export async function replaceCard(deviceId: string, cardId: string, body: { card: CardSource; serial?: string | null; notes?: string | null; delete_cables?: boolean; dry_run?: boolean }): Promise<CardPlan> {
  return (await apiClient.post(at(deviceId, cardId, "replace"), body)).data;
}
export async function removeCard(deviceId: string, cardId: string, body: { delete_cables?: boolean; dry_run?: boolean }): Promise<CardPlan> {
  return (await apiClient.post(at(deviceId, cardId, "remove"), body)).data;
}
export async function moveCard(deviceId: string, cardId: string, body: { bay_key: string; dry_run?: boolean }): Promise<CardPlan> {
  return (await apiClient.post(at(deviceId, cardId, "move"), body)).data;
}
export async function mapCardPorts(deviceId: string, cardId: string, body: { ports: PortPick[]; delete_cables?: boolean; dry_run?: boolean }): Promise<CardPlan> {
  return (await apiClient.put(at(deviceId, cardId, "ports"), body)).data;
}
export async function updateCard(deviceId: string, cardId: string, body: { serial?: string | null; notes?: string | null }): Promise<void> {
  await apiClient.patch(at(deviceId, cardId), body);
}
export async function pickCards(kind: BayKind, q = "", page = 1, limit = 30, type?: CardType | null): Promise<{ used: CardModel[]; builtin: CardModel[]; library: { total: number; types: CardType[]; items: CardModel[] } }> {
  return (await apiClient.get("/api/v1/card-models", { params: { kind, q, page, limit, ...(type ? { type } : {}) } })).data;
}
/** 內建主機板的排列，一次最多 100 片（網址太長，呼叫端一次給 60 片）：清單只有名稱，捲到哪裡才拿哪裡的 */
export async function boardPanels(keys: string[]): Promise<Record<string, BoardPart[]>> {
  return (await apiClient.get("/api/v1/card-models/boards", { params: { key: keys }, paramsSerializer: { indexes: null } })).data.panels;
}
export type CardType = "rj45" | "sfp" | "qsfp" | "fc" | "sas" | "boot" | "gpu" | "other" | "d25" | "d35" | "dm2" | "de3" | "odd" | "panel" | "bracket";
export interface CardFit { total: number; types: { type: CardType; n: number; speeds: string[] }[] }
const fits = new Map<string, Promise<CardFit>>();
/** 裝得進這種插槽的卡各類型幾種。同一種插槽只問一次；站台新增自訂卡之後要 `forgetCardFit()` */
export function cardsThatFit(kind: BayKind, height: "fh" | "lp" | null, room = 1): Promise<CardFit> {
  const drive = isDriveBay(kind) && room > 0, key = `${kind}:${height ?? ""}:${drive ? room : ""}`, had = fits.get(key);
  if (had) return had;
  const r = apiClient.get("/api/v1/card-models/summary", { params: { kind, ...(height ? { height } : {}), ...(drive ? { room } : {}) } }).then((x) => x.data as CardFit);
  fits.set(key, r);
  r.catch(() => fits.delete(key));
  return r;
}
export const forgetCardFit = () => fits.clear();
