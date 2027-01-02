/**
 * 接線圖匯出成 draw.io：每一台設備是一個可以選、可以搬的物件（帶名稱與型號），每一條線是真的連接線，
 * 兩端黏在設備的孔上，所以在 draw.io 搬動設備時線會跟著走。線標、兩端與類型寫在物件的資料裡。
 */
import { rackTypeHex } from "@/utils/rackColors";
import { drawioFile, drawioImage, drawioObject, esc, escHtmlLabel } from "@/utils/platePictures";
import type { Drawn, Pt } from "./route";
import { namesOf, type Box, type StagePanel } from "./stage";

export interface ExportWire { drawn: Drawn; color: string; planned: boolean; power?: boolean; tag: string | null; /** 起點、終點在哪一台（畫面上沒有就 null） */ on: [string, string | null]; data: Record<string, string> }
export interface DrawioInput { title: string; panels: StagePanel[]; wires: ExportWire[]; text: number; /** 這一面的標題，例如「HQ-A01 · 正面」 */ caption: (p: StagePanel) => string; colors: (p: StagePanel) => { shell: string; edge: string; inner: string } }

const r1 = (n: number) => Math.round(n * 10) / 10, DOT = 3.6;
const image = (x: number, y: number, w: number, h: number, body: string) => ({ x: 0, y: 0, w: r1(w), h: r1(h), viewBox: `${r1(x)} ${r1(y)} ${r1(w)} ${r1(h)}`, ratio: "none", body });
const label = (id: string, v: string, x: number, y: number, w: number, size: number, align: string, bold = false) => `<mxCell id="${id}" value="${escHtmlLabel(v)}" style="text;html=1;align=${align};verticalAlign=middle;fontSize=${r1(size)};fontStyle=${bold ? 1 : 0};fontColor=#1F2329;spacing=0;" vertex="1" parent="1"><mxGeometry x="${r1(x)}" y="${r1(y - size)}" width="${r1(w)}" height="${r1(size * 2)}" as="geometry"/></mxCell>`;

/** 機櫃（或層架）本身：一張圖，不擋選取設備 */
function frame(p: StagePanel, c: { shell: string; edge: string; inner: string }, over: boolean, text: number): string {
  const open = p.open && `<g transform="translate(${r1(p.left)} ${r1(p.top)}) scale(${p.open.sx} ${p.open.sy})">${over ? p.open.over : p.open.under}</g>`;
  if (over) return open || "";
  return (open || `<rect x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" rx="4" fill="${c.shell}" stroke="${c.edge}" stroke-width="2"/><rect x="${p.left}" y="${p.top}" width="${p.right - p.left}" height="${p.bottom - p.top}" fill="${c.inner}" stroke="${c.edge}"/>`)
    + p.rows.map((r) => `${p.open ? "" : `<path d="M${r1(p.left)} ${r1(r.y + r.h)}H${r1(p.right)}" stroke="${c.edge}" stroke-width="0.6" opacity="0.4"/>`}<text x="${r1(p.left + 5)}" y="${r1(r.y + r.h / 2)}" font-size="${p.shelf ? r1(text * 0.8) : 11}" fill="#7a828c" font-family="sans-serif" dominant-baseline="central">${esc(r.label)}</text>`).join("");
}

