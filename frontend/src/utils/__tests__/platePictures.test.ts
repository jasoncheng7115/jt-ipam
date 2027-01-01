import { describe, expect, it } from "vitest";
import { buildSheetDrawio, buildSheetSvg, pictureOf, type Picture } from "../platePictures";
import { buildRacksDrawio, buildRacksSvg } from "../rackGraphicsExport";

const PIC: Picture = { x: 0, y: 28, w: 240, h: 28, body: '<path d="M0 0h10v10z" fill="#123456"/>', viewBox: "0 0 480 44", ratio: "none" };
const RACK = { name: "R1", u_height: 3, kind: "rack", render_row_px: 28, render_row_px_list: [], render_width_px: 240, pictures: { a: PIC },
  devices: [{ device_id: "a", name: "sw & <1>", type: "switch", u_position: 2, u_size: 1, photo: { id: "m", name: "Maker X1" } }, { device_id: "b", name: "srv", type: "server", u_position: 1, u_size: 1 }] };
const parse = (s: string) => { const d = new DOMParser().parseFromString(s, "text/xml"); expect(d.querySelector("parsererror")).toBeNull(); return d; };
const decode = (s: string) => new TextDecoder().decode(Uint8Array.from(atob(s), (c) => c.charCodeAt(0)));

describe("機櫃匯出帶設備圖", () => {
  it("SVG：有圖的畫圖、沒圖的畫色塊；名稱跟著開關", () => {
    const svg = buildRacksSvg([RACK], 0, "left")!.svg;
    parse(svg);
    expect(svg).toContain('viewBox="0 0 480 44"'); expect(svg).toContain("sw &amp; &lt;1&gt;"); expect(svg).toContain(">srv</text>");
    expect(buildRacksSvg([{ ...RACK, hideNames: true }], 0, "left")!.svg).not.toContain("sw &amp;");
  });
  it("draw.io：每台一個物件，帶名稱與型號，圖片是可解開的 SVG、樣式裡沒有多出來的分號", () => {
    const d = parse(buildRacksDrawio([RACK], 0, "left", "t")!), o = d.querySelectorAll("UserObject");
    expect(o.length).toBe(1);
    expect(o[0].getAttribute("name")).toBe("sw & <1>"); expect(o[0].getAttribute("model")).toBe("Maker X1"); expect(o[0].getAttribute("tooltip")).toBe("sw &amp; &lt;1&gt;\nMaker X1");      // draw.io 把說明當 HTML
    const style = o[0].querySelector("mxCell")!.getAttribute("style")!, image = /image=data:image\/svg\+xml,([A-Za-z0-9+/=]+);$/.exec(style);
    expect(image).not.toBeNull(); expect(decode(image![1])).toContain("#123456");
    expect(new Set([...d.querySelectorAll("[id]")].map((x) => x.id)).size).toBe(d.querySelectorAll("[id]").length);
  });
});

describe("單一型號匯出", () => {
  const sheet = { title: "Maker X1", name: "Maker X1", model: "Maker X1", faces: [{ label: "正面", pic: PIC }, { label: "背面", pic: PIC }] };
  it("兩面同一個比例，SVG 與 draw.io 都是合法的 XML", () => {
    const { svg, W, H } = buildSheetSvg(sheet);
    expect(parse(svg).querySelectorAll("svg > svg").length).toBe(2); expect(W).toBeGreaterThan(H);
    expect(parse(buildSheetDrawio(sheet)).querySelectorAll("UserObject").length).toBe(2);
  });
  it("只帶畫圖用的元素，透明的滑鼠感應框與標記不帶", () => {
    const box = document.createElement("div");
    box.innerHTML = '<svg class="faceplate" viewBox="0 0 10 10"><g data-v-1="" transform="rotate(90)"><path d="M0 0" fill="#fff" onclick="x()"/></g><rect data-slot="a"/><text x="1" y="2">A&amp;B</text></svg>';
    const el = box.querySelector("svg")!, r = { left: 10, top: 20, width: 100, height: 50 } as DOMRect;
    el.getBoundingClientRect = () => r;
    const p = pictureOf(el, { left: 0, top: 0 } as DOMRect, 2)!;
    expect([p.x, p.y, p.w, p.h]).toEqual([5, 10, 50, 25]);
    expect(p.body).toBe('<g transform="rotate(90)"><path d="M0 0" fill="#fff"/></g><text x="1" y="2">A&amp;B</text>');
  });
});
