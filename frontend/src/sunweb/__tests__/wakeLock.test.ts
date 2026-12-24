import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { WakeLock } from "../wakeLock";

describe("播放期間螢幕不關閉", () => {
  let locks: { released: boolean; release: () => Promise<void> }[];
  let w: WakeLock;
  let hidden: boolean;
  const flush = async () => { for (let i = 0; i < 6; i++) await Promise.resolve(); };
  const held = () => locks.filter((l) => !l.released).length;

  beforeEach(() => {
    locks = [];
    hidden = false;
    vi.stubGlobal("navigator", { wakeLock: { request: async () => {
      const l = { released: false, release: async () => { l.released = true; } };
      locks.push(l);
      return l;
    } } });
    vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
    w = new WakeLock();
  });
  afterEach(() => { w.dispose(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it("開與關，重複開不會多要", async () => {
    w.set(true); w.set(true); await flush();
    w.set(true); await flush();
    expect([locks.length, held()]).toEqual([1, 1]);
    w.set(false); await flush();
    expect(held()).toBe(0);
  });

  it("還在要的時候就關掉：拿到之後立刻放掉", async () => {
    w.set(true); w.set(false); await flush();
    expect(held()).toBe(0);
  });

  it("分頁切到背景被收回，回來再要一次", async () => {
    w.set(true); await flush();
    locks[0].released = true;
    hidden = true;
    document.dispatchEvent(new Event("visibilitychange")); await flush();
    expect(held()).toBe(0);
    hidden = false;
    document.dispatchEvent(new Event("visibilitychange")); await flush();
    expect(held()).toBe(1);
    w.dispose(); await flush();
    expect(held()).toBe(0);
  });

  it("不支援或被拒絕時不丟例外", async () => {
    vi.stubGlobal("navigator", {});
    w.set(true); await flush();
    vi.stubGlobal("navigator", { wakeLock: { request: async () => { throw new Error("no"); } } });
    w.set(true); await flush();
    expect(locks.length).toBe(0);
  });
});
