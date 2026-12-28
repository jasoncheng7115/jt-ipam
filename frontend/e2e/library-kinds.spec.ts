/** 各種外形的設備圖在型號庫視窗裡看得清楚：直立排插、導軌式、主機板、刀鋒（使用者 2026-12-27）。型號庫要先匯入。 */
import { test, expect } from "@playwright/test";

const USER = process.env.E2E_ADMIN_USER || "admin";
const PASS = process.env.E2E_ADMIN_PASS || "";
const SHOTS = process.env.E2E_SHOT_DIR || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(180_000);
test.use({ actionTimeout: 30_000, viewport: { width: 1440, height: 1000 } });

test("排插、導軌式、主機板、刀鋒的設備圖", async ({ page }) => {
  const r = await page.request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  test.skip(!(await (await page.request.get("/api/v1/device-models/library/status", { headers })).json()).installed, "沒有匯入型號庫");
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto("/devices");
  await page.getByTestId("devices-tab-models").click();
  await page.getByTestId("dm-add").click();
  const lib = page.getByTestId("library-browser"), rows = lib.locator("tbody tr.n-data-table-tr");
  for (const m of ["PX3-5516", "AP8858", "EDS-G308", "PowerEdge M640", "Motherboard X12SCA-5F"]) {
    await lib.getByTestId("dlb-q").locator("input").fill(m);
    const row = rows.filter({ has: page.locator("b", { hasText: new RegExp(`^${m}$`) }) });
    await row.locator(".n-data-table-expand-trigger").click();
    const plate = lib.getByTestId("faceplate").first();
    await expect(plate).toBeVisible();
    const box = (await plate.boundingBox())!, dialog = (await lib.boundingBox())!;
    expect(box.x + box.width).toBeLessThanOrEqual(dialog.x + dialog.width + 1);          // 長條的圖不超出視窗
    if (SHOTS) { await page.waitForTimeout(500); await page.screenshot({ path: `${SHOTS}/kind-${m.replace(/\W+/g, "-")}.png` }); }
    await row.locator(".n-data-table-expand-trigger").click();
  }
});
