/**
 * DrayTek Vigor 與 VigorACS（Beta，依原廠文件實作）。手邊沒有實機與 ACS，對模擬測試靶跑：
 *   backend/.venv/bin/python scripts/draytek-test-target/fake_vigor.py --ssh-port 2722 --acs-port 8799 --password <密碼>
 *   E2E_DRAYTEK_HOST=127.0.0.1 E2E_DRAYTEK_PORT=2722 E2E_DRAYTEK_USER=admin E2E_DRAYTEK_PASS=<密碼>
 *   E2E_DRAYTEK_ACS_URL=http://127.0.0.1:8799
 * 模擬靶的回應就是手冊與 FAQ 的範例，驗的是 jt-ipam 自己的流程：警語確認、主機金鑰取得與核對、
 * 逐資料集狀態、站對站 VPN 通道、ACS 清冊。被測後端的 OUTBOUND_ALLOW_CIDRS 要放行測試靶。沒給就跳過。
 */
import { test, expect, type APIRequestContext, type Page } from "@playwright/test";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const HOST = process.env.E2E_DRAYTEK_HOST || "";
const PORT = process.env.E2E_DRAYTEK_PORT || "22";
const USER = process.env.E2E_DRAYTEK_USER || "admin";
const PASS = process.env.E2E_DRAYTEK_PASS || "";
const ACS_URL = process.env.E2E_DRAYTEK_ACS_URL || "";

async function token(request: APIRequestContext): Promise<Record<string, string>> {
  const r = await request.post("/api/v1/auth/login", { data: { username: ADMIN_USER, password: ADMIN_PASS, realm: "local" } });
  expect(r.ok()).toBeTruthy();
  return { Authorization: `Bearer ${(await r.json()).access_token}` };
}

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(ADMIN_USER);
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

async function waitSynced(page: Page, row: ReturnType<Page["locator"]>) {
  await expect.poll(async () => {
    await page.getByRole("button", { name: /重新整理/ }).first().click();
    return row.innerText();
  }, { timeout: 120_000 }).toMatch(/\d{4}-\d{2}-\d{2}/);
}

test("DrayTek router: warning ack, host key check, test, sync, VLAN and VPN", async ({ page, request }) => {
  test.skip(!HOST || !PASS, "E2E_DRAYTEK_HOST / E2E_DRAYTEK_PASS not set");
  test.setTimeout(240_000);
  const H = await token(request);
  const tag = `draytek-e2e-${Date.now().toString(36)}`;
  try {
    await login(page);
    await page.goto("/draytek");
    await expect(page.getByTestId("draytek-beta-note")).toBeVisible();
    await page.getByTestId("draytek-create").click();
    await page.getByTestId("draytek-name").locator("input").fill(tag);
    await page.getByTestId("draytek-host").locator("input").fill(HOST);
    await page.locator(".n-modal .n-input-number input").first().fill(PORT);
    await page.getByTestId("draytek-username").locator("input").fill(USER);
    await page.getByTestId("draytek-password").locator("input").fill(PASS);

    // 沒勾警語不能存
    await page.getByTestId("draytek-save").click();
    await expect(page.locator(".n-message")).toContainText("SSH 帳號注意事項");

    // 取得主機金鑰 → 指紋顯示出來，沒勾核對也不能存
    await page.getByTestId("draytek-fetch-key").click();
    const fetched = page.getByTestId("draytek-fetched-key");
    await expect(fetched).toContainText("SHA256:", { timeout: 30_000 });
    await page.getByTestId("draytek-ack").click();
    await page.getByTestId("draytek-save").click();
    await expect(page.locator(".n-message").last()).toContainText("核對");
    await page.getByTestId("draytek-key-confirm").click();
    await page.locator(".n-modal").last().screenshot({ path: "test-results/draytek-form.png" });
    await page.getByTestId("draytek-save").click();

    const row = page.getByTestId("draytek-list").locator("tr", { hasText: tag });
    await expect(row).toBeVisible();
    await expect(row).toContainText("SHA256:");
    await expect(row).toContainText("可以採集");

    await row.getByTestId("draytek-test").click();
    const diag = page.getByTestId("draytek-diag");
    // 手冊沒有 port status 的範例 → 那一項是「格式未知」，其餘讀得到
    await expect(diag).toContainText(/9 項中有 8 項可讀取/, { timeout: 60_000 });
    await expect(diag).toContainText("格式未知");
    await diag.screenshot({ path: "test-results/draytek-diag.png" });
    await page.keyboard.press("Escape");

    await row.getByTestId("draytek-sync").click();
    await waitSynced(page, row);
    await expect(row).toContainText("Vigor2927");
    await expect(row).toContainText("連接埠 · 格式未知");
    await page.screenshot({ path: "test-results/draytek-routers.png" });

    await page.locator(".n-tabs-tab").filter({ hasText: "VLAN" }).click();
    const pick = page.locator(".n-tabs-pane-wrapper .n-select").first();
    if (await pick.count() && await pick.isVisible()) {
      await pick.click();
      await page.locator(".n-base-select-option", { hasText: tag }).click();
    }
    await expect(page.getByTestId("draytek-vlans").locator("tbody tr.n-data-table-tr").first()).toBeVisible({ timeout: 15_000 });
    await page.screenshot({ path: "test-results/draytek-vlans.png" });

    // 站對站：LAN-to-LAN 設定檔 1 → VPN 通道（名稱 路由器/l2l/1）；帳密與預先共用金鑰不會出現在任何地方
    const vpn = await (await request.get("/api/v1/vpn-tunnels", { headers: H, params: { page_size: 500 } })).json();
    const tunnel = (vpn.items ?? []).find((x: any) => x.name === `${tag}/l2l/1`);
    expect(tunnel).toBeTruthy();
    expect(JSON.stringify(vpn)).not.toContain("test-psk");
    const nat = await (await request.get("/api/v1/nat", { headers: H, params: { source_kind: "draytek", page_size: 500 } })).json();
    expect((nat.items ?? []).length).toBeGreaterThan(0);
  } finally {
    const list = await (await request.get("/api/v1/draytek", { headers: H })).json();
    for (const it of (list.items ?? []).filter((x: any) => x.name === tag)) {
      await request.delete(`/api/v1/draytek/${it.id}`, { headers: H });
    }
  }
});

