import { test, expect, type Page } from "@playwright/test";

/**
 * 拓樸圖的儲存版面與預設（客戶 2026-12-16；使用者：每個人跟全站兩種都要）。
 *
 * 拓樸畫在 canvas 上，讀不到節點位置，所以用「來回」驗證：先用 API 建一個指定座標的版面並設成我的預設，
 * 重新打開拓樸頁（要自動套用），再在畫面上按「儲存目前版面」，攔下送出去的座標 —— 必須跟指定的一樣，
 * 套用與取座標兩段一起驗到。
 */
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const SHOTS = process.env.E2E_SHOTS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(180_000);

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(process.env.E2E_ADMIN_USER || "admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

async function api(page: Page, method: string, path: string, body?: unknown) {
  return (await page.evaluate(async ({ method, path, body }) => {
    const res = await fetch(path, { method, body: body ? JSON.stringify(body) : undefined, headers: {
      "Content-Type": "application/json", Authorization: `Bearer ${sessionStorage.getItem("access_token")}` } });
    return { status: res.status, json: res.status === 204 ? null : await res.json().catch(() => null) };
  }, { method, path, body }));
}

test("存版面、設我的預設：重新打開自動套用，存下來的座標就是套用的那組", async ({ page }) => {
  const u = Date.now().toString(36);
  await login(page);
  // 拓樸頁實際畫出來的節點（只看子網路）
  const topo = page.waitForResponse((r) => r.url().includes("/api/v1/topology?") && r.request().method() === "GET");
  await page.goto("/topology");
  const nodes: string[] = ((await (await topo).json()).nodes as { data: { id: string } }[]).map((n) => n.data.id);
  expect(nodes.length).toBeGreaterThan(1);
  const want: Record<string, [number, number]> = {};
  nodes.forEach((id, i) => { want[id] = [i * 333, 700 + (i % 3) * 120]; });

  const created = await api(page, "POST", "/api/v1/topology/layouts", { name: `e2e-api-${u}`, view: "l3", positions: want });
  expect(created.status).toBe(201);
  const ids = [created.json.id as string];
  try {
    expect((await api(page, "PUT", "/api/v1/topology/layouts/default",
                      { view: "l3", layout_id: created.json.id, scope: "me" })).status).toBe(200);

    await page.reload();
    const menu = page.getByTestId("topology-layout-menu");
    await expect(menu).toContainText(`e2e-api-${u}`, { timeout: 20_000 });

    await menu.click();
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/layout-menu.png` });
    await page.locator(".n-dropdown-option", { hasText: /儲存目前版面/ }).click();
    await page.getByTestId("topology-layout-name").locator("input").fill(`e2e-ui-${u}`);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/layout-save.png` });
    const post = page.waitForRequest((r) => r.url().endsWith("/api/v1/topology/layouts") && r.method() === "POST");
    await page.getByTestId("topology-layout-save").click();
    const sent = (await post).postDataJSON() as { positions: Record<string, [number, number]>; shared: boolean };
    expect(sent.shared).toBe(false);
    for (const id of nodes) {
      expect(sent.positions[id], id).toBeDefined();
      expect(Math.abs(sent.positions[id][0] - want[id][0]), id).toBeLessThan(1);
      expect(Math.abs(sent.positions[id][1] - want[id][1]), id).toBeLessThan(1);
    }
    await expect(menu).toContainText(`e2e-ui-${u}`, { timeout: 10_000 });
    const lst = (await api(page, "GET", "/api/v1/topology/layouts?view=l3")).json;
    const mine = lst.items.find((i: { name: string }) => i.name === `e2e-ui-${u}`);
    ids.push(mine.id);
    expect(lst.my_default).toBe(mine.id);            // 存的時候勾了「設為我的預設」

    // 切到另一種檢視：清單是分開的、沒有預設 → 自動排版
    await page.locator(".topo-toolbar .n-select").nth(1).click();
    await page.locator(".n-base-select-option", { hasText: /存取層/ }).first().click();
    await expect(menu).toContainText(/自動排版/, { timeout: 15_000 });
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/layout-other-view.png` });
  } finally {
    await api(page, "PUT", "/api/v1/topology/layouts/default", { view: "l3", layout_id: null, scope: "me" });
    for (const id of ids) await api(page, "DELETE", `/api/v1/topology/layouts/${id}`);
  }
});
