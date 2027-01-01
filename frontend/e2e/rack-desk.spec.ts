/**
 * 辦公桌（kind＝desk）：表單只問桌腳、高度與顏色；改高度後桌腳與桌面跟著動，桌上與桌下的裝置大小不變。
 * 樣本：seed_e2e 的 DESK-140（升降桌，桌面 73 公分），桌面上 nas-desk、桌下 ups-desk。
 */
import { test, expect, type Page } from "@playwright/test";

const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill("admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: /登入/ }).click();
  await page.waitForURL((u: URL) => !u.pathname.includes("/login"));
}
async function api(page: Page) {
  const r = await page.request.post("/api/v1/auth/login", { data: { username: "admin", password: ADMIN_PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const racks = (await (await page.request.get("/api/v1/racks?page_size=500", { headers })).json()).items as { id: string; name: string; leg_type: string; casters: boolean; width_mm: number; finish: string; row_height_mm: number }[];
  return { headers, desk: racks.find((x) => x.name === "DESK-140")! };
}
const box = async (page: Page, sel: string) => (await page.locator(".rack-frame.is-desk").locator(sel).first().boundingBox())!;
const part = (name: string) => `.u-part:has-text("${name}")`;

test("畫面：桌面、三節升降柱、列名是桌面與桌下；背面換成走線槽", async ({ page }) => {
  await login(page);
  const { desk } = await api(page);
  await page.goto(`/racks?rack=${desk.id}`);
  const frame = page.locator(".rack-frame.is-desk");
  await expect(frame.locator(".desk-tube")).toHaveCount(6, { timeout: 30_000 });
  await expect(page.locator(".u-num-out")).toHaveText(["桌面", "桌下"]);
  const top = await box(page, ".desk-top"), nas = await box(page, part("nas-desk")), ups = await box(page, part("ups-desk")), floor = await box(page, ".desk-floor");
  expect(Math.abs(nas.y + nas.height - top.y), "站在桌面上").toBeLessThan(3);
  expect(Math.abs(ups.y + ups.height - floor.y), "放在地板上").toBeLessThan(3);
  await expect(frame.locator(".desk-control")).toHaveCount(1);
  await page.locator(".rd-toolbar").getByRole("button", { name: "背面" }).click();
  await expect(frame.locator(".desk-tray")).toHaveCount(1);
  await expect(frame.locator(".desk-control")).toHaveCount(0);
});

test("編輯只改高度：桌子升高，裝置大小不變", async ({ page }) => {
  await login(page);
  const { headers, desk } = await api(page);
  const set = (mm: number) => page.request.patch(`/api/v1/racks/${desk.id}`, { headers, data: { row_height_mm: mm } });
  try {
    await page.goto(`/racks?rack=${desk.id}`);
    await page.locator(".rack-frame.is-desk .u-part").first().waitFor({ timeout: 30_000 });
    const before = { ups: await box(page, part("ups-desk")), floor: await box(page, ".desk-floor"), top: await box(page, ".desk-top") };
    await page.locator("tr", { hasText: "DESK-140" }).first().locator("td").last().locator("button").nth(1).click();      // 釘選、編輯、刪除
    const modal = page.locator(".n-modal");
    await expect(modal.getByTestId("desk-height")).toBeVisible();
    await expect(modal.locator(".n-form-item-label", { hasText: /層數|層編號方向|每層高度|層板厚度|最下層板離地/ })).toHaveCount(0);
    // 打開表單看到的要是存著的值：曾經被「換種類就回到預設」的規則改成固定腳、預設寬度，存檔就把設定洗掉
    await expect(modal.getByTestId("desk-leg-type").locator(".n-radio-button--checked")).toHaveText("升降桌");
    await expect(modal.locator(".n-form-item", { has: page.locator(".n-form-item-label", { hasText: /^寬度/ }) }).locator("input")).toHaveValue("1400");
    await expect(modal.getByTestId("desk-casters").locator(".n-radio-button--checked")).toHaveText("有輪子");
    await expect(page.locator(".is-desk .desk-wheel")).toHaveCount(4); await modal.getByTestId("desk-casters").locator(".n-radio-button", { hasText: "沒有輪子" }).click();
    const h = modal.getByTestId("desk-height").locator("input");
    await h.fill("1100");
    await h.blur();
    await modal.getByRole("button", { name: "儲存" }).click();
    await expect(modal).toHaveCount(0, { timeout: 20_000 });
    await expect.poll(async () => { const [t, f] = [await box(page, ".desk-top"), await box(page, ".desk-floor")]; return (f.y - t.y) / (before.floor.y - before.top.y); }, { timeout: 20_000 }).toBeCloseTo(1100 / 730, 1);
    const ups = await box(page, part("ups-desk")), floor = await box(page, ".desk-floor");
    expect(Math.abs(ups.height - before.ups.height), "桌下的主機沒有跟著變高").toBeLessThan(6);
    expect(Math.abs(ups.y + ups.height - floor.y)).toBeLessThan(3);
    const saved = (await api(page)).desk;
    expect([saved.leg_type, saved.casters, saved.width_mm, saved.finish, saved.row_height_mm]).toEqual(["adjustable", false, 1400, "light_white", 1100]);
    await expect(page.locator(".is-desk .desk-wheel")).toHaveCount(0);
  } finally { await page.request.patch(`/api/v1/racks/${desk.id}`, { headers, data: { row_height_mm: 730, casters: true } }); }
});

test("新增：選辦公桌後只剩桌腳、高度、尺寸與顏色；裝置的位置用選的", async ({ page }) => {
  await login(page);
  const { desk } = await api(page);
  await page.goto("/racks");
  await page.getByRole("button", { name: "新增機櫃" }).first().click();
  const modal = page.locator(".n-modal");
  await modal.locator(".n-form-item", { has: page.locator(".n-form-item-label", { hasText: /^種類/ }) }).locator(".n-base-selection").click();
  await page.locator(".n-base-select-option", { hasText: "辦公桌" }).click();
  await expect(modal.getByTestId("desk-height").locator("input")).toHaveValue("730");
  await expect(modal.getByTestId("desk-leg-type").locator(".n-radio-button--checked")).toHaveText("固定");
  await expect(modal.locator(".n-form-item-label", { hasText: /層數|U 高度|編號方向/ })).toHaveCount(0);
  await modal.getByRole("button", { name: "取消" }).click();

  await page.goto(`/racks?rack=${desk.id}`);
  await page.locator(".rack-frame.is-desk .u-part", { hasText: "nas-desk" }).first().click();
  await page.waitForURL(/devices\//);
  await expect(page.getByText("DESK-140 (辦公桌)")).toBeVisible({ timeout: 20_000 });
  await page.getByRole("button", { name: "編輯" }).first().click();
  await expect(page.getByTestId("device-desk-position")).toContainText("桌面", { timeout: 20_000 });
});
