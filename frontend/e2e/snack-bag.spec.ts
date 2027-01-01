/**
 * 零食包：放在機櫃頂端、疊在裝置上，換成自己的圖（印到包裝上，紅色與黃色先問一聲），到期日與「已更換」。
 * 上傳的圖是測試自己畫的色塊。自己建資料、跑完刪掉。截圖存到 E2E_SHOT_DIR（沒設就放 test-results）。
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
/** 測試用的圖稿：底色、一條橫幅、一個圓 */
const artwork = async (page: Page, bg: string) => Buffer.from(await page.evaluate((c) => {
  const e = document.createElement("canvas"); e.width = 450; e.height = 615;
  const g = e.getContext("2d")!; g.fillStyle = c; g.fillRect(0, 0, 450, 615);
  g.fillStyle = "#fff8e0"; g.fillRect(50, 90, 350, 90); g.beginPath(); g.arc(225, 380, 95, 0, 7); g.fill();
  return e.toDataURL("image/png").split(",")[1];
}, bg), "base64");

test("零食包放櫃頂、換圖、到期更換", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: "admin", password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const found = (await get(`/device-models/library?q=${encodeURIComponent("乖乖")}`)).items as { slug: string; model: string }[];
  expect(found.map((x) => x.model).sort()).toEqual(["40g", "52g", "80g"].flatMap((g) => [`Green Snack Bag ${g}`, `Green Snack Bag ${g} (Lying Flat)`]));
  const sfx = Date.now().toString(36), slug = (flat: boolean) => found.find((x) => x.model.includes("52g") && x.model.includes("Flat") === flat)!.slug;
  const loc = await post("/locations", { name: `e2e-sb-${sfx}` });
  const rack = await post("/racks", { name: `SB-${sfx}`, location_id: loc.id, u_height: 12, width_mm: 600 });
  const ids: string[] = [];
  const device = async (data: object) => { const d = await post("/devices", { location_id: loc.id, type: "other", ...data }); ids.push(d.id); return d; };
  const up = await post("/device-models/from-library", { slug: slug(false) }), flat = await post("/device-models/from-library", { slug: slug(true) }), srv = await post("/device-models/from-library", { slug: "dell-poweredge-r760" });
  try {
    await device({ name: `sb-srv-${sfx}`, type: "server", rack_id: rack.id, u_position: 3, u_size: 2, device_model_id: srv.id });
    await device({ name: `sb-flat-${sfx}`, rack_id: rack.id, u_position: 5, u_size: 1, rack_slot: 0, rack_slot_span: 30, device_model_id: flat.id });       // 疊在伺服器上
    const bag = await device({ name: `sb-top-${sfx}`, device_model_id: up.id });
    await login(page);

    // 頂板上的＋：放在機櫃頂端，預設三分之一寬
    await page.goto(`/racks?rack=${rack.id}`);
    const card = page.locator(".rack-diagram-card").first(), top = card.getByTestId("rack-top-device");
    await expect(card.locator("svg.faceplate").first()).toBeVisible({ timeout: 20_000 });
    const before = (await card.locator(".rack-frame").boundingBox())!;
    await card.getByTestId("rack-top-add").click();
    await page.locator(".n-modal .n-select").first().click();
    await page.keyboard.type(`sb-top-${sfx}`);
    await page.locator(".n-base-select-option", { hasText: `sb-top-${sfx}` }).click();
    await page.screenshot({ path: `${DIR}/snack-place.png` });
    await page.getByRole("button", { name: "確定", exact: true }).click();
    await expect(top.locator("svg.faceplate")).toBeVisible({ timeout: 15_000 });
    const got = await get(`/devices/${bag.id}`);
    expect([got.side_mount, got.u_position, got.rack_slot, got.rack_slot_span]).toEqual(["top", null, 0, 20]);
    // 站在頂板上，機櫃往下讓出位置，沒有蓋到機櫃
    const b = (await top.boundingBox())!, f = (await card.locator(".rack-frame").boundingBox())!;
    expect(Math.abs(b.y + b.height - f.y)).toBeLessThan(2.5);
    expect(f.y - before.y).toBeGreaterThan(b.height * 0.9);
    expect(b.height / b.width).toBeGreaterThan(1.4);
    // 讓出來的高度有算進去：最下面那一 U 沒有被切掉
    await expect.poll(async () => {                                              // 外框的高度在下一次重排才更新
      const v = (await card.locator(".rack-zoom").boundingBox())!, g = (await card.locator(".rack-frame").boundingBox())!;
      return v.y + v.height - g.y - g.height;
    }).toBeGreaterThanOrEqual(-2);
    await page.screenshot({ path: `${DIR}/snack-top.png` });
    // 背面：左右對調
    await card.getByText(/^背面/).first().click();
    await expect.poll(async () => (await top.boundingBox())!.x).toBeGreaterThan(b.x + 50);
    await card.getByText(/^正面/).first().click();

    // 裝置頁換圖：紅色先問一聲，選「還是換綠色的」就不換
    await page.goto(`/devices/${bag.id}`);
    const pick = page.getByTestId("cards-photo-front");
    await expect(pick).toBeVisible({ timeout: 20_000 });
    await expect(page.locator(".n-descriptions", { hasText: "放在機櫃頂端" }).first()).toBeVisible();
    await pick.locator("input[type=file]").setInputFiles({ name: "red.png", mimeType: "image/png", buffer: await artwork(page, "#d22a2a") });
    const ask = page.locator(".n-dialog", { hasText: "確定不用綠色的嗎" });
    await expect(ask).toContainText("紅色");
    await page.screenshot({ path: `${DIR}/snack-red.png` });
    await ask.getByRole("button", { name: "還是換綠色的" }).click();
    await expect(ask).toBeHidden();
    expect((await get(`/device-models/${up.id}`)).has_front_image).toBe(false);
    // 黃色：堅持要用就用
    await pick.locator("input[type=file]").setInputFiles({ name: "yellow.png", mimeType: "image/png", buffer: await artwork(page, "#f0c419") });
    await expect(ask).toContainText("黃色");
    await ask.getByRole("button", { name: "沒關係，就用這張" }).click();
    const own = page.locator(".dcp-photo img");
    await expect(own).toBeVisible({ timeout: 20_000 });
    // 綠色不問
    await pick.locator("input[type=file]").setInputFiles({ name: "green.png", mimeType: "image/png", buffer: await artwork(page, "#1f9d45") });
    await expect.poll(async () => own.evaluate((i: HTMLImageElement) => { const c = document.createElement("canvas"); c.width = i.naturalWidth; c.height = i.naturalHeight; const g = c.getContext("2d")!; g.drawImage(i, 0, 0);
      const p = g.getImageData(Math.round(c.width * 0.2), Math.round(c.height * 0.38), 1, 1).data; return p[1] > p[0] + 40; })).toBe(true);
    await expect(ask).toHaveCount(0);
    // 印到包裝上：四角透明、同一塊底色有明有暗
    const look = await own.evaluate((i: HTMLImageElement) => { const c = document.createElement("canvas"); c.width = i.naturalWidth; c.height = i.naturalHeight; const g = c.getContext("2d")!; g.drawImage(i, 0, 0);
      const at = (x: number, y: number) => g.getImageData(Math.round(c.width * x), Math.round(c.height * y), 1, 1).data, greens = Array.from({ length: 40 }, (_, k) => at(0.05 + k * 0.022, 0.38)[1]);
      return { ratio: c.height / c.width, corner: at(0, 0)[3], spread: Math.max(...greens) - Math.min(...greens) }; });
    expect(look.ratio).toBeCloseTo(205 / 150, 1);
    expect(look.corner).toBe(0);
    expect(look.spread).toBeGreaterThan(40);
    await own.scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${DIR}/snack-own.png` });
    await page.goto(`/racks?rack=${rack.id}`);
    await expect(top.locator("img")).toBeVisible({ timeout: 20_000 });
    await page.screenshot({ path: `${DIR}/snack-own-rack.png` });

    // 到期日：填更換週期自動帶出日期；換新後按「已更換」
    await page.goto(`/devices/${bag.id}`);
    await page.getByRole("button", { name: "編輯", exact: true }).first().click();
    await expect(page.getByTestId("device-top-hint")).toBeVisible({ timeout: 20_000 });
    await page.getByTestId("device-replace-months").locator("input").fill("6");
    await page.getByTestId("device-replace-months").locator("input").blur();
    await expect(page.getByTestId("device-expires_on").locator("input")).not.toHaveValue("");
    await page.screenshot({ path: `${DIR}/snack-form.png` });
    await page.locator(".n-modal").getByRole("button", { name: "儲存", exact: true }).click();
    await expect.poll(async () => (await get(`/devices/${bag.id}`)).replace_months).toBe(6);
    const kept = await get(`/devices/${bag.id}`);
    expect([kept.side_mount, kept.rack_slot, kept.rack_slot_span]).toEqual(["top", 0, 20]);
    expect((await request.patch(`/api/v1/devices/${bag.id}`, { headers, data: { expires_on: "2020-01-01" } })).ok()).toBe(true);
    await page.reload();
    await expect(page.getByText(/已過期 \d+ 天/).first()).toBeVisible({ timeout: 20_000 });
    await page.getByTestId("device-replaced").click();
    await expect(page.getByTestId("replaced-date").locator("input")).not.toHaveValue("");
    await page.screenshot({ path: `${DIR}/snack-replaced.png` });
    await page.getByTestId("replaced-save").click();
    await expect.poll(async () => (await get(`/devices/${bag.id}`)).expires_on > new Date().toISOString().slice(0, 10)).toBe(true);
    await expect(page.getByText(/已過期 \d+ 天/)).toHaveCount(0);

    // 換回畫的圖
    await page.getByTestId("cards-photo-reset-front").click();
    await expect(page.getByTestId("cards-plate-front").locator("svg.faceplate")).toBeVisible();
  } finally {
    for (const s of ["front", "rear"]) await request.delete(`/api/v1/device-models/${up.id}/image/${s}`, { headers });
    for (const id of ids) await request.delete(`/api/v1/devices/${id}`, { headers });
    await request.delete(`/api/v1/racks/${rack.id}`, { headers });
    await request.delete(`/api/v1/locations/${loc.id}`, { headers });
  }
});
