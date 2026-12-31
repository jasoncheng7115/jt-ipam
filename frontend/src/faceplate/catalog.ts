/**
 * models.txt 的讀法。一行一個型號或一個系列：
 *   名稱可以用 `*`（任意字）與 `{甲,乙}`（其中之一）涵蓋同系列；寫全名的優先，其餘照順序取第一個符合的。
 *   只有兩欄的（`名稱 ; 正面`）只寫磁碟槽那一塊，其餘（尺寸、配色、背面的孔）照規格自動排。
 *   三欄的（`名稱 ; = ; 背面`）只寫背面，正面照規格自動排（`=`）；正面不是 `=` 時同兩欄的寫法。
 *   五欄的背面（或正面）寫 `=`：沒看過那一面的照片，照規格自動排。
 *   只寫一面的兩行可以各寫各的：缺的那一面由同樣符合的另一行補上。
 *   `@名字 = 描述` 是片段，在別行寫 `@名字` 就會代入。
 */
export interface Drawn { size: string; look: string; front: string; rear: string }
export interface Entry extends Drawn { name: string; match: RegExp | null }

export const keyOf = (s: string) => s.toLowerCase().replace(/\s+/g, " ").trim();
function pattern(name: string): RegExp | null {
  if (!/[*{]/.test(name)) return null;
  const body = name.replace(/[.+?^$()|[\]\\]/g, "\\$&").replace(/\{([^}]*)\}/g, (_, l: string) => `(?:${l.split(",").join("|")})`).replace(/\*/g, ".*");
  return new RegExp(`^${body}$`, "i");
}
export function parseCatalog(raw: string): Entry[] {
  const parts = new Map<string, string>(), fill = (s: string) => s.replace(/(?<![\w~^<>])@(\w+)/g, (m, k: string) => parts.get(k) ?? m);
  const out: Entry[] = [], lines = raw.split("\n").filter((l) => l.trim() && !l.startsWith("#")), DEF = /^@(\w+) = (.*)$/;
  for (const l of lines) { const def = DEF.exec(l); if (def) parts.set(def[1], fill(def[2].trim())); }      // 片段先收齊：可以寫在用到它的行後面
  for (const line of lines) {
    if (DEF.test(line)) continue;
    const col = line.split(" ; ").map((x) => x.trim()), [name, size, look, front, rear] = col.length < 4 ? [col[0], "", "", col[1] === "=" ? "" : col[1], col[2] ?? ""] : col;
    out.push({ name, size, look, front: fill(front), rear: fill(rear ?? ""), match: pattern(name) });
  }
  return out;
}
interface Glob { e: Entry; i: number; head: string }
export function finder(entries: Entry[]): (name: string) => Entry | null {
  // 有 `*`、`{}` 的有好幾千條，逐條試正規式一個型號要幾毫秒：先用第一個字（廠牌）與前面固定的字篩過，再試
  const exact = new Map<string, Entry[]>(), seen = new Map<string, Entry | null>(), loose: Glob[] = [], byWord = new Map<string, Glob[]>();
  entries.forEach((e, i) => {
    if (!e.match) return;
    const head = e.name.slice(0, e.name.search(/[*{]/)).toLowerCase().replace(/\s+/g, " "), word = head.includes(" ") ? head.slice(0, head.indexOf(" ")) : null;
    const same = word === null ? loose : byWord.get(word);
    if (same) same.push({ e, i, head }); else byWord.set(word!, [{ e, i, head }]);
  });
  const globsFor = (k: string) => [...loose, ...(byWord.get(k.split(" ", 1)[0]) ?? [])].filter((g) => k.startsWith(g.head) && g.e.match!.test(k)).sort((a, b) => a.i - b.i).map((g) => g.e);
  for (const e of entries) if (!e.match) { const k = keyOf(e.name), same = exact.get(k); if (same) same.push(e); else exact.set(k, [e]); }
  return (name) => {
    const k = keyOf(name);
    let hit = seen.get(k);
    if (hit === undefined) {
      const all = [...(exact.get(k) ?? []), ...globsFor(k)];
      hit = all[0] ?? null;
      if (hit && !hit.size && !(hit.front && hit.rear)) {
        const part = (side: "front" | "rear") => all.find((e) => !e.size && e[side])?.[side] ?? "";
        hit = { ...hit, front: part("front"), rear: part("rear") };
      }
      seen.set(k, hit);
    }
    return hit;
  };
}
