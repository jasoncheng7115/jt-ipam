/** 顯示卡：型號庫只看顯示卡、搜尋、占幾槽、畫出輸出孔。自己建資料、跑完刪掉。 */
import { test, expect, type Page } from "@playwright/test";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "", DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(150_000);
test.use({ actionTimeout: 20_000, viewport: { width: 1440, height: 1000 } });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
}

test("顯示卡：依類型找、裝上去蓋住下一槽、改占幾槽", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const found = (await get(`/device-models/library?q=${encodeURIComponent("Dell PowerEdge R740")}`)).items.find((x: { model: string }) => x.model === "PowerEdge R740");
  const model = await post("/device-models/from-library", { slug: found.slug });
  const host = await post("/devices", { name: `gpu-e2e-${Date.now().toString(36)}`, type: "server", device_model_id: model.id });
  try {
    await login(page);
    await page.evaluate(() => localStorage.setItem("jt.plateStyle", "real"));
    await page.goto(`/devices/${host.id}`);
    const panel = page.getByTestId("device-cards"), dlg = page.getByTestId("card-picker");
    await panel.getByTestId("card-install-pcie2").click();
    await dlg.locator(".n-tabs-tab", { hasText: "型號庫" }).click();
    await dlg.getByTestId("card-type").click();
    await page.locator(".n-base-select-option", { hasText: "顯示卡" }).click();
    await expect(dlg.locator("[data-testid^='card-pick-gpu-']").first()).toBeVisible();
    await expect(dlg.locator(".cp-item:not([data-testid^='card-pick-gpu-']):visible")).toHaveCount(0);
    await page.screenshot({ path: `${DIR}/gpu-list.png` });
    await dlg.getByTestId("card-search").locator("input").fill("rtx pro 6000 max-q");
    const card = dlg.getByTestId("card-pick-gpu-nvidia-rtx-pro-6000-blackwell-max-q-workstation-edit");
    await expect(card).toContainText("占 2 槽"); await card.click();
    await expect(dlg.getByTestId("card-plan-name")).toContainText("RTX PRO 6000"); await expect(dlg.getByTestId("card-span").locator("input")).toHaveValue("2");
    await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/gpu-pick.png` });
    await dlg.getByTestId("card-apply").click(); await expect(dlg).toBeHidden();
    await expect(panel.getByTestId("slot-pcie2")).toContainText("RTX PRO 6000"); await expect(panel).toContainText("占用");
    await expect(panel.getByTestId("card-install-pcie3")).toHaveCount(0);
    await page.screenshot({ path: `${DIR}/gpu-installed.png`, fullPage: true });

    // 換過散熱器只占一槽：下一槽空出來
    const id = (await get(`/devices/${host.id}/cards`)).bays.find((b: { key: string }) => b.key === "pcie2").card;
    await panel.getByTestId("card-replace-pcie2").click();
    await dlg.getByTestId(`card-pick-${id.card.id}`).click();
    await dlg.getByTestId("card-span").locator("input").fill("1"); await dlg.getByTestId("card-span").locator("input").press("Enter");
    await expect.poll(async () => dlg.getByTestId("card-apply").isEnabled()).toBe(true);
    await dlg.getByTestId("card-apply").click(); await expect(dlg).toBeHidden();
    await expect(panel.getByTestId("card-install-pcie3")).toBeVisible();
  } finally { await request.delete(`/api/v1/devices/${host.id}`, { headers }); }
});
