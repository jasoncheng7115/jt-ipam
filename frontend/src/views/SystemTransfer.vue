<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import {
  NAlert, NButton, NCard, NCheckbox, NCheckboxGroup, NCode, NDataTable, NDivider,
  NIcon, NInput, NPopconfirm, NRadio, NRadioGroup, NSpace, NSpin, useMessage,
} from "naive-ui";
import { AdminIcon, CancelIcon, DownloadIcon, ExportIcon, ImportIcon, RefreshIcon, SearchIcon, CheckIcon } from "@/icons";
import { apiErrMsg } from "@/api/client";
import { srvText } from "@/utils/wsError";
import { getTask, type BackgroundTask } from "@/api/tasks";
import {
  analyzeImport, applyImport, downloadExport, getTransferSchema, startExport, TransferStalled,
  type AnalyzeResult, type ImportReport, type TransferSchema,
} from "@/api/systemTransfer";
import { saveBlob } from "@/utils/saveFile";
import { lastOnly } from "@/utils/lastOnly";
import { autoSort } from "@/composables/useTableSort";

const { t } = useI18n();
const msg = useMessage();

// ─────────────────── schema / scope ───────────────────
const schema = ref<TransferSchema | null>(null);
const scope = ref<string[]>([]);
// 剛進頁面時各類筆數還在統計（大站要好幾秒），按鈕反灰卻沒說為什麼，使用者以為壞了（2026-10-15）
const counting = ref(true);
const countError = ref("");

async function loadSchema() {
  counting.value = true;
  countError.value = "";
  try {
    schema.value = await getTransferSchema();
    scope.value = [...schema.value.default_scope];
  } catch (e) {
    countError.value = apiErrMsg(e);
  } finally {
    counting.value = false;
  }
}
onMounted(loadSchema);

function scopeCount(cat: string): number {
  return schema.value?.counts?.[cat] ?? 0;
}

// ─────────────────── export ───────────────────
const expPass = ref("");
const expPass2 = ref("");
const expBusy = ref(false);
const expTaskId = ref<string | null>(null);
const expReady = ref(false);
const expSummary = ref<Record<string, unknown> | null>(null);

/** 等背景工作做完：上一次問到了才問下一次；換了工作或離開這一頁就不再等（回 null）。
 *  工作紀錄不見了（連續三次 404）就停下來講明，不會一直轉圈 */
class TaskGone extends Error {}
async function follow(id: string, mine: () => boolean, tell: (s: string) => void = () => { /* 不顯示 */ }): Promise<BackgroundTask | null> {
  let failing = 0;
  for (let gone = 0; ;) {
    await new Promise((ok) => setTimeout(ok, 1500));
    if (!mine()) return null;
    try {
      const tk = await getTask(id);
      if (!mine()) return null;
      gone = failing = 0; tell(tk.status);
      if (tk.status !== "pending" && tk.status !== "running") return tk;
    } catch (e: any) {
      if (!mine()) return null;
      if (e?.response?.status === 404 && ++gone >= 3) throw new TaskGone();
      // 大檔匯入時伺服器可能忙一陣子、也可能正在重新啟動；連續五分鐘都問不到才停下來
      failing ||= Date.now();
      if (Date.now() - failing > 300_000) throw new TaskGone();
    }
  }
}
const why = (e: unknown) => (e instanceof TaskGone ? t("system_transfer.task_gone") : apiErrMsg(e));
const expTurn = lastOnly();

/** 「產生匯出檔」不能按的原因（按鈕旁邊直接講，見 feedback_busy_buttons） */
const exportBlocker = computed(() => {
  if (counting.value) return t("system_transfer.why_counting");
  if (countError.value) return t("system_transfer.why_count_failed");
  if (!scope.value.length) return t("system_transfer.why_no_scope");
  if (expPass.value.length < 8) return t("system_transfer.why_pass_short");
  if (expPass.value !== expPass2.value) return t("system_transfer.why_pass_mismatch");
  return "";
});
const canExport = computed(() => !exportBlocker.value);

