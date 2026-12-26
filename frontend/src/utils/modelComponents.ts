/**
 * 型號的連接埠與電源：編輯時是文字（一行一個），存成清單。
 *
 * `名稱, 類型, 介面, 標示, 背面埠`；名稱可以用 [1-48] 一次寫一段。只有名稱是必填，類型不寫＝網路埠。
 * 電源與插座是 `名稱, 最大瓦數`。
 */
import type { ModelPort, ModelPower } from "@/api/deviceModels";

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
