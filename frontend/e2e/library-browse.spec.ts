/** 型號庫不用先搜尋就能瀏覽、設備圖可切換擬真與線稿（使用者 2026-12-26）。型號庫要先匯入。 */
import { test, expect, type Page } from "@playwright/test";

const USER = process.env.E2E_ADMIN_USER || "admin";
const PASS = process.env.E2E_ADMIN_PASS || "";
const SHOTS = process.env.E2E_SHOT_DIR || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(240_000);
test.use({ actionTimeout: 30_000, viewport: { width: 1440, height: 1000 } });
const shot = async (page: Page, name: string) => { if (SHOTS) { await page.waitForTimeout(700); await page.screenshot({ path: `${SHOTS}/${name}.png` }); } };

test("瀏覽、一次加入多個、編輯裝置時選用、切換畫法", async ({ page }) => {
  const r = await page.request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await page.request.get(`/api/v1${u}`, { headers })).json();
  test.skip(!(await get("/device-models/library/status")).installed, "沒有匯入型號庫");
  // 這兩款別的測試不會用到：同時間被加進來就勾不了
  const want = ["DS1522+", "RS822+"];
  const drop = async () => { for (const m of (await get("/device-models?q=synology&page_size=500")).items) if (want.includes(m.model)) await page.request.delete(`/api/v1/device-models/${m.id}`, { headers }); };
  await drop();
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto("/devices");
  await page.getByTestId("devices-tab-models").click();
  await page.getByTestId("dm-add").click();
  const lib = page.getByTestId("library-browser");
  const rows = lib.locator("tbody tr.n-data-table-tr");
  await expect(rows).toHaveCount(50);                                   // 還沒打字就有
  await lib.getByPlaceholder("篩選廠牌").fill("synology");
  await lib.getByRole("button", { name: /^Synology/ }).click();
  await expect(rows.first()).toContainText("Synology");
  for (const m of want) {
    await lib.getByTestId("dlb-q").locator("input").fill(m);
    await rows.filter({ has: page.locator("b", { hasText: new RegExp(`^${m.replace("+", "\\+")}$`) }) }).locator(".n-checkbox").click();
  }
  await rows.first().locator(".n-data-table-expand-trigger").click();
  await expect(lib.getByTestId("faceplate")).toHaveCount(2);
  await shot(page, "lb-browse");
  await expect(lib.getByTestId("dlb-add")).toContainText("2");          // 換了關鍵字，先前勾的還在
  await lib.getByTestId("dlb-add").click();
  await expect(lib).toBeHidden();
  const table = page.getByTestId("dm-table");
  const find = page.locator(".n-input", { has: page.locator('input[placeholder="篩選"]') }).locator("input").last();
  await find.fill("synology");                                         // 型號多的時候這兩款不一定在第一頁
  for (const m of want) await expect(table).toContainText(m);
  await shot(page, "lb-models");
  await page.getByTestId("plate-style").click();
  await page.locator(".n-dropdown-option", { hasText: "單色線稿" }).click();
  await expect(table.getByTestId("faceplate").first().locator("path").first()).toHaveAttribute("stroke", "currentColor");
  await shot(page, "lb-models-line");
  await table.locator("tr", { hasText: "RS822+" }).getByTestId("dm-edit").click();
  await page.locator(".dm-photos").scrollIntoViewIfNeeded();
  await shot(page, "lb-edit");
  await page.keyboard.press("Escape");

  await page.goto("/devices");
  await page.getByRole("button", { name: "新增", exact: true }).click();
  await page.getByTestId("device-model-browse").click();
  await lib.getByTestId("dlb-q").locator("input").fill("poweredge r740xd");
  await rows.filter({ has: page.locator("b", { hasText: /^PowerEdge R740xd$/ }) }).getByTestId("dlb-use").click();
  await expect(page.getByTestId("device-model-summary")).toContainText("2U");
  await page.keyboard.press("Escape");
  await drop();
});

test("機櫃圖上的設備圖", async ({ page }) => {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
  const r = await page.request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  // 自己的機櫃與裝置：共用的 rp-a 會被 rack-models-space 暫時拿掉型號，同時跑就沒有圖（2026-12-31）
  const get = async (u: string) => (await page.request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await page.request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "沒有匯入型號庫");
  const model = await post("/device-models/from-library", { slug: (await get(`/device-models/library?q=${encodeURIComponent("PowerEdge R750")}&page_size=5`)).items[0].slug });
  const name = `lb-rack-${Date.now()}`, loc = await post("/locations", { name }), rack = await post("/racks", { name, u_height: 24, location_id: loc.id });
  const dev = await post("/devices", { name, type: "server", device_model_id: model.id, rack_id: rack.id, u_position: 3, u_size: 2, rack_face: "front" });
  try {
  await page.goto(`/racks?rack=${rack.id}`);
  await expect(page.locator(".d-photo").first()).toBeVisible();
  await shot(page, "lb-rack");
  await page.getByTestId("plate-style").first().click();
  await page.locator(".n-dropdown-option", { hasText: "單色線稿" }).click();
  await shot(page, "lb-rack-line");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/devices");
  await page.getByTestId("devices-tab-models").click();
  await page.getByTestId("dm-add").click();
  await expect(page.getByTestId("dlb-table")).toBeVisible();
  await shot(page, "lb-mobile");
  } finally { for (const u of [`/devices/${dev.id}`, `/racks/${rack.id}`, `/locations/${loc.id}`]) await page.request.delete(`/api/v1${u}`, { headers }); }
});
