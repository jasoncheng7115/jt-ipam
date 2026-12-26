/**
 * 轉送節點：從新增、在另一台主機安裝、測試、啟用，到真的經由它開 RDP 與 VNC，再由管理員中斷。
 *
 * 環境（TEST_CHECKLIST「轉送節點」）：
 *   E2E_BASE_URL          用出貨的 nginx 設定提供的 https 網址（連線頁要由後端送出，CSP 才會列出節點）
 *   E2E_RELAY_CONTAINER   乾淨的 systemd 容器（節點主機）
 *   E2E_RELAY_SERVER      容器裡連得到 jt-ipam 的網址，例如 https://172.17.0.1:8443
 *   relay1.example.net:9443 → 容器的 9443
 *   資料：憑證 relay-e2e（relay1.example.net）、位址 relay-rdp 與 relay-vnc
 */
import { execFileSync } from "node:child_process";
import { test, expect, type Page } from "@playwright/test";

const PASS = process.env.E2E_ADMIN_PASS || "";
const BOX = process.env.E2E_RELAY_CONTAINER || "";
const SERVER = process.env.E2E_RELAY_SERVER || "";
test.skip(!PASS || !BOX || !SERVER, "需要節點主機的容器");
test.describe.configure({ mode: "serial" });
test.setTimeout(1_200_000);
test.use({ actionTimeout: 45_000, navigationTimeout: 60_000, viewport: { width: 1500, height: 1000 },
           launchOptions: { args: ["--host-resolver-rules=MAP relay1.example.net 127.0.0.1"] } });

const sh = (cmd: string) => execFileSync("docker", ["exec", BOX, "bash", "-c", cmd], { encoding: "utf8", timeout: 900_000 });

