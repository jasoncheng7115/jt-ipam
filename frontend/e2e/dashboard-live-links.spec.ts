/**
 * 儀表板「IP 指示計」的數字點進去，就是 IP 位址清單上那幾筆（客戶 2026-12-26：儀表板「未知 1」，
 * 翻遍清單找不到灰色的 —— 兩邊以前是兩套規則）。
 */
import { test, expect, type Page } from "@playwright/test";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(ADMIN_USER);
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

const LABEL = { online: "上線", stale: "近期出現", offline: "離線", unknown: "未知" } as const;

test("四個數字點進去，筆數相同、燈號相同", async ({ page }) => {
  await login(page);
  for (const [kind, label] of Object.entries(LABEL)) {
    await page.goto("/");
    const row = page.getByTestId(`dash-live-${kind}`);
    await expect(row).toContainText(label, { timeout: 20_000 });
    const n = Number(await row.locator(".indicator-value").innerText());
    const [res] = await Promise.all([
      page.waitForResponse((r) => r.url().includes("/api/v1/addresses?") && r.url().includes(`live=${kind}`)),
      row.click(),
    ]);
    await expect(page).toHaveURL(new RegExp(`/addresses\\?.*live=${kind}`));
    expect((await res.json()).total, label).toBe(n);
    await expect(page.getByTestId("addr-live-filter")).toContainText(label);
    if (n > 0) {
      // 滑過第一筆的燈，說明要是同一個狀態
      await page.locator(".n-data-table-tbody tr").first().locator("td").nth(1).locator("span").first().hover();
      await expect(page.locator("body")).toContainText(label);
    }
  }
  // 清掉篩選就回到全部
  await page.getByTestId("addr-live-filter").hover();
  await page.getByTestId("addr-live-filter").locator(".n-base-clear").click();
  await expect(page).not.toHaveURL(/live=/);
});

test("有掃描、從沒看到過的 IP：清單紅燈，詳細資料寫「離線（從未上線）」而不是「未知」", async ({ page }) => {
  await login(page);
  await page.goto("/addresses?live=offline&q=10.20.0.10&exact=1");      // 種子資料：沒有任何來源看到過
  await page.locator(".n-data-table-tbody tr").first().getByText("10.20.0.10", { exact: true }).click();
  const row = page.locator("tr", { hasText: "實際狀態" }).first();
  await expect(row).toContainText("離線（從未上線）", { timeout: 20_000 });
  await expect(row).not.toContainText("未知");
});
