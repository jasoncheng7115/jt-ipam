import { describe, expect, it } from "vitest";
import zh from "../zh-TW.json";

/** 畫面上直接寫死的翻譯代碼都要存在：裝置頁曾經把 `common.colon` 五個字直接顯示給使用者看（2026-12-29）。其他語言由對照測試保證鍵值一致。 */
const FILES = import.meta.glob(["../../**/*.{vue,ts}", "!../../**/__tests__/**", "!../../sunweb/**"], { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const has = (key: string) => typeof key.split(".").reduce<unknown>((x, k) => (x as Record<string, unknown> | undefined)?.[k], zh) === "string";

describe("翻譯代碼", () => {
  it("程式裡寫的都找得到", () => {
    const missing = Object.entries(FILES).flatMap(([file, text]) =>
      // 後面接 + 的是前綴（`"ports.type_" + kind`），不是完整的代碼
      [...text.matchAll(/(?<![\w$.])\$?t\(\s*(["'`])([a-z]\w*(?:\.\w+)+)\1(?!\s*\+)/g)].map((m) => m[2]).filter((k) => !has(k)).map((k) => `${file}: ${k}`));
    expect(Object.keys(FILES).length).toBeGreaterThan(200);
    expect(missing).toEqual([]);
  });
});