export function buildWiringDrawio(o: DrawioInput): string {
  const cells: string[] = [], boxes: { id: string; panel: number; box: Box }[] = [], late: string[] = [];
  o.panels.forEach((p, i) => {
    const top = Math.min(p.y, ...p.boxes.map((b) => b.y)) - 4, size = { x: p.x - 2, y: top, w: p.w + 4, h: p.y + p.h + 30 - top };
    const put = (id: string, body: string) => `<mxCell id="${id}" value="" style="shape=image;imageAspect=0;image=${drawioImage(image(size.x, size.y, size.w, size.h, body))};" vertex="1" parent="1"><mxGeometry x="${r1(size.x)}" y="${r1(size.y)}" width="${r1(size.w)}" height="${r1(size.h)}" as="geometry"/></mxCell>`;
    const c = o.colors(p);
    cells.push(label(`cap${i}`, o.caption(p), p.left, p.cap - o.text * 0.4, p.right - p.left, o.text * 1.4, "center", true), put(`rack${i}`, frame(p, c, false, o.text)));
    p.boxes.forEach((b, n) => {
      const id = `d${i}_${n}`, body = b.drawn ? `<g transform="${b.transform}">${b.shapes.map((s) => `<path d="${s.d}" fill="${s.fill ?? "none"}"${s.stroke ? ` stroke="${s.stroke}" stroke-width="${s.sw ?? 1}"` : ""}/>`).join("")}</g>`
        : `<rect x="${b.x + 1}" y="${b.y + 1}" width="${b.w - 2}" height="${b.h - 2}" rx="2" fill="${rackTypeHex(b.type)}"/>${b.holes.map((q) => `<rect x="${r1(q.x - q.w / 2)}" y="${r1(q.y - q.h / 2)}" width="${r1(q.w)}" height="${r1(q.h)}" rx="1.5" fill="#1d2126" stroke="#e8ebef" stroke-width="0.9"/>`).join("")}`;
      boxes.push({ id, panel: i, box: b });
      cells.push(drawioObject(id, image(b.x, b.y, b.w, b.h, body), b.x, b.y, { label: b.side ? b.name : "", name: b.name, type: b.type, model: b.model ?? undefined }));
    });
    if (p.open?.over) cells.push(put(`over${i}`, frame(p, c, true, o.text)));
    namesOf(p.boxes, o.text * 1.25).forEach((n, k) => cells.push(label(`n${i}_${k}`, n.full, p.x - 8 - 420, n.y, 420, o.text, "right")));
  });
  o.wires.forEach((w, i) => {
    const pts = w.drawn.pts, z = pts[pts.length - 1];
    /** 線頭：設備裡的一個小圓點，座標相對於設備 */
    const end = (k: 0 | 1, q: Pt): string => {
      const at = boxes.find((b) => b.box.id === w.on[k] && q.x >= b.box.x - 2 && q.x <= b.box.x + b.box.w + 2 && q.y >= b.box.y - 2 && q.y <= b.box.y + b.box.h + 2), id = `w${i}${k ? "b" : "a"}`;
      late.push(`<mxCell id="${id}" value="" style="ellipse;html=1;fillColor=${w.color};strokeColor=#FFFFFF;" vertex="1" parent="${at?.id ?? "1"}"><mxGeometry x="${r1(q.x - (at?.box.x ?? 0) - DOT)}" y="${r1(q.y - (at?.box.y ?? 0) - DOT)}" width="${DOT * 2}" height="${DOT * 2}" as="geometry"/></mxCell>`);
      return id;
    };
    const a = end(0, pts[0]);
    let b: string;
    if (w.drawn.tag) { b = `w${i}t`; late.push(label(b, w.tag ?? "", w.drawn.tag.x + 3, w.drawn.tag.y, Math.max(40, (w.tag ?? "").length * o.text * 0.62), o.text * 0.95, "left")); } else b = end(1, z);
    const data = Object.entries(w.data).filter(([, v]) => v).map(([k, v]) => ` ${k}="${esc(v)}"`).join("");
    late.push(`<UserObject label="" tooltip="${escHtmlLabel([w.data.cable, `${w.data.from} ↔ ${w.data.to}`].filter(Boolean).join("\n"))}"${data} id="w${i}"><mxCell style="endArrow=none;startArrow=none;html=1;rounded=1;arcSize=8;strokeWidth=${w.power ? 4 : 2.8};strokeColor=${w.color};${w.planned ? "dashed=1;dashPattern=3 2;" : ""}${w.drawn.tag ? "entryX=0;entryY=0.5;entryDx=0;entryDy=0;" : ""}" edge="1" parent="1" source="${a}" target="${b}"><mxGeometry relative="1" as="geometry"><Array as="points">${pts.slice(1, w.drawn.tag ? undefined : -1).map((q) => `<mxPoint x="${r1(q.x)}" y="${r1(q.y)}"/>`).join("")}</Array></mxGeometry></mxCell></UserObject>`);
  });
  return drawioFile(o.title, [...cells, ...late]);
}