async function runExport() {
  if (!canExport.value || expBusy.value) return;
  const mine = expTurn();
  expBusy.value = true;
  expReady.value = false;
  expSummary.value = null;
  try {
    const { task_id } = await startExport(scope.value, expPass.value);
    if (!mine()) return;
    expTaskId.value = task_id;
    const tk = await follow(task_id, mine);
    if (!tk) return;
    if (tk.status === "succeeded") {
      expReady.value = true;
      expSummary.value = tk.summary;
      msg.success(t("system_transfer.export_ready"));
    } else msg.error(tk.error || t("system_transfer.export_failed"));
  } catch (e) {
    if (mine()) msg.error(why(e));
  } finally {
    if (mine()) expBusy.value = false;
  }
}

const downloading = ref(false);
/** 離開這一頁時，還在傳的都停掉 */
const leaving = new AbortController();
async function doDownload() {
  if (!expTaskId.value || downloading.value) return;
  downloading.value = true;
  try {
    // 下載途中可能又產生一份：檔名先記下來，不可以等下載完再讀
    const id = expTaskId.value, fname = (expSummary.value?.filename as string) || `jt-ipam-export-${id}.json`;
    const blob = await downloadExport(id, leaving.signal);
    // 伺服器端每次下載都記稽核（system_export_download）
    saveBlob(fname, blob, blob.type, { source: "system-export", audited: true });
  } catch (e) {
    if (!leaving.signal.aborted) msg.error(e instanceof TransferStalled ? t("errors.xfer_stalled") : t("system_transfer.download_failed"));
  } finally {
    downloading.value = false;
  }
}

// ─────────────────── import ───────────────────
const impFile = ref<File | null>(null);
const impPass = ref("");
const impMode = ref<"merge" | "replace">("merge");
/** 匯入正在做哪一步；同一時間只做一件 */
const impStep = ref<"" | "analyze" | "preview" | "apply">("");
const impBusy = computed(() => impStep.value !== "");
const analyzed = ref<AnalyzeResult | null>(null);
const report = ref<ImportReport | null>(null);

/** 匯入時整列寫不進去的筆數。這個不能只當成表格裡的一欄 —— 客戶就是因為畫面
 *  一律顯示綠色「匯入完成」，事後才發現裝置少了一半。 */
const failedRows = computed(() => Object.values(report.value?.tables ?? {}).reduce((a, v) => a + (v.errored ?? 0), 0) + (report.value?.central_secrets?.errored ?? 0));
/** 列寫進去了、但指向別的物件的欄位補不回來；原因伺服器最多給 20 筆，筆數要用總數算 */
const failedRefs = computed(() => { const d = report.value?.deferred_refs; return d ? Math.max(0, d.total - d.fixed) : 0; });
/** 取代模式清不掉的表：裡面還有這台原本的資料 */
const notCleared = computed(() => report.value?.not_cleared ?? []);
/** 沒有完整匯入的每一種情形，各說一句 */
const shortfalls = computed(() => [
  failedRows.value && t(report.value?.dry_run ? "system_transfer.preview_failed_rows" : "system_transfer.import_partial", { n: failedRows.value }),
  failedRefs.value && t("system_transfer.partial_refs", { n: failedRefs.value }),
  notCleared.value.length && t("system_transfer.partial_not_cleared", { n: notCleared.value.length }),
  report.value?.audit_missing && t("system_transfer.audit_missing"),
].filter((x): x is string => !!x));
const failureReasons = computed(() => {
  const r = report.value;
  if (!r) return [] as string[];
  return [...notCleared.value, ...(r.central_secrets?.errors ?? []), ...(r.deferred_refs?.errors ?? []),
    ...Object.entries(r.tables ?? {}).flatMap(([k, v]) => (v.errors ?? []).map((e) => `${k}: ${e}`))];
});
const impTaskId = ref<string | null>(null);
const impTaskStatus = ref<string | null>(null);
/** 匯入完成後伺服器就刪掉這份暫存檔：要再匯入得重新分析 */
/** 分析過的這一份不能再匯入的原因：已匯入、暫存檔不在了、送出去了但不知道結果 */
const used = ref<"" | "done" | "expired" | "unknown" | "commit" | "noreport">("");
const whyUsed = computed(() => (used.value ? t({ done: "system_transfer.why_used", expired: "errors.xfer_staging_expired", unknown: "system_transfer.task_gone", commit: "system_transfer.commit_unknown", noreport: "tasks.summary.unavailable" }[used.value]) : ""));
const applyTurn = lastOnly();
// 預覽是照某一種模式算的，換了模式就不能再留著
watch(impMode, () => { if (report.value?.dry_run) report.value = null; });

