/**
 * 接線圖：網路線、電力線、全部分開看；點設備只看它的線；按住空白鍵拖曳；點兩個孔接電源、改接、拔掉；匯出的各種格式。
 */
import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { still } from "./helpers/still";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "", DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(240_000);
test.use({ launchOptions: { ignoreDefaultArgs: ["--hide-scrollbars"] }, actionTimeout: 20_000, viewport: { width: 1500, height: 1050 }, deviceScaleFactor: 1.5 });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}

test("接線圖：電力線、點設備、空白鍵拖曳、匯出", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` }, sfx = Date.now().toString(36);
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const room = await ownRoom(get, post, "rack-wiring-power"), made: string[] = [];
  const model = async (vendor: string, name: string) => {
    const hit = (await get(`/device-models/library?q=${encodeURIComponent(`${vendor} ${name}`)}&page_size=50`)).items.find((x: { model: string }) => x.model === name);
    expect(hit, `${vendor} ${name}`).toBeTruthy();
    return (await post("/device-models/from-library", { slug: hit.slug })).id as string;
  };
  const rack = (await post("/racks", { name: `wp-${sfx}`, location_id: room, u_height: 12, width_mm: 600 })).id as string;
  try {
    const sw = await model("Cisco", "Catalyst 9200L-48P-4G"), srvModel = await model("Dell", "PowerEdge R650"), pduModel = await model("APC", "AP7921B");
    const dev = async (name: string, u: number, type: string, id: string, more: object = {}) => { const d = (await post("/devices", { name: `${name}-${sfx}`, type, rack_id: rack, u_position: u, u_size: 1, device_model_id: id, ...more })).id as string; made.push(d); return d; };
    const sw1 = await dev("sw1", 12, "switch", sw), s1 = await dev("srv1", 9, "server", srvModel), s2 = await dev("srv2", 7, "server", srvModel);
    const pa = await dev("pdu-a", 3, "pdu", pduModel, { rack_face: "rear" }), pb = await dev("pdu-b", 1, "pdu", pduModel, { rack_face: "rear" });
    const port = async (device_id: string, name: string) => (await get(`/device-ports?device_id=${device_id}`)).find((x: { name: string }) => x.name === name)?.id ?? (await post("/device-ports", { device_id, name, type: "network" })).id as string;
    for (const [i, s] of [s1, s2].entries()) await post("/cables/connect", { a_port_id: await port(sw1, `Gi1/0/${i + 1}`), b_port_id: await port(s, "eno1"), type: "cat6", label: `NET-${i + 1}` });

    await login(page);
    await page.goto(`/racks/wiring?rack=${rack}`);
    const canvas = page.getByTestId("wiring-canvas"), layer = page.getByTestId("wiring-layer"), show = (n: string) => layer.locator(".n-radio-button", { hasText: n }).click(), lines = canvas.locator("[data-cable]"), wrap = page.locator(".wc-wrap");
    // 一開始只看網路線，沒有電源的孔
    await expect(lines).toHaveCount(2, { timeout: 30_000 });
    await page.locator(".n-radio-button", { hasText: "正面＋背面" }).click();
    await expect(canvas.locator(`[data-hole^="${pa}|outlet:"]`)).toHaveCount(0);

    // 點設備：只看它的線，其他的變淡；再點一次恢復
    await canvas.locator(`[data-device="${s1}"]`).first().click({ position: { x: 3, y: 3 } });
    await expect(page.getByTestId("wiring-device")).toContainText(`srv1-${sfx}`); await expect(page.getByTestId("wiring-focus")).not.toHaveCount(0);
    await expect(page.locator("[data-cable-row]")).toHaveCount(1); await page.waitForTimeout(300); await page.screenshot({ path: `${DIR}/wiring-device.png` });
    await page.getByTestId("wiring-device-all").click(); await expect(page.locator("[data-cable-row]")).toHaveCount(2); await expect(page.getByTestId("wiring-focus")).toHaveCount(0);
    // 收合右邊的線清單：圖變寬；點設備時說明浮在圖上，圖不跟著縮；重新整理還是收著
    const wide = async () => (await page.locator(".wc-wrap").boundingBox())!.width, before = await wide(), fold = page.getByTestId("wiring-list-toggle");
    await fold.click(); await expect(page.getByTestId("wiring-list")).toHaveCount(0); await expect.poll(wide).toBeGreaterThan(before + 300);
    await page.mouse.move(5, 5); await page.waitForTimeout(400); await page.screenshot({ path: `${DIR}/wiring-list-hidden.png` });
    const full = await wide(); await page.getByTestId("wiring-canvas").locator(`[data-device="${s1}"]`).first().click({ position: { x: 20, y: 6 } });
    await expect(page.getByTestId("wiring-device")).toBeVisible(); expect(await wide()).toBe(full); await page.waitForTimeout(300); await page.screenshot({ path: `${DIR}/wiring-list-float.png` });
    await page.getByTestId("wiring-device-all").click(); await page.reload(); await expect(page.getByTestId("wiring-canvas")).toBeVisible(); await expect(page.getByTestId("wiring-list")).toHaveCount(0);
    await fold.click(); await expect(page.locator("[data-cable-row]")).toHaveCount(2); expect(Math.abs((await wide()) - before)).toBeLessThan(2);
    // 圖下面那行字到卡片底部不留一大塊空白
    const line = (await page.getByTestId("wiring-message").boundingBox())!, cardBox = (await page.locator(".n-card", { has: page.getByTestId("wiring-canvas") }).first().boundingBox())!;
    expect(cardBox.y + cardBox.height - line.y - line.height).toBeLessThan(16);

    // 電力線：點插座再點電源就接好；同一邊的兩個孔不能接
    await show("電力線"); await expect(lines).toHaveCount(0);
    await page.getByTestId("wiring-mode").click(); await still(page.getByTestId("wiring-canvas"));
    const out = (d: string, n: number) => canvas.locator(`[data-hole^="${d}|outlet:"]`).nth(n), psu = (d: string, n: number) => canvas.locator(`[data-hole^="${d}|power:"]`).nth(n);
    await expect(psu(s1, 1)).toBeVisible(); expect(await canvas.locator(`[data-hole^="${pa}|outlet:"]`).count()).toBeGreaterThan(5);
    const plug = async (o: [string, number], p: [string, number], n: number) => { await out(...o).click(); await psu(...p).click(); await expect(lines).toHaveCount(n); await page.keyboard.press("Escape"); };
    await plug([pa, 0], [s1, 0], 1); await plug([pb, 0], [s1, 1], 2); await plug([pa, 1], [s2, 0], 3); await plug([pb, 1], [s2, 1], 4);
    await expect(page.getByTestId("wiring-keys").locator('[data-key="source"]')).toHaveCount(2);
    const power = async () => (await get(`/wiring?rack_id=${rack}`)).power_cables as { id: string; a: { device_id: string; port_name: string }; b: { device_id: string } }[];
    expect((await power()).map((c) => [c.a.device_id, c.b.device_id]).sort()).toEqual([[pa, s1], [pa, s2], [pb, s1], [pb, s2]].sort());
    await page.mouse.move(5, 5); await page.waitForTimeout(300); await page.screenshot({ path: `${DIR}/wiring-power.png` });
    // 視窗較窄：圖例在圖的上面排成一列、說明在圖的下面；「符合寬度」跟「匯出」一樣高
    await page.setViewportSize({ width: 1120, height: 800 }); await page.getByTestId("wiring-canvas").hover(); await page.locator(".wr-bar .n-slider").click({ position: { x: 60, y: 8 } }); await still(page.getByTestId("wiring-canvas"));
    const box = async (x: ReturnType<typeof page.locator>) => (await x.boundingBox())!, keysAt = await box(page.getByTestId("wiring-keys")), pic = await box(wrap), says = await box(page.getByTestId("wiring-message"));
    expect(keysAt.y + keysAt.height).toBeLessThanOrEqual(pic.y); expect(says.y).toBeGreaterThanOrEqual(pic.y + pic.height); expect(keysAt.height).toBeLessThan(30); expect(says.y + says.height).toBeLessThanOrEqual(800);
    for (const x of [page.getByTestId("wiring-fit"), page.getByTestId("wiring-shape").locator(".n-base-selection")]) expect(Math.abs((await box(x)).height - (await box(page.getByTestId("wiring-export"))).height)).toBeLessThanOrEqual(1);
    await page.mouse.move(5, 5); await page.waitForTimeout(300); await page.screenshot({ path: `${DIR}/wiring-narrow-edit.png` });
    await page.getByTestId("wiring-mode").click(); await page.waitForTimeout(400); await page.screenshot({ path: `${DIR}/wiring-narrow.png` }); await page.getByTestId("wiring-mode").click();
    await page.getByTestId("wiring-fit").click(); await page.setViewportSize({ width: 1500, height: 1050 }); await still(page.getByTestId("wiring-canvas"));
    // 改接到另一個插座、復原、拔掉
    const one = (await power()).find((c) => c.a.device_id === pa && c.b.device_id === s2)!;
    await page.locator(`[data-cable-row="${one.id}"]`).click(); await expect(page.getByTestId("wiring-edit")).toHaveCount(0);
    await page.getByTestId("wiring-move-A").click(); await out(pa, 4).click();
    await expect.poll(async () => (await power()).find((c) => c.id === one.id)!.a.port_name).not.toBe(one.a.port_name);
    await page.locator(".n-message", { hasText: "已改接到" }).getByTestId("wiring-undo").click(); await expect.poll(async () => (await power()).find((c) => c.id === one.id)!.a.port_name).toBe(one.a.port_name);
    await expect(page.getByTestId("wiring-unplug")).toBeVisible();                                  // 復原之後還是選著這一條
    await page.getByTestId("wiring-unplug").click(); await page.locator(".n-popconfirm__action button").last().click(); await expect(lines).toHaveCount(3);

    // 全部一起看；匯出
    await show("全部"); await expect(lines).toHaveCount(5); await page.mouse.move(5, 5); await page.waitForTimeout(300); await page.screenshot({ path: `${DIR}/wiring-all.png` });
    const save = async (label: string) => {
      await page.getByTestId("wiring-export").click(); await still(page.locator(".n-dropdown-menu"));      // 選單展開的動畫中按下去，會按在兩個選項之間
      const [d] = await Promise.all([page.waitForEvent("download"), page.locator(".n-dropdown-option", { hasText: label }).click()]);
      const to = `${DIR}/${d.suggestedFilename()}`; await d.saveAs(to); await expect(page.locator(".n-dropdown-menu")).toHaveCount(0); return to;
    };
    for (const f of ["SVG", "PNG", "Excel (.xlsx)", "OpenDocument (.ods)", "Markdown (.md)", "純文字"]) expect(readFileSync(await save(f)).length, f).toBeGreaterThan(300);
    const csv = readFileSync(await save("CSV"), "utf8"); expect(csv.trim().split(/\r?\n/)).toHaveLength(6); expect(csv).toContain(`pdu-a-${sfx}`); expect(csv).toContain("NET-1");
    const drawio = readFileSync(await save("draw.io"), "utf8"); expect(drawio).toContain("<mxfile"); expect(drawio.match(/edge="1"/g)).toHaveLength(5); expect(drawio).toContain(`name="srv1-${sfx}"`);

    // 按住空白鍵：在設備與孔上拖曳也只移動畫面
    await page.getByTestId("wiring-mode").click(); await still(page.getByTestId("wiring-canvas"));
    const slider = (await page.locator(".n-slider").first().boundingBox())!;
    await page.mouse.click(slider.x + slider.width * 0.9, slider.y + slider.height / 2);
    await expect.poll(() => wrap.evaluate((e) => e.scrollWidth - e.clientWidth)).toBeGreaterThan(200);
    await wrap.evaluate((e) => { e.scrollLeft = 100; e.scrollTop = 60; });
    const w = (await wrap.boundingBox())!, x = w.x + w.width / 2, y = w.y + w.height / 2;
    await page.mouse.move(x, y); await page.keyboard.down("Space"); await expect(page.locator(".wc--space")).toHaveCount(1);
    await page.mouse.down(); await page.mouse.move(x - 80, y - 40, { steps: 5 }); await page.mouse.up(); await page.keyboard.up("Space");
    expect(await wrap.evaluate((e) => [e.scrollLeft, e.scrollTop])).toEqual([180, 100].map((n) => expect.closeTo(n, -1)));
    await expect(page.locator(".wc--space")).toHaveCount(0); await expect(page.getByTestId("wiring-device")).toHaveCount(0); await expect(page.getByTestId("wiring-current")).toHaveCount(0);
  } finally {
    const w = await get(`/wiring?rack_id=${rack}`);
    for (const c of w.power_cables ?? []) await request.delete(`/api/v1/wiring/power/${c.id}`, { headers });
    for (const c of w.cables ?? []) await request.delete(`/api/v1/cables/${c.id}`, { headers });
    for (const d of made) await request.delete(`/api/v1/devices/${d}`, { headers });
    await request.delete(`/api/v1/racks/${rack}`, { headers });
  }
});
