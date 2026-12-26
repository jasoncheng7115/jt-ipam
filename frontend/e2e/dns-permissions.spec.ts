/**
 * DNS 逐台、逐網域授權（使用者 2026-12-24：「有 cf 整合，能不能設定那些人只能看那些整合的」）。
 *
 * 管理員在權限指派把「一個網域」給臨時帳號；那個帳號登入後選單有「DNS 記錄」，只看得到那個網域，沒有 NAT 與防火牆。
 * 資料由 seed_dnsperm.py 準備：cf-e2e-1（perm-a、perm-b）與 cf-e2e-2（perm-c）。
 */
import crypto from "node:crypto";
import { test, expect, type Page } from "@playwright/test";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(400_000);
test.use({ actionTimeout: 45_000 });

async function login(page: Page, username: string, password: string) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(username);
  await page.getByPlaceholder(/密碼|Password/).fill(password);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}

test("只授權一個網域的帳號：看得到那個網域，看不到別的網域、Tunnel 與防火牆", async ({ browser, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: ADMIN_USER, password: ADMIN_PASS, realm: "local" } });
  const h = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const zones = (await (await request.get("/api/v1/dns/zones?q=perm-a", { headers: h })).json()).items;
  test.skip(!zones.length, "沒有 seed_dnsperm.py 的資料");
  const username = `e2e-dns-${Date.now().toString(36)}`;
  const password = `Tmp-${crypto.randomBytes(9).toString("base64url")}`;
  const u = await request.post("/api/v1/users", { headers: h, data: { username, email: "", password, is_admin: false } });
  expect(u.status(), await u.text()).toBe(201);
  const userId = (await u.json()).id;
  try {
    // 管理員：從畫面給授權
    const admin = await (await browser.newContext()).newPage();
    await login(admin, ADMIN_USER, ADMIN_PASS);
    await admin.goto(`/permissions?pid=${userId}`);
    await admin.getByText("進階：物件層級授權").click();
    const form = admin.locator(".n-drawer .n-collapse-item");
    await admin.getByTestId("perm-type").click();
    await admin.locator(".n-base-select-option", { hasText: "全域資料" }).click();
    await expect(form.locator(".n-switch--disabled").first()).toBeVisible();      // 只能給全部
    await admin.getByTestId("perm-type").click();
    await admin.locator(".n-base-select-option", { hasText: "DNS 網域" }).click();
    await form.locator(".n-switch").first().click();
    await form.locator(".n-base-selection", { hasText: "選擇物件" }).click();
    await admin.keyboard.type("perm-a");
    await admin.locator(".n-base-select-option", { hasText: "perm-a.example (cf-e2e-1)" }).click();
    await admin.keyboard.press("Escape");
    await form.getByRole("button", { name: "新增" }).click();
    await expect(form.locator(".n-data-table")).toContainText("perm-a.example (cf-e2e-1)");
    await admin.screenshot({ path: "test-results/dns-perm-admin.png" });

    // 那個帳號
    const page = await (await browser.newContext()).newPage();
    await login(page, username, password);
    const menu = page.locator(".n-menu").first();
    await expect(menu.getByText("DNS 記錄")).toBeVisible({ timeout: 30_000 });
    await expect(menu.getByText("進階", { exact: true })).toHaveCount(0);
    await menu.getByText("DNS 記錄").click();
    await expect(page.locator(".n-data-table").first()).toContainText("www.perm-a.example", { timeout: 30_000 });
    await expect(page.locator("body")).not.toContainText("perm-b.example");
    await expect(page.locator("body")).not.toContainText("perm-c.example");
    const tabs = page.getByTestId("dns-tabs");
    await expect(tabs.getByText(/加密與憑證 \(1\)/)).toBeVisible();
    await expect(tabs.getByText(/Cloudflare Tunnel/)).toHaveCount(0);
    await page.screenshot({ path: "test-results/dns-perm-records.png" });
    await tabs.getByText(/加密與憑證/).click();
    await expect(tabs).toContainText("perm-a.example");
    await page.screenshot({ path: "test-results/dns-perm-zones.png" });

    // 換成整個 Cloudflare 帳號：兩個網域與 Tunnel 都有，另一個帳號的沒有
    const server = zones[0].server_id;
    expect((await request.post("/api/v1/system/permissions", { headers: h, data: {
      object_type: "dns_server", object_id: server, principal_type: "user", principal_id: userId, level: "read" } })).ok()).toBeTruthy();
    await page.reload();
    await expect(tabs.getByText("Cloudflare Tunnel (1)")).toBeVisible({ timeout: 30_000 });
    await tabs.getByText("Cloudflare Tunnel (1)").click();
    await expect(tabs).toContainText("tun-cf-e2e-1");
    await expect(page.locator("body")).not.toContainText("tun-cf-e2e-2");
    await page.screenshot({ path: "test-results/dns-perm-tunnels.png" });
  } finally {
    await request.delete(`/api/v1/users/${userId}`, { headers: h });
  }
});
