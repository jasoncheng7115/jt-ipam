import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { createI18n } from "vue-i18n";
import { NMessageProvider } from "naive-ui";
import { h } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import zh from "@/i18n/zh-TW.json";
import SystemTransfer from "@/views/SystemTransfer.vue";

const api = vi.hoisted(() => ({ analyzeImport: vi.fn(), applyImport: vi.fn(), getTask: vi.fn() }));
vi.mock("@/api/systemTransfer", () => ({
  getTransferSchema: () => Promise.resolve({ scopes: [], default_scope: [], counts: {}, schema_version: "1", app_version: "1" }),
  startExport: vi.fn(), downloadExport: vi.fn(), TransferStalled: class extends Error {}, analyzeImport: api.analyzeImport, applyImport: api.applyImport,
}));
vi.mock("@/api/tasks", () => ({ getTask: api.getTask }));

const result = (token: string) => ({ token, metadata: { format_version: 1, app_version: "1", schema_version: "1", scope: ["devices"], exported_at: null, encrypted: true }, target_schema_version: "1", counts: { devices: 2 }, central_secrets: 0, warnings: [] });
const report = (dry_run: boolean, errored: number) => ({ mode: "merge", dry_run, tables: {}, central_secrets: { inserted: 1, updated: 0, skipped: 0, errored, errors: errored ? ["encrypted_secrets ldap: no key"] : [] } });

