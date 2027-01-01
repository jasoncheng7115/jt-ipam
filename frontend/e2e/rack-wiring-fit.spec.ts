/**
 * 接線圖自動縮放：視窗高度剛好讓垂直捲軸可有可無時，圖不可以在兩個大小之間一直閃
 * （捲軸出現 → 圖縮小 → 捲軸消失 → 圖放大）。Playwright 預設把捲軸藏起來，這裡要看得到真的捲軸。
 * 樣本：seed_e2e 的 DESK-140（辦公桌），寬而不高，平常的視窗高度就會碰到。
 */
import { test, expect } from "@playwright/test";

const PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.use({ launchOptions: { ignoreDefaultArgs: ["--hide-scrollbars"] } });

test("捲軸可有可無的高度，圖的大小穩定", async ({ page }) => {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill("admin");
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: /登入/ }).first().click();
  await page.waitForURL((u: URL) => !u.pathname.includes("/login"));
  const r = await page.request.post("/api/v1/auth/login", { data: { username: "admin", password: PASS, realm: "local" } });
  const racks = (await (await page.request.get("/api/v1/racks?page_size=500", { headers: { Authorization: `Bearer ${(await r.json()).access_token}` } })).json()).items as { id: string; name: string }[];
  await page.setViewportSize({ width: 1400, height: 1200 });
  await page.goto(`/racks/wiring?rack=${racks.find((x) => x.name === "DESK-140")!.id}`);
  const canvas = page.getByTestId("wiring-canvas");
  await expect(canvas.locator("[data-device]").first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(500);
  const spare = await canvas.evaluate((el) => el.closest(".wc-wrap")!.clientHeight - el.getBoundingClientRect().height);
  let bar = 0;
  for (let d = -14; d <= 14; d++) {
    await page.setViewportSize({ width: 1400, height: Math.round(1200 - spare) + d });
    await page.waitForTimeout(80);
    const seen = await canvas.evaluate(async (el) => {
      const wrap = el.closest<HTMLElement>(".wc-wrap")!, w = new Set<number>();
      for (let i = 0; i < 10; i++) { await new Promise((ok) => requestAnimationFrame(ok)); w.add(Math.round(el.getBoundingClientRect().width)); }
      return { sizes: w.size, bar: wrap.offsetWidth - 2 - wrap.clientWidth };
    });
    expect(seen.sizes, `差 ${d} px`).toBe(1);
    bar = Math.max(bar, seen.bar);
  }
  expect(bar, "有真的出現過捲軸，不然等於沒測到").toBeGreaterThan(5);
});
