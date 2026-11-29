/**
 * IP 頁與裝置頁顯示這台主機的憑證派送（使用者 2026-11-27）：裝在上面的派送代理、jt-ipam 推憑證過去的推送目標。
 * 真的後端：建一台主機（裝置＋IP）、對應到它的派送代理、連到這個 IP 的推送目標。
 * 代理的回報時間與來源位址只有代理自己回報時才會寫，這裡用攔截補上（看「各來源最後出現」那一列）。
 */
import { test, expect, type APIRequestContext, type Page } from "@playwright/test";

const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

async function token(request: APIRequestContext): Promise<Record<string, string>> {
  const r = await request.post("/api/v1/auth/login", { data: { username: "admin", password: ADMIN_PASS, realm: "local" } });
  return { Authorization: `Bearer ${(await r.json()).access_token}` };
}

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill("admin");
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

test("IP 頁與裝置頁：列出裝在這台主機的派送代理與推送目標，來源最後出現也有代理這一列", async ({ page, request }) => {
  test.setTimeout(120_000);
  const H = await token(request);
  const tag = `cd${Date.now().toString(36)}`;
  const n = 1 + (Date.now() % 250);
  const ok = async (p: Promise<any>) => { const r = await p; expect(r.ok(), await r.text()).toBeTruthy(); return r.json(); };
  const sec = await ok(request.post("/api/v1/sections", { headers: H, data: { name: `${tag}-sec` } }));
  const sub = await ok(request.post("/api/v1/subnets", { headers: H,
    data: { section_id: sec.id, cidr: `10.251.${n}.0/24`, allow_overlap: true } }));
  const dev = await ok(request.post("/api/v1/devices", { headers: H, data: { name: `${tag}-web`, type: "server" } }));
  const ipText = `10.251.${n}.20`;
  const ip = await ok(request.post("/api/v1/addresses", { headers: H,
    data: { subnet_id: sub.id, ip: ipText, hostname: `${tag}.example.net`, device_id: dev.id } }));
  const cert = await ok(request.post("/api/v1/certificates", { headers: H, data: { name: `${tag}-cert`, description: "e2e" } }));
  await ok(request.post(`/api/v1/certificates/${cert.id}/self-signed`, { headers: H,
    data: { common_name: `${tag}.example.net`, sans: [`${tag}.example.net`], days: 30 } }));
  const agent = await ok(request.post("/api/v1/cert-agents", { headers: H,
    data: { name: `${tag}-agent`, scope_cert_ids: [cert.id], device_id: dev.id } }));
  const target = await ok(request.post("/api/v1/cert-push-targets", { headers: H,
    data: { name: `${tag}-push`, certificate_id: cert.id, kind: "netscaler", api_url: `https://${ipText}`, options: {} } }));

  try {
    // 代理剛才從這個位址回來檢查過憑證（真的要等代理回報才會有，這裡補上）
    const seenAt = new Date(Date.now() - 4 * 60_000).toISOString();
    await page.route(`**/api/v1/addresses/${ip.id}`, async (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      const resp = await route.fetch();
      const body = await resp.json();
      for (const a of body.cert_delivery?.agents ?? []) {
        a.last_seen_at = seenAt; a.last_source_ip = ipText; a.agent_version = "1.4.0"; a.tls_mode = "pinned";
        a.deployments = [{ cert: cert.name, profile: "nginx", status: "ok", applied_at: seenAt, dry_run: false,
          reported_fingerprint: "x", current_fingerprint: "x", up_to_date: true, not_before: seenAt,
          not_after: new Date(Date.now() + 30 * 86_400_000).toISOString(), days_remaining: 29 }];
      }
      return route.fulfill({ response: resp, json: body });
    });
    await login(page);
    await page.goto(`/addresses/${ip.id}`);
    const sec1 = page.getByTestId("ip-cert-delivery-section");
    await expect(sec1).toContainText("憑證派送", { timeout: 20_000 });
    await expect(sec1.getByTestId("cert-delivery-agents")).toContainText(`${tag}-agent`);
    await expect(sec1.getByTestId("cert-delivery-agents")).toContainText("對應裝置");
    await expect(sec1.getByTestId("cert-delivery-agents")).toContainText("v1.4.0");
    await expect(sec1.getByTestId("cert-delivery-dep")).toContainText(`${cert.name} / nginx`);
    await expect(sec1.getByTestId("cert-delivery-dep")).toContainText("剩 29 天");
    await expect(sec1.getByTestId("cert-delivery-push-targets")).toContainText(`${tag}-push`);
    await expect(sec1.getByTestId("cert-delivery-push-targets")).toContainText("NetScaler");
    const seen = page.getByTestId("ip-seen-section");
    const row = seen.locator("tr", { hasText: "憑證派送代理" });
    await expect(row).toContainText("不計入");
    await sec1.scrollIntoViewIfNeeded();
    await sec1.screenshot({ path: "test-results/cert-delivery-ip.png" });
    await row.screenshot({ path: "test-results/cert-delivery-ip-seen.png" });

    // 來源列的時間點下去 → 裝置頁並捲到「憑證派送」卡片（真的後端資料，沒有攔截）
    await row.getByTestId("seen-jump-certdelivery").click();
    await expect(page).toHaveURL(new RegExp(`/devices/${dev.id}`));
    const card = page.getByTestId("device-cert-delivery-card");
    await expect(card).toContainText(`${tag}-agent`, { timeout: 20_000 });
    await expect(card).toContainText(`${tag}-push`);
    await expect(card).toContainText("尚無回報");
    await card.screenshot({ path: "test-results/cert-delivery-device.png" });

    // 代理名稱連到「憑證」頁的派送代理頁籤
    await card.getByTestId("cert-delivery-agent").click();
    await expect(page).toHaveURL(/\/certificates\?tab=agents/);
    await expect(page.locator(".n-tabs-tab--active")).toContainText("派送代理");
  } finally {
    await request.delete(`/api/v1/cert-push-targets/${target.id}`, { headers: H });
    await request.delete(`/api/v1/cert-agents/${agent.id}`, { headers: H });
    await request.delete(`/api/v1/certificates/${cert.id}`, { headers: H });
    await request.delete(`/api/v1/addresses/${ip.id}`, { headers: H });
    await request.delete(`/api/v1/devices/${dev.id}`, { headers: H });
    await request.delete(`/api/v1/subnets/${sub.id}`, { headers: H });
    await request.delete(`/api/v1/sections/${sec.id}`, { headers: H });
  }
});
