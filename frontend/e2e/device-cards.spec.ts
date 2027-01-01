/** 擴充卡：安裝、對應現有埠、換槽、更換、拆下（有線與沒線），以及快速自訂與機櫃圖。自己建資料、跑完刪掉。 */
import { test, expect, type Page } from "@playwright/test";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "", DIR = process.env.E2E_SHOT_DIR || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(400_000);
test.use({ actionTimeout: 30_000, viewport: { width: 1440, height: 1100 } });
const HOST = "cards-e2e-r740", SW = "cards-e2e-sw", C9300 = "cards-e2e-c9300", RACK = "cards-e2e-rack";

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/);
}
let headers: Record<string, string> = {};
const theme = async (page: Page, v: "light" | "dark") => { await page.request.patch("/api/v1/me/preferences", { headers, data: { theme: v } }); await page.evaluate((x) => localStorage.setItem("theme", x), v); };

test("擴充卡：安裝、對應、換槽、更換、拆下", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  const clean = async () => {
    for (const d of (await get("/devices?q=cards-e2e&page_size=50")).items) await request.delete(`/api/v1/devices/${d.id}`, { headers });
    for (const x of (await get("/racks?page_size=500")).items) if (x.name === RACK) await request.delete(`/api/v1/racks/${x.id}`, { headers });
  };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const model = async (q: string) => (await post("/device-models/from-library", { slug: (await get(`/device-models/library?q=${encodeURIComponent(q)}`)).items.find((x: { model: string }) => q.endsWith(x.model)).slug })).id;
  const shot = async (n: string, full = false) => { if (DIR) { await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/cards-${n}.png`, fullPage: full }); } };
  await clean();
  try {
    const rack = await post("/racks", { name: RACK, location_id: await ownRoom(get, post, "device-cards"), u_height: 12, width_mm: 600 });
    const host = await post("/devices", { name: HOST, type: "server", vendor: "Dell", model: "PowerEdge R740", device_model_id: await model("Dell PowerEdge R740"), rack_id: rack.id, u_position: 4, u_size: 2, rack_face: "rear" });
    const c9300 = await post("/devices", { name: C9300, type: "switch", vendor: "Cisco", model: "Catalyst 9300-48P", device_model_id: await model("Cisco Catalyst 9300-48P"), rack_id: rack.id, u_position: 8, u_size: 1 });
    const sw = await post("/devices", { name: SW, type: "switch" });
    const swPorts = [];
    for (const n of [1, 2, 3]) swPorts.push(await post("/device-ports", { device_id: sw.id, name: `sw${n}` }));
    const eth = await post("/device-ports", { device_id: host.id, name: "ens2f1" });
    const ports = async () => Object.fromEntries((await get(`/device-ports?device_id=${host.id}`)).map((p: { name: string }) => [p.name, p]));
    const connect = async (name: string, n: number) => post("/cables/connect", { a_port_id: (await ports())[name].id, b_port_id: swPorts[n].id, label: `e2e-${name}`, status: "connected" });

    await login(page);
    await theme(page, "light");
    await page.evaluate(() => localStorage.setItem("jt.plateStyle", "real"));
    await page.goto(`/devices/${host.id}`);
    const panel = page.getByTestId("device-cards"), dlg = page.getByTestId("card-picker"), chg = page.getByTestId("card-change");
    await expect(panel).toContainText("設備圖與擴充槽 (0 / 9)");
    await expect(panel.getByTestId("cards-plate-rear")).toBeVisible();

    // 安裝：先看到會建立的埠，再把第二孔對應到現有的 ens2f1
    await panel.getByTestId("card-install-pcie3").click();
    await dlg.getByTestId("card-pick-sfpp-2").click();
    await expect(dlg.getByTestId("fx-create")).toContainText("PCIe3-1 / PCIe3-2");
    await dlg.getByTestId("card-port-2").click();
    await page.locator(".n-base-select-option", { hasText: "ens2f1" }).click();
    await expect(dlg.getByTestId("fx-map")).toContainText("ens2f1");
    await expect(dlg.getByTestId("fx-create")).not.toContainText("PCIe3-2");
    expect(Object.keys(await ports())).not.toContain("PCIe3-1");                 // 預覽不寫入
    await dlg.getByTestId("card-serial").locator("input").fill("SN-0001");
    await shot("install-light");
    await dlg.getByTestId("card-apply").click();
    await expect(dlg).toBeHidden();
    await expect(panel.getByTestId("slot-pcie3")).toContainText("2 x SFP+ 10G");
    await expect(panel.getByTestId("slot-pcie3")).toContainText("SN-0001");
    await expect(panel.locator("[data-socket='pcie3-1'] title")).toHaveText("PCIe3-1");
    await expect(page.getByText("PCIe3-2", { exact: true })).toBeVisible();      // 連接埠清單的「插槽」欄
    expect((await ports()).ens2f1.id).toBe(eth.id);

    // 接線後換槽：埠與線都跟著，預設名稱跟著改
    await connect("PCIe3-1", 0);
    const before = (await ports())["PCIe3-1"].id;
    await page.reload();
    await panel.getByTestId("card-move-pcie3").click();
    await chg.getByTestId("card-target").click();
    await page.locator(".n-base-select-option", { hasText: "PCIe1" }).first().click();
    await expect(chg.getByTestId("fx-rename")).toContainText("PCIe3-1 → PCIe1-1");
    await shot("move-light");
    await chg.getByTestId("card-change-apply").click();
    await expect(chg).toBeHidden();
    let now = await ports();
    expect(now["PCIe1-1"].id).toBe(before);
    expect(now["PCIe1-1"].cable_label).toBe("e2e-PCIe3-1");

    // 更換成一孔 RJ45：線留在第一孔並提醒接頭不同；使用者自己的 ens2f1 只解除關係
    await panel.getByTestId("card-replace-pcie1").click();
    await dlg.getByTestId("card-pick-rj10g-1").click();
    await expect(dlg).toContainText("接頭種類不同");
    await expect(dlg.getByTestId("fx-keep_existing")).toContainText("ens2f1");
    await shot("replace-light");
    await dlg.getByTestId("card-apply").click();
    await expect(dlg).toBeHidden();
    now = await ports();
    expect(now["PCIe1-1"].cable_label).toBe("e2e-PCIe3-1");
    expect(now.ens2f1.card_id).toBeNull();

    // 拆下：接著線的埠與線預設留下
    await panel.getByTestId("card-remove-pcie1").click();
    await expect(chg.getByTestId("card-cables")).toContainText("會保留");
    await shot("remove-light");
    await chg.getByTestId("card-change-apply").click();
    await expect(chg).toBeHidden();
    now = await ports();
    expect(now["PCIe1-1"].cable_label).toBe("e2e-PCIe3-1");

    // 快速自訂 4 埠，接一條線，拆下時選擇連線一起刪：埠與線都刪掉
    await panel.locator("[data-slot='pcie8']").click();                          // 圖上的空槽也能點
    await dlg.getByText("快速自訂", { exact: true }).click();
    await dlg.getByTestId("card-custom-ports").locator("input").fill("4");
    await dlg.getByTestId("card-custom-ports").locator("input").press("Tab");
    await expect(dlg.getByTestId("fx-create")).toContainText("PCIe8-4");
    await dlg.getByTestId("card-apply").click();
    await expect(dlg).toBeHidden();
    await connect("PCIe8-1", 1);
    await page.reload();
    await panel.getByTestId("card-remove-pcie8").click();
    await chg.getByTestId("card-delete-cables").click();
    await expect(chg.getByTestId("card-cables")).toContainText("會刪除 1 條線");
    await expect(chg.getByTestId("fx-delete")).toContainText("PCIe8-1");
    await chg.getByTestId("card-change-apply").click();
    await expect(chg).toBeHidden();
    now = await ports();
    expect(Object.keys(now).filter((n) => n.startsWith("PCIe8"))).toEqual([]);
    expect((await get(`/device-ports?device_id=${sw.id}`)).find((p: { name: string }) => p.name === "sw2").cable_id).toBeNull();

    // 型號庫裡的卡
    await panel.getByTestId("card-install-pcie2").click();
    await dlg.getByText("型號庫", { exact: true }).click();
    await dlg.getByTestId("card-search").locator("input").fill("x710");
    await dlg.locator("[data-testid^='card-pick-']", { hasText: /X710/i }).first().click();
    await expect(dlg.getByTestId("card-effects")).toBeVisible();
    await dlg.getByTestId("card-apply").click();
    await expect(dlg).toBeHidden();
    await expect(panel).toContainText("(1 / 9)");
    await post(`/devices/${host.id}/cards`, { bay_key: "ocp1", card: { builtin: "ocp-rj1g-4" } });
    await post(`/devices/${host.id}/cards`, { bay_key: "pcie6", card: { builtin: "qsfp28-2" } });
    await post(`/devices/${host.id}/cards`, { bay_key: "pcie4", card: { builtin: "gpu-fh" } });
    const lib = await get("/card-models?kind=uplink&q=c9300-nm-8x");
    await post(`/devices/${c9300.id}/cards`, { bay_key: "uplink1", card: { library: lib.library.items[0].library } });

    for (const mode of ["light", "dark"] as const) {
      await theme(page, mode);
      await page.setViewportSize({ width: 1440, height: 1100 });
      await page.goto(`/devices/${host.id}`);
      await expect(panel).toContainText("(4 / 9)");
      await panel.scrollIntoViewIfNeeded();
      await panel.evaluate((e) => e.scrollIntoView({ block: "start" }));
      await shot(`panel-${mode}`);
      await page.goto(`/racks?rack=${rack.id}`);
      const card = page.locator(".rack-diagram-card").first();
      await expect(card.getByTestId("faceplate").first()).toBeVisible();
      await shot(`rack-${mode}`);
      await page.setViewportSize({ width: 390, height: 844 });
      await page.goto(`/devices/${host.id}`);
      await expect(panel).toBeVisible();
      await panel.evaluate((e) => e.scrollIntoView({ block: "start" }));
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
      await shot(`phone-panel-${mode}`);
      const add = panel.getByTestId("card-install-pcie7"), box = (await add.boundingBox())!;
      expect(box.x + box.width).toBeLessThanOrEqual(390);                       // 按鈕不必左右捲動就按得到
      await add.click();
      await dlg.getByTestId("card-pick-rj1g-4").click();
      await expect(dlg.getByTestId("fx-create")).toContainText("PCIe7-4");
      await dlg.getByTestId("card-effects").scrollIntoViewIfNeeded();
      await shot(`phone-install-${mode}`);
      await expect(dlg.getByTestId("card-apply")).toBeEnabled();
      await page.setViewportSize({ width: 1440, height: 1100 });
      await page.goto(`/devices/${c9300.id}`);
      await expect(panel).toContainText("(1 / 1)");
      await expect(panel.locator("[data-socket='uplink1-8']")).toHaveCount(1);
      await panel.evaluate((e) => e.scrollIntoView({ block: "start" }));
      await shot(`c9300-${mode}`);
    }
  } finally {
    await theme(page, "dark").catch(() => {});
    await clean();
  }
});

test("R750 的 BOSS 插槽：在圖上點空槽裝開機卡，沒有連接埠也裝得上、拆得掉", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const NAME = "boss-e2e-r750";
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const clean = async () => { for (const d of (await get(`/devices?q=${NAME}&page_size=50`)).items) await request.delete(`/api/v1/devices/${d.id}`, { headers }); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  await clean();
  try {
    const slug = (await get(`/device-models/library?q=${encodeURIComponent("Dell PowerEdge R750")}`)).items.find((x: { model: string }) => x.model === "PowerEdge R750").slug;
    const model = (await (await request.post("/api/v1/device-models/from-library", { headers, data: { slug } })).json()).id;
    const dev = await (await request.post("/api/v1/devices", { headers, data: { name: NAME, type: "server", vendor: "Dell", model: "PowerEdge R750", device_model_id: model } })).json();
    await login(page);
    await page.goto(`/devices/${dev.id}`);
    const panel = page.getByTestId("device-cards"), dlg = page.getByTestId("card-picker"), chg = page.getByTestId("card-change");
    await panel.locator("[data-slot='boss1']").click();
    await expect(dlg.getByTestId("card-pick-boss-n1")).toBeVisible();
    await expect(dlg.getByTestId("card-pick-boss-s1")).toHaveCount(0);            // BOSS-S1 是 PCIe 卡，不列在這種插槽
    await dlg.getByTestId("card-pick-boss-s2").click();
    if (DIR) { await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/cards-boss-install.png` }); }
    await dlg.getByTestId("card-apply").click();
    await expect(dlg).toBeHidden();
    await expect(panel.getByTestId("slot-boss1")).toContainText("BOSS-S2");
    if (DIR) { await panel.evaluate((e) => e.scrollIntoView({ block: "start" })); await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/cards-boss-panel.png` }); }
    await panel.getByTestId("card-remove-boss1").click();
    await chg.getByTestId("card-change-apply").click();
    await expect(chg).toBeHidden({ timeout: 15_000 });
    await expect(panel.getByTestId("slot-boss1")).not.toContainText("BOSS-S2");
  } finally {
    await clean();
  }
});
