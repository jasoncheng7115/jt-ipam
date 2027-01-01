/**
 * 表格匯出（零相依）：CSV / Markdown / PDF(列印) / ODS / ODT。
 *
 * ODS/ODT 是真正的 OpenDocument（zip 容器）：自己手刻 STORE 模式 zip + CRC32，
 * 不引入 JSZip 等相依。PDF 走瀏覽器列印（開新視窗 → 列印 → 另存 PDF），同樣零相依。
 */

import { logExport, saveBlob, type SaveMeta } from "@/utils/saveFile";

export type ExportFormat = "csv" | "txt" | "md" | "pdf" | "ods" | "odt" | "xlsx";

export interface ExportColumn {
  key: string;
  label: string;
  /** 自帶匯出值：欄位 key 不等於資料欄位名、或畫面用 render 顯示時用（DataTable 欄位寫 exportValue） */
  value?: (row: Record<string, any>) => unknown;
  /** 試算表裡這一格的底色（#rrggbb），例如裝置類型、線的顏色；沒有就照一般的格子 */
  fill?: (row: Record<string, any>) => string | null | undefined;
}

// ── 下載 ──
// 實際存檔與匯出稽核在 utils/saveFile；`exportTable` 進來時已經回報過一次（含列數），
// 這裡不再回報。其他直接呼叫 download 的地方要帶 meta（來源），才會留下稽核。
export function download(filename: string, data: Blob | Uint8Array, mime: string,
                         meta: SaveMeta = { source: "table", audited: true }) {
  saveBlob(filename, data, mime, meta);
}

