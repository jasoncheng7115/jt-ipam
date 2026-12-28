/** 樣式裡用到的 UI 函式庫類別（.n-…）都要真的存在：上游改名後樣式會靜靜失效，畫面才慢慢走樣
 *（n-card 的內容區從 `__content` 改成 `-content`，裝置頁的機櫃縮圖因此超出卡片 48px）。 */
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const files = (dir: string, ext: RegExp): string[] => readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
  e.isDirectory() ? (e.name === "__tests__" ? [] : files(join(dir, e.name), ext)) : ext.test(e.name) ? [join(dir, e.name)] : []);

describe("class names of the UI library", () => {
  it("every .n-… class our styles use is still rendered by the library", () => {
    const lib = files("node_modules/naive-ui/es", /\.mjs$/).map((f) => readFileSync(f, "utf-8")).join("\n");
    const known = new Set([...lib.matchAll(/prefix(?:Ref)?(?:\.value)?\}-([\w-]+(?:__[\w-]+)?)/gi)].map((m) => m[1]));
    for (const m of lib.matchAll(/internalExtraClass[:.\w]* ?(?:concat)?[[(]['"]([\w-]+)/g)) known.add(m[1]);        // 泡泡類元件把類別名傳給 popover
    expect(known.has("card-content")).toBe(true);
    const gone = files("src", /\.(vue|css)$/).flatMap((f) => [...readFileSync(f, "utf-8").matchAll(/\.n-([a-z][a-z-]*(?:__[a-z-]+)?)/g)]
      .map((m) => m[1].replace(/--.*$/, "")).filter((c) => !known.has(c)).map((c) => `${f}: .n-${c}`));
    expect([...new Set(gone)]).toEqual([]);
  });
});