const analyzeTurn = lastOnly();
let analyzing: AbortController | null = null;
/** 停止分析：換了檔案、使用者取消、離開這一頁。之後才回來的結果不收，不然會套用到前一個檔案 */
function stopAnalyze() {
  analyzeTurn();
  analyzing?.abort(); analyzing = null;
  if (impStep.value === "analyze") impStep.value = "";
}
function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement;
  stopAnalyze();
  impFile.value = input.files?.[0] ?? null;
  analyzed.value = null;
  used.value = "";
  report.value = null;
  impTaskId.value = null;
}

async function doAnalyze() {
  if (!impFile.value || !impPass.value || impBusy.value) return;
  const mine = analyzeTurn(), ctl = (analyzing = new AbortController());
  impStep.value = "analyze";
  analyzed.value = null;
  used.value = "";
  report.value = null;
  impTaskId.value = null;
  try {
    const r = await analyzeImport(impFile.value, impPass.value, ctl.signal);
    if (mine()) analyzed.value = r;
  } catch (e: any) {
    if (mine()) msg.error(e instanceof TransferStalled ? t("errors.xfer_stalled") : e?.response?.status === 413 && !e.response.data?.detail ? t("errors.xfer_file_too_large") : apiErrMsg(e));
  } finally {
    if (mine()) { impStep.value = ""; analyzing = null; }
  }
}

const countRows = computed(() => {
  if (used.value && used.value !== "expired" && !report.value) return [];       // 已經送出去：檔案裡的筆數不是匯入的結果
  const src = report.value?.tables
    ? Object.entries(report.value.tables).map(([k, v]) => ({ table: k, ...v }))
    : Object.entries(analyzed.value?.counts ?? {}).map(([k, v]) => ({
        table: k, inserted: v, updated: 0, skipped: 0, errored: 0,
      }));
  return src.filter((r) => r.inserted || r.updated || r.skipped || r.errored);
});

const reportColumns = computed(() => autoSort([
  { title: t("system_transfer.col_table"), key: "table" },
  { title: "+", key: "inserted", width: 70 },
  { title: "~", key: "updated", width: 70 },
  { title: "skip", key: "skipped", width: 70 },
  { title: t("system_transfer.col_errored"), key: "errored", width: 80 },
]));

