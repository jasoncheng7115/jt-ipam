/**
 * Cloudflare（Beta）：公開 DNS 拉取。對模擬測試靶跑（不是 Cloudflare 本身；回應格式照官方 OpenAPI 文件）：
 *   python3 scripts/cloudflare-test-target/fake_cloudflare.py --port 8788 --token <token>
 *   E2E_CLOUDFLARE_URL=http://127.0.0.1:8788/client/v4 E2E_CLOUDFLARE_TOKEN=<token>
 *   E2E_CLOUDFLARE_DATA=<測試靶 --data 的檔案>（選用：DNS 異動要改它的內容，結束時改回來）
 * 被測後端的 OUTBOUND_ALLOW_CIDRS 要放行測試靶。沒給就只跑表單檢查。
 */
import { readFileSync, writeFileSync } from "node:fs";
import { test, expect, type APIRequestContext, type Page } from "@playwright/test";
import { createTempAdmin, deleteTempUser, type TempUser } from "./helpers/tempAdmin";

const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
const URL_ = process.env.E2E_CLOUDFLARE_URL || "";
const TOKEN = process.env.E2E_CLOUDFLARE_TOKEN || "";
const DATA = process.env.E2E_CLOUDFLARE_DATA || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

type Headers = Record<string, string>;

async function token(request: APIRequestContext): Promise<Headers> {
  const r = await request.post("/api/v1/auth/login", { data: { username: ADMIN_USER, password: ADMIN_PASS, realm: "local" } });
  expect(r.ok()).toBeTruthy();
  return { Authorization: `Bearer ${(await r.json()).access_token}` };
}

async function login(page: Page, who?: TempUser) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(who?.username ?? ADMIN_USER);
  await page.getByPlaceholder(/密碼|Password/).fill(who?.password ?? ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 15_000 });
}

