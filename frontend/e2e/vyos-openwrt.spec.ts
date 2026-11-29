/**
 * VyOS 與 OpenWrt（使用者 2026-11-29「先做 vyOS, OpenWrt」），對真的路由器跑：
 *   - VyOS：E2E_VYOS_URL=https://<router> E2E_VYOS_KEY=<API 金鑰>
 *   - OpenWrt：E2E_OPENWRT_URL=http(s)://<router> E2E_OPENWRT_USER=<帳號> E2E_OPENWRT_PASS=<密碼>
 * 測試靶的做法見 scripts/router-test-targets/README.md（開發機上的容器）。被測後端的 OUTBOUND_ALLOW_CIDRS 要放行它們。
 * 沒給就跳過那一個（其餘行為由後端測試涵蓋）。
 */
import { test, expect, type APIRequestContext, type Page } from "@playwright/test";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const VY_URL = process.env.E2E_VYOS_URL || "";
const VY_KEY = process.env.E2E_VYOS_KEY || "";
const OW_URL = process.env.E2E_OPENWRT_URL || "";
const OW_USER = process.env.E2E_OPENWRT_USER || "";
const OW_PASS = process.env.E2E_OPENWRT_PASS || "";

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

/** 新增、測試（每一項都讀得到）、立即同步、看規則與第二個頁籤；最後（失敗也一樣）刪掉 */
async function runFlow(page: Page, request: APIRequestContext, kind: "vyos" | "openwrt",
                       fill: () => Promise<void>, secondTab: string, secondId: string) {
  const H = await token(request);
  const tag = `${kind}-e2e-${Date.now().toString(36)}`;
  // 失敗也要刪：留下的路由器會在別的測試（防火牆物件比對、IP 頁）多出列
  try {
    await login(page);
    await page.goto(`/${kind}`);
    await page.getByTestId(`${kind}-create`).click();
    await page.getByTestId(`${kind}-name`).locator("input").fill(tag);
    await fill();
    await page.locator(".n-modal").last().screenshot({ path: `test-results/${kind}-form.png` });
    await page.getByTestId(`${kind}-save`).click();
    const row = page.getByTestId(`${kind}-list`).locator("tr", { hasText: tag });
    await expect(row).toBeVisible();

    await row.getByTestId(`${kind}-test`).click();
    const diag = page.getByTestId(`${kind}-diag`);
    await expect(diag).toContainText(/(\d+) 項中有 \1 項可讀取/, { timeout: 60_000 });
    await diag.screenshot({ path: `test-results/${kind}-diag.png` });
    await page.keyboard.press("Escape");

    await row.getByTestId(`${kind}-sync`).click();
    await expect.poll(async () => {
      await page.getByRole("button", { name: /重新整理/ }).first().click();
      return row.innerText();
    }, { timeout: 120_000 }).toMatch(/\d{4}-\d{2}-\d{2}/);
    await expect(row).not.toContainText("部分區段失敗");

    const pick = async () => {
      const sel = page.locator(".n-tabs-pane-wrapper .n-select").first();
      if (await sel.count() && await sel.isVisible()) {
        await sel.click();
        await page.locator(".n-base-select-option", { hasText: tag }).click();
      }
    };
    await page.locator(".n-tabs-tab").filter({ hasText: "防火牆規則" }).click();
    await pick();
    await expect(page.getByTestId(`${kind}-rules`).locator("tbody tr.n-data-table-tr").first()).toBeVisible({ timeout: 15_000 });
    await page.screenshot({ path: `test-results/${kind}-rules.png` });
    await page.locator(".n-tabs-tab").filter({ hasText: secondTab }).click();
    await expect(page.getByTestId(secondId).locator("tbody tr.n-data-table-tr").first()).toBeVisible({ timeout: 15_000 });
  } finally {
    const list = await (await request.get(`/api/v1/${kind}`, { headers: H })).json();
    for (const it of (list.items ?? []).filter((x: any) => x.name === tag)) {
      await request.delete(`/api/v1/${kind}/${it.id}`, { headers: H });
    }
  }
}

test("VyOS：新增、測試每一項都讀得到、立即同步、規則與群組頁籤有資料", async ({ page, request }) => {
  test.skip(!ADMIN_PASS || !VY_URL || !VY_KEY, "需要 E2E_ADMIN_PASS、E2E_VYOS_URL、E2E_VYOS_KEY");
  test.setTimeout(180_000);
  await runFlow(page, request, "vyos", async () => {
    await page.getByTestId("vyos-url").locator("input").fill(VY_URL);
    // 沒填金鑰存不了
    await page.getByTestId("vyos-save").click();
    await expect(page.locator(".n-message")).toContainText("請填寫 API 金鑰");
    await page.getByTestId("vyos-key").locator("input").fill(VY_KEY);
  }, "群組", "vyos-groups");
});

test("OpenWrt：新增（唯讀帳號）、測試每一項都讀得到、立即同步、規則與 ipset 頁籤有資料", async ({ page, request }) => {
  test.skip(!ADMIN_PASS || !OW_URL || !OW_USER || !OW_PASS, "需要 E2E_ADMIN_PASS、E2E_OPENWRT_URL、E2E_OPENWRT_USER、E2E_OPENWRT_PASS");
  test.setTimeout(180_000);
  await runFlow(page, request, "openwrt", async () => {
    await page.getByTestId("openwrt-url").locator("input").fill(OW_URL);
    await page.getByTestId("openwrt-username").locator("input").fill(OW_USER);
    await page.getByTestId("openwrt-save").click();
    await expect(page.locator(".n-message")).toContainText("請填寫密碼");
    await page.getByTestId("openwrt-password").locator("input").fill(OW_PASS);
  }, "ipset", "openwrt-ipsets");
});
