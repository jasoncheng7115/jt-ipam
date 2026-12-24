<script setup lang="ts">
/**
 * Sunshine 連線清單：進行中的、畫面已中斷但 PC 上的程式還留著的，以及 90 天內的紀錄。
 * 一般使用者看到自己的；能管理那個子網路的人看到全部（後端決定）。
 */
import { computed, h, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import { NButton, NDataTable, NIcon, NInput, NModal, NRadioButton, NRadioGroup, NTag, useMessage, type DataTableColumns, type DataTableSortState } from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { Sunshine, type SunshineSessionRow } from "@/api/sunshineAdmin";
import { CancelIcon, DisconnectedIcon, EndAppIcon, RefreshIcon } from "@/icons";
import { fmtDateTime } from "@/utils/datetime";
import { sunshineReason, sunshineStream } from "@/utils/sunshine";
import { useUiStore } from "@/stores/ui";

const props = defineProps<{ addressId?: string }>();
const emit = defineEmits<{ (e: "changed"): void }>();
const { t, te } = useI18n();
const msg = useMessage();
const ui = useUiStore();

const state = ref<"open" | "all">("open");
const rows = ref<SunshineSessionRow[]>([]);
const total = ref(0);
const page = ref(1);
const sortKey = ref<string | null>(null);
const sortOrder = ref<"ascend" | "descend" | false>(false);
const loading = ref(false);
const stopping = ref<string | null>(null);
const asking = ref<SunshineSessionRow | null>(null);     // 正在填原因的那一筆（結束別人的）
const reason = ref("");
const live = (r: SunshineSessionRow) => r.status === "connecting" || r.status === "active";

async function load(quiet = false) {
  if (!quiet) loading.value = true;
  try {
    const r = await Sunshine.sessions({ state: state.value, address_id: props.addressId, page: page.value,
                                        page_size: Math.min(ui.pageSize, 200),
                                        ...(sortKey.value ? { sort: sortKey.value, order: sortOrder.value === "descend" ? "desc" as const : "asc" as const } : {}) });
    rows.value = r.items;
    total.value = r.total;
  } catch (e) { if (!quiet) msg.error(apiErrMsg(e)); } finally { loading.value = false; }
}
async function stop(r: SunshineSessionRow, mode: "disconnect" | "quit", why = "") {
  stopping.value = r.id + mode;
  try {
    await Sunshine.stop(r.id, mode, why);
    asking.value = null;
    msg.success(t("sunshine.stop_sent"));
    await load(true);
    emit("changed");
  } catch (e) { msg.error(apiErrMsg(e)); } finally { stopping.value = null; }
}
function end(r: SunshineSessionRow) {
  if (r.mine) { void stop(r, "quit"); return; }
  reason.value = "";
  asking.value = r;
}
/** 後端分頁，所以排序也交給後端 */
function onSorter(st: DataTableSortState | DataTableSortState[] | null) {
  const one = Array.isArray(st) ? st[0] : st;
  sortKey.value = one && one.order ? String(one.columnKey) : null;
  sortOrder.value = one ? one.order : false;
  reload();
}
const sorting = (key: string) => ({ sorter: true as const, sortOrder: sortKey.value === key ? sortOrder.value : false as const });
function reload() { page.value = 1; void load(); }

let timer: ReturnType<typeof setInterval> | undefined;
onMounted(() => {
  void load();
  timer = setInterval(() => { if (!document.hidden && state.value === "open") void load(true); }, 10_000);
});
onBeforeUnmount(() => clearInterval(timer));
defineExpose({ load });

function status(r: SunshineSessionRow) {
  if (!live(r) && r.app_open) return { type: "warning" as const, text: t("sunshine.st_kept") };
  const type = r.status === "active" ? "success" : r.status === "connecting" ? "info" : r.status === "failed" ? "error" : "default";
  return { type: type as "success" | "info" | "error" | "default", text: t(`sunshine.st_${r.status}`) };
}
const columns = computed<DataTableColumns<SunshineSessionRow>>(() => [
  { title: t("cols.status"), key: "status", ...sorting("status"), width: 120,
    render: (r) => h(NTag, { size: "small", bordered: false, type: status(r).type }, () => status(r).text) },
  ...(props.addressId ? [] : [{ title: "PC", key: "host_name", ...sorting("host_name"), minWidth: 170, render: (r: SunshineSessionRow) =>
    h("div", null, [
      r.address_id ? h(RouterLink, { to: `/addresses/${r.address_id}`, style: "color:#18a058;text-decoration:none" },
                       () => r.address) : r.address,
      r.host_name ? h("div", { style: "font-size:12px;opacity:.7" }, r.host_name) : null,
    ]) }]),
  { title: t("sunshine.col_user"), key: "username", ...sorting("username"), minWidth: 110 },
  { title: t("sunshine.col_app"), key: "app_name", ...sorting("app_name"), minWidth: 120 },
  { title: t("sunshine.col_started"), key: "started_at", ...sorting("started_at"), width: 170, render: (r) => fmtDateTime(r.started_at ?? r.created_at) },
  { title: t("sunshine.col_stream"), key: "stream", minWidth: 210, render: (r) => sunshineStream(r) || "—" },
  { title: t("sunshine.col_ended"), key: "ended_at", ...sorting("ended_at"), minWidth: 210, render: (r) => {
    if (live(r)) return "—";
    return h("div", null, [
      [r.ended_at ? fmtDateTime(r.ended_at) : "", sunshineReason(t, te, r.end_reason)].filter(Boolean).join(" · ") || "—",
      r.app_open && r.quit_at
        ? h("div", { style: "font-size:12px;opacity:.7" }, t("sunshine.kept_until", { at: fmtDateTime(r.quit_at) })) : null,
      r.app_open && r.quit_error
        ? h("div", { style: "font-size:12px;color:#d03050" }, t("sunshine.quit_failed", { n: r.quit_attempts })) : null,
    ]);
  } },
  { title: t("cols.actions"), key: "actions", width: 220, render: (r) => {
    const off = stopping.value !== null;
    return h("div", { style: "display:flex;gap:6px" }, [
      r.mine && live(r) ? h(NButton, { size: "tiny", disabled: off, loading: stopping.value === `${r.id}disconnect`,
                                       onClick: () => stop(r, "disconnect") },
                            { icon: () => h(NIcon, null, () => h(DisconnectedIcon)), default: () => t("sunweb.leave") }) : null,
      live(r) || r.app_open ? h(NButton, { size: "tiny", type: "error", ghost: true, disabled: off,
                                           loading: stopping.value === `${r.id}quit`, onClick: () => end(r) },
                                { icon: () => h(NIcon, null, () => h(EndAppIcon)), default: () => t("sunweb.end") }) : null,
    ]);
  } },
]);
const pagination = computed(() => ({
  page: page.value, pageSize: Math.min(ui.pageSize, 200), itemCount: total.value,
  prefix: () => t("common.total_rows", { n: total.value }),
  onUpdatePage: (p: number) => { page.value = p; void load(); },
}));
</script>

<template>
  <div data-testid="sunshine-sessions">
    <div class="bar">
      <n-radio-group v-model:value="state" size="small" @update:value="reload">
        <n-radio-button value="open">{{ t("sunshine.sessions_open") }}</n-radio-button>
        <n-radio-button value="all">{{ t("sunshine.sessions_all") }}</n-radio-button>
      </n-radio-group>
      <n-button size="small" :loading="loading" @click="load()">
        <template #icon><n-icon><RefreshIcon /></n-icon></template>{{ t("common.refresh") }}
      </n-button>
    </div>
    <n-data-table remote size="small" :bordered="false" :columns="columns" :data="rows" :loading="loading"
                  :pagination="pagination" @update:sorter="onSorter" :row-key="(r: SunshineSessionRow) => r.id" :scroll-x="addressId ? 1150 : 1320" />
    <n-modal :show="!!asking" preset="card" style="max-width: 460px"
             :title="t('sunshine.end_other_title', { user: asking?.username ?? '' })" @update:show="asking = null">
      <p class="hint">{{ t("sunshine.end_other_hint", { app: asking?.app_name ?? "" }) }}</p>
      <n-input v-model:value="reason" type="textarea" :rows="2" :maxlength="500" :placeholder="t('sunshine.end_other_ph')"
               data-testid="sunshine-end-reason" />
      <div class="foot">
        <n-button @click="asking = null">
          <template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}
        </n-button>
        <n-button type="error" :disabled="!reason.trim()" :loading="!!stopping" @click="stop(asking!, 'quit', reason.trim())">
          <template #icon><n-icon><EndAppIcon /></n-icon></template>{{ t("sunweb.end") }}
        </n-button>
      </div>
    </n-modal>
  </div>
</template>

<style scoped>
.bar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.hint { font-size: 13px; opacity: .8; margin: 0 0 10px; line-height: 1.6; }
.foot { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
</style>