export function cellText(row: Record<string, any>, col: ExportColumn): string {
  const v = col.value ? col.value(row) : row[col.key];
  if (v == null) return "";
  if (Array.isArray(v)) return v.join(", ");
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

export function xmlEscape(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

// ── CSV ──
/** 開頭是 = + - @ 的文字，試算表會當成公式執行：前面加單引號（後端匯出的 _csv_safe 同一個規則）。
 *  數字、電話、MAC、減號佔位這些看起來不像公式的照原樣。 */
export function csvSafe(s: string): string {
  return /^[=@\t\r]/.test(s) || (/^[+-]/.test(s) && !/^[+-][\d\s.,()%-]*$/.test(s)) ? `'${s}` : s;
}

function toCSV(cols: ExportColumn[], rows: Record<string, any>[]): string {
  const esc = (s: string) => `"${s.replace(/"/g, '""')}"`;
  const head = cols.map((c) => esc(c.label)).join(",");
  const body = rows.map((r) => cols.map((c) => esc(csvSafe(cellText(r, c)))).join(",")).join("\r\n");
  return "﻿" + head + "\r\n" + body;   // BOM → Excel 正確辨識 UTF-8
}

// ── Markdown ──
function toMarkdown(cols: ExportColumn[], rows: Record<string, any>[]): string {
  // 先跳脫反斜線再跳脫 |：不然值結尾的「\」會把後面補上的跳脫吃掉，| 又變回欄位分隔（CodeQL 標出）
  const esc = (s: string) => s.replace(/\\/g, "\\\\").replace(/\|/g, "\\|").replace(/\n/g, " ");
  const head = "| " + cols.map((c) => esc(c.label)).join(" | ") + " |";
  const sep = "| " + cols.map(() => "---").join(" | ") + " |";
  const body = rows.map((r) => "| " + cols.map((c) => esc(cellText(r, c))).join(" | ") + " |").join("\n");
  return [head, sep, body].join("\n") + "\n";
}

// ── TXT（tab 分隔） ──
function toTXT(cols: ExportColumn[], rows: Record<string, any>[]): string {
  const clean = (s: string) => s.replace(/[\t\n\r]/g, " ");
  const head = cols.map((c) => clean(c.label)).join("\t");
  const body = rows.map((r) => cols.map((c) => clean(cellText(r, c))).join("\t")).join("\n");
  return head + "\n" + body + "\n";
}

// ── 試算表的樣式（XLSX 與 ODS 共用同一套：深色標題列、隔行底色、格線、欄寬照內容） ──
const HEAD_FILL = "#1F6B4A", ZEBRA = "#F2F7F4", GRID = "#CBD5D0";
/** 顯示寬度：中日文字算兩格 */
const shown = (s: string) => [...s].reduce((n, c) => n + (c.charCodeAt(0) > 0x2e7f ? 2 : 1), 0);
const widths = (cols: ExportColumn[], rows: Record<string, any>[]) => cols.map((c) => {
  let w = shown(c.label) + 3;                                                    // 標題右邊有篩選按鈕
  for (const r of rows) w = Math.max(w, ...cellText(r, c).split("\n").map(shown));
  return Math.min(60, Math.max(6, w + 2));
});
/** 底色上的字要白還是黑 */
const ink = (hex: string) => { const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)); return r * 0.299 + g * 0.587 + b * 0.114 < 150 ? "#FFFFFF" : "#1F2329"; };
const isHex = (v: unknown): v is string => typeof v === "string" && /^#[0-9a-f]{6}$/i.test(v);
const rawOf = (r: Record<string, any>, c: ExportColumn) => (c.value ? c.value(r) : r[c.key]);
const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
/** 每一列的格子：文字、是不是數字、底色（自己指定的優先，沒有就隔行） */
interface Cell { text: string; num: boolean; fill: string | null }
const gridOf = (cols: ExportColumn[], rows: Record<string, any>[]): Cell[][] => rows.map((r, i) => cols.map((c) => {
  const own = c.fill?.(r);
  return { text: cellText(r, c), num: isNum(rawOf(r, c)), fill: isHex(own) ? own.toUpperCase() : i % 2 ? ZEBRA : null };
}));
/** 工作表名稱：Excel 不收 : \ / ? * [ ]，最多 31 個字 */
const sheetName = (s: string) => s.replace(/[:\\/?*[\]']/g, " ").replace(/\s+/g, " ").trim().slice(0, 31) || "Sheet1";
const colName = (i: number): string => (i >= 26 ? colName(Math.floor(i / 26) - 1) : "") + String.fromCharCode(65 + (i % 26));

// ── XLSX（OOXML，零相依；字串走 inlineStr） ──
export function xlsxFiles(title: string, cols: ExportColumn[], rows: Record<string, any>[]): { name: string; text: string }[] {
  const XML = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>`, MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main", REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships", PKG = "http://schemas.openxmlformats.org/package/2006";
  const grid = gridOf(cols, rows), fills = [...new Set(grid.flat().map((c) => c.fill).filter((f): f is string => !!f))], argb = (h: string) => `FF${h.slice(1)}`;
  const inks = [...new Set(fills.map(ink))], name = sheetName(title), area = `A1:${colName(cols.length - 1)}${rows.length + 1}`, abs = `'${name}'!$A$1:$${colName(cols.length - 1)}$${rows.length + 1}`;
  // 樣式編號：0 預設、1 標題、2 沒有底色，之後每種底色一個
  const styleOf = (c: Cell) => (c.fill ? 3 + fills.indexOf(c.fill) : 2);
  const solid = (h: string) => `<fill><patternFill patternType="solid"><fgColor rgb="${argb(h)}"/><bgColor indexed="64"/></patternFill></fill>`;
  const xf = (font: number, fill: number, align: string) => `<xf numFmtId="0" fontId="${font}" fillId="${fill}" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment ${align}/></xf>`;
  const styles = `${XML}<styleSheet xmlns="${MAIN}"><fonts count="${2 + inks.length}"><font><sz val="11"/><color rgb="FF1F2329"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>${inks.map((c) => `<font><sz val="11"/><color rgb="${argb(c)}"/><name val="Calibri"/></font>`).join("")}</fonts>`
    + `<fills count="${3 + fills.length}"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>${solid(HEAD_FILL)}${fills.map(solid).join("")}</fills>`
    + `<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border>${["left", "right", "top", "bottom"].map((s) => `<${s} style="thin"><color rgb="${argb(GRID)}"/></${s}>`).join("")}<diagonal/></border></borders>`
    + `<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>`
    + `<cellXfs count="${3 + fills.length}"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>${xf(1, 2, 'vertical="center"')}${xf(0, 0, 'vertical="center" wrapText="1"')}${fills.map((c, i) => xf(2 + inks.indexOf(ink(c)), 3 + i, 'vertical="center" wrapText="1"')).join("")}</cellXfs>`
    + `<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`;
  const cell = (at: string, style: number, c: Pick<Cell, "text" | "num">) => (c.num ? `<c r="${at}" s="${style}"><v>${c.text}</v></c>` : `<c r="${at}" s="${style}" t="inlineStr"><is><t xml:space="preserve">${xmlEscape(c.text)}</t></is></c>`);
  const data = `<row r="1" ht="22" customHeight="1">${cols.map((c, i) => cell(`${colName(i)}1`, 1, { text: c.label, num: false })).join("")}</row>`
    + grid.map((r, n) => `<row r="${n + 2}">${r.map((c, i) => cell(`${colName(i)}${n + 2}`, styleOf(c), c)).join("")}</row>`).join("");
  const sheet = `${XML}<worksheet xmlns="${MAIN}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><dimension ref="${area}"/>`
    + `<sheetViews><sheetView workbookViewId="0" showGridLines="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft" activeCell="A2" sqref="A2"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="18"/>`
    + `<cols>${widths(cols, rows).map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join("")}</cols><sheetData>${data}</sheetData><autoFilter ref="${area}"/>`
    + `<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/><pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/></worksheet>`;
  const workbook = `${XML}<workbook xmlns="${MAIN}" xmlns:r="${REL}"><sheets><sheet name="${xmlEscape(name)}" sheetId="1" r:id="rId1"/></sheets>`
    + `<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">${xmlEscape(abs)}</definedName><definedName name="_xlnm.Print_Titles" localSheetId="0">${xmlEscape(`'${name}'!$1:$1`)}</definedName></definedNames></workbook>`;
  const rels = (list: [string, string][]) => `${XML}<Relationships xmlns="${PKG}/relationships">${list.map(([type, to], i) => `<Relationship Id="rId${i + 1}" Type="${REL}/${type}" Target="${to}"/>`).join("")}</Relationships>`;
  const part = (p: string, t: string) => `<Override PartName="/xl/${p}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.${t}+xml"/>`;
  return [
    { name: "[Content_Types].xml", text: `${XML}<Types xmlns="${PKG}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>${part("workbook", "sheet.main")}${part("worksheets/sheet1", "worksheet")}${part("styles", "styles")}</Types>` },
    { name: "_rels/.rels", text: rels([["officeDocument", "xl/workbook.xml"]]) },
    { name: "xl/workbook.xml", text: workbook },
    { name: "xl/_rels/workbook.xml.rels", text: rels([["worksheet", "worksheets/sheet1.xml"], ["styles", "styles.xml"]]) },
    { name: "xl/styles.xml", text: styles },
    { name: "xl/worksheets/sheet1.xml", text: sheet },
  ];
}
function exportXLSX(filename: string, title: string, cols: ExportColumn[], rows: Record<string, any>[]) {
  const enc = new TextEncoder();
  download(filename, zipStore(xlsxFiles(title, cols, rows).map((f) => ({ name: f.name, data: enc.encode(f.text) }))), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
}

// ── PDF（瀏覽器列印） ──
function exportPDF(title: string, cols: ExportColumn[], rows: Record<string, any>[]) {
  const head = cols.map((c) => `<th>${xmlEscape(c.label)}</th>`).join("");
  const body = rows.map((r) =>
    "<tr>" + cols.map((c) => `<td>${xmlEscape(cellText(r, c))}</td>`).join("") + "</tr>",
  ).join("");
  const html = `<!doctype html><html><head><meta charset="utf-8"><title>${xmlEscape(title)}</title>
    <style>
      body{font-family:-apple-system,"PingFang TC","Microsoft JhengHei",sans-serif;padding:16px;font-size:12px}
      h1{font-size:16px}
      table{border-collapse:collapse;width:100%}
      th,td{border:1px solid #999;padding:4px 6px;text-align:left;word-break:break-all}
      th{background:#1F6B4A;color:#fff} tr:nth-child(even) td{background:#F2F7F4} *{-webkit-print-color-adjust:exact;print-color-adjust:exact}
      @media print{@page{margin:12mm}}
    </style></head><body>
    <h1>${xmlEscape(title)}</h1>
    <table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>
    </body></html>`;
  // 隱藏 iframe 觸發列印（不再開 about:blank 分頁），於列印對話框選「另存為 PDF」
  const iframe = document.createElement("iframe");
  iframe.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;";
  document.body.appendChild(iframe);
  const doc = iframe.contentWindow?.document;
  if (!doc) { iframe.remove(); throw new Error("pdf failed"); }
  doc.open(); doc.write(html); doc.close();
  const cw = iframe.contentWindow;
  if (cw) {
    setTimeout(() => {
      cw.focus(); cw.print();
      setTimeout(() => iframe.remove(), 1000);
    }, 250);
  }
}

// ── 手刻 ZIP（STORE 模式）給 ODF 用 ──
const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? (0xEDB88320 ^ (c >>> 1)) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();
function crc32(buf: Uint8Array): number {
  let c = 0xFFFFFFFF;
  for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xFF] ^ (c >>> 8);
  return (c ^ 0xFFFFFFFF) >>> 0;
}
export function zipStore(files: { name: string; data: Uint8Array }[]): Uint8Array {
  const enc = new TextEncoder();
  const parts: Uint8Array[] = [];
  const central: Uint8Array[] = [];
  let offset = 0;
  for (const f of files) {
    const nameB = enc.encode(f.name);
    const crc = crc32(f.data);
    const size = f.data.length;
    const lh = new DataView(new ArrayBuffer(30));
    lh.setUint32(0, 0x04034b50, true);
    lh.setUint16(4, 20, true);
    lh.setUint16(8, 0, true);           // method = store
    lh.setUint16(10, 0, true); lh.setUint16(12, 0x21, true);  // 1980-01-01
    lh.setUint32(14, crc, true);
    lh.setUint32(18, size, true);
    lh.setUint32(22, size, true);
    lh.setUint16(26, nameB.length, true);
    parts.push(new Uint8Array(lh.buffer), nameB, f.data);
    const ch = new DataView(new ArrayBuffer(46));
    ch.setUint32(0, 0x02014b50, true);
    ch.setUint16(4, 20, true); ch.setUint16(6, 20, true);
    ch.setUint16(8, 0, true);           // method = store
    ch.setUint16(10, 0, true); ch.setUint16(12, 0x21, true);
    ch.setUint32(16, crc, true);
    ch.setUint32(20, size, true);
    ch.setUint32(24, size, true);
    ch.setUint16(28, nameB.length, true);
    ch.setUint32(42, offset, true);
    central.push(new Uint8Array(ch.buffer), nameB);
    offset += 30 + nameB.length + size;
  }
  const centralStart = offset;
  let centralSize = 0;
  for (const c of central) centralSize += c.length;
  const eocd = new DataView(new ArrayBuffer(22));
  eocd.setUint32(0, 0x06054b50, true);
  eocd.setUint16(8, files.length, true);
  eocd.setUint16(10, files.length, true);
  eocd.setUint32(12, centralSize, true);
  eocd.setUint32(16, centralStart, true);
  const all = [...parts, ...central, new Uint8Array(eocd.buffer)];
  let total = 0;
  for (const a of all) total += a.length;
  const out = new Uint8Array(total);
  let p = 0;
  for (const a of all) { out.set(a, p); p += a.length; }
  return out;
}

const ODF_NS = ["office", "table", "text", "style"].map((n) => `xmlns:${n}="urn:oasis:names:tc:opendocument:xmlns:${n}:1.0"`).join(" ") + ` xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0"`;
/** ODS／ODT 的檔案內容（mimetype 之外） */
export function odfFiles(kind: "ods" | "odt", title: string, cols: ExportColumn[], rows: Record<string, any>[]): { name: string; text: string }[] {
  const XML = `<?xml version="1.0" encoding="UTF-8"?>`, sheet = kind === "ods", media = `application/vnd.oasis.opendocument.${sheet ? "spreadsheet" : "text"}`;
  const grid = gridOf(cols, rows), fills = [...new Set(grid.flat().map((c) => c.fill).filter((f): f is string => !!f))], wide = widths(cols, rows), total = wide.reduce((a, b) => a + b, 0), name = sheetName(title);
  const style = (id: string, fill: string | null, color: string, bold = false) => `<style:style style:name="${id}" style:family="table-cell"><style:table-cell-properties fo:border="0.5pt solid ${GRID}" fo:padding="0.08cm" style:vertical-align="middle" fo:wrap-option="wrap"${fill ? ` fo:background-color="${fill}"` : ""}/>`
    + (sheet ? `<style:text-properties fo:color="${color}"${bold ? ' fo:font-weight="bold" style:font-weight-asian="bold"' : ""}/>` : "") + `</style:style>`;
  // 文字文件的字色要寫在段落樣式，表格格子的樣式管不到
  const para = (id: string, color: string, bold = false) => (sheet ? "" : `<style:style style:name="${id}" style:family="paragraph"><style:text-properties fo:color="${color}" fo:font-size="9pt"${bold ? ' fo:font-weight="bold"' : ""}/></style:style>`);
  const auto = `<office:automatic-styles><style:style style:name="ta" style:family="table"${sheet ? ' style:master-page-name="Default"' : ""}><style:table-properties ${sheet ? 'table:display="true"' : 'style:width="17cm" table:align="margins"'}/></style:style>`
    + wide.map((w, i) => `<style:style style:name="co${i}" style:family="table-column"><style:table-column-properties style:column-width="${(sheet ? w * 0.2 : (w / total) * 17).toFixed(2)}cm"/></style:style>`).join("")
    + `<style:style style:name="ro" style:family="table-row"><style:table-row-properties ${sheet ? 'style:row-height="0.65cm" style:use-optimal-row-height="false"' : ""}/></style:style>`
    + `<style:style style:name="rb" style:family="table-row"><style:table-row-properties ${sheet ? 'style:row-height="0.5cm" style:use-optimal-row-height="true"' : ""}/></style:style>`
    + style("head", HEAD_FILL, "#FFFFFF", true) + style("plain", null, "#1F2329") + fills.map((f, i) => style(`f${i}`, f, ink(f))).join("")
    + para("phead", "#FFFFFF", true) + para("pplain", "#1F2329") + fills.map((f, i) => para(`pf${i}`, ink(f))).join("") + `</office:automatic-styles>`;
  const cell = (c: Pick<Cell, "text" | "num">, id: string) => `<table:table-cell table:style-name="${id}" office:value-type="${c.num ? "float" : "string"}"${c.num ? ` office:value="${c.text}"` : ""}>${c.text.split("\n").map((l) => `<text:p${sheet ? "" : ` text:style-name="p${id}"`}>${xmlEscape(l)}</text:p>`).join("")}</table:table-cell>`;
  const table = `<table:table table:name="${xmlEscape(name)}" table:style-name="ta">${wide.map((_w, i) => `<table:table-column table:style-name="co${i}"/>`).join("")}<table:table-header-rows><table:table-row table:style-name="ro">${cols.map((c) => cell({ text: c.label, num: false }, "head")).join("")}</table:table-row></table:table-header-rows>`
    + grid.map((r) => `<table:table-row table:style-name="rb">${r.map((c) => cell(c, c.fill ? `f${fills.indexOf(c.fill)}` : "plain")).join("")}</table:table-row>`).join("") + `</table:table>`;
  const at = `'${name}'`, body = sheet
    ? `<office:spreadsheet>${table}<table:database-ranges><table:database-range table:name="list" table:target-range-address="${xmlEscape(`${at}.A1:${at}.${colName(cols.length - 1)}${rows.length + 1}`)}" table:display-filter-buttons="true"/></table:database-ranges></office:spreadsheet>`
    : `<office:text><text:h text:outline-level="1">${xmlEscape(title)}</text:h>${table}</office:text>`;
  const item = (n: string, type: string, v: string | number) => `<config:config-item config:name="${n}" config:type="${type}">${v}</config:config-item>`;
  const files = [{ name: "content.xml", text: `${XML}<office:document-content ${ODF_NS} office:version="1.2">${auto}<office:body>${body}</office:body></office:document-content>` }];
  if (sheet) files.push(
    // 橫式、縮到一頁寬
    { name: "styles.xml", text: `${XML}<office:document-styles ${ODF_NS} office:version="1.2"><office:automatic-styles><style:page-layout style:name="pm"><style:page-layout-properties fo:page-width="29.7cm" fo:page-height="21cm" style:print-orientation="landscape" fo:margin="1cm" style:scale-to-X="1" style:scale-to-Y="0"/></style:page-layout></office:automatic-styles><office:master-styles><style:master-page style:name="Default" style:page-layout-name="pm"/></office:master-styles></office:document-styles>` },
    // 標題列凍結
    { name: "settings.xml", text: `${XML}<office:document-settings ${ODF_NS} office:version="1.2"><office:settings><config:config-item-set config:name="ooo:view-settings"><config:config-item-map-indexed config:name="Views"><config:config-item-map-entry><config:config-item-map-named config:name="Tables"><config:config-item-map-entry config:name="${xmlEscape(name)}">${item("VerticalSplitMode", "short", 2)}${item("VerticalSplitPosition", "int", 1)}${item("ActiveSplitRange", "short", 2)}${item("PositionBottom", "int", 1)}</config:config-item-map-entry></config:config-item-map-named></config:config-item-map-entry></config:config-item-map-indexed></config:config-item-set></office:settings></office:document-settings>`.replace("<office:document-settings ", '<office:document-settings xmlns:ooo="http://openoffice.org/2004/office" ') });
  return [...files, { name: "META-INF/manifest.xml", text: `${XML}<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2"><manifest:file-entry manifest:full-path="/" manifest:media-type="${media}"/>${files.map((f) => `<manifest:file-entry manifest:full-path="${f.name}" manifest:media-type="text/xml"/>`).join("")}</manifest:manifest>` }];
}

function exportODF(kind: "ods" | "odt", filename: string, title: string, cols: ExportColumn[], rows: Record<string, any>[]) {
  const enc = new TextEncoder(), media = `application/vnd.oasis.opendocument.${kind === "ods" ? "spreadsheet" : "text"}`;
  // mimetype 必須是第一個 entry 且 STORE（手刻 zip 全部 STORE，滿足此要求）
  download(filename, zipStore([{ name: "mimetype", data: enc.encode(media) }, ...odfFiles(kind, title, cols, rows).map((f) => ({ name: f.name, data: enc.encode(f.text) }))]), media);
}

/** 主入口：依格式匯出。filename 不含副檔名。 */
export function exportTable(
  format: ExportFormat,
  filenameBase: string,
  cols: ExportColumn[],
  rows: Record<string, any>[],
  title?: string,
) {
  const ttl = title || filenameBase;
  // 一次匯出回報一筆稽核（PDF 走列印不經過下載，也要在這裡記）
  logExport(filenameBase, `${filenameBase}.${format}`, rows.length);
  switch (format) {
    case "csv":
      download(`${filenameBase}.csv`, toCSVBlob(cols, rows), "text/csv;charset=utf-8");
      return;
    case "txt":
      download(`${filenameBase}.txt`, new TextEncoder().encode(toTXT(cols, rows)), "text/plain;charset=utf-8");
      return;
    case "xlsx":
      exportXLSX(`${filenameBase}.xlsx`, ttl, cols, rows);
      return;
    case "md":
      download(`${filenameBase}.md`, new TextEncoder().encode(toMarkdown(cols, rows)), "text/markdown");
      return;
    case "pdf":
      exportPDF(ttl, cols, rows);
      return;
    case "ods":
      exportODF("ods", `${filenameBase}.ods`, ttl, cols, rows);
      return;
    case "odt":
      exportODF("odt", `${filenameBase}.odt`, ttl, cols, rows);
      return;
  }
}

function toCSVBlob(cols: ExportColumn[], rows: Record<string, any>[]): Blob {
  return new Blob([toCSV(cols, rows)], { type: "text/csv;charset=utf-8" });
}

/** 從 naive DataTable columns 萃取可匯出的 {key,label}（略過 selection / 操作欄）。 */
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** render 的結果（字串、數字、VNode、元件的預設插槽）→ 純文字 */
function renderedText(v: any, depth = 0): string {
  if (v == null || typeof v === "boolean" || depth > 8) return "";
  if (typeof v === "string" || typeof v === "number") return String(v);
  if (Array.isArray(v)) return v.map((x) => renderedText(x, depth + 1)).filter(Boolean).join(" ");
  if (typeof v === "object") {
    const ch = v.children;
    if (typeof ch === "string") return ch;
    if (Array.isArray(ch)) return renderedText(ch, depth + 1);
    if (ch && typeof ch === "object" && typeof ch.default === "function") {
      try { return renderedText(ch.default(), depth + 1); } catch { return ""; }
    }
  }
  return "";
}

/**
 * 關聯欄位（`provider_id`、`customer_id`…）資料裡是 UUID，畫面靠 render 換成名稱；匯出只拿 key 的話
 * 就會輸出 UUID（issue #50：電路的供應商、類型匯出成一串編碼）。原始值是 UUID 而且欄位有 render 時，
 * 改用畫面上的文字；找不到名稱（畫面顯示「—」）就留空。其他原始值照舊（例如 MAC 欄畫面上多一行廠商）。
 */
function uuidAsRendered(key: string, render: (row: any, index: number) => unknown) {
  return (row: Record<string, any>): unknown => {
    const raw = row[key];
    if (typeof raw !== "string" || !UUID_RE.test(raw)) return raw;
    let text = "";
    try { text = renderedText(render(row, 0)).trim(); } catch { text = ""; }
    return text === "—" ? "" : text;
  };
}

export function columnsForExport(tableColumns: any[]): ExportColumn[] {
  const out: ExportColumn[] = [];
  for (const c of tableColumns) {
    if (!c || c.type === "selection" || c.type === "expand") continue;
    if (!c.key || c.key === "actions") continue;
    // title 可能是字串或 () => string（i18n 欄位多為函式）→ 呼叫取翻譯後標題，失敗才退回 key
    let label: unknown = c.title;
    if (typeof c.title === "function") {
      try { label = c.title(); } catch { label = c.key; }
    }
    if (label == null || typeof label === "object") label = c.key;
    const value = typeof c.exportValue === "function" ? c.exportValue
      : typeof c.render === "function" ? uuidAsRendered(String(c.key), c.render) : undefined;
    out.push({ key: String(c.key), label: String(label), ...(value ? { value } : {}) });
  }
  return out;
}

/** 替 DataTable 欄位加上匯出值（DataTableColumns 的型別不認得 exportValue，直接寫會型別錯誤）。 */
export function withExportValue<C>(col: C, fn: (row: any) => unknown): C {
  return Object.assign(col as object, { exportValue: fn }) as C;
}
