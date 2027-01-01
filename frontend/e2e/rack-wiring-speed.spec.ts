/**
 * 接線圖裝滿整座機櫃時的反應：縮放、移動畫面、滑過線與孔都不可以動到設備圖那一層（幾千筆路徑，重畫一次就是一次停頓）。
 * 使用者 2027-01-01：「物件很多的時候 拖曳 跟 縮放 都會變慢」。時間只記錄不判斷（看機器），判斷的是哪一層有沒有被改。
 */
import { test, expect, type Page } from "@playwright/test";
import { still } from "./helpers/still";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "", DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(300_000);
test.use({ actionTimeout: 20_000, viewport: { width: 1500, height: 1050 } });

/** 做一件事的期間：每一格花多久，以及瀏覽器花在重算樣式、排版與畫圖的時間（畫圖在別的執行緒，只看每一格的間隔看不出來） */
async function frames(page: Page, name: string, act: () => Promise<void>) {
  await page.evaluate(() => { const w = window as unknown as { __f: number[]; __on: boolean }; w.__f = []; w.__on = true; let last = performance.now(); const tick = (t: number) => { w.__f.push(t - last); last = t; if (w.__on) requestAnimationFrame(tick); }; requestAnimationFrame(tick); });
  const browser = page.context().browser()!;
  await browser.startTracing(page, { categories: ["devtools.timeline", "disabled-by-default-devtools.timeline"] });
  const t0 = Date.now(); await act(); await page.waitForTimeout(600); const all = Date.now() - t0;
  const f = await page.evaluate(() => { const w = window as unknown as { __f: number[]; __on: boolean }; w.__on = false; return w.__f.slice(1).sort((a, b) => a - b); });
  const cost: Record<string, number> = {};
  for (const e of (JSON.parse((await browser.stopTracing()).toString()) as { traceEvents: { name: string; dur?: number }[] }).traceEvents) if (e.dur && /^(RasterTask|Paint|Layout|UpdateLayoutTree|Commit|Layerize|FunctionCall)$/.test(e.name)) cost[e.name] = (cost[e.name] ?? 0) + e.dur / 1000;
  const line = `${name}: ${f.length} 格, 95% ${Math.round(f[Math.floor(f.length * 0.95)])} ms, 最久 ${Math.round(f[f.length - 1])} ms, 全長 ${all} ms；${Object.entries(cost).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${Math.round(v)}`).join(", ")}`;
  console.log(line); test.info().annotations.push({ type: "speed", description: line });
  return cost;
}

test("接線圖：裝滿的機櫃縮放與移動", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` }, sfx = Date.now().toString(36);
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  const room = await ownRoom(get, post, "rack-wiring-speed"), made: string[] = [];
  const model = async (vendor: string, name: string) => {
    const hit = (await get(`/device-models/library?q=${encodeURIComponent(`${vendor} ${name}`)}&page_size=50`)).items.find((x: { model: string }) => x.model === name);
    expect(hit, `${vendor} ${name}`).toBeTruthy();
    return (await post("/device-models/from-library", { slug: hit.slug })).id as string;
  };
  const rack = (await post("/racks", { name: `ws-${sfx}`, location_id: room, u_height: 42, width_mm: 600 })).id as string;
  try {
    const made1 = new Map<string, string>();
    const dev = async (u: number, h: number, type: string, vendor: string, name: string) => {
      const key = `${vendor} ${name}`; if (!made1.has(key)) made1.set(key, await model(vendor, name));
      const d = (await post("/devices", { name: `d${u}-${sfx}`, type, rack_id: rack, u_position: u, u_size: h, device_model_id: made1.get(key) })).id as string; made.push(d); return d;
    };
    const ports = async (device_id: string, n: number) => {
      const have = (await get(`/device-ports?device_id=${device_id}`)).map((x: { id: string }) => x.id) as string[];
      for (let i = have.length; i < n; i++) have.push((await post("/device-ports", { device_id, name: `p${i + 1}`, type: "network" })).id);
      return have;
    };
    // 各家畫得最細的機型各幾台：跟實際的機櫃一樣複雜
    const SWITCHES: [string, string][] = [["Cisco", "Catalyst 9300-48P"], ["Arista", "DCS-7050SX3-48YC8-F"], ["Juniper", "QFX5120-48Y-AFO2"], ["Cisco", "Nexus 93180YC-FX3"], ["Dell", "PowerSwitch S5248F-ON"], ["Fortinet", "FortiGate 200F"]];
    const SERVERS: [string, string, number][] = [["Cisco", "UCS C240 M8L", 2], ["Lenovo", "ThinkSystem SR650 V3", 2], ["HPE", "ProLiant DL380 Gen11", 2], ["Dell", "PowerEdge R7625", 2], ["Dell", "PowerEdge R760", 2], ["Lenovo", "ThinkSystem SR630 V3", 1], ["Dell", "PowerEdge R660", 1], ["HPE", "ProLiant DL360 Gen11", 1], ["Supermicro", "SYS-1029P-WTRT", 1]];
    let u = 42; const sws: string[][] = [], srvs: string[] = [];
    for (const [v, m] of SWITCHES) sws.push(await ports(await dev(u--, 1, "switch", v, m), 8));
    for (let k = 0; u > 2; k++) { const [v, m, h] = SERVERS[k % SERVERS.length]; if (u - h < 0) break; u -= h; srvs.push(await dev(u + 1, h, "server", v, m)); }
    let n = 0;
    for (const s of srvs) { const own = await ports(s, 2); for (const p of own.slice(0, 2)) { await post("/cables/connect", { a_port_id: sws[n % 6][Math.floor(n / 6)], b_port_id: p, type: "cat6", label: `N-${n}` }); n++; } }
    await page.goto("/login");
    await page.getByPlaceholder(/帳號|Username/).fill(USER);
    await page.getByPlaceholder(/密碼|Password/).fill(PASS);
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
    await page.goto(`/racks/wiring?rack=${rack}`);
    const canvas = page.getByTestId("wiring-canvas"), wrap = page.locator(".wc-wrap");
    await expect(canvas.locator("[data-cable]")).toHaveCount(n, { timeout: 30_000 });
    await page.locator(".n-radio-button", { hasText: "正面＋背面" }).click(); await still(canvas);
    console.log(`畫面元素 ${await canvas.evaluate((e) => e.querySelectorAll("*").length)}`);
    await page.evaluate(() => {
      const w = window as unknown as { __n: number }; w.__n = 0;
      const plates = document.querySelector(".wc-plates");
      if (plates) new MutationObserver((m) => { w.__n += m.length; }).observe(plates, { subtree: true, childList: true, attributes: true, characterData: true });
    });
    // 量慢一點的電腦用：E2E_CPU_SLOW=6（平常不設）
    if (process.env.E2E_CPU_SLOW) await (await page.context().newCDPSession(page)).send("Emulation.setCPUThrottlingRate", { rate: +process.env.E2E_CPU_SLOW });
    const handle = page.locator(".n-slider").first().locator("[role=slider]"), touched = () => page.evaluate(() => (window as unknown as { __n: number }).__n);

    await frames(page, "縮放", async () => { await handle.focus(); for (let i = 0; i < 16; i++) { await page.keyboard.press("ArrowRight"); await page.waitForTimeout(30); } });
    await expect.poll(() => wrap.evaluate((e) => e.scrollWidth - e.clientWidth)).toBeGreaterThan(50);
    await expect.poll(() => canvas.evaluate((e) => (e as HTMLElement).style.transform)).toBe("");        // 停下來之後照新的大小畫，不是一直放大著
    await page.screenshot({ path: `${DIR}/wiring-speed-zoomed.png` });

    const b = (await wrap.boundingBox())!, cx = b.x + b.width / 2, cy = b.y + b.height / 2;
    await page.mouse.move(cx, cy);
    const from = await wrap.evaluate((e) => [e.scrollLeft, e.scrollTop]);
    await frames(page, "按空白鍵拖曳", async () => {
      await page.keyboard.down("Space"); await page.mouse.down();
      for (let i = 1; i <= 40; i++) await page.mouse.move(cx - i * 6, cy - i * 6);
      await page.mouse.up(); await page.keyboard.up("Space");
    });
    const to = await wrap.evaluate((e) => [e.scrollLeft, e.scrollTop]);
    expect(to[0] + to[1]).toBeGreaterThan(from[0] + from[1] + 100);
    await frames(page, "滑過孔與線", async () => { for (let i = 0; i < 60; i++) await page.mouse.move(b.x + 60 + i * 10, b.y + 40 + (i % 12) * 30); });

    await expect(page.locator(".wc-plates [data-device]").first()).toBeAttached();
    expect(await touched(), "縮放、移動、滑過時動到設備圖").toBe(0);
  } finally {
    for (const d of made) await request.delete(`/api/v1/devices/${d}`, { headers });
    await request.delete(`/api/v1/racks/${rack}`, { headers });
  }
});
