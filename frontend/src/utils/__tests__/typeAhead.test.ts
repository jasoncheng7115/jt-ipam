import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { typeAhead } from "@/utils/lastOnly";

describe("typeAhead", () => {
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { vi.useRealTimers(); });
  const make = () => {
    const asked: { q: string; mine: () => boolean }[] = [];
    return { asked, f: typeAhead(async (q, mine) => { asked.push({ q, mine }); }) };
  };
  it("an answer that arrives while the next word is being typed is already old", () => {
    const { asked, f } = make();
    f.type("sw"); vi.advanceTimersByTime(250);
    expect(asked[0].mine()).toBe(true);
    f.type("sw1");                                   // 新的還沒送出去，舊的就不算數了
    expect(asked.length).toBe(1); expect(asked[0].mine()).toBe(false);
    vi.advanceTimersByTime(250);
    expect(asked.map((x) => x.q)).toEqual(["sw", "sw1"]); expect(asked[1].mine()).toBe(true);
  });
  it("opening the picker again drops what was typed the last time", () => {
    const { asked, f } = make();
    f.type("old"); void f.now(); vi.advanceTimersByTime(1000);
    expect(asked.map((x) => x.q)).toEqual([""]); expect(asked[0].mine()).toBe(true);
    f.cancel(); expect(asked[0].mine()).toBe(false);
  });
});
