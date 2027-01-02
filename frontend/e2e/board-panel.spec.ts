/** 主機板的背板：裝置頁挑範本、拖拉與改名、儲存；接線圖上按機殼的開口選主機板，再把線接到那一孔。自己建資料、跑完刪掉。 */
import { test, expect, type Page } from "@playwright/test";
import { still } from "./helpers/still";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "", DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(240_000);
test.use({ actionTimeout: 20_000, viewport: { width: 1500, height: 1050 }, deviceScaleFactor: 1.5 });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}

const theme = async (page: Page, v: "light" | "dark") => { const t = await page.request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } }); await page.request.patch("/api/v1/me/preferences", { headers: { Authorization: `Bearer ${(await t.json()).access_token}` }, data: { theme: v } }); await page.evaluate((x) => localStorage.setItem("theme", x), v); };

test("主機板背板：挑範本、改排列、接線", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` }, sfx = Date.now().toString(36);
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const model = async (vendor: string, name: string) => {
    const hit = (await get(`/device-models/library?q=${encodeURIComponent(`${vendor} ${name}`)}&page_size=50`)).items.find((x: { model: string }) => x.model === name);
    expect(hit, `${vendor} ${name}`).toBeTruthy();
    return (await post("/device-models/from-library", { slug: hit.slug })).id as string;
  };
  const made: string[] = []; let rack = "";
  try {
    rack = (await post("/racks", { name: `bp-${sfx}`, location_id: await ownRoom(get, post, "board-panel"), u_height: 14, width_mm: 600 })).id;
    const dev = async (name: string, u: number, size: number, type: string, vendor: string, m: string, face = "front") => { const d = (await post("/devices", { name: `${name}-${sfx}`, type, vendor, model: m, rack_id: rack, u_position: u, u_size: size, rack_face: face, device_model_id: await model(vendor, m) })).id as string; made.push(d); return d; };
    const pc = await dev("pc", 1, 4, "server", "SilverStone", "RM42-502"), pc2 = await dev("pc2", 6, 4, "server", "Chenbro", "RM42300");
    const sw = await dev("sw", 12, 1, "switch", "Cisco", "Catalyst 9200L-48P-4G", "rear");
    const ports = async (id: string) => (await get(`/device-ports?device_id=${id}`)).map((p: { name: string }) => p.name).sort();
    const cards = async (id: string) => (await get(`/devices/${id}/cards`)).bays.find((b: { key: string }) => b.key === "mb1").card;

    // 裝置頁：空的開口按下去挑主機板
    await login(page);
    await page.evaluate(() => localStorage.setItem("jt.plateStyle", "real"));
    await page.goto(`/devices/${pc}`);
    const panel = page.getByTestId("device-cards"), dlg = page.getByTestId("board-picker");
    await panel.getByTestId("card-install-mb1").click();
    // 先畫前面的，捲到底再接著畫；型號庫有幾千塊，全部捲完太久，所以只選一家捲到最後一片
    const builtin = (await get("/card-models?kind=mb")).builtin as { model: string }[], tiles = dlg.locator("[data-testid^='board-pick-mb-']");
    const bottom = () => dlg.locator(".bp-scroll").evaluate((e) => { e.scrollTop = e.scrollHeight; });
    await expect(tiles.first()).toBeVisible(); const first = await tiles.count(); expect(first).toBeLessThan(builtin.length);
    await expect(async () => { await bottom(); expect(await tiles.count()).toBeGreaterThan(first); }).toPass({ timeout: 30_000, intervals: [50] });
    const jetway = builtin.filter((c) => /^jetway /i.test(c.model)).length; expect(jetway).toBeGreaterThan(first);
    await dlg.getByTestId("board-maker").locator("input").fill("Jetway"); await page.locator(".n-base-select-option", { hasText: /^Jetway/ }).click();
    await expect(tiles.first()).toContainText("Jetway");
    await expect(async () => { await bottom(); expect(await tiles.count()).toBe(jetway); }).toPass({ timeout: 30_000, intervals: [50] });
    await dlg.getByTestId("board-maker").hover(); await dlg.getByTestId("board-maker").locator(".n-base-clear__clear").click(); await page.keyboard.press("Tab");
    await dlg.getByTestId("board-maker").click(); await dlg.getByTestId("board-maker").locator("input").fill("Supermicro"); await page.locator(".n-base-select-option", { hasText: /^Supermicro/ }).click();
    await expect(dlg.getByTestId("board-pick-mb-d-2x1g")).toHaveCount(0); await expect(tiles.first()).toContainText("Supermicro");
    await page.screenshot({ path: `${DIR}/rack-wiring-board-maker.png` });
    await dlg.getByTestId("board-maker").hover(); await dlg.getByTestId("board-maker").locator(".n-base-clear__clear").click(); await page.keyboard.press("Tab");
    await page.screenshot({ path: `${DIR}/rack-wiring-board-pick.png` });
    await dlg.getByTestId("board-search").locator("input").fill("sfp+ ipmi"); await expect(dlg.getByTestId("board-pick-mb-d-2x1g")).toHaveCount(0); await expect(dlg.locator("[data-testid^='board-pick-mb-s']").first()).toBeVisible();
    await dlg.getByTestId("board-search").locator("input").fill("");
    await dlg.getByTestId("board-pick-mb-d-2x1g").click();
    await expect(dlg.getByTestId("fx-create")).toContainText("LAN 1 / LAN 2");
    // 加一孔 SFP、改名、改速率；拖到右邊；連接埠名稱重複時存不了
    await dlg.getByTestId("board-add-sfp").click();
    const name = dlg.getByTestId("board-port-name").locator("input");
    await expect(name).toHaveValue("SFP 1");
    await name.fill("LAN 1");
    await expect(dlg.getByTestId("card-plan-error")).toContainText("同一個名稱");
    await expect(dlg.getByTestId("board-apply")).toBeDisabled();
    await name.fill("10G");
    await dlg.getByTestId("board-port-speed").click();
    await page.locator(".n-base-select-option", { hasText: /^10G$/ }).click();
    const part = dlg.locator("[data-testid^='board-part-'].on"), a = (await part.boundingBox())!;
    await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2); await page.mouse.down(); await page.mouse.move(a.x + a.width / 2 + 60, a.y + a.height / 2 - 40, { steps: 6 }); await page.mouse.up();
    const b = (await part.boundingBox())!;
    expect(Math.abs(b.x - a.x - 60)).toBeLessThan(14);                                // 可能貼齊旁邊的零件
    // 靠近 LAN 1：自動對齊同一排，並畫出對齊線
    const lan = (await dlg.locator("[data-testid^='board-part-'][aria-label='LAN 1']").boundingBox())!, sfp = (await part.boundingBox())!;
    await page.mouse.move(sfp.x + sfp.width / 2, sfp.y + sfp.height / 2); await page.mouse.down(); await page.mouse.move(sfp.x + sfp.width / 2, lan.y + lan.height / 2 + 4, { steps: 6 });
    await expect(dlg.getByTestId("board-guide")).not.toHaveCount(0);
    await page.screenshot({ path: `${DIR}/rack-wiring-board-snap.png` });
    await page.mouse.up(); await expect(dlg.getByTestId("board-guide")).toHaveCount(0);
    const now = (await part.boundingBox())!; expect(Math.abs(now.y + now.height / 2 - lan.y - lan.height / 2)).toBeLessThan(1);
    await dlg.getByTestId("board-undo").click(); await dlg.locator("[data-testid^='board-part-']").last().click();
    await dlg.getByTestId("board-undo").click();
    expect(Math.abs((await dlg.locator("[data-testid^='board-part-']").last().boundingBox())!.x - a.x)).toBeLessThan(3);
    await dlg.getByTestId("board-name").locator("input").fill("ASUS e2e board");
    await expect(dlg.getByTestId("fx-create")).toContainText("LAN 1 / LAN 2 / 10G");
    await page.screenshot({ path: `${DIR}/rack-wiring-board-edit.png` });
    expect(await ports(pc)).toEqual([]);                                             // 預覽不寫入
    await dlg.getByTestId("board-apply").click();
    await expect(dlg).toBeHidden();
    await expect(panel.getByTestId("slot-mb1")).toContainText("ASUS e2e board");
    expect(await ports(pc)).toEqual(["10G", "LAN 1", "LAN 2"]);
    await expect(panel.locator("tbody tr").first()).toContainText("主機板");             // 主機板排在最前面
    await expect(panel.locator("[data-socket^='mb1-']")).toHaveCount(3);
    await panel.scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${DIR}/rack-wiring-board-device.png` });

    // 接線圖：另一台還沒選主機板，按開口就選；選完馬上有孔可以接
    await page.goto(`/racks/wiring?rack=${rack}`);
    const canvas = page.getByTestId("wiring-canvas");
    await expect(canvas).toBeVisible({ timeout: 30_000 });
    await page.locator(".n-radio-button", { hasText: /^背面$/ }).click();
    await expect(canvas.locator("[data-board]")).toHaveCount(0);                       // 檢視模式不出現
    await page.getByTestId("wiring-mode").click(); await still(page.getByTestId("wiring-canvas"));
    await expect(canvas.locator("[data-board]")).toHaveCount(2);
    await page.screenshot({ path: `${DIR}/rack-wiring-board-empty.png` });
    await canvas.locator(`[data-board="${pc2}"]`).click();
    await dlg.getByTestId("board-search").locator("input").fill("ipmi, 2 x rj45 1g");
    await dlg.getByTestId("board-pick-mb-s-2x1g").click();
    await expect(dlg.getByTestId("fx-create")).toContainText("IPMI");
    await dlg.getByTestId("board-apply").click();
    await expect(dlg).toBeHidden();
    const hole = (d: string, n: string) => canvas.locator(`[data-hole^="${d}|"][data-port="${n}"]`);
    await expect(hole(pc2, "IPMI")).toHaveCount(1);
    await hole(pc2, "LAN 1").click();
    await canvas.locator(`[data-hole^="${sw}|"]`).first().click();
    await page.screenshot({ path: `${DIR}/rack-wiring-board-connect.png` });
    await page.getByTestId("wiring-connect-ok").click();
    await expect(canvas.locator("[data-cable]")).toHaveCount(1);
    // 改板：LAN 1 接著線，換成別的範本時埠與線都跟著
    await expect(async () => {                                                        // 接線的視窗收起來的那一瞬間點不到
      const rect = (await canvas.locator(`[data-board="${pc2}"] rect`).boundingBox())!;
      await page.mouse.click(rect.x + rect.width - 8, rect.y + 8);
      await expect(dlg).toBeVisible({ timeout: 1500 });
    }).toPass();
    await dlg.getByTestId("board-search").locator("input").fill("ipmi, 4 x rj45 1g");
    await dlg.getByTestId("board-pick-mb-s-4x1g").click();
    await expect(dlg.getByTestId("fx-create")).toContainText("LAN 3");
    await dlg.getByTestId("board-apply").click();
    await expect(dlg).toBeHidden();
    await expect(hole(pc2, "LAN 4")).toHaveCount(1);
    await expect(canvas.locator("[data-cable]")).toHaveCount(1);
    expect((await cards(pc2)).ports.find((p: { name: string }) => p.name === "LAN 1").cables).toHaveLength(1);
    await page.screenshot({ path: `${DIR}/rack-wiring-board-done.png` });

    // 機殼的擴充槽裝網路卡：卡上的孔在圖上、接得到；放在機櫃頂端的交換器也畫出來、一樣能接
    const nic = (await post(`/devices/${pc}/cards`, { bay_key: "pcie3", card: { builtin: "rj1g-2" } })) && (await get(`/devices/${pc}/cards`)).bays.find((x: { key: string }) => x.key === "pcie3").card.ports[0].name as string;
    const roof = (await post("/devices", { name: `roof-${sfx}`, type: "switch", vendor: "Cisco", model: "Catalyst 9200L-48P-4G", rack_id: rack, side_mount: "top", rack_slot: 0, rack_slot_span: 60, u_size: 1, rack_face: "rear", device_model_id: await model("Cisco", "Catalyst 9200L-48P-4G") })).id as string; made.push(roof);
    // 直立在側邊的 PDU：照實際的樣子立著，網路孔點得到
    const pdu = (await post("/devices", { name: `pdu-${sfx}`, type: "pdu", vendor: "APC", model: "AP8853", rack_id: rack, side_mount: "right", side_col: 0, side_u: 1, side_len: 14, rack_face: "rear", device_model_id: await model("APC", "AP8853") })).id as string; made.push(pdu);
    await page.reload();
    await page.locator(".n-radio-button", { hasText: /^背面$/ }).click();
    await expect(canvas.locator(`[data-hole^="${roof}|"]`).first()).toBeVisible();
    await page.getByTestId("wiring-mode").click(); await still(page.getByTestId("wiring-canvas"));
    await hole(pc, nic).click();
    await canvas.locator(`[data-hole^="${roof}|"]`).nth(4).click();
    await page.getByTestId("wiring-connect-ok").click();
    await expect(canvas.locator("[data-cable]")).toHaveCount(2);
    await expect(async () => {                                                        // 視窗收起來的那一瞬間點不到
      await hole(pc, "LAN 1").click({ timeout: 1500 }); await canvas.locator(`[data-hole="${pdu}|Network"]`).click({ timeout: 1500 });
      await expect(page.getByTestId("wiring-connect-ok")).toBeVisible({ timeout: 1500 });
    }).toPass();
    await page.getByTestId("wiring-connect-ok").click();
    await expect(canvas.locator("[data-cable]")).toHaveCount(3);
    await page.screenshot({ path: `${DIR}/rack-wiring-board-nic.png` });

    // 整合回報的 eno9 接著線、看不出在哪一孔：把線頭拖到主機板的孔就是它，線不動；復原後各歸各位；放在空插槽上就選網卡，再點是哪一孔
    const eno = (await post("/device-ports", { device_id: pc, name: "eno9", type: "network" })).id as string, gi = (await get(`/device-ports?device_id=${sw}`)).map((p: { name: string }) => p.name);
    await post("/cables/connect", { a_port_id: eno, b_port_id: (await post("/device-ports", { device_id: sw, name: "Gi1/0/40", type: "network" })).id, type: "cat6", label: "ENO9" });
    expect(gi).not.toContain("Gi1/0/40");
    await page.reload();
    await page.locator(".n-radio-button", { hasText: /^背面$/ }).click();
    await page.getByTestId("wiring-mode").click(); await still(page.getByTestId("wiring-canvas"));
    // 要接的孔離圖的下緣只有 20 px：停在孔上時圖不可以自動捲走（曾經因此接到別的孔）
    await expect(hole(pc, "LAN 2")).toHaveCount(1); await page.waitForTimeout(300);
    await hole(pc, "LAN 2").evaluate((el) => { const w = el.closest(".wc-wrap")!; w.scrollTop += el.getBoundingClientRect().bottom + 20 - w.getBoundingClientRect().bottom; });
    const grip = canvas.locator("[data-grip]"), mid = async (l: ReturnType<Page["locator"]>) => { const q = (await l.boundingBox())!; return [q.x + q.width / 2, q.y + q.height / 2] as const; };
    await expect(grip).toHaveCount(1); await expect(page.getByTestId("wiring-keys")).toContainText("拖到實際的孔");
    const pull = async (to: ReturnType<Page["locator"]>, shot?: string) => { await page.mouse.move(...(await mid(grip))); await page.mouse.down(); const [x, y] = await mid(to); await page.mouse.move(x - 30, y - 20, { steps: 5 }); await expect(page.getByTestId("wiring-moving")).toBeVisible(); { const q = await mid(to); expect(Math.hypot(q[0] - x, q[1] - y)).toBeLessThan(1); } await page.mouse.move(x, y, { steps: 3 }); if (shot) await page.screenshot({ path: `${DIR}/${shot}.png` }); await page.waitForTimeout(400); await page.mouse.up(); };
    await pull(hole(pc, "LAN 2"), "rack-wiring-pin");
    await expect(hole(pc, "eno9")).toHaveCount(1); await expect(grip).toHaveCount(0); expect(await ports(pc)).not.toContain("LAN 2");
    await expect(canvas.locator("[data-cable]")).toHaveCount(4);
    await page.getByTestId("wiring-undo").last().click();
    await expect(hole(pc, "LAN 2")).toHaveCount(1); await expect(grip).toHaveCount(1); expect(await ports(pc)).toContain("eno9");
    await pull(canvas.locator(`[data-slot="${pc}|pcie5"]`), "rack-wiring-slot");
    const cards2 = page.getByTestId("card-picker");
    await cards2.getByTestId("card-pick-rj1g-2").click(); await expect(cards2.getByTestId("fx-create")).toBeVisible();
    await cards2.getByTestId("card-apply").click(); await expect(cards2).toBeHidden();
    await expect(page.getByTestId("wiring-message")).toContainText("eno9");
    await hole(pc, "PCIe5-1").click();
    await expect(hole(pc, "eno9")).toHaveCount(1); await expect(grip).toHaveCount(0);
    const row = (await get(`/device-ports?device_id=${pc}`)).find((p: { id: string }) => p.id === eno); expect([row.name, row.card_slot, row.cable_label]).toEqual(["eno9", "PCIe5-1", "ENO9"]);
    // 正面的 5.25 吋槽：按一下挑抽取架，裝好再按是更換
    const bay = async () => (await get(`/devices/${pc}/cards`)).bays.find((b: { key: string }) => b.key === "od1").card?.card.model ?? null;
    await page.getByTestId("wiring-face").getByText("正面", { exact: true }).click();
    const od = canvas.locator(`[data-slot="${pc}|od1"]`);
    await od.click(); await cards2.getByTestId("card-pick-od-4x2.5").click(); await page.screenshot({ path: `${DIR}/rack-wiring-bay-pick.png` });
    await cards2.getByTestId("card-apply").click(); await expect(cards2).toHaveCount(0); expect(await bay()).toBe('4 x 2.5" hot-swap');
    await od.click(); await cards2.getByTestId("card-find").locator("input").fill("usb audio"); await expect(cards2.getByTestId("card-pick-od-4x2.5")).toHaveCount(0); await cards2.getByTestId("card-pick-od-usb").click(); await cards2.getByTestId("card-apply").click(); await expect(cards2).toHaveCount(0); expect(await bay()).toBe("Front USB and audio panel");
    await canvas.locator(`[data-slot="${pc}|od2"]`).click(); await cards2.getByTestId("card-pick-od-fan").click(); await cards2.getByTestId("card-apply").click(); await expect(cards2).toHaveCount(0);
    await page.screenshot({ path: `${DIR}/rack-wiring-bay.png` });
    await page.mouse.move(5, 5); await page.screenshot({ path: `${DIR}/rack-wiring-pinned.png` });

    // 手機寬度與深色主題：挑範本與修改都在畫面裡
    await theme(page, "dark");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/devices/${pc}`);
    await panel.getByTestId("card-replace-mb1").click();
    await expect(dlg.getByTestId("board-apply")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
    const db = (await dlg.boundingBox())!; expect(db.x + db.width).toBeLessThanOrEqual(391);
    await page.screenshot({ path: `${DIR}/rack-wiring-board-phone.png` });
    await dlg.getByTestId("board-apply").scrollIntoViewIfNeeded();
    await page.screenshot({ path: `${DIR}/rack-wiring-board-phone2.png` });
    await page.setViewportSize({ width: 1500, height: 1050 });
    await page.goto(`/racks/wiring?rack=${rack}`);
    await expect(canvas.locator("[data-cable]").first()).toBeVisible();
    await page.screenshot({ path: `${DIR}/rack-wiring-board-dark.png` });
  } finally {
    await request.patch("/api/v1/me/preferences", { headers, data: { theme: "light" } });
    for (const d of made) await request.delete(`/api/v1/devices/${d}`, { headers });
    if (rack) await request.delete(`/api/v1/racks/${rack}`, { headers });
  }
});
