/** 機櫃接線圖：讀幾座機櫃的埠與線、接一批線、記住調整過的走線 */
import { apiClient } from "@/api/client";
import type { CableRoute } from "@/wiring/route";
import type { WiringPort } from "@/wiring/stage";

export interface WiringEnd { kind: "port" | "external" | "missing" | "no_permission" | /** 只登錄在迴路上的插座：不知道在哪一台 PDU */ "outlet"; /** 插座的迴路 */ feed?: string | null; /** 這個埠的 VLAN（SNMP、MikroTik 或 LibreNMS 回報的）；沒有人回報就沒有 */ vlan?: { mode: "access" | "trunk"; id: number | null } | null; port_id?: string; port_name?: string; device_id?: string; device_name?: string; rack_id?: string | null; rack_name?: string | null; /** 機櫃型態：辦公桌的位置寫桌面、桌下 */ rack_kind?: string | null; u_position?: number | null }
export interface WiringCable {
  id: string; label: string | null; type: string | null; color: string | null; length_m: number | null; status: string; source: "manual" | "auto"; description: string | null;
  /** 電力線：a 是插座、b 是電源，id 是那顆電源的 id */ power?: boolean;
  route: CableRoute | null; a: WiringEnd | null; b: WiringEnd | null;
}
/** 已登錄的埠給 port_id；圖上還沒登錄的孔給 device_id 與 model_port */
export type EndRef = { port_id: string } | { device_id: string; model_port: string; /** 型號資料沒有名稱的孔：新登錄的連接埠叫什麼 */ name?: string };

export const Wiring = {
  async load(rackIds: string[]): Promise<{ ports: WiringPort[]; cables: WiringCable[] }> {
    const d = (await apiClient.get("/api/v1/wiring", { params: { rack_id: rackIds }, paramsSerializer: { indexes: null } })).data;
    return { ports: [...d.ports, ...(d.power_ports ?? [])], cables: [...d.cables, ...(d.power_cables ?? [])] };
  },
  async connect(p: { links: { a: EndRef; b: EndRef; label: string | null }[]; type: string | null; color: string | null; length_m: number | null; description: string | null; status: string }): Promise<string[]> {
    return (await apiClient.post<{ cable_ids: string[] }>("/api/v1/wiring/connect", p)).data.cable_ids;
  },
  /** 一端改接到別的孔；回原本接在哪個埠（復原用） */
  async moveEnd(cableId: string, side: "A" | "B", to: EndRef): Promise<{ changed: boolean; from_port_id: string | null }> {
    return (await apiClient.put(`/api/v1/cables/${cableId}/ends/${side}`, to)).data;
  },
  /** 空的 route＝恢復自動 */
  async setRoute(cableId: string, route: CableRoute): Promise<CableRoute | null> {
    return (await apiClient.put<{ route: CableRoute | null }>(`/api/v1/cables/${cableId}/route`, route)).data.route;
  },
  // ─── 電力線 ───
  async plug(outlet: EndRef, inlet: EndRef): Promise<string> {
    return (await apiClient.post<{ id: string }>("/api/v1/wiring/power", { outlet, inlet })).data.id;
  },
  async movePower(id: string, side: "A" | "B", to: EndRef): Promise<{ changed: boolean; id: string; from_port_id: string }> {
    return (await apiClient.put(`/api/v1/wiring/power/${id}/ends/${side}`, to)).data;
  },
  async unplug(id: string): Promise<void> { await apiClient.delete(`/api/v1/wiring/power/${id}`); },
  async setPowerRoute(id: string, route: CableRoute): Promise<CableRoute | null> {
    return (await apiClient.put<{ route: CableRoute | null }>(`/api/v1/wiring/power/${id}/route`, route)).data.route;
  },
  /** 這個插座（電源）是圖上的哪一孔；null＝取消 */
  /** 回放上去之前登錄在哪個機櫃；取消（hole＝null）時帶 `rack` 就一起還原 */
  async placePower(kind: "outlet" | "power", id: string, hole: EndRef | null, rack?: string | null): Promise<string | null> { return (await apiClient.put<{ previous_rack_id?: string | null }>(`/api/v1/wiring/power-holes/${kind}/${id}`, { hole, ...(rack === undefined ? {} : { rack_id: rack }) })).data.previous_rack_id ?? null; },
};
