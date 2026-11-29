<script setup lang="ts">
/**
 * OpenWrt（使用者 2026-11-29「先做 vyOS, OpenWrt」）。LuCI 的 ubus JSON-RPC 唯讀：防火牆規則與 ipset、埠轉發、
 * DHCP（範圍、固定配置、租約）、ARP。版面跟 VyOS 頁同一套（測試結果用同一個 RouterDiagModal）。
 */
import { computed, h, onMounted, ref, watch } from "vue";
import { fmtDateTime } from "@/utils/datetime";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";
import { trackTask } from "@/composables/useTaskTracker";
import ScopeOverlapWarning from "@/components/ScopeOverlapWarning.vue";
import FocusRowBanner from "@/components/FocusRowBanner.vue";
import RouterDiagModal from "@/components/RouterDiagModal.vue";
import { useFocusRow } from "@/composables/useFocusRow";
import {
  NCard, NDataTable, NSpace, NButton, NTag, NIcon, NTooltip, NAlert, NTabs, NTabPane, NModal, NForm,
  NFormItem, NInput, NInputNumber, NSwitch, NSelect, NCheckbox, NPopconfirm,
  useMessage, type DataTableColumns,
} from "naive-ui";
import { listSubnets } from "@/api/subnets";
import {
  listOpenWrt, createOpenWrt, updateOpenWrt, deleteOpenWrt, testOpenWrt, syncOpenWrt, listOpenWrtRules,
  listOpenWrtIPSets, type OpenWrtRouter, type OpenWrtWrite, type OpenWrtRule, type OpenWrtIPSet,
} from "@/api/openwrt";
import type { RouterDiagnosis } from "@/api/vyos";
import {
  FirewallIcon, PlusIcon, EditIcon, DeleteIcon, RefreshIcon, SyncIcon, TestIcon, SaveIcon, CancelIcon, ListIcon,
  SearchIcon,
} from "@/icons";
import { autoSort } from "@/composables/useTableSort";
import ColumnPicker from "@/components/ColumnPicker.vue";
import { useColumnPrefs } from "@/composables/useColumnPrefs";
import { apiErrMsg } from "@/api/client";

const { t } = useI18n();
const msg = useMessage();
const route = useRoute();

type Tab = "routers" | "rules" | "ipsets";
const qTab = route.query.tab;
const tab = ref<Tab>(qTab === "rules" || qTab === "ipsets" ? qTab : "routers");

const COLS = ["name", "api_url", "enabled", "sync_flags", "version", "last_sync_at", "last_error", "actions"];
const prefs = useColumnPrefs("openwrt", COLS, COLS);
const picker = computed(() => [
  { key: "name", label: t("cols.name") },
  { key: "api_url", label: t("openwrt.api_url") },
  { key: "enabled", label: t("cols.status") },
  { key: "sync_flags", label: t("cols.sync_items") },
  { key: "version", label: t("router_int.version") },
  { key: "last_sync_at", label: t("cols.last_sync") },
  { key: "last_error", label: t("cols.last_error") },
  { key: "actions", label: t("cols.actions") },
]);

const rows = ref<OpenWrtRouter[]>([]);
const loading = ref(false);
const show = ref(false);
const saving = ref(false);
const editing = ref<OpenWrtRouter | null>(null);
const diag = ref<RouterDiagnosis | null>(null);
const diagFor = ref("");
const diagOpen = ref(false);
const testing = ref<string | null>(null);

function blankForm() {
  return {
    name: "", api_url: "", username: "", password: "", enabled: true, verify_tls: false,
    sync_arp: true, sync_dhcp: true, sync_rules: true, sync_nat: true,
    sync_interval_seconds: 300, description: "", scope_subnet_ids: [] as string[],
  };
}
const form = ref(blankForm());

const subnetOptions = ref<{ label: string; value: string }[]>([]);
async function loadSubnetOptions() {
  try {
    const r = await listSubnets({ page: 1, pageSize: 500 });
    subnetOptions.value = r.items.map((s) => ({
      label: s.description ? `${s.cidr} — ${s.description}` : s.cidr, value: s.id }));
  } catch { /* silent */ }
}

