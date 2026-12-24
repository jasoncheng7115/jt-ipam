/**
 * 掃描代理的主機名稱是查 DNS 反解來的；PTR 還是舊名字時，畫面要說得出原因（使用者 2026-12-24）。
 * 樣本（tests/seed_e2e.py）：10.20.0.79 目前叫 e2e-renamed，e2e-ns-rev 上的 PTR 還指到 e2e-oldname.corp.example，
 * 而那個名字沒有正解紀錄。
 */
import { test, expect } from "@playwright/test";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const API = process.env.E2E_API_URL || "http://127.0.0.1:8010";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

async function ok(res: any, what: string) {
  if (!res.ok()) throw new Error(`${what} 失敗 HTTP ${res.status()}：${await res.text()}`);
  return res;
}

test("反解名稱對不上：IP 頁與調查都寫出哪一筆 PTR、在哪台 DNS", async ({ page, request }) => {
  const login = await ok(await request.post(`${API}/api/v1/auth/login`, {
    data: { username: ADMIN_USER, password: ADMIN_PASS } }), "登入");
  const h = { Authorization: `Bearer ${(await login.json()).access_token}` };
  const found = await (await ok(await request.get(`${API}/api/v1/addresses?q=10.20.0.79`, { headers: h }), "查位址")).json();
  const row = (found.items ?? []).find((a: any) => a.ip === "10.20.0.79");
  if (!row) throw new Error("找不到 seed_e2e 的 10.20.0.79（先跑 seed_e2e）");

  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(ADMIN_USER);
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: /登入/ }).click();
  await page.waitForURL((u: URL) => !u.pathname.includes("/login"));
  await page.goto(`/addresses/${row.id}`);

  const tag = page.getByTestId("hostname-src-scanner");
  await expect(tag).toContainText("DNS 反解（掃描代理）: e2e-oldname.corp.example", { timeout: 20_000 });
  const why = page.getByTestId("hostname-ptr-problem");
  await expect(why).toContainText("79.0.20.10.in-addr.arpa 指到 e2e-oldname.corp.example");
  await expect(why).toContainText("沒有正解紀錄");
  await expect(why).toContainText("e2e-ns-rev");
  await tag.hover();
  await expect(page.getByTestId("hostname-src-tip-scanner")).toContainText("PTR 紀錄");
  await why.scrollIntoViewIfNeeded();
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}-ip.png` });

  await page.mouse.move(0, 0);
  await page.getByRole("button", { name: /調查/ }).first().click();
  const dlg = page.getByRole("dialog").last();
  await expect(dlg).toContainText("79.0.20.10.in-addr.arpa 指到 e2e-oldname.corp.example", { timeout: 20_000 });
  await expect(dlg).toContainText("這筆紀錄在 e2e-ns-rev");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}-inv.png` });
});
