/**
 * 幫文件站補畫面截圖 —— 每個畫面拍三種語言，存成 docs/shots/<lang>/<名稱>.png。
 *
 * 為什麼要腳本而不是手動截圖：
 *
 * 1. **英文與日文頁面本來配的是中文截圖**。切了語言，圖裡的字還是中文 ——
 *    那比沒有圖更糟，因為它看起來像「這套系統其實只有中文」。
 * 2. **補拍要拍得出同一個畫面**。手動截圖沒辦法重現：資料變了、視窗大小變了、
 *    滑鼠停在不同的地方，下一版的圖就跟上一版對不起來。
 *
 * 搭配 `scripts/demo_dataset.py`（虛構資料、RFC 5737 文件保留網段）使用：
 * 先灌資料再拍，拍出來的東西不含任何真實環境的資訊。
 *
 * 用法：
 *   cd frontend && node ../scripts/docs-shots.mjs \
 *       --base http://127.0.0.1:5200 --user admin --pass '...' \
 *       --out ../docs/shots
 *
 * 拍出來是 2 倍解析度（deviceScaleFactor 2）。放進 docs/shots 之前要縮成 1600 寬、轉成 256 色調色盤
 * （每張約 70–300 KB），例如 Pillow：`im.resize((1600, h)).quantize(256)`。
 *
 * 首頁輪播的 dashboard、warroom 要在 `demo_dataset.py --busy` 灌過的資料庫上拍（`--only dashboard,warroom` 分開跑）；
 * hero-rack 與 faceplate-* 要先跑 `demo_dataset.py --faceplates`，floorplan-room 要先跑 `--floorplan`，
 * 其他的在沒有加 --busy 的資料上拍。
 *
 * 需要 frontend/node_modules 裡的 @playwright/test（`pnpm exec playwright install chromium`
 * 已經裝過瀏覽器）。跑之前先記下既有的 chromium 行程，跑完只關自己開的 ——
 * 這台機器是共用的，別的專案可能正在跑它的 e2e。
 */
import { mkdir } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

// ESM 的 import 是以**這個檔案**的位置找套件的，而 playwright 裝在 frontend/ 底下，
// 所以要明確指到那邊的 node_modules（cd 到 frontend 再跑也沒有用）。
const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, "..", "frontend", "package.json"));
const { chromium } = require("@playwright/test");

const args = Object.fromEntries(
  process.argv.slice(2).flatMap((a, i, all) =>
    a.startsWith("--") ? [[a.slice(2), all[i + 1]]] : []),
);
const BASE = args.base || "http://127.0.0.1:5200";
const USER = args.user || "admin";
const PASS = args.pass;
const OUT = args.out || "../docs/shots";
const ONLY = args.only ? new Set(args.only.split(",")) : null;
if (!PASS) {
  console.error("需要 --pass");
  process.exit(2);
}

/** 檔名用的語言代碼 → 後端 user_preferences.locale */
const LANGS = { zh: "zh-TW", en: "en-US", ja: "ja-JP" };

/** 視窗尺寸：16:9，寬到足以讓側邊欄與表格都完整出現 */
const VIEWPORT = { width: 1600, height: 900 };

/**
 * 每張圖：名稱（＝既有檔名）、要去哪裡、拍之前還要做什麼。
 *
 * `go` 收到 page，可回傳要拍的區域（元素或 `{ clip }`；不回傳＝整個視窗）；
 * `viewport` 可覆寫這一張的視窗大小（層架這種很高的圖）。刻意不用 fullPage：
 * 文件站的圖是放在版面裡的，過長的圖縮起來誰也看不清楚。
 */
