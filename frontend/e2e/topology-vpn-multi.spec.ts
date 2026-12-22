/**
 * 同一對路由器之間有好幾條 VPN（客戶 12-21：分店到總部主線＋備援）：圖上仍是一條線，線上標條數；
 * 點開列出每一筆設定與各自的狀態，整條線的狀態是「有一條在線就是使用中」（後端已併好，這裡驗畫面）。
 */
import { test, expect, type Page } from "@playwright/test";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");
test.use({ viewport: { width: 1600, height: 1000 } });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(ADMIN_USER);
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

test("同一對路由器的多條 VPN 併成一條線，點開列出每一條", async ({ page }) => {
  await page.route(/\/api\/v1\/topology(\?.*)?$/, (route) => route.fulfill({ json: {
    nodes: [{ data: { id: "hq", label: "router-hq", type: "router" } },
            { data: { id: "br", label: "router-branch", type: "router" } }],
    edges: [{ data: {
      id: "vpn:1", source: "br", target: "hq", kind: "vpn", type: "ipsec_ikev1", status: "active",
      evidence: "monitored", a_endpoint: "198.51.100.7", b_endpoint: "203.0.113.1", tunnel_count: 2,
      label: "ipsec_ikev1 · 198.51.100.7 ↔ 203.0.113.1",
      tunnels: [
        { id: "00000000-0000-0000-0000-000000000001", name: "branch/l2l/1", remote_name: "to-hq", type: "ipsec_ikev1", status: "offline" },
        { id: "00000000-0000-0000-0000-000000000002", name: "branch/l2l/2", remote_name: "to-hq-backup", type: "ipsec_ikev1", status: "active" },
        { id: "00000000-0000-0000-0000-000000000003", name: "hq/l2l/6", remote_name: "to-branch", type: "other", status: "active" },
      ],
    } }],
  } }));
  await login(page);
  await page.goto("/topology");
  // 檢視方式會記住上次的選擇：「只看子網路」沒有子網路就是空圖
  await page.locator(".n-select").nth(1).click();
  await page.locator(".n-base-select-option", { hasText: "自動（混合）" }).click();
  // 線的位置從 cytoscape 本身取（畫在 canvas 上，沒有 DOM 可點）
  await expect.poll(() => page.evaluate(() => !!(document.querySelector(".cy") as any)?._cyreg?.cy?.edges().length)).toBe(true);
  // 版面排完、節點不再移動才點（排版動畫中點下去會落空）
  const mid = () => page.evaluate(() => {
    const p = (document.querySelector(".cy") as any)._cyreg.cy.getElementById("vpn:1").renderedMidpoint();
    return `${Math.round(p.x)},${Math.round(p.y)}`;
  });
  let last = "";
  await expect.poll(async () => { const m = await mid(); const same = m === last; last = m; return same; },
                    { intervals: [400] }).toBe(true);
  const info = await page.evaluate(() => {
    const cy = (document.querySelector(".cy") as any)._cyreg.cy;
    const e = cy.getElementById("vpn:1");
    const box = (document.querySelector(".cy") as HTMLElement).getBoundingClientRect();
    const p = e.renderedMidpoint();
    return { x: box.left + p.x, y: box.top + p.y, label: e.style("label") };
  });
  expect(info.label).toBe("IPsec IKEv1 ×2");
  await page.mouse.click(info.x, info.y);
  const pane = page.locator(".info-pane");
  await expect(pane.locator(".n-card-header")).toContainText("IPsec IKEv1 ×2");
  await expect(pane).toContainText("使用中");
  await expect(pane).toContainText("通道數");
  const list = page.getByTestId("topology-vpn-tunnels");
  await expect(list).toContainText("branch/l2l/1");
  await expect(list).toContainText("to-hq-backup");
  await expect(list).toContainText("離線");
  await page.screenshot({ path: test.info().outputPath("vpn-multi.png") });
  await list.getByText("hq/l2l/6").click();
  await expect(page).toHaveURL(/\/vpn\/00000000-0000-0000-0000-000000000003/);
});
