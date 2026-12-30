/**
 * 選機房看整排機櫃：型號要一次讀完，不可一種型號一個請求（2026-12-30 正式站台被 nginx 的頻率限制擋掉，圖少了一大半）；
 * 第一次就被限制（429）也要自己再試，每一台都要有圖。自己建資料、跑完刪掉。
 */
import { test, expect } from "@playwright/test";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(240_000);
test.use({ actionTimeout: 45_000, viewport: { width: 1700, height: 1200 } });

test("整排機櫃的設備圖都在，型號一次讀完", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const hits = (await get(`/device-models/library?q=${encodeURIComponent("Dell PowerEdge R")}&page_size=60`)).items as { slug: string; u_height: number | string }[];
  const pick = hits.filter((x) => [1, 2].includes(Number(x.u_height))).slice(0, 16);
  expect(pick.length).toBe(16);
  const name = `room-models-${Date.now()}`, loc = await post("/locations", { name }), devs: string[] = [], racks: string[] = [];
  try {
    for (const half of [pick.slice(0, 8), pick.slice(8)]) {
      const rack = await post("/racks", { name: `${name}-${racks.length + 1}`, location_id: loc.id, u_height: 18, width_mm: 600 });
      racks.push(rack.id);
      for (const [i, x] of half.entries()) {
        const dm = await post("/device-models/from-library", { slug: x.slug });
        devs.push((await post("/devices", { name: `${name}-d${devs.length + 1}`, type: "server", rack_id: rack.id, u_position: 1 + i * 2, u_size: Number(x.u_height), rack_face: "front", device_model_id: dm.id })).id);
      }
    }
    await page.goto("/login");
    await page.getByPlaceholder(/帳號|Username/).fill(USER);
    await page.getByPlaceholder(/密碼|Password/).fill(PASS);
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
    let single = 0, batch = 0;
    page.on("request", (q) => { if (/\/device-models\/[0-9a-f]{8}-[0-9a-f-]+(\?|$)/.test(q.url())) single++; });
    await page.route(/\/device-models\/by-ids/, (rt) => (batch++ ? rt.continue() : rt.fulfill({ status: 429, body: "" })));
    await page.goto("/racks");
    await page.locator(".n-select").first().click();
    await page.keyboard.type(name);
    await page.locator(".n-base-select-option", { hasText: name }).click();
    await expect(page.getByTestId("faceplate")).toHaveCount(16, { timeout: 60_000 });
    expect(single).toBe(0);
    expect(batch).toBe(2);                                              // 被限制的那一次，加上再試的一次
  } finally {
    for (const d of devs) await request.delete(`/api/v1/devices/${d}`, { headers });
    for (const k of racks) await request.delete(`/api/v1/racks/${k}`, { headers });
    await request.delete(`/api/v1/locations/${loc.id}`, { headers });
  }
});
