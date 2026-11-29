/**
 * GitHub issue #61：只被授權某個「單位」（物件層級授權）的帳號，左側要看得到「單位」、頁面進得去。
 * 以前選單與路由只看 is_admin，被授權的人看不到、手動輸入網址也被送回首頁。
 * 用 admin 登入後把 /auth/me 改成「非管理員、只看得到 customer、不能新增」來驗畫面（後端權限由 pytest 驗）。
 */
import { test, expect } from "@playwright/test";

const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

test("物件層級授權的單位：選單看得到、頁面進得去、不能新增", async ({ page }) => {
  await page.route("**/api/v1/auth/me", async (route) => {
    const resp = await route.fetch();
    const body = await resp.json();
    Object.assign(body, { is_admin: false, has_global_read: false, has_visibility: true,
                          visible_types: ["customer"], create_types: [], can_edit: true });
    await route.fulfill({ response: resp, body: JSON.stringify(body) });
  });
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill("admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: /登入/ }).click();
  await page.waitForURL((u: URL) => !u.pathname.includes("/login"));

  await expect(page.locator(".n-menu-item", { hasText: "單位" }).first()).toBeVisible({ timeout: 15_000 });
  await page.goto("/customers");
  await expect(page).toHaveURL(/\/customers$/);
  await expect(page.getByRole("button", { name: /新增/ })).toBeDisabled();
  await page.screenshot({ path: "test-results/customer-object-grant.png" });
});

test("沒有任何單位授權的帳號：選單沒有「單位」、網址進去會回首頁", async ({ page }) => {
  await page.route("**/api/v1/auth/me", async (route) => {
    const resp = await route.fetch();
    const body = await resp.json();
    Object.assign(body, { is_admin: false, has_global_read: false, has_visibility: true,
                          visible_types: ["subnet"], create_types: [] });
    await route.fulfill({ response: resp, body: JSON.stringify(body) });
  });
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill("admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: /登入/ }).click();
  await page.waitForURL((u: URL) => !u.pathname.includes("/login"));
  await expect(page.locator(".n-menu-item", { hasText: "子網路" }).first()).toBeVisible({ timeout: 15_000 });
  await expect(page.locator(".n-menu-item", { hasText: /^單位$/ })).toHaveCount(0);
  await page.goto("/customers");
  await expect(page).not.toHaveURL(/\/customers/);
});
