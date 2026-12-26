/**
 * Sunshine 遠端桌面的管理介面：系統設定、一台 PC 的設定（配對、項目、名單、上限）、IP 頁卡片與連線管理。
 *
 * 設定與名單走真的後端；配對與檢查需要一台真的 PC，所以那幾個回應由測試自己扮演（格式照 schemas/sunshine.py）。
 */
import { test, expect, type APIRequestContext, type Page } from "@playwright/test";
import { createTempAdmin, deleteTempUser, type TempUser } from "./helpers/tempAdmin";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.use({ actionTimeout: 45_000 });
const SHOTS = process.env.E2E_SHOTS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");
test.describe.configure({ mode: "serial" });

let H: Record<string, string>;
let who: TempUser;
let address: { id: string; ip: string };
let before: Record<string, unknown>;
const app = { app_id: 881448767, name: "Desktop" };

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(who.username);
  await page.getByPlaceholder(/密碼|Password/).fill(who.password);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}
async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}
async function noOverflow(page: Page) {
  const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(extra).toBeLessThanOrEqual(1);
}
/** 畫面上不可以出現沒翻到的代號 */
async function noRawKeys(page: Page) {
  expect(await page.locator("body").innerText()).not.toMatch(/\b(sunshine|errors)\.[a-z_]+/);
}
async function putSettings(request: APIRequestContext, enabled: boolean) {
  const { capacity, idle_minutes, max_minutes, max_fps } = before as Record<string, number>;
  const r = await request.put("/api/v1/sunshine/settings", { headers: H, data: { enabled, capacity, idle_minutes, max_minutes, max_fps } });
  expect(r.ok(), await r.text()).toBeTruthy();
}

/** 扮演「PC 已經開機、裝了 Sunshine」：PUT 存下來的內容照原樣回，配對第二次詢問時成功 */
async function playPc(page: Page) {
  const pc = { config: null as any, asked: 0, busy: null as any };
  const body = () => ({
    can_connect: !!pc.config?.users.length, can_manage: true, site_enabled: true, site_max_fps: 30, paired: pc.config?.pair_state === "paired",
    host_name: pc.config?.host_name ?? null, busy: pc.busy,
    apps: (pc.config?.apps ?? []).map((a: any, i: number) => ({ id: `item${i}`, name: a.name, note: a.note, end_mode: a.end_mode, keep_seconds: a.keep_seconds })),
    limits: pc.config ? { width: pc.config.max_width, height: pc.config.max_height, fps: pc.config.max_fps, bitrate_kbps: pc.config.max_bitrate_kbps } : null,
    config: pc.config,
  });
  const base = `**/api/v1/addresses/${address.id}/sunshine`;
  await page.route(base, async (route) => {
    if (route.request().method() === "PUT") {
      const b = route.request().postDataJSON();
      expect(b.revision).toBe(pc.config?.revision ?? 0);
      const users = b.user_ids.map((id: string) => ({ id, name: who.username, display_name: null }));
      pc.config = { pair_state: "unpaired", frozen_reason: null, host_name: null, host_unique_id: null, paired_address: null,
                    paired_at: null, last_check_at: null, last_check: null, ...pc.config, ...b, users, groups: [], revision: b.revision + 1 };
    }
    await route.fulfill({ json: body() });
  });
  await page.route(`${base}/pairings`, (route) => route.fulfill({ status: 201, json: {
    pairing_id: "11111111-1111-4111-8111-111111111111", pin: "0427", host_name: "GAMING-PC",
    expires_at: new Date(Date.now() + 120_000).toISOString() } }));
  await page.route("**/api/v1/sunshine/pairings/*", (route) => {
    const done = ++pc.asked >= 2;
    if (done) Object.assign(pc.config, { pair_state: "paired", host_name: "GAMING-PC", paired_address: address.ip,
                                         paired_at: new Date().toISOString(), revision: pc.config.revision + 1 });
    return route.fulfill({ json: { state: done ? "paired" : "waiting", host_name: "GAMING-PC", expires_at: new Date().toISOString(), error: null, detail: null } });
  });
  await page.route(`${base}/check`, (route) => {
    Object.assign(pc.config, { last_check_at: new Date().toISOString(), revision: pc.config.revision + 1, last_check: {
      gateway: true, reachable: true, paired: true, identity: true, running: false, version: "7.1.431.-1",
      apps: [app, { app_id: 1093255277, name: "Steam Big Picture" }], error: null, detail: null } });
    return route.fulfill({ json: body() });
  });
  return pc;
}

