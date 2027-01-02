import { describe, it, expect, beforeEach, vi } from "vitest";

// usePinned 已改為「跟著帳號存」（後端 user_preferences.pinned）。
// 這裡 mock preferences API，並用 vi.resetModules 隔離 module-level 快取（loaded / allPinned / cache）。

const getPreferences = vi.fn();
const updatePreferences = vi.fn();

vi.mock("@/api/preferences", () => ({
  getPreferences: (...a: unknown[]) => getPreferences(...a),
  updatePreferences: (...a: unknown[]) => updatePreferences(...a),
}));

async function freshUsePinned() {
  vi.resetModules();
  const mod = await import("@/composables/usePinned");
  return mod.usePinned;
}

// 等 ensureLoaded() 的 microtask 鏈跑完（getPreferences 是 mock resolved promise）
async function flush() {
  await Promise.resolve();
  await Promise.resolve();
  await Promise.resolve();
}

describe("usePinned", () => {
  beforeEach(() => {
    localStorage.clear();
    getPreferences.mockReset();
    updatePreferences.mockReset();
    getPreferences.mockResolvedValue({ pinned: {} });
    updatePreferences.mockResolvedValue(undefined);
  });

  it("toggle 會更新狀態並寫回後端 preferences.pinned", async () => {
    const usePinned = await freshUsePinned();
    const { toggle, isPinned } = usePinned("test-sync");
    await flush();

    toggle("a");
    expect(isPinned("a")).toBe(true);
    expect(updatePreferences).toHaveBeenCalledWith(
      expect.objectContaining({ pinned: expect.objectContaining({ "test-sync": ["a"] }) }),
    );

    toggle("a"); // 再 toggle → 取消釘選
    expect(isPinned("a")).toBe(false);
  });

  it("初始化時讀回後端既有的釘選清單", async () => {
    getPreferences.mockResolvedValue({ pinned: { "test-load": ["x", "y"] } });
    const usePinned = await freshUsePinned();
    const { isPinned } = usePinned("test-load");
    await flush();

    expect(isPinned("x")).toBe(true);
    expect(isPinned("y")).toBe(true);
    expect(isPinned("z")).toBe(false);
  });

  it("舊版 localStorage 內容會在首次載入時搬移到後端", async () => {
    const ns = "test-migrate";
    localStorage.setItem(`jtipam.pinned.${ns}`, JSON.stringify(["m1", "m2"]));
    const usePinned = await freshUsePinned();
    const { isPinned } = usePinned(ns);
    await flush();

    expect(isPinned("m1")).toBe(true);
    expect(updatePreferences).toHaveBeenCalledWith(
      expect.objectContaining({ pinned: expect.objectContaining({ [ns]: ["m1", "m2"] }) }),
    );
    await flush(); await flush();                     // 存到帳號之後才刪本機這一份
    expect(localStorage.getItem(`jtipam.pinned.${ns}`)).toBeNull();
  });

  it("sortPinnedFirst 把釘選項排到最前面且穩定", async () => {
    const usePinned = await freshUsePinned();
    const { toggle, sortPinnedFirst } = usePinned("test-sort");
    await flush();

    toggle("2");
    const rows = [{ id: "1" }, { id: "2" }, { id: "3" }, { id: "4" }];
    const sorted = sortPinnedFirst(rows).map((r) => r.id);
    expect(sorted[0]).toBe("2");
    expect(sorted.slice(1)).toEqual(["1", "3", "4"]);
  });

  it("壞掉的 localStorage 內容不會炸，退回空清單", async () => {
    const ns = "test-bad";
    localStorage.setItem(`jtipam.pinned.${ns}`, "{not json");
    const usePinned = await freshUsePinned();
    const { isPinned } = usePinned(ns);
    await flush();

    expect(isPinned("anything")).toBe(false);
  });

  it("連續兩次 setAll：寫回依序送出、最後一次帶齊最新狀態（不會被晚到的舊請求蓋掉）", async () => {
    // 儀表板機櫃卡片存檔時先清機房、再寫機櫃：以前兩個 PUT 同時在路上，舊的那個晚到就把設定蓋掉
    // （e2e「重新整理後設定還在」時好時壞）
    const usePinned = await freshUsePinned();
    const room = usePinned("dash_rack_room");
    const racks = usePinned("dash_racks");
    await flush();
    let release!: () => void;
    updatePreferences.mockImplementationOnce(() => new Promise<void>((r) => { release = r; }));
    room.setAll([]);
    racks.setAll(["k1"]);
    expect(updatePreferences).toHaveBeenCalledTimes(1);          // 第二個要等第一個回來
    release();
    await flush();
    await flush();
    expect(updatePreferences).toHaveBeenCalledTimes(2);
    expect(updatePreferences.mock.calls[1][0]).toEqual(
      { pinned: expect.objectContaining({ dash_rack_room: [], dash_racks: ["k1"] }) });
  });

  it("讀不到偏好時不寫回去：拿空的當現況會把帳號原本釘選的清掉；之後讀得到再補上", async () => {
    getPreferences.mockRejectedValueOnce(new Error("offline"));
    const usePinned = await freshUsePinned();
    const pin = usePinned("racks");
    await flush(); await flush();
    getPreferences.mockRejectedValueOnce(new Error("offline"));
    await expect(pin.setAll(["r9"])).rejects.toThrow();
    expect(updatePreferences).not.toHaveBeenCalled();
    getPreferences.mockResolvedValue({ pinned: { racks: ["r1"], locations: ["l1"] } });
    pin.toggle("r2");
    await flush(); await flush(); await flush();
    expect(pin.ids.value).toEqual(["r1", "r2"]);
    expect(updatePreferences.mock.calls.slice(-1)[0][0]).toEqual({ pinned: { racks: ["r1", "r2"], locations: ["l1"] } });
  });

  it("換帳號：上一個人的釘選不留下來，也不寫進下一個人的偏好", async () => {
    getPreferences.mockResolvedValue({ pinned: { racks: ["a1"], locations: ["a2"] } });
    const usePinned = await freshUsePinned(), { resetPinned } = await import("@/composables/usePinned");
    const pin = usePinned("racks");
    await flush(); await flush();
    expect(pin.ids.value).toEqual(["a1"]);
    resetPinned();
    expect(pin.ids.value).toEqual([]);
    getPreferences.mockResolvedValue({ pinned: { racks: ["b1"] } });
    usePinned("racks");
    await flush(); await flush();
    pin.toggle("b2");
    expect(updatePreferences.mock.calls.slice(-1)[0][0]).toEqual({ pinned: { racks: ["b1", "b2"] } });
  });

  it("沒存成要讓呼叫端知道，選擇留著；舊版本機資料存好才刪", async () => {
    localStorage.setItem("jtipam.pinned.old", JSON.stringify(["m"]));
    updatePreferences.mockRejectedValueOnce(new Error("offline"));
    const usePinned = await freshUsePinned(), pin = usePinned("old");
    for (let i = 0; i < 5; i++) await flush();
    expect(localStorage.getItem("jtipam.pinned.old")).not.toBeNull();
    updatePreferences.mockRejectedValueOnce(new Error("offline"));
    await expect(pin.setAll(["a"])).rejects.toThrow("offline");
    expect(pin.ids.value).toEqual(["a"]);
    await pin.setAll(["a"]);
    expect(updatePreferences.mock.calls.slice(-1)[0][0]).toEqual({ pinned: { old: ["a"] } });
  });
  it("a pin that was not saved goes back, so that pressing it again tries again", async () => {
    getPreferences.mockResolvedValue({ pinned: { racks: ["r1"] } }); updatePreferences.mockResolvedValue({});
    const usePinned = await freshUsePinned(), pin = usePinned("racks"); await pin.whenReady();
    updatePreferences.mockRejectedValueOnce(new Error("offline"));
    expect(await pin.toggle("r2")).toBe(false); expect(pin.ids.value).toEqual(["r1"]);
    expect(await pin.toggle("r2")).toBe(true); expect(pin.ids.value).toEqual(["r1", "r2"]);
    // 取消第一個沒存成：回到第一個；先存到的那一個不受後面失敗的影響
    updatePreferences.mockRejectedValueOnce(new Error("offline"));
    expect(await pin.toggle("r1")).toBe(false); expect(pin.ids.value).toEqual(["r1", "r2"]);
    updatePreferences.mockResolvedValueOnce({}).mockRejectedValueOnce(new Error("offline"));
    expect(await Promise.all([pin.toggle("r3"), pin.toggle("r4")])).toEqual([true, false]); expect(pin.ids.value).toEqual(["r1", "r2", "r3"]);
    // 取消第一個又馬上釘回去、兩次都沒存成：順序也要回到原來的樣子
    updatePreferences.mockRejectedValueOnce(new Error("offline")).mockRejectedValueOnce(new Error("offline"));
    await Promise.all([pin.toggle("r1"), pin.toggle("r1")]); expect(pin.ids.value).toEqual(["r1", "r2", "r3"]);
  });
  it("local pins that were not moved to the account yet survive a failed change", async () => {
    localStorage.setItem("jtipam.pinned.racks", JSON.stringify(["l1", "l2"]));
    updatePreferences.mockRejectedValueOnce(new Error("offline"));
    const usePinned = await freshUsePinned(), pin = usePinned("racks"); await pin.whenReady(); await flush(); await flush();
    updatePreferences.mockRejectedValueOnce(new Error("offline"));
    expect(await pin.toggle("r9")).toBe(false); expect(pin.ids.value).toEqual(["l1", "l2"]);
    updatePreferences.mockResolvedValue({});
    await usePinned("other").setAll(["o"]);
    expect(updatePreferences.mock.calls.slice(-1)[0][0]).toEqual({ pinned: { racks: ["l1", "l2"], other: ["o"] } });
  });
});
