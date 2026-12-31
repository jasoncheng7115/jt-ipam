/**
 * 機櫃圖上的設備圖：機架耳往外蓋住孔位、沒裝耳朵的只畫機箱、背面看得到整櫃深設備的背板。
 * 自己建資料、跑完刪掉。截圖存到 E2E_SHOT_DIR（沒設就放 test-results）。
 */
import { test, expect, type Page } from "@playwright/test";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin";
const PASS = process.env.E2E_ADMIN_PASS || "";
const DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(400_000);
test.use({ actionTimeout: 45_000, viewport: { width: 1440, height: 1250 }, deviceScaleFactor: 2 });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}
// [名稱, 廠牌, 型號, U 位, 類型, 有沒有耳朵]
const DEV: [string, string, string, number, string, boolean?][] = [
  ["core-sw1", "Cisco", "Catalyst 9300-48P", 24, "switch"], ["access-sw1", "HPE", "Aruba 2930F-48G-4SFP+", 23, "switch"],
  ["fw1", "Fortinet", "FortiGate 200F", 21, "firewall"],
  ["pve1", "Dell", "PowerEdge R740", 17, "server"], ["pve2", "Dell", "PowerEdge R740xd", 15, "server"], ["pve3", "Dell", "PowerEdge R640", 14, "server"],
  ["db1", "HPE", "ProLiant DL380 Gen10", 11, "server"],
  ["nas1", "Synology", "RS1221+", 8, "storage"], ["nas2", "Synology", "RS3621xs+", 6, "storage"], ["store3", "Synology", "RS1221+", 3, "storage", false],
  // 桌上型、導軌型：型號庫寫成 1U 以上，圖是實際的窄外形
  ["fw-branch", "Fortinet", "FortiGate 70G", 10, "firewall"], ["edge-rt", "Ubiquiti", "ER-X", 5, "router"], ["plc-sw", "Cisco", "IE-4000-4GC4GP4G-E", 19, "switch"],
];

test("機架耳、機箱寬度與背板", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  const clean = async () => {
    for (const g of (await get("/device-groups")).items) if (g.name === "fp-demo-cluster") await request.delete(`/api/v1/device-groups/${g.id}`, { headers });
    for (const x of (await get("/racks?page_size=500")).items) if (x.name === "fp-demo") {
      for (const d of (await get(`/racks/${x.id}/diagram`)).devices) await request.delete(`/api/v1/devices/${d.device_id}`, { headers });
      await request.delete(`/api/v1/racks/${x.id}`, { headers });
    }
  };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  await clean();
  const rack = await post("/racks", { name: "fp-demo", location_id: await ownRoom(get, post, "rack-faceplates"), u_height: 24, width_mm: 600 });
  const ids: Record<string, string> = {};
  for (const [name, vendor, model, u, type, ears] of DEV) {
    const hit = (await get(`/device-models/library?q=${encodeURIComponent(`${vendor} ${model}`)}&page_size=50`)).items.find((x: { model: string }) => x.model === model);
    expect(hit, `${vendor} ${model}`).toBeTruthy();
    const dm = await post("/device-models/from-library", { slug: hit.slug });
    ids[name] = (await post("/devices", { name, type, vendor, model, rack_id: rack.id, u_position: u, u_size: Math.ceil(hit.u_height), device_model_id: dm.id, rack_ears: ears ?? true })).id;
  }
  await post("/device-groups", { name: "fp-demo-cluster", kind: "cluster", members: ["pve1", "pve2", "pve3"].map((n) => ({ device_id: ids[n] })) });
  await login(page);
  for (const theme of ["dark", "light"]) {
    await request.patch("/api/v1/me/preferences", { headers, data: { theme } });
    await page.evaluate((v) => localStorage.setItem("theme", v), theme);
    await page.goto(`/racks?rack=${rack.id}`);
    const card = page.locator(".rack-diagram-card").first(), row = (n: string) => card.locator(".u-part", { hasText: n }).first();
    await expect(card.getByTestId("faceplate")).toHaveCount(DEV.length, { timeout: 60_000 });
    const box = async (n: string) => { const s = row(n).getByTestId("faceplate"); return { svg: (await s.boundingBox())!, part: (await row(n).boundingBox())! }; };
    const eared = await box("nas1"), bare = await box("store3");
    expect(eared.svg.x).toBeLessThan(eared.part.x - 5);                                   // 耳朵往外蓋到立柱
    expect(eared.svg.x + eared.svg.width).toBeGreaterThan(eared.part.x + eared.part.width + 5);
    expect(bare.svg.x).toBeGreaterThanOrEqual(bare.part.x);                               // 沒有耳朵就不超出開口
    expect(bare.svg.x + bare.svg.width).toBeLessThanOrEqual(bare.part.x + bare.part.width + 0.5);
    for (const n of ["fw-branch", "edge-rt", "plc-sw"]) {
      const w = Number((await row(n).getByTestId("faceplate").getAttribute("viewBox"))!.split(" ")[2]);
      expect(w, n).toBeLessThan(420);
    }
    // 2U 的下半部不可被後面那一格的底色蓋住
    const lower = await page.evaluate(() => [...document.querySelectorAll(".d-photo")].every((x) => Number(getComputedStyle(x).zIndex) >= 1));
    expect(lower).toBe(true);
    await page.waitForTimeout(800);
    await card.locator(".rack-scroll").screenshot({ path: `${DIR}/rack-front-${theme}.png` });
    await card.getByRole("button", { name: /背面/ }).first().click();
    await page.waitForTimeout(800);
    await expect(row("pve1").getByTestId("faceplate")).toBeVisible();                     // 整櫃深：背面看得到背板
    await expect(card.getByTestId("rack-group-chip")).toContainText("3/3");                // 背面也標得出哪幾台是一組
    const back = await box("pve1");
    expect(back.svg.x).toBeGreaterThanOrEqual(back.part.x);
    await card.locator(".rack-scroll").screenshot({ path: `${DIR}/rack-rear-${theme}.png` });
  }
  await request.patch("/api/v1/me/preferences", { headers, data: { theme: "dark" } });
  await clean();
});
