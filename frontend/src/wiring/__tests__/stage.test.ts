/** 底圖：孔的座標、正背面、層架、沒有設備圖的裝置、一次接一排與線標編號。 */
import { describe, expect, it } from "vitest";
import type { RackDiagram } from "@/api/racks";
import { loadLibrary } from "@/faceplate/__tests__/library";
import { locate } from "@/faceplate/locate";
import { powerOf } from "@/faceplate";
import { matchPower } from "../match";
import { buildStage, cableColor, foldAt, powerColors, POWER_COLORS, cableVlan, vlanColors, namesOf, nextLabel, powerSide, runFrom, shortPort, standIns, U, type WiringPort } from "../stage";

const LIB = loadLibrary(), m = (n: string) => LIB.find((x) => `${x.manufacturer} ${x.model}` === n)!;
const SW = m("Cisco Catalyst 9300-48P"), SRV = m("Dell PowerEdge R660");
const dev = (id: string, u: number, model: string | null, more: object = {}) => ({ device_id: id, name: id, type: "switch", vendor: null, model: null, u_position: u, u_size: 1, primary_ip: null, rack_face: "front", photo: model ? { id: model, front: false, rear: false, full_depth: true } : null, ...more });
const rack = (devices: object[], more: object = {}) => ({ rack_id: "r", name: "R", u_height: 10, location_id: null, numbering: "top-down", kind: "rack", render_side_px: 30, devices, conflicts: [], ...more }) as unknown as RackDiagram;
const port = (id: string, device_id: string, name: string, more: object = {}): WiringPort => ({ id, device_id, name, type: "network", position: null, model_port: null, peer_port_id: null, card_id: null, card_port: null, ...more });
const build = (r: RackDiagram, ports: WiringPort[] = [], faces: ("front" | "rear")[] = ["front"], more: object = {}) => buildStage({ racks: [r], faces, models: new Map([["sw", SW], ["srv", SRV]]), ports, style: "line", ...more });

