/** 型號頁：點圖放大、兩個更新來源與圖的宣告；瀏覽型號庫的縮圖檢視（使用者 2026-12-28）。 */
import { test, expect } from "@playwright/test";

const USER = process.env.E2E_ADMIN_USER || "admin";
const PASS = process.env.E2E_ADMIN_PASS || "";
const SHOTS = process.env.E2E_SHOT_DIR || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(150_000);
test.use({ actionTimeout: 30_000 });

for (const width of [1440, 390]) {
  test(`縮圖檢視與放大（${width}）`, async ({ page }) => {
    const shot = async (n: string) => { if (SHOTS) { await page.waitForTimeout(500); await page.screenshot({ path: `${SHOTS}/thumbs-${width}-${n}.png` }); } };
    await page.setViewportSize({ width, height: 950 });
    await page.goto("/login");
    await page.getByPlaceholder(/帳號|Username/).fill(USER);
    await page.getByPlaceholder(/密碼|Password/).fill(PASS);
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page).not.toHaveURL(/\/login/);
    await page.goto("/devices");
    await page.getByTestId("devices-tab-models").click();
    await expect(page.getByTestId("dm-own-drawings")).toHaveText("所有擬真圖與線稿均為 jt-ipam 專案自有繪製。");
    await expect(page.getByTestId("dm-sources").getByRole("link")).toHaveText(["NetBox community", "jt-ipam"]);
    expect((await page.getByTestId("device-library").boundingBox())!.height).toBeLessThan(width > 600 ? 90 : 210);      // 桌面上收成兩行
    await shot("page");
    if (width > 600) {
      await page.getByTestId("dm-pic").first().click();
      const big = page.getByTestId("plate-zoom");
      await expect(big.locator("svg.faceplate, img.model-photo").first()).toBeVisible();
      await expect.poll(async () => { const q = (await big.locator("svg.faceplate, img.model-photo").first().boundingBox())!; return Math.max(q.width, q.height); }).toBeGreaterThan(600);      // 視窗有打開的動畫；第一款可能是直立的 PDU，放大後是高不是寬
      await shot("zoom");
      await page.getByTestId("plate-zoom-close").click();
      await expect(big).toBeHidden();
    }
    if (width > 600) {
      const used = page.getByTestId("dm-devices").first();                       // 裝置數點進去：同一個數量、標籤寫型號
      const n = Number(await used.textContent());
      await used.click();
      await expect(page).toHaveURL(/\/devices\?model=/);
      await expect(page.getByTestId("device-model-filter")).toContainText(/型號：\S+ \S+/);
      await expect(page.locator(".n-data-table-tbody .n-data-table-tr:visible")).toHaveCount(n);
      await shot("devices");
      await page.getByTestId("device-model-filter").locator(".n-tag__close").click();
      await expect(page).not.toHaveURL(/model=/);
      await expect.poll(() => page.locator(".n-data-table-tbody .n-data-table-tr:visible").count()).toBeGreaterThan(n);
      await page.getByTestId("devices-tab-models").click();
    }
    await page.getByTestId("dm-add").click();
    const lib = page.getByTestId("library-browser");
    await lib.getByTestId("dlb-view").getByText("縮圖").click();
    await lib.getByTestId("dlb-q").locator("input").fill("catalyst 9300");
    const cards = lib.locator(".dlb-card");
    await expect(cards.first().locator("b")).toContainText("9300");
    await expect(cards.first().getByTestId("faceplate")).toBeVisible();
    await shot("grid");
    await cards.first().locator(".dlb-pic").click();
    await expect(page.getByTestId("plate-zoom").getByTestId("faceplate")).toHaveCount(2);
    await shot("grid-zoom");
    await page.getByTestId("plate-zoom-close").click();
    const free = cards.filter({ has: page.locator(".n-checkbox:not(.n-checkbox--disabled)") }).first();
    await free.locator(".n-checkbox").click();
    await expect(lib.getByTestId("dlb-add")).toContainText("加入 1 個");
    await lib.getByTestId("dlb-view").getByText("清單").click();                  // 選好的不會因為切換而不見
    await expect(lib.getByTestId("dlb-add")).toContainText("加入 1 個");
    await expect(lib.getByTestId("dlb-table")).toBeVisible();
    if (width > 600) {
      // 左邊找廠牌、點了，再把文字清掉：右邊回到全部廠牌
      const find = lib.locator(".dlb-makers input"), first = lib.locator(".n-data-table-tbody .n-data-table-tr").first();
      await lib.getByTestId("dlb-q").locator("input").fill("");
      await find.fill("caswell");
      await lib.locator(".dlb-makers button", { hasText: "CASwell" }).click();
      await expect(first).toContainText("CASwell");
      await find.fill("");
      await expect(first).not.toContainText("CASwell");
      // 直的設備：放大後正面與背面左右並排
      await lib.getByTestId("dlb-q").locator("input").fill("VigorAP 903");
      await expect(first).toContainText("VigorAP 903");
      await first.locator(".n-data-table-expand-trigger").click();
      await shot("tall-row");
      await lib.locator(".dlb-plates").click();
      const figs = page.getByTestId("plate-zoom").locator("figure");
      await expect(figs).toHaveCount(2);
      await expect.poll(async () => { const [a, b] = [await figs.nth(0).boundingBox(), await figs.nth(1).boundingBox()]; return Math.abs(a!.y - b!.y) < 4 && b!.x > a!.x + 100; }).toBe(true);
      await shot("tall");
      await page.getByTestId("plate-zoom-close").click();
      // 硬碟配置：放大視窗上方選，正面與蓋板一起換；線稿以外蓋板後面看得到同一種硬碟
      await lib.getByTestId("dlb-q").locator("input").fill("PowerEdge R740");
      await expect(first).toContainText("R740");
      await first.locator(".n-data-table-expand-trigger").click();
      await lib.locator(".dlb-plates").click();
      const zoom = page.getByTestId("plate-zoom"), html = () => zoom.locator("figure").first().innerHTML(), before = await html();
      await shot("bezel");
      await page.getByTestId("plate-zoom-layout").locator(".n-select").first().click();
      await page.locator(".n-base-select-option", { hasText: "16" }).first().click();
      await expect.poll(html).not.toBe(before);
      await shot("bezel-16");
      await page.getByTestId("plate-zoom-close").click();
      // 帶天線的路由器：背面沒畫天線、比較矮，但正反面同一個比例（寬度一樣）
      await lib.getByTestId("dlb-q").locator("input").fill("Vigor2926ac");
      await expect(first).toContainText("Vigor2926ac");
      await first.locator(".n-data-table-expand-trigger").click();
      const same = async (o: import("@playwright/test").Locator) => { await expect(o).toHaveCount(2); await expect.poll(async () => { const a = (await o.nth(0).boundingBox())!.width, b = (await o.nth(1).boundingBox())!.width; return a > 100 && Math.abs(a - b) < 2; }).toBe(true); };
      await same(lib.locator(".dlb-plates svg.faceplate"));
      await shot("aerial-row");
      await lib.locator(".dlb-plates").click();
      await same(page.getByTestId("plate-zoom").locator("svg.faceplate"));
      await shot("aerial");
    }
  });
}
