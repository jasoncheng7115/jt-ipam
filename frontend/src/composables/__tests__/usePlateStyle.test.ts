import { describe, expect, it, vi } from "vitest";
const getRackNameAlign = vi.hoisted(() => vi.fn(async () => "right"));
vi.mock("@/api/basic", () => ({ getRackNameAlign }));
import { usePlateStyle } from "@/composables/usePlateStyle";

describe("名稱對齊的全站設定", () => {
  it("一排機櫃同時要，只問一次，每一座都拿得到", async () => {
    localStorage.clear();
    const racks = Array.from({ length: 12 }, () => usePlateStyle());
    await Promise.all(racks.map((r) => r.loadNameAlign()));
    expect(getRackNameAlign).toHaveBeenCalledTimes(1);
    expect(racks[11].nameAlign.value).toBe("right");
  });
});
