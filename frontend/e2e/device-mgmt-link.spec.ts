import { test, expect, type Page } from "@playwright/test";

/** 遠端管理位址：編輯視窗填了，裝置頁有可以開新分頁的連結；不合法的網址存不進去。 */
const PASS = process.env.E2E_ADMIN_PASS || "", USER = process.env.E2E_ADMIN_USER || "admin", DIR = process.env.E2E_SHOT_DIR || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await page.waitForURL((u) => !u.pathname.includes("/login"));
}
test("裝置頁的遠端管理連結", async ({ page, request }) => {
  await login(page);
  const lr = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await lr.json()).access_token}` };
  const r = await request.post("/api/v1/devices", { headers, data: { name: "mgmt-e2e", type: "server", vendor: "Dell", model: "PowerEdge R750" } });
  expect(r.status(), await r.text()).toBe(201);
  const id = (await r.json()).id;
  try {
    await page.goto(`/devices/${id}`);
    await expect(page.getByTestId("mgmt-link")).toHaveCount(0);
    await page.getByRole("button", { name: "編輯" }).first().click();
    const box = page.getByTestId("device-mgmt-address").locator("input");
    await box.fill("javascript:alert(1)");
    if (DIR) await page.getByTestId("device-mgmt-address").scrollIntoViewIfNeeded().then(() => page.screenshot({ path: `${DIR}/mgmt-edit.png` }));
    await page.locator(".n-modal").getByRole("button", { name: "儲存" }).click();
    await expect(page.locator(".n-message")).toContainText("請填 IP、主機名稱");
    await expect.poll(async () => (await (await request.get(`/api/v1/devices/${id}`, { headers })).json()).mgmt_address).toBeNull();
    await box.fill("203.0.113.9");
    await page.locator(".n-modal").getByRole("button", { name: "儲存" }).click();
    const link = page.getByTestId("mgmt-link");
    await expect(link).toHaveText("203.0.113.9");
    await expect(link).toHaveAttribute("href", "https://203.0.113.9/");
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", /noopener/);
    await expect(page.locator(".mgmt-links")).toContainText("iDRAC");
    if (DIR) await page.screenshot({ path: `${DIR}/mgmt-link.png` });
    await page.setViewportSize({ width: 390, height: 800 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  } finally { await request.delete(`/api/v1/devices/${id}`, { headers }); }
});
