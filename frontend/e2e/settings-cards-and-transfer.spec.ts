import { test, expect, type Page } from "@playwright/test";

/**
 * 下一版待辦（使用者 2026-10-15）：
 * 1. 系統設定「IP 變更評估」卡片：以前放在兩欄格子裡，說明被擠成一行四五個字、右欄對不齊、整張卡大片空白。
 *    改成跟資安卡片一樣一列一個設定（左名稱與說明、右控制項）；維護排程卡片同樣問題一起改。
 * 2. 系統匯出 / 匯入：剛進頁面各類筆數還在統計，「產生匯出檔」反灰卻沒說為什麼。現在統計中有提示，
 *    按鈕旁寫出不能按的原因（還在統計、沒勾資料、密碼太短、兩次不一樣）；匯入的「分析」也一樣。
 */
const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(ADMIN_USER);
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

test("IP 變更評估與維護排程卡片：一列一個設定，說明不被擠成窄欄", async ({ page }) => {
  await login(page);
  await page.goto("/system-settings");
  for (const id of ["ss-change-impact", "ss-maintenance"]) {
    const card = page.getByTestId(id);
    await card.scrollIntoViewIfNeeded();
    await expect(card.locator(".ss-rows")).toHaveCount(1);
    await expect(card.locator(".ss-grid")).toHaveCount(0);
    // 每一列的說明寬度要佔卡片一大半（以前兩欄格子裡只剩不到一半，中文一行四五個字）
    const widths = await card.locator(".ss-r__text").evaluateAll((els) => els.map((e) => e.getBoundingClientRect().width));
    const cardW = (await card.boundingBox())!.width;
    expect(widths.length).toBeGreaterThan(1);
    for (const w of widths) expect(w, `${id}：說明寬 ${w} / 卡片 ${cardW}`).toBeGreaterThan(cardW * 0.45);
  }
  await page.getByTestId("ss-change-impact").screenshot({ path: "test-results/ss-change-impact.png" });
});

test("系統匯出：統計中有提示；按鈕不能按時寫出原因", async ({ page }) => {
  await login(page);
  // 把統計的回應拖慢，才看得到「統計中」
  await page.route("**/api/v1/system/transfer/schema*", async (route) => {
    await new Promise((r) => setTimeout(r, 1500));
    await route.continue();
  });
  await page.goto("/system-transfer");
  await expect(page.getByTestId("st-counting")).toBeVisible();
  await expect(page.getByTestId("st-export-why")).toContainText("還在統計");
  await expect(page.getByTestId("st-counting")).toBeHidden({ timeout: 20_000 });
  const why = page.getByTestId("st-export-why");
  await expect(why).toContainText("密碼至少要 8 個字");
  const pw = page.locator("input[type=password]");
  await pw.nth(0).fill("passphrase-1");
  await pw.nth(1).fill("passphrase-2");
  await expect(why).toContainText("兩次輸入的密碼不一樣");
  await pw.nth(1).fill("passphrase-1");
  await expect(why).toBeHidden();
  await expect(page.getByRole("button", { name: "產生匯出檔" })).toBeEnabled();
  await expect(page.getByTestId("st-import-why")).toContainText("請先選擇匯出檔");
});

test("系統匯入：分析途中可以取消，取消後可以再分析", async ({ page }) => {
  await login(page);
  let asked = 0;
  await page.route("**/api/v1/system/transfer/import/analyze", async (route) => {
    asked += 1;
    if (asked === 1) { await new Promise((r) => setTimeout(r, 8000)); await route.abort().catch(() => {}); return; }
    await route.fulfill({ status: 400, json: { detail: { code: "transfer_bad_passphrase", message: "passphrase" } } });
  });
  await page.goto("/system-transfer");
  await page.locator("input[type=file]").setInputFiles({ name: "x.jtipam", mimeType: "application/octet-stream", buffer: Buffer.from("x".repeat(2000)) });
  await page.locator("input[type=password]").last().fill("a-long-passphrase-1");
  await page.getByTestId("st-analyze").click();
  await expect(page.getByTestId("st-analyze-stop")).toBeVisible();
  await page.screenshot({ path: "test-results/st-analyzing.png", fullPage: true });
  await page.getByTestId("st-analyze-stop").click();
  await expect(page.getByTestId("st-analyze-stop")).toHaveCount(0);
  await expect(page.getByTestId("st-analyze")).toBeEnabled();
  await page.getByTestId("st-analyze").click();
  await expect.poll(() => asked).toBe(2);
  await expect(page.getByTestId("st-analyze-stop")).toHaveCount(0);
});

