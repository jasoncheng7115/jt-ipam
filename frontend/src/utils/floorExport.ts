/**
 * 平面圖匯出：SVG、PNG、列印。內容用跟畫面同一個 FloorScene 另外畫一次（跟目前縮放到哪裡無關，整個房間都在），
 * 加上標題與圖例。匯出與列印一律用淺色：貼進文件、印在紙上都看得清楚。
 */
import { h, render } from "vue";
import FloorScene, { type SceneRack } from "@/components/floorplan/FloorScene.vue";
import type { Canvas, FloorItem } from "@/utils/floorplan";
import type { FloorTheme } from "@/utils/floorStyle";
import { esc } from "@/utils/graphSvg";
import { logExport, saveBlob } from "@/utils/saveFile";

export interface FloorExport {
  title: string; subtitle: string; canvas: Canvas; items: FloorItem[]; racks: Map<string, SceneRack>; theme: FloorTheme;
  fill: Map<string, string>; objectNames: Record<string, string>; legend: { color: string; label: string }[]; legendTitle: string;
  /** 底圖內容（data: 網址，匯出的檔案才能獨立存在） */ image: string | null; opacity: number;
}
const FONT = "-apple-system, BlinkMacSystemFont, 'PingFang TC', 'Microsoft JhengHei', 'Noto Sans TC', 'Helvetica Neue', Arial, sans-serif";

export function buildFloorSvg(o: FloorExport): { svg: string; w: number; h: number } {
  const T = o.theme;
  // 機櫃至少 90 px 寬名稱才看得到；很大的房間限制在 6000 px 以內
  const k = o.canvas.real ? Math.min(0.15, 6000 / Math.max(o.canvas.w, o.canvas.h)) : Math.max(1, 1600 / o.canvas.w);
  const pad = o.canvas.real ? 200 * k + 14 : 16, head = 66, w = Math.max(480, o.canvas.w * k + pad * 2);
  const x0 = (w - o.canvas.w * k) / 2;
  const host = document.createElement("div");
  render(h(FloorScene, { canvas: o.canvas, items: o.items, racks: o.racks, theme: T, k, fill: o.fill, objectNames: o.objectNames,
                         image: o.image, opacity: o.opacity }), host);
  const scene = [...host.children].map((c) => new XMLSerializer().serializeToString(c)).join("")
    .replace(/ xmlns="http:\/\/www\.w3\.org\/1999\/xhtml"/g, "");
  render(null, host);
  // 圖例：放不下就換行
  const size = (s: string) => [...s].reduce((n, c) => n + (c.charCodeAt(0) > 0x2e7f ? 13 : 7.4), 0);
  let lx = 20, ly = 0;
  const cells = (o.legend.length ? [{ color: "", label: o.legendTitle }, ...o.legend] : []).map((l) => {
    const cw = size(l.label) + (l.color ? 38 : 18);
    if (lx + cw > w - 12) { lx = 20; ly += 24; }
    const g = `<g transform="translate(${lx} ${ly})">${l.color ? `<rect width="14" height="14" rx="3" fill="${l.color}" stroke="${T.border}" stroke-width="0.8"/>` : ""}`
      + `<text x="${l.color ? 20 : 0}" y="12" font-size="13" fill="${l.color ? T.text : T.muted}">${esc(l.label)}</text></g>`;
    lx += cw; return g;
  });
  const foot = cells.length ? ly + 40 : 12;
  const y0 = head + pad, H = y0 + o.canvas.h * k + pad + foot;
  return {
    w: Math.ceil(w), h: Math.ceil(H),
    svg: `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="${Math.ceil(w)}" height="${Math.ceil(H)}" viewBox="0 0 ${Math.ceil(w)} ${Math.ceil(H)}" font-family="${esc(FONT)}">`
      + `<rect width="100%" height="100%" fill="#ffffff"/>`
      + `<text x="20" y="32" font-size="20" font-weight="700" fill="${T.text}">${esc(o.title)}</text>`
      + `<text x="20" y="54" font-size="13" fill="${T.muted}">${esc(o.subtitle)}</text>`
      + `<g transform="translate(${x0} ${y0}) scale(${k})">${scene}</g>`
      + `<g transform="translate(0 ${y0 + o.canvas.h * k + pad + 8})">${cells.join("")}</g></svg>`,
  };
}

const safe = (s: string) => s.replace(/[\\/:*?"<>|\s]+/g, "-") || "floor-plan";

export async function exportFloor(kind: "svg" | "png" | "print", o: FloorExport): Promise<void> {
  const r = buildFloorSvg(o), name = `${safe(o.title)}-floor-plan`, rows = o.items.filter((i) => i.kind === "rack").length;
  if (kind === "svg") {
    saveBlob(`${name}.svg`, new Blob([r.svg], { type: "image/svg+xml" }), "image/svg+xml", { source: "floor-plan", rows });
    return;
  }
  if (kind === "print") { printSvg(r, o.title); logExport("floor-plan", `${name}.pdf`, rows); return; }
  const img = new Image();
  await new Promise<void>((ok, bad) => {
    img.onload = () => ok(); img.onerror = () => bad(new Error("svg"));
    img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(r.svg)}`;
  });
  const s = Math.min(2, 8000 / Math.max(r.w, r.h)), cv = document.createElement("canvas");
  cv.width = Math.round(r.w * s); cv.height = Math.round(r.h * s);
  cv.getContext("2d")!.drawImage(img, 0, 0, cv.width, cv.height);
  const blob = await new Promise<Blob | null>((ok) => cv.toBlob(ok, "image/png"));
  if (!blob) throw new Error("png");
  saveBlob(`${name}.png`, blob, "image/png", { source: "floor-plan", rows });
}

/** 用隱藏的 iframe 列印：只印這張圖，不印整個網頁；縮放到一頁、方向照圖的比例 */
function printSvg(r: { svg: string; w: number; h: number }, title: string): void {
  const f = document.createElement("iframe");
  f.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0";
  f.setAttribute("aria-hidden", "true");
  document.body.appendChild(f);
  const doc = f.contentDocument!, win = f.contentWindow!;
  doc.open();
  doc.write(`<!doctype html><html><head><meta charset="utf-8"><title>${esc(title)}</title><style>`
    + `@page{size:${r.w >= r.h ? "landscape" : "portrait"};margin:10mm}html,body{margin:0;-webkit-print-color-adjust:exact;print-color-adjust:exact}`
    + `svg{display:block;width:100%;height:auto;max-height:96vh}</style></head><body>${r.svg}</body></html>`);
  doc.close();
  setTimeout(() => { win.focus(); win.print(); setTimeout(() => f.remove(), 60_000); }, 150);
}
