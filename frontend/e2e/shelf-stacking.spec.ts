/** 層架同一層上下疊放：編輯裝置選「疊在哪一台上面」，照實際尺寸貼在它上面；只改別的欄位時位置不變。自己建資料、跑完刪掉。 */
import { test, expect } from "@playwright/test";
import { ownRoom } from "./helpers/ownRoom";

const USER = process.env.E2E_ADMIN_USER || "admin", PASS = process.env.E2E_ADMIN_PASS || "", DIR = process.env.E2E_SHOT_DIR || "test-results";
test.skip(!PASS, "需要 E2E_ADMIN_PASS");
test.setTimeout(240_000);
test.use({ actionTimeout: 30_000, viewport: { width: 1440, height: 1300 } });
const NAME = "STACK-demo";

test("疊在另一台上面：貼齊、存得住、太高會擋", async ({ page, request }) => {
  const r = await request.post("/api/v1/auth/login", { data: { username: USER, password: PASS, realm: "local" } });
  const headers = { Authorization: `Bearer ${(await r.json()).access_token}` };
  const get = async (u: string) => (await request.get(`/api/v1${u}`, { headers })).json();
  const post = async (u: string, data: object) => { const x = await request.post(`/api/v1${u}`, { headers, data }); expect(x.ok(), `${u} ${await x.text()}`).toBe(true); return x.json(); };
  const clean = async () => {
    for (const x of (await get("/racks?page_size=500")).items) if (x.name === NAME) {
      for (const d of (await get(`/racks/${x.id}/diagram`)).devices) await request.delete(`/api/v1/devices/${d.device_id}`, { headers });
      await request.delete(`/api/v1/racks/${x.id}`, { headers });
    }
  };
  test.skip(!(await get("/device-models/library/status")).installed, "型號庫沒有匯入");
  await clean();
  try {
    const rack = await post("/racks", { name: NAME, location_id: await ownRoom(get, post, "shelf-stacking"), kind: "angle_shelf", u_height: 2, width_mm: 1200, depth_mm: 450, row_height_mm: 374 });
    const add = async (name: string, slug: string, rest: object) => { const m = await post("/device-models/from-library", { slug }); return (await post("/devices", { name, type: "storage", vendor: m.manufacturer, model: m.model, rack_id: rack.id, u_size: 1, device_model_id: m.id, ...rest })).id as string; };
    const das = await add("stk-das", "jt-qnap-tl-d800s", { u_position: 1, rack_slot: 20, rack_slot_span: 17 });
    const nas = await add("stk-nas", "qnap-ts-464", { u_position: 1, rack_slot: 0, rack_slot_span: 9 });
    const ups = await add("stk-ups", "cyberpower-cps1500pfclcd", { u_position: 1, rack_slot: 50, rack_slot_span: 5 });
    await page.goto("/login");
    await page.getByPlaceholder(/帳號|Username/).fill(USER);
    await page.getByPlaceholder(/密碼|Password/).fill(PASS);
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
    const dialog = page.locator(".n-modal", { has: page.getByTestId("device-stack") });
    const edit = async (id: string, on: string | null, align?: string) => {
      await page.goto(`/devices/${id}`);
      await page.getByRole("button", { name: /^編輯/ }).first().click();
      await expect(dialog).toBeVisible();
      if (on) { await page.getByTestId("device-stack").click(); await page.locator(".n-base-select-option", { hasText: on }).click(); }
      if (align) { await page.getByTestId("device-stack-align").click(); await page.locator(".n-base-select-option", { hasText: align }).click(); }
    };
    const save = () => dialog.getByRole("button", { name: /儲存/ }).click();
    const at = async (id: string) => { const d = await get(`/devices/${id}`); return [d.rack_slot, d.rack_slot_span, d.rack_vslot, d.rack_vslot_span]; };
    await edit(nas, "stk-das");
    await expect(page.getByTestId("device-stack-align")).toContainText("置中");
    await page.screenshot({ path: `${DIR}/stack-form.png` });
    await save();
    await expect(dialog).toHaveCount(0);
    expect(await at(nas)).toEqual([24, 9, 31, 27]);
    expect(await at(das)).toEqual([20, 17, 0, 31]);

    await page.goto(`/racks?rack=${rack.id}`);
    const card = page.locator(".rack-diagram-card").first(), art = (n: string) => card.locator(".u-part", { hasText: n }).getByTestId("faceplate");
    await expect(card.getByTestId("faceplate")).toHaveCount(3, { timeout: 60_000 });
    await page.waitForTimeout(800);
    const top = (await art("stk-nas").boundingBox())!, low = (await art("stk-das").boundingBox())!;
    expect(Math.abs(top.y + top.height - low.y), "疊著的要貼在下面那台上").toBeLessThan(2.5);
    expect(Math.abs(top.x + top.width / 2 - low.x - low.width / 2), "置中：兩台的中線要對齊").toBeLessThan(1);
    const side = (await art("stk-ups").boundingBox())!;
    expect(Math.abs(side.y + side.height - low.y - low.height), "直接放層板上的，底部都貼齊層板").toBeLessThan(1);
    await card.locator(".rack-scroll").screenshot({ path: `${DIR}/stack-rack.png` });

    for (const [name, slot] of [["靠左", 20], ["靠右", 28]] as const) {
      await edit(nas, null, name);
      await save();
      await expect(dialog).toHaveCount(0);
      expect(await at(nas)).toEqual([slot, 9, 31, 27]);
      await page.goto(`/racks?rack=${rack.id}`);
      await expect(card.getByTestId("faceplate")).toHaveCount(3, { timeout: 60_000 });
      await page.waitForTimeout(800);
      const t = (await art("stk-nas").boundingBox())!, l = (await art("stk-das").boundingBox())!;
      expect(Math.abs(slot === 20 ? t.x - l.x : t.x + t.width - l.x - l.width), `${name}：邊緣要對齊`).toBeLessThan(1);
      await card.locator(".rack-scroll").screenshot({ path: `${DIR}/stack-${slot === 20 ? "left" : "right"}.png` });
    }

    await edit(nas, null);                                   // 只改別的欄位：位置原樣
    await expect(page.getByTestId("device-stack")).toContainText("stk-das");
    await expect(page.getByTestId("device-stack-align")).toContainText("靠右");
    await dialog.getByRole("textbox").first().fill("stk-nas2");
    await save();
    await expect(dialog).toHaveCount(0);
    expect(await at(nas)).toEqual([28, 9, 31, 27]);
    await edit(ups, null);                                   // 自訂的寬度也不會被沖掉
    await save();
    await expect(dialog).toHaveCount(0);
    expect(await at(ups)).toEqual([50, 5, 0, 60]);
    await edit(ups, "stk-das");                              // 28 公分高：放不下
    await save();
    await expect(page.locator(".n-message", { hasText: "會超過這一層的高度" })).toBeVisible();
    expect(await at(ups)).toEqual([50, 5, 0, 60]);
  } finally { await clean(); }
});