const SHOTS = [
  {
    // 官網首頁輪播第一張。要在 `demo_dataset.py --busy --db-url ...` 灌過的資料庫上拍
    // （連同 warroom、hero-rack：`--only dashboard,warroom,hero-rack`）：預設資料只有 39 筆 IP，
    // 拍出來每一塊都是空的，看起來像沒人在用的系統。
    name: "dashboard",
    async go(page) {
      await page.goto(`${BASE}/`);
      await settle(page, 2500);
      // 可用性追蹤的長條是另外抓的（釘選的 IP 逐一查）：等它畫出來，而且要是中型站台那份資料
      await page.locator("text=/198\\.51\\.100\\.1\\b/").first().waitFor({ timeout: 15_000 });
      const text = await page.locator("main, .n-layout-content").first().innerText();
      if (!/\b1,\d{3}\b/.test(text)) throw new Error("儀表板的 IP 數不到一千：先跑 demo_dataset.py --busy");
    },
  },
  {
    // 首頁輪播第二張：戰情室（電視看板）。照電視的 1920×1080 拍，之後跟其他圖一樣縮成 1600 寬。
    // 主題自動輪播（預設每 20 秒換一頁），所以進來就拍，不按任何鍵（按空白鍵暫停會在畫面上留下暫停標示）
    name: "warroom",
    viewport: { width: 1920, height: 1080 },
    async go(page) {
      await page.goto(`${BASE}/warroom`);
      await page.locator('[data-testid="wr-group"]').first().waitFor({ timeout: 15_000 });
      await page.locator('[data-testid="wr-prio"]').first().waitFor({ timeout: 15_000 });
      await page.waitForTimeout(1500);
      const text = await page.locator("body").innerText();
      for (const n of ["Tokyo DC", "Taipei HQ", "Osaka Site"]) {
        if (!text.includes(n)) throw new Error(`戰情室總覽缺 ${n}（先跑 demo_dataset.py --busy）`);
      }
    },
  },
  {
    // 首頁輪播第三張：擬真設備圖的整排機櫃（`demo_dataset.py --faceplates` 的示範機房，要先裝好型號庫），
    // 縮小到 24U 整座看得完，平面圖捲出畫面外
    name: "hero-rack",
    async go(page) {
      await page.evaluate(() => { localStorage.setItem("jt.rackRoomZoom", "0.76"); localStorage.setItem("jt.rackNames", "0"); });
      await page.goto(`${BASE}/racks`);
      await settle(page, 1500);
      await page.locator(".n-base-selection").first().click();
      await page.locator(".n-base-select-option", { hasText: "Nagoya Lab" }).first().click();
      await settle(page, 3500);
      const row = page.locator(".rack-row").first();
      // 第一次載入圖的程式比較慢：等到畫出來，等不到就是型號庫沒裝或沒跑 --faceplates
      await row.locator("[data-testid=faceplate]").nth(24).waitFor({ timeout: 30_000 });
      // 把整排機櫃上方的工具列捲到畫面頂端（平面圖在它上面，捲出畫面外）
      await page.evaluate(() => {
        const r = document.querySelector(".rack-row");
        const bar = r?.previousElementSibling || r;
        bar.scrollIntoView({ block: "start" });
      });
      await page.mouse.move(800, 400); await page.mouse.wheel(0, -70);      // 不要被頂端固定的標題列蓋住
      await page.waitForTimeout(900);
    },
    async after(page) {
      // 縮放比例存在 localStorage：不清掉的話，同一輪後面的機櫃圖也會是縮小的
      await page.evaluate(() => { localStorage.removeItem("jt.rackRoomZoom"); localStorage.removeItem("jt.rackNames"); });
    },
  },
  {
    name: "subnet",
    async go(page) {
      await page.goto(`${BASE}/subnets`);
      await settle(page, 1200);
      await page.getByText("198.51.100.0/24", { exact: true }).first().click();
      await settle(page, 2000);
    },
  },
  {
    name: "ip-detail",
    async go(page) {
      const id = await firstAddressId(page);
      await page.goto(`${BASE}/addresses/${id}`);
      await settle(page, 2000);
    },
  },
  {
    name: "topology",
    async go(page) { await page.goto(`${BASE}/topology`); await settle(page, 3000); },
  },
  {
    name: "floorplan",
    async go(page) { await page.goto(`${BASE}/locations`); await settle(page, 2500); },
  },
  {
    // 機房平面圖：`demo_dataset.py --floorplan` 建的示範機房（房間大小、冷熱通道、空調與兩排機櫃，依使用率上色）
    name: "floorplan-room",
    viewport: { width: 1600, height: 1000 },
    async go(page) {
      const id = await page.evaluate(async () => {
        const r = await fetch("/api/v1/locations?page_size=500", { headers: { Authorization: `Bearer ${sessionStorage.getItem("access_token")}` } });
        const d = await r.json(); return (d.items ?? d).find((x) => x.name === "Kyoto Hall")?.id;
      });
      if (!id) throw new Error("沒有平面圖示範機房：先跑 demo_dataset.py --floorplan");
      await page.goto(`${BASE}/locations/${id}`);
      await settle(page, 1500);
      await page.locator(".n-tabs-tab", { hasText: /^(平面配置|Floor plan|フロアプラン)$/ }).first().click();
      await settle(page, 2500);
      if (await page.locator(".plan [data-rack]").count() < 16) throw new Error("平面圖沒有畫出 16 座機櫃");
      await page.getByTestId("fp-color-by").click();
      await page.locator(".n-base-select-option", { hasText: /^(Space used|U 使用率|U 使用率)$/ }).first().click();
      await page.mouse.move(5, 5);
      await page.waitForTimeout(900);
    },
  },
  {
    name: "device-ports",
    async go(page) {
      const id = await firstDeviceId(page, "core-sw-01");
      await page.goto(`${BASE}/devices/${id}`);
      await settle(page, 2000);
      // 連接埠那一區在基本資料下面 —— 不捲下去的話拍到的是機櫃圖，
      // 跟 rack.png 幾乎一樣，這張就白拍了。捲到某一列（埠名是資料，三種語言
      // 都一樣）而不是捲固定距離：版面一改，固定距離就會落在別的地方。
      await page.locator("tr", { hasText: "Te1/0/8" }).first().scrollIntoViewIfNeeded();
      await page.waitForTimeout(800);
    },
  },
  {
    name: "cable-trace",
    async go(page) {
      // 從 app-srv-01 的 eth0 追出去：中間會穿過跳線盤，才看得出「多跳」的價值
      const id = await firstDeviceId(page, "app-srv-01");
      await page.goto(`${BASE}/devices/${id}`);
      await settle(page, 1500);
      // 連接埠列表的第一個動作按鈕就是追蹤（title 會跟著語言變，所以用位置找）
      const row = page.locator("tr", { hasText: "eth0" }).first();
      await row.locator("button").first().click();
      await settle(page, 2500);
    },
  },
  {
    name: "tools-cidr",
    async go(page) { await page.goto(`${BASE}/tools`); await settle(page, 1500); },
  },
  {
    name: "hostname-arp-sort",
    async go(page) { await page.goto(`${BASE}/hostname-precedence`); await settle(page, 1500); },
  },
  {
    name: "cert-list",
    async go(page) { await page.goto(`${BASE}/certificates`); await settle(page, 1500); },
  },
  {
    // 瀏覽器連線管理（進階 → 連線管理）。連線目標要先用
    // `demo_dataset.py --consoles --db-url ...` 灌：那個參數會多出幾筆 IP、讓別的畫面也
    // 出現連線按鈕，所以這張在另外灌過的資料庫上單獨拍（--only ssh-rdp）。
    name: "ssh-rdp",
    async go(page) {
      await page.goto(`${BASE}/advanced/connections`);
      await settle(page, 1500);
      const table = page.locator(".n-data-table").first();
      const rows = table.locator(".n-data-table-tbody .n-data-table-tr");
      await rows.first().waitFor();
      // 每一種連線都要看得到按鈕 —— 少了哪一種就是資料沒灌齊，拍出來等於沒展示到。
      // 按鈕文字是協定名，三種語言都一樣；圖示裡也有字（RDP 的「R」），所以取最後一行
      const have = new Set((await table.locator(".n-data-table-tbody button").allInnerTexts())
        .map((s) => s.trim().split("\n").pop().trim()));
      for (const want of ["SSH", "RDP", "VNC", "noVNC", "xterm", "BMC", "RustDesk"]) {
        if (!have.has(want)) {
          throw new Error(`連線管理頁沒有 ${want} 按鈕（先跑 demo_dataset.py --consoles --db-url ...）`);
        }
      }
      // 後端不保證順序：點「IP」標題照 IP 由小到大排（示範位址挑成字串序＝數值序）。
      // naive-ui 第一下是由大到小、第二下才是由小到大，所以點到排好為止，每一下都讀回來確認 ——
      // 點錯地方不會報錯，只會拍到一張亂序的表
      const header = table.locator(".n-data-table-th", { hasText: /^\s*IP\s*$/ }).first();
      const readIps = async () => (await rows.allInnerTexts())
        .map((t) => (t.match(/\b\d{1,3}(?:\.\d{1,3}){3}\b/) || [""])[0]);
      let ips = [];
      for (let i = 0; i < 3; i++) {
        await header.click();
        await page.waitForTimeout(600);
        ips = await readIps();
        if (ips.join() === [...ips].sort().join()) break;
      }
      if (ips.length < 10 || ips[0] !== "192.0.2.101" || ips.join() !== [...ips].sort().join()) {
        throw new Error(`連線清單沒有照 IP 排好：${ips.join(", ")}`);
      }
      // 整張表都要在畫面內（列數多了會被視窗切掉下半部）
      const box = await table.boundingBox();
      if (!box || box.y + box.height > page.viewportSize().height) {
        throw new Error(`連線清單超出畫面（底部在 ${Math.round((box?.y || 0) + (box?.height || 0))}px）`);
      }
    },
  },
  {
    // ⚠️ docs/shots 裡這兩張目前是擁有者核准的**正式系統**截圖（見
    // backend/tests/test_docs_screenshots_provenance.py 的 OWNER_APPROVED_REAL_SHOTS）。
    // 用這裡重拍會換成虛構資料版 —— 那是更安全的方向，換了要順手刪掉那份核准清單的項目。
    // 層架：台灣市場主打。IVAR 與鍍鉻層架並排（示範資料的 Taipei Lab 只放這兩座 ——
    // 旁邊若有一座幾乎全空的 24U 機櫃，會佔掉一半寬度還把第三座擠出畫面）。
    // 層架很高，視窗要拉長，只截那一排卡片。
    name: "rack-shelves",
    viewport: { width: 1600, height: 1900 },
    async go(page) {
      await page.goto(`${BASE}/racks`);
      await settle(page, 1500);
      await page.locator(".n-base-selection").first().click();
      await page.locator(".n-base-select-option", { hasText: "Taipei Lab" }).first().click();
      await settle(page, 2500);
      const row = page.locator(".rack-row").first();
      const text = await row.innerText();
      for (const n of ["LAB-S01", "LAB-S02"]) {
        if (!text.includes(n)) throw new Error(`機房沒有切換成功（缺 ${n}）`);
      }
      await row.scrollIntoViewIfNeeded();
      await page.waitForTimeout(900);
      // 整排比內容區寬時，元素截圖會靜靜地把右邊切掉 —— 拍之前先量
      const over = await row.evaluate((e) => Math.max(e.scrollWidth - e.clientWidth,
        e.getBoundingClientRect().right - window.innerWidth));
      if (over > 2) throw new Error(`層架那一排比畫面寬 ${Math.round(over)}px，會被截掉`);
      // 那一排容器是整個內容區寬，卡片只佔左邊 —— 截卡片的聯集，右邊才不會留一大片空白
      const clip = await row.evaluate((e) => {
        const rs = [...e.children].map((c) => c.getBoundingClientRect()).filter((r) => r.width > 0);
        const x = Math.min(...rs.map((r) => r.left)), y = Math.min(...rs.map((r) => r.top));
        return { x, y, width: Math.max(...rs.map((r) => r.right)) - x,
                 height: Math.max(...rs.map((r) => r.bottom)) - y };
      });
      return { clip };
    },
  },
  {
    // 首頁「擬真設備圖」的主圖：`demo_dataset.py --faceplates` 建的示範機房（要先裝好型號庫）
    name: "faceplate-racks",
    viewport: { width: 1900, height: 1500 },
    async go(page) {
      // 名稱標籤會蓋住左邊的埠：這張不顯示名稱，層架那張才顯示
      await page.evaluate(() => { localStorage.removeItem("jt.rackRoomZoom"); localStorage.setItem("jt.rackNames", "0"); });
      await page.goto(`${BASE}/racks`);
      await settle(page, 1500);
      await page.locator(".n-base-selection").first().click();
      await page.locator(".n-base-select-option", { hasText: "Nagoya Lab" }).first().click();
      await settle(page, 3500);
      const row = page.locator(".rack-row").first();
      const text = await row.innerText();
      for (const n of ["NGO-R01", "NGO-R02", "NGO-R03"]) if (!text.includes(n)) throw new Error(`機房沒有切換成功（缺 ${n}）`);
      await row.locator("[data-testid=faceplate]").nth(24).waitFor({ timeout: 30_000 });      // 等不到就是型號庫沒裝
      await row.scrollIntoViewIfNeeded();
      await page.waitForTimeout(900);
      const clip = await row.evaluate((e) => {
        const rs = [...e.children].map((c) => c.getBoundingClientRect()).filter((r) => r.width > 0 && r.right <= window.innerWidth);
        const x = Math.min(...rs.map((r) => r.left)), y = Math.min(...rs.map((r) => r.top));
        return { x, y, width: Math.max(...rs.map((r) => r.right)) - x, height: Math.min(window.innerHeight, Math.max(...rs.map((r) => r.bottom))) - y };
      });
      return { clip };
    },
    async after(page) { await page.evaluate(() => localStorage.removeItem("jt.rackNames")); },
  },
  {
    // 層架上的桌上型主機與 NAS：照實際大小畫，有一台立起來擺
    name: "faceplate-shelf",
    viewport: { width: 1600, height: 1500 },
    async go(page) {
      await page.goto(`${BASE}/racks`);
      await settle(page, 1500);
      await page.locator(".n-base-selection").first().click();
      await page.locator(".n-base-select-option", { hasText: "Nagoya Bench" }).first().click();
      await settle(page, 3000);
      const card = page.locator(".rack-row").first().locator(".n-card").first();
      if (await card.locator("[data-testid=faceplate]").count() < 7) throw new Error("層架上的設備圖沒有畫出來");
      await card.scrollIntoViewIfNeeded();
      return card;
    },
  },
  {
    // 型號庫的縮圖檢視
    name: "faceplate-library",
    viewport: { width: 1400, height: 1000 },
    async go(page) {
      await page.evaluate(() => localStorage.setItem("jt.libraryView", "thumbs"));
      await page.goto(`${BASE}/devices?tab=models`);
      await settle(page, 1500);
      await page.locator("[data-testid=dm-add]").click();
      const box = page.locator("[data-testid=library-browser]");
      await box.locator(".dlb-list button", { hasText: /^Dell/ }).first().click();
      await box.locator("[data-testid=dlb-q] input").fill("PowerEdge R7");
      await settle(page, 2500);
      return page.locator(".n-modal").first();
    },
    async after(page) { await page.evaluate(() => localStorage.removeItem("jt.libraryView")); },
  },
  {
    // 三種新型態並排：角鋼層架（台灣最常見）、IKEA KALLAX、LackRack。
    // 示範資料的 Taichung Office 只放這三座，跟 rack-shelves 一樣只截那一排卡片。
    name: "rack-more-kinds",
    // 角鋼層架 90 公分寬就佔了 500px，三座並排在 1600 寬會被截掉右邊
    viewport: { width: 1800, height: 1900 },
    async go(page) {
      await page.goto(`${BASE}/racks`);
      await settle(page, 1500);
      await page.locator(".n-base-selection").first().click();
      await page.locator(".n-base-select-option", { hasText: "Taichung Office" }).first().click();
      await settle(page, 2500);
      const row = page.locator(".rack-row").first();
      const text = await row.innerText();
      for (const n of ["TC-A01", "TC-K01", "TC-L01"]) {
        if (!text.includes(n)) throw new Error(`機房沒有切換成功（缺 ${n}）`);
      }
      await row.scrollIntoViewIfNeeded();
      await page.waitForTimeout(900);
      const over = await row.evaluate((e) => Math.max(e.scrollWidth - e.clientWidth,
        e.getBoundingClientRect().right - window.innerWidth));
      if (over > 2) throw new Error(`那一排比畫面寬 ${Math.round(over)}px，會被截掉`);
      const clip = await row.evaluate((e) => {
        const rs = [...e.children].map((c) => c.getBoundingClientRect()).filter((r) => r.width > 0);
        const x = Math.min(...rs.map((r) => r.left)), y = Math.min(...rs.map((r) => r.top));
        return { x, y, width: Math.max(...rs.map((r) => r.right)) - x,
                 height: Math.max(...rs.map((r) => r.bottom)) - y };
      });
      return { clip };
    },
  },
  {
    // 層架的編輯視窗：型態、IKEA IVAR 預設、層板厚度、逐層高度。
    // 視窗很長，只截「種類」到「每層高度」那一段 —— 用欄位的位置而不是標籤文字定位，
    // 三種語言才拍得出同一塊。
    name: "rack-shelf-form",
    viewport: { width: 1600, height: 1900 },
    async go(page) {
      await page.goto(`${BASE}/racks`);
      await settle(page, 1500);
      const row = page.locator(".n-data-table-tr", { hasText: "LAB-S01" }).first();
      await row.scrollIntoViewIfNeeded();
      await row.locator("button").nth(1).click();          // 釘選／編輯／刪除
      const modal = page.locator(".n-card.n-modal").first();
      await modal.waitFor();
      await page.waitForTimeout(800);
      if (!(await modal.innerText()).includes("IVAR")) throw new Error("開的不是 IVAR 層架的編輯視窗");
      const items = modal.locator(".n-form-item");
      // 欄位順序（#35 起種類排第一）：名稱、種類、套用預設、編號方向、層數、層板厚度、離地、每層高度…
      const top = (await items.nth(1).boundingBox());       // 種類
      const bottom = (await items.nth(7).boundingBox());    // 每層高度（逐層清單）
      const box = await modal.boundingBox();
      return { clip: { x: box.x, y: top.y - 12, width: box.width, height: bottom.y + bottom.height - top.y + 4 } };
    },
  },
];