async function login(page: Page, next = "/relay-nodes") {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill("admin");
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 60_000 });
  await page.goto(next);
}
async function addressId(page: Page, host: string): Promise<string> {
  const token = await page.request.post("/api/v1/auth/login", { data: { username: "admin", password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await token.json()).access_token}` };
  const r = await (await page.request.get(`/api/v1/addresses?q=${host}&page_size=5`, { headers })).json();
  return r.items[0].id;
}
/** 畫面不是全黑：把 guacamole 的圖層畫在一起，數有幾種顏色 */
async function colours(page: Page, box: string): Promise<number> {
  return await page.locator(box).evaluate((el) => {
    const seen = new Set<string>();
    for (const c of el.querySelectorAll("canvas")) {
      if (!c.width || !c.height) continue;
      const d = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
      for (let i = 0; i < d.length; i += 4 * 97) seen.add(`${d[i]},${d[i + 1]},${d[i + 2]}`);
    }
    return seen.size;
  });
}

test("新增、安裝、測試、啟用", async ({ page }) => {
  await login(page);
  await expect(page.getByTestId("relay-empty")).toBeVisible();
  await page.getByTestId("relay-create").click();
  await page.getByTestId("relay-name").locator("input").fill("relay-e2e");
  await page.getByTestId("relay-url").locator("input").fill("https://relay1.example.net:9443");
  await page.getByTestId("relay-cert").click();
  await page.keyboard.type("relay-e2e");
  await page.locator(".n-base-select-option", { hasText: "relay-e2e" }).click();
  await page.getByTestId("relay-save").click();
  const command = (await page.getByTestId("relay-command").innerText()).replaceAll(new URL(page.url()).origin, SERVER);
  expect(command).toContain("--pinnedpubkey");
  const out = sh(command);
  expect(out).toContain("jt-ipam relay node: running");
  await page.keyboard.press("Escape");

  await page.getByTestId("relay-check").click();
  await expect(page.getByTestId("relay-check-certificate")).toHaveAttribute("data-ok", "true", { timeout: 90_000 });
  for (const k of ["registered", "online", "version", "component_rdp", "component_vnc", "component_sunshine"]) {
    await expect(page.getByTestId(`relay-check-${k}`)).toHaveAttribute("data-ok", "true", { timeout: 60_000 });
  }
  await expect(page.getByTestId("relay-check-browser")).toHaveAttribute("data-ok", "false");
  await expect(page.getByTestId("relay-enable")).toBeDisabled();
  await page.getByTestId("relay-test").click();
  await expect(page.getByTestId("relay-check-browser")).toHaveAttribute("data-ok", "true", { timeout: 60_000 });
  await page.screenshot({ path: "test-results/relay-checks.png" });
  await page.getByTestId("relay-enable").click();
  await expect(page.getByTestId("relay-state")).toHaveText("啟用中", { timeout: 30_000 });
  await page.keyboard.press("Escape");
  await page.screenshot({ path: "test-results/relay-list.png" });
});

test("RDP 經由節點，管理員中斷", async ({ page, context }) => {
  await login(page);
  const desk = await context.newPage();
  const sockets: string[] = [];
  desk.on("websocket", (w) => sockets.push(w.url()));
  await desk.goto(`/rdp/${await addressId(page, "relay-rdp")}`);
  const inputs = desk.locator(".rdp-form input");
  await desk.getByRole("textbox").nth(0).fill("rdpuser");
  await desk.locator(".rdp-form input[type=password]").fill("TestPw-123");
  void inputs;
  await desk.locator(".rdp-form button.n-button--primary-type").click();
  await expect(desk.getByText(/經由轉送節點：\s*relay-e2e/)).toBeVisible({ timeout: 60_000 });
  await expect.poll(() => colours(desk, ".rdp-guac"), { timeout: 60_000 }).toBeGreaterThan(5);
  await desk.screenshot({ path: "test-results/relay-rdp.png" });
  expect(sockets.filter((u) => new URL(u).hostname === "relay1.example.net")).toEqual(["wss://relay1.example.net:9443/relay/v1/rdp"]);
  expect(sockets.filter((u) => u.includes("/rdp/ws"))).toEqual([]);

  await page.getByRole("tab", { name: "連線" }).or(page.locator(".n-tabs-tab", { hasText: "連線" })).first().click();
  const row = page.getByTestId("relay-sessions").locator("tbody tr", { hasText: "admin" });
  await expect(row).toBeVisible({ timeout: 30_000 });
  await row.getByRole("button").click();
  await page.locator(".n-popconfirm__action button").last().click();
  await expect(desk.getByText("管理員已中斷這條連線")).toBeVisible({ timeout: 20_000 });
  await expect(row).toHaveCount(0, { timeout: 30_000 });
});

test("VNC 經由節點；節點停止之後改由 jt-ipam 處理", async ({ page, context }) => {
  await login(page);
  const id = await addressId(page, "relay-vnc");
  const desk = await context.newPage();
  await desk.goto(`/vnc/${id}`);
  await desk.getByRole("textbox").nth(0).fill("vncuser");
  await desk.locator(".vnc-form input[type=password]").fill("VncE2e-pass1");
  await desk.locator(".vnc-form button.n-button--primary-type").click();
  await expect.poll(() => colours(desk, ".vnc-guac"), { timeout: 60_000 }).toBeGreaterThan(3);
  await expect(desk.getByText(/經由轉送節點：\s*relay-e2e/)).toBeVisible();
  await desk.screenshot({ path: "test-results/relay-vnc.png" });

  sh("systemctl stop jt-ipam-relay-node");
  await expect(desk.getByText(/連線已中斷/).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("relay-state")).toContainText("異常", { timeout: 60_000 });
  const token = await page.request.post("/api/v1/auth/login", { data: { username: "admin", password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await token.json()).access_token}` };
  const t = await (await page.request.post(`/api/v1/addresses/${id}/vnc/ticket`, { headers })).json();
  expect(t.relay).toBeUndefined();
  sh("systemctl start jt-ipam-relay-node");
  await expect(page.getByTestId("relay-state")).toHaveText("啟用中", { timeout: 60_000 });
});
