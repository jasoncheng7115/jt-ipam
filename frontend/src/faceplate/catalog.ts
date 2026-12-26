/**
 * models.txt 的讀法。一行一個型號或一個系列：
 *   名稱可以用 `*`（任意字）與 `{甲,乙}`（其中之一）涵蓋同系列；寫全名的優先，其餘照順序取第一個符合的。
 *   只有兩欄的（`名稱 ; 正面`）只寫磁碟槽那一塊，其餘（尺寸、配色、背面的孔）照規格自動排。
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
  const parts = new Map<string, string>(), fill = (s: string) => s.replace(/@(\w+)/g, (m, k: string) => parts.get(k) ?? m);
  const out: Entry[] = [];
  for (const line of raw.split("\n")) {
    if (!line.trim() || line.startsWith("#")) continue;
    const def = /^@(\w+) = (.*)$/.exec(line);
    if (def) { parts.set(def[1], fill(def[2].trim())); continue; }
    const col = line.split(" ; ").map((x) => x.trim()), [name, size, look, front, rear] = col.length === 2 ? [col[0], "", "", col[1], ""] : col;
    out.push({ name, size, look, front: fill(front), rear: fill(rear), match: pattern(name) });
  }
  return out;
}
export function finder(entries: Entry[]): (name: string) => Entry | null {
  const exact = new Map(entries.filter((e) => !e.match).map((e) => [keyOf(e.name), e])), globs = entries.filter((e) => e.match), seen = new Map<string, Entry | null>();
  return (name) => {
    const k = keyOf(name);
    let hit = seen.get(k);
    if (hit === undefined) seen.set(k, hit = exact.get(k) ?? globs.find((e) => e.match!.test(k)) ?? null);
    return hit;
  };
}