/** 語言存在帳號上（登入後以帳號的設定為準），所以要用自己的臨時帳號，不能改共用的 admin */
async function setLocale(page: Page, locale: string) {
  const status = await page.evaluate(async (loc) => (await fetch("/api/v1/me/preferences", {
    method: "PATCH",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${sessionStorage.getItem("access_token")}` },
    body: JSON.stringify({ locale: loc }),
  })).status, locale);
  expect(status).toBe(200);
  await page.reload();
}

async function noOverflow(page: Page) {
  const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(extra).toBeLessThanOrEqual(1);
}

async function drop(request: APIRequestContext, H: Headers, tag: string) {
  const list = await (await request.get("/api/v1/dns/servers", { headers: H, params: { page_size: 200 } })).json();
  for (const s of (list.items ?? list).filter((x: any) => x.name === tag)) {
    await request.delete(`/api/v1/dns/servers/${s.id}`, { headers: H });
  }
}

/** 直接用 API 建立（畫面固定連 api.cloudflare.com，只有 API 能指定網址），同步到完成 */
async function createSynced(request: APIRequestContext, H: Headers, tag: string): Promise<string> {
  const r = await request.post("/api/v1/dns/servers", { headers: H, data: {
    name: tag, type: "cloudflare", api_url: URL_, api_key: TOKEN, enabled: true, sync_interval_seconds: 86400 } });
  expect(r.ok(), await r.text()).toBeTruthy();
  const id = (await r.json()).id;
  await syncAgain(request, H, id);
  return id;
}

async function syncAgain(request: APIRequestContext, H: Headers, id: string) {
  const state = async () => {
    const list = await (await request.get("/api/v1/dns/servers", { headers: H, params: { page_size: 200 } })).json();
    return (list.items ?? list).find((x: any) => x.id === id);
  };
  const before = (await state())?.last_sync_at ?? null;
  expect((await request.post(`/api/v1/dns/servers/${id}/sync`, { headers: H })).ok()).toBeTruthy();
  await expect.poll(async () => {
    const s = await state();
    return s?.last_error || (s?.last_sync_at ?? null) !== before;
  }, { timeout: 90_000 }).toBe(true);
}

test("Cloudflare form: only a name and an API token, no internal-DNS options", async ({ page, request }) => {
  await login(page);
  await page.goto("/dns");
  await page.getByTestId("dns-create").click();
  await page.getByTestId("dns-type").click();
  await page.locator(".n-base-select-option", { hasText: "Cloudflare" }).click();
  const modal = page.locator(".n-modal").last();
  const help = modal.getByTestId("cf-token-help");
  await expect(help.locator("tbody tr")).toHaveCount(6);
  // 建立 token 時 Cloudflare 分 Zone 與 Account 兩個 policy：說明也分成兩段，照著做才對得起來（使用者 2026-12-24）
  await expect(help.getByTestId("cf-policy-zone").locator("tr")).toHaveCount(4);
  await expect(help.getByTestId("cf-policy-account").locator("tr")).toHaveCount(2);
  await expect(help.locator("tr", { hasText: "DNS" }).first()).toContainText("必要");
  await expect(help).toContainText("Start from scratch");
  await expect(help.locator("a")).toHaveAttribute("href", /^https:\/\/dash\.cloudflare\.com\//);
  await expect(help.locator("tr", { hasText: "Cloudflare Tunnel" })).toContainText("選用");
  await expect(help.locator("tr", { hasText: "Access: Apps and Policies" })).toContainText("選用");
  for (const gone of ["X-API-Key", "比對群組", "API URL"]) await expect(modal).not.toContainText(gone);
  await modal.screenshot({ path: "test-results/cloudflare-form.png" });
  // 沒貼 token 不能存
  await modal.locator("input").first().fill(`cf-form-${Date.now().toString(36)}`);
  await modal.getByRole("button", { name: "儲存" }).click();
  await expect(page.locator(".n-message").last()).toContainText("API token", { timeout: 20_000 });
  await expect(modal).toBeVisible();
  // 不經畫面也一樣不能存
  const r = await request.post("/api/v1/dns/servers", { headers: await token(request), data: { name: "cf-form", type: "cloudflare" } });
  expect(r.status()).toBe(422);
  expect((await r.json()).detail.code).toBe("cloudflare_incomplete");
});

test("Cloudflare: test connection, pull, records, exposed services and findings", async ({ page, request }) => {
  test.skip(!URL_ || !TOKEN, "E2E_CLOUDFLARE_URL / E2E_CLOUDFLARE_TOKEN not set");
  test.setTimeout(240_000);
  const H = await token(request);
  const tag = `cf-e2e-${Date.now().toString(36)}`;
  const me = await createTempAdmin(request, "cf");
  try {
    const id = await createSynced(request, H, tag);
    const probe = await (await request.post(`/api/v1/dns/servers/${id}/test`, { headers: H })).json();
    expect(probe.server).toMatchObject({ ok: true, zones: 2, skipped_zones: ["example.net"],
                                       features: { tunnel: { ok: true, count: 2 }, access: { ok: true, count: 5 },
                                                   zone_settings: { ok: true }, zone_certs: { ok: true } } });

    await login(page, me);
    await page.goto("/dns");
    const row = page.locator("tr", { hasText: tag }).first();
    await expect(row).toContainText(/cloudflare/i, { timeout: 20_000 });
    // token 不回顯
    expect(await page.content()).not.toContain(TOKEN);

    const recs = await (await request.get("/api/v1/dns/records", { headers: H, params: { server_id: id, page_size: 200 } })).json();
    const by = (n: string, t: string) => recs.items.find((x: any) => x.name === n && x.type === t);
    expect(by("www.example.com", "CNAME").proxied).toBe(true);
    expect(by("vpn.example.com", "A")).toMatchObject({ proxied: false, ttl: 300, comment: "remote access" });
    expect(by("example.com", "MX").value).toBe("10 mail.example.com");
    expect(by("example.com", "CAA").value).toBe('0 issue "letsencrypt.org"');

    await page.goto("/attack-surface?tab=fqdn");
    const wiki = page.locator("tr", { hasText: "wiki.example.com" });
    await expect(wiki).toContainText("Cloudflare Tunnel", { timeout: 30_000 });
    // 要不要先登入：有應用程式的、有設定但沒有經過代理所以擋不到的
    await expect(wiki.getByTestId("cf-login")).toHaveAttribute("data-state", "login");
    await expect(page.locator("tr", { hasText: "vpn.example.com" }).getByTestId("cf-login")).toHaveAttribute("data-state", "dns_only");
    await page.screenshot({ path: "test-results/cloudflare-fqdn.png" });
    for (const [loc, word] of [["en-US", "Direct"], ["ja-JP", "直接"]]) {
      await setLocale(page, loc);
      await expect(page.locator("tr", { hasText: "vpn.example.com" })).toContainText(word, { timeout: 30_000 });
      await page.screenshot({ path: `test-results/cloudflare-fqdn-${loc}.png` });
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await setLocale(page, "zh-TW");
    await expect(page.locator("tr", { hasText: "wiki.example.com" })).toBeVisible({ timeout: 30_000 });
    await noOverflow(page);
    await page.screenshot({ path: "test-results/cloudflare-fqdn-mobile.png" });
  } finally {
    await drop(request, H, tag);
    await deleteTempUser(request, me);
  }
});

/** Tunnel 指到的內部主機：wiki 在 10.99.77.20、cloudflared 名稱推得出來的那台 hq-main 在 .30。10.99.77.0/24 只給測試用 */
async function createHosts(request: APIRequestContext, H: Headers, tag: string) {
  const post = async (url: string, data: unknown) => {
    const r = await request.post(url, { headers: H, data });
    expect(r.ok(), `${url}: ${await r.text()}`).toBeTruthy();
    return r.json();
  };
  const section = await post("/api/v1/sections", { name: tag });
  const subnet = await post("/api/v1/subnets", { section_id: section.id, cidr: "10.99.77.0/24", description: tag });
  const wiki = await post("/api/v1/addresses", { subnet_id: subnet.id, ip: "10.99.77.20", hostname: `wiki-${tag}` });
  const connector = await post("/api/v1/addresses", { subnet_id: subnet.id, ip: "10.99.77.30", hostname: `tun-${tag}` });
  return { section: section.id as string, subnet: subnet.id as string, wiki: wiki.id as string, connector: connector.id as string };
}

test("Cloudflare Tunnel: tab, host assignment, exposure path and topology", async ({ page, request }) => {
  test.skip(!URL_ || !TOKEN, "E2E_CLOUDFLARE_URL / E2E_CLOUDFLARE_TOKEN not set");
  test.setTimeout(300_000);
  const H = await token(request);
  const tag = `cf-e2e-tun${Date.now().toString(36)}`;
  const me = await createTempAdmin(request, "cft");
  let hosts: Awaited<ReturnType<typeof createHosts>> | null = null;
  try {
    hosts = await createHosts(request, H, tag);
    await createSynced(request, H, tag);
    await login(page, me);

    // ── 頁籤：每條 tunnel 發布了什麼、送到哪一台 ──
    await page.goto("/attack-surface?tab=tunnel");
    const box = page.getByTestId("cf-tunnels");
    await expect(box).toContainText("hq-main", { timeout: 30_000 });
    const detail = page.getByTestId("cf-tunnel-detail").filter({ hasText: "wiki.example.com" });
    const wiki = detail.getByTestId("cf-tunnel-services").locator("tr", { hasText: "wiki.example.com" });
    await expect(wiki).toContainText("10.99.77.20");
    await expect(wiki).toContainText(`wiki-${tag}`);
    await expect(detail.getByTestId("cf-tunnel-services").locator("tr", { hasText: "git.example.com" })).toContainText("不驗證");
    const login_ = (name: string) => detail.getByTestId("cf-tunnel-services").locator("tr", { hasText: name }).getByTestId("cf-login");
    await expect(login_("wiki.example.com")).toHaveAttribute("data-state", "login");
    await expect(login_("git.example.com")).toHaveAttribute("data-state", "bypass");
    await expect(login_("ssh.example.com")).toHaveAttribute("data-state", "none");
    await login_("wiki.example.com").hover();
    await expect(page.locator(".n-tooltip").last()).toContainText("/hooks：設定成略過登入");
    await page.mouse.move(0, 0);
    await expect(detail.getByTestId("cf-tunnel-routes")).toContainText("10.99.77.0/24");
    await expect(detail.getByTestId("cf-tunnel-connectors")).toContainText("2026.11.0");
    await detail.screenshot({ path: "test-results/cloudflare-tunnel.png" });

    // ── 指定 cloudflared 在哪台：localhost 的服務跟著對得到 ──
    const row = box.locator("tr", { hasText: "hq-main" }).first();
    await row.getByTestId("cf-tunnel-set-host").click();
    await page.getByTestId("cf-tunnel-host-pick").click();
    await page.keyboard.type("10.99.77.30");
    await page.locator(".n-base-select-option", { hasText: "10.99.77.30" }).first().click();
    await page.locator(".n-modal").last().screenshot({ path: "test-results/cloudflare-tunnel-host.png" });
    await page.getByTestId("cf-tunnel-host-save").click();
    await expect(row).toContainText("10.99.77.30", { timeout: 15_000 });
    await expect(detail.getByTestId("cf-tunnel-services").locator("tr", { hasText: "status.example.com" })).toContainText("10.99.77.30");

    // ── 對外開放服務的清單裡也有它，來源是 Tunnel ──
    await page.goto("/attack-surface");
    await expect(page.locator("tr", { hasText: "10.99.77.20" }).first()).toContainText("Tunnel", { timeout: 30_000 });
    await page.locator("tr", { hasText: "10.99.77.20" }).first().scrollIntoViewIfNeeded();
    await page.screenshot({ path: "test-results/cloudflare-surface.png" });

    // ── IP 詳情的對外路徑 ──
    await page.goto(`/addresses/${hosts.wiki}`);
    const path = page.getByTestId("exposure-path-row").first();
    await expect(path).toContainText("hq-main", { timeout: 30_000 });
    await expect(path).toContainText("wiki.example.com");
    await expect(path.getByTestId("exposure-cf-access")).toBeVisible();
    await path.screenshot({ path: "test-results/cloudflare-path.png" });

    // ── 拓樸圖：tunnel 節點與開關 ──
    await page.setViewportSize({ width: 1600, height: 1000 });
    const graph = page.waitForResponse((r) => r.url().includes("/api/v1/topology?") && r.url().includes("include_tunnels=true"));
    await page.goto("/topology");
    const nodes = ((await (await graph).json()).nodes as { data: { kind?: string; label: string } }[]).map((n) => n.data);
    expect(nodes.filter((n) => n.kind === "cf_tunnel").map((n) => n.label)).toContain("hq-main");
    await expect(page.getByTestId("topology-tunnels")).toBeVisible({ timeout: 60_000 });
    await page.getByTestId("topology-subnet-filter").click();
    await page.keyboard.type("10.99.77");
    await page.locator(".n-base-select-option", { hasText: "10.99.77.0/24" }).first().click();
    await page.keyboard.press("Escape");
    await page.waitForTimeout(8_000);
    await page.screenshot({ path: "test-results/cloudflare-topology.png" });
    await page.setViewportSize({ width: 1280, height: 720 });

    // ── 英日文與手機 ──
    await page.goto("/attack-surface?tab=tunnel");
    for (const [loc, word] of [["en-US", "Published services"], ["ja-JP", "公開しているサービス"]]) {
      await setLocale(page, loc);
      await expect(page.getByTestId("cf-tunnel-detail").first()).toContainText(word, { timeout: 30_000 });
      await page.screenshot({ path: `test-results/cloudflare-tunnel-${loc}.png` });
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await setLocale(page, "zh-TW");
    await expect(page.getByTestId("cf-tunnel-detail").first()).toBeVisible({ timeout: 30_000 });
    await noOverflow(page);
    await page.screenshot({ path: "test-results/cloudflare-tunnel-mobile.png" });
  } finally {
    await drop(request, H, tag);
    if (hosts) {
      for (const id of [hosts.wiki, hosts.connector]) await request.delete(`/api/v1/addresses/${id}`, { headers: H });
      await request.delete(`/api/v1/subnets/${hosts.subnet}`, { headers: H });
      await request.delete(`/api/v1/sections/${hosts.section}`, { headers: H });
    }
    await deleteTempUser(request, me);
  }
});

test("Cloudflare: encryption, certificates and DNS changes", async ({ page, request }) => {
  test.skip(!URL_ || !TOKEN, "E2E_CLOUDFLARE_URL / E2E_CLOUDFLARE_TOKEN not set");
  test.setTimeout(300_000);
  const H = await token(request);
  const tag = `cf-e2e-tls${Date.now().toString(36)}`;
  const me = await createTempAdmin(request, "cfz");
  const original = DATA ? readFileSync(DATA, "utf8") : "";
  try {
    const id = await createSynced(request, H, tag);
    await login(page, me);

    // ── 每個網域的加密模式、TLS 版本、憑證 ──
    await page.goto("/attack-surface?tab=zones");
    const box = page.getByTestId("cf-zones");
    const com = box.locator("tr", { hasText: "example.com" }).first();
    await expect(com).toContainText("彈性", { timeout: 30_000 });
    await expect(com).toContainText("TLS 1.0");
    await expect(com).toContainText("來源站沒有加密");
    await expect(com).toContainText("名稱沒有憑證");
    const detail = page.getByTestId("cf-zone-detail").first();
    await expect(detail).toContainText("app.dev.example.com");
    await expect(detail.getByTestId("cf-zone-certs")).toContainText("Let's Encrypt");
    await page.screenshot({ path: "test-results/cloudflare-zones.png", fullPage: true });

    // ── 第一次同步只建立基準 ──
    const list = async () => (await (await request.get("/api/v1/cloudflare/dns-changes", { headers: H, params: { limit: 200 } })).json())
      .items.filter((c: any) => c.server === tag);
    expect(await list()).toEqual([]);
    await page.goto("/attack-surface?tab=changes");
    await expect(page.getByTestId("cf-changes")).toContainText("第一次同步只建立基準", { timeout: 30_000 });

    if (DATA) {
      const d = JSON.parse(original);
      const recs = d.records["example.com"] as { name: string; type: string; content: string; proxied: boolean }[];
      recs.find((r) => r.name === "vpn.example.com")!.content = "203.0.113.77";
      recs.find((r) => r.name === "app.dev.example.com")!.proxied = false;
      d.records["example.com"] = recs.filter((r) => r.name !== "branch.example.com");
      writeFileSync(DATA, JSON.stringify(d));
      await syncAgain(request, H, id);
      expect((await list()).map((c: any) => `${c.change} ${c.name}`).sort())
        .toEqual(["changed app.dev.example.com", "changed vpn.example.com", "removed branch.example.com"]);
      await page.reload();
      const vpn = page.getByTestId("cf-changes").locator("tr", { hasText: "vpn.example.com" }).first();
      await expect(vpn).toContainText("203.0.113.10", { timeout: 30_000 });
      await expect(vpn).toContainText("203.0.113.77");
      await expect(page.getByTestId("cf-changes").locator("tr", { hasText: "app.dev.example.com" }).first()).toContainText("直接");
      // 點「名稱」標題：後端排序（表格的第一下是由大到小，第二下由小到大）
      for (const [order, first] of [["desc", "vpn.example.com"], ["asc", "app.dev.example.com"]]) {
        const sorted = page.waitForResponse((r) => r.url().includes("sort=name") && r.url().includes(`order=${order}`));
        await page.getByTestId("cf-changes").locator("th", { hasText: "名稱" }).click();
        expect((await sorted).status()).toBe(200);
        await expect(page.getByTestId("cf-changes").locator("tbody tr").first()).toContainText(first, { timeout: 30_000 });
      }
      await page.screenshot({ path: "test-results/cloudflare-changes.png", fullPage: true });
    }

    // ── 英日文與手機 ──
    await page.goto("/attack-surface?tab=zones");
    for (const [loc, word] of [["en-US", "Flexible"], ["ja-JP", "フレキシブル"]]) {
      await setLocale(page, loc);
      await expect(page.getByTestId("cf-zones")).toContainText(word, { timeout: 30_000 });
      await page.screenshot({ path: `test-results/cloudflare-zones-${loc}.png`, fullPage: true });
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await setLocale(page, "zh-TW");
    for (const tab of ["zones", "changes"]) {
      await page.goto(`/attack-surface?tab=${tab}`);
      await expect(page.getByTestId(`cf-${tab}`)).toBeVisible({ timeout: 30_000 });
      await page.waitForTimeout(1_500);
      await noOverflow(page);
      await page.screenshot({ path: `test-results/cloudflare-${tab}-mobile.png` });
    }
  } finally {
    if (original) writeFileSync(DATA, original);
    await drop(request, H, tag);
    await deleteTempUser(request, me);
  }
});
