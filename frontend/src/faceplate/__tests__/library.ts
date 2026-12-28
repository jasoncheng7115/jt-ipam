/** 測試用的型號庫：倉庫內附的快照＋後端的規格更正檔（device_model_fixes.txt；規則見 device_library_extra.py 的 patch）。
 *  寫在 Python 裡的 FIXES 沒有套，那幾個型號測試自己列出來。 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { gunzipSync } from "node:zlib";
import type { PlateModel } from "../index";

type Item = { name: string; type?: string; media?: string };
type Entry = { slug: string; blob_sha: string; manufacturer: string; model: string; u_height: number; data: Record<string, unknown> };
const res = (f: string) => readFileSync(resolve(__dirname, "../../../../backend/app/resources", f));
const LIST: Record<string, string> = { network: "ports", console: "ports", rear: "ports", power: "power", outlet: "outlets", bay: "bays" };

function span(s: string): string[] {
  const m = s.match(/\{([^{}]*)\}/), r = m?.[1].match(/^(\d+)\.\.(\d+)$/);
  if (!m) return [s];
  const inner = r ? Array.from({ length: +r[2] - +r[1] + 1 }, (_, i) => String(+r[1] + i)) : m[1].split(",");
  return inner.flatMap((i) => span(s.slice(0, m.index) + i + s.slice(m.index! + m[0].length)));
}
function place(items: Item[], x: Item): void {
  const cut = (s: string) => { const m = s.match(/^(.*?)(\d+)$/); return m ? [m[1], +m[2]] as const : [s, -1] as const; };
  const [stem, no] = cut(x.name), same = items.flatMap((y, i) => (cut(y.name)[0] === stem ? [[i, cut(y.name)[1]]] : [])), before = same.filter(([, n]) => n < no);
  items.splice(before.length ? Math.max(...before.map(([i]) => i)) + 1 : same[0]?.[0] ?? items.length, 0, x);
}
function patch(e: Entry, ops: string[]): void {
  const d = e.data as Record<string, Item[]> & { shape?: unknown };
  for (const k of ["ports", "power", "outlets", "bays"]) d[k] = (d[k] ?? []).map((x) => (typeof x === "string" ? { name: x } : { ...x }));
  for (const op of ops) {
    const one = op.match(/^(u|kg|shape) = (\S+)$/), m = op.match(/^([-~>+]) (?:(network|console|rear|power|outlet|bay) )?(.+?)(?: => (.+))?$/);
    if (one) { if (one[1] === "u") e.u_height = +one[2]; else if (one[1] === "shape") (e.data as Record<string, unknown>).shape = one[2]; continue; }
    if (!m) throw new Error(`cannot read ${op}`);
    const [, sign, kind, names, to] = m, lists = kind ? [LIST[kind]] : ["ports", "power", "outlets", "bays"], renamed = sign === ">" ? span(to) : [];
    span(names).forEach((name, i) => {
      if (sign === "+") { if (!d[lists[0]].some((x) => x.name === name && x.media === to)) place(d[lists[0]], { name, ...(kind === "bay" ? {} : { media: to }), ...(LIST[kind] === "ports" ? { type: kind } : {}) }); return; }
      for (const k of lists) {
        const hit = d[k].filter((x) => x.name === name && (LIST[kind] !== "ports" || x.type === kind));
        if (sign === "-") d[k] = d[k].filter((x) => !hit.includes(x));
        for (const x of hit) if (sign === ">") x.name = renamed[i]; else if (sign === "~") { const [t, media] = to.includes("/") ? to.split("/") : [undefined, to]; x.media = media; if (t) x.type = t; }
      }
    });
  }
}

/** 整份型號庫（已套更正檔）。 */
export function rawLibrary(): Entry[] {
  const entries = JSON.parse(gunzipSync(res("device_library.json.gz")).toString()).entries as Entry[];
  const by = new Map(entries.map((e) => [`${e.slug} ; ${e.blob_sha}`, e]));
  for (const l of res("device_model_fixes.txt").toString().split("\n")) {
    if (!l.trim() || l.startsWith("#")) continue;
    const [slug, sha, ...ops] = l.split(" ; ").map((c) => c.trim()), e = by.get(`${slug} ; ${sha}`);
    if (e) patch(e, ops);
  }
  return entries;
}
export function loadLibrary(): PlateModel[] {
  return rawLibrary().map((e) => {
    const d = e.data as unknown as PlateModel["components"];
    return { manufacturer: e.manufacturer, model: e.model, u_height: e.u_height, components: { ports: d.ports ?? [], power: d.power ?? [], outlets: d.outlets ?? [], shape: d.shape, bays: d.bays, blades: d.blades } };
  });
}
