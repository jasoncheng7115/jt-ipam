/**
 * GitHub issue #62：清單的「欄位」選單列出自訂欄位，勾了就顯示在表格裡（子網路／IP／裝置）。
 * 自訂欄位的定義與裝置的值用攔截補上（不動共用的 e2e 資料）；其餘是真的後端。
 */
import { test, expect, type Page } from "@playwright/test";

const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

const DEF = { id: "00000000-0000-4000-8000-00000000cf01", object_type: "device", name: "asset_tag",
  label_zh_tw: "財產編號", label_en_us: "Asset tag", field_type: "text", options: null, validation_regex: null,
  required: false, display_order: 1, created_at: "2026-11-26T00:00:00Z", updated_at: "2026-11-26T00:00:00Z" };

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill("admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: /登入/ }).click();
  await page.waitForURL((u: URL) => !u.pathname.includes("/login"));
}

test("裝置清單：欄位選單列出自訂欄位，勾了表格就有這一欄與值，還原預設會收起來", async ({ page }) => {
  await page.route(/\/api\/v1\/custom-fields\?/, (route) => {
    const kind = new URL(route.request().url()).searchParams.get("object_type");
    return route.fulfill({ json: { items: kind === "device" ? [DEF] : [], total: kind === "device" ? 1 : 0, page: 1, page_size: 500 } });
  });
  await page.route(/\/api\/v1\/devices(\?.*)?$/, async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const resp = await route.fetch();
    const body = await resp.json();
    (body.items ?? []).forEach((d: any, i: number) => { d.custom_fields = { asset_tag: `TAG-${String(100 - i).padStart(3, "0")}` }; });
    return route.fulfill({ response: resp, json: body });
  });
  await login(page);
  await page.goto("/devices");
  await expect(page.locator("thead th[data-col-key='name']")).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "欄位", exact: true }).click();
  const row = page.locator(".col-picker-row[data-picker-key='cf_asset_tag']");
  await expect(row).toContainText("財產編號");                 // 定義載入後才出現在選單
  // 先還原預設（前一次跑留下的偏好不算數）：自訂欄位預設不顯示
  await page.getByRole("button", { name: /還原預設/ }).click();
  const th = page.locator("thead th[data-col-key='cf_asset_tag']");
  await expect(th).toHaveCount(0);
  await row.locator(".n-checkbox").click();
  await expect(th).toContainText("財產編號");
  await expect(page.locator("tbody td", { hasText: /^TAG-\d{3}$/ }).first()).toBeVisible();
  await page.screenshot({ path: "test-results/custom-field-columns.png" });

  // 還原預設值（選單還開著）：自訂欄位又收起來
  await page.getByRole("button", { name: /還原預設/ }).click();
  await expect(th).toHaveCount(0);
});
