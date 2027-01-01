/** 登錄的埠對到圖上的孔：縮寫、機架編號、配線架；主機看不出來的不猜。 */
import { describe, expect, it } from "vitest";
import { matchPorts, noSocket, normal, type PortLike } from "../match";
import { loadLibrary } from "@/faceplate/__tests__/library";
import type { PlateModel } from "@/faceplate";

const LIB = loadLibrary(), lib = (n: string): PlateModel => LIB.find((m) => `${m.manufacturer} ${m.model}` === n)!;
const port = (name: string, type = "network", more: Partial<PortLike> = {}): PortLike => ({ id: `${type}:${name}`, name, type, position: null, model_port: null, ...more });
const map = (m: PlateModel, ps: PortLike[], t: string) => { const r = matchPorts(m, ps, t); return ps.map((p) => r.get(p.id) ?? null); };

describe("ports and the holes in the picture", () => {
  it("reads short and long interface names as the same", () => {
    expect(normal("Gi1/0/1")).toBe(normal("GigabitEthernet1/0/1")); expect(normal("Te1/1/2")).toBe(normal("TenGigabitEthernet1/1/2"));
    expect(normal("Gi1/0/1")).not.toBe(normal("Te1/0/1"));
    expect(map(lib("Cisco Catalyst 9300-48P"), [port("Gi1/0/1"), port("Gi1/0/48"), port("Gi0/0")], "switch")).toEqual(["GigabitEthernet1/0/1", "GigabitEthernet1/0/48", "GigabitEthernet0/0"]);
  });
  it("finds a switch port by its number when only one hole has that number", () => {
    const m: PlateModel = { manufacturer: "A", model: "B", u_height: 1, components: { ports: [...Array(28)].map((_, i) => ({ name: `Port ${i + 1}`, type: "network", media: "1000base-t" })), power: [], outlets: [], bays: [] } } as never;
    expect(map(m, [port("eth1/0/1"), port("eth1/0/28"), port("eth1/0/29")], "switch")).toEqual(["Port 1", "Port 28", null]);
    // 兩台堆疊回報在同一台裝置上：同一個號碼有兩個，看不出是哪一台
    expect(map(m, [port("eth1/0/5"), port("eth2/0/5")], "switch")).toEqual([null, null]);
  });
  it("keeps the front and the rear of a patch panel apart", () => {
    const m = lib("Panduit Mini-Com Shielded Patch Panel (24 Port, 1RU)");
    expect(map(m, [port("F1", "front"), port("F24", "front"), port("R1", "rear")], "patch_panel")).toEqual(["01", "24", "rear:01"]);
  });
  it("does not guess which hole a server interface is", () => {
    expect(map(lib("Dell PowerEdge R660"), [port("eno1"), port("enp35s0f1"), port("vmbr0", "bridge")], "server")).toEqual([null, null, null]);
  });
  it("takes the hole the user picked before anything else", () => {
    expect(map(lib("Dell PowerEdge R660"), [port("eno1", "network", { model_port: "1GbE 2" }), port("1GbE 2")], "server")).toEqual(["1GbE 2", null]);
    expect(map(lib("Dell PowerEdge R660"), [port("eno1", "network", { model_port: "gone" })], "server")).toEqual([null]);
  });
  it("knows which interfaces have no socket at all", () => {
    for (const n of ["lo", "wlan0", "wlp3s0", "docker0", "br-1a2b", "vmbr0", "bond0", "eth0.100", "eth0:1", "ge-0/0/0.0", "Port-channel1", "Vlan10", "tap110i0", "veth12@if3", "Loopback0"]) expect(noSocket(n), n).toBe(true);
    for (const n of ["eno1", "enp7s0", "Port 1", "LAN 1", "ge-0/0/0", "Gi1/0/1", "fc1/1", "iDRAC", "1", "swp1", "FC port 0/1", "TwentyFiveGigE1/0/1", "igc0", "wan"]) expect(noSocket(n), n).toBe(false);
  });
  it("remembers the answer for a row of identical switches without mixing up their ports", () => {
    const M = { manufacturer: "x", model: "y", components: { ports: [{ name: "Gi1/0/1", type: "network" }, { name: "Gi1/0/2", type: "network" }], power: [], outlets: [] } } as unknown as PlateModel;
    const p = (id: string, name: string, model_port: string | null = null): PortLike => ({ id, name, type: "network", position: null, model_port });
    expect([...matchPorts(M, [p("a1", "gi1/0/1"), p("a2", "gi1/0/2")], "switch")]).toEqual([["a1", "Gi1/0/1"], ["a2", "Gi1/0/2"]]);
    expect([...matchPorts(M, [p("b1", "gi1/0/1"), p("b2", "gi1/0/2")], "switch")]).toEqual([["b1", "Gi1/0/1"], ["b2", "Gi1/0/2"]]);
    expect(Object.fromEntries(matchPorts(M, [p("c1", "gi1/0/1", "Gi1/0/2"), p("c2", "gi1/0/2", "Gi1/0/1")], "switch"))).toEqual({ c1: "Gi1/0/2", c2: "Gi1/0/1" });
  });
});
