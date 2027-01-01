import { test, expect, type Page } from "@playwright/test";

/**
 * 機房平面圖（2026-12-28 改版）：沒有底圖也能用、真實比例、物件、多選、復原、鍵盤、自動排列、搜尋、匯出、手機。
 * FP_SHOTS 有給資料夾時順便截圖（深色 / 淺色、桌面 / 手機）。
 */
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const SHOTS = process.env.FP_SHOTS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(240_000);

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
    return { status: res.status, json: res.status === 204 ? null : await res.json().catch(() => null) };
  }, { method, path, body });
}
async function openPlan(page: Page, id: string) {
  await page.goto(`/locations/${id}`);
  await page.locator(".n-tabs-tab", { hasText: "平面配置" }).click();
}
const shot = async (page: Page, name: string) => { if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png` }); };
const rackBox = async (page: Page, name: string) => (await page.locator(`.plan [data-rack="${name}"]`).last().boundingBox())!;
const centre = (b: { x: number; y: number; width: number; height: number }) => ({ x: b.x + b.width / 2, y: b.y + b.height / 2 });

let loc: { id: string }; let names: string[] = []; let ids: string[] = []; let device: { id: string };
async function seed(page: Page, n: number) {
  const u = Date.now().toString(36);
  loc = (await call(page, "POST", "/api/v1/locations", { name: `e2e-room-${u}` })).json;
  names = Array.from({ length: n }, (_, i) => `R${String(i + 1).padStart(2, "0")}-${u}`); ids = [];
  for (const name of names) ids.push((await call(page, "POST", "/api/v1/racks", { name, location_id: loc.id, width_mm: 600, depth_mm: 1000 })).json.id);
  device = (await call(page, "POST", "/api/v1/devices", { name: `core-sw-${u}`, type: "switch", rack_id: ids[1], u_position: 10, u_size: 2 })).json;
}
async function clean(page: Page) {
  if (device?.id) await call(page, "DELETE", `/api/v1/devices/${device.id}`);
  for (const id of ids) await call(page, "DELETE", `/api/v1/racks/${id}`);
  await call(page, "DELETE", `/api/v1/locations/${loc.id}`);
}

test("沒有底圖：設定房間、自動排列、物件、多選對齊、鍵盤與復原、存檔後位置不變", async ({ page }) => {
  await login(page); await seed(page, 6);
  try {
    await openPlan(page, loc.id);
    await expect(page.getByTestId("fp-empty")).toBeVisible();
    await expect(page.locator(".plan")).toHaveCount(0);
    await page.getByTestId("fp-start").click();
    await page.getByTestId("fp-room-w").locator("input").fill("9");
    await page.getByTestId("fp-room-d").locator("input").fill("6");
    await page.getByTestId("fp-room-apply").click();
    const plan = page.locator(".plan");
    await expect(plan).toBeVisible();
    await expect(page.locator(".tray .tray-label")).toContainText("未擺放機櫃（6）：");
    await expect(plan.locator("[data-floor-grid]")).toHaveCount(1);
    await expect(plan.locator("[data-rulers]")).toHaveCount(1);

    // 自動排列：每排 3 台
    await page.getByTestId("fp-arrange").click();
    await page.getByTestId("fp-arr-per").locator("input").fill("3");
    await page.getByTestId("fp-arr-per").locator("input").blur();
    await page.getByTestId("fp-arr-apply").click();
    await expect(plan.locator("[data-rack]")).toHaveCount(6);
    await expect(page.locator(".tray")).toContainText("機櫃都擺好了");
    // 真實比例：600 × 1000
    // 側邊清單收起來之後頁面會捲動，等位置停下來再量
    let y = NaN;
    await expect.poll(async () => { const was = y; y = (await rackBox(page, names[0])).y; return y === was; }, { intervals: [200] }).toBe(true);
    const b0 = await rackBox(page, names[0]), b1 = await rackBox(page, names[1]);
    expect(b0.height / b0.width).toBeGreaterThan(1.5); expect(b0.height / b0.width).toBeLessThan(1.8);
    expect(b1.x - b0.x, "同一排緊鄰").toBeCloseTo(b0.width, -1);

    // 加一扇門
    await page.getByTestId("fp-add-object").click();
    await page.locator(".n-dropdown-option", { hasText: "門" }).click();
    await expect(page.getByTestId("fp-selection-bar")).toContainText("門");
    await page.getByTestId("fp-label").locator("input").fill("主要出入口");
    await page.getByTestId("fp-label").locator("input").blur();

    // 第二扇門：加進來拖到右邊的牆，貼齊並轉成開向房間；沿著牆再拖一次，還是在牆上
    const pbox = (await plan.locator("[data-floor-grid]").boundingBox())!;
    await page.getByTestId("fp-add-object").click(); await page.locator(".n-dropdown-option", { hasText: "門" }).click();
    const db = (await plan.locator("[data-swing]").last().boundingBox())!;
    await page.mouse.move(db.x + db.width / 2, pbox.y + 2); await page.mouse.down();
    await page.mouse.move(pbox.x + pbox.width - 60, pbox.y + pbox.height * 0.6, { steps: 8 }); await page.mouse.up();
    await expect(page.getByTestId("fp-selection-bar")).toContainText("門");
    await expect(page.getByTestId("fp-angle").locator("input")).toHaveValue("90");
    await expect(plan.locator("[data-swing=right]")).toHaveCount(0);
    await page.getByTestId("fp-swing-right").click(); await expect(plan.locator("[data-swing=right]")).toHaveCount(1);
    await shot(page, "door");
    await page.keyboard.press("Delete");
    await page.getByTestId("fp-legend").locator("kbd", { hasText: "Ctrl" }).waitFor();

    // 拖一台出來，再 Shift 多選對齊
    const c = centre(b0);
    await page.mouse.move(c.x, c.y); await page.mouse.down(); await page.mouse.move(c.x - 40, c.y + 33, { steps: 6 });
    await expect(plan.locator("[data-gap]").first(), "拖拉時顯示公分").toContainText("cm");
    await page.mouse.up();
    const moved = await rackBox(page, names[0]);
    expect(moved.y).toBeGreaterThan(b0.y + 10);
    const c1 = centre(await rackBox(page, names[1]));
    await page.keyboard.down("Shift"); await page.mouse.click(c1.x, c1.y); await page.keyboard.up("Shift");
    await expect(page.getByTestId("fp-selection-bar")).toContainText("已選 2 個");
    await page.getByTestId("fp-align-top").click();
    expect((await rackBox(page, names[0])).y).toBeCloseTo((await rackBox(page, names[1])).y, 0);
    await page.keyboard.press("Control+z");
    expect((await rackBox(page, names[0])).y).toBeCloseTo(moved.y, 0);

    // 鍵盤：單選 → R 轉 90 度、方向鍵移 10 公分、Delete 移回側邊、復原
    const c0 = centre(await rackBox(page, names[0]));
    await page.mouse.click(c0.x, c0.y);
    await page.keyboard.press("r");
    const turned = await rackBox(page, names[0]);
    expect(turned.width).toBeGreaterThan(turned.height);
    await page.keyboard.press("r");
    const x0 = (await rackBox(page, names[0])).x;
    await page.keyboard.press("Shift+ArrowLeft");
    expect((await rackBox(page, names[0])).x).toBeLessThan(x0);
    await page.keyboard.press("Delete");
    await expect(plan.locator("[data-rack]")).toHaveCount(5);
    await expect(page.locator(".tray .tray-label")).toContainText("未擺放機櫃（1）：");
    await page.keyboard.press("Control+z");
    await expect(plan.locator("[data-rack]")).toHaveCount(6);
    await page.keyboard.press("Control+Shift+z");
    await expect(plan.locator("[data-rack]")).toHaveCount(5);

    // 從側邊拖進來
    const chip = (await page.getByTestId(`fp-tray-${names[0]}`).boundingBox())!, pb = (await plan.boundingBox())!;
    await page.mouse.move(chip.x + 20, chip.y + 10); await page.mouse.down();
    await page.mouse.move(pb.x + 120, pb.y + pb.height / 2, { steps: 8 }); await page.mouse.up();
    await expect(plan.locator("[data-rack]")).toHaveCount(6);

    await page.getByTestId("fp-save").click();
    await expect(page.getByTestId("fp-edit")).toBeVisible();
    const layout = (await call(page, "GET", `/api/v1/locations/${loc.id}/layout`)).json;
    expect(layout.room).toEqual({ width_mm: 9000, depth_mm: 6000 });
    expect(layout.objects.map((o: any) => o.type).sort()).toEqual(["cold_aisle", "door"]);
    expect(layout.objects.find((o: any) => o.type === "door").label).toBe("主要出入口");
    const racks = (await call(page, "GET", `/api/v1/racks?location_id=${loc.id}`)).json.items;
    expect(racks.every((r: any) => r.pos_x != null)).toBe(true);
    const sxy = racks.find((r: any) => r.name === names[1]);
    expect(Number(sxy.pos_x) * 9000).toBeGreaterThan(300);

    // 滾輪縮放以游標為中心：游標下的機櫃留在原地
    const r1 = centre(await rackBox(page, names[1]));
    await page.mouse.move(r1.x, r1.y); await page.mouse.wheel(0, -240);
    const r2 = centre(await rackBox(page, names[1]));
    expect(Math.abs(r2.x - r1.x)).toBeLessThan(4); expect(Math.abs(r2.y - r1.y)).toBeLessThan(4);
    await page.getByTestId("fp-fit").click();

    // 點機櫃看摘要、打開機櫃
    const r3 = centre(await rackBox(page, names[1]));
    await page.mouse.click(r3.x, r3.y);
    await expect(page.getByTestId("fp-rack-panel")).toContainText(names[1]);
    await page.getByTestId("fp-open-rack").click();
    await expect(page).toHaveURL(new RegExp(`/racks\\?rack=${ids[1]}`));
  } finally { await clean(page); }
});

test("搜尋裝置亮起所在機櫃、上色圖例、匯出 SVG 與 PNG", async ({ page }) => {
  await login(page); await seed(page, 4);
  try {
    await call(page, "PUT", `/api/v1/locations/${loc.id}/rack-positions`, { room: { width_mm: 6000, depth_mm: 4800 },
      objects: [{ id: "d1", type: "door", x: 0.5, y: 0.0125, w: 0.15, h: 0.025, rot: 0, label: null }],
      positions: ids.map((id, i) => ({ id, pos_x: 0.2 + i * 0.1, pos_y: 0.5, pos_rot: 0 })) });
    await openPlan(page, loc.id);
    await expect(page.locator(".plan [data-rack]")).toHaveCount(4);
    await page.getByTestId("fp-search").locator("input").fill("core-sw");
    await expect(page.getByTestId("fp-hits")).toContainText("1 台機櫃符合");
    await expect(page.locator(`.plan [data-rack="${names[0]}"]`)).toHaveAttribute("opacity", "0.2");
    await expect(page.locator(`.plan [data-rack="${names[1]}"]`)).toHaveAttribute("opacity", "1");
    await page.getByTestId("fp-search").locator("input").fill("");
    await page.getByTestId("fp-color-by").click();
    await page.locator(".n-base-select-option", { hasText: "U 使用率" }).click();
    await expect(page.getByTestId("fp-legend")).toContainText("0–25%");

    for (const [label, ext] of [["SVG 向量圖", "svg"], ["PNG 圖檔", "png"]] as const) {
      await page.getByTestId("fp-export").click();
      const [dl] = await Promise.all([page.waitForEvent("download"), page.locator(".n-dropdown-option", { hasText: label }).click()]);
      expect(dl.suggestedFilename()).toMatch(new RegExp(`floor-plan\\.${ext}$`));
      if (SHOTS) await dl.saveAs(`${SHOTS}/export.${ext}`);
      if (ext === "svg") {
        const s = await (await import("node:fs/promises")).readFile((await dl.path())!, "utf8");
        expect(s).toContain(names[0]);
        const bad = await page.evaluate((x) => new DOMParser().parseFromString(x, "image/svg+xml").querySelector("parsererror")?.textContent ?? "", s);
        expect(bad).toBe("");
      }
    }
  } finally { await clean(page); }
});

test("有底圖沒設房間尺寸：照原本的座標；補上尺寸後機櫃留在同一個相對位置", async ({ page }) => {
  await login(page); await seed(page, 2);
  try {
    const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==", "base64");
    await openPlan(page, loc.id);
    await page.locator('input[type="file"]').first().setInputFiles({ name: "plan.png", mimeType: "image/png", buffer: PNG });
    await expect(page.locator(".plan [data-floor-image]")).toHaveCount(1);
    await expect(page.locator(".plan [data-rulers]"), "沒有真實尺寸就不畫尺標").toHaveCount(0);
    await page.getByTestId("fp-cancel").click();
    await call(page, "PUT", `/api/v1/locations/${loc.id}/rack-positions`, { positions: [{ id: ids[0], pos_x: 0.25, pos_y: 0.75, pos_rot: 0, pos_w: 0.1 }] });
    await openPlan(page, loc.id);
    await page.getByTestId("fp-edit").click();
    await page.getByTestId("fp-room").click();
    await page.getByTestId("fp-room-w").locator("input").fill("8");
    await page.getByTestId("fp-room-w").locator("input").blur();
    await expect(page.getByTestId("fp-room-d").locator("input")).toHaveValue("8.00");
    await page.getByTestId("fp-room-apply").click();
    await expect(page.locator(".plan [data-rulers]")).toHaveCount(1);
    await page.getByTestId("fp-save").click();
    await expect(page.getByTestId("fp-edit")).toBeVisible();
    const r = (await call(page, "GET", `/api/v1/racks?location_id=${loc.id}`)).json.items.find((x: any) => x.id === ids[0]);
    expect(Number(r.pos_x)).toBeCloseTo(0.25, 4); expect(Number(r.pos_y)).toBeCloseTo(0.75, 4); expect(Number(r.pos_w)).toBeCloseTo(0.1, 4);
  } finally { await clean(page); }
});

test.describe("手機", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
  test("點機櫃看摘要、編輯時能放、拖、轉；畫面沒有橫向溢出", async ({ page }) => {
    await login(page); await seed(page, 3);
    try {
      await call(page, "PUT", `/api/v1/locations/${loc.id}/rack-positions`, { room: { width_mm: 6000, depth_mm: 4800 }, objects: [],
        positions: ids.slice(0, 2).map((id, i) => ({ id, pos_x: 0.3 + i * 0.3, pos_y: 0.5, pos_rot: 0 })) });
      await openPlan(page, loc.id);
      const a = centre(await rackBox(page, names[0]));
      await page.touchscreen.tap(a.x, a.y);
      await expect(page.getByTestId("fp-rack-panel")).toBeVisible();
      const p = (await page.locator(".plan").boundingBox())!, s = (await page.getByTestId("fp-rack-panel").boundingBox())!;
      expect(s.y, "摘要在圖的下面").toBeGreaterThanOrEqual(p.y + p.height - 1);
      await shot(page, "mobile-panel");
      await page.getByTestId("fp-edit").click();
      await page.getByTestId(`fp-tray-${names[2]}`).tap();
      await expect(page.locator(".plan [data-rack]")).toHaveCount(3);
      const b = await rackBox(page, names[2]);
      await page.getByTestId("fp-rotate").tap();
      expect((await rackBox(page, names[2])).width).toBeGreaterThan(b.width);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
      await shot(page, "mobile-edit");
      await page.getByTestId("fp-cancel").click();
    } finally { await clean(page); }
  });
});