let w: VueWrapper;
const text = () => w.text() + document.body.textContent;
async function pick(name: string) {
  const el = w.find("input[type=file]");
  Object.defineProperty(el.element, "files", { value: [new File(["{}"], name)], configurable: true });
  await el.trigger("change");
}
const press = (id: string) => w.find(`[data-testid=${id}]`).trigger("click");
async function apply() {
  await press("st-apply"); await flushPromises();
  const ok = [...document.querySelectorAll<HTMLElement>(".n-popconfirm__action .n-button--primary-type")].pop()!;
  ok.click(); await flushPromises();
}
describe("system import", () => {
  beforeEach(async () => {
    vi.clearAllMocks();
    w = mount({ render: () => h(NMessageProvider, null, { default: () => h(SystemTransfer) }) }, { attachTo: document.body, global: { plugins: [createI18n({ legacy: false, locale: "zh-TW", messages: { "zh-TW": zh } })] } });
    await flushPromises();
    await w.findAll("input[type=password]").slice(-1)[0].setValue("passphrase-1");
  });
  afterEach(() => { w.unmount(); document.body.innerHTML = ""; vi.useRealTimers(); });

  it("the analysis of the previous file is thrown away when another file is picked", async () => {
    const wait: ((v: unknown) => void)[] = [], signals: AbortSignal[] = [];
    api.analyzeImport.mockImplementation((_f, _p, s) => { signals.push(s); return new Promise((ok) => wait.push(ok)); });
    await pick("old.json"); await press("st-analyze"); await pick("new.json");
    expect(signals[0].aborted).toBe(true);
    wait[0](result("old")); await flushPromises();
    expect(w.find("[data-testid=st-apply]").exists()).toBe(false);
    await press("st-analyze"); wait[1](result("new")); await flushPromises();
    expect(w.find("[data-testid=st-apply]").exists()).toBe(true);
    api.applyImport.mockReturnValue(new Promise(() => { /* 還沒回來 */ }));
    await apply(); expect(api.applyImport.mock.calls[0][0]).toBe("new");
    // 還沒拿到工作編號之前再按一次：不會送第二份
    expect(w.find("[data-testid=st-apply]").classes().join(" ")).toContain("loading");
    expect(w.find("input[type=file]").attributes("disabled")).toBeDefined();
  });
  it("a staged file that is gone has to be analysed again", async () => {
    api.analyzeImport.mockResolvedValue(result("t"));
    await pick("a.json"); await press("st-analyze"); await flushPromises();
    api.applyImport.mockRejectedValueOnce({ response: { status: 410, data: { detail: "expired" } } });
    await apply();
    expect(w.find("[data-testid=st-used]").text()).toContain("過期"); expect(w.find("[data-testid=st-apply]").attributes("disabled")).toBeDefined();
  });
  it("a refused import leaves the page usable, and rows that could not be written are not called a success", async () => {
    api.analyzeImport.mockResolvedValue(result("t"));
    await pick("a.json"); await press("st-analyze"); await flushPromises();
    api.applyImport.mockRejectedValueOnce({ response: { status: 503, data: { detail: "busy" } } });
    await apply();
    expect(w.find("[data-testid=st-apply]").classes().join(" ")).not.toContain("loading");
    vi.useFakeTimers();
    api.applyImport.mockResolvedValue({ dry_run: false, task_id: "1" }); api.getTask.mockResolvedValue({ status: "succeeded", summary: report(false, 1) });
    await press("st-apply"); await vi.advanceTimersByTimeAsync(300);
    [...document.querySelectorAll<HTMLElement>(".n-popconfirm__action .n-button--primary-type")].pop()!.click();
    await vi.advanceTimersByTimeAsync(2000);
    expect(text()).toContain("有 1 列沒有寫入"); expect(text()).toContain("encrypted_secrets ldap: no key"); expect(text()).not.toContain("匯入完成。");
    expect(w.find("[data-testid=st-apply]").classes().join(" ")).not.toContain("loading");
  });
  const start = async () => {
    api.analyzeImport.mockResolvedValue(result("t"));
    await pick("a.json"); await press("st-analyze"); await flushPromises();
    vi.useFakeTimers();
    api.applyImport.mockResolvedValue({ dry_run: false, task_id: "1" });
  };
  const go = async () => {
    await press("st-apply"); await vi.advanceTimersByTimeAsync(300);
    [...document.querySelectorAll<HTMLElement>(".n-popconfirm__action .n-button--primary-type")].pop()!.click();
  };
  it("waits for each answer before asking again, and says so when the task record is gone", async () => {
    await start();
    let answer!: (v: unknown) => void;
    api.getTask.mockImplementation(() => new Promise((ok) => { answer = ok; }));
    await go(); await vi.advanceTimersByTimeAsync(9000);
    expect(api.getTask).toHaveBeenCalledTimes(1);                         // 還沒回來就不再問
    api.getTask.mockRejectedValue({ response: { status: 404 } });
    answer({ status: "running" }); await vi.advanceTimersByTimeAsync(6000);
    expect(text()).toContain("結果不明"); expect(w.find("[data-testid=st-apply]").classes().join(" ")).not.toContain("loading");
    // 送出去了又不知道結果：不可以再送一次
    expect(w.find("[data-testid=st-used]").text()).toContain("結果不明"); expect(w.find("[data-testid=st-apply]").attributes("disabled")).toBeDefined();
  });
  it("an import that failed can be started again", async () => {
    await start();
    api.getTask.mockResolvedValue({ status: "failed", error: "database is locked" });
    await go(); await vi.advanceTimersByTimeAsync(2000);
    expect(text()).toContain("database is locked"); expect(w.find("[data-testid=st-apply]").attributes("disabled")).toBeUndefined();
  });
  it("references and tables that were not complete are told, and the file is used up", async () => {
    await start();
    api.getTask.mockResolvedValue({ status: "succeeded", summary: { ...report(false, 0), deferred_refs: { fixed: 1, total: 31, errors: ["devices.primary_ip"] }, not_cleared: ["customers: locked"] } });
    await go(); await vi.advanceTimersByTimeAsync(2000);
    expect(text()).toContain("30 個指向其他物件的欄位沒有補回"); expect(text()).toContain("有 1 張資料表沒有清空");
    expect(text()).toContain("customers: locked"); expect(text()).not.toContain("匯入完成。");
    expect(w.find("[data-testid=st-used]").exists()).toBe(true); expect(w.find("[data-testid=st-apply]").attributes("disabled")).toBeDefined();
  });
  it("a preview belongs to its mode", async () => {
    await start();
    api.applyImport.mockResolvedValue({ dry_run: true, report: report(true, 1) });
    await press("st-preview"); await vi.advanceTimersByTimeAsync(10);
    expect(text()).toContain("有 1 列會寫不進去");
    await w.findAll("input[type=radio]").slice(-1)[0].setValue(true); await vi.advanceTimersByTimeAsync(10);
    expect(text()).not.toContain("有 1 列會寫不進去");
  });
});