describe("the wiring stage", () => {
  it("puts every hole exactly where the picture draws it, in millimetres", () => {
    const { panels: [p] } = build(rack([dev("a", 10, "sw"), dev("b", 1, "sw")]), [port("1", "a", "Gi1/0/48")]), spot = locate(SW).ports.get("GigabitEthernet1/0/48")!;
    const [a, b] = p.boxes, h = a.holes.find((x) => x.key === "GigabitEthernet1/0/48")!;
    expect(h.port?.id).toBe("1"); expect(h.x).toBeCloseTo(p.left + spot.x + spot.w / 2, 0); expect(a.y).toBeCloseTo(p.top, 5); expect(b.y - a.y).toBeCloseTo(9 * U, 5);
    expect(p.right - p.left).toBeCloseTo(482.6, 5);
  });
  it("shows the rear of a server from behind, and nothing twice", () => {
    const r = rack([dev("s", 5, "srv", { type: "server" }), dev("x", 4, "sw", { photo: { id: "sw", full_depth: false, front: false, rear: false } }), dev("y", 2, "sw", { photo: { id: "sw", full_depth: false, front: false, rear: false } }), dev("z", 2, "sw", { rack_face: "rear" })]), [front, rear] = build(r, [], ["front", "rear"]).panels;
    // 半深的 x 後面沒有東西擋著：背板看得到；y 後面裝了 z：看不到
    expect(front.boxes.map((b) => b.id)).toEqual(["s", "x", "y"]); expect(rear.boxes.map((b) => b.id)).toEqual(["z", "s", "x"]);
    const keys = (p: typeof front) => p.boxes.find((b) => b.id === "s")!.holes.map((h) => h.key), both = keys(front).filter((k) => keys(rear).includes(k));
    expect(keys(rear).length).toBeGreaterThan(0); expect(both).toEqual([]);
  });
  it("offers the sockets that are drawn but not named by the model, and finds them again", () => {
    const X = m("HPE HPE MSA 2060 SFF Chassis"), A = m("NetApp AFF A250 Chassis"), all = new Map([["x", X], ["a", A]]), r = rack([dev("s", 1, "x", { type: "storage", u_size: 2 }), dev("t", 5, "a", { type: "storage", u_size: 2 })]);
    const see = (ports: WiringPort[] = [], more: object = {}) => buildStage({ racks: [{ ...r, devices: r.devices.map((d) => ({ ...d, ...more })) }], faces: ["rear"], models: all, ports, style: "line" }).panels[0].boxes;
    const [s, a] = see();
    for (const b of [s, a]) { expect(b.holes.length).toBeGreaterThan(3); expect(new Set(b.holes.map((h) => h.key)).size).toBe(b.holes.length); expect(b.holes.every((h) => /^@rear:-?\d+,\d+$/.test(h.key) && h.x > b.x && h.x < b.x + b.w && h.y > b.y && h.y < b.y + b.h)).toBe(true); }
    const h = s.holes[2], [, x, y] = /:(-?\d+),(\d+)/.exec(h.key)!, moved = port("9", "s", "A1", { model_port: `@rear:${Number(x) + 2},${Number(y) - 1}` });
    expect(see([moved])[0].holes.filter((q) => q.port).map((q) => q.key)).toEqual([h.key]);
    expect(see([], { rack_ears: false })[0].holes.map((q) => q.key)).toEqual(s.holes.map((q) => q.key));      // 有沒有耳朵代號都一樣
  });
  it("assumes the socket of a host port only when there is no other choice, and says so", () => {
    const N = m("Synology DS918+"), G = m("Nvidia DGX Spark"), all = new Map([["n", N], ["g", G]]), r = rack([dev("n", 1, "n", { type: "server" }), dev("g", 3, "g", { type: "server" })]);
    const see = (ports: WiringPort[], wired: [string, string][]) => buildStage({ racks: [r], faces: ["rear"], models: all, ports, style: "line", wired: new Map(wired) }).panels[0].boxes.map((b) => b.holes.filter((h) => h.port).map((h) => [h.name, h.port!.name, h.guess]));
    const nas = [port("1", "n", "eth1"), port("2", "n", "eth0"), port("3", "n", "ovs_eth0"), port("4", "n", "docker0")], spark = [port("5", "g", "enP7s7"), port("6", "g", "enp1s0f0np0"), port("7", "g", "wlP9s9")];
    expect(see([...nas, ...spark], [["5", "cat6"], ["6", "dac"]])).toEqual([[["LAN 1", "eth0", true], ["LAN 2", "eth1", true]], [["eth0", "enP7s7", true]]]);
    expect(see([...nas.slice(1), ...spark], [["5", "cat6"], ["6", "cat6"]])).toEqual([[], []]);      // 數量不合、兩條都可能：不猜
  });
  it("still offers the ports of a device without a picture, inside its box", () => {
    const ports = Array.from({ length: 30 }, (_, i) => port(`p${i}`, "n", `eth${i}`)), b = build(rack([dev("n", 3, null)]), ports).panels[0].boxes[0];
    expect(b.drawn).toBe(false); expect(b.holes).toHaveLength(30); expect(b.holes[2].name).toBe("eth2");
    expect(b.holes.every((h) => h.x > b.x && h.x + h.w / 2 < b.x + b.w && h.y - h.h / 2 >= b.y && h.y + h.h / 2 <= b.y + b.h)).toBe(true);
  });
  it("stands small devices on the shelf boards", () => {
    const r = rack([dev("s", 2, "srv", { rack_slot: 30, rack_slot_span: 30 })], { kind: "wood_shelf", u_height: 3, render_width_px: 400, render_row_px_list: [100, 60, 80], open_top: true, render_board_px: 5 });
    const p = build(r).panels[0], row = p.rows.find((x) => x.u === 2)!, b = p.boxes[0];
    expect(p.rows).toHaveLength(4); expect(b.y + b.h).toBeCloseTo(row.y + row.h, 5); expect(b.x).toBeGreaterThanOrEqual((p.left + p.right) / 2 - 0.01); expect(b.w / b.h).toBeCloseTo(482.6 / U, 0);
  });
  it("draws an office desk from both sides, with its places named", () => {
    const r = rack([dev("s", 2, "srv", { rack_slot: 0, rack_slot_span: 30 }), dev("t", 1, "srv", { rack_slot: 30, rack_slot_span: 30 })], { kind: "desk", u_height: 2, numbering: "top-down", render_width_px: 725, render_row_px_list: [360, 130], open_top: true, render_board_px: 13, leg_type: "fixed", finish: null });
    const [f, b] = build(r, [], ["front", "rear"], { rowNames: { r: { 1: "under", 2: "top" } } }).panels;
    expect(f.rows.filter((x) => x.label).map((x) => x.label)).toEqual(["top", "under"]); expect(f.boxes.map((x) => x.id).sort()).toEqual(["s", "t"]);
    expect(f.open).toBeTruthy(); expect(b.open!.under + b.open!.over).not.toBe(f.open!.under + f.open!.over);
    for (const q of f.boxes) expect(q.y + q.h).toBeLessThanOrEqual(f.bottom + 0.01);
  });
  it("stands what is on top of the rack above it, with its sockets, and keeps room for it", () => {
    const top = { ...dev("t", 0, "sw"), rack_slot: 0, rack_slot_span: 60, u_size: 1 }, plain = build(rack([dev("a", 10, "sw")])).panels[0], { panels: [f, r], h } = build(rack([dev("a", 10, "sw")], { top_devices: [top] }), [port("1", "t", "Gi1/0/1")], ["front", "rear"]), b = f.boxes.find((q) => q.id === "t")!;
    expect(b.y + b.h).toBeCloseTo(f.y, 1); expect(b.y).toBeGreaterThan(30); expect(f.top - plain.top).toBeCloseTo(b.h, 1); expect(h).toBeGreaterThan(f.bottom); expect(f.outT!).toBeCloseTo(b.y, 1);
    expect(b.holes.find((q) => q.port?.id === "1")).toBeTruthy(); expect(r.boxes.find((q) => q.id === "t")!.holes.some((q) => q.port?.id === "1")).toBe(false);
  });
  it("stands a vertical PDU beside the rack, where its network socket can be connected", () => {
    const P = m("APC AP8853"), side = (more: object) => ({ side_devices: [{ device_id: "p", name: "PDU-A", type: "pdu", rack_face: "rear", side_mount: "left", side_col: 0, side_u: 1, side_len: 41, side_flip: false, photo: { id: "p", front: false, rear: false }, ...more }] });
    const see = (more: object = {}) => buildStage({ racks: [rack([], { u_height: 42, ...side(more) })], faces: ["rear"], models: new Map([["p", P]]), ports: [], style: "line" }).panels[0], p = see(), b = p.boxes[0], net = b.holes.filter((h) => /^@front|network|eth/i.test(h.key));
    expect(b.side).toBe(true); expect([Math.round(b.w), Math.round(b.h)]).toEqual([56, 1791]); expect(b.x + b.w).toBeLessThan(p.left); expect(b.x).toBeGreaterThan(p.outL); expect(net.length).toBeGreaterThan(0);
    const inside = (h: { x: number; y: number }, q: typeof b) => h.x > q.x && h.x < q.x + q.w && h.y > q.y && h.y < q.y + q.h, flip = see({ side_flip: true }).boxes[0], h = net[0], f = flip.holes.find((q) => q.key === h.key)!;
    expect(b.holes.every((q) => inside(q, b))).toBe(true); expect(flip.holes.every((q) => inside(q, flip))).toBe(true); expect(h.y - b.y).toBeCloseTo(flip.y + flip.h - f.y, 1);
    const right = see({ side_mount: "right" }); expect(right.boxes[0].x).toBeGreaterThan(right.right); expect(right.boxes[0].x + 56).toBeLessThan(right.outR); expect(namesOf(p.boxes)).toEqual([]);
  });
  it("draws a shelf as the shelf it is, with the cables outside its posts", () => {
    const more = { u_height: 3, render_width_px: 260, render_row_px_list: [100, 60, 80], open_top: true, render_board_px: 6 };
    const wood = build(rack([dev("s", 2, "srv")], { ...more, kind: "wood_shelf" })).panels[0], cab = build(rack([dev("s", 2, "srv")])).panels[0];
    expect(wood.open!.under).toContain('fill="#d4ae7f"'); expect(wood.open!.under.match(/shelf-board/g)).toHaveLength(4); expect(cab.open).toBeNull();
    expect(wood.outL).toBeLessThan(wood.left - 20); expect(wood.outR).toBeGreaterThan(wood.right + 20);
    const edge = wood.rows.find((r) => r.u === 2)!, boards = [...wood.open!.under.matchAll(/shelf-board" x="0" y="([\d.]+)"/g)].map((q) => wood.top + Number(q[1]) * wood.open!.sy);
    expect(boards.some((y) => Math.abs(y - (edge.y + edge.h)) < 0.01)).toBe(true);           // 設備站在板子上
    expect(build(rack([], { ...more, kind: "angle_shelf", render_side_px: 20 })).panels[0].open!.under).toContain("angle-post");
    const lack = build(rack([dev("a", 1, "sw")], { kind: "lackrack", u_height: 8, open_top: true, render_side_px: 26, render_width_px: 250, render_row_px: 28, render_board_px_list: [31, 0, 0, 0, 0, 0, 0, 0, 0] })).panels[0];
    expect(lack.open!.under).toContain("lack-leg"); expect(lack.boxes[0].h).toBeCloseTo(U, 0);
  });
  it("leaves room above and below for cables that go around", () => {
    const r = rack([dev("a", 10, "sw")]), a = build(r), b = build(r, [], ["front"], { over: 5, under: 3 });
    expect(b.panels[0].top - a.panels[0].top).toBeGreaterThanOrEqual(25); expect(b.h - a.h).toBeGreaterThanOrEqual(45);
  });
  it("makes the side channels wider when there are more cables, and keeps room for labels", () => {
    const r = rack([dev("a", 10, "sw")]), w = (load: number, tag = false) => build(r, [], ["front"], { load: new Map([["r;front", load]]), tags: new Set(tag ? ["r;front"] : []) }).w;
    expect(w(20)).toBeGreaterThan(w(1)); expect(w(1, true)).toBeGreaterThan(w(1) + 100);
  });
});

describe("connecting a row", () => {
  const box = build(rack([dev("a", 10, "sw")]), [port("9", "a", "Gi1/0/9")]).panels[0].boxes[0], at = (n: number) => box.holes.find((h) => h.key === `GigabitEthernet1/0/${n}`)!;
  it("goes on until the first socket that is taken", () => {
    expect(runFrom(box, at(1), (h) => h.port?.id === "9").map((h) => h.key)).toEqual([1, 2, 3, 4, 5, 6, 7, 8].map((n) => `GigabitEthernet1/0/${n}`));
    expect(runFrom(box, at(9), (h) => h.port?.id === "9")).toEqual([]);
  });
  it("numbers the labels", () => {
    expect([0, 1, 9].map((i) => nextLabel("A-01", i, true))).toEqual(["A-01", "A-02", "A-10"]); expect(nextLabel("P9x", 1, true)).toBe("P10x");
    expect(nextLabel("uplink", 1, true)).toBe("uplink-2"); expect(nextLabel("uplink", 0, false)).toBe("uplink"); expect(nextLabel("  ", 0, true)).toBeNull();
  });
});

describe("names and colours", () => {
  it("joins the names of devices side by side and cuts long ones", () => {
    const b = (name: string, y: number, h = 10, x = 0) => ({ name, x, y, h });
    expect(namesOf([b("a", 0), b("b", 0), b("c".repeat(40), 50)]).map((n) => n.text)).toEqual(["a、b", `${"c".repeat(25)}…`]);
    // 同一格並排但高度不同（一台貼底、一台置中）：接成一行，照左右順序，不可以兩行疊在一起
    expect(namesOf([b("con01", 6, 38, 300), b("kvm01", 20, 24, 0), b("next", 60, 40)]).map((n) => n.text)).toEqual(["kvm01、con01", "next"]);
    const ys = namesOf([b("a", 0, 10), b("b", 9, 10), b("c", 18, 10), b("d", 27, 10)], 20).map((n) => n.y);
    for (let i = 1; i < ys.length; i++) expect(ys[i] - ys[i - 1]).toBeGreaterThanOrEqual(20);
  });
  it("shortens interface names but keeps the numbers", () => {
    expect(["sw GigabitEthernet1/0/47", "sw TenGigabitEthernet1/1/1", "a Ethernet1/49", "b Port 3", "c TwentyFiveGigE1/0/1", "d HundredGigE1/0/1"].map(shortPort)).toEqual(["sw Gi1/0/47", "sw Te1/1/1", "a Ethernet1/49", "b Port 3", "c Twe1/0/1", "d Hu1/0/1"]);
    expect(["赤", "緑", "黄", "オレンジ"].map((x) => cableColor(x, "cat6a"))).toEqual(["紅", "綠", "黃", "橘"].map((x) => cableColor(x, "cat6a")));      // 日文寫法也認得
    expect(powerColors(2, [cableColor("橙", null)])).toEqual(POWER_COLORS.slice(1, 3)); expect(powerColors(2, [])).toEqual(POWER_COLORS.slice(0, 2)); expect(new Set(powerColors(8, POWER_COLORS)).size).toBe(8);
    expect(cableColor("水藍", "fiber-mm")).toBe("#13a8a8"); expect(cableColor("藍", null)).toBe("#2f7de1");
  });
  it("reads the recorded colour, or falls back to the cable type", () => {
    expect([cableColor("深藍", null), cableColor("Red", "cat6"), cableColor("#ABCDEF", null), cableColor(null, "fiber-sm"), cableColor("url(x)", "?")]).toEqual(["#2f7de1", "#d9363e", "#abcdef", "#d9a400", "#2f7de1"]);
  });
  it("colours by VLAN: one colour per VLAN, a fixed one for trunks and for cables nobody reports", () => {
    const acc = (id: number | null) => ({ vlan: { mode: "access" as const, id } }), trunk = { vlan: { mode: "trunk" as const, id: 1 } }, none = { vlan: null };
    expect([cableVlan({ a: acc(20), b: none }), cableVlan({ a: acc(20), b: trunk }), cableVlan({ a: acc(30), b: acc(20) }), cableVlan({ a: acc(20), b: acc(20) }), cableVlan({ a: none, b: null }), cableVlan({ a: acc(null), b: null })]).toEqual([[20], "trunk", [20, 30], [20], null, null]);
    const cs = [{ a: acc(20), b: none }, { a: acc(10), b: null }, { a: trunk, b: none }, { a: none, b: none }, { a: none, b: acc(20) }], col = cs.map(vlanColors(cs));
    expect(new Set(col).size).toBe(4); expect(col[4]).toBe(col[0]);
    // 兩端 VLAN 不同的線自己一個顏色，不混進其中一個；VLAN 很多時也還分得出來
    const odd = [{ a: acc(10), b: acc(30) }, { a: acc(10), b: acc(10) }, { a: acc(30), b: null }], paint = vlanColors(odd);
    expect(new Set(odd.map(paint)).size).toBe(3);
    const many = Array.from({ length: 30 }, (_, i) => ({ a: acc(i + 1), b: null }));
    expect(new Set(many.map(vlanColors(many))).size).toBe(30);
  });
  it("tells which expansion slots are still empty, inside the picture of the device", () => {
    const bays = [{ key: "od1", name: "External 5.25\" Bay 1", kind: "od" as const }, ...Array.from({ length: 7 }, (_, i) => ({ key: `pcie${i + 1}`, name: `PCIe Slot ${i + 1}`, kind: "pcie" as const })), { key: "mb1", name: "Motherboard 1", kind: "mb" as const }];
    const C = { manufacturer: "SilverStone", model: "RM42-502", u_height: 4, components: { ports: [], power: [], outlets: [], bays } }, see = (cards: object[]) => buildStage({ racks: [rack([dev("c", 1, "c", { type: "server", u_size: 4, cards })])], faces: ["front", "rear"], models: new Map([["c", C]]), ports: [], style: "line" }).panels.map((p) => p.boxes[0]);
    const [front, rear] = see([]);
    expect(front.slots!.map((s) => [s.key, s.drive, s.empty])).toEqual([["od1", true, true]]); expect(rear.plate).toBe("rear"); expect(rear.slots!.map((s) => s.key)).toContain("pcie3"); expect(rear.slots!.map((s) => s.key)).not.toContain("mb1");
    for (const s of rear.slots!) { expect(s.x - s.w / 2).toBeGreaterThanOrEqual(rear.x); expect(s.x + s.w / 2).toBeLessThanOrEqual(rear.x + rear.w); }
    expect(see([{ id: "1", bay_key: "pcie3", height: null, ports: [] }])[1].slots!.filter((s) => !s.empty).map((s) => s.key)).toEqual(["pcie3"]);
  });
});

describe("a server built from parts, cabled to a switch", () => {
  const bays = [...Array.from({ length: 7 }, (_, i) => ({ key: `pcie${i + 1}`, name: `PCIe Slot ${i + 1}`, kind: "pcie" as const })), { key: "mb1", name: "Motherboard 1", kind: "mb" as const }];
  const C = { manufacturer: "SilverStone", model: "RM42-502", u_height: 4, components: { ports: [], power: [], outlets: [], bays } }, IB = m("Nvidia Mellanox SX6012") ?? LIB.find((x) => /SX60\d\d/.test(x.model) && x.components.ports.some((p) => p.name === "IB1/3"))!;
  const panel = [{ k: "rj", x: 20, y: 20, n: 1 }, { k: "rj", x: 40, y: 20, n: 2 }];
  const cards = [{ id: "b", bay_key: "mb1", height: null, ports: [{ type: "network", media: "1000base-t" }, { type: "network", media: "1000base-t" }], panel }, { id: "q", bay_key: "pcie2", height: null, ports: [{ type: "network", media: "40gbase-x-qsfpp" }, { type: "network", media: "40gbase-x-qsfpp" }] }];
  const r = rack([dev("sw", 1, "ib", { rack_face: "front" }), dev("c", 5, "c", { type: "server", u_size: 4, cards })]), blank = (id: string, name: string, card_id: string, card_port: number) => port(id, "c", name, { card_id, card_port, blank: true });
  const ports = [blank("h1", "LAN 1", "b", 1), blank("h2", "LAN 2", "b", 2), blank("q1", "PCIe2-1", "q", 1), blank("q2", "PCIe2-2", "q", 2), port("n0", "c", "nic0", { mac: "00:aa:bb:00:10:01" }), port("n1", "c", "nic1", { mac: "00:aa:bb:00:10:02" }), port("n2", "c", "nic2", { mac: "00:cc:05:00:20:07" }), port("n3", "c", "nic3", { mac: "00:cc:05:00:20:08" }), port("br", "c", "vmbr1", { type: "bridge", mac: "00:cc:05:00:20:08" }),
    ...["Eth1/1/1", "Eth1/1/2", "Eth1/1/3", "Eth1/1/4", "Eth1/3", "Eth1/4"].map((n) => port(n, "sw", n))];
  it("never takes a serial console with an RJ45 shape for a network socket", () => {
    const board = { id: "b", bay_key: "mb1", height: null, ports: [{ type: "console", media: "rj-45" }, ...cards[0].ports], panel: [{ k: "rjc", x: 2, y: 20, n: 1 }, { k: "rj", x: 20, y: 20, n: 2 }, { k: "rj", x: 40, y: 20, n: 3 }] };
    const own = [blank("h0", "COM 1", "b", 1), blank("h1", "LAN 1", "b", 2), blank("h2", "LAN 2", "b", 3), port("n0", "c", "nic0", { mac: "00:aa:bb:00:10:01" }), port("n1", "c", "nic1", { mac: "00:aa:bb:00:10:02" })];
    const { panels } = buildStage({ racks: [rack([dev("c", 5, "c", { type: "server", u_size: 4, cards: [board] })])], faces: ["rear"], models: new Map([["c", C as never]]), ports: own, style: "line" });
    expect(panels[0].boxes[0].holes.map((h) => [h.name, h.port!.name])).toEqual([["COM 1", "COM 1"], ["LAN 1", "nic0"], ["LAN 2", "nic1"]]);
  });
  it("finds the sockets by the connector at the other end of the cable", () => {
    const links: [string, string][] = [["Eth1/3", "n2"], ["Eth1/4", "br"]], wired = new Map<string, string | null>(links.flat().map((id) => [id, null]));
    const { panels } = buildStage({ racks: [r], faces: ["front", "rear"], models: new Map([["c", C as never], ["ib", IB]]), ports, style: "line", wired, links }), holes = panels.flatMap((p) => p.boxes.flatMap((b) => b.holes.filter((h) => h.port && !h.port.blank).map((h) => [p.face, h.name, h.port!.name, !!h.guess])));
    expect(holes.filter((h) => h[3])).toEqual([["rear", "LAN 1", "nic0", true], ["rear", "LAN 2", "nic1", true], ["rear", "PCIe2-1", "nic2", true], ["rear", "PCIe2-2", "nic3", true]]);
    expect(holes.filter((h) => !h[3]).map((h) => [h[0], h[1], h[2]])).toEqual([["front", "IB1/1", "Eth1/1/1"], ["front", "IB1/3", "Eth1/3"], ["front", "IB1/4", "Eth1/4"]]);
    expect([...standIns(panels, ports, wired)].map(([id, h]) => [id, h.name])).toEqual([["br", "PCIe2-2"]]);
  });
});

describe("power cables on the wiring stage", () => {
  const PDU = m("APC AP8853") ?? LIB.find((x) => x.components.outlets.length > 8)!, all = new Map([["p", PDU], ["srv", SRV]]);
  const r = rack([dev("pdu", 1, "p", { type: "pdu" }), dev("s", 5, "srv", { type: "server" })]);
  const see = (layers: ("net" | "power")[] | undefined, ports: WiringPort[] = []) => buildStage({ racks: [r], faces: ["front", "rear"], models: all, ports, style: "line", layers }).panels.flatMap((p) => p.boxes.flatMap((b) => b.holes));
  it("shows network sockets, power sockets, or both", () => {
    const net = see(undefined), power = see(["power"]), both = see(["net", "power"]);
    expect(net.length).toBeGreaterThan(0); expect(net.every((h) => powerSide(h) === null)).toBe(true);
    expect(power.filter((h) => powerSide(h) === "out").length).toBeGreaterThan(8); expect(power.filter((h) => h.device === "s").map((h) => powerSide(h))).toEqual(["in", "in"]);
    expect(power.every((h) => powerSide(h))).toBe(true); expect(both).toHaveLength(net.length + power.length);
  });
  it("knows which socket a registered outlet or power supply is", () => {
    const name = PDU.components.outlets[2].name, psu = powerOf(SRV.components).map((p) => p.name);
    const got = see(["power"], [port("o", "pdu", "A-03", { type: "outlet", model_port: name }), port("1", "s", psu[0], { type: "power" }), port("2", "s", "Second supply", { type: "power" })]).filter((h) => h.port);
    expect(got.find((h) => h.port!.id === "o")!.name).toBe(name); expect(got.find((h) => h.port!.id === "1")!.guess).toBeFalsy(); expect(got.find((h) => h.port!.id === "2")).toMatchObject({ name: psu[1], guess: true });
    expect(see(undefined, [port("1", "s", psu[0], { type: "power" })]).some((h) => h.port)).toBe(false);
  });
  it("matches names that are written differently, and leaves the rest open", () => {
    const on = (holes: string[], names: string[]) => Object.fromEntries([...matchPower(holes, names.map((n) => port(n, "x", n)))].map(([k, v]) => [k, v.hole]));
    expect(on(["PSU 1", "PSU 2"], ["psu-2", "PSU1"])).toEqual({ "psu-2": "PSU 2", PSU1: "PSU 1" });
    expect(on(["Power Supply 1", "Power Supply 2"], ["PWR2", "PWR1"])).toEqual({ PWR2: "Power Supply 2", PWR1: "Power Supply 1" });
    expect(on(["A", "B"], ["left", "right"])).toEqual({});
  });
});

describe("two rows of racks", () => {
  const racks = ["a", "b", "c"].map((id, i) => rack([dev(id, 1, "sw")], { rack_id: id, name: id, u_height: [10, 6, 10][i] }));
  const see = (more: object = {}) => buildStage({ racks, faces: ["front", "rear"], models: new Map([["sw", SW]]), ports: [], style: "line", ...more });
  it("puts the rest below, feet on one line, with room for the cables between", () => {
    const one = see(), two = see({ first: 2, gap: 4 }), none = see({ first: 2 });
    expect(one.panels.every((p) => p.row === 0)).toBe(true); expect(two.panels.map((p) => p.row)).toEqual([0, 0, 0, 0, 1, 1]);
    for (const p of two.panels.slice(1, 4)) expect(p.bottom).toBeCloseTo(two.panels[0].bottom, 5);
    expect(two.panels[4].x).toBeCloseTo(one.panels[0].x, 5); expect(two.w).toBeLessThan(one.w); expect(two.h).toBeGreaterThan(one.h * 1.7);
    expect(two.panels[4].top - none.panels[4].top).toBeCloseTo(10 + 4 * 5, 5);
    for (const p of two.panels) { expect(p.cap).toBeLessThan(p.y); expect(p.cap).toBeGreaterThan(p.row ? two.panels[0].bottom : 0); for (const b of p.boxes) expect(b.y).toBeGreaterThanOrEqual(p.top - 0.01); }
  });
  it("folds only when everything gets clearly bigger, and does not flip on a small change", () => {
    const one = see(), at = (w: number, h: number, had: number | null = null) => foldAt(one.panels, one, { w, h }, had);
    expect(at(1000, 700)).toBe(2); expect(at(3000, 400)).toBeNull(); expect(at(1000, 0)).toBeNull();
    expect(foldAt(see({ racks: [racks[0]] }).panels, one, { w: 400, h: 900 }, null)).toBeNull();
    let flip = 100; while (at(1000, flip) === null && flip < 1200) flip += 5;
    expect(at(1000, flip - 10, 2)).toBe(2); expect(at(1000, flip - 10, null)).toBeNull();
  });
});
