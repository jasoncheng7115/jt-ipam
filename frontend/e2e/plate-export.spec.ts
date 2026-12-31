/** 匯出設備圖：機櫃與單一裝置的 SVG、PNG、draw.io 都帶畫面上的圖，位置一樣。自己建資料、跑完刪掉。 */
import { readFileSync } from "node:fs";
import { test, expect, type Locator, type Page } from "@playwright/test";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(240_000);
test.use({ actionTimeout: 30_000, viewport: { width: 1440, height: 1200 } });
const RACK = "plate-export-rack", A = "plate-export-a", B = "plate-export-b";

async function download(page: Page, button: Locator, label: string): Promise<Buffer> {
  await button.click();
  const [d] = await Promise.all([page.waitForEvent("download"), page.locator(".n-dropdown-option", { hasText: label }).last().click()]);
  return readFileSync((await d.path())!);
}
/** PNG 的寬高，以及畫面上有沒有內容（全白的圖壓縮後很小） */
const pngSize = (b: Buffer) => { expect(b.subarray(1, 4).toString()).toBe("PNG"); return [b.readUInt32BE(16), b.readUInt32BE(20)]; };

test("機櫃與裝置的匯出帶設備圖", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  const clean = async () => {
    for (const d of (await get("/devices?q=plate-export&page_size=50")).items) await request.delete(`/api/v1/devices/${d.id}`, { headers });
    for (const x of (await get("/racks?page_size=500")).items) if (x.name === RACK) await request.delete(`/api/v1/racks/${x.id}`, { headers });
  };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  await clean();
  try {
    const slug = (await get("/device-models/library?q=PowerEdge R760")).items.find((x: { model: string }) => x.model === "PowerEdge R760").slug, dm = (await post("/device-models/from-library", { slug })).id;
    const rack = await post("/racks", { name: RACK, location_id: await ownRoom(get, post, "plate-export"), u_height: 12, width_mm: 600 });
    const a = await post("/devices", { name: A, type: "server", vendor: "Dell", model: "PowerEdge R760", device_model_id: dm, rack_id: rack.id, u_position: 4, u_size: 2 });
    await post("/devices", { name: B, type: "server", rack_id: rack.id, u_position: 9, u_size: 1 });
    await page.goto("/login");
    await page.getByPlaceholder(/帳號|Username/).fill(USER);
    await page.getByPlaceholder(/密碼|Password/).fill(PASS);
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page).not.toHaveURL(/\/login/);
    await page.evaluate(() => { localStorage.setItem("jt.plateStyle", "real"); localStorage.setItem("jt.rackNames", "1"); });
    await page.goto(`/racks?rack=${rack.id}`);
    const plate = page.locator(".rack-frame svg.faceplate").first(), out = page.getByRole("button", { name: "匯出" }).first();
    await plate.waitFor();

    const svg = (await download(page, out, "SVG")).toString();
    const size = await page.evaluate((s) => { const d = new DOMParser().parseFromString(s, "text/xml"), p = d.querySelector("svg > svg"); return { bad: !!d.querySelector("parsererror"), n: d.querySelectorAll("svg > svg").length, w: Number(p?.getAttribute("width")), h: Number(p?.getAttribute("height")), paths: p?.querySelectorAll("path").length ?? 0 }; }, svg);
    expect(size.bad).toBe(false); expect(size.n).toBe(1); expect(size.paths).toBeGreaterThan(5);
    const seen = (await plate.boundingBox())!, zoom = await page.locator(".rack-frame .u-row").first().evaluate((e) => e.getBoundingClientRect().width / (e as HTMLElement).offsetWidth);
    expect(Math.abs(size.w - seen.width / zoom)).toBeLessThan(1.5); expect(Math.abs(size.h - seen.height / zoom)).toBeLessThan(1.5);
    expect(svg).toContain(A); expect(svg).toContain(B);          // 沒連型號的那台還是色塊加名稱

    const png = await download(page, out, "PNG"), [w, h] = pngSize(png);
    expect(w).toBeGreaterThan(300); expect(h).toBeGreaterThan(500); expect(png.length).toBeGreaterThan(20_000);
    const objects = (xml: string) => page.evaluate((s) => { const d = new DOMParser().parseFromString(s, "text/xml"); return d.querySelector("parsererror") ? null : [...d.querySelectorAll("UserObject")].map((o) => [o.getAttribute("name"), o.getAttribute("model"), /image=data:image\/svg\+xml,/.test(o.firstElementChild?.getAttribute("style") ?? "")]); }, xml);
    expect(await objects((await download(page, out, "draw.io")).toString())).toEqual([[A, "Dell PowerEdge R760", true]]);

    await page.goto(`/devices/${a.id}`);
    const exp = page.getByTestId("device-cards").getByTestId("plate-export");
    await page.getByTestId("cards-plate-rear").locator("svg.faceplate").waitFor();
    expect((await objects((await download(page, exp, "draw.io")).toString()))!.map((o) => o[0])).toEqual([`${A} (正面)`, `${A} (背面)`]);
    expect((await download(page, exp, "SVG")).toString()).toContain(`${A} (Dell PowerEdge R760)`);
    expect(pngSize(await download(page, exp, "PNG"))[0]).toBeGreaterThan(1500);
  } finally { await clean(); }
});
