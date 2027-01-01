/** 在「機房 / 機櫃」頁選樣本機櫃所在的機房。第一個機房不一定有機櫃（別的測試會建機房），不可以固定選第一個。 */
import { test, type Page } from "@playwright/test";

export async function pickSampleRoom(page: Page, rackName = "KALLAX-24"): Promise<void> {
  const r = await page.request.post("/api/v1/auth/login", { data: { username: "admin", password: process.env.E2E_ADMIN_PASS || "", realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const rack = (await (await page.request.get("/api/v1/racks?page_size=500", { headers })).json()).items
    .find((x: { name: string }) => x.name === rackName);
  test.skip(!rack, `需要 seed_e2e 的 ${rackName}`);
  const room = await (await page.request.get(`/api/v1/locations/${rack.location_id}`, { headers })).json();
  await page.locator(".n-base-selection").first().click();
  await page.keyboard.type(room.name);                                       // 選單只畫看得到的幾列：機房多的時候要先搜尋
  await page.locator(".n-base-select-option").filter({ hasText: room.name }).first().click();
}
