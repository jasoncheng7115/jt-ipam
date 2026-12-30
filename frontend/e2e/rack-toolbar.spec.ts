/**
 * 機櫃圖工具列的群組與名稱對齊、滑過裝置的外框、裝置頁小機櫃圖的大小、插槽的提示框、儀表板的外框。
 * 自己建資料、跑完刪掉。截圖存到 E2E_SHOT_DIR（沒設就放 test-results）。
 */
import { test, expect, type Page } from "@playwright/test";

const PASS = process.env.E2E_ADMIN_PASS || "";
const DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(300_000);
test.use({ viewport: { width: 1600, height: 1100 }, deviceScaleFactor: 2 });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill("admin");
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}

test("群組開關、名稱對齊、滑過的外框、小機櫃圖、插槽提示", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: "admin", password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const sfx = Date.now().toString(36);
  const loc = await post("/locations", { name: `e2e-tb-${sfx}` });
  const rack = await post("/racks", { name: `TB-${sfx}`, location_id: loc.id, u_height: 36, width_mm: 600 });
  const ids: string[] = [];
  try {
    for (const [name, slug, u] of [["tb-srv1", "dell-poweredge-r660", 7], ["tb-srv2", "dell-poweredge-r760", 10]] as const) {
      const m = await post("/device-models/from-library", { slug });
      ids.push((await post("/devices", { name: `${name}-${sfx}`, type: "server", vendor: "Dell", model: m.model, rack_id: rack.id, location_id: loc.id, u_position: u, u_size: m.u_height, device_model_id: m.id })).id);
    }
    await post("/device-groups", { name: `tb-${sfx}`, kind: "cluster", members: ids.map((device_id) => ({ device_id })) });
    await login(page);

    // 群組括線：關掉就不見，重新整理仍記得
    await page.goto(`/racks?rack=${rack.id}`);
    const card = page.locator(".rack-diagram-card").first(), chip = page.getByTestId("rack-group-chip");
    await expect(chip).toHaveCount(1, { timeout: 20_000 });
    await page.getByTestId("rack-groups").first().click();
    await expect(chip).toHaveCount(0);
    await page.reload();
    await expect(card.locator(".u-occupied").first()).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId("rack-groups").first()).toHaveText("顯示群組");
    await expect(chip).toHaveCount(0);
    await page.getByTestId("rack-groups").first().click();
    await expect(chip).toHaveCount(1);

    // 名稱靠左、置中、靠右
    const label = card.locator(".d-name", { hasText: "tb-srv2" }), part = card.locator(".u-part.u-top", { hasText: "" }).filter({ has: page.locator(".d-photo") }).first();
    const at = async () => { const a = (await label.boundingBox())!, b = (await part.boundingBox())!; return (a.x + a.width / 2 - b.x) / b.width; };
    await page.getByTestId("rack-name-left").first().click();
    await expect.poll(at).toBeLessThan(0.45);
    await page.getByTestId("rack-name-right").first().click();
    await expect.poll(at).toBeGreaterThan(0.55);
    await page.getByTestId("rack-name-center").first().click();
    await expect.poll(async () => Math.abs((await at()) - 0.5)).toBeLessThan(0.03);

    // 滑過裝置：外框包住整台（2U），而且蓋在設備圖上面
    await label.locator("xpath=ancestor::div[contains(@class,'u-part')][1]").hover();
    const ring = card.getByTestId("device-outline");
    await expect(ring).toHaveCount(1);
    const box = (await ring.boundingBox())!, rowH = (await card.locator(".u-row").nth(3).boundingBox())!.height;
    expect(box.height).toBeGreaterThan(rowH * 1.8);
    expect(await ring.evaluate((e) => Number(getComputedStyle(e).zIndex) > Number(getComputedStyle(e.parentElement!.querySelector(".d-photo")!).zIndex))).toBe(true);
    await page.screenshot({ path: `${DIR}/rack-toolbar.png` });

    // 裝置頁的小機櫃圖：大小穩定下來，不會一直縮小又跳回來（編號欄的寬度依字型而不同，逐一試）
    for (const w of [22, 23.4, 24.7, 26.3, 28]) {
      await page.goto(`/devices/${ids[0]}`);
      await page.addStyleTag({ content: `.u-num-out { min-width: calc(${w}px / var(--rd-fit, 1)) !important }` });
      await expect(page.locator(".dev-head-rack .rack-frame")).toBeVisible({ timeout: 30_000 });
      const seen = await page.evaluate(async () => {
        await new Promise((x) => setTimeout(x, 800));
        const out = new Set<string>();
        for (let i = 0; i < 150; i++) {
          await new Promise((x) => requestAnimationFrame(x));
          out.add((document.querySelector(".dev-head-rack .rack-wrap") as HTMLElement).style.transform);
        }
        return [...out];
      });
      expect(seen, `編號欄 ${w}px`).toHaveLength(1);
      expect((await page.locator(".dev-head-rack .rack-frame").boundingBox())!.height).toBeGreaterThan(400);
    }

    // 滑過空的擴充槽：各類型幾種、共幾種；按下去開啟安裝視窗，提示框收起來
    const tip = page.getByTestId("slot-tip"), slot = page.locator('[data-testid="cards-plate-rear"] rect[data-slot="pcie1"]');
    await slot.scrollIntoViewIfNeeded();
    await slot.hover();
    await expect(tip).toContainText("PCIe1");
    await expect(page.getByTestId("slot-tip-total")).toContainText(/可以裝 \d+ 種卡/);
    await expect(page.getByTestId("slot-tip-rj45")).toContainText("1G 2.5G 10G");
    const nums = await tip.locator(".st-row b").allInnerTexts();
    expect(nums.reduce((a, x) => a + Number(x), 0)).toBe(Number((await page.getByTestId("slot-tip-total").innerText()).match(/\d+/)![0]));
    await page.screenshot({ path: `${DIR}/slot-tip.png` });
    await slot.click();
    await expect(page.getByTestId("card-picker")).toBeVisible();
    await expect(tip).toHaveCount(0);
    expect(await page.locator(".cp-side").evaluate((e) => getComputedStyle(e).borderLeftWidth)).toBe("1px");
    await page.getByTestId("card-pick-sfpp-2").click();
    await expect(page.getByTestId("card-plan-name")).toBeVisible();
    await page.screenshot({ path: `${DIR}/card-picker.png` });
  } finally {
    for (const g of (await get("/device-groups")).items) if (g.name === `tb-${sfx}`) await request.delete(`/api/v1/device-groups/${g.id}`, { headers });
    for (const id of ids) await request.delete(`/api/v1/devices/${id}`, { headers });
    await request.delete(`/api/v1/racks/${rack.id}`, { headers });
    await request.delete(`/api/v1/locations/${loc.id}`, { headers });
  }
});
