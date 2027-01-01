import { test, expect, type Page } from "@playwright/test";

/** 機櫃頁的卡片：放大到 250%、按鈕大小、點標題列收合、從平面圖打開的機櫃、匯出時的遮罩、平面圖上的尺寸。 */
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(180_000);

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(process.env.E2E_ADMIN_USER || "admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}
async function call(page: Page, method: string, path: string, body?: unknown) {
  return page.evaluate(async ({ method, path, body }) => {
    const res = await fetch(path, { method, body: body ? JSON.stringify(body) : undefined, headers: {
      "Content-Type": "application/json", Authorization: `Bearer ${sessionStorage.getItem("access_token")}` } });
    return res.status === 204 ? null : await res.json().catch(() => null);
  }, { method, path, body });
}
const shot = (page: Page, name: string) => page.screenshot({ path: `test-results/${name}.png` });

test("機櫃卡片：放大、收合、關閉、匯出遮罩", async ({ page }) => {
  await login(page);
  const u = Date.now().toString(36), loc = await call(page, "POST", "/api/v1/locations", { name: `e2e-cards-${u}` });
  const rack = await call(page, "POST", "/api/v1/racks", { name: `RC-${u}`, location_id: loc.id, width_mm: 600, depth_mm: 1000, u_height: 12 });
  const shelf = await call(page, "POST", "/api/v1/racks", { name: `SH-${u}`, location_id: loc.id, kind: "wood_shelf", width_mm: 420, depth_mm: 300, u_height: 4, level_heights: [200, 200, 200, 100], board_mm: 18, floor_mm: 10 });
  expect(rack.id).toBeTruthy(); expect(shelf.id).toBeTruthy();
  await call(page, "PUT", `/api/v1/locations/${loc.id}/rack-positions`, { positions: [{ id: rack.id, pos_x: 0.3, pos_y: 0.5, pos_rot: 0, pos_w: null, pos_h: null }, { id: shelf.id, pos_x: 0.7, pos_y: 0.5, pos_rot: 0, pos_w: null, pos_h: null }], objects: [], room: { width_mm: 5000, depth_mm: 4000 }, plan_opacity: null, revision: null });
  try {
    await page.goto(`/racks?rack=${rack.id}`);
    const card = page.locator(".rack-diagram-card").first(), frame = card.locator(".rack-frame");
    await expect(frame).toBeVisible();
    // 放大到 250%：跟接線圖一樣，超出卡片的用捲軸看
    const small = (await frame.boundingBox())!;
    await card.locator(".n-slider").focus(); await card.locator(".n-slider-handle-wrapper, .n-slider-handle").first().focus();
    for (let i = 0; i < 31; i++) await page.keyboard.press("ArrowRight");
    await expect(card.locator(".zoom-ctl__val")).toHaveText("250%");
    expect((await frame.boundingBox())!.width / small.width).toBeCloseTo(2.5, 1);
    await shot(page, "rack-card-250");
    // 放大縮小以看到的中心為準：捲到中間，按「−」之後中心還是機櫃的同一個位置；圖在卡片裡面捲，按鈕不會跑掉
    const scroll = card.locator(".rack-scroll"), centre = () => scroll.evaluate((e) => { const b = e.getBoundingClientRect(), z = e.querySelector(".rack-zoom")!.getBoundingClientRect(); return [(b.left + e.clientWidth / 2 - z.left) / z.width, (b.top + e.clientHeight / 2 - z.top) / z.height]; });
    await scroll.evaluate((e) => { e.scrollLeft = (e.scrollWidth - e.clientWidth) * 0.6; e.scrollTop = (e.scrollHeight - e.clientHeight) * 0.5; });
    const was = await centre(), out = card.getByTestId("zoom-out"), at = (await out.boundingBox())!;
    await out.click(); await out.click(); await expect(card.locator(".zoom-ctl__val")).toHaveText("230%");
    const now = await centre(); expect(now[0]).toBeCloseTo(was[0], 1); expect(now[1]).toBeCloseTo(was[1], 1);
    expect(Math.abs((await out.boundingBox())!.y - at.y)).toBeLessThan(2);
    await card.getByTestId("zoom-in").click(); await card.getByTestId("zoom-in").click(); await expect(card.locator(".zoom-ctl__val")).toHaveText("250%");
    for (const b of await card.locator(".rd-toolbar .n-button").all()) expect((await b.boundingBox())!.height, "按鈕跟接線圖一樣大").toBe(34);

    // 點標題列收合；重新整理之後還記得；再點一次展開
    const head = card.locator("> .n-card-header");
    await head.click({ position: { x: 60, y: 20 } });
    await expect(frame).toBeHidden(); await expect(head).toHaveAttribute("aria-expanded", "false");
    await page.reload();
    await expect(head).toHaveAttribute("aria-expanded", "false"); await expect(frame).toBeHidden();
    await head.click({ position: { x: 60, y: 20 } });
    await expect(frame).toBeVisible();

    // 匯出：整個畫面蓋上遮罩，做完自動解除
    await card.getByRole("button", { name: "匯出" }).click();
    const done = page.waitForEvent("download");
    await page.locator(".n-dropdown-option", { hasText: "PNG" }).click();
    await expect(page.getByTestId("export-mask")).toHaveText("匯出中…");
    await shot(page, "export-mask");
    await done;
    await expect(page.getByTestId("export-mask")).toHaveCount(0);

    // 機房：平面圖上滑過機櫃看得到寬深高；點開只有一張卡片，標題列右邊是「關閉」
    await page.evaluate((id) => localStorage.setItem("jt_pinned_room", id), loc.id);
    await page.goto("/racks");
    const spot = page.locator(`.plan [data-rack="RC-${u}"]`).last();
    await spot.hover();
    await expect(page.getByTestId("fp-tip")).toContainText("600 × 1000 mm"); await expect(page.getByTestId("fp-tip")).toContainText("533 mm");
    await shot(page, "floor-tip");
    await spot.click();
    await expect(page.getByTestId("fp-rack-panel")).toContainText("600 × 1000 mm");
    await page.getByTestId("fp-open-rack").click();
    await expect(page.locator(".rack-diagram-card")).toHaveCount(1);
    await page.waitForTimeout(900); await shot(page, "rack-opened");
    await page.getByTestId("rack-close").click();
    await expect(page.getByTestId("rack-close")).toHaveCount(0);
  } finally {
    await page.evaluate(() => localStorage.removeItem("jt_pinned_room"));
    for (const id of [rack.id, shelf.id]) await call(page, "DELETE", `/api/v1/racks/${id}`);
    await call(page, "DELETE", `/api/v1/locations/${loc.id}`);
  }
});
