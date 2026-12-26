import { describe, expect, it } from "vitest";
import { daysUntil, dueInfo } from "@/utils/deviceLifecycle";

const NOW = new Date(2027, 2, 10, 23, 30);   // 當地時間 3/10 深夜：不可以算成隔天

describe("deviceLifecycle", () => {
  it("以當地日期計算剩幾天", () => {
    expect(daysUntil("2027-03-10", NOW)).toBe(0);
    expect(daysUntil("2027-03-11", NOW)).toBe(1);
    expect(daysUntil("2027-02-28", NOW)).toBe(-10);
  });
  it("90 天內是快到期，過了是已過期", () => {
    expect(dueInfo("2027-06-08", "active", NOW)).toMatchObject({ level: "soon", days: 90 });
    expect(dueInfo("2027-06-09", "active", NOW)).toMatchObject({ level: "ok", days: 91 });
    expect(dueInfo("2027-03-09", "stock", NOW)).toMatchObject({ level: "expired", days: 1, key: "devices.due_expired" });
    expect(dueInfo("2027-03-10", "active", NOW)?.key).toBe("devices.due_today");
  });
  it("沒填日期沒有標示，已除役的不強調", () => {
    expect(dueInfo(null)).toBeNull();
    expect(dueInfo("2020-01-01", "retired", NOW)?.level).toBe("ok");
  });
});
