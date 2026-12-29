/**
 * 直立裝的長條 PDU：機櫃側邊、放大檢視、裝置表單；層架上的擬真圖與提示卡的型號；型號下拉選單的寬度。
 * 自己建資料、跑完刪掉。截圖存到 E2E_SHOT_DIR（沒設就放 test-results）。
 */
import { test, expect, type Page } from "@playwright/test";

const PASS = process.env.E2E_ADMIN_PASS || "";
const DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(300_000);
test.use({ viewport: { width: 1600, height: 1100 }, deviceScaleFactor: 2 });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill("admin");
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}

test("直立 PDU、層架擬真圖、型號選單", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: "admin", password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const sfx = Date.now().toString(36);
  const loc = await post("/locations", { name: `e2e-sm-${sfx}` });
  const rack = await post("/racks", { name: `SM-${sfx}`, location_id: loc.id, u_height: 42, width_mm: 800 });
  const shelf = await post("/racks", { name: `SH-${sfx}`, location_id: loc.id, u_height: 4, kind: "shelf" });
  const ids: string[] = [];
  const model = (slug: string) => post("/device-models/from-library", { slug });
  const device = async (data: object) => { const d = await post("/devices", { location_id: loc.id, ...data }); ids.push(d.id); return d; };
  try {
    const srv = await model("dell-poweredge-r760"), pdu = await model("apc-ap8853"), mini = await model("genesys-mini-202b").catch(() => model("dell-poweredge-t350"));
    await device({ name: `sm-srv-${sfx}`, type: "server", rack_id: rack.id, u_position: 10, u_size: 2, device_model_id: srv.id });
    const a = await device({ name: `sm-pdu-a-${sfx}`, type: "pdu", rack_id: rack.id, side_mount: "left", side_len: 41, device_model_id: pdu.id });
    const b = await device({ name: `sm-pdu-b-${sfx}`, type: "pdu", location_id: loc.id, device_model_id: pdu.id });
    const box = await device({ name: `sm-box-${sfx}`, type: "server", vendor: "proxmox", model: "Reported Board", rack_id: shelf.id, u_position: 2, u_size: 1, device_model_id: mini.id });
    await login(page);

    // 機櫃頁：背面看得到直立的 PDU，正面是淡的；用側邊的＋把第二支裝上去
    await page.goto(`/racks?rack=${rack.id}`);
    const card = page.locator(".rack-diagram-card").first(), side = card.getByTestId("rack-side-device");
    await expect(side).toHaveCount(1, { timeout: 20_000 });
    await expect(side).toHaveClass(/is-ghost/);
    await card.getByText(/^背面/).first().click();
    await expect(side).not.toHaveClass(/is-ghost/);
    await expect(side.locator("svg")).toBeVisible();
    const s1 = (await side.boundingBox())!;
    expect(s1.height / s1.width).toBeGreaterThan(20);
    await card.getByTestId("rack-side-add-left").click({ position: { x: 10, y: 40 } });
    const fields = page.getByTestId("side-mount-fields");
    await expect(fields).toBeVisible();
    await page.locator(".n-modal .n-select").first().click();
    await page.keyboard.type(`sm-pdu-b-${sfx}`);
    await page.locator(".n-base-select-option", { hasText: `sm-pdu-b-${sfx}` }).click();
    await expect(fields.getByTestId("side-len").locator("input")).toHaveValue("41");
    await page.screenshot({ path: `${DIR}/side-place.png` });
    await page.getByRole("button", { name: "確定", exact: true }).click();
    await expect(side).toHaveCount(2, { timeout: 15_000 });
    const boxes = await Promise.all([0, 1].map(async (i) => (await side.nth(i).boundingBox())!));
    expect(Math.abs(boxes[0].x - boxes[1].x)).toBeGreaterThanOrEqual(boxes[0].width - 1);       // 並排，不重疊
    await side.first().hover();
    await expect(page.locator(".rack-tip", { hasText: "AP8853" })).toBeVisible();
    await page.screenshot({ path: `${DIR}/side-rear.png` });
    expect((await get(`/devices/${b.id}`)).side_col).toBe(1);

    // 裝置頁：直立位置、直立的設備圖、點開放大
    await page.goto(`/devices/${a.id}`);
    await expect(page.getByText("左側第 1 排，U1–U41")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId("upright-plate")).toBeVisible();
    await page.screenshot({ path: `${DIR}/side-device.png`, fullPage: true });
    // 編輯：改成佔 U 位要填位置；直立的欄位帶著原值
    await page.getByRole("button", { name: "編輯", exact: true }).click();
    await expect(page.getByTestId("side-mount-fields")).toBeVisible({ timeout: 15_000 });
    await page.getByTestId("side-cord").click();
    await page.locator(".n-base-select-option", { hasText: "朝下" }).click();
    await page.getByTestId("side-mount-fields").scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${DIR}/side-form.png` });
    // 型號選單比欄位寬，看得到完整名稱
    const picker = page.getByTestId("device-model-picker");
    await picker.click();
    await page.keyboard.type("sx6012");
    const opt = page.locator(".dmp-opt", { hasText: "SX6012F-1BFS" }).first();
    await expect(opt).toBeVisible({ timeout: 15_000 });
    expect(await opt.locator(".dmp-name").evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(true);
    await page.screenshot({ path: `${DIR}/model-menu.png` });
    await page.keyboard.press("Escape");
    await page.getByTestId("device-save").click();
    await expect.poll(async () => (await get(`/devices/${a.id}`)).side_flip).toBe(true);

    // 層架：照實際大小畫擬真圖，提示卡寫選用的型號與回報的型號
    await page.goto(`/racks?rack=${shelf.id}`);
    const real = page.getByTestId("device-real");
    await expect(real.locator("svg")).toBeVisible({ timeout: 20_000 });
    // 照實際大小畫的裝置沒有外框線（曾經被後面的樣式蓋回上下兩條灰線，使用者 2026-12-29）
    const edges = await real.first().locator("xpath=ancestor::div[contains(@class,'u-part')][1]").evaluate((e) => {
      const c = getComputedStyle(e);
      return [c.borderTopColor, c.borderRightColor, c.borderBottomColor, c.borderLeftColor];
    });
    expect(edges).toEqual(Array(4).fill("rgba(0, 0, 0, 0)"));
    await real.locator("xpath=ancestor::div[contains(@class,'u-part')][1]").hover();
    await expect(page.getByTestId("rack-tip-model")).toHaveText(`${mini.manufacturer} ${mini.model}`);
    await expect(page.locator(".rack-tip", { hasText: "Reported Board" })).toBeVisible();
    await page.screenshot({ path: `${DIR}/shelf-real.png` });
    // 立起來擺：圖轉 90 度，變成高的
    const flat = (await real.first().locator("svg").boundingBox())!;
    expect(flat.width).toBeGreaterThan(0);
    const mac = await model("apple-mac-mini-m1-2020").catch(() => null);
    if (mac) {
      const m = await device({ name: `sm-mac-${sfx}`, type: "server", rack_id: shelf.id, u_position: 1, u_size: 1, on_edge: true, device_model_id: mac.id });
      await page.goto(`/racks?rack=${shelf.id}`);
      const up = page.locator(".u-part", { hasText: `sm-mac-${sfx}` }).getByTestId("device-real").locator("svg");
      await expect(up).toBeVisible({ timeout: 20_000 });
      const b2 = (await up.boundingBox())!;
      expect(b2.height).toBeGreaterThan(b2.width * 2);
      await up.scrollIntoViewIfNeeded();
      await page.screenshot({ path: `${DIR}/shelf-edge.png` });
      await page.goto(`/devices/${m.id}`);
      await expect(page.locator(".n-spin-container--spinning, .n-spin-body")).toHaveCount(0, { timeout: 60_000 });
      await page.getByRole("button", { name: "編輯", exact: true }).click();
      await expect(page.getByTestId("device-on-edge")).toBeVisible({ timeout: 15_000 });
    }
    await page.goto(`/devices/${box.id}`);
    await expect(page.getByTestId("device-model")).toHaveText(mini.model, { timeout: 20_000 });
    const info = (await page.locator(".dev-head-info").boundingBox())!;
    await page.waitForTimeout(500);
    const thumb = (await page.locator(".dev-head-rack .rack-frame").boundingBox())!;
    expect(thumb.height).toBeLessThanOrEqual(Math.max(460, info.height) + 2);
    await page.screenshot({ path: `${DIR}/shelf-device.png` });
  } finally {
    for (const id of ids) await request.delete(`/api/v1/devices/${id}`, { headers });
    for (const x of [rack, shelf]) await request.delete(`/api/v1/racks/${x.id}`, { headers });
    await request.delete(`/api/v1/locations/${loc.id}`, { headers });
  }
});