/** 等網路安靜下來再多等一下 —— 圖表與拓樸是畫完才好看的 */
async function settle(page, ms) {
  await page.waitForLoadState("networkidle").catch(() => {});
  await page.waitForTimeout(ms);
}

async function api(page, path_, init = {}) {
  return page.evaluate(async ([p, i]) => {
    const r = await fetch(p, {
      ...i,
      headers: {
        "Content-Type": "application/json",
        // 存取權杖在 sessionStorage（2026-10-09 起；以前在 localStorage，舊寫法拿到 null → 401）
        Authorization: `Bearer ${sessionStorage.getItem("access_token")}`,
        ...(i.headers || {}),
      },
    });
    return { status: r.status, body: await r.json().catch(() => null) };
  }, [path_, init]);
}

async function firstAddressId(page) {
  const r = await api(page, "/api/v1/addresses?page_size=100");
  const hit = (r.body?.items || []).find((a) => a.ip === "198.51.100.11")
    || (r.body?.items || [])[0];
  return hit?.id;
}

async function firstDeviceId(page, name) {
  const r = await api(page, "/api/v1/devices?page_size=100");
  const hit = (r.body?.items || []).find((d) => d.name === name)
    || (r.body?.items || [])[0];
  return hit?.id;
}

async function login(page) {
  await page.goto(`${BASE}/login`);
  await page.getByPlaceholder(/帳號|Username|ユーザー名/).fill(USER);
  await page.getByPlaceholder(/密碼|Password|パスワード/).fill(PASS);
  await page.getByRole("button", { name: /^(登入|Sign in|サインイン)$/ }).click();
  await page.waitForURL((u) => !u.pathname.includes("/login"), { timeout: 20_000 });
}

