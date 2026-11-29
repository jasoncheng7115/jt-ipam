import { describe, it, expect, vi, beforeEach } from "vitest";

// GitHub issue #62：清單的「欄位」選單列出自訂欄位，勾了就顯示在表格裡（子網路、IP、裝置）
const get = vi.fn();
vi.mock("@/api/client", () => ({ apiClient: { get: (...a: unknown[]) => get(...a) } }));

const DEFS = [
  { id: "1", object_type: "device", name: "asset_tag", label_zh_tw: "財產編號", label_en_us: "Asset tag",
    field_type: "text", options: null, validation_regex: null, required: false, display_order: 2 },
  { id: "2", object_type: "device", name: "in_warranty", label_zh_tw: "保固中", label_en_us: "In warranty",
    field_type: "bool", options: null, validation_regex: null, required: false, display_order: 1 },
  { id: "3", object_type: "device", name: "roles", label_zh_tw: null, label_en_us: "Roles",
    field_type: "multi_select", options: { choices: ["web", "db"] }, validation_regex: null, required: false, display_order: 3 },
];

async function load(locale = "zh-TW") {
  vi.resetModules();
  const { i18n } = await import("@/i18n");
  (i18n.global.locale as any).value = locale;
  const mod = await import("@/composables/useCustomFieldColumns");
  const c = mod.useCustomFieldColumns("device");
  for (let i = 0; i < 6; i++) await Promise.resolve();
  return c;
}

describe("useCustomFieldColumns", () => {
  beforeEach(() => { get.mockReset(); get.mockResolvedValue({ data: { items: DEFS } }); });

  it("欄位 key 是 cf_<名稱>，照 display_order 排，標題跟著語系", async () => {
    const c = await load("zh-TW");
    expect(get).toHaveBeenCalledWith("/api/v1/custom-fields", { params: { object_type: "device", page_size: 500 } });
    expect(c.keys.value).toEqual(["cf_in_warranty", "cf_asset_tag", "cf_roles"]);
    expect(c.pickerItems.value.map((x) => x.label)).toEqual(["保固中", "財產編號", "Roles"]);
  });

  it("值轉成可讀文字：布林、複選、空值；匯出用同一份文字", async () => {
    const c = await load("en-US");
    const [warranty, tag, roles] = c.columns.value as any[];
    const row = { custom_fields: { in_warranty: true, asset_tag: "A-0042", roles: ["web", "db"] } };
    expect(warranty.exportValue(row)).toBe("✓");
    expect(tag.exportValue(row)).toBe("A-0042");
    expect(roles.exportValue(row)).toBe("web, db");
    expect(tag.exportValue({ custom_fields: null })).toBe("");
    expect(warranty.exportValue({ custom_fields: { in_warranty: false } })).toBe("✗");
  });

  it("可以排序（自然排序，空值排最後）", async () => {
    const c = await load();
    const tag = (c.columns.value as any[])[1];
    const rows = [{ custom_fields: { asset_tag: "A-10" } }, { custom_fields: null }, { custom_fields: { asset_tag: "A-9" } }];
    const sorted = [...rows].sort(tag.sorter);
    expect(sorted.map((r: any) => r.custom_fields?.asset_tag ?? null)).toEqual(["A-9", "A-10", null]);
  });
});
