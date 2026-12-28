/** 電源可抽換的型號（R740、C9300）：依電源插槽建立電源埠，套用前可以改數量（擴充卡第一階段）。型號庫要先匯入。 */
import { test, expect, type Page } from "@playwright/test";

const USER = process.env.E2E_ADMIN_USER || "admin";
const PASS = process.env.E2E_ADMIN_PASS || "";
const SHOTS = process.env.E2E_SHOT_DIR || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(300_000);
test.use({ actionTimeout: 30_000, viewport: { width: 1440, height: 1000 } });
const NEW = "psu-slots-e2e";

test("可抽換電源的型號會建立電源埠，數量可以改", async ({ page }) => {
  const r = await page.request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await page.request.get(`/api/v1${u}`, { headers })).json();
  const clean = async () => { for (const d of (await get(`/devices?q=${NEW}&page_size=50`)).items) await page.request.delete(`/api/v1/devices/${d.id}`, { headers }); };
  const st = await get("/device-models/library/status");
  test.skip(!st.installed, "沒有匯入型號庫");
  expect(st.modules).toBeGreaterThan(2000);
  await clean();
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
  const shot = async (p: Page, n: string) => { if (SHOTS) { await p.waitForTimeout(600); await p.screenshot({ path: `${SHOTS}/psu-${n}.png` }); } };

  for (const [query, label, count, want] of [["poweredge r740", "Dell PowerEdge R740", null, ["PSU-1", "PSU-2"]], ["cisco c9300-48p", "Cisco Catalyst 9300-48P", 1, ["PS-A"]]] as const) {
    await page.goto("/devices");
    await page.getByRole("button", { name: "新增", exact: true }).click();
    const dlg = page.locator(".n-modal", { hasText: "從型號庫選" });
    await dlg.locator(".n-form-item", { hasText: "名稱" }).first().locator("input").fill(`${NEW}-${want.length}`);
    await dlg.getByTestId("device-model-picker").click();
    await page.keyboard.type(query);
    await page.locator(".n-base-select-option").filter({ has: page.getByText(label, { exact: true }) }).first().click();
    const sum = dlg.getByTestId("device-model-summary"), box = dlg.getByTestId("device-model-psu").locator("input");
    await expect(sum).toContainText("2 個電源");
    await expect(box).toHaveValue("2");
    if (count) await box.fill(String(count));
    await shot(page, `dialog-${want.length}`);
    await dlg.getByTestId("device-save").click();
    await expect(dlg).toBeHidden({ timeout: 60_000 });
    const d = (await get(`/devices?q=${NEW}-${want.length}&page_size=5`)).items[0];
    const psus = await get(`/device-power-ports?device_id=${d.id}`);
    expect((psus.items ?? psus).map((p: { name: string }) => p.name).sort()).toEqual(want);
    await page.goto(`/devices/${d.id}`);
    await expect(page.getByText(want[0], { exact: true }).first()).toBeVisible();
    await page.getByText(want[0], { exact: true }).first().scrollIntoViewIfNeeded();
    await shot(page, `device-${want.length}`);
  }

  // 型號頁：卡片數量，與「依插槽建立」的說明
  await page.goto("/devices");
  await page.getByTestId("devices-tab-models").click();
  await expect(page.getByTestId("dm-lib-cards")).toContainText("擴充卡");
  await shot(page, "models");
  await page.getByTestId("dm-table").locator("tr", { hasText: "PowerEdge R740" }).first().getByTestId("dm-edit").click();
  const note = page.getByTestId("dm-power-slots");
  await expect(note).toContainText("2 個電源插槽");
  await note.scrollIntoViewIfNeeded();
  await shot(page, "model-edit");
  await clean();
});
