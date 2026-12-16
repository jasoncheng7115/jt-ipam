import { test, expect, type Page } from "@playwright/test";
import path from "node:path";

/**
 * 本站 SSL 憑證（直接模式）在網頁上更換：確認保留、立即換回、還原上一張（2026-12-15）。
 * 只能對直接模式的真實安裝跑（例如 INSTALL_ARGS='--tls-mode direct' scripts/test-fresh-install.sh 留下的容器）：
 *   E2E_BASE_URL=https://<容器 IP>:8443 E2E_ADMIN_PASS=… E2E_SERVER_CERT_DIR=<放 one/two.crt、.key、two.pfx 的目錄>
 * 後端在套用時會重啟，頁面要撐過去；沒設 E2E_SERVER_CERT_DIR 就跳過（一般 e2e 環境不是直接模式）。
 */
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const DIR = process.env.E2E_SERVER_CERT_DIR || "";
const SHOTS = process.env.E2E_SHOTS || "";
test.skip(!ADMIN_PASS || !DIR, "需要 E2E_ADMIN_PASS 與 E2E_SERVER_CERT_DIR（直接模式的安裝）");
test.setTimeout(600_000);

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(process.env.E2E_ADMIN_USER || "admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

async function shot(page: Page, name: string) {
  if (SHOTS) await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: false });
}

async function phase(page: Page, want: string, timeout = 240_000) {
  await expect(page.getByTestId("server-cert-status")).toHaveAttribute("data-phase", want, { timeout });
}

test("更換本站憑證：確認保留、立即換回、還原上一張", async ({ page }) => {
  await login(page);
  await page.goto("/system-settings");
  const card = page.getByTestId("ss-server-cert");
  await card.scrollIntoViewIfNeeded();
  await expect(card.getByTestId("server-cert-current")).toBeVisible({ timeout: 15_000 });
  const fpCell = () => page.getByTestId("server-cert-current").locator("dd.sc-mono").first();
  const before = await fpCell().innerText();
  await shot(page, "01-current");

  // 1) 上傳 one → 檢查 → 套用 → 確認保留
  await card.getByTestId("server-cert-upload").click();
  await page.getByTestId("server-cert-crt").setInputFiles(path.join(DIR, "one.crt"));
  await page.getByTestId("server-cert-key").setInputFiles(path.join(DIR, "one.key"));
  await page.getByTestId("server-cert-check").click();
  await expect(page.getByTestId("server-cert-prepared")).toContainText("ui-one.test");
  await expect(page.getByTestId("server-cert-warning").first()).toBeVisible();   // 自簽、主機名稱不符
  await shot(page, "02-checked");
  await page.getByTestId("server-cert-apply").click();
  await expect(page.getByTestId("server-cert-awaiting")).toBeVisible({ timeout: 240_000 });
  await card.scrollIntoViewIfNeeded();
  await shot(page, "03-awaiting");
  await page.getByTestId("server-cert-confirm").click();
  await phase(page, "confirmed", 60_000);
  await page.reload();
  await expect(page.getByTestId("server-cert-current")).toContainText("ui-one.test", { timeout: 15_000 });
  await page.getByTestId("ss-server-cert").scrollIntoViewIfNeeded();
  await shot(page, "04-confirmed");

  // 2) PFX two → 套用 → 立即換回 → 還是 one
  await page.getByTestId("server-cert-upload").click();
  await page.getByText("PFX / P12", { exact: true }).click();
  await page.getByTestId("server-cert-pfx").setInputFiles(path.join(DIR, "two.pfx"));
  await page.locator(".n-modal input[type=password]").fill("pfxpw");
  await page.getByTestId("server-cert-check").click();
  await expect(page.getByTestId("server-cert-prepared")).toContainText("ui-two.test");
  await page.getByTestId("server-cert-apply").click();
  await expect(page.getByTestId("server-cert-awaiting")).toBeVisible({ timeout: 240_000 });
  await page.getByTestId("server-cert-rollback").click();
  await phase(page, "rolled_back");
  await page.getByTestId("ss-server-cert").scrollIntoViewIfNeeded();
  await shot(page, "05-rolled-back");
  await page.reload();
  await expect(page.getByTestId("server-cert-current")).toContainText("ui-one.test", { timeout: 15_000 });

  // 3) 還原上一張（步驟 1 之前的那張；步驟 2 換回時不留備份，所以不會還原成同一張）→ 確認保留
  await page.getByTestId("server-cert-restore").click();
  await page.getByRole("button", { name: "還原上一張憑證" }).last().click();
  await expect(page.getByTestId("server-cert-awaiting")).toBeVisible({ timeout: 240_000 });
  await page.getByTestId("server-cert-confirm").click();
  await phase(page, "confirmed", 60_000);
  await page.reload();
  await expect(fpCell()).toHaveText(before, { timeout: 15_000 });

  // 手機寬度：沒有橫向捲動
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByTestId("ss-server-cert").scrollIntoViewIfNeeded();
  await shot(page, "06-mobile");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