test.beforeAll(async ({ request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: ADMIN_USER, password: ADMIN_PASS, realm: "local" } });
  expect(r.ok()).toBeTruthy();
  H = { Authorization: `Bearer ${(await r.json()).access_token}` };
  who = await createTempAdmin(request, "sun");
  before = await (await request.get("/api/v1/sunshine/settings", { headers: H })).json();
  const list = await (await request.get("/api/v1/addresses", { headers: H, params: { page_size: 1 } })).json();
  address = { id: list.items[0].id, ip: String(list.items[0].ip).split("/")[0] };
});
test.afterAll(async ({ request }) => {
  if (before) await putSettings(request, before.enabled as boolean);
  if (who) await deleteTempUser(request, who);
});

test("系統設定可以打開，並看得到 Gateway 的狀態", async ({ page, request }) => {
  await putSettings(request, false);
  await login(page);
  await page.goto("/system-settings");
  const card = page.getByTestId("ss-sunshine");
  await card.scrollIntoViewIfNeeded();
  await expect(card.getByTestId("sunshine-gateway")).toHaveText(/執行中|沒有回應|未安裝/, { timeout: 30_000 });
  await expect(card.locator(".n-input-number")).toHaveCount(0);            // 關著的時候不列時間上限
  await card.getByTestId("sunshine-site-switch").click();
  await expect(card.locator(".n-input-number input")).toHaveCount(3);
  await noRawKeys(page);
  if (SHOTS) await card.screenshot({ path: `${SHOTS}/sun-settings.png` });
  // 全站每秒畫面數上限：改了就存
  await card.getByTestId("sunshine-site-fps").click();
  const saved = page.waitForResponse((r) => r.url().endsWith("/sunshine/settings") && r.request().method() === "PUT");
  await page.locator(".n-base-select-option", { hasText: "144 fps" }).click();
  expect((await saved).ok()).toBeTruthy();
  await expect(card.getByTestId("sunshine-site-fps")).toContainText("144 fps");
  expect((await (await request.get("/api/v1/sunshine/settings", { headers: H })).json()).max_fps).toBe(144);
  expect((await (await request.get("/api/v1/sunshine/settings", { headers: H })).json()).enabled).toBe(true);
});

test("設定一台 PC：配對、選項目、加人、存檔，再從 IP 頁開啟", async ({ page }) => {
  await login(page);
  const pc = await playPc(page);
  await page.goto(`/addresses/${address.id}`);
  await expect(page.getByTestId("sunshine-card")).toHaveCount(0);  // 沒設定過就不佔版面
  await page.getByRole("button", { name: "編輯", exact: true }).first().click();
  await page.getByTestId("ip-sunshine-enable").click();
  await page.getByTestId("ip-sunshine-setup").click();
  const box = page.getByTestId("sunshine-setup");
  await expect(box.getByTestId("sunshine-pair-state")).toHaveText("尚未配對");

  await box.getByTestId("sunshine-pair").click();
  await expect(box.getByTestId("sunshine-pin")).toContainText("0427");
  await shot(page, "sun-pin");
  await expect(box.getByTestId("sunshine-pair-state")).toHaveText("已配對", { timeout: 15_000 });
  await expect(box.getByTestId("sunshine-check-result")).toContainText("是同一台 PC");

  await box.getByTestId("sunshine-add-app").click();
  await page.getByText("Desktop", { exact: true }).last().click();
  await expect(box.getByTestId("sunshine-approved")).toHaveCount(1);
  await expect(box).not.toContainText("全站上限是");
  await box.locator(".n-form-item", { hasText: "每秒畫面數" }).locator(".n-base-selection").click();
  await page.locator(".n-base-select-option", { hasText: "60 fps" }).click();
  await box.getByTestId("sunshine-people").click();
  await page.keyboard.type(who.username);
  await page.locator(".n-base-select-option").filter({ hasText: who.username }).first().click();
  await page.keyboard.press("Escape");
  await expect(box).toContainText("全站上限是 30 fps");              // 這台設 60，實際照全站的
  await noRawKeys(page);
  await shot(page, "sun-setup");
  await page.getByTestId("sunshine-save").click();
  await expect(box).toBeHidden();
  expect(pc.config.apps).toEqual([{ ...app, note: "", end_mode: "keep", keep_seconds: 1800 }]);
  expect(pc.config.user_ids).toEqual([who.id]);

  await page.goto(`/addresses/${address.id}`);
  const card = page.getByTestId("sunshine-card");
  await expect(card.getByTestId("sunshine-app")).toContainText("中斷後程式保留 30 分鐘");
  await card.scrollIntoViewIfNeeded();
  await card.screenshot(SHOTS ? { path: `${SHOTS}/sun-card.png` } : {});
  const [tab] = await Promise.all([page.context().waitForEvent("page"), card.getByRole("button", { name: "開始" }).click()]);
  expect(tab.url()).toContain("profile=item0");
  await tab.close();

  pc.busy = { mine: false, live: true, since: new Date().toISOString(), until: null, app: "Desktop", user: "alice" };
  await page.reload();
  await expect(card.getByTestId("sunshine-busy")).toContainText("alice 正在使用「Desktop」");
  await expect(card.getByRole("button", { name: "開始" })).toBeDisabled();
});

