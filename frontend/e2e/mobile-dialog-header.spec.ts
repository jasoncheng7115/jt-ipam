/** 手機寬度的對話框標題列：關閉鈕要跟標題同一行、在右邊（曾經掉到標題下一行的左邊）。 */
import { test, expect } from "@playwright/test";

const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS env 才能跑");
test.setTimeout(180_000);
test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

test("對話框的關閉鈕在標題右邊", async ({ page }) => {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(process.env.E2E_ADMIN_USER || "admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto("/racks");
  await page.getByRole("button", { name: /找空位/ }).first().click();
  const header = page.getByRole("dialog").locator(".n-card-header").first();
  await expect(header).toBeVisible();
  await page.waitForTimeout(600);
  const title = (await header.locator(".n-card-header__main").boundingBox())!;
  const close = (await header.locator(".n-card-header__close").boundingBox())!;
  expect(close.x).toBeGreaterThan(title.x + title.width - 1);
  expect(close.y + close.height / 2).toBeGreaterThan(title.y);
  expect(close.y + close.height / 2).toBeLessThan(title.y + title.height);
  if (process.env.E2E_SHOT_DIR) await page.screenshot({ path: `${process.env.E2E_SHOT_DIR}/dialog-header.png` });
});