async function setLocale(page, locale) {
  const r = await api(page, "/api/v1/me/preferences", {
    method: "PATCH", body: JSON.stringify({ locale, theme: "light" }),      // 佈景也存在帳號上，會蓋過瀏覽器的設定
  });
  if (r.status !== 200) throw new Error(`切語言失敗 ${locale}: ${r.status}`);
  // 存進 localStorage 才會在重新整理後沿用（未登入畫面也讀這個鍵）
  await page.evaluate((l) => localStorage.setItem("locale", l), locale);
  await page.reload();
  await settle(page, 1200);
}

const browser = await chromium.launch();
try {
  for (const [short, locale] of Object.entries(LANGS)) {
    const dir = path.resolve(OUT, short);
    await mkdir(dir, { recursive: true });
    const ctx = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 2, colorScheme: "light" });
    await ctx.addInitScript(() => localStorage.setItem("theme", "light"));      // 「自動」晚上會變深色，拍出來每次不一樣
    const page = await ctx.newPage();
    await login(page);
    await setLocale(page, locale);
    for (const shot of SHOTS) {
      if (ONLY && !ONLY.has(shot.name)) continue;
      try {
        if (shot.viewport) await page.setViewportSize(shot.viewport);
        // go() 可回傳要拍的區域：元素（Locator）或 { clip }；沒回傳＝整個視窗
        const area = await shot.go(page);
        await page.addStyleTag({ content: ".chat-fab{display:none!important}" });      // 浮動按鈕會蓋住圖
        // 把滑鼠移開再拍：停在圖表上會留下一個 tooltip，看起來像截圖時手滑
        await page.mouse.move(4, 4);
        await page.waitForTimeout(400);
        const file = path.join(dir, `${shot.name}.png`);
        if (area?.screenshot) await area.screenshot({ path: file });
        else if (area?.clip) await page.screenshot({ path: file, clip: area.clip });
        else await page.screenshot({ path: file });
        if (shot.viewport) await page.setViewportSize(VIEWPORT);
        console.log(`${short}/${shot.name}.png`);
      } catch (e) {
        // 一張拍不到不該讓其他的也不拍 —— 但一定要說出是哪一張
        console.error(`  ! ${short}/${shot.name}: ${e.message.split("\n")[0]}`);
      } finally {
        // 拍完（或拍失敗）要還原的東西，例如這張改過的 localStorage
        if (shot.after) await shot.after(page).catch(() => {});
      }
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