async function doApply(dryRun: boolean) {
  if (!analyzed.value || !impPass.value || impBusy.value || used.value) return;
  const mine = applyTurn();
  impStep.value = dryRun ? "preview" : "apply";
  report.value = null;
  impTaskId.value = null;
  try {
    const res = await applyImport(analyzed.value.token, impPass.value, impMode.value, dryRun);
    if (!mine()) return;
    if (res.dry_run && res.report) {
      report.value = res.report;
      msg.info(t("system_transfer.dry_run_done"));
    } else if (res.task_id) {
      impTaskId.value = res.task_id; used.value = "unknown";        // 送出去了：沒有確定失敗之前不可以再送一次
      impTaskStatus.value = "running";
      const tk = await follow(res.task_id, mine, (x) => { impTaskStatus.value = x; });
      if (!tk) return;
      if (tk.status === "succeeded") {
        used.value = "done";
        report.value = tk.summary && !tk.summary.summary_unavailable ? (tk.summary as unknown as ImportReport) : null;
        if (shortfalls.value.length) msg.warning(shortfalls.value[0]);
        else if (!report.value) { used.value = "noreport"; msg.warning(whyUsed.value); }      // 沒有報告不等於沒有失敗
        else msg.success(t("system_transfer.import_done"));
      } else if (/^(CommitUnknownError|interrupted)\b/.test(tk.error ?? "")) { used.value = "commit"; msg.error(whyUsed.value); }      // 可能已經寫進去了：不給再按
      else { used.value = ""; msg.error(tk.error || t("system_transfer.import_failed")); }
    }
  } catch (e: any) {
    if (!mine()) return;
    if (e?.response?.status === 410) used.value = "expired";        // 再按也一樣，要重新分析
    else if (!dryRun && !e?.response && !(e instanceof TaskGone)) used.value = "unknown";      // 送出去了、回應沒回來：可能已經在匯入
    msg.error(why(e));
  } finally {
    if (mine()) impStep.value = "";
  }
}

onUnmounted(() => { leaving.abort(); stopAnalyze(); expTurn(); applyTurn(); });
</script>

