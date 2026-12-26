import { apiClient } from "@/api/client";

export type Face = "front" | "rear";
export interface SpaceItem {
  rack_id: string; rack: string; location_id: string | null; location: string | null; u_height: number; free_u: number;
  unplaced_devices: number; blocks: { u_position: number; u_size: number }[];
  /** 電力是全域資料，沒有權限時是 null */
  power: { status: "ok" | "unknown" | "short"; remaining_w: number | null; reserved_w: number; feeds_enough: number } | null;
}
export interface SpaceResult {
  items: SpaceItem[]; total: number; racks_checked: number; shelves_skipped: number; power_visible: boolean;
}
export interface Reservation {
  id: string; rack_id: string; rack_name: string | null; u_position: number; u_size: number; rack_face: Face | null; name: string;
  device_model_id: string | null; device_model: string | null; customer_id: string | null; customer_name: string | null;
  planning_w: number | null; expires_at: string | null; expired: boolean; description: string | null;
  created_by_name: string | null; created_at: string;
}

export async function findSpace(body: { u_size: number; rack_face?: Face | null; power_w?: number | null; location_id?: string | null }): Promise<SpaceResult> {
  return (await apiClient.post("/api/v1/racks/find-space", body)).data;
}
export async function listReservations(params: { rack_id?: string; include_expired?: boolean } = {}): Promise<Reservation[]> {
  return (await apiClient.get("/api/v1/rack-reservations", { params })).data;
}
export async function createReservation(body: Record<string, unknown>): Promise<Reservation> {
  return (await apiClient.post("/api/v1/rack-reservations", body)).data;
}
export async function updateReservation(id: string, body: Record<string, unknown>): Promise<Reservation> {
  return (await apiClient.patch(`/api/v1/rack-reservations/${id}`, body)).data;
}
export async function deleteReservation(id: string): Promise<void> {
  await apiClient.delete(`/api/v1/rack-reservations/${id}`);
}
export async function placeFromReservation(id: string, deviceId: string): Promise<{ rack_id: string; u_position: number; u_size: number }> {
  return (await apiClient.post(`/api/v1/rack-reservations/${id}/place`, { device_id: deviceId })).data;
}
