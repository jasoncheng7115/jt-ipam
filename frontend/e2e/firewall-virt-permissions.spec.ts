/**
 * 防火牆逐台、虛擬化平台逐個叢集授權（使用者 2026-12-25）。
 *
 * 管理員在權限指派把「一台防火牆」與「一個叢集」給臨時帳號；那個帳號的選單只有看得到的頁面，內容也只有那一台、那一個叢集。
 * 資料由 seed_fwperm.py 準備：fw-e2e-1、fw-e2e-2（各有政策、NAT、VPN）、pf-e2e，叢集 pve-e2e、esx-e2e。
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

test("只授權一台防火牆與一個叢集的帳號：選單與各頁只有那一台、那一個", async ({ browser, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: ADMIN_USER, password: ADMIN_PASS, realm: "local" } });
  const h = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const list = (await (await request.get("/api/v1/system/permissions/firewalls", { headers: h })).json()).items;
  test.skip(!list.some((f: { name: string }) => f.name === "fw-e2e-1"), "沒有 seed_fwperm.py 的資料");
  const username = `e2e-fw-${Date.now().toString(36)}`;
  const password = `Tmp-${crypto.randomBytes(9).toString("base64url")}`;
  const u = await request.post("/api/v1/users", { headers: h, data: { username, email: "", password, is_admin: false } });
  expect(u.status(), await u.text()).toBe(201);
  const userId = (await u.json()).id;
  try {
    const admin = await (await browser.newContext()).newPage();
    await login(admin, ADMIN_USER, ADMIN_PASS);
    await admin.goto(`/permissions?pid=${userId}`);
    await admin.getByText("進階：物件層級授權").click();
    const form = admin.locator(".n-drawer .n-collapse-item");
    async function grant(type: string, search: string, label: string, first: boolean) {
      await admin.getByTestId("perm-type").click();
      await admin.locator(".n-base-select-option", { hasText: type }).click();
      if (first) await form.locator(".n-switch").first().click();       // 全部 → 指定
      await form.locator(".n-base-selection", { hasText: "選擇物件" }).click();
      await admin.keyboard.type(search);
      await admin.locator(".n-base-select-option", { hasText: label }).click();
      await admin.keyboard.press("Escape");
      await form.getByRole("button", { name: "新增" }).click();
      await expect(form.locator(".n-data-table")).toContainText(label);
    }
    await grant("防火牆與路由器", "fw-e2e-1", "fw-e2e-1 (FortiGate)", true);
    await grant("虛擬化平台", "pve-e2e", "pve-e2e (proxmox)", false);
    await admin.screenshot({ path: "test-results/fwperm-admin.png" });

    const page = await (await browser.newContext()).newPage();
    const failed: string[] = [];
    page.on("response", (x) => { if (x.status() >= 400 && x.url().includes("/api/v1/")) failed.push(`${x.status()} ${x.url()}`); });
    await login(page, username, password);
    const menu = page.locator(".n-menu").first();
    await expect(menu.getByText(/FortiGate/)).toBeVisible({ timeout: 30_000 });
    await expect(menu.getByText(/pfSense/)).toHaveCount(0);
    await expect(menu.getByText(/OPNsense/)).toHaveCount(0);
    await expect(menu.getByText(/VMware/)).toHaveCount(0);
    await expect(menu.getByText("DNS 記錄")).toHaveCount(0);
    await expect(menu.getByText("進階", { exact: true })).toHaveCount(0);
    await page.screenshot({ path: "test-results/fwperm-menu.png" });

    await menu.getByText(/FortiGate/).click();
    await expect(page.locator("body")).toContainText("policy-fw-e2e-1", { timeout: 30_000 });
    await expect(page.locator("body")).not.toContainText("fw-e2e-2");
    await page.screenshot({ path: "test-results/fwperm-fortigate.png" });

    await menu.getByText("NAT 規則", { exact: true }).click();
    await expect(page.locator("body")).toContainText("nat-fw-e2e-1", { timeout: 30_000 });
    await expect(page.locator("body")).not.toContainText("nat-fw-e2e-2");
    await expect(page.locator("body")).not.toContainText("nat-manual-e2e");
    await expect(page.locator(".n-data-table .n-button--error-type")).toHaveCount(0);   // 唯讀帳號沒有刪除
    await page.screenshot({ path: "test-results/fwperm-nat.png" });

    await page.goto("/vpn");
    await expect(page.locator("body")).toContainText("vpn-fw-e2e-1", { timeout: 30_000 });
    await expect(page.locator("body")).not.toContainText("vpn-fw-e2e-2");
    await page.screenshot({ path: "test-results/fwperm-vpn.png" });
    await page.getByText("vpn-fw-e2e-1").first().click();
    await expect(page.getByTestId("vpn-name")).toHaveText("vpn-fw-e2e-1");
    await expect(page.getByTestId("vpn-contacts")).toHaveCount(0);
    await expect(page.getByTestId("vpn-carriers")).toHaveCount(0);

    await page.goto("/virt");
    await expect(page.locator(".n-data-table").first()).toContainText("pve-e2e", { timeout: 30_000 });
    await expect(page.locator("body")).not.toContainText("esx-e2e");
    await page.screenshot({ path: "test-results/fwperm-virt.png" });
    expect(failed, "這個帳號走過的頁面不應該有被拒絕的請求").toEqual([]);
  } finally {
    await request.delete(`/api/v1/users/${userId}`, { headers: h });
  }
});