test("VigorACS: create, test, sync and the device inventory", async ({ page, request }) => {
  test.skip(!ACS_URL || !PASS, "E2E_DRAYTEK_ACS_URL / E2E_DRAYTEK_PASS not set");
  test.setTimeout(180_000);
  const H = await token(request);
  const tag = `acs-e2e-${Date.now().toString(36)}`;
  try {
    await login(page);
    await page.goto("/draytek?tab=acs");
    await page.getByTestId("draytek-acs-create").click();
    await page.getByTestId("draytek-acs-name").locator("input").fill(tag);
    await page.getByTestId("draytek-acs-url").locator("input").fill(ACS_URL);
    await page.getByTestId("draytek-acs-username").locator("input").fill(USER);
    await page.getByTestId("draytek-acs-password").locator("input").fill(PASS);
    await page.getByTestId("draytek-acs-save").click();
    const row = page.getByTestId("draytek-acs-list").locator("tr", { hasText: tag });
    await expect(row).toBeVisible();

    await row.getByTestId("draytek-acs-test").click();
    await expect(page.getByTestId("draytek-diag")).toContainText(/2 項中有 2 項可讀取/, { timeout: 30_000 });
    await page.keyboard.press("Escape");
    await row.getByTestId("draytek-acs-sync").click();
    await waitSynced(page, row);

    await page.locator(".n-tabs-tab").filter({ hasText: "ACS 裝置" }).click();
    const pick = page.locator(".n-tabs-pane-wrapper .n-select").last();
    if (await pick.count() && await pick.isVisible()) {
      await pick.click();
      await page.locator(".n-base-select-option", { hasText: tag }).click();
    }
    const devices = page.getByTestId("draytek-acs-devices");
    await expect(devices).toContainText("不在離線清單", { timeout: 15_000 });
    await expect(devices).toContainText("離線");
    await page.screenshot({ path: "test-results/draytek-acs-devices.png" });
  } finally {
    const list = await (await request.get("/api/v1/draytek/acs", { headers: H })).json();
    for (const it of (list.items ?? []).filter((x: any) => x.name === tag)) {
      await request.delete(`/api/v1/draytek/acs/${it.id}`, { headers: H });
    }
  }
});
