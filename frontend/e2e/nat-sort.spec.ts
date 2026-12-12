import { test, expect, type Page } from "@playwright/test";

/**
 * NAT 清單點「目的 IP」欄位標題：依 IP 位址排序（GitHub issue #64）。
 * 以前比的是 dst_ip_id（UUID），順序看起來是亂的。樣本（tests/seed_e2e.py 的 e2e-sort-0..5）有六個目的 IP
 * 198.51.100.3 / .8 / .44 / .120 / .201 / .222：照字串排會是 .120、.201、.222、.3、.44、.8，
 * 照 UUID 排碰巧排對的機率約 1/360，兩者都過不了下面的檢查（舊版實測會失敗）。
 */
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(process.env.E2E_ADMIN_USER || "admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

let columnIpsCache: string[] = [];
const ipToInt = (s: string) => s.split(".").reduce((n, o) => n * 256 + Number(o), 0);

async function columnIps(page: Page, header: string): Promise<string[]> {
  const headers = await page.locator(".n-data-table-thead th").allInnerTexts();
  const idx = headers.findIndex((h) => h.trim() === header);
  expect(idx, `找不到欄位「${header}」`).toBeGreaterThanOrEqual(0);
  const cells = await page.locator(`.n-data-table-tbody tr td:nth-child(${idx + 1})`).allInnerTexts();
  return cells.map((c) => c.trim()).filter((c) => /^\d{1,3}(\.\d{1,3}){3}$/.test(c));
}

test("目的 IP 欄位排序依 IP 位址，不是 id", async ({ page }) => {
  await login(page);
  await page.goto("/nat");
  await expect(page.locator(".n-data-table-tbody tr").first()).toBeVisible({ timeout: 15_000 });

  // naive-ui 的排序方向依點擊次數輪替，這裡不假設第一下是哪個方向：兩次點擊要各自是依 IP 數值排好的、而且方向相反
  const th = page.locator(".n-data-table-thead th", { hasText: /^目的 IP$/ });
  const byNum = (xs: string[], dir: 1 | -1) => [...xs].sort((a, b) => dir * (ipToInt(a) - ipToInt(b)));
  await th.click();
  const sample = ["198.51.100.3", "198.51.100.8", "198.51.100.44", "198.51.100.120", "198.51.100.201", "198.51.100.222"];
  await expect.poll(async () => sample.every((x) => columnIpsCache.includes(x))
    || (columnIpsCache = await columnIps(page, "目的 IP"), sample.every((x) => columnIpsCache.includes(x))))
    .toBe(true);
  const first = await columnIps(page, "目的 IP");
  const dir: 1 | -1 = ipToInt(first[0]) <= ipToInt(first[first.length - 1]) ? 1 : -1;
  expect(first).toEqual(byNum(first, dir));
  // 只看樣本六個的相對順序（其他 spec 留下的 NAT 也會在清單裡）
  const rel = first.filter((x) => sample.includes(x));
  expect(rel).toEqual(byNum(sample, dir));

  await th.click();
  const second = await columnIps(page, "目的 IP");
  expect(second).toEqual(byNum(second, dir === 1 ? -1 : 1));
});
