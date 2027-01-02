/**
 * 接線圖依 VLAN 上色：有埠回報 VLAN 才有選單，圖例列出對照，重新整理後記得。
 * 埠的 VLAN 只由整合回報（API 不能填），這裡把接線圖的回應補上 VLAN 再交給畫面。
 */
import { test, expect, type Page } from "@playwright/test";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "", DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(120_000);
test.use({ actionTimeout: 20_000, viewport: { width: 1500, height: 1000 } });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}

test("接線圖：網路線依 VLAN 上色", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` }, sfx = Date.now().toString(36);
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  const room = await ownRoom(get, post, "rack-wiring-vlan"), made: string[] = [];
  const rack = (await post("/racks", { name: `wv-${sfx}`, location_id: room, u_height: 12 })).id as string;
  try {
    for (const [i, n] of ["a", "b"].entries()) made.push((await post("/devices", { name: `wv-${n}-${sfx}`, type: "switch", rack_id: rack, u_position: 9 - i * 4, u_size: 1 })).id);
    const port = async (device_id: string, name: string) => (await post("/device-ports", { device_id, name, type: "network" })).id as string;
    const tags = [{ mode: "access", id: 20 }, { mode: "access", id: 10 }, { mode: "trunk", id: 1 }, null], vlan = new Map<string, unknown>();
    for (const [i, v] of tags.entries()) vlan.set((await post("/cables/connect", { a_port_id: await port(made[0], `Gi1/0/${i + 1}`), b_port_id: await port(made[1], `Gi1/0/${i + 1}`), type: "cat6", label: `V-${i}` })).id, v);

    await login(page);
    await page.goto(`/racks/wiring?rack=${rack}`);
    await expect(page.locator("[data-cable-row]")).toHaveCount(4, { timeout: 30_000 });
    await expect(page.getByTestId("wiring-tint")).toHaveCount(0);                       // 沒有埠回報 VLAN

    await page.route("**/api/v1/wiring?*", async (route) => {
      const res = await route.fetch(), d = await res.json();
      for (const c of d.cables) if (c.a) c.a.vlan = vlan.get(c.id) ?? null;
      await route.fulfill({ response: res, json: d });
    });
    await page.reload();
    const keys = page.getByTestId("wiring-keys").locator('[data-key="color"]'), dot = (id: string) => page.locator(`[data-cable-row="${id}"] .wr-dot`).evaluate((e) => getComputedStyle(e).backgroundColor);
    await expect(page.getByTestId("wiring-tint")).toBeVisible();
    await expect(keys).toHaveCount(0);                                                  // 都是 cat6：一個顏色，不用圖例
    await page.getByTestId("wiring-tint").click();
    await page.locator(".n-base-select-option", { hasText: "依 VLAN" }).click();
    await expect(keys).toHaveText([/^trunk$/, /^VLAN 10$/, /^VLAN 20$/, /^沒有 VLAN 資料$/]);
    const ids = [...vlan.keys()], seen = new Set<string>();
    for (const id of ids) seen.add(await dot(id));
    expect(seen.size).toBe(4);
    await page.screenshot({ path: `${DIR}/rack-wiring-vlan.png` });
    await page.reload();
    await expect(keys).toHaveCount(4);
    await page.screenshot({ path: `${DIR}/rack-wiring-vlan-2.png` });
  } finally {
    for (const d of made) await request.delete(`/api/v1/devices/${d}`, { headers });
    await request.delete(`/api/v1/racks/${rack}`, { headers });
  }
});
