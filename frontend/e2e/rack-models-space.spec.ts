/**
 * 裝置型號庫、機櫃找空位與預留（使用者 2026-12-25「先做 1 3」）。
 * 資料由 seed_rackplan.py 準備：機房 rp-room，機櫃 rp-a（有裝置）、rp-b（空的）；型號庫要先匯入。
 */
import { test, expect, type APIRequestContext, type Page } from "@playwright/test";

const USER = process.env.E2E_ADMIN_USER || "admin";
const PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(400_000);
test.use({ actionTimeout: 45_000, viewport: { width: 1440, height: 1000 } });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}
async function api(request: APIRequestContext) {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  return {
    get: async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json(),
    patch: async (u: string, data: object) => expect((await request.patch(`/api/v1${u}`, { headers, data })).ok()).toBe(true),
    del: (u: string) => request.delete(`/api/v1${u}`, { headers }),
  };
}
async function pickModel(page: Page, scope: ReturnType<Page["locator"]>, q: string, label: string) {
  await scope.getByTestId("device-model-picker").click();
  await page.keyboard.type(q);
  await page.locator(".n-base-select-option", { hasText: label }).first().click();
}
const NEW = "rp-e2e-new";

test("從型號庫選型號新增裝置：補 U 數、加連接埠與電源；清單看得到型號", async ({ page, request }) => {
  const a = await api(request);
  for (const d of (await a.get(`/devices?q=${NEW}&page_size=50`)).items) await a.del(`/devices/${d.id}`);
  const st = await a.get("/device-models/library/status");
  test.skip(!st.installed || !(await a.get("/racks?page_size=500")).items.some((r: { name: string }) => r.name === "rp-a"), "沒有測試資料");
  // 重跑時先拿掉上一次連好的型號，建議清單才有東西
  for (const n of ["rp-srv1", "rp-sw1", "rp-fw1"]) await a.patch(`/devices/${(await a.get(`/devices?q=${n}&page_size=5`)).items[0].id}`, { device_model_id: null });
  await login(page);
  await page.goto("/devices");
  await page.getByRole("button", { name: "新增", exact: true }).click();
  const dlg = page.locator(".n-modal", { hasText: "從型號庫選" });
  await dlg.locator(".n-form-item", { hasText: "名稱" }).first().locator("input").fill(NEW);
  await pickModel(page, dlg, "cisco 9300-48p", "Cisco Catalyst 9300-48P");
  await expect(dlg.getByTestId("device-model-summary")).toContainText("1U");
  await expect(dlg.locator(".n-form-item", { hasText: "製造商" }).locator("input")).toHaveValue("Cisco");
  await page.screenshot({ path: "test-results/rp-device-dialog.png" });
  await dlg.getByTestId("device-save").click();
  await expect(dlg).toBeHidden({ timeout: 60_000 });
  const d = (await a.get(`/devices?q=${NEW}&page_size=5`)).items[0];
  expect(d.u_size).toBe(1);
  expect(d.device_model_id).toBeTruthy();
  const ports = await a.get(`/device-ports?device_id=${d.id}`);
  expect(ports.length).toBeGreaterThan(48);
  expect(ports.filter((p: { name: string }) => /[{}]/.test(p.name))).toEqual([]);      // 上游的範本變數要展開

  await page.getByTestId("devices-tab-models").click();
  await expect(page.getByTestId("device-library")).toContainText("個型號");
  await expect(page.getByTestId("dm-table")).toContainText("Catalyst 9300-48P");
  await page.waitForTimeout(1500);
  await page.screenshot({ path: "test-results/rp-models.png" });
  await page.getByTestId("dm-edit").first().click();
  await page.waitForTimeout(1200);
  await page.screenshot({ path: "test-results/rp-model-edit.png" });
  await page.keyboard.press("Escape");
  await page.getByTestId("dm-suggest").click();
  const sug = page.getByTestId("dm-sug-table");
  await expect(sug).toContainText("rp-srv1", { timeout: 60_000 });
  await expect(page.locator(".n-modal .n-spin")).toHaveCount(0, { timeout: 30_000 });
  await page.screenshot({ path: "test-results/rp-suggest.png" });
  await expect(sug).not.toContainText("rp-vm");             // 虛擬機的「型號」不拿去比對
  await page.getByTestId("dm-sug-apply").click();
  await expect(sug).not.toContainText("rp-srv1", { timeout: 90_000 });
  await expect(sug).toContainText("rp-similar");            // 只有相近的：沒有自動勾，留著給人確認
});

