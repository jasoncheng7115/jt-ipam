/** 型號庫每週更新的自動審核：沒通過的數量在「型號」頁上方，按下去看得到原因；沒有就不顯示。 */
import { test, expect } from "@playwright/test";

const USER = process.env.E2E_ADMIN_USER || "admin";
const PASS = process.env.E2E_ADMIN_PASS || "";
const SHOTS = process.env.E2E_SHOT_DIR || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(120_000);
test.use({ actionTimeout: 30_000 });

const HELD = [
  { slug: "acme-1", manufacturer: "Acme", model: "Switch 48", new: false, reasons: [{ code: "ports", old: 48, new: 0 }, { code: "height", old: 1, new: 0 }] },
  { slug: "acme-2", manufacturer: "Acme", model: "PDU 24", new: false, reasons: [{ code: "correction", old: null, new: null }] },
  { slug: "acme-3", manufacturer: "Acme", model: "Chassis X", new: true, reasons: [{ code: "height", old: null, new: 88 }] },
];

for (const width of [1440, 390]) {
  test(`沒通過自動審核的型號列得出原因（${width}）`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    let held = HELD;
    await page.route("**/api/v1/device-models/library/status", async (route) => {
      const body = await (await route.fetch()).json();
      await route.fulfill({ json: { ...body, installed: true, held, held_count: held.length, kept: held.length ? 640 : 0 } });
    });
    await page.goto("/login");
    await page.getByPlaceholder(/帳號|Username/).fill(USER);
    await page.getByPlaceholder(/密碼|Password/).fill(PASS);
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page).not.toHaveURL(/\/login/);
    await page.goto("/devices");
    await page.getByTestId("devices-tab-models").click();
    await expect(page.getByTestId("device-library")).toContainText("一次刪除了 640 個型號");
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/review-${width}-bar.png` });
    await page.getByTestId("dm-held").click();
    const table = page.getByTestId("dm-held-table");
    await expect(table.locator("tbody tr.n-data-table-tr")).toHaveCount(3);
    await expect(table).toContainText("連接埠數 48 → 0、高度（U） 1 → 0");
    await expect(table).toContainText("會改掉 jt-ipam 查證過的規格");
    await expect(table).toContainText("新型號，未加入");
    if (SHOTS) { await page.waitForTimeout(400); await page.screenshot({ path: `${SHOTS}/review-${width}.png` }); }
    held = [];
    await page.reload();
    await page.getByTestId("devices-tab-models").click();
    await expect(page.getByTestId("device-library")).toBeVisible();
    await expect(page.getByTestId("dm-held")).toHaveCount(0);
  });
}
