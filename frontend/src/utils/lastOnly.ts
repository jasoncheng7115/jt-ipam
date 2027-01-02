/**
 * 邊打邊搜尋的下拉：較早的查詢可能比較晚回來，只收最後一次的。
 * `const turn = lastOnly()`；每次查詢開頭 `const mine = turn()`，回來後 `mine()` 是 false 就丟掉。
 */
export function lastOnly(): () => () => boolean {
  let n = 0;
  return () => { const me = ++n; return () => me === n; };
}

/**
 * 停下來 `wait` 毫秒才查的搜尋。一打字就作廢前面的查詢（等的那段時間回來的舊結果也不收）。
 * `type(q)` 給打字用、`now(q)` 立刻查（打開選單時）、`cancel()` 全部作廢（換了對象或關掉時；載入中的旗標要自己清）。
 */
export function typeAhead(run: (q: string, mine: () => boolean) => Promise<void>, wait = 250) {
  const turn = lastOnly();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const next = () => { clearTimeout(timer); return turn(); };
  return {
    type(q: string): void { const mine = next(); timer = setTimeout(() => void run(q, mine), wait); },
    now(q = ""): Promise<void> { return run(q, next()); },
    cancel(): void { next(); },
  };
}
