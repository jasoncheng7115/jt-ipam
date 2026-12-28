/**
 * 設備圖的描述（models.txt）依廠牌分檔。整份有十幾 MB，打包時分開，畫面用到哪個廠牌才載入那一份；
 * vite.config.ts 打包時用，測試也用它確認分檔後每個型號找到的是同一行。
 * 名稱的第一個字就是廠牌。片段（`@名字 = …`）與開頭就是 `*` 的樣式不屬於哪一家，放在共用的那份。
 */
export interface PlateShards { common: string; /** 第一個字 → 哪一份 */ words: Record<string, string>; files: Record<string, string> }
/** 比這個大的廠牌自己一份，其餘照字首併在一起，免得多出幾百個小檔 */
const OWN = 60_000;
export const wordOf = (name: string): string => name.trim().toLowerCase().split(/\s+/, 1)[0];

export function splitPlates(raw: string): PlateShards {
  const common: string[] = [], by = new Map<string, string[]>();
  for (const l of raw.split("\n")) {
    if (!l.trim() || l.startsWith("#")) continue;
    const either = /^\{([^}]*)\}(\s.*)$/.exec(l);                                          // `{甲,乙} 型號`：兩家各放一行，照原來的先後
    for (const line of either ? either[1].split(",").map((x) => x + either[2]) : [l]) {
      if (line.startsWith("@") || !/^[^*{\s]+\s/.test(line)) { common.push(line); continue; }
      const w = wordOf(line), same = by.get(w);
      if (same) same.push(line); else by.set(w, [line]);
    }
  }
  const words: Record<string, string> = {}, files: Record<string, string> = {};
  for (const [w, lines] of [...by].sort(([a], [b]) => (a < b ? -1 : 1))) {
    const text = lines.join("\n"), id = text.length > OWN ? w.replace(/[^a-z0-9]/g, "-") : `other-${/[a-z0-9]/.exec(w)?.[0] ?? "0"}`;
    words[w] = id;
    files[id] = files[id] ? `${files[id]}\n${text}` : text;
  }
  return { common: common.join("\n"), words, files };
}
