/** 5.25 吋外接槽的配件：MINI-203B 裝 6 顆 2.5 吋的抽取架，再換成占兩槽的 3 顆 3.5 吋；自訂、占住的槽、背面電源形式。自己建資料、跑完刪掉。 */
import { test, expect, type Page } from "@playwright/test";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "", DIR = process.env.E2E_SHOT_DIR || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(300_000);
test.use({ actionTimeout: 30_000, viewport: { width: 1440, height: 1100 } });
const HOST = "drivebay-e2e-203b", MICRO = "drivebay-e2e-micro", SRV = "drivebay-e2e-c338b", RACK = "drivebay-e2e-rack", SITE = "drivebay-e2e-site";

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
}

test("外接槽配件：抽取架、占兩槽、自訂、背面電源", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  const clean = async () => { for (const d of (await get("/devices?q=drivebay-e2e&page_size=50")).items) await request.delete(`/api/v1/devices/${d.id}`, { headers });
    for (const x of (await get("/racks?page_size=500")).items) if (x.name === RACK) await request.delete(`/api/v1/racks/${x.id}`, { headers });
    for (const x of (await get("/locations?page_size=500")).items) if (x.name === SITE) await request.delete(`/api/v1/locations/${x.id}`, { headers }); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const model = async (m: string) => (await post("/device-models/from-library", { slug: (await get(`/device-models/library?q=${encodeURIComponent(m)}`)).items.find((x: { model: string }) => x.model === m).slug })).id;
  const shot = async (n: string, el?: ReturnType<Page["getByTestId"]>) => { if (DIR) { await page.waitForTimeout(500); await (el ?? page).screenshot({ path: `${DIR}/drivebay-${n}.png` }); } };
  await clean();
  try {
    const host = await post("/devices", { name: HOST, type: "server", vendor: "GeneSys", model: "MINI-203B", device_model_id: await model("MINI-203B") });
    const micro = await post("/devices", { name: MICRO, type: "server", vendor: "GeneSys", model: "MICRO-100B", device_model_id: await model("MICRO-100B") });
    await login(page);
    await request.patch("/api/v1/me/preferences", { headers, data: { theme: "light" } });
    await page.evaluate(() => { localStorage.setItem("theme", "light"); localStorage.setItem("jt.plateStyle", "real"); });
    await page.goto(`/devices/${host.id}`);
    const panel = page.getByTestId("device-cards"), dlg = page.getByTestId("card-picker"), chg = page.getByTestId("card-change"), front = panel.getByTestId("cards-plate-front");
    await expect(front.locator("[data-slot='od1']")).toBeVisible();
    await expect(front.locator("[data-slot='od2']")).toBeVisible();

    // 槽 1 裝 RW625-12G：從圖上的空槽點開；不問連接埠
    await front.locator("[data-slot='od1']").hover();
    await expect(page.locator(".n-popover, .n-tooltip").filter({ hasText: "2.5" }).first()).toBeVisible();
    await shot("tip");
    await front.locator("[data-slot='od1']").click();
    await dlg.getByTestId("card-pick-gs-rw625-12g").click();
    await expect(dlg.getByTestId("card-plan-name")).toContainText("RW625-12G");
    await shot("pick-rw625");
    await dlg.getByTestId("card-apply").click();
    await expect(dlg).toBeHidden();
    await expect(panel.getByTestId("slot-od1")).toContainText("RW625-12G");
    await expect(panel.getByTestId("card-install-od2")).toBeVisible();
    await page.mouse.move(5, 5);
    await shot("rw625"); await shot("rw625-panel", panel);

    // 換成占兩槽的 RW335-12G：槽 2 標示被占著，不能再裝
    await panel.getByTestId("card-replace-od1").click();
    await dlg.getByTestId("card-pick-gs-rw335-12g").click();
    await expect(dlg.getByTestId("card-plan-name")).toContainText("RW335-12G");
    await shot("pick-rw335");
    await dlg.getByTestId("card-apply").click();
    await expect(dlg).toBeHidden();
    await expect(panel.getByTestId("slot-od2")).toContainText("RW335-12G");
    await expect(panel.getByTestId("card-install-od2")).toHaveCount(0);
    await page.mouse.move(5, 5);
    await shot("rw335"); await shot("rw335-panel", panel);
    const refused = await request.post(`/api/v1/devices/${host.id}/cards`, { headers, data: { bay_key: "od2", card: { builtin: "gs-rw625-12g" } } });
    expect(refused.status()).toBeGreaterThanOrEqual(400);

    // 背面的電源形式
    await panel.getByTestId("cards-layout-rear").click();
    await page.locator(".n-base-select-option", { hasText: "PS2" }).click();
    await expect.poll(async () => (await get(`/devices/${host.id}`)).rear_layout).toBe("PS2");
    await shot("ps2-panel", panel);

    // 拆下後自訂：4 顆 2.5 吋、占 1 槽
    await panel.getByTestId("card-remove-od1").click();
    await chg.getByTestId("card-change-apply").click();
    await expect(chg).toBeHidden();
    await panel.getByTestId("card-install-od2").click();
    await dlg.getByText("快速自訂", { exact: true }).click();
    await dlg.getByTestId("cage-custom-drives").locator("input").fill("4");
    await dlg.getByTestId("cage-custom-drives").locator("input").press("Tab");
    await expect(dlg.getByTestId("cage-custom-span")).toHaveCount(0);            // 後面沒有槽了，不必問
    await expect(dlg.getByTestId("card-plan-name")).toContainText("4 x 2.5");
    await shot("custom");
    await dlg.getByTestId("card-apply").click();
    await expect(dlg).toBeHidden();
    await expect(panel.getByTestId("slot-od2")).toContainText("4 x 2.5");

    // 機櫃圖也畫出抽取架
    const site = await post("/locations", { name: SITE }), rack = await post("/racks", { name: RACK, location_id: site.id, u_height: 9 });
    const srv = await post("/devices", { name: SRV, type: "server", vendor: "GeneSys", model: "C338B", device_model_id: await model("C338B"), rack_id: rack.id, u_position: 4, u_size: 3 });
    await post(`/devices/${srv.id}/cards`, { bay_key: "od1", card: { builtin: "gs-rw435-12g" } });
    await page.goto(`/racks?rack=${rack.id}`);
    await expect(page.getByText(SRV).first()).toBeVisible();
    await shot("rack");

    // 手機與深色
    await request.patch("/api/v1/me/preferences", { headers, data: { theme: "dark" } });
    await page.evaluate(() => localStorage.setItem("theme", "dark"));
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/devices/${micro.id}`);
    await expect(panel.getByTestId("card-install-od1")).toBeVisible();
    await panel.scrollIntoViewIfNeeded();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    await shot("mobile-dark", panel);
  } finally {
    await request.patch("/api/v1/me/preferences", { headers, data: { theme: "light" } });
    await clean();
  }
});
