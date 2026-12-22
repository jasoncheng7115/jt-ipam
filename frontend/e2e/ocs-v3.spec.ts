/**
 * OCS 3.x（客戶 2026-12-22：裝了 3.1.0 只得到 404，而且那串錯誤不換行、超出表格）。
 * 1. 「OCS 版本」選 3.x：不顯示時區、多出網頁介面網址、沒填帳號密碼不給存；存進去的就是選的。
 * 2. 最後錯誤很長時要換行，不超出那一格。
 * 給 E2E_OCS3_URL（scripts/ocs-test-target/run.sh 印的位址）時再對真的 3.1.0 測「設成 2.x」的提示。
 */
import { test, expect, type APIRequestContext, type Page } from "@playwright/test";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const API = process.env.E2E_API_URL || "http://127.0.0.1:8010";
const OCS3 = process.env.E2E_OCS3_URL || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

async function headers(request: APIRequestContext) {
  const r = await request.post(`${API}/api/v1/auth/login`, { data: { username: ADMIN_USER, password: ADMIN_PASS } });
  return { Authorization: `Bearer ${(await r.json()).access_token}` };
}
async function open(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(ADMIN_USER);
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: /登入/ }).click();
  await page.waitForURL((u: URL) => !u.pathname.includes("/login"));
  await page.goto("/ocs");
}

test("選 OCS 3.x：欄位跟著換，沒有帳號密碼不給存", async ({ page, request }) => {
  const h = await headers(request);
  const name = `e2e-ocs3-${Date.now().toString(36)}`;
  await open(page);
  await page.getByRole("button", { name: "新增 OCS" }).click();
  const dlg = page.locator(".n-modal");
  await expect(dlg.getByTestId("ocs-timezone")).toBeVisible();
  await expect(dlg.getByTestId("ocs-web-url")).toHaveCount(0);
  await dlg.getByTestId("ocs-family").click();
  await page.locator(".n-base-select-option", { hasText: "3.x" }).click();
  await expect(dlg.getByTestId("ocs-timezone")).toHaveCount(0);
  await expect(dlg).toContainText("8081");
  await dlg.getByTestId("ocs-name").locator("input").fill(name);
  await dlg.getByTestId("ocs-base-url").locator("input").fill("https://192.0.2.31:8081");
  await dlg.getByTestId("ocs-web-url").locator("input").fill("https://ocs.example.test");
  await dlg.getByRole("button", { name: /儲存/ }).click();
  await expect(page.getByText("OCS 3.x 要填帳號與密碼").first()).toBeVisible();
  await dlg.getByTestId("ocs-username").locator("input").fill("reader");
  await dlg.getByTestId("ocs-password").locator("input").fill("Test-Only-1!");
  await dlg.getByRole("button", { name: /儲存/ }).click();
  await expect(page.locator(".n-data-table-tr", { hasText: name })).toBeVisible({ timeout: 10_000 });
  const items = (await (await request.get(`${API}/api/v1/ocs`, { headers: h })).json()).items;
  const row = items.find((s: any) => s.name === name);
  try {
    expect(row.api_family).toBe("v3");
    expect(row.web_url).toBe("https://ocs.example.test");
  } finally {
    if (row) await request.delete(`${API}/api/v1/ocs/${row.id}`, { headers: h });
  }
});

test("最後錯誤很長時會換行，不超出那一格", async ({ page, request }) => {
  const h = await headers(request);
  const name = `e2e-ocs3-err-${Date.now().toString(36)}`;
  const s = await (await request.post(`${API}/api/v1/ocs`, {
    headers: h, data: { name, base_url: "http://192.0.2.31:8081", api_family: "v2", verify_tls: true },
  })).json();
  try {
    // 最後錯誤由排程同步寫入，這裡直接放進清單的回應：要看的是畫面怎麼呈現
    const url = "http://192.0.2.31:8081/ocsapi/v1/computers?limit=200&start=0";
    await page.route(/\/api\/v1\/ocs(\?.*)?$/, async (route) => {
      if (route.request().method() !== "GET") return route.continue();
      const res = await route.fetch(); const body = await res.json();
      for (const x of body.items) if (x.id === s.id) x.last_error = `Client error '404 Not Found' for url '${url}' `
        + `For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/404 ${"x".repeat(120)}`;
      return route.fulfill({ response: res, json: body });
    });
    await open(page);
    const tag = page.locator(".n-data-table-tr", { hasText: name }).getByTestId("ocs-last-error").first();
    await expect(tag).toContainText("404 Not Found");
    const over = await tag.evaluate((el) => {
      const td = el.closest("td")!.getBoundingClientRect(); const b = el.getBoundingClientRect();
      const act = el.closest("tr")!.querySelector("td:last-child")!.getBoundingClientRect();
      return { hidden: b.right - act.left, right: b.right - td.right, inner: el.scrollWidth - el.clientWidth, h: b.height };
    });
    expect(over.right).toBeLessThanOrEqual(0.5);
    expect(over.hidden).toBeLessThanOrEqual(0.5); // 不可以被固定在右側的操作欄蓋住
    expect(over.inner).toBeLessThanOrEqual(1);
    expect(over.h).toBeGreaterThan(30);
    if (process.env.E2E_SHOT) await page.screenshot({ path: `${process.env.E2E_SHOT}/ocs3-error.png` });
  } finally {
    await request.delete(`${API}/api/v1/ocs/${s.id}`, { headers: h });
  }
});

test("對真的 OCS 3.x：設成 2.x 時按測試會講明，設成 3.x 測得過", async ({ page, request }) => {
  test.skip(!OCS3, "需要 E2E_OCS3_URL（scripts/ocs-test-target/run.sh）");
  const h = await headers(request);
  for (const fam of ["v2", "v3"]) {
    const name = `e2e-ocs3-${fam}-${Date.now().toString(36)}`;
    const s = await (await request.post(`${API}/api/v1/ocs`, {
      headers: h, data: { name, base_url: OCS3, api_family: fam, verify_tls: true,
        ...(fam === "v3" ? { api_username: "t-reader", api_password: "Test-Only-1!" } : {}) },
    })).json();
    try {
      await open(page);
      await page.locator(".n-data-table-tr", { hasText: name }).getByRole("button").nth(1).click();
      if (fam === "v2") await expect(page.getByText("這是 OCS 3.x").first()).toBeVisible({ timeout: 15_000 });
      else await expect(page.getByText("OCS 的帳號密碼會不加密送出").first()).toBeVisible({ timeout: 15_000 });
      if (process.env.E2E_SHOT) await page.screenshot({ path: `${process.env.E2E_SHOT}/ocs3-test-${fam}.png` });
    } finally {
      await request.delete(`${API}/api/v1/ocs/${s.id}`, { headers: h });
    }
  }
});
