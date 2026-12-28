/**
 * 系列畫法：同一個系列外觀相同、只有孔數不同的，寫一行版型，孔照每個型號的規格代入（series.txt）。
 * 格式同 models.txt 的五欄，尺寸寫 `=`（照規格的 U 數）、`2U`（只給 2U 的）或 `220x44`（桌上型）；背面寫 `=` 時照規格自動排。
 *
 *   @rj @sfp @qsfp @stack @com @usb @bnc   這一種孔全部（管理與主控台埠另外）；孔多時自動排兩列
 *   @rj4        只取前 4 個，其餘留給後面的欄位　　@rjx1／@rjx2 指定列數　　@rj.6 每 6 欄空一格
 *   @con @mgmt  主控台與管理埠（已標好名稱）　　　　@ports 還沒畫到的全部
 *   @psu @fan   電源（可抽換的畫模組、內建的畫插座）與風扇　　@card 擴充模組槽
 * 型號沒有的欄位會自己消失；版型沒寫到的孔會接在正面最後一列，不會少畫。
 */
import type { Drawn, Entry } from "./catalog";

export interface Hole { kind: string; name: string; role: "con" | "mgmt" | null }
export interface Stock { holes: Hole[]; psu: string; fans: number; cards: number }

const HOLE = /@(rj|sfp|qsfp|stack|com|usb|bnc|con|mgmt|ports)(\d*)(?:x(\d))?(?:\.(\d+))?(?![\w])/g;
/** n 個孔排成 rows 列；`block` 欄空一格 */
function tokens(kind: string, n: number, rows: number, block: number): string {
  if (!n) return "";
  const per = Math.floor(n / rows), rest = n % rows, tail = rows > 1 && rest ? `${kind}1x${rest}` : "";
  if (rows > 1 && !per) return tail;
  const cols = rows > 1 ? per : n, out: string[] = [];
  for (let at = 0; at < cols; at += block || cols) { const k = Math.min(block || cols, cols - at); out.push(rows > 1 ? `${kind}${k}x${rows}` : `${kind}${k}`); }
  return [...out, tail].filter(Boolean).join(" ");
}
/** 把一面的欄位換成零件。用掉的孔從 `left` 拿掉 */
export function fill(spec: string, left: Hole[], s: Stock, u: number): string {
  const take = (ok: (h: Hole) => boolean, max: number) => { const got: Hole[] = []; for (let i = 0; i < left.length && got.length < max;) if (ok(left[i])) got.push(...left.splice(i, 1)); else i++; return got; };
  const put = (list: Hole[], rows: number | undefined, block: number) => {
    const kinds = [...new Set(list.map((h) => h.kind))];
    return kinds.map((k) => { const n = list.filter((h) => h.kind === k).length; return tokens(k, n, rows ?? (n > (k === "qsfp" ? 8 : 12) ? (u > 1 && n > 60 ? 3 : 2) : 1), block); }).join(" ");
  };
  const out = spec.replace(HOLE, (_, what: string, max: string, rows: string | undefined, block: string | undefined) => {
    const lim = max ? Number(max) : Infinity, r = rows ? Number(rows) : undefined, b = Number(block ?? 0);
    if (what === "con" || what === "mgmt") {
      const got = take((h) => h.role === what, lim);
      return r && r > 1 && got.length > 1 && got.every((h) => h.kind === got[0].kind) ? `${got[0].kind}1x${got.length}:${got.map(() => what).join(",")}` : got.map((h) => `${h.kind}1:${what}`).join(" ");
    }
    return put(take((h) => (what === "ports" ? true : h.kind === what && !h.role), lim), r, b);
  }).replace(/@psu\b/g, s.psu).replace(/@fan\b/g, s.fans ? `fan${s.fans}` : "").replace(/@card\b/g, s.cards ? "slot1 ".repeat(Math.min(4, s.cards)).trim() : "");
  // 沒有東西的列與欄：整欄都空就拿掉，否則留白
  const cols = out.split(" | ").map((c) => { const rs = c.split(" / ").map((r) => r.trim().replace(/ {2,}/g, " ")).map((r) => (/^(?:panel\S*)?$/.test(r) ? "" : r)); const had = rs.filter(Boolean); return had.length ? (c.includes("@") || had.length === rs.length ? rs : rs).map((r) => r || "_").join(" / ") : ""; });
  return cols.filter(Boolean).join(" | ") || "_";
}
export function applySeries(e: Entry, s: Stock, auto: Drawn, u: number): Drawn {
  const left = s.holes.map((h) => ({ ...h }));
  const byAuto = !e.rear || e.rear === "=";
  let front = e.front === "=" ? auto.front : fill(e.front, left, s, u), rear = byAuto ? auto.rear : fill(e.rear, left, s, u);
  // 版型沒寫到的孔不能不見：接在正面最後一欄。孔都在背面的（主機類）由背面照規格畫
  if (left.length && e.front !== "=" && !(byAuto && !/\b(?:rj|sfp|qsfp|com|usbc)\d*/.test(auto.front))) front = `${front} / ${fill("@ports", left, s, u)} _`;
  else if (left.length && e.front === "=" && !byAuto && !/\b(?:rj|sfp|qsfp)\d*/.test(auto.front)) rear = `${rear} / ${fill("@ports", left, s, u)} _`;
  // 規格有擴充槽、版型沒寫到的，照自動排的接在正面最後
  const cards = /(?: slot1)+$/.exec(auto.front.split(" | ").pop()!.replace(/^(?=slot1)/, " "))?.[0].trim();
  if (cards && e.front !== "=" && !/@card/.test(e.front + e.rear)) front = `${front} | ${cards}`;
  return { size: e.size === "=" || !e.size ? auto.size : e.size, look: e.look === "=" || !e.look ? auto.look : e.look, front, rear };
}
