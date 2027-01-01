/**
 * 型號的連接埠與電源：編輯時是文字（一行一個），存成清單。
 *
 * `名稱, 類型, 介面, 標示, 背面埠`；名稱可以用 [1-48] 一次寫一段。只有名稱是必填，類型不寫＝網路埠。
 * 電源與插座是 `名稱, 最大瓦數`。擴充槽是 `名稱, 種類, front 或 rear, fh 或 lp`，只有名稱必填。
 */
import type { ModelBay, ModelComponents, ModelPort, ModelPower } from "@/api/deviceModels";

export const PORT_TYPES = ["network", "console", "front", "rear", "power"];
const RANGE = /\[(\d+)-(\d+)\]/;

/** 「Gi1/0/[1-3]」→ 三個名稱。沒有範圍就是它自己；範圍寫反或太大回 null */
export function expandName(name: string): string[] | null {
  const m = RANGE.exec(name);
  if (!m) return [name];
  const from = Number(m[1]), to = Number(m[2]);
  if (to < from || to - from >= 1000) return null;
  const pad = m[1].length > 1 && m[1].startsWith("0") ? m[1].length : 0;
  return Array.from({ length: to - from + 1 }, (_, i) =>
    name.replace(m[0], String(from + i).padStart(pad, "0")));
}

export type ParseResult<T> = { ok: true; items: T[] } | { ok: false; line: number };

function eachLine<T>(text: string, one: (cells: string[]) => T[] | null): ParseResult<T> {
  const items: T[] = [];
  const lines = text.split("\n");
  for (let i = 0; i < lines.length; i++) {
    if (!lines[i].trim()) continue;
    const got = one(lines[i].split(/[,，]/).map((c) => c.trim()));
    if (!got) return { ok: false, line: i + 1 };
    items.push(...got);
  }
  return { ok: true, items };
}

export function parsePorts(text: string): ParseResult<ModelPort> {
  return eachLine(text, ([name, type, media, label, rear]) => {
    const names = name ? expandName(name) : null;
    const kind = type || "network";
    const rears = rear ? expandName(rear) : null;
    if (!names || !PORT_TYPES.includes(kind) || (rear && (!rears || (rears.length !== 1 && rears.length !== names.length)))) return null;
    return names.map((n, i) => ({
      name: n, type: kind, ...(media ? { media } : {}), ...(label ? { label } : {}),
      ...(rears ? { rear: rears.length === 1 ? rears[0] : rears[i] } : {}),
    }));
  });
}
export function parsePower(text: string): ParseResult<ModelPower> {
  return eachLine(text, ([name, watts]) => {
    const names = name ? expandName(name) : null;
    const w = watts ? Number(watts.replace(/\s*w$/i, "")) : null;
    if (!names || (w !== null && !(Number.isInteger(w) && w >= 0))) return null;
    return names.map((n) => ({ name: n, ...(w !== null ? { max_w: w } : {}) }));
  });
}

const join = (cells: (string | number | null | undefined)[]) => cells.map((c) => c ?? "").join(", ").replace(/[,\s]+$/, "");
export const formatPorts = (ports: ModelPort[]) => ports.map((p) => join([p.name, p.type, p.media, p.label, p.rear])).join("\n");
export const formatPower = (power: ModelPower[]) => power.map((p) => join([p.name, p.max_w])).join("\n");

const BAY_KINDS = ["pcie", "ocp", "boss", "uplink", "od", "fd", "mb", "psu", "other"];
/** 送出去的插槽：代號與種類沒給的，後端依名稱產生 */
export type BayInput = Partial<ModelBay> & { name: string };
/** `was`：原本的插槽。名稱沒變的留著原本的代號與位置，裝在裡面的卡才認得回來 */
export function parseBays(text: string, was: ModelComponents["bays"] = []): ParseResult<BayInput> {
  const old = new Map((was ?? []).flatMap((b) => (typeof b === "string" ? [] : [[b.name, b] as const])));
  return eachLine(text, ([name, kind, ...rest]) => {
    const names = name ? expandName(name) : null, opts = rest.filter(Boolean).map((x) => x.toLowerCase());
    if (!names || (kind && !BAY_KINDS.includes(kind.toLowerCase())) || opts.some((x) => !["front", "rear", "fh", "lp"].includes(x))) return null;
    const side = opts.find((x): x is "front" | "rear" => x === "front" || x === "rear"), height = opts.find((x): x is "fh" | "lp" => x === "fh" || x === "lp");
    return names.map((n) => {
      const o = old.get(n);
      return { name: n, ...(o ? { key: o.key } : {}), ...(o?.position ? { position: o.position } : {}), ...(kind ? { kind: kind.toLowerCase() as ModelBay["kind"] } : {}), ...(side ? { side } : {}), ...(height ? { height } : {}) };
    });
  });
}
export const formatBays = (bays: ModelComponents["bays"]) => (bays ?? []).map((b) => (typeof b === "string" ? b : join([b.name, b.kind, ...[b.side, b.height].filter(Boolean)]))).join("\n");
