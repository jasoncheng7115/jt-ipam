import { apiClient } from "@/api/client";

export interface CytoscapeNode {
  data: {
    id: string;
    label: string;
    type: string;
    vendor?: string | null;
    model?: string | null;
    rack_id?: string | null;
    location_id?: string | null;
  };
}

export interface CytoscapeEdge {
  data: {
    id: string;
    source: string;
    target: string;
    label?: string;
    // l2 = FDB 存取層（機器 ↔ 交換器埠）、l2_uplink = 交換器之間的骨幹
    kind: "cable" | "wireless" | "vpn" | "l3" | "l2" | "l2_uplink" | "vm_host";
    /** 這條線是誰說的：人為登記 / 第三方監控 / 被動學到 / 我們自己推的 */
    evidence?: "asserted" | "monitored" | "learned" | "inferred";
    type?: string;
    color?: string | null;
    status?: string;
    distance_m?: number | null;
    ssid?: string | null;
  };
}

export interface TopologyData {
  nodes: CytoscapeNode[];
  edges: CytoscapeEdge[];
  /** 裝置太多（超過後端上限）時不建圖，只回這個：畫面請使用者先用子網路篩選 */
  too_large?: { devices: number; limit: number };
  /** 只被授權部分物件的帳號：只畫看得到的裝置與子網路；hidden_layers 是沒畫的圖層（vpn、vms） */
  scope?: "limited";
  hidden_layers?: string[];
  /** 這個站台有沒有 Cloudflare Tunnel（圖層沒勾也會回；受限帳號沒有這個欄位） */
  has_tunnels?: boolean;
}

export async function getTopology(params: {
  locationId?: string;
  subnetIds?: string[];
  includeWireless?: boolean;
  includeVpn?: boolean;
  includeL3?: boolean;
  includeFdb?: boolean;
  includeVms?: boolean;
  includeTunnels?: boolean;
  onlineOnly?: boolean;
} = {}): Promise<TopologyData> {
  const { data } = await apiClient.get<TopologyData>("/api/v1/topology", {
    params: {
      location_id: params.locationId,
      subnet_id: params.subnetIds && params.subnetIds.length ? params.subnetIds : undefined,
      include_wireless: params.includeWireless ?? true,
      include_vpn: params.includeVpn ?? true,
      include_l3: params.includeL3 ?? true,
      include_fdb: params.includeFdb ?? true,
      include_vms: params.includeVms ?? false,
      include_tunnels: params.includeTunnels ?? false,
      online_only: params.onlineOnly ?? false,
    },
    paramsSerializer: { indexes: null },  // subnet_id 重複 key
  });
  return data;
}

// ── 儲存的版面（個人與全站；客戶 2026-12-16）──
export type TopologyView = "l3" | "l2" | "switch" | "auto";
export type Positions = Record<string, [number, number]>;

export interface TopologyLayoutItem {
  id: string;
  name: string;
  view: TopologyView;
  /** 全站版面（大家看得到，只有管理員能改） */
  shared: boolean;
  mine: boolean;
  can_edit: boolean;
  updated_by: string | null;
  updated_at: string | null;
  node_count: number;
  positions?: Positions;
}

export interface TopologyLayoutList {
  items: TopologyLayoutItem[];
  my_default: string | null;
  site_default: string | null;
  /** 開頁面時會套用的：自己的預設，沒有才用全站的 */
  effective: string | null;
}

const LAYOUTS = "/api/v1/topology/layouts";

export async function listTopologyLayouts(view: TopologyView): Promise<TopologyLayoutList> {
  const { data } = await apiClient.get<TopologyLayoutList>(LAYOUTS, { params: { view } });
  return data;
}
export async function getTopologyLayout(id: string): Promise<TopologyLayoutItem> {
  const { data } = await apiClient.get<TopologyLayoutItem>(`${LAYOUTS}/${id}`);
  return data;
}
export async function createTopologyLayout(p: { name: string; view: TopologyView; positions: Positions;
  shared: boolean }): Promise<TopologyLayoutItem> {
  const { data } = await apiClient.post<TopologyLayoutItem>(LAYOUTS, p);
  return data;
}
export async function updateTopologyLayout(id: string, p: { name?: string; positions?: Positions }):
  Promise<TopologyLayoutItem> {
  const { data } = await apiClient.put<TopologyLayoutItem>(`${LAYOUTS}/${id}`, p);
  return data;
}
export async function deleteTopologyLayout(id: string): Promise<void> {
  await apiClient.delete(`${LAYOUTS}/${id}`);
}
export async function setTopologyLayoutDefault(view: TopologyView, layoutId: string | null, scope: "me" | "site"):
  Promise<Pick<TopologyLayoutList, "my_default" | "site_default" | "effective">> {
  const { data } = await apiClient.put(`${LAYOUTS}/default`, { view, layout_id: layoutId, scope });
  return data;
}
