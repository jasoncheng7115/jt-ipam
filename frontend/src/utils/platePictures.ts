/**
 * 匯出用的設備圖：直接取畫面上已經畫好的那一份（配置、擴充卡、蓋板、疊放的位置都已經算好），不另外再算一次。
 * SVG 與 draw.io 用同一份圖；draw.io 每一台是一個可以點選、帶名稱與型號的物件。
 */
import { saveBlob } from "@/utils/saveFile";

export interface Picture { x: number; y: number; w: number; h: number; /** SVG 內容（不含最外層標籤）；上傳的照片則是 href */ body?: string; viewBox?: string; ratio?: string; href?: string; /** 圖沒有底色（線稿）或沒蓋滿，底下要先鋪類型的顏色 */ back?: boolean }

export function esc(s: string): string {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
/** draw.io 的文字（style 有 html=1 的 value、label 與 tooltip）：那裡是 HTML，所以先跳脫成 HTML、再跳脫成 XML 屬性；只做一次的話，名稱裡的標籤會被當成 HTML */
export const escHtmlLabel = (s: string) => esc(esc(s)).replace(/\n/g, "&#10;");
const b64 = (s: string) => btoa(Array.from(new TextEncoder().encode(s), (c) => String.fromCharCode(c)).join(""));
const r1 = (n: number) => Math.round(n * 100) / 100;

const KEEP = ["d", "fill", "stroke", "stroke-width", "transform", "x", "y", "font-size", "font-weight", "font-family", "text-anchor", "dominant-baseline", "textLength", "lengthAdjust"];
/** 只留畫圖需要的元素與屬性（滑過插槽用的透明框、Vue 的標記都不帶） */
function bodyOf(el: Element): string {
  let out = "";
  for (const c of Array.from(el.children)) {
    if (!["g", "path", "text"].includes(c.tagName)) continue;
    const at = KEEP.filter((k) => c.hasAttribute(k)).map((k) => ` ${k}="${esc(c.getAttribute(k)!)}"`).join("");
    out += c.tagName === "path" ? `<path${at}/>` : `<${c.tagName}${at}>${c.tagName === "text" ? esc(c.textContent ?? "") : bodyOf(c)}</${c.tagName}>`;
  }
  return out;
}

/** 畫面上的一張設備圖（自己畫的 SVG，或使用者上傳的照片）；`from` 是座標的原點，`zoom` 是畫面縮放 */
export function pictureOf(el: SVGSVGElement | HTMLImageElement, from: DOMRect, zoom = 1, line = false): Picture | null {
  const r = el.getBoundingClientRect();
  if (r.width < 1 || r.height < 1) return null;
  const at = { x: r1((r.left - from.left) / zoom), y: r1((r.top - from.top) / zoom), w: r1(r.width / zoom), h: r1(r.height / zoom) };
  if (el instanceof HTMLImageElement) {
    if (!el.naturalWidth) return null;
    const c = document.createElement("canvas"), k = Math.min(1, 1600 / el.naturalWidth);
    c.width = Math.round(el.naturalWidth * k); c.height = Math.round(el.naturalHeight * k);
    c.getContext("2d")?.drawImage(el, 0, 0, c.width, c.height);
    return { ...at, href: c.toDataURL("image/png") };
  }
  return { ...at, body: bodyOf(el), viewBox: el.getAttribute("viewBox") ?? `0 0 ${at.w} ${at.h}`, ratio: el.getAttribute("preserveAspectRatio") ?? "xMidYMid meet", back: line || el.classList.contains("fp-narrow") };
}

/** 機櫃圖上每一台的設備圖：裝置 id → 圖。原點是設備區的左上角（第一列的上緣） */
export function rackPictures(root: HTMLElement | null | undefined, line: boolean): Record<string, Picture> {
  const row = root?.querySelector<HTMLElement>(".u-row"), out: Record<string, Picture> = {};
  if (!root || !row) return out;
  const from = row.getBoundingClientRect(), zoom = from.width / (row.offsetWidth || from.width) || 1;
  for (const el of root.querySelectorAll<SVGSVGElement | HTMLImageElement>("[data-dev] svg.faceplate, [data-dev] img")) {
    const host = el.closest<HTMLElement>("[data-dev]")!, p = host.classList.contains("is-ghost") ? null : pictureOf(el, from, zoom, line);
    if (p) out[host.dataset.dev!] ??= p;
  }
  return out;
}

/** 放進 SVG 的一張圖 */
export function pictureSvg(p: Picture, x: number, y: number): string {
  const box = `x="${r1(x)}" y="${r1(y)}" width="${p.w}" height="${p.h}"`;
  return p.href ? `<image ${box} href="${p.href}" preserveAspectRatio="none"/>` : `<svg ${box} viewBox="${p.viewBox}" preserveAspectRatio="${p.ratio}" overflow="visible">${p.body}</svg>`;
}
/** draw.io 的圖片寫法：樣式用分號分隔，所以資料網址不寫 `;base64` */
export function drawioImage(p: Picture): string {
  if (p.href) return p.href.replace(";base64", "");
  return `data:image/svg+xml,${b64(`<svg xmlns="http://www.w3.org/2000/svg" width="${p.w}" height="${p.h}" viewBox="${p.viewBox}" preserveAspectRatio="${p.ratio}">${p.body}</svg>`)}`;
}
/** draw.io 的一個物件：點得到，滑過看得到名稱與型號，也能在「編輯資料」裡看。`points=[]`：不放邊上的連接點，設備很薄，留著的話一拖就變成拉出一條新線 */
export function drawioObject(id: string, p: Picture, x: number, y: number, o: { label: string; name: string; type?: string; model?: string; back?: string; align?: string }): string {
  const tip = [o.name, o.model].filter(Boolean).join("\n"), data = Object.entries({ name: o.name, type: o.type, model: o.model }).filter(([, v]) => v).map(([k, v]) => ` ${k}="${esc(v!)}"`).join("");
  const size = Math.max(5, Math.min(10, Math.floor((p.w / ([...o.label].length * 0.62 || 1)) * 2) / 2));      // 窄的（刀鋒伺服器）名稱縮小，不蓋到隔壁
  const label = `verticalLabelPosition=middle;labelPosition=center;verticalAlign=middle;align=${o.align ?? "center"};spacingLeft=6;spacingRight=6;fontSize=${size};fontStyle=1;fontColor=#FFFFFF;labelBackgroundColor=#1F2329;`;
  return `<UserObject label="${escHtmlLabel(o.label)}" tooltip="${escHtmlLabel(tip)}"${data} id="${id}"><mxCell style="shape=image;html=1;imageAspect=0;points=[];${label}${o.back ? `imageBackground=${o.back};` : ""}image=${drawioImage(p)};" vertex="1" parent="1"><mxGeometry x="${r1(x)}" y="${r1(y)}" width="${p.w}" height="${p.h}" as="geometry"/></mxCell></UserObject>`;
}
export const drawioFile = (title: string, cells: string[]) => `<mxfile host="jt-ipam"><diagram name="${esc(title)}"><mxGraphModel dx="800" dy="600" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>${cells.join("")}</root></mxGraphModel></diagram></mxfile>`;

/** SVG 轉 PNG。太大的圖降低倍率，不超過瀏覽器畫布的上限（超過時會得到一張空白圖） */
export async function svgToPng(svg: string, W: number, H: number, scale = 2): Promise<Blob | null> {
  const k = Math.min(scale, 16000 / W, 16000 / H, Math.sqrt(120e6 / (W * H))), img = new Image();
  await new Promise((ok, bad) => { img.onload = ok; img.onerror = bad; img.src = `data:image/svg+xml;base64,${b64(svg)}`; });
  const c = document.createElement("canvas");
  c.width = Math.round(W * k); c.height = Math.round(H * k);
  const ctx = c.getContext("2d");
  if (!ctx) return null;
  ctx.scale(k, k); ctx.drawImage(img, 0, 0);
  return new Promise((ok) => c.toBlob(ok, "image/png"));
}

export interface Face { label: string; pic: Picture }
export interface Sheet { title: string; name: string; type?: string; model?: string; faces: Face[] }
const PAD = 20, HEAD = 30, CAP = 22, FACE_W = 1100, FACE_H = 1300;
/** 一台裝置（或一個型號）的每一面排成一張，全部用同一個比例：扁的由上到下，高的（直立主機、長條 PDU）左右並排 */
function place(s: Sheet) {
  const mw = Math.max(...s.faces.map((f) => f.pic.w), 1), mh = Math.max(...s.faces.map((f) => f.pic.h), 1), beside = mh > mw * 0.6, k = Math.min((beside ? FACE_W / 2 : FACE_W) / mw, FACE_H / mh);
  let x = PAD, y = PAD + HEAD, W = 0, H = 0;
  const faces = s.faces.map((f) => {
    const pic = { ...f.pic, w: r1(f.pic.w * k), h: r1(f.pic.h * k) }, at = { ...f, pic, x, y: y + CAP + (beside ? r1(mh * k) - pic.h : 0) };
    W = Math.max(W, at.x + pic.w + PAD); H = Math.max(H, at.y + pic.h + PAD);
    if (beside) x += Math.max(pic.w, 60) + PAD * 2; else y += CAP + pic.h + PAD;
    return at;
  });
  return { faces, W: Math.ceil(Math.max(W, s.title.length * 11 + 2 * PAD)), H: Math.ceil(H) };
}
export function buildSheetSvg(s: Sheet): { svg: string; W: number; H: number } {
  const { faces, W, H } = place(s);
  return { W, H, svg: `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" font-family="sans-serif"><rect width="${W}" height="${H}" fill="#ffffff"/><text x="${PAD}" y="${PAD + 14}" font-size="18" font-weight="bold" fill="#1f2937">${esc(s.title)}</text>${faces.map((f) => `<text x="${f.x}" y="${f.y - 7}" font-size="13" fill="#6b7280">${esc(f.label)}</text>${pictureSvg(f.pic, f.x, f.y)}`).join("")}</svg>` };
}
export function buildSheetDrawio(s: Sheet): string {
  const { faces } = place(s), text = (id: string, v: string, x: number, y: number, size: number, bold: boolean) => `<mxCell id="${id}" value="${escHtmlLabel(v)}" style="text;html=1;align=left;verticalAlign=middle;fontSize=${size};fontStyle=${bold ? 1 : 0};fontColor=${bold ? "#1F2937" : "#6B7280"};" vertex="1" parent="1"><mxGeometry x="${x}" y="${y}" width="${Math.max(80, v.length * size)}" height="20" as="geometry"/></mxCell>`;
  return drawioFile(s.title, [text("title", s.title, PAD, PAD, 16, true), ...faces.flatMap((f, i) => [text(`cap${i}`, f.label, f.x, f.y - CAP, 12, false), drawioObject(`face${i}`, f.pic, f.x, f.y, { label: "", name: `${s.name} (${f.label})`, type: s.type, model: s.model })])]);
}
export async function exportSheet(fmt: "svg" | "png" | "drawio", s: Sheet, filename: string): Promise<void> {
  const save = (b: Blob, ext: string) => saveBlob(`${filename}.${ext}`, b, b.type, { source: "device-plate" });
  if (fmt === "drawio") return void save(new Blob([buildSheetDrawio(s)], { type: "application/xml" }), "drawio");
  const { svg, W, H } = buildSheetSvg(s);
  if (fmt === "svg") return void save(new Blob([svg], { type: "image/svg+xml" }), "svg");
  const png = await svgToPng(svg, W, H);
  if (png) save(png, "png");
}
