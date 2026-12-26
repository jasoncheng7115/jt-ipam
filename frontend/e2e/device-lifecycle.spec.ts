/** 資產生命週期：編輯、清單篩選、批次設定、從通知連結進來、裝置詳細資料與手機寬度。 */
import { test, expect, type Page } from "@playwright/test";

const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const SHOTS = process.env.E2E_SHOT_DIR || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS env 才能跑");
test.setTimeout(240_000);

const TAG = `lc${Date.now().toString(36)}`;
const day = (n: number) => {
  const d = new Date(Date.now() + n * 86_400_000);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

async function login(page: Page): Promise<string> {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(process.env.E2E_ADMIN_USER || "admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
  const r = await page.request.post("/api/v1/auth/login", {
    data: { username: process.env.E2E_ADMIN_USER || "admin", password: ADMIN_PASS, realm: "local" } });
  return (await r.json()).access_token;
}

async function shot(page: Page, name: string): Promise<void> {
  if (!SHOTS) return;
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${SHOTS}/${name}.png` });
}

test("編輯、篩選、批次設定與詳細資料", async ({ page }) => {
  await page.setViewportSize({ width: 1500, height: 1000 });
  const headers = { Authorization: `Bearer ${await login(page)}` };
  const ids: string[] = [];
  const samples: [string, Record<string, string>][] = [
    ["a", {}], ["b", { support_until: day(20) }], ["c", { lifecycle: "stock", warranty_until: day(-3) }]];
  for (const [n, extra] of samples) {
    const r = await page.request.post("/api/v1/devices", { headers, data: { name: `${TAG}-${n}`, type: "switch", ...extra } });
    expect(r.status()).toBe(201);
    ids.push((await r.json()).id);
  }
  const rows = page.locator(".n-data-table-tbody .n-data-table-tr");
  const dialog = page.getByRole("dialog");
  try {
    // 編輯：狀態、資產編號、保固
    await page.goto(`/devices?q=${TAG}&edit=${ids[0]}`);
    await dialog.getByTestId("device-asset-tag").locator("input").fill("AS-0007");
    const warranty = dialog.getByTestId("device-warranty_until").locator("input");
    await warranty.fill(day(5));
    await warranty.press("Enter");
    await dialog.getByTestId("device-lifecycle").scrollIntoViewIfNeeded();
    await shot(page, "lc-edit");
    const [saved] = await Promise.all([
      page.waitForResponse((r) => r.request().method() === "PATCH" && r.url().includes(ids[0])),
      dialog.getByTestId("device-save").click()]);
    expect(await saved.json()).toMatchObject({ asset_tag: "AS-0007", warranty_until: day(5), lifecycle: "active" });

    // 通知的連結：只列 90 天內到期的，日期欄自動出現
    await page.goto(`/devices?due=soon&q=${TAG}`);
    await expect(rows).toHaveCount(2);
    await expect(page.locator("th", { hasText: "保固到期日" })).toBeVisible();
    await expect(page.getByText("剩 5 天")).toBeVisible();
    await expect(page.locator("th", { hasText: "保固到期日" })).toBeInViewport({ ratio: 1 });
    await shot(page, "lc-list");
    await page.getByTestId("device-due-filter").click();
    await page.locator(".n-base-select-option", { hasText: "已過期" }).click();
    await expect(rows).toHaveCount(1);
    await expect(rows.first()).toContainText("庫存");
    await expect(page).toHaveURL(/due=expired/);

    // 批次設定：只改勾選的
    await page.goto(`/devices?q=${TAG}`);
    await expect(rows).toHaveCount(3);
    await page.locator("thead .n-checkbox").click();
    await page.getByTestId("device-asset-bulk").click();
    const bulk = page.getByTestId("device-asset-dialog");
    await expect(bulk.getByTestId("device-asset-save")).toBeDisabled();
    await bulk.getByTestId("bulk-on-purchased_on").click();
    const bought = bulk.getByTestId("bulk-purchased_on").locator("input");
    await bought.fill("2026-01-15");
    await bought.press("Enter");
    await shot(page, "lc-bulk");
    await bulk.getByTestId("device-asset-save").click();
    await expect(bulk).toBeHidden();
    const read = async (id: string) => (await page.request.get(`/api/v1/devices/${id}`, { headers })).json();
    for (const id of ids) expect((await read(id)).purchased_on).toBe("2026-01-15");
    expect((await read(ids[2])).lifecycle).toBe("stock");

    await page.goto(`/devices/${ids[2]}`);
    await expect(page.getByText("已過期 3 天")).toBeVisible();
    await shot(page, "lc-detail");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/devices?q=${TAG}&edit=${ids[0]}`);
    await dialog.getByTestId("device-support_until").scrollIntoViewIfNeeded();
    await shot(page, "lc-edit-mobile");
  } finally {
    await page.request.post("/api/v1/devices/bulk-delete", { headers, data: { ids } });
  }
});
