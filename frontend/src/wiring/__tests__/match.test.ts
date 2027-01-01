/** 登錄的埠對到圖上的孔：縮寫、機架編號、配線架；主機看不出來的不猜。 */
import { describe, expect, it } from "vitest";
import { guessBmc, guessCardPorts, matchPorts, noSocket, normal, type PortLike, type SocketGroup, standIn } from "../match";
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
  it("reads the whole number, so a split port does not hide the socket next to it", () => {
    const M = { manufacturer: "x", model: "y", components: { ports: Array.from({ length: 12 }, (_, i) => ({ name: `IB1/${i + 1}`, type: "network", media: "infiniband-fdr10" })), power: [], outlets: [] } } as unknown as PlateModel;
    const lanes = ["Eth1/1/1", "Eth1/1/2", "Eth1/1/3", "Eth1/1/4", "Eth1/2/1", "Eth1/2/2"].map((n) => port(n)), rest = [3, 4, 5, 12].map((n) => port(`Eth1/${n}`));
    expect(map(M, [...lanes, ...rest], "switch")).toEqual(["IB1/1", null, null, null, "IB1/2", null, "IB1/3", "IB1/4", "IB1/5", "IB1/12"]);
    // 拆分埠的第二路以後：同一個孔
    const at = [{ port: lanes[0], hole: "IB1/1" }, { port: lanes[4], hole: "IB1/2" }, { port: rest[0], hole: "IB1/3" }];
    expect(standIn(lanes[2], at)).toBe(lanes[0].id); expect(standIn(port("Eth1/3/1"), at)).toBeNull();
  });
});

describe("network cards of a server built from parts", () => {
  const nic = (name: string, mac: string): PortLike => port(name, "network", { mac: mac.length > 6 ? mac : `00:aa:bb:00:${mac.slice(0, 2)}:${mac.slice(3)}` });
  const group = (card: string, kind: string, n: number, board = false, more: object = {}): SocketGroup => ({ card, board, sockets: Array.from({ length: n }, (_, i) => ({ key: `${card}:${i}`, name: `LAN ${i + 1}`, kind, no: i, open: true, port: null, ...more })) });
  const any = () => null, go = (ps: PortLike[], gs: SocketGroup[], kind: (p: PortLike) => string[] | null = any, wired: string[] = []) => Object.fromEntries([...guessCardPorts(ps, gs, new Set(wired), kind)].map(([id, k]) => [id.replace("network:", ""), k]));
  const two = [nic("nic0", "10:01"), nic("nic1", "10:02")], far = [nic("nic2", "20:07"), nic("nic3", "20:08")];
  it("fits a pair of interfaces to the only card with two sockets of that kind", () => {
    const board = group("mb", "rj", 2, true), card = group("c1", "qsfp", 2), q = (p: PortLike) => (p.name === "nic2" ? ["qsfp"] : p.name === "nic0" ? ["rj"] : null);
    expect(go([...two, ...far], [board, card], q)).toEqual({ nic0: "mb:0", nic1: "mb:1", nic2: "c1:0", nic3: "c1:1" });
    expect(go([...two, ...far], [board, card])).toEqual({});                                   // 沒有任何線索：兩種都可能，不猜
    expect(go(two, [board, card, group("c2", "rj", 2)], q)).toEqual({});                       // 兩張卡都合
    expect(go([nic("eno1", "10:01"), nic("eno2", "10:02"), ...far], [board, card])).toEqual({ eno1: "mb:0", eno2: "mb:1", nic2: "c1:0", nic3: "c1:1" });
  });
  it("lets an interface somebody placed show where the others of its card are", () => {
    const placed = nic("enp1s0f0", "30:01"), other = nic("enp1s0f1", "30:02"), c1 = group("c1", "sfp", 2), c2 = group("c2", "sfp", 2);
    c2.sockets[1].port = placed;
    expect(go([placed, other], [c1, c2])).toEqual({ enp1s0f1: "c2:0" });
  });
  it("takes an interface that was renamed once, and leaves a socket with a cable alone", () => {
    const old = [nic("eno1", "10:01"), nic("eno2", "10:02")], c = group("mb", "rj", 2, true);
    expect(go([...old, ...two], [c], any, ["network:nic0", "network:nic1"])).toEqual({ nic0: "mb:0", nic1: "mb:1" });
    c.sockets[1].open = false;
    expect(go(two, [c])).toEqual({ nic0: "mb:0" });
  });
  it("sorts out the interfaces of real servers", () => {
    const board = group("mb", "rj", 2, true), card = group("c1", "qsfp", 2), mlx = (p: PortLike) => (/d1$/.test(p.name) ? ["sfp", "qsfp"] : null);
    // 改過名稱，舊的只剩其中一個
    expect(go([...two, ...far, nic("eno2", "10:02"), nic("enp23s0", "20:07")], [board, card])).toEqual({ nic0: "mb:0", nic1: "mb:1", nic2: "c1:0", nic3: "c1:1" });
    // 沒有 MAC 的、手動登錄時打錯尾巴的，都是同一張網卡
    expect(go([port("eno1np0"), port("eno2no1"), nic("eno2np1", "10:02"), port("enp23s0"), nic("enp23s0d1", "20:08")], [board, card], mlx)).toMatchObject({ eno1np0: "mb:0", enp23s0: "c1:0", enp23s0d1: "c1:1" });
    // 主機板上的網卡不在名稱裡寫 eno：只剩主機板合得起來
    expect(go([nic("enp35s0f0", "10:01"), nic("enp35s0f1", "10:02"), nic("enp16s0", "20:07"), nic("enp16s0d1", "20:08")], [board, card], mlx)).toEqual({ enp35s0f0: "mb:0", enp35s0f1: "mb:1", enp16s0: "c1:0", enp16s0d1: "c1:1" });
    // bond 的兩個成員 MAC 相同，不是同一張；主機板的網卡被指定在擴充卡上時不跟著猜
    card.sockets[0].port = nic("eno2np1", "10:02");
    expect(go([nic("eno1np0", "10:01"), card.sockets[0].port, nic("enp23s0", "10:01"), nic("enp23s0d1", "20:08")], [board, card], mlx)).toEqual({});
    expect(standIn(nic("vmbr0", "10:01"), [{ port: nic("eno1np0", "10:01"), hole: "mb:0" }], [nic("eno1np0", "10:01"), nic("enp23s0", "10:01")])).toBeNull();
  });
  it("puts the cable of a bridge on its interface, but not when a bond makes two of them equal", () => {
    const br = nic("vmbr0", "10:01"), at = [{ port: two[0], hole: "mb:0" }, { port: two[1], hole: "mb:1" }];
    expect(standIn(br, at)).toBe(two[0].id);
    expect(standIn(br, [at[0], { port: nic("nic1", "10:01"), hole: "mb:1" }])).toBeNull();
  });
  it("knows the management port of the board by its vendor", () => {
    const bmc = nic("NIC 00:aa:bb:00:99:01", "99:01"), hole = group("mb", "rj", 1, true, { name: "IPMI" });
    expect([...guessBmc([...two, bmc], [hole])]).toEqual([[bmc.id, "mb:0"]]);
    expect([...guessBmc([...two, nic("NIC bc:24:11:00:00:01", "bc:24:11:00:00:01")], [hole])]).toEqual([]);
  });
});