<template>
  <div class="st-wrap">
    <n-card>
      <template #header>
        <n-space align="center" :wrap-item="false">
          <n-icon :size="22"><AdminIcon /></n-icon>
          <span>{{ t("system_transfer.title") }}</span>
        </n-space>
      </template>
      <n-alert type="info" :bordered="false" style="margin-bottom: 4px">
        {{ t("system_transfer.intro") }}
      </n-alert>
    </n-card>

    <div class="st-cols">
    <!-- ═══════════ 匯出 ═══════════ -->
    <n-card>
      <template #header>
        <n-space align="center" :wrap-item="false">
          <n-icon :size="18"><ExportIcon /></n-icon>
          <span>{{ t("system_transfer.export_title") }}</span>
        </n-space>
      </template>

      <div class="st-group">
        <div class="st-label">{{ t("system_transfer.scope_label") }}</div>
        <!-- 一項一列：名稱與筆數同一行（筆數靠右對齊），內容說明在下一行。以前三欄格子裡
             名稱一長就把筆數擠到下一行，看起來亂（使用者回報） -->
        <div v-if="counting" class="st-counting" data-testid="st-counting">
          <n-spin :size="16" /><span>{{ t("system_transfer.counting") }}</span>
        </div>
        <n-alert v-else-if="countError" type="error" :bordered="false" data-testid="st-count-error">
          <n-space align="center" :wrap-item="false">
            <span>{{ t("system_transfer.count_failed", { reason: countError }) }}</span>
            <n-button size="small" @click="loadSchema">
              <template #icon><n-icon><RefreshIcon /></n-icon></template>{{ t("system_transfer.retry") }}
            </n-button>
          </n-space>
        </n-alert>
        <n-checkbox-group v-model:value="scope">
          <div class="st-scope-list">
            <n-checkbox v-for="cat in schema?.scopes ?? []" :key="cat" :value="cat" class="st-scope-row"
                        :data-testid="`st-scope-${cat}`">
              <span class="st-scope-line">
                <span class="st-scope-name">{{ t(`system_transfer.scope.${cat}`) }}</span>
                <span class="st-scope-count">{{ scopeCount(cat).toLocaleString() }}</span>
              </span>
              <span class="st-scope-desc">{{ t(`system_transfer.scope_desc.${cat}`) }}</span>
            </n-checkbox>
          </div>
        </n-checkbox-group>
        <div class="st-hint">{{ t(`system_transfer.scope_hint`) }}</div>
      </div>

      <div class="st-group">
        <div class="st-label">{{ t("system_transfer.passphrase") }}</div>
        <n-space vertical style="max-width: 420px">
          <n-input v-model:value="expPass" type="password" show-password-on="click"
                   :placeholder="t('system_transfer.passphrase_ph')" />
          <n-input v-model:value="expPass2" type="password" show-password-on="click"
                   :placeholder="t('system_transfer.passphrase_confirm')" />
        </n-space>
        <div class="st-hint">{{ t("system_transfer.passphrase_hint") }}</div>
      </div>

      <n-space align="center">
        <n-button type="primary" :disabled="!canExport" :loading="expBusy" @click="runExport">
          <template #icon><n-icon><ExportIcon /></n-icon></template>
          {{ t("system_transfer.generate") }}
        </n-button>
        <n-button v-if="expReady" type="success" :loading="downloading" @click="doDownload">
          <template #icon><n-icon><DownloadIcon /></n-icon></template>
          {{ t("system_transfer.download") }}
        </n-button>
        <n-spin v-if="expBusy" :size="16" />
        <span v-if="exportBlocker && !expBusy" class="st-why" data-testid="st-export-why">{{ exportBlocker }}</span>
      </n-space>
    </n-card>

    <!-- ═══════════ 匯入 ═══════════ -->
    <n-card>
      <template #header>
        <n-space align="center" :wrap-item="false">
          <n-icon :size="18"><ImportIcon /></n-icon>
          <span>{{ t("system_transfer.import_title") }}</span>
        </n-space>
      </template>

      <div class="st-group">
        <div class="st-label">{{ t("system_transfer.select_file") }}</div>
        <input type="file" accept=".json,application/json" :disabled="impStep === 'preview' || impStep === 'apply'" @change="onFileChange" />
      </div>

      <div class="st-group">
        <div class="st-label">{{ t("system_transfer.passphrase") }}</div>
        <n-input v-model:value="impPass" type="password" show-password-on="click"
                 style="max-width: 420px" :placeholder="t('system_transfer.passphrase_ph')" />
      </div>

      <n-space align="center" style="margin-bottom: 12px">
        <n-button type="primary" :disabled="!impFile || !impPass || (impBusy && impStep !== 'analyze')" :loading="impStep === 'analyze'" data-testid="st-analyze" @click="doAnalyze">
          <template #icon><n-icon><SearchIcon /></n-icon></template>
          {{ t("system_transfer.analyze") }}
        </n-button>
        <n-button v-if="impStep === 'analyze'" data-testid="st-analyze-stop" @click="stopAnalyze">
          <template #icon><n-icon><CancelIcon /></n-icon></template>
          {{ t("common.cancel") }}
        </n-button>
        <span v-if="!impBusy && (!impFile || !impPass)" class="st-why" data-testid="st-import-why">
          {{ !impFile ? t("system_transfer.why_no_file") : t("system_transfer.why_no_pass") }}
        </span>
      </n-space>

      <template v-if="analyzed">
        <n-divider style="margin: 8px 0" />
        <n-alert v-for="(w, i) in analyzed.warnings" :key="i" type="warning"
                 :bordered="false" style="margin-bottom: 8px">{{ srvText(w) }}</n-alert>

        <div class="st-meta">
          <span>{{ t("system_transfer.source_version") }}:
            <n-code :code="analyzed.metadata.app_version ?? '—'" inline /></span>
          <span>schema: <n-code :code="analyzed.metadata.schema_version ?? '—'" inline /></span>
          <span>{{ t("system_transfer.source_scope") }}: {{ (analyzed.metadata.scope || []).join(", ") }}</span>
        </div>

        <div class="st-group">
          <div class="st-label">{{ t("system_transfer.mode_label") }}</div>
          <n-radio-group v-model:value="impMode" :disabled="impBusy || !!used">
            <n-space>
              <n-radio value="merge">{{ t("system_transfer.mode_merge") }}</n-radio>
              <n-radio value="replace">{{ t("system_transfer.mode_replace") }}</n-radio>
            </n-space>
          </n-radio-group>
          <div class="st-hint">
            {{ impMode === "replace" ? t("system_transfer.mode_replace_hint") : t("system_transfer.mode_merge_hint") }}
          </div>
        </div>

        <n-data-table v-if="countRows.length" size="small" :columns="reportColumns"
                      :data="countRows" :max-height="320" style="margin: 8px 0" />

        <n-space align="center">
          <n-button :disabled="impStep === 'apply' || !!used" :loading="impStep === 'preview'" data-testid="st-preview" @click="doApply(true)"><template #icon><n-icon><SearchIcon /></n-icon></template>
            {{ t("system_transfer.dry_run") }}
          </n-button>
          <n-popconfirm @positive-click="doApply(false)">
            <template #trigger>
              <n-button type="error" :disabled="impStep === 'preview' || !!used" :loading="impStep === 'apply'" data-testid="st-apply"><template #icon><n-icon><CheckIcon /></n-icon></template>
                {{ t("system_transfer.apply") }}
              </n-button>
            </template>
            {{ impMode === "replace" ? t("system_transfer.confirm_replace") : t("system_transfer.confirm_merge") }}
          </n-popconfirm>
          <span v-if="used && !impBusy" class="st-why" data-testid="st-used">{{ whyUsed }}</span>
          <span v-if="impTaskId && impBusy" style="opacity: 0.7">
            {{ t("system_transfer.importing", { status: impTaskStatus ?? "queued" }) }}
          </span>
        </n-space>

        <n-alert v-if="report && !report.dry_run && !shortfalls.length" type="success"
                 :bordered="false" style="margin-top: 12px">
          {{ t("system_transfer.import_done") }}
        </n-alert>
        <!-- 有寫不進去的列、補不回來的對應、清不掉的表，就不可以說「完成」 -->
        <n-alert v-else-if="report && shortfalls.length" type="warning" data-testid="st-partial"
                 :bordered="false" style="margin-top: 12px" :title="shortfalls[0]">
          <div v-for="x in shortfalls.slice(1)" :key="x">{{ x }}</div>
          <div v-if="failedRows && !report.dry_run">{{ t("system_transfer.import_partial_hint") }}</div>
          <ul v-if="failureReasons.length" class="fail-list">
            <li v-for="(e, i) in failureReasons" :key="i">{{ e }}</li>
          </ul>
        </n-alert>
      </template>
    </n-card>
    </div>
  </div>
