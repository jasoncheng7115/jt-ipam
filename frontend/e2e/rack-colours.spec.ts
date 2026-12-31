/**
 * 機櫃顏色（灰、白、黑）、隱藏名稱標籤、型號庫瀏覽視窗的版面、裝置表單的自動偵測。
 * 自己建資料、跑完刪掉。截圖存到 E2E_SHOT_DIR（沒設就放 test-results）。
 */
import { test, expect, type Page } from "@playwright/test";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin";
const PASS = process.env.E2E_ADMIN_PASS || "";
const DIR = process.env.E2E_SHOT_DIR || "test-results";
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

test("機櫃顏色、隱藏名稱、瀏覽視窗、自動偵測", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  const clean = async () => {
    for (const x of (await get("/racks?page_size=500")).items) if (/^col-/.test(x.name)) {
      for (const d of (await get(`/racks/${x.id}/diagram`)).devices) await request.delete(`/api/v1/devices/${d.device_id}`, { headers });
      await request.delete(`/api/v1/racks/${x.id}`, { headers });
    }
  };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  await clean();
  const loc = await ownRoom(get, post, "rack-colours");
  const racks: { id: string; name: string }[] = [];
  const hit = (await get(`/device-models/library?q=${encodeURIComponent("Synology RS1221+")}&page_size=5`)).items[0];
  const dm = await post("/device-models/from-library", { slug: hit.slug });
  let dev = "";
  for (const kind of ["rack", "industrial"]) for (const finish of ["gray", "white", "black"]) {
    const rack = await post("/racks", { name: `col-${kind}-${finish}`, kind, finish, location_id: loc, u_height: 9, width_mm: 800 });
    expect(rack.finish).toBe(finish);
    racks.push(rack);
    const a = await post("/devices", { name: `n-${kind}-${finish}`, type: "storage", vendor: "Synology", model: "RS1221+", rack_id: rack.id, u_position: 3, u_size: 2, device_model_id: dm.id });
    await post("/devices", { name: `p-${kind}-${finish}`, type: "server", rack_id: rack.id, u_position: 7, u_size: 1 });
    dev ||= a.id;
  }
  await login(page);
  for (const theme of ["light", "dark"]) {
    await request.patch("/api/v1/me/preferences", { headers, data: { theme } });
    await page.evaluate((v) => localStorage.setItem("theme", v), theme);
    for (const rack of racks) {
      await page.goto(`/racks?rack=${rack.id}`);
      const card = page.locator(".rack-diagram-card").first();
      await expect(card.getByTestId("faceplate")).toHaveCount(1, { timeout: 60_000 });
      const frame = card.locator(".rack-frame").first();
      await expect(frame).toHaveClass(rack.name.endsWith("gray") ? /rack-frame(?!.*fin-)/ : new RegExp(`fin-${rack.name.split("-")[2]}`));
      await page.waitForTimeout(500);
      await card.locator(".rack-scroll").screenshot({ path: `${DIR}/${rack.name}-${theme}.png` });
    }
  }
  // 隱藏名稱：只藏蓋在設備圖上的，沒有設備圖的裝置照樣看得到名字；重新整理後記得住
  const card = page.locator(".rack-diagram-card").first(), names = card.locator(".d-name");
  await expect(names).toHaveCount(2);
  await card.getByTestId("rack-names").click();
  await expect(names).toHaveText([/^p-/]);
  await page.reload();
  await expect(names).toHaveText([/^p-/], { timeout: 60_000 });
  await card.locator(".rack-scroll").screenshot({ path: `${DIR}/names-hidden.png` });
  await card.getByTestId("rack-names").click();
  await expect(names).toHaveCount(2);

  await request.patch("/api/v1/me/preferences", { headers, data: { theme: "light" } });
  await page.evaluate(() => localStorage.setItem("theme", "light"));
  // 自動偵測：沒有整合資料時依表單上的廠牌型號對型號庫
  await page.goto(`/devices/${dev}`);
  await page.getByRole("button", { name: "編輯" }).first().click();
  const modal = page.locator(".n-modal").filter({ has: page.getByTestId("device-model-detect") });
  const box = async (s: ReturnType<Page["locator"]>) => (await s.boundingBox())!;
  const pick = await box(modal.getByTestId("device-model-browse")), vendor = await box(modal.getByText("製造商", { exact: true }));
  expect(vendor.y - (pick.y + pick.height)).toBeGreaterThanOrEqual(10);                  // 不可貼著上面那一格
  await modal.getByTestId("device-model-detect").click();
  await expect(page.getByText(/已選用 Synology RS1221\+/)).toBeVisible({ timeout: 60_000 });
  await modal.screenshot({ path: `${DIR}/device-form.png` });
  await modal.getByTestId("device-model-browse").click();
  const lib = page.getByTestId("library-browser");
  await expect(lib.locator("tbody tr").first()).toBeVisible({ timeout: 60_000 });
  await page.waitForTimeout(600);                                                 // 等開啟動畫跑完再量
  const [mq, dq] = [await box(lib.locator(".dlb-makers .n-input").first()), await box(lib.getByTestId("dlb-q"))];
  expect([Math.abs(mq.y - dq.y) < 1, Math.abs(mq.height - dq.height) < 1]).toEqual([true, true]);   // 兩邊的輸入格一樣高、對齊
  await lib.getByTestId("dlb-q").locator("input").fill("RS2418+");
  await expect(lib.locator("tbody tr").first()).toContainText("RS2418+", { timeout: 60_000 });
  await lib.locator(".n-data-table-expand-trigger").first().click();
  await expect(lib.getByTestId("faceplate")).toHaveCount(2);
  const [f, b] = [await box(lib.locator(".dlb-side").first()), await box(lib.locator(".dlb-side").nth(1))];
  expect(Math.abs(f.x - b.x)).toBeLessThan(1);
  await lib.locator("th", { hasText: "型號" }).click();
  await page.waitForTimeout(500);
  await page.locator(".n-modal").filter({ has: lib }).screenshot({ path: `${DIR}/library.png` });
  await request.patch("/api/v1/me/preferences", { headers, data: { theme: "dark" } });
  await clean();
  await request.delete(`/api/v1/device-models/${dm.id}`, { headers });      // 別的測試也用同一個型號：不留下「已加入」
});
