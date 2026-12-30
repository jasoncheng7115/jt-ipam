/**
 * 層架各層可以拖曳改變順序，裝置跟著原本那一層走（使用者 2026-12-29）：
 * 9 層加第 10 層、拖到最下面，存檔後原本的裝置都往上一層、頂上的還在頂上，層高也跟著。
 */
import { test, expect, type Page } from "@playwright/test";

const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");
const API = process.env.E2E_API_URL || process.env.E2E_BASE_URL || "";

async function openEdit(page: Page, name: string) {
  await page.goto("/racks");
  const row = page.locator("tr", { hasText: name }).first();
  await row.waitFor({ timeout: 20_000 });
  await row.locator("td").last().locator("button").nth(1).click();
  await page.locator(".level-rows").waitFor({ timeout: 10_000 });
}
const values = (page: Page) => page.locator(".level-row input").evaluateAll((els) => els.map((e) => Number((e as HTMLInputElement).value)));

test("加一層、拖到最下面，裝置留在原本那一層", async ({ page, request }) => {
  test.setTimeout(150_000);
  const token = (await (await request.post(`${API}/api/v1/auth/login`, { data: { username: "admin", password: ADMIN_PASS } })).json()).access_token as string;
  const headers = { Authorization: `Bearer ${token}` };
  const api = async (method: "post" | "get" | "delete", path: string, data?: unknown) => {
    const r = await request[method](`${API}/api/v1${path}`, { headers, data });
    expect(r.ok(), `${method} ${path} ${r.status()}`).toBe(true);
    return method === "delete" ? null : r.json();
  };
  const name = `DRAG-${Date.now().toString(36)}`, mm = [110, 120, 130, 140, 150, 160, 170, 180, 190];
  const rack = await api("post", "/racks", { name, kind: "wood_shelf", u_height: 9, level_heights: mm });
  const ids: Record<string, string> = {};
  try {
    for (const [n, pos] of [["low", 1], ["mid", 5], ["top", 10]] as const) {
      ids[n] = (await api("post", "/devices", { name: `${name}-${n}`, type: "server", rack_id: rack.id, u_position: pos, u_size: 1 })).id;
    }
    await page.goto("/login");
    await page.getByPlaceholder(/帳號|Username/).fill("admin");
    await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });

    await openEdit(page, name);
    await expect(page.getByTestId("level-from")).toHaveCount(0);
    // 真的一個字一個字打：中途會經過「1」，各層不可以因此被忘掉
    const height = page.locator(".n-modal .n-form-item", { hasText: /層數/ }).locator("input").first();
    await height.click();
    await page.keyboard.press("Control+A");
    await page.keyboard.type("10");
    await height.blur();
    await expect(page.locator(".level-row")).toHaveCount(10);
    await expect(page.locator(".level-row").first().getByTestId("level-from")).toHaveText("新的一層");
    expect((await values(page)).slice(1)).toEqual([...mm].reverse());

    // 拖到清單最下緣：清單要自己捲到底
    await page.locator(".level-rows").scrollIntoViewIfNeeded();
    await page.getByTestId("level-grip").first().hover();          // hover 會等視窗動畫停下來，量到的位置才準
    const grip = (await page.getByTestId("level-grip").first().boundingBox())!, box = (await page.locator(".level-rows").boundingBox())!;
    await page.mouse.move(grip.x + grip.width / 2, grip.y + grip.height / 2);
    await page.mouse.down();
    await page.mouse.move(grip.x + grip.width / 2, box.y + box.height - 6, { steps: 8 });
    await expect(page.locator(".level-row").last().getByTestId("level-from")).toHaveText("新的一層", { timeout: 10_000 });
    if (process.env.E2E_SHOT_DIR) await page.screenshot({ path: `${process.env.E2E_SHOT_DIR}/level-drag.png` });
    await page.mouse.up();
    await expect(page.locator(".level-row.is-dragging")).toHaveCount(0);
    expect((await values(page)).slice(0, 9)).toEqual([...mm].reverse());
    // 鍵盤：往上再往下回到原位
    await page.getByTestId("level-grip").last().focus();
    await page.keyboard.press("ArrowUp");
    await expect(page.locator(".level-row").nth(8).getByTestId("level-from")).toHaveText("新的一層");
    await page.keyboard.press("ArrowDown");
    await expect(page.locator(".level-row").last().getByTestId("level-from")).toHaveText("新的一層");

    await page.locator(".n-modal").getByRole("button", { name: /^儲存$|^確定$/ }).first().click();
    await page.locator(".level-rows").waitFor({ state: "detached", timeout: 15_000 });
    const at = async (n: string) => (await api("get", `/devices/${ids[n]}`)).u_position;
    expect([await at("low"), await at("mid"), await at("top")]).toEqual([2, 6, 11]);
    await openEdit(page, name);
    expect((await values(page)).slice(0, 9)).toEqual([...mm].reverse());
    await expect(page.getByTestId("level-from")).toHaveCount(0);
  } finally {
    for (const id of Object.values(ids)) await request.delete(`${API}/api/v1/devices/${id}`, { headers });
    await request.delete(`${API}/api/v1/racks/${rack.id}`, { headers });
  }
});
