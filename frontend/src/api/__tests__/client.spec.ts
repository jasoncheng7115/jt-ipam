import { describe, expect, it } from "vitest";
import { apiErrMsg } from "@/api/client";

describe("apiErrMsg", () => {
  it("字串 detail 直接顯示", () => {
    expect(apiErrMsg({ response: { data: { detail: "名稱重複" } } })).toBe("名稱重複");
  });

  it("結構化 detail 取 message —— 否則會顯示成 [object Object]", () => {
    const e = { response: { data: { detail: {
      code: "ip_in_cooldown", until: "2026-09-25T00:00:00Z", message: "此位址仍在冷卻期內",
    } } } };
    expect(apiErrMsg(e)).toBe("此位址仍在冷卻期內");
  });

  it("認不得的形狀退回通用訊息，不會丟出例外", () => {
    expect(typeof apiErrMsg({})).toBe("string");
    expect(typeof apiErrMsg(null)).toBe("string");
    expect(typeof apiErrMsg({ response: { data: { detail: { code: "x" } } } })).toBe("string");
  });

  // 客戶 2026-12-14：DrayTek「取得主機金鑰」只看到「連線失敗，請稍後再試」——前端 15 秒先放棄，
  // 後端的原因（連不到、金鑰交換逾時）根本沒機會顯示。逾時與沒有說明的伺服器錯誤要各自講清楚。
  it("前端等候逾時：講逾時，不講連線失敗", () => {
    const msg = apiErrMsg({ code: "ECONNABORTED", message: "timeout of 15000ms exceeded" });
    expect(msg).toContain("逾時");
    expect(msg).not.toBe("連線失敗，請稍後再試");
  });

  it("伺服器錯誤但沒有說明：帶出 HTTP 狀態碼", () => {
    const msg = apiErrMsg({ response: { status: 500, data: "Internal Server Error" } });
    expect(msg).toContain("500");
  });
});