</template>

<style scoped>
.st-counting { display: flex; align-items: center; gap: 8px; font-size: 13px; opacity: .8; margin: 4px 0 10px; }
.st-why { font-size: 12.5px; opacity: .7; }
.fail-list { margin: 6px 0 0; padding-left: 18px; font-size: 12px; opacity: 0.85; word-break: break-all; max-height: 260px; overflow-y: auto; }
.fail-list li { margin-bottom: 2px; }
.st-wrap { display: flex; flex-direction: column; gap: 16px; }
/* 匯出 / 匯入 並排；寬螢幕兩欄用滿版面，窄螢幕自動堆疊 */
.st-cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(460px, 100%), 1fr)); gap: 16px; align-items: start; }
.st-group { margin-bottom: 18px; }
.st-label { font-weight: 600; margin-bottom: 8px; }
.st-hint { font-size: 12px; opacity: 0.65; margin-top: 6px; }
.st-scope-list { display: flex; flex-direction: column; border: 1px solid var(--n-border-color, rgba(128,128,128,.22)); border-radius: 8px; }
.st-scope-row { display: flex; width: 100%; box-sizing: border-box; padding: 9px 12px; align-items: flex-start; margin-right: 0; }
.st-scope-row + .st-scope-row { border-top: 1px solid var(--n-border-color, rgba(128,128,128,.16)); }
.st-scope-row :deep(.n-checkbox__label) { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.st-scope-line { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
.st-scope-name { font-weight: 500; }
.st-scope-count { font-variant-numeric: tabular-nums; font-size: 12.5px; opacity: .7; white-space: nowrap; }
.st-scope-desc { font-size: 12px; opacity: .6; line-height: 1.5; }
.st-meta { display: flex; flex-wrap: wrap; gap: 16px; font-size: 13px; margin-bottom: 14px; opacity: 0.85; }
</style>