test("系統匯入：中斷的作業不可以說成失敗再給按；沒有報告不可以說成完成", async ({ page }) => {
  await login(page);
  let end: Record<string, unknown> = { status: "failed", error: "interrupted: backend restarted", summary: null };
  await page.route("**/api/v1/system/transfer/import/analyze", (r) => r.fulfill({ json: {
    token: "t1", metadata: { format_version: 1, app_version: "1", schema_version: "1", scope: [], exported_at: null, encrypted: true },
    target_schema_version: "1", counts: { devices: 2 }, central_secrets: 0, warnings: [] } }));
  await page.route("**/api/v1/system/transfer/import/apply", (r) => r.fulfill({ json: { dry_run: false, task_id: "11111111-1111-4111-8111-111111111111" } }));
  await page.route("**/api/v1/tasks/11111111-*", (r) => r.fulfill({ json: { id: "11111111-1111-4111-8111-111111111111", kind: "system.import", progress: 100, ...end } }));
  await page.goto("/system-transfer");
  const run = async () => {
    await page.locator("input[type=file]").setInputFiles({ name: "x.jtipam", mimeType: "application/octet-stream", buffer: Buffer.from("x") });
    await page.locator("input[type=password]").last().fill("a-long-passphrase-1");
    await page.getByTestId("st-analyze").click();
    await page.getByTestId("st-apply").click();
    await page.locator(".n-popconfirm .n-button--primary-type, .n-popconfirm .n-button--error-type").last().click();
  };
  await run();
  await expect(page.getByTestId("st-used")).toContainText("可能已經匯入");
  await expect(page.getByTestId("st-apply")).toBeDisabled();
  await expect(page.locator(".n-data-table")).toHaveCount(0);      // 檔案裡的筆數不可以當成匯入的結果
  await page.screenshot({ path: "test-results/st-interrupted.png", fullPage: true });
  end = { status: "succeeded", error: null, summary: { summary_unavailable: true } };
  await run();
  await expect(page.locator(".n-message").filter({ hasText: "報告存不進資料庫" })).toBeVisible();
  await expect(page.getByTestId("st-apply")).toBeDisabled();
});

test("代理自動驗證 jt-ipam：一列一個設定，開關存得住", async ({ page }) => {
  await login(page);
  await page.goto("/system-settings");
  const card = page.getByTestId("ss-agent-trust");
  await card.scrollIntoViewIfNeeded();
  await expect(card).toContainText("代理自動驗證 jt-ipam");
  await expect(card.locator(".ss-rows")).toHaveCount(1);
  const sw = page.getByTestId("ss-agent-auto-pin");
  await expect(sw).toHaveClass(/n-switch--active/);
  const put = page.waitForResponse((r) => r.url().includes("/system/agent-auto-pin") && r.request().method() === "PUT");
  await sw.click();
  expect((await put).status()).toBe(200);
  await page.reload();
  await page.getByTestId("ss-agent-trust").scrollIntoViewIfNeeded();
  await expect(page.getByTestId("ss-agent-auto-pin")).not.toHaveClass(/n-switch--active/);
  await card.screenshot({ path: "test-results/ss-agent-trust.png" });
  await page.getByTestId("ss-agent-auto-pin").click();               // 還原
  await expect(page.getByTestId("ss-agent-auto-pin")).toHaveClass(/n-switch--active/);
});
