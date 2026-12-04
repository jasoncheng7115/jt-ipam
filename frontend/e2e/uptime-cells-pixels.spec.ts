/**
 * 可用性長條的格子在各種縮放下不會「合併」（客戶 2026-12-03：1920×1080、100% 以下縮放時格子奇怪地合併）。
 * 原因是 flex 等分＋1px 間隔，間隔被四捨五入成 0 個實體像素。改成每格對齊實體像素後，
 * 這裡在不同的 deviceScaleFactor（＝瀏覽器縮放後的像素比）與視窗寬度下，量每一格的位置：
 * 相鄰兩格之間至少 1 個實體像素、每格至少 1 個實體像素寬。資料是這支測試建的，結束時刪掉、追蹤清單還原。
 */
import { test, expect, type Browser, type APIRequestContext } from "@playwright/test";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

async function api(request: APIRequestContext) {
  const r = await request.post("/api/v1/auth/login", { data: { username: ADMIN_USER, password: ADMIN_PASS, realm: "local" } });
  return { Authorization: `Bearer ${(await r.json()).access_token}` };
}

async function measure(browser: Browser, baseURL: string, width: number, dpr: number, shot: string) {
  const ctx = await browser.newContext({ baseURL, viewport: { width, height: 1080 }, deviceScaleFactor: dpr });
  const page = await ctx.newPage();
  try {
    await page.goto("/login");
    await page.getByPlaceholder(/帳號|Username/).fill(ADMIN_USER);
    await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
    await page.goto("/");
    const card = page.locator(".dash-uptime");
    await card.scrollIntoViewIfNeeded();
    const rows = card.getByTestId("uptime-cells");
    await expect(rows.first()).toBeVisible({ timeout: 15_000 });
    await expect(rows.first()).toHaveClass(/placed/);
    await card.screenshot({ path: `test-results/${shot}` });
    // 實際畫出來的像素：截第一排（上方多截 3px 當背景色樣本），沿中線數「不是背景色」的色段，必須正好 90 段
    const bb = (await rows.first().boundingBox())!;
    const png = await page.screenshot({ clip: { x: bb.x, y: bb.y - 3, width: bb.width, height: bb.height + 3 } });
    const painted = await page.evaluate(async (b64) => {
      const img = new Image();
      img.src = `data:image/png;base64,${b64}`;
      await img.decode();
      const cv = document.createElement("canvas");
      cv.width = img.width; cv.height = img.height;
      const g = cv.getContext("2d")!;
      g.drawImage(img, 0, 0);
      const bg = g.getImageData(0, 0, 1, 1).data;
      const y = Math.floor(img.height * 0.6);
      const line = g.getImageData(0, y, img.width, 1).data;
      let runs = 0; let inRun = false;
      for (let x = 0; x < img.width; x++) {
        const d = Math.abs(line[x * 4] - bg[0]) + Math.abs(line[x * 4 + 1] - bg[1]) + Math.abs(line[x * 4 + 2] - bg[2]);
        const cell = d > 6;
        if (cell && !inRun) runs++;
        inRun = cell;
      }
      return runs;
    }, png.toString("base64"));
    expect(painted, `${shot}: 畫出來的格子數`).toBe(90);
    return await rows.evaluateAll((els, ratio) => els.map((el) => {
      const r = [...el.querySelectorAll<HTMLElement>(".cell")].map((c) => c.getBoundingClientRect());
      const gaps = r.slice(1).map((c, i) => (c.left - r[i].right) * ratio);
      // 100% 也會出事：間隔是 1px，但每格落在小數像素上，四捨五入後有的間隔變 0、有的變 2。
      // 每格相對第一格的位移必須是整數實體像素（全部落在同一個像素格線上）
      const offGrid = Math.max(...r.map((c) => {
        const d = (c.left - r[0].left) * ratio;
        return Math.abs(d - Math.round(d));
      }));
      return { n: r.length, minGap: Math.min(...gaps), minWidth: Math.min(...r.map((c) => c.width * ratio)), offGrid };
    }), dpr);
  } finally {
    await ctx.close();
  }
}

test("儀表板可用性追蹤：各種縮放與寬度下格子之間都有間隔", async ({ browser, request, baseURL }) => {
  test.setTimeout(180_000);
  const H = await api(request);
  const tag = Date.now().toString(36);
  const sec = await (await request.post("/api/v1/sections", { headers: H, data: { name: `upx-${tag}` } })).json();
  const sub = await (await request.post("/api/v1/subnets", { headers: H,
    data: { section_id: sec.id, cidr: "198.51.100.0/24", allow_overlap: true } })).json();
  const ids: string[] = [];
  for (const o of [21, 22, 23]) {
    ids.push((await (await request.post("/api/v1/addresses", { headers: H,
      data: { subnet_id: sub.id, ip: `198.51.100.${o}`, hostname: `host-${o}-${tag}` } })).json()).id);
  }
  const prefs = await (await request.get("/api/v1/me/preferences", { headers: H })).json();
  await request.patch("/api/v1/me/preferences", { headers: H, data: { pinned: { ...(prefs.pinned ?? {}), uptime_ips: ids } } });
  try {
    for (const [width, dpr] of [[1920, 1], [1920, 0.9], [1920, 0.8], [1920, 0.75], [1920, 0.67], [1920, 0.5],
                                [1920, 1.1], [1920, 1.25], [1920, 1.5], [1920, 1.75], [1366, 1], [1600, 0.75]]) {
      const rows = await measure(browser, baseURL!, width, dpr, `uptime-cells-${width}-${dpr}.png`);
      expect(rows.length).toBe(3);
      for (const r of rows) {
        expect(r.n).toBe(90);
        expect(r.minGap, `${width}px @${dpr}`).toBeGreaterThanOrEqual(0.99);
        expect(r.minWidth, `${width}px @${dpr}`).toBeGreaterThanOrEqual(0.99);
        expect(r.offGrid, `${width}px @${dpr}`).toBeLessThan(0.02);
      }
    }
  } finally {
    await request.patch("/api/v1/me/preferences", { headers: H, data: { pinned: prefs.pinned ?? {} } });
    await request.delete(`/api/v1/subnets/${sub.id}`, { headers: H });
    await request.delete(`/api/v1/sections/${sec.id}`, { headers: H });
  }
});
