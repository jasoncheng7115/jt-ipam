/** 接線圖匯出成 draw.io：設備各自是物件、線黏在設備的孔上、規劃中的是虛線、畫面外的那端寫標籤。 */
import { describe, expect, it } from "vitest";
import type { RackDiagram } from "@/api/racks";
import { loadLibrary } from "@/faceplate/__tests__/library";
import { buildWiringDrawio } from "../export";
import { layout, type Wire } from "../route";
import { buildStage } from "../stage";

const SW = loadLibrary().find((x) => `${x.manufacturer} ${x.model}` === "Cisco Catalyst 9300-48P")!;
const dev = (id: string, u: number, model: string | null) => ({ device_id: id, name: `name <${id}>`, type: "switch", vendor: null, model: null, u_position: u, u_size: 1, primary_ip: null, rack_face: "front", photo: model ? { id: model, full_depth: true } : null });

describe("the wiring diagram as a draw.io file", () => {
  const rack = { rack_id: "r", name: "R & D", u_height: 10, location_id: null, numbering: "top-down", kind: "rack", render_side_px: 30, devices: [dev("a", 9, "sw"), dev("b", 3, null)], conflicts: [] } as unknown as RackDiagram;
  const ports = [{ id: "p", device_id: "b", name: "eth0", type: "network", position: null, model_port: null, peer_port_id: null, card_id: null, card_port: null }];
  const st = buildStage({ racks: [rack], faces: ["front"], models: new Map([["sw", SW]]), ports, style: "real" }), [p] = st.panels, [A, B] = p.boxes;
  const at = (b: typeof A, n: number) => ({ panel: 0, x: b.holes[n].x, y: b.holes[n].y, half: 3, top: b.y, bottom: b.y + b.h, device: b.id });
  const list: Wire[] = [{ id: "1", a: at(A, 0), b: at(B, 0) }, { id: "2", a: at(A, 5), b: null }], drawn = layout(st.panels, list, { shape: "auto", side: "smart" });
  const xml = buildWiringDrawio({ title: "R & D", panels: st.panels, text: st.text, caption: (q) => q.name, colors: () => ({ shell: "#eee", edge: "#888", inner: "#fff" }),
    wires: drawn.map((d, i) => ({ drawn: d, color: "#2f7de1", planned: !i, tag: i ? "sw-far Gi1/0/1" : null, on: [list[i].a.device, list[i].b?.device ?? null], data: { cable: `C-${i}`, from: "a", to: "b", cable_type: "cat6", length: "" } })) });
  const doc = new DOMParser().parseFromString(xml, "text/xml"), cell = (id: string) => doc.querySelector(`[id="${id}"]`)!;
  it("is valid XML, with the devices as objects that carry their name", () => {
    expect(doc.querySelector("parsererror")).toBeNull();
    const names = [...doc.querySelectorAll("UserObject[name]")].map((e) => e.getAttribute("name"));
    expect(names).toEqual(["name <a>", "name <b>"]);
    // 沒有邊上的連接點：在 draw.io 拖設備是搬動，不是拉出新的線（2027-01-02 用真正的 draw.io 試出來的）
    for (const e of doc.querySelectorAll("UserObject[name] > mxCell")) expect(e.getAttribute("style")).toContain("points=[];");
    // draw.io 把 label 與 tooltip 當 HTML：解開 XML 之後還要是跳脫過的文字
    const o = doc.querySelector("UserObject[name]")!, shown = [...doc.querySelectorAll("[label],[value]")].map((e) => e.getAttribute("label") || e.getAttribute("value")).filter((x) => x?.includes("name"));
    expect(shown).toContain("name &lt;b&gt;"); expect(shown.join()).not.toMatch(/[<>]/); expect(o.getAttribute("tooltip")).toContain("name &lt;a&gt;");
    expect(new Set([...doc.querySelectorAll("[id]")].map((e) => e.id)).size).toBe(doc.querySelectorAll("[id]").length);
  });
  it("sticks the cable to the sockets of the devices", () => {
    const edge = cell("w0").querySelector("mxCell")!, a = cell(edge.getAttribute("source")!), b = cell(edge.getAttribute("target")!);
    expect(cell(a.getAttribute("parent")!).getAttribute("name")).toBe("name <a>"); expect(cell(b.getAttribute("parent")!).getAttribute("name")).toBe("name <b>");
    const g = a.querySelector("mxGeometry")!; expect(A.x + Number(g.getAttribute("x")) + 3.6).toBeCloseTo(A.holes[0].x, 0);
    expect(edge.getAttribute("style")).toContain("dashed=1"); expect(edge.querySelectorAll("mxPoint").length).toBe(drawn[0].pts.length - 2);
  });
  it("writes the far end as a label when it is not in the picture", () => {
    const edge = cell("w1").querySelector("mxCell")!;
    expect(cell(edge.getAttribute("target")!).getAttribute("value")).toBe("sw-far Gi1/0/1"); expect(edge.getAttribute("style")).not.toContain("dashed");
  });
});

describe("every draw.io export", () => {
  it("escapes names as HTML text, not only as XML", () => {
    const src = import.meta.glob(["/src/**/*.ts", "/src/**/*.vue", "!/src/**/__tests__/**"], { query: "?raw", import: "default", eager: true }) as Record<string, string>;
    const bad = Object.entries(src).flatMap(([f, s]) => s.split("\n").filter((l) => /html=1/.test(l) && /(value|label|tooltip)="\$\{(esc|escXml|escapeXml)\(/.test(l)).map((l) => `${f}: ${l.trim().slice(0, 80)}`));
    expect(bad).toEqual([]);
  });
});