test("啟用開關跟其他主控台一樣：按這一頁的儲存才生效，關掉後設定還在", async ({ page }) => {
  await login(page);
  const pc = await playPc(page);
  await page.goto(`/addresses/${address.id}`);
  const edit = () => page.getByRole("button", { name: "編輯", exact: true }).first().click();
  const save = () => page.getByRole("button", { name: "儲存", exact: true }).first().click();
  const sw = page.getByTestId("ip-sunshine-enable");
  await edit();
  await expect(sw).toHaveAttribute("aria-checked", "false");
  await expect(page.getByTestId("ip-sunshine-setup")).toHaveCount(0);   // 沒啟用也沒設定過：只有開關
  await sw.click();
  await expect(page.getByTestId("ip-sunshine-setup")).toBeVisible();
  await sw.scrollIntoViewIfNeeded();
  await noRawKeys(page);
  await shot(page, "sun-switch");
  expect(pc.config).toBeNull();                                         // 還沒按儲存
  await save();
  await expect(sw).toHaveCount(0);
  expect(pc.config.enabled).toBe(true);

  await edit();
  await expect(sw).toHaveAttribute("aria-checked", "true");
  await sw.click();
  await save();
  await expect(sw).toHaveCount(0);
  expect(pc.config.enabled).toBe(false);

  await edit();
  await expect(sw).toHaveAttribute("aria-checked", "false");
  await expect(page.getByTestId("ip-sunshine-setup")).toBeVisible();    // 關掉不會丟掉配對與名單
});

test("PC 開著但 Sunshine 沒在執行：說清楚，並打開 Linux 的設定指令", async ({ page, request }) => {
  const script = await request.get("/api/v1/sunshine/pc-setup.sh");
  expect(await script.text()).toContain("kde-authorized");
  await login(page);
  const pc = await playPc(page);
  await page.route(`**/api/v1/addresses/${address.id}/sunshine/pairings`, (route) => route.fulfill({
    status: 502, json: { detail: { code: "sun_not_running", params: {}, message: "x" } } }));
  await page.goto(`/addresses/${address.id}`);
  await page.getByRole("button", { name: "編輯", exact: true }).first().click();
  await page.getByTestId("ip-sunshine-enable").click();
  await page.getByTestId("ip-sunshine-setup").click();
  const box = page.getByTestId("sunshine-setup");
  await expect(box.getByTestId("sunshine-linux-box")).toHaveCount(0);        // 平常收著
  await box.getByTestId("sunshine-pair").click();
  await expect(page.getByText("但 Sunshine 沒有在執行").first()).toBeVisible();
  const cmd = box.getByTestId("sunshine-linux-cmd");
  await expect(cmd).toContainText("/api/v1/sunshine/pc-setup.sh | bash");
  await box.getByTestId("sunshine-linux-box").scrollIntoViewIfNeeded();
  await noRawKeys(page);
  await shot(page, "sun-linux");
  expect(pc.config.pair_state).toBe("unpaired");
  await page.setViewportSize({ width: 390, height: 800 });
  await noOverflow(page);
  await shot(page, "sun-linux-mobile");
});