test("找空位、預留、機櫃圖上看得到、放進裝置後預留結束", async ({ page, request }) => {
  const a = await api(request);
  for (const r of await a.get("/rack-reservations?include_expired=true")) if (r.name === "e2e 備份主機") await a.del(`/rack-reservations/${r.id}`);
  const rack = (await a.get("/racks?page_size=500")).items.find((r: { name: string }) => r.name === "rp-b");
  test.skip(!rack, "沒有測試資料");
  await login(page);
  await page.goto("/racks");
  await page.getByTestId("rack-find-space").click();
  await page.getByTestId("rs-u").locator("input").fill("2");
  await page.getByTestId("rs-w").locator("input").fill("500");
  await page.getByTestId("rs-search").click();
  const row = page.getByTestId("rs-table").locator("tr", { hasText: "rp-b" });
  await expect(row).toContainText("U1–U24");
  await expect(row).toContainText("無法確定");
  await page.screenshot({ path: "test-results/rp-find.png" });
  await row.getByTestId("rs-reserve").click();
  await page.getByTestId("rr-name").locator("input").fill("e2e 備份主機");
  await page.waitForTimeout(700);
  await page.screenshot({ path: "test-results/rp-reserve.png" });
  await page.getByTestId("rr-save").click();
  await expect(row).toContainText("U3–U24", { timeout: 30_000 });      // 結果跟著更新
  await row.getByRole("button", { name: "檢視" }).click();
  const box = page.getByTestId("rack-reservation");
  await expect(box).toContainText("預留：e2e 備份主機");
  await box.scrollIntoViewIfNeeded();
  await page.waitForTimeout(800);
  await page.screenshot({ path: "test-results/rp-rack-b.png" });
  await box.click();
  await page.getByTestId("rr-device").click();
  await page.keyboard.type("rp-similar");
  await page.locator(".n-base-select-option", { hasText: "rp-similar" }).click();
  await page.getByTestId("rr-place").click();
  await expect(box).toHaveCount(0, { timeout: 30_000 });
  await expect(page.locator(".rack-frame")).toContainText("rp-similar");
  // 還原
  const d = (await a.get("/devices?q=rp-similar&page_size=5")).items[0];
  expect([d.u_position, d.rack_id]).toEqual([1, rack.id]);
  const token = (await (await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } })).json()).access_token;
  await request.patch(`/api/v1/devices/${d.id}`, { headers: { Authorization: `Bearer ${token}` }, data: { rack_id: null, u_position: null, u_size: null } });
});

test("機櫃圖用型號照片，可以關掉", async ({ page, request }) => {
  const a = await api(request);
  const rack = (await a.get("/racks?page_size=500")).items.find((r: { name: string }) => r.name === "rp-a");
  test.skip(!rack, "沒有測試資料");
  await login(page);
  await page.goto(`/racks?rack=${rack.id}`);
  await expect(page.locator(".d-photo").first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(800);
  await page.screenshot({ path: "test-results/rp-rack-a.png" });
  await page.getByTestId("plate-style").first().click();
  await page.locator(".n-dropdown-option", { hasText: "不顯示" }).click();
  await expect(page.locator(".d-photo")).toHaveCount(0);
  await page.getByTestId("plate-style").first().click();
  await page.locator(".n-dropdown-option", { hasText: "擬真" }).click();
});
