/** 常用子網路整份一起存：別的分頁剛釘的不可以被這一頁較舊的清單蓋掉；沒存成要讓呼叫端知道 */
import { beforeEach, describe, expect, it, vi } from "vitest";

const getPreferences = vi.fn(), updatePreferences = vi.fn();
vi.mock("@/api/preferences", () => ({ getPreferences: () => getPreferences(), updatePreferences: (b: unknown) => updatePreferences(b) }));

describe("usePinnedSubnets", () => {
  let server: string[];
  beforeEach(() => {
    vi.resetModules(); server = ["a"];
    getPreferences.mockReset().mockImplementation(() => Promise.resolve({ pinned_subnet_ids: [...server] }));
    updatePreferences.mockReset().mockImplementation((b: { pinned_subnet_ids: string[] }) => { server = b.pinned_subnet_ids; return Promise.resolve(b); });
  });
  it("keeps what another tab pinned in the meantime", async () => {
    const { usePinnedSubnets } = await import("../usePinnedSubnets");
    const { toggle, ensureLoaded, pinned } = usePinnedSubnets();
    await ensureLoaded();
    server = ["a", "other"];
    await Promise.all([toggle("b"), toggle("c")]);
    expect(server).toEqual(["a", "other", "b", "c"]); expect(pinned.value).toEqual(server);
  });
  it("does what the button said, even when another tab was faster, and says when the server did not keep it", async () => {
    const { usePinnedSubnets } = await import("../usePinnedSubnets");
    const { toggle, ensureLoaded } = usePinnedSubnets();
    await ensureLoaded(); server = ["a", "b"];
    await toggle("b"); expect(server).toEqual(["a", "b"]);            // 畫面上還是「釘選」：不可以變成取消
    await toggle("b"); expect(server).toEqual(["a"]);
    updatePreferences.mockResolvedValueOnce({ pinned_subnet_ids: ["a"] });      // 封存的子網路：伺服器不收
    await expect(toggle("archived")).rejects.toThrow();
  });
  it("tells the caller when it was not saved, and the next change still works", async () => {
    const { usePinnedSubnets } = await import("../usePinnedSubnets");
    const { toggle } = usePinnedSubnets();
    updatePreferences.mockRejectedValueOnce(new Error("offline"));
    const bad = toggle("b"), good = toggle("c");          // 一筆失敗不擋後面的
    await expect(bad).rejects.toThrow("offline"); await good; expect(server).toEqual(["a", "c"]);
    await toggle("b"); expect(server).toEqual(["a", "c", "b"]);
  });
});
