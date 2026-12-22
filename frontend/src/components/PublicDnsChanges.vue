<script setup lang="ts">
/** 對外開放服務的「DNS 異動」頁籤：公開 DNS 上哪個名稱在什麼時候改指到別的地方。每次同步時比對出來，後端分頁。 */
import { computed, h, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NDataTable, NEmpty, NTag, useMessage, type DataTableColumns } from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { listDnsChanges, type DnsChange, type DnsChangeState } from "@/api/cloudflare";
import { useUiStore } from "@/stores/ui";
import { changeName, proxyChanged, stateText } from "@/utils/cloudflareZones";
import { fmtDateTime } from "@/utils/datetime";

const props = defineProps<{ search?: string }>();
const emit = defineEmits<{ (e: "total", n: number): void }>();
const { t } = useI18n();
const msg = useMessage();
const ui = useUiStore();

const rows = ref<DnsChange[]>([]);
const total = ref(0);
const keepDays = ref(90);
const loading = ref(false);
const loaded = ref(false);
const page = ref(1);
const pageSize = ref(ui.pageSize);
let seq = 0;
async function load() {
  const mine = ++seq;
  loading.value = true;
  try {
    const d = await listDnsChanges({ q: props.search, limit: pageSize.value, offset: (page.value - 1) * pageSize.value });
    if (mine !== seq) return;                 // 打字中途的舊查詢比較晚回來：丟掉
    rows.value = d.items; total.value = d.total; keepDays.value = d.keep_days; loaded.value = true;
    emit("total", d.total);
  } catch (e) { if (mine === seq) msg.error(apiErrMsg(e)); } finally { if (mine === seq) loading.value = false; }
}
let timer: ReturnType<typeof setTimeout> | null = null;
watch(() => props.search, () => {
  if (timer) clearTimeout(timer);
  timer = setTimeout(() => { page.value = 1; void load(); }, 300);
});
onMounted(load);
onBeforeUnmount(() => { if (timer) clearTimeout(timer); });
defineExpose({ load });

const pagination = computed(() => ({
  page: page.value, pageSize: pageSize.value, itemCount: total.value, showSizePicker: true, pageSizes: [10, 20, 50, 100, 200, 500],
  prefix: () => t("common.total_rows", { n: total.value }),
  onUpdatePage: (p: number) => { page.value = p; void load(); },
  onUpdatePageSize: (n: number) => { pageSize.value = n; page.value = 1; ui.setPageSize(n); void load(); },
}));

const TONE = { added: "success", changed: "info", removed: "warning" } as const;
const side = (c: DnsChange, s: DnsChangeState | null) => (s
  ? h("div", { style: "word-break:break-word" }, [stateText(s, t),
    proxyChanged(c) ? h("div", { style: "opacity:.7;font-size:12px" }, t(s.proxied ? "surface.pub_proxied" : "surface.pub_direct")) : null])
  : "—");
const cols = computed<DataTableColumns<DnsChange>>(() => [
  { title: () => t("cf_changes.col_at"), key: "at", width: 170, render: (c) => fmtDateTime(c.at) },
  { title: () => t("cf_changes.col_change"), key: "change", width: 100,
    render: (c) => h(NTag, { size: "small", bordered: false, type: TONE[c.change] }, { default: () => t(`cf_changes.${c.change}`) }) },
  { title: () => t("cf_changes.col_name"), key: "name", minWidth: 200, render: (c) => h("span", { style: "word-break:break-word" }, changeName(c, t)) },
  { title: () => t("cf_changes.col_type"), key: "type", width: 90, render: (c) => (c.type === "ZONE" ? "—" : c.type) },
  { title: () => t("cf_changes.col_before"), key: "before", minWidth: 220, render: (c) => side(c, c.before) },
  { title: () => t("cf_changes.col_after"), key: "after", minWidth: 220, render: (c) => side(c, c.after) },
  { title: () => t("cf_changes.col_server"), key: "server", width: 160, ellipsis: { tooltip: true } },
]);
const SCROLL_X = 170 + 100 + 200 + 90 + 220 + 220 + 160;
</script>

<template>
  <div data-testid="cf-changes">
    <n-alert type="info" :bordered="false" size="small" style="margin-bottom: 10px">{{ t("cf_changes.hint", { days: keepDays }) }}</n-alert>
    <n-data-table v-if="rows.length || loading" remote :columns="cols" :data="rows" :loading="loading" size="small" :scroll-x="SCROLL_X"
                  :row-key="(c: DnsChange) => c.id" :pagination="pagination" :bordered="false" />
    <n-empty v-else-if="loaded" style="margin: 24px 0"
             :description="search?.trim() ? t('cf_changes.no_match') : t('cf_changes.empty')" />
  </div>
</template>