test("別人同時改了設定：不會蓋掉，要重新載入", async ({ page }) => {
  await login(page);
  const pc = await playPc(page);
  await page.goto(`/addresses/${address.id}`);
  await page.getByRole("button", { name: "編輯", exact: true }).first().click();
  await page.getByTestId("ip-sunshine-enable").click();
  await page.getByTestId("ip-sunshine-setup").click();
  const box = page.getByTestId("sunshine-setup");
  await box.getByTestId("sunshine-pair").click();
  await expect(box.getByTestId("sunshine-pair-state")).toHaveText("已配對", { timeout: 15_000 });
  await box.getByTestId("sunshine-add-app").click();                 // 我改了，還沒存
  await page.getByText("Desktop", { exact: true }).last().click();
  Object.assign(pc.config, { max_fps: 144, revision: pc.config.revision + 1 });
  await box.getByTestId("sunshine-check").click();
  await expect(box.getByTestId("sunshine-conflict")).toBeVisible();
  await expect(page.getByTestId("sunshine-save")).toBeDisabled();
  await box.getByRole("button", { name: "重新載入" }).click();
  await expect(box.getByTestId("sunshine-conflict")).toHaveCount(0);
  await expect(box).toContainText("144 fps");
});

test("手機寬度：設定視窗與卡片不會撐出畫面", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  await playPc(page);
  await page.goto(`/addresses/${address.id}`);
  await page.getByRole("button", { name: "編輯", exact: true }).first().click();
  await page.getByTestId("ip-sunshine-enable").click();
  await page.getByTestId("ip-sunshine-setup").click();
  await page.getByTestId("sunshine-pair").click();
  await expect(page.getByTestId("sunshine-pair-state")).toHaveText("已配對", { timeout: 15_000 });
  await page.getByTestId("sunshine-add-app").click();
  await page.getByText("Desktop", { exact: true }).last().click();
  await noOverflow(page);
  await shot(page, "sun-phone");
});

test("連線管理：進行中的連線列出來，結束別人的要寫原因", async ({ page }) => {
  await login(page);
  const row = { id: "22222222-2222-4222-8222-222222222222", address_id: address.id, address: address.ip, host_name: "GAMING-PC",
                username: "alice", app_name: "Desktop", end_mode: "keep", status: "active", created_at: new Date().toISOString(),
                started_at: new Date().toISOString(), ended_at: null, end_reason: null,
                stream: { codec: "h264", width: 2560, height: 1440, fps: 60 }, stats: { kbps: 23100 }, app_open: true, quit_at: null,
                quit_attempts: 0, quit_error: null, mine: false };
  let stopped = "";
  await page.route("**/api/v1/sunshine/sessions?*", (r) => r.fulfill({ json: {
    items: [row, { ...row, id: "33333333-3333-4333-8333-333333333333", username: who.username, mine: true, status: "closed",
                   ended_at: row.created_at, end_reason: "left", quit_at: row.created_at }], total: 2, page: 1, page_size: 50 } }));
  await page.route(`**/api/v1/sunshine/sessions/${row.id}?*`, (r) => { stopped = r.request().url(); return r.fulfill({ json: row }); });
  await page.goto("/advanced/connections");
  const box = page.getByTestId("sunshine-sessions");
  await expect(box).toContainText("H264 · 2560×1440 · 60 fps · 23.1 Mbit/s");
  await expect(box).toContainText("程式保留中");
  await box.scrollIntoViewIfNeeded();
  await shot(page, "sun-sessions");
  await box.getByRole("button", { name: "結束並關閉程式" }).first().click();
  const end = page.locator(".n-modal").getByRole("button", { name: "結束並關閉程式" });
  await expect(end).toBeDisabled();
  await page.getByTestId("sunshine-end-reason").locator("textarea").fill("設備要維護");
  await end.click();
  await expect.poll(() => stopped).toContain("mode=quit");
  await noRawKeys(page);
});
