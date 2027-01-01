import { describe, it, expect } from "vitest";
import { cellText, columnsForExport, csvSafe, odfFiles, xlsxFiles } from "../tableExport";

describe("tableExport", () => {
  // 「未裝 Agent 的 IP」匯出的子網路／區段／單位一直是空白：欄位 key 是 subnet，
  // 資料欄位卻叫 subnet_cidr。畫面用 render 顯示所以看不出來（2026-09-27 發現）。
  it("欄位可以自帶匯出值（exportValue），不必讓 key 剛好等於資料欄位名", () => {
    const cols = columnsForExport([
      { title: "子網路", key: "subnet", render: () => null, exportValue: (r: any) => r.subnet_cidr },
      { title: "IP", key: "ip" },
      { title: () => "操作", key: "actions" },
    ]);
    expect(cols.map((c) => c.key)).toEqual(["subnet", "ip"]);
    const row = { ip: "198.51.100.7", subnet_cidr: "198.51.100.0/24" };
    expect(cellText(row, cols[0])).toBe("198.51.100.0/24");
    expect(cellText(row, cols[1])).toBe("198.51.100.7");
  });

  it("沒有值就是空字串；陣列用逗號接", () => {
    expect(cellText({}, { key: "x", label: "x" })).toBe("");
    expect(cellText({ x: ["a", "b"] }, { key: "x", label: "x" })).toBe("a, b");
  });
});

describe("關聯欄位匯出名稱而不是 UUID（issue #50：電路的供應商、類型匯出成編碼）", async () => {
  const { h } = await import("vue");
  const { NTag } = await import("naive-ui");
  const ID = "adbedc6c-626a-4a8f-89aa-fdbe69d9fe9b";
  const names: Record<string, string> = { [ID]: "Hinet" };

  it("畫面用 render 換成名稱的欄位，匯出也是名稱", () => {
    const [col] = columnsForExport([{ title: "供應商", key: "provider_id", render: (r: any) => names[r.provider_id] ?? "—" }]);
    expect(cellText({ provider_id: ID }, col)).toBe("Hinet");
  });

  it("render 回傳元件（標籤、連結）也抓得到裡面的文字", () => {
    const [col] = columnsForExport([{ title: "單位", key: "customer_id",
      render: (r: any) => h(NTag, { size: "small" }, () => names[r.customer_id]) }]);
    expect(cellText({ customer_id: ID }, col)).toBe("Hinet");
  });

  it("找不到名稱（畫面顯示 —）就留空，不要匯出 UUID", () => {
    const [col] = columnsForExport([{ title: "類型", key: "type_id", render: () => "—" }]);
    expect(cellText({ type_id: ID }, col)).toBe("");
  });

  it("不是 UUID 的原始值照舊（MAC 欄畫面上多一行廠商，匯出只要 MAC）", () => {
    const [col] = columnsForExport([{ title: "MAC", key: "mac",
      render: (r: any) => h("div", null, [h("div", null, r.mac), h("div", null, "Vendor Inc.")]) }]);
    expect(cellText({ mac: "00:00:5e:00:53:01" }, col)).toBe("00:00:5e:00:53:01");
  });

  it("欄位自己寫的 exportValue 優先", () => {
    const [col] = columnsForExport([{ title: "x", key: "provider_id", render: () => "畫面", exportValue: () => "匯出" }]);
    expect(cellText({ provider_id: ID }, col)).toBe("匯出");
  });
});

describe("CSV 裡看起來像公式的文字", () => {
  it("前面加單引號，試算表不會執行；數字、MAC、佔位的減號照原樣", () => {
    expect(csvSafe('=HYPERLINK("https://example.com")')).toBe("'=HYPERLINK(\"https://example.com\")");
    for (const s of ["@SUM(1)", "+cmd|x", "-2+A1", "\t=1"]) expect(csvSafe(s)).toBe("'" + s);
    for (const s of ["", "-", "-12.5", "+886 2 1234-5678", "00:00:5e:00:53:01", "198.51.100.1", "a=b"]) expect(csvSafe(s)).toBe(s);
  });
});

describe("試算表的樣式（使用者 2027-01-01：匯出的 ODS 與 CSV 沒兩樣）", () => {
  const cols = [{ key: "u", label: "U" }, { key: "name", label: "名稱 & 說明" }, { key: "type", label: "類型", fill: (r: any) => r.hex }], rows = [{ u: 36, name: "pp-a03 <1>", type: "配線架", hex: "#0d9488" }, { u: 1, name: "=1+1", type: "x", hex: null }, { u: null, name: "a\nb", type: "" }];
  const parse = (t: string) => { const d = new DOMParser().parseFromString(t, "text/xml"); expect(d.querySelector("parsererror")).toBeNull(); return d; };
  const of = (fs: { name: string; text: string }[], n: string) => fs.find((f) => f.name === n)!.text;

  it("XLSX：標題列凍結與篩選、欄寬、數字是數字、指定的底色、工作表有名字", () => {
    const fs = xlsxFiles("Rack HQ/A01: 正面", cols, rows); fs.forEach((f) => parse(f.text));
    const sheet = of(fs, "xl/worksheets/sheet1.xml"), d = parse(sheet), c = (r: string) => d.querySelector(`c[r="${r}"]`)!;
    expect(sheet).toContain('state="frozen"'); expect(sheet).toContain('<autoFilter ref="A1:C4"/>'); expect(d.querySelectorAll("cols col")).toHaveLength(3);
    expect(c("A2").getAttribute("t")).toBeNull(); expect(c("A2").textContent).toBe("36"); expect(c("B3").getAttribute("t")).toBe("inlineStr"); expect(c("B3").textContent).toBe("=1+1");
    expect(new Set(["A1", "A2", "A3", "C2"].map((r) => c(r).getAttribute("s"))).size).toBe(4);
    expect(of(fs, "xl/styles.xml")).toContain("FF0D9488"); expect(of(fs, "xl/workbook.xml")).toContain('name="Rack HQ A01 正面"');
  });
  it("ODS：同一套樣式，標題列凍結；ODT 也有底色", () => {
    const fs = odfFiles("ods", "Rack 'A'", cols, rows); fs.forEach((f) => parse(f.text));
    const x = of(fs, "content.xml");
    expect(x).toContain("table:table-header-rows"); expect(x).toContain('office:value-type="float" office:value="36"'); expect(x).toContain('fo:background-color="#0D9488"'); expect(x).toContain("table:display-filter-buttons");
    expect(of(fs, "settings.xml")).toContain("VerticalSplitPosition"); expect(of(fs, "META-INF/manifest.xml")).toContain("styles.xml");
    expect(of(odfFiles("odt", "T", cols, rows), "content.xml")).toContain('fo:background-color="#1F6B4A"');
  });
});
