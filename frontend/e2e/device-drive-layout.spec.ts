import { test, expect, type Page } from "@playwright/test";
import { ownRoom } from "./helpers/ownRoom";

/** 裝置頁的設備圖：每台有型號的裝置都有；伺服器可選硬碟配置；右上的機櫃縮圖整張放得下 */
const PASS = process.env.E2E_ADMIN_PASS || "", USER = process.env.E2E_ADMIN_USER || "admin", DIR = process.env.E2E_SHOT_DIR || "", RACK = "layout-e2e";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await page.waitForURL((u) => !u.pathname.includes("/login"));
}
test("裝置頁：設備圖、硬碟配置、機櫃縮圖", async ({ page, request }) => {
  test.setTimeout(120_000);
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  const clean = async () => {
    for (const d of (await get("/devices?q=layout-e2e&page_size=50")).items) await request.delete(`/api/v1/devices/${d.id}`, { headers });
    for (const x of (await get("/racks?page_size=500")).items) if (x.name === RACK) await request.delete(`/api/v1/racks/${x.id}`, { headers });
  };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const model = async (q: string) => (await post("/device-models/from-library", { slug: (await get(`/device-models/library?q=${encodeURIComponent(q)}`)).items.find((x: { model: string }) => q.endsWith(x.model)).slug })).id;
  const shot = async (n: string, full = true) => { if (DIR) { await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/layout-${n}.png`, fullPage: full }); } };
  await clean();
  try {
    const rack = await post("/racks", { name: RACK, location_id: await ownRoom(get, post, "device-drive-layout"), u_height: 16, width_mm: 800 });
    const host = await post("/devices", { name: "layout-e2e-srv", type: "server", vendor: "Dell", model: "PowerEdge R750", device_model_id: await model("Dell PowerEdge R750"), rack_id: rack.id, u_position: 4, u_size: 2, rack_face: "front" });
    const fw = await post("/devices", { name: "layout-e2e-fw", type: "firewall", vendor: "Fortinet", model: "FortiGate 100E", device_model_id: await model("Fortinet FortiGate 100E"), rack_id: rack.id, u_position: 8, u_size: 1, rack_face: "front" });
    await login(page);
    await page.evaluate(() => localStorage.setItem("jt.plateStyle", "real"));
    const panel = page.getByTestId("device-cards");
    // 沒有擴充槽的設備：正反面都有圖，沒有插槽清單
    await page.goto(`/devices/${fw.id}`);
    await expect(panel).toContainText("設備圖");
    await expect(panel.getByTestId("cards-plate-front").locator("svg.faceplate")).toBeVisible();
    await expect(panel.getByTestId("cards-plate-rear").locator("svg.faceplate")).toBeVisible();
    await expect(panel.locator(".n-data-table")).toHaveCount(0);
    await shot("firewall");
    // 機櫃縮圖：整張放得下，不用捲
    for (const w of [1440, 1100, 390]) {
      await page.setViewportSize({ width: w, height: 900 });
      const box = page.locator(".dev-head-rack .rack-scroll");
      await expect.poll(() => box.evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);
      expect(await box.evaluate((e) => e.querySelector(".rack-frame")!.getBoundingClientRect().right <= e.getBoundingClientRect().right + 1)).toBe(true);
      expect(await box.evaluate((e) => e.querySelector(".rack-frame")!.getBoundingClientRect().width)).toBeGreaterThan(140);
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    // 硬碟配置：選了就存，圖跟著換，重新整理還在
    await page.goto(`/devices/${host.id}`);
    const front = panel.getByTestId("cards-plate-front"), paths = () => front.locator("svg.faceplate").innerHTML(), pick = panel.getByTestId("cards-layout-front");
    await expect(pick).toContainText("照型號預設（24 × 2.5 吋）");
    const before = await paths();
    await shot("r750-default");
    await pick.click();
    await page.locator(".n-base-select-option", { hasText: "12 × 3.5 吋" }).click();
    await expect.poll(async () => (await get(`/devices/${host.id}`)).front_layout).toBe("12x3.5");
    expect(await paths()).not.toBe(before);
    await page.reload();
    await expect(pick).toContainText("12 × 3.5 吋");
    await shot("r750-12lff");
    await page.goto(`/devices?edit=${host.id}`);
    await expect(page.getByTestId("device-front-layout")).toContainText("12 × 3.5 吋");
    expect((await get(`/racks/${rack.id}/diagram`)).devices.find((d: { name: string }) => d.name === "layout-e2e-srv").front_layout).toBe("12x3.5");
  } finally { await clean(); }
});
