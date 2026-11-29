/**
 * 憑證推送到 NetScaler ADC / WAF（使用者 2026-11-26）：真的推到 NetScaler（CPX 測試靶），從畫面走完整條。
 * 只在有 E2E_NS_URL 時跑（NITRO 的 https 位址，例如 CPX 容器的 https://<容器 IP>:9443）。
 * 測試靶上要先有一張綁在 SSL 虛擬伺服器上的 certkey（E2E_NS_CERTKEY，預設 site）。
 */
import { test, expect, type APIRequestContext, type Page } from "@playwright/test";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const NS_URL = process.env.E2E_NS_URL || "";
const NS_USER = process.env.E2E_NS_USER || "nsroot";
const NS_PASS = process.env.E2E_NS_PASS || "";
const NS_CERTKEY = process.env.E2E_NS_CERTKEY || "site";
test.skip(!ADMIN_PASS || !NS_URL || !NS_PASS, "需要 E2E_ADMIN_PASS、E2E_NS_URL、E2E_NS_PASS（NetScaler 測試靶）");

async function token(request: APIRequestContext): Promise<Record<string, string>> {
  const r = await request.post("/api/v1/auth/login", { data: { username: ADMIN_USER, password: ADMIN_PASS, realm: "local" } });
  return { Authorization: `Bearer ${(await r.json()).access_token}` };
}

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(ADMIN_USER);
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

test("NetScaler：讀出設備上的 certkey、推上去、連到綁定的虛擬伺服器確認", async ({ page, request }) => {
  test.setTimeout(180_000);
  const H = await token(request);
  const tag = `ns${Date.now().toString(36)}`;
  const cert = await (await request.post("/api/v1/certificates", { headers: H, data: { name: `${tag}-cert`, description: "e2e" } })).json();
  await request.post(`/api/v1/certificates/${cert.id}/self-signed`, { headers: H,
    data: { common_name: "adc.example.net", sans: ["adc.example.net"], days: 30 } });

  await login(page);
  await page.goto("/certificates");
  await page.locator(".n-tabs-tab", { hasText: "推送到設備" }).click();
  await page.getByTestId("certpush-new").click();
  const modal = page.locator(".n-modal").last();
  await page.getByTestId("certpush-name").locator("input").fill(`${tag}-adc`);
  await page.getByTestId("certpush-cert").click();
  await page.getByTestId("certpush-cert").locator("input").fill(tag);       // 憑證很多：先打字篩選
  await page.locator(".n-base-select-option", { hasText: `${tag}-cert` }).click();
  await page.getByTestId("certpush-kind").click();
  await page.locator(".n-base-select-option", { hasText: "NetScaler" }).click();
  await expect(modal).toContainText("NITRO 帳號");
  await page.getByTestId("certpush-url").locator("input").fill(NS_URL);
  await modal.locator(".n-form-item", { hasText: "驗證設備的 HTTPS 憑證" }).locator(".n-switch").click();  // CPX 是自簽憑證
  await page.getByTestId("certpush-key").locator("input").fill(NS_USER);
  await page.getByTestId("certpush-secret").locator("input").fill(NS_PASS);
  await page.getByTestId("certpush-ns-load").click();
  await page.getByTestId("certpush-ns-certkey").click();
  const opt = page.locator(".n-base-select-option", { hasText: NS_CERTKEY }).first();
  await expect(opt).toContainText("已綁定虛擬伺服器");
  await opt.click();
  await modal.screenshot({ path: "test-results/certpush-netscaler-form.png" });
  const created = page.waitForResponse((r) => r.url().endsWith("/api/v1/cert-push-targets") && r.request().method() === "POST");
  await page.getByTestId("certpush-save").click();
  expect((await created).status()).toBe(201);

  const row = page.getByTestId("certpush-table").locator("tr", { hasText: `${tag}-adc` });
  await row.getByRole("button", { name: "立即推送" }).click();
  await expect(row).toContainText("已推送並確認", { timeout: 120_000 });
  // 推送是背景作業：右下的背景作業面板列出每一步（它會蓋住狀態欄，所以直接看面板）
  await expect(page.getByText("替換憑證內容").first()).toBeVisible();
  await expect(page.getByText(/連過去確認.*lb-ssl|lb-ssl.*presents/).first()).toBeVisible();
  await page.screenshot({ path: "test-results/certpush-netscaler-steps.png" });

  // 收拾：刪掉目標（設備上那張 certkey 的內容留著，下一次跑會再推一版新的）
  const list = await (await request.get("/api/v1/cert-push-targets", { headers: H })).json();
  const t = list.items.find((x: any) => x.name === `${tag}-adc`);
  if (t) await request.delete(`/api/v1/cert-push-targets/${t.id}`, { headers: H });
});
