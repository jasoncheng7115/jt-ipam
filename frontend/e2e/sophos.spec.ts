/**
 * Sophos Firewall（SFOS XML API 唯讀，使用者 2026-11-28）。兩種跑法：
 *   - 模擬伺服器：`cd backend && .venv/bin/python -m tests.sophos_mock` 印出網址，被測後端要設
 *     OUTBOUND_ALLOW_CIDRS=127.0.0.1/32；E2E_SOPHOS_URL=<印出的網址> E2E_SOPHOS_USER=api-ro E2E_SOPHOS_PASS=sophos-pass-1
 *   - 實機：E2E_SOPHOS_URL=https://<防火牆>:4444 E2E_SOPHOS_USER/PASS=<唯讀管理員>（自簽憑證設 E2E_SOPHOS_INSECURE=1）
 * 沒給就跳過（其餘行為由後端測試涵蓋）。
 */
import { test, expect, type APIRequestContext, type Page } from "@playwright/test";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const URL = process.env.E2E_SOPHOS_URL || "";
const USER = process.env.E2E_SOPHOS_USER || "";
const PASS = process.env.E2E_SOPHOS_PASS || "";
const INSECURE = process.env.E2E_SOPHOS_INSECURE === "1";
test.skip(!ADMIN_PASS || !URL || !USER || !PASS, "需要 E2E_ADMIN_PASS、E2E_SOPHOS_URL、E2E_SOPHOS_USER、E2E_SOPHOS_PASS");

const TAG = `sophos-e2e-${Date.now().toString(36)}`;

async function token(request: APIRequestContext): Promise<string> {
  const r = await request.post("/api/v1/auth/login", { data: { username: ADMIN_USER, password: ADMIN_PASS, realm: "local" } });
  expect(r.ok()).toBeTruthy();
  return (await r.json()).access_token;
}

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(ADMIN_USER);
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

test("Sophos：新增、測試逐項回報、立即同步、規則與主機物件頁籤有資料", async ({ page, request }) => {
  test.setTimeout(180_000);
  const auth = { Authorization: `Bearer ${await token(request)}` };
  await login(page);
  await page.goto("/sophos");
  await expect(page.locator(".n-card-header")).toContainText("Sophos Firewall");
  await page.getByTestId("sophos-create").click();
  const modal = page.locator(".n-modal").last();
  await expect(modal).toContainText("Allowed IP address");
  await page.getByTestId("sophos-name").locator("input").fill(TAG);
  await page.getByTestId("sophos-url").locator("input").fill(URL);
  await page.getByTestId("sophos-username").locator("input").fill(USER);
  // 沒填密碼存不了
  await page.getByTestId("sophos-save").click();
  await expect(page.locator(".n-message")).toContainText("請填寫密碼");
  await page.getByTestId("sophos-password").locator("input").fill(PASS);
  if (INSECURE) await modal.locator(".n-form-item", { hasText: /驗證 TLS|驗證伺服器憑證/ }).locator(".n-switch").click();
  await modal.screenshot({ path: "test-results/sophos-form.png" });
  await page.getByTestId("sophos-save").click();
  const row = page.getByTestId("sophos-list").locator("tr", { hasText: TAG });
  await expect(row).toBeVisible();

  await row.getByTestId("sophos-test").click();
  const diag = page.getByTestId("sophos-diag");
  await expect(diag).toContainText("防火牆規則", { timeout: 60_000 });
  await expect(diag).toContainText(/\d+ 項中有 \d+ 項可讀取/);
  await page.locator(".n-modal").last().screenshot({ path: "test-results/sophos-diag.png" });
  await page.keyboard.press("Escape");

  await row.getByTestId("sophos-sync").click();
  await expect.poll(async () => {
    await page.getByRole("button", { name: /重新整理/ }).first().click();
    return row.innerText();
  }, { timeout: 120_000 }).toMatch(/\d{4}-\d{2}-\d{2}/);

  const pick = async () => {
    const sel = page.locator(".n-tabs-pane-wrapper .n-select").first();
    if (await sel.count() && await sel.isVisible()) {
      await sel.click();
      await page.locator(".n-base-select-option", { hasText: TAG }).click();
    }
  };
  await page.locator(".n-tabs-tab").filter({ hasText: "防火牆規則" }).click();
  await pick();
  const rules = page.getByTestId("sophos-rules");
  await expect(rules.locator("tbody tr").first()).toBeVisible({ timeout: 15_000 });
  const total = await rules.locator("tbody tr.n-data-table-tr").count();
  await page.getByTestId("sophos-search-rules").locator("input").fill("zz-no-such-rule-zz");
  await expect(rules.locator("tbody tr.n-data-table-tr")).toHaveCount(0);
  await page.getByTestId("sophos-search-rules").locator("input").fill("");
  await expect(rules.locator("tbody tr.n-data-table-tr")).toHaveCount(total);
  await page.screenshot({ path: "test-results/sophos-rules.png" });

  await page.locator(".n-tabs-tab").filter({ hasText: "主機物件" }).click();
  await expect(page.getByTestId("sophos-hosts").locator("tbody tr").first()).toBeVisible({ timeout: 15_000 });

  // 從 IP 頁的防火牆反查點進來：?tab=rules&fw=…&focus=<規則 id> 只顯示那一筆
  const list = await (await request.get("/api/v1/sophos", { headers: auth })).json();
  const fw = list.items.find((x: any) => x.name === TAG);
  const ruleList = (await (await request.get(`/api/v1/sophos/${fw.id}/rules`, { headers: auth })).json()).items;
  await page.goto(`/sophos?tab=rules&fw=${fw.id}&focus=${ruleList[0].id}`);
  await expect(page.getByTestId("sophos-rules").locator("tbody tr.n-data-table-tr")).toHaveCount(1, { timeout: 15_000 });
  await expect(page.getByTestId("sophos-rules")).toContainText(ruleList[0].name);
  await page.goto(`/sophos?tab=hosts&fw=${fw.id}&focus=web1`);
  await expect(page.getByTestId("sophos-hosts").locator("tbody tr.n-data-table-tr")).toHaveCount(1, { timeout: 15_000 });

  // 收拾
  if (fw) await request.delete(`/api/v1/sophos/${fw.id}`, { headers: auth });
});
