const bare = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}.+]/gu, "");
/** 打的每個字都要在名稱裡；連字號與空白不算，`x13saz f` 找得到 X13SAZ-F */
export function looseMatch(query: string, name: string): boolean {
  const n = bare(name);
  return query.split(/\s+/).map(bare).every((w) => n.includes(w));
}
