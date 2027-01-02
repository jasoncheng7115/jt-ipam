/**
 * 接線圖：照真正佈線的順序，在畫面上把兩座機櫃接完（使用者 2027-01-02「儘快讓它完善」）。
 * 資料只先放設備，線全部用點的：配線架到交換器、主機雙線、跨櫃上行、兩台 PDU 各接一顆電源，再匯出，最後重新整理核對。
 */
import { readFileSync } from "node:fs";
import { test, expect, type Page } from "@playwright/test";
import { still } from "./helpers/still";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "", DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(420_000);
test.use({ actionTimeout: 20_000, viewport: { width: 1680, height: 1050 }, deviceScaleFactor: 1.5 });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(USER);
  await page.getByPlaceholder(/密碼|Password/).fill(PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}

test("接線圖：兩座機櫃從頭接到完", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` }, sfx = Date.now().toString(36).slice(-4);
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const room = await ownRoom(get, post, "rack-wiring-room"), made: string[] = [], racks: string[] = [], known = new Map<string, string>();
  const model = async (vendor: string, name: string) => {
    const key = `${vendor} ${name}`; if (known.has(key)) return known.get(key)!;
    const hit = (await get(`/device-models/library?q=${encodeURIComponent(key)}&page_size=50`)).items.find((x: { model: string }) => x.model === name);
    expect(hit, key).toBeTruthy();
    const id = (await post("/device-models/from-library", { slug: hit.slug })).id as string; known.set(key, id); return id;
  };
  const errors: string[] = []; page.on("pageerror", (e) => errors.push(e.message));
  try {
    for (const n of ["A", "B"]) racks.push((await post("/racks", { name: `HQ-${n}-${sfx}`, location_id: room, u_height: 24, width_mm: 800 })).id);
    const dev = async (name: string, rack: number, u: number, h: number, type: string, vendor: string, m: string, more: object = {}) => { const d = (await post("/devices", { name: `${name}-${sfx}`, type, rack_id: racks[rack], u_position: u, u_size: h, device_model_id: await model(vendor, m), ...more })).id as string; made.push(d); return d; };
    const PP = ["Ubiquiti", "UniFi Patch Panel 24"] as const;
    const pick = async () => { for (const [v, q] of [PP, ["Panduit", "24"], ["Generic", "24"]] as const) { const x = (await get(`/device-models/library?q=${encodeURIComponent(`${v} patch ${q}`)}&page_size=50`)).items[0]; if (x) return [x.manufacturer, x.model] as [string, string]; } return null; };
    const panel = await pick();
    const fw = await dev("fw1", 0, 24, 1, "firewall", "Fortinet", "FortiGate 200F"), core = await dev("core1", 0, 22, 1, "switch", "Cisco", "Catalyst 9300-48P");
    const srv: string[] = []; for (const i of [0, 1, 2, 3]) srv.push(await dev(`esx0${i + 1}`, 0, 16 - i * 2, 1, "server", "Dell", "PowerEdge R650"));
    const pa = await dev("pdu-a1", 0, 3, 1, "pdu", "APC", "AP7921B", { rack_face: "rear" }), pb = await dev("pdu-b1", 0, 1, 1, "pdu", "APC", "AP7921B", { rack_face: "rear" });
    const acc = await dev("acc1", 1, 22, 1, "switch", "Cisco", "Catalyst 9200L-48P-4G"), big = await dev("nas1", 1, 14, 2, "server", "Dell", "PowerEdge R760");
    const qa = await dev("pdu-a2", 1, 3, 1, "pdu", "APC", "AP7921B", { rack_face: "rear" }), qb = await dev("pdu-b2", 1, 1, 1, "pdu", "APC", "AP7921B", { rack_face: "rear" });
    const pp = panel ? await dev("pp1", 1, 24, 1, "patch_panel", panel[0], panel[1]) : null;

    await login(page);
    await page.goto(`/racks/wiring?rack=${racks[0]}&rack=${racks[1]}`);
    const canvas = page.getByTestId("wiring-canvas"), lines = canvas.locator("[data-cable]"), dlg = page.getByTestId("wiring-connect"), face = (n: string) => page.locator(".n-radio-button", { hasText: new RegExp(`^${n}$`) }).click();
    await expect(canvas.locator("[data-hole]").first()).toBeVisible({ timeout: 40_000 });
    await face("正面＋背面"); await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/room-0.png` });
    await page.getByTestId("wiring-mode").click(); await still(canvas);
    const names = async (d: string) => canvas.locator(`[data-hole^="${d}|"]`).evaluateAll((l) => l.map((x) => x.getAttribute("data-hole")!.split("|")[1]));
    const hole = (d: string, n: string | number) => (typeof n === "number" ? canvas.locator(`[data-hole^="${d}|"]`).nth(n) : canvas.locator(`[data-hole="${d}|${n}"]`)).first();
    let n = 0;
    const join = async (a: [string, string | number], b: [string, string | number], count: number, label: string, shot?: string) => {
      await hole(...a).click(); await hole(...b).click(); await expect(dlg).toBeVisible();
      if (count > 1) await dlg.getByTestId("wiring-count").locator("input").fill(String(count));
      await dlg.getByTestId("cable-label").locator("input").fill(label);
      if (shot) { await page.waitForTimeout(400); await page.screenshot({ path: `${DIR}/${shot}.png` }); }
      await dlg.getByTestId("wiring-connect-ok").click(); n += count; await expect(lines).toHaveCount(n); await expect(dlg).toHaveCount(0); await page.keyboard.press("Escape");
    };
    const nic = (await names(srv[0])).filter((x) => !/^outlet|^power|idrac|mgmt|con|usb|vga/i.test(x));
    for (const [i, s] of srv.entries()) { await join([s, nic[0]], [core, i * 2], 1, `ESX${i + 1}-1`); await join([s, nic[1] ?? nic[0]], [core, i * 2 + 1], 1, `ESX${i + 1}-2`); }
    await join([fw, 2], [core, 40], 1, "FW-1");
    await join([core, 41], [acc, 40], 2, "UP-01", "room-dialog");
    if (pp) await join([pp, 0], [acc, 0], 12, "PP-01");
    await page.mouse.move(5, 5); await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/room-1-net.png` });

    // 接錯一整批：按一次復原，十二條一起拿掉；再接回去
    if (pp) {
      await page.getByTestId("wiring-undo").click(); await expect(lines).toHaveCount(n -= 12);
      await join([pp, 0], [acc, 0], 12, "PP-01");
    }
    // 兩座的正背面排成一排會很小：自動分成上下兩排，整張都在畫面裡，線都在機櫃外面走
    const rows = await canvas.locator("[data-panel] > rect, [data-panel] text").evaluateAll((l) => new Set(l.filter((x) => x.tagName === "text").map((x) => Math.round(x.getBoundingClientRect().top))).size);
    const wrap = page.locator(".wc-wrap");
    expect(await wrap.evaluate((e) => [e.scrollWidth - e.clientWidth, e.scrollHeight - e.clientHeight])).toEqual([0, 0]);
    expect((await canvas.boundingBox())!.height).toBeGreaterThan(500);

    // 電力：每台的兩顆電源分到 A、B 兩台 PDU
    await page.getByTestId("wiring-layer").locator(".n-radio-button", { hasText: "電力線" }).click(); await expect(lines).toHaveCount(0); await still(canvas);
    const out = (d: string, k: number) => canvas.locator(`[data-hole^="${d}|outlet:"]`).nth(k), psu = (d: string, k: number) => canvas.locator(`[data-hole^="${d}|power:"]`).nth(k);
    let p = 0; const plug = async (o: [string, number], q: [string, number]) => { await out(...o).click(); await psu(...q).click(); await expect(lines).toHaveCount(++p); await page.keyboard.press("Escape"); };
    for (const [i, s] of srv.entries()) { await plug([pa, i], [s, 0]); await plug([pb, i], [s, 1]); }
    await plug([qa, 0], [big, 0]); await plug([qb, 0], [big, 1]);
    for (const [k, [a, b, d]] of ([[pa, pb, core], [qa, qb, acc]] as const).entries()) { const have = await canvas.locator(`[data-hole^="${d}|power:"]`).count(); if (have) await plug([a, 5], [d, 0]); if (have > 1) await plug([b, 5], [d, 1]); }
    await page.mouse.move(5, 5); await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/room-2-power.png` });
    await page.getByTestId("wiring-layer").locator(".n-radio-button", { hasText: "全部" }).click(); await expect(lines).toHaveCount(n + p); await expect(page.getByTestId("wiring-keys").locator('[data-key="color"]')).toHaveCount(1); await page.getByTestId("wiring-mode").click();
    await page.mouse.move(5, 5); await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/room-3-all.png` });
    await face("正面"); await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/room-4-front.png` });
    await face("背面"); await page.waitForTimeout(500); await page.screenshot({ path: `${DIR}/room-5-rear.png` });
    await face("正面＋背面"); await still(canvas);

    // 匯出：在 draw.io 打得開的檔案（人看過的圖在發版前另外用 draw.io 開）
    for (const label of ["draw.io", "SVG", "PNG"]) {
      await page.getByTestId("wiring-export").click(); await still(page.locator(".n-dropdown-menu"));
      const [d] = await Promise.all([page.waitForEvent("download"), page.locator(".n-dropdown-option", { hasText: label }).click()]);
      const to = `${DIR}/room.${label === "draw.io" ? "drawio" : label.toLowerCase()}`; await d.saveAs(to); await expect(page.locator(".n-dropdown-menu")).toHaveCount(0);
      if (label === "draw.io") expect(readFileSync(to, "utf8").match(/edge="1"/g)).toHaveLength(n + p);
    }
    await page.reload(); await expect(lines.first()).toBeVisible({ timeout: 30_000 });
    const w = await get(`/wiring?rack_id=${racks[0]}&rack_id=${racks[1]}`); expect([w.cables.length, w.power_cables.length]).toEqual([n, p]);
    await page.emulateMedia({ colorScheme: "dark" }); await page.setViewportSize({ width: 1280, height: 720 }); await page.waitForTimeout(600); await page.screenshot({ path: `${DIR}/room-6-dark.png` });
    expect(errors).toEqual([]);
  } finally {
    for (const id of racks) { const w = await get(`/wiring?rack_id=${id}`); for (const c of w.power_cables ?? []) await request.delete(`/api/v1/wiring/power/${c.id}`, { headers }); for (const c of w.cables ?? []) await request.delete(`/api/v1/cables/${c.id}`, { headers }); }
    for (const d of made) await request.delete(`/api/v1/devices/${d}`, { headers });
    for (const id of racks) await request.delete(`/api/v1/racks/${id}`, { headers });
  }
});