async function refresh() {
  loading.value = true;
  try {
    rows.value = (await listOpenWrt()).items;
    if (!viewId.value && rows.value.length) {
      const q = route.query.fw;
      viewId.value = typeof q === "string" && rows.value.some((r) => r.id === q) ? q : rows.value[0].id;
    }
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { loading.value = false; }
}

function openCreate() { editing.value = null; form.value = blankForm(); show.value = true; }
function openEdit(r: OpenWrtRouter) {
  editing.value = r;
  form.value = {
    name: r.name, api_url: r.api_url, username: r.username, password: "", enabled: r.enabled,
    verify_tls: r.verify_tls, sync_arp: r.sync_arp, sync_dhcp: r.sync_dhcp, sync_rules: r.sync_rules,
    sync_nat: r.sync_nat, sync_interval_seconds: r.sync_interval_seconds, description: r.description ?? "",
    scope_subnet_ids: r.scope_subnet_ids ?? [],
  };
  show.value = true;
}

async function submit() {
  const f = form.value;
  if (!editing.value && !f.password) { msg.warning(t("openwrt.password_required")); return; }
  const payload: OpenWrtWrite = {
    name: f.name.trim(), api_url: f.api_url.trim(), username: f.username.trim(), enabled: f.enabled,
    verify_tls: f.verify_tls, sync_arp: f.sync_arp, sync_dhcp: f.sync_dhcp, sync_rules: f.sync_rules,
    sync_nat: f.sync_nat, sync_interval_seconds: f.sync_interval_seconds, description: f.description ?? "",
    scope_subnet_ids: f.scope_subnet_ids,
  };
  if (f.password) payload.password = f.password;
  saving.value = true;
  try {
    if (editing.value) await updateOpenWrt(editing.value.id, payload);
    else await createOpenWrt(payload);
    show.value = false;
    msg.success(t("common.ok"));
    await refresh();
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { saving.value = false; }
}

async function test(r: OpenWrtRouter) {
  testing.value = r.id;
  try { diag.value = await testOpenWrt(r.id); diagFor.value = r.name; diagOpen.value = true; }
  catch (e) { msg.error(apiErrMsg(e), { duration: 10_000, closable: true }); }
  finally { testing.value = null; }
}
async function sync(id: string) {
  try { const r = await syncOpenWrt(id); trackTask(r.task_id, { onDone: () => { void refresh(); void loadList(); } }); }
  catch (e) { msg.error(apiErrMsg(e)); }
}
async function del(id: string) {
  try { await deleteOpenWrt(id); if (viewId.value === id) viewId.value = null; await refresh(); }
  catch (e) { msg.error(apiErrMsg(e)); }
}

function iconAction(icon: any, label: string, onClick: () => void, type?: any, testid?: string, busy = false) {
  return h(NTooltip, null, {
    trigger: () => h(NButton, { size: "small", quaternary: true, type, "aria-label": label, "data-testid": testid,
      loading: busy, disabled: busy, onClick: (e: MouseEvent) => { e.stopPropagation(); onClick(); } },
      { icon: () => h(NIcon, null, () => h(icon)) }),
    default: () => label,
  });
}

const SYNC_TAGS = computed<[keyof OpenWrtRouter, string][]>(() => [
  ["sync_arp", "ARP"], ["sync_dhcp", "DHCP"], ["sync_rules", t("router_int.rules")], ["sync_nat", "NAT"],
]);

const allCols = computed<DataTableColumns<OpenWrtRouter>>(() => autoSort([
  { title: t("common.name"), key: "name", minWidth: 150, ellipsis: { tooltip: true } },
  { title: t("openwrt.api_url"), key: "api_url", minWidth: 200, ellipsis: { tooltip: true } },
  { title: t("common.status"), key: "enabled", width: 100,
    render: (r) => h(NTag, { type: r.enabled ? "success" : "default", size: "small" },
      () => r.enabled ? t("common.enabled") : t("common.disabled")) },
  { title: t("common.sync"), key: "sync_flags", minWidth: 220,
    render: (r) => h(NSpace, { size: 3, wrap: true }, () =>
      SYNC_TAGS.value.filter(([k]) => r[k]).map(([, label]) =>
        h(NTag, { size: "tiny", type: "info", bordered: false }, () => label))) },
  { title: t("router_int.version"), key: "version", minWidth: 170, ellipsis: { tooltip: true },
    render: (r) => r.version ?? "—" },
  { title: t("cols.last_sync"), key: "last_sync_at", width: 170, render: (r) => fmtDateTime(r.last_sync_at) },
  { title: t("cols.last_error"), key: "last_error", minWidth: 160, ellipsis: { tooltip: true },
    render: (r) => r.last_error ?? "—" },
  { title: t("common.actions"), key: "actions", className: "col-actions", width: 176, fixed: "right",
    render: (r) => h(NSpace, { size: 2, wrapItem: false, wrap: false }, () => [
      iconAction(EditIcon, t("common.edit"), () => openEdit(r), "success", "openwrt-edit"),
      iconAction(TestIcon, t("common.test"), () => test(r), undefined, "openwrt-test", testing.value === r.id),
      iconAction(SyncIcon, t("common.pull"), () => sync(r.id), "primary", "openwrt-sync"),
      h(NPopconfirm, { onPositiveClick: () => del(r.id) }, {
        trigger: () => iconAction(DeleteIcon, t("common.delete"), () => {}, "error", "openwrt-delete"),
        default: () => t("common.confirm_delete"),
      }),
    ]) },
]));
const cols = computed<DataTableColumns<OpenWrtRouter>>(() =>
  prefs.orderColumns(allCols.value.filter((c: any) => prefs.visibleKeys.value.includes(c.key))));

// ── 規則／群組頁籤 ──
const viewId = ref<string | null>(null);
const routerOptions = computed(() => rows.value.map((r) => ({ label: r.name, value: r.id })));
const q = ref("");
const listLoading = ref(false);
const ruleRows = ref<OpenWrtRule[]>([]);
const groupRows = ref<OpenWrtIPSet[]>([]);
async function loadList() {
  const id = viewId.value;
  if (!id || tab.value === "routers") return;
  listLoading.value = true;
  try {
    if (tab.value === "rules") ruleRows.value = await listOpenWrtRules(id);
    else groupRows.value = await listOpenWrtIPSets(id);
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { listLoading.value = false; }
}
watch([tab, viewId], () => { q.value = ""; void loadList(); });
const ruleFocus = useFocusRow(ruleRows, (r, key) => r.id === key, "rules");
const groupFocus = useFocusRow(groupRows, (g, key) => g.name === key, "ipsets");
function matches(...vals: (string | null | undefined)[]) {
  const s = q.value.trim().toLowerCase();
  return !s || vals.some((v) => (v ?? "").toLowerCase().includes(s));
}
const ruleView = computed(() => ruleFocus.apply(ruleRows.value.filter((r) =>
  matches(r.name, r.section, r.src_zone, r.dest_zone, r.source, r.destination, r.proto, r.dest_port))));
const groupView = computed(() => groupFocus.apply(groupRows.value.filter((g) =>
  matches(g.name, g.match, ...(g.members ?? [])))));

function actionTag(a: string | null) {
  if (!a) return "—";
  const low = a.toLowerCase();
  const type = low === "accept" ? "success" : (low === "drop" || low === "reject") ? "error" : "default";
  return h(NTag, { size: "small", type, bordered: false }, () => a);
}
const ruleCols = computed<DataTableColumns<OpenWrtRule>>(() => [
  { title: "#", key: "position", width: 60, align: "right" },
  { title: t("cols.name"), key: "name", minWidth: 180, ellipsis: { tooltip: true },
    render: (r) => h("span", { style: r.disabled ? "opacity:.5" : "" }, r.name || r.section) },
  { title: t("openwrt.zones"), key: "zones", minWidth: 150, ellipsis: { tooltip: true },
    render: (r) => `${r.src_zone || "*"} → ${r.dest_zone || "*"}` },
  { title: t("checkpoint.source"), key: "source", minWidth: 160, ellipsis: { tooltip: true },
    render: (r) => r.source || "any" },
  { title: t("checkpoint.destination"), key: "destination", minWidth: 160, ellipsis: { tooltip: true },
    render: (r) => r.destination || "any" },
  { title: t("router_int.protocol"), key: "proto", width: 110, render: (r) => r.proto || "any" },
  { title: t("router_int.dst_port"), key: "dest_port", width: 110, render: (r) => r.dest_port || "—" },
  { title: t("checkpoint.action"), key: "target", width: 100, render: (r) => actionTag(r.target) },
  { title: t("cols.status"), key: "disabled", width: 90,
    render: (r) => h(NTag, { size: "small", type: r.disabled ? "default" : "success", bordered: false },
      () => r.disabled ? t("common.disabled") : t("common.enabled")) },
]);
const groupCols = computed<DataTableColumns<OpenWrtIPSet>>(() => [
  { title: t("cols.name"), key: "name", minWidth: 170, ellipsis: { tooltip: true } },
  { title: t("openwrt.match"), key: "match", width: 150, render: (g) => g.match || "—" },
  { title: t("checkpoint.members"), key: "members", minWidth: 300, ellipsis: { tooltip: true },
    render: (g) => (g.members ?? []).join(", ") || "—" },
]);

onMounted(() => { void refresh(); void loadSubnetOptions(); });
</script>

<template>
  <n-card>
    <template #header>
      <n-space align="center" :wrap-item="false">
        <n-icon :size="22"><FirewallIcon /></n-icon>
        <span>{{ t("openwrt.title") }}</span>
        <n-tag size="small" type="warning" :bordered="false">Beta</n-tag>
      </n-space>
    </template>

    <n-tabs v-model:value="tab" type="line">
      <n-tab-pane name="routers">
        <template #tab>
          <span class="tab-label"><n-icon :size="16"><FirewallIcon /></n-icon>{{ t("router_int.tab_routers") }}</span>
        </template>
        <n-alert type="info" :bordered="false" style="margin-bottom: 12px">{{ t("openwrt.intro") }}</n-alert>
        <n-space style="margin-bottom: 12px">
          <n-button @click="refresh" :loading="loading">
            <template #icon><n-icon><RefreshIcon /></n-icon></template>
            {{ t("common.refresh") }}
          </n-button>
          <n-button type="primary" data-testid="openwrt-create" @click="openCreate">
            <template #icon><n-icon><PlusIcon /></n-icon></template>
            {{ t("common.create") }}
          </n-button>
          <ColumnPicker :all="picker" :visible="prefs.visibleKeys.value" @update:visible="prefs.setVisible"
                        @reset="prefs.reset" :order="prefs.order.value" @update:order="prefs.setOrder" />
        </n-space>
        <n-data-table :columns="cols" :data="rows" :loading="loading" :bordered="false" :scroll-x="1300"
                      data-testid="openwrt-list" />
      </n-tab-pane>

      <n-tab-pane v-for="p in (['rules', 'ipsets'] as const)" :key="p" :name="p">
        <template #tab>
          <span class="tab-label">
            <n-icon :size="16"><ListIcon v-if="p === 'rules'" /><SearchIcon v-else /></n-icon>
            {{ t(p === 'rules' ? 'router_int.tab_rules' : 'openwrt.tab_ipsets') }}
          </span>
        </template>
        <n-space style="margin-bottom: 12px" align="center">
          <n-select v-if="routerOptions.length > 1" v-model:value="viewId" :options="routerOptions" style="width: 240px" />
          <n-input v-model:value="q" clearable :placeholder="t('checkpoint.search')" style="width: 280px"
                   :data-testid="`openwrt-search-${p}`" />
          <n-button @click="loadList" :loading="listLoading" :disabled="!viewId">
            <template #icon><n-icon><RefreshIcon /></n-icon></template>
            {{ t("common.refresh") }}
          </n-button>
        </n-space>
        <div class="form-hint" style="margin-bottom: 8px">{{ t(`openwrt.${p}_hint`) }}</div>
        <template v-if="p === 'rules'">
          <FocusRowBanner :ctl="ruleFocus" :loading="listLoading" />
          <n-data-table :columns="ruleCols" :data="ruleView" :loading="listLoading" :bordered="false"
                        :scroll-x="1300" :pagination="{ pageSize: 100 }" data-testid="openwrt-rules" />
        </template>
        <template v-else>
          <FocusRowBanner :ctl="groupFocus" :loading="listLoading" />
          <n-data-table :columns="groupCols" :data="groupView" :loading="listLoading" :bordered="false"
                        :scroll-x="900" :pagination="{ pageSize: 100 }" data-testid="openwrt-ipsets" />
        </template>
      </n-tab-pane>
    </n-tabs>

    <n-modal v-model:show="show" preset="card"
             :title="editing ? t('common.edit') : `${t('common.create')} — ${t('openwrt.title')}`"
             style="width: min(620px, 100%)">
      <n-alert type="default" :bordered="false" :show-icon="true" style="margin-bottom: 12px">
        {{ t("openwrt.setup_hint") }}
      </n-alert>
      <n-form>
        <n-form-item :label="t('common.name')"><n-input v-model:value="form.name" data-testid="openwrt-name" /></n-form-item>
        <n-form-item :label="t('openwrt.api_url')">
          <div style="width: 100%">
            <n-input v-model:value="form.api_url" placeholder="https://192.0.2.1" data-testid="openwrt-url" />
            <div class="form-hint">{{ t("openwrt.api_url_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="t('openwrt.username')">
          <div style="width: 100%">
            <n-input v-model:value="form.username" autocomplete="off" data-testid="openwrt-username" />
            <div class="form-hint">{{ t("openwrt.username_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="editing ? t('openwrt.password_keep') : t('openwrt.password')">
          <n-input v-model:value="form.password" type="password" show-password-on="click" autocomplete="new-password"
                   data-testid="openwrt-password" />
        </n-form-item>
        <n-form-item :label="t('firewall_admin.verify_tls')">
          <div style="width: 100%">
            <n-switch v-model:value="form.verify_tls" />
            <div class="form-hint">{{ t("router_int.verify_tls_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="t('router_int.pull_what')">
          <n-space :size="16" :wrap="true">
            <n-checkbox v-model:checked="form.sync_arp">ARP</n-checkbox>
            <n-checkbox v-model:checked="form.sync_dhcp">DHCP</n-checkbox>
            <n-checkbox v-model:checked="form.sync_rules">{{ t("router_int.rules") }}</n-checkbox>
            <n-checkbox v-model:checked="form.sync_nat">NAT</n-checkbox>
          </n-space>
        </n-form-item>
        <n-form-item :label="t('adguard_admin.sync_interval')">
          <n-input-number v-model:value="form.sync_interval_seconds" :min="30" :max="86400" />
        </n-form-item>
        <n-form-item :label="t('common.enable')"><n-switch v-model:value="form.enabled" /></n-form-item>
        <n-form-item :label="t('adguard_admin.scope_subnets')">
          <div style="width: 100%">
            <n-select v-model:value="form.scope_subnet_ids" :options="subnetOptions"
                      multiple filterable clearable :placeholder="t('adguard_admin.scope_all')" />
            <ScopeOverlapWarning :scope-empty="!form.scope_subnet_ids?.length" />
          </div>
        </n-form-item>
        <n-form-item :label="t('common.description')">
          <n-input v-model:value="form.description" type="textarea" :rows="2" />
        </n-form-item>
      </n-form>
      <n-space justify="end">
        <n-button @click="show = false">
          <template #icon><n-icon><CancelIcon /></n-icon></template>
          {{ t("common.cancel") }}
        </n-button>
        <n-button type="primary" :loading="saving" :disabled="saving" data-testid="openwrt-save" @click="submit">
          <template #icon><n-icon><SaveIcon /></n-icon></template>
          {{ t("common.save") }}
        </n-button>
      </n-space>
    </n-modal>

    <RouterDiagModal v-model:show="diagOpen" :diag="diag" :name="diagFor" testid="openwrt-diag" />
  </n-card>
</template>

<style scoped>
.form-hint { font-size: 11.5px; opacity: .7; margin-top: 4px; line-height: 1.5; }
.tab-label { display: inline-flex; align-items: center; gap: 6px; }
</style>
