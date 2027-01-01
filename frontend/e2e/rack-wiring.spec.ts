/**
 * 機櫃接線圖：線畫在真的插孔上、點兩個孔接線、一次接一排、拖線會記住、恢復自動、指定孔、跨櫃與背面。
 * 自己建兩座機櫃，跑完刪掉。截圖存到 E2E_SHOT_DIR（沒設就放 test-results）。
 */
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
const SW = ["Cisco", "Catalyst 9200L-48P-4G"], PP = ["Panduit", "Mini-Com Shielded Patch Panel (24 Port, 1RU)"], SRV = ["Dell", "PowerEdge R650"];

test("接線圖：看線、接線、拖線、指定孔", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` }, sfx = Date.now().toString(36);
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const room = await ownRoom(get, post, "rack-wiring"), made: string[] = [], racks: string[] = [];
  const model = async ([vendor, name]: string[]) => {
    const hit = (await get(`/device-models/library?q=${encodeURIComponent(`${vendor} ${name}`)}&page_size=50`)).items.find((x: { model: string }) => x.model === name);
    expect(hit, `${vendor} ${name}`).toBeTruthy();
    return (await post("/device-models/from-library", { slug: hit.slug })).id as string;
  };
  try {
    const ids = { sw: await model(SW), pp: await model(PP), srv: await model(SRV) };
    for (const n of ["A", "B"]) racks.push((await post("/racks", { name: `wr-${n}-${sfx}`, location_id: room, u_height: 20, width_mm: 600 })).id);
    const dev = async (name: string, rack: number, u: number, type: string, [vendor, m]: string[], id: string) => { const d = (await post("/devices", { name: `${name}-${sfx}`, type, vendor, model: m, rack_id: racks[rack], u_position: u, u_size: 1, device_model_id: id })).id; made.push(d); return d as string; };
    const sw = await dev("sw1", 0, 18, "switch", SW, ids.sw), pp = await dev("pp1", 0, 16, "patch_panel", PP, ids.pp), sw2 = await dev("sw2", 1, 18, "switch", SW, ids.sw);
    const srv = []; for (const i of [0, 1, 2, 3]) srv.push(await dev(`pve${i + 1}`, 0, 10 - i * 2, "server", SRV, ids.srv));
    // 整合回報的埠名：縮寫，而且主機的看不出是哪一孔
    const port = async (device_id: string, name: string, type = "network") => (await get(`/device-ports?device_id=${device_id}`)).find((x: { name: string }) => x.name === name)?.id ?? (await post("/device-ports", { device_id, name, type })).id as string;
    const wire = async (a: string, b: string, more: object) => (await post("/cables/connect", { a_port_id: a, b_port_id: b, type: "cat6", ...more })).id as string;
    const c1 = await wire(await port(sw, "Gi1/0/41"), await port(srv[0], "eno1"), { label: "PVE-1" }); await wire(await port(sw, "Gi1/0/42"), await port(srv[1], "eno1"), { label: "PVE-2", color: "red" });
    const up = await wire(await port(sw, "Te1/1/1").catch(() => port(sw, "Gi1/1/1")), await port(sw2, "Gi1/0/1"), { type: "fiber-mm", label: "UPLINK" });

    await login(page);
    await page.goto(`/racks?rack=${racks[0]}`);
    await page.getByTestId("rack-wiring").click();
    await expect(page).toHaveURL(new RegExp(`/racks/wiring\\?rack=${racks[0]}`));
    const canvas = page.getByTestId("wiring-canvas"), hole = (d: string, name: string) => canvas.locator(`[data-hole="${d}|${name}"]`);
    await expect(canvas.locator("[data-cable]")).toHaveCount(3, { timeout: 30_000 });
    await page.locator(".n-radio-button", { hasText: /^正面$/ }).click();
    await page.screenshot({ path: `${DIR}/rack-wiring-1.png` });

    // 放大到超出畫面：框的底（水平捲軸）在視窗裡，空白處按住可以拖動（使用者 2026-12-31）
    const slider = page.locator(".n-slider").first(), sb = (await slider.boundingBox())!, wrap = page.locator(".wc-wrap");
    await page.mouse.click(sb.x + sb.width * 0.6, sb.y + sb.height / 2);
    await expect.poll(() => wrap.evaluate((e) => e.scrollWidth - e.clientWidth)).toBeGreaterThan(50);
    await expect.poll(async () => { const c = (await wrap.boundingBox())!; return c.y + c.height; }).toBeLessThanOrEqual(1034);
    const wb = (await wrap.boundingBox())!;
    // 「+」「−」放大縮小：看到的中心留在原地
    {
      const centre = () => wrap.evaluate((e) => { const b = e.getBoundingClientRect(), z = e.querySelector(".wc-size")!.getBoundingClientRect(); return [(b.left + e.clientWidth / 2 - z.left) / z.width, (b.top + e.clientHeight / 2 - z.top) / z.height]; });
      await wrap.evaluate((e) => { e.scrollLeft = (e.scrollWidth - e.clientWidth) / 2; e.scrollTop = (e.scrollHeight - e.clientHeight) / 2; });
      const was = await centre(); await page.getByTestId("zoom-in").click(); await page.getByTestId("zoom-in").click();
      const mid = await centre(); expect(mid[0]).toBeCloseTo(was[0], 1); expect(mid[1]).toBeCloseTo(was[1], 1);
      await page.getByTestId("zoom-out").click(); await page.getByTestId("zoom-out").click();
    }
    // 整張卡片佔滿視窗高度，頁面本身不用捲
    await expect.poll(async () => { const c = (await page.locator(".n-card").first().boundingBox())!; return Math.round(c.y + c.height); }).toBe(1034);
    expect(await page.evaluate(() => [...document.querySelectorAll(".n-layout-scroll-container")].every((e) => e.scrollHeight - e.clientHeight < 2))).toBe(true);
    expect(await wrap.evaluate((e) => (e as HTMLElement).offsetHeight - e.clientHeight)).toBeGreaterThan(5);   // 水平捲軸看得到
    await page.screenshot({ path: `${DIR}/rack-wiring-zoom.png` });
    const [sx, sy] = await wrap.evaluate((e) => [e.scrollLeft, e.scrollTop]);
    await page.mouse.move(wb.x + 30, wb.y + 300); await page.mouse.down(); await page.mouse.move(wb.x - 60, wb.y + 260, { steps: 5 }); await page.mouse.up();
    expect(await wrap.evaluate((e) => [e.scrollLeft, e.scrollTop])).toEqual([sx + 90, sy + 40].map((n) => expect.closeTo(n, -1)));
    await page.getByRole("button", { name: "符合寬度" }).click();

    // 線的起點就是插孔的中心
    const end = await canvas.locator(`[data-cable="${c1}"] circle`).first().boundingBox(), sock = await canvas.locator(`[data-hole^="${sw}"][data-port="Gi1/0/41"]`).boundingBox();
    expect(Math.abs(end!.x + end!.width / 2 - sock!.x - sock!.width / 2)).toBeLessThan(1.5); expect(Math.abs(end!.y + end!.height / 2 - sock!.y - sock!.height / 2)).toBeLessThan(1.5);

    // 進來是檢視模式：點空孔、拖線都不會動到東西；按「編輯」才行（使用者 2027-01-01）
    const mode = page.getByTestId("wiring-mode"), hint = page.getByTestId("wiring-message");
    await expect(mode).toHaveText(/編輯/); await expect(page.getByTestId("wiring-shape")).toHaveCount(0); await expect(page.getByTestId("wiring-unplaced")).toHaveCount(0);
    await canvas.locator(`[data-hole^="${sw}"]`).nth(0).click(); await expect(hint).not.toContainText("再點另一個孔");
    await canvas.locator(`[data-hole^="${sw}"][data-port="Gi1/0/41"]`).click(); await expect(page.getByTestId("wiring-current")).toContainText("PVE-1");
    await expect(page.getByTestId("wiring-edit")).toHaveCount(0); await expect(page.getByTestId("wiring-move-A")).toHaveCount(0);
    await mode.click(); await expect(page.getByTestId("wiring-shape")).toBeVisible(); await still(canvas);

    // 抓住線頭拖到別的孔：改接；按復原接回來；右邊的「改接」再點孔也可以；已經有線的孔不能放
    const endOf = async () => { const c = (await get(`/wiring?rack_id=${racks[0]}`)).cables.find((x: { id: string }) => x.id === c1); return [c.a.port_name, c.b.port_name, c.label]; };
    const mid = async (n: string) => { const b = (await canvas.locator(`[data-hole^="${sw}"][data-port="${n}"]`).boundingBox())!; return [b.x + b.width / 2, b.y + b.height / 2] as const; };
    const drag = async (a: string, b: string, shot?: string) => { await page.mouse.move(...(await mid(a))); await page.mouse.down(); const [x, y] = await mid(b); await page.mouse.move(x - 20, y + 30, { steps: 4 }); await expect(page.getByTestId("wiring-moving")).toBeVisible(); if (shot) await page.screenshot({ path: `${DIR}/${shot}.png` }); await page.mouse.move(x, y, { steps: 4 }); await page.mouse.up(); await expect(page.getByTestId("wiring-moving")).toHaveCount(0); };
    const free = "GigabitEthernet1/0/20";
    // 伺服器存好了、畫面也換成新的接法，才能做下一步（只等伺服器的話，下一次拖曳看到的還是舊的線）
    const now = async (n: string) => { await expect.poll(endOf).toEqual([n, "eno1", "PVE-1"]); await expect(page.locator(`[data-cable-row="${c1}"]`)).toContainText(`${n.replace("GigabitEthernet", "Gi")} ↔`); await still(canvas); };
    await drag("Gi1/0/41", free, "rack-wiring-move");
    await expect(canvas.locator(`[data-hole^="${sw}"][data-port="${free}"]`)).toBeVisible(); await now(free);
    await page.getByTestId("wiring-undo").click(); await now("Gi1/0/41");
    await drag("Gi1/0/41", "Gi1/0/42"); await expect(page.locator(".n-message", { hasText: "已經接了線" }).first()).toBeVisible(); expect(await endOf()).toEqual(["Gi1/0/41", "eno1", "PVE-1"]);
    await page.getByTestId("wiring-move-A").click(); await expect(hint).toContainText("改接到哪個孔");
    await canvas.locator(`[data-hole^="${sw}"][data-port="${free}"]`).click(); await now(free);
    await drag(free, "Gi1/0/41"); await now("Gi1/0/41");
    await page.keyboard.press("Escape");

    // 點兩個孔、一次接 8 條
    const first = canvas.locator(`[data-hole^="${sw}"]`).nth(0);
    await first.click();
    await expect(page.getByTestId("wiring-message")).toContainText("再點另一個孔");
    await hole(pp, "01").click();
    const dlg = page.getByTestId("wiring-connect");
    await expect(dlg).toContainText("接線");
    await dlg.getByTestId("wiring-count").locator("input").fill("8");
    await dlg.getByTestId("cable-label").locator("input").fill("A-01");
    await dlg.getByTestId("wiring-connect-ok").hover();
    await page.screenshot({ path: `${DIR}/rack-wiring-2.png` });
    await dlg.getByTestId("wiring-connect-ok").click();
    await expect(canvas.locator("[data-cable]")).toHaveCount(11);
    const w = await get(`/wiring?rack_id=${racks[0]}`), labels = w.cables.map((c: { label: string }) => c.label).filter((x: string) => x.startsWith("A-"));
    expect(labels.sort()).toEqual(["A-01", "A-02", "A-03", "A-04", "A-05", "A-06", "A-07", "A-08"]);
    await page.mouse.move(5, 5);
    await page.screenshot({ path: `${DIR}/rack-wiring-3.png` });

    // 主機的孔在背面：只看正面時不硬接在正面，標籤寫明在背面；兩面一起看就直接接到背面那一台
    await expect(canvas.locator(`[data-tag="${c1}"]`)).toContainText("(背面)");
    await page.locator(".n-radio-button", { hasText: "正面＋背面" }).click();
    await expect(canvas.locator(`[data-tag="${c1}"]`)).toHaveCount(0);
    await expect(page.getByTestId("wiring-keys").locator('[data-key="color"]')).toHaveCount(3);

    // 選一條：其他的變淡；拖直的那一段，放開就記住；恢復自動
    await page.locator(`[data-cable-row="${c1}"]`).click();
    await expect(page.getByTestId("wiring-current")).toContainText("PVE-1");
    // 直的那一段的中間（線分成正面與背面兩半，直的在兩座中間）
    const grab = await canvas.locator(`[data-cable="${c1}"] path`).nth(2).evaluate((e: SVGPathElement) => {
      const n = e.getTotalLength(), at = e.getScreenCTM()!; let best = [0, 0], from = 0;
      for (let d = 2; d <= n; d += 2) { const a = e.getPointAtLength(d - 2), b = e.getPointAtLength(d); if (Math.abs(a.x - b.x) > 0.05) from = d; else if (d - from > best[1] - best[0]) best = [from, d]; }
      const q = e.getPointAtLength((best[0] + best[1]) / 2).matrixTransform(at); return { x: q.x, y: q.y };
    });
    await page.mouse.move(grab.x, grab.y); await page.mouse.down(); await page.mouse.move(grab.x + 12, grab.y, { steps: 4 }); await page.mouse.move(grab.x + 20, grab.y, { steps: 4 }); await page.mouse.up();
    await expect(page.getByTestId("wiring-auto")).toBeVisible();
    const kept = (await get(`/wiring?rack_id=${racks[0]}`)).cables.find((c: { id: string }) => c.id === c1);
    expect(kept.route.out_mm).toBeGreaterThan(10); expect(kept.status).toBe("connected");
    await page.screenshot({ path: `${DIR}/rack-wiring-4.png` });
    await page.getByTestId("wiring-auto").click();
    await expect(page.getByTestId("wiring-auto")).toHaveCount(0);

    // 放大後：從清單點線，圖捲到它的線頭；拖線頭到邊緣，圖跟著捲；放在空白處什麼都不變
    const sl = (await slider.boundingBox())!;                                          // 編輯模式多了選單，拉桿的位置不一樣
    await page.mouse.click(sl.x + sl.width * 0.9, sl.y + sl.height / 2);
    await expect.poll(() => wrap.evaluate((e) => e.scrollHeight - e.clientHeight)).toBeGreaterThan(400);
    await wrap.evaluate((e) => { e.scrollTop = e.scrollHeight; e.scrollLeft = 0; });
    await page.locator(`[data-cable-row="${c1}"]`).click(); await page.locator(`[data-cable-row="${c1}"]`).click();
    const seen = async () => { const a = (await wrap.boundingBox())!, d = (await canvas.locator(`[data-cable="${c1}"] circle`).first().boundingBox())!; return d.y > a.y && d.y < a.y + a.height && d.x > a.x && d.x < a.x + a.width; };
    await expect.poll(seen).toBe(true);
    const frame = (await wrap.boundingBox())!, was = await wrap.evaluate((e) => e.scrollTop), grip = await mid("Gi1/0/41");
    await page.mouse.move(...grip); await page.mouse.down(); await page.mouse.move(grip[0] + 20, grip[1] + 40, { steps: 3 }); await page.mouse.move(frame.x + frame.width / 2, frame.y + frame.height - 14, { steps: 4 });
    await expect.poll(() => wrap.evaluate((e) => e.scrollTop)).toBeGreaterThan(was + 150);
    await page.mouse.move(frame.x + frame.width / 2, frame.y + frame.height / 2); await page.mouse.up();
    expect(await endOf()).toEqual(["Gi1/0/41", "eno1", "PVE-1"]);
    await page.getByTestId("wiring-fit").click(); await page.keyboard.press("Escape");

    // 主機的 eno1：指定是背面的哪一孔
    await page.locator(".n-radio-button", { hasText: "正面＋背面" }).click();
    // 看不出是哪一孔的線頭（空心圓點）：直接拖到孔上就記住，線還是接在 eno1；復原後回到設備邊緣（使用者 2027-01-01）
    const eno = async () => (await get(`/wiring?rack_id=${racks[0]}`)).ports.find((p: { device_id: string; name: string }) => p.device_id === srv[1] && p.name === "eno1").model_port as string | null;
    const pve2 = (await get(`/wiring?rack_id=${racks[0]}`)).cables.find((c: { label: string }) => c.label === "PVE-2").id as string, dot = canvas.locator(`[data-grip="${pve2}"]`), socket = canvas.locator(`[data-hole^="${srv[1]}"]`).first();
    const db = (await dot.boundingBox())!, sb2 = (await socket.boundingBox())!;
    await page.mouse.move(db.x + db.width / 2, db.y + db.height / 2); await page.mouse.down(); await page.mouse.move(sb2.x, sb2.y + 20, { steps: 5 }); await page.mouse.move(sb2.x + sb2.width / 2, sb2.y + sb2.height / 2, { steps: 3 }); await page.mouse.up();
    await expect.poll(eno).not.toBeNull(); await expect(dot).toHaveCount(0);
    expect((await get(`/wiring?rack_id=${racks[0]}`)).cables.find((c: { id: string }) => c.id === pve2).b.port_name).toBe("eno1");
    await page.getByTestId("wiring-undo").last().click(); await expect.poll(eno).toBeNull(); await expect(dot).toHaveCount(1);
    await page.getByTestId("wiring-unplaced").getByRole("button", { name: new RegExp(`pve1-${sfx} eno1`) }).click();
    await expect(page.getByTestId("wiring-message")).toContainText("eno1");
    const target = canvas.locator(`[data-hole^="${srv[0]}"]`).first();
    await target.click();
    await expect(page.getByTestId("wiring-unplaced").getByRole("button", { name: new RegExp(`pve1-${sfx} eno1`) })).toHaveCount(0);
    await page.mouse.move(5, 5);
    await page.screenshot({ path: `${DIR}/rack-wiring-5.png` });

    // 跨櫃：兩座一起看
    await page.goto(`/racks/wiring?rack=${racks[0]}&rack=${racks[1]}`);
    await expect(canvas.locator("[data-cable]").first()).toBeVisible({ timeout: 30_000 });
    await mode.click(); await still(page.getByTestId("wiring-canvas"));
    await page.locator(".n-radio-button", { hasText: /^正面$/ }).click();
    await page.mouse.move(5, 5);
    await page.screenshot({ path: `${DIR}/rack-wiring-6.png` });
    // 接到畫面外的標籤：不被別條線穿過
    const crossed = () => canvas.evaluate((svg) => [...svg.querySelectorAll<SVGTextElement>("[data-tag]")].flatMap((x) => {
      const b = x.getBBox();
      return [...svg.querySelectorAll<SVGPathElement>("[data-cable]")].filter((g) => g.getAttribute("data-cable") !== x.dataset.tag).flatMap((g) => {
        const p = g.querySelector("path")!, n = p.getTotalLength();
        for (let d = 0; d < n; d += 4) { const q = p.getPointAtLength(d); if (q.x > b.x && q.x < b.x + b.width && q.y > b.y + 1 && q.y < b.y + b.height - 1) return [`${x.textContent} / ${g.getAttribute("data-cable")}`]; }
        return [];
      });
    }));
    await expect(canvas.locator("[data-tag]")).not.toHaveCount(0);
    expect(await crossed()).toEqual([]);

    // 跨櫃的線：從上面繞、從下面繞；單獨一條可以跟別條不一樣
    const edges = () => canvas.evaluate((svg, id) => { const g = svg.querySelector(`[data-cable="${id}"] path`) as SVGPathElement, f = [...svg.querySelectorAll<SVGGElement>("[data-panel]")].map((x) => x.querySelector("rect")!.getBBox()), b = g.getBBox();
      return { over: b.y < Math.min(...f.map((x) => x.y)), under: b.y + b.height > Math.max(...f.map((x) => x.y + x.height)) }; }, up);
    const pick = async (id: string, text: string) => { await page.getByTestId(id).click(); await page.locator(".n-base-select-option", { hasText: text }).last().click(); };
    expect(await edges()).toEqual({ over: false, under: false });
    await pick("wiring-cross", "從上面繞"); await expect.poll(edges).toEqual({ over: true, under: false });
    await page.waitForTimeout(400); await page.screenshot({ path: `${DIR}/rack-wiring-over.png` });
    await page.locator(`[data-cable-row="${up}"]`).click();
    await pick("wiring-cross-this", "從下面繞"); await expect.poll(edges).toEqual({ over: false, under: true });
    expect((await get(`/wiring?rack_id=${racks[0]}`)).cables.find((c: { id: string }) => c.id === up).route.cross).toBe("under");
    await page.waitForTimeout(400); await page.screenshot({ path: `${DIR}/rack-wiring-under.png` });
    await pick("wiring-cross-this", "照上方的設定"); await expect.poll(edges).toEqual({ over: true, under: false });
    await pick("wiring-cross", "自動");

    // 型號資料沒列連接埠、圖上看得到的孔：照樣可以點，接線時取名；松木層架畫成松木層架
    const shelf = (await post("/racks", { name: `wr-S-${sfx}`, location_id: room, u_height: 4, kind: "wood_shelf", width_mm: 560 })).id as string; racks.push(shelf);
    const msa = await model(["HPE", "HPE MSA 2060 SFF Chassis"]), stor = (await post("/devices", { name: `stor-${sfx}`, type: "storage", rack_id: shelf, u_position: 2, u_size: 1, device_model_id: msa })).id as string; made.push(stor);
    await page.goto(`/racks/wiring?rack=${shelf}`);
    await expect(page.getByTestId("wiring-frame").locator(".shelf-post")).toHaveCount(2, { timeout: 30_000 });
    await mode.click(); await still(page.getByTestId("wiring-canvas"));
    await page.locator(".n-radio-button", { hasText: /^背面$/ }).click();
    const bare = canvas.locator(`[data-hole^="${stor}|@rear:"]`);
    await expect.poll(() => bare.count()).toBeGreaterThan(5);
    await bare.nth(0).click(); await bare.nth(6).click();
    await dlg.getByTestId("wiring-name-0").locator("input").fill("A1");
    await page.waitForTimeout(300); await page.screenshot({ path: `${DIR}/rack-wiring-name.png` });
    await dlg.getByTestId("wiring-connect-ok").click();
    await expect(canvas.locator("[data-cable]")).toHaveCount(1);
    expect((await get(`/wiring?rack_id=${shelf}`)).ports.map((q: { name: string }) => q.name)).toContain("A1");
    await page.mouse.move(5, 5); await page.waitForTimeout(400);
    await page.screenshot({ path: `${DIR}/rack-wiring-shelf.png` });

    // 沒有設備圖的裝置：登錄的埠排成小方塊，照樣能接線
    const plain = (await post("/devices", { name: `box1-${sfx}`, type: "firewall", rack_id: racks[1], u_position: 10, u_size: 1 })).id as string; made.push(plain);
    const lan = [await port(plain, "LAN1"), await port(plain, "LAN2")]; await wire(lan[0], await port(sw2, "Gi1/0/5"), { label: "BOX" });
    for (const [n, lang] of [["9", "en-US"], ["10", "ja-JP"]]) {
      await page.route("**/api/v1/me/preferences", async (rt) => { const x = await rt.fetch(); await rt.fulfill({ response: x, json: { ...(await x.json()), locale: lang } }); });
      await page.goto(`/racks/wiring?rack=${racks[1]}`);
      await expect(canvas.locator(`[data-hole="${plain}|port:${lan[1]}"]`)).toBeVisible({ timeout: 30_000 });
      await expect(canvas.locator("[data-cable]")).not.toHaveCount(0);
      await page.waitForTimeout(400);
      await page.screenshot({ path: `${DIR}/rack-wiring-${n}.png` });
      await page.unroute("**/api/v1/me/preferences");
    }
    // 深色主題與手機寬度：整頁不左右捲
    await page.emulateMedia({ colorScheme: "dark" });
    await page.goto(`/racks/wiring?rack=${racks[0]}`);
    await expect(canvas.locator("[data-cable]").first()).toBeVisible({ timeout: 30_000 });
    await page.screenshot({ path: `${DIR}/rack-wiring-7.png` });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(500);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(1);
    await page.screenshot({ path: `${DIR}/rack-wiring-8.png` });
  } finally {
    for (const id of racks) for (const c of ((await get(`/wiring?rack_id=${id}`)).cables ?? [])) await request.delete(`/api/v1/cables/${c.id}`, { headers });
    for (const d of made) await request.delete(`/api/v1/devices/${d}`, { headers });
    for (const id of racks) await request.delete(`/api/v1/racks/${id}`, { headers });
  }
});
