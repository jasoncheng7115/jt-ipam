/** 可拆的前蓋板：照型號預設、裝置上可以改、機櫃圖可以全部或單台打開。自己建資料、跑完刪掉。 */
import { test, expect, type Page } from "@playwright/test";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "", DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(300_000);
test.use({ actionTimeout: 45_000, viewport: { width: 1440, height: 1400 }, deviceScaleFactor: 2 });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}
// [名稱, 廠牌, 型號, U 位, 類型, 裝置上的設定]
const DEV: [string, string, string, number, string, boolean?][] = [
  ["bz-pure", "Everpure", "FlashArray//X70 R5", 1, "storage"], ["bz-dell", "Dell", "PowerEdge R760", 4, "server"],
  ["bz-r660", "Dell", "PowerEdge R660", 6, "server", true], ["bz-dgx", "Nvidia", "DGX H100", 7, "server"],
  ["bz-netapp", "NetApp", "AFF A800", 15, "storage"], ["bz-draytek", "DrayTek", "Vigor2962", 19, "router"], ["bz-c9300", "Cisco", "Catalyst 9300-48P", 20, "switch"], ["bz-st", "ShareTech", "NU-860T", 21, "firewall"],
];

test("前蓋板：預設、裝置設定、整櫃與單台切換", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  const clean = async () => {
    for (const x of (await get("/racks?page_size=500")).items) if (x.name === "bz-demo") {
      for (const d of (await get(`/racks/${x.id}/diagram`)).devices) await request.delete(`/api/v1/devices/${d.device_id}`, { headers });
      await request.delete(`/api/v1/racks/${x.id}`, { headers });
    }
  };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  await clean();
  try {
    const rack = await post("/racks", { name: "bz-demo", location_id: await ownRoom(get, post, "rack-bezels"), u_height: 22, width_mm: 600 });
    for (const [name, vendor, model, u, type, bezel] of DEV) {
      const hit = (await get(`/device-models/library?q=${encodeURIComponent(`${vendor} ${model}`)}&page_size=50`)).items.find((x: { model: string }) => x.model === model);
      expect(hit, `${vendor} ${model}`).toBeTruthy();
      const dm = await post("/device-models/from-library", { slug: hit.slug });
      await post("/devices", { name, type, vendor, model, rack_id: rack.id, u_position: u, u_size: Math.max(1, Math.ceil(hit.u_height)), device_model_id: dm.id, ...(bezel === undefined ? {} : { front_bezel: bezel }) });
    }
    await login(page);
    await page.evaluate(() => localStorage.removeItem("jt.rackBezels"));
    await page.goto(`/racks?rack=${rack.id}`);
    const card = page.locator(".rack-diagram-card").first(), row = (n: string) => card.locator(".u-part", { hasText: n }).first();
    const art = (n: string) => row(n).getByTestId("faceplate").innerHTML();
    await expect(card.getByTestId("faceplate")).toHaveCount(DEV.length, { timeout: 60_000 });
    const shut = Object.fromEntries(await Promise.all(DEV.map(async ([n]) => [n, await art(n)])));
    await page.waitForTimeout(600);
    await card.locator(".rack-scroll").screenshot({ path: `${DIR}/bezel-closed.png` });
    await card.getByTestId("rack-bezels").click();
    await expect.poll(() => art("bz-pure")).not.toBe(shut["bz-pure"]);
    await page.waitForTimeout(400);
    await card.locator(".rack-scroll").screenshot({ path: `${DIR}/bezel-open.png` });
    const open = Object.fromEntries(await Promise.all(DEV.map(async ([n]) => [n, await art(n)])));
    expect(DEV.map(([n]) => n).filter((n) => open[n] !== shut[n]).sort()).toEqual(["bz-dgx", "bz-netapp", "bz-pure", "bz-r660"]);     // R760 的蓋板是選購，沒設定就沒有
    await page.reload();                                                                                                                // 選擇會記住
    await expect(card.getByTestId("faceplate")).toHaveCount(DEV.length, { timeout: 60_000 });
    expect(await art("bz-pure")).toBe(open["bz-pure"]);
    await row("bz-pure").hover();
    await row("bz-pure").getByTestId("device-bezel").click();                                                                            // 只蓋這一台
    await expect.poll(() => art("bz-pure")).toBe(shut["bz-pure"]);
    expect(await art("bz-netapp")).toBe(open["bz-netapp"]);
    await card.getByRole("button", { name: /背面/ }).first().click();
    await page.waitForTimeout(700);
    await card.locator(".rack-scroll").screenshot({ path: `${DIR}/bezel-rear.png` });
    // 裝置頁：有裝蓋板的才有「拆下／裝上」，只換畫面、不改設定
    const ids = Object.fromEntries((await get(`/racks/${rack.id}/diagram`)).devices.map((d: { name: string; device_id: string }) => [d.name, d.device_id]));
    await page.evaluate(() => localStorage.removeItem("jt.rackBezels"));
    await page.goto(`/devices/${ids["bz-dgx"]}`);
    const front = page.getByTestId("cards-plate-front"), btn = page.getByTestId("cards-bezel"), face = () => front.getByTestId("faceplate").innerHTML();
    await expect(btn).toHaveText(/拆下蓋板/, { timeout: 60_000 });
    const on = await face();
    await page.getByTestId("device-cards").screenshot({ path: `${DIR}/bezel-device-on.png` });
    await btn.click();
    await expect(btn).toHaveText(/裝上蓋板/);
    expect(await face()).not.toBe(on);
    await page.getByTestId("device-cards").screenshot({ path: `${DIR}/bezel-device-off.png` });
    await btn.click();
    await expect.poll(face).toBe(on);
    expect((await get(`/devices/${ids["bz-dgx"]}`)).front_bezel ?? null).toBeNull();
    await page.goto(`/devices/${ids["bz-dell"]}`);
    await expect(front.getByTestId("faceplate")).toBeVisible({ timeout: 60_000 });
    await expect(btn).toHaveCount(0);
  } finally {
    await clean();
  }
});
