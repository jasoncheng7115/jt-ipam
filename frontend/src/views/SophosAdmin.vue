<script setup lang="ts">
/**
 * Sophos Firewall（使用者 2026-11-28：「fw 支援請規劃加入 sophos」→「請安排開始」）。
 * 第一階段：透過 SFOS 的 XML API 唯讀拉防火牆規則、主機物件、NAT、動態 ARP、IPsec 連線。
 * 版面照 Wazuh／Check Point 頁：頁籤＋操作欄編輯／測試／立即同步／刪除。
 * 「測試」回逐實體診斷（登入、各實體讀不讀得到與筆數），跟 Palo Alto 一樣用視窗列出來。
 */
import { computed, h, onMounted, ref, watch } from "vue";
import { fmtDateTime } from "@/utils/datetime";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";
import { trackTask } from "@/composables/useTaskTracker";
import ScopeOverlapWarning from "@/components/ScopeOverlapWarning.vue";
import FocusRowBanner from "@/components/FocusRowBanner.vue";
import { useFocusRow } from "@/composables/useFocusRow";
import {
  NCard, NDataTable, NSpace, NButton, NTag, NIcon, NTooltip, NAlert, NTabs, NTabPane, NModal, NForm,
  NFormItem, NInput, NInputNumber, NSwitch, NSelect, NCheckbox, NPopconfirm,
  useMessage, type DataTableColumns,
} from "naive-ui";
import { listSubnets } from "@/api/subnets";
import {
  listSophos, createSophos, updateSophos, deleteSophos, testSophos, syncSophos, listSophosRules, listSophosHosts,
  type SophosFirewall, type SophosWrite, type SophosDiagnosis, type SophosRule, type SophosHostObject,
} from "@/api/sophos";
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

type Tab = "firewalls" | "rules" | "hosts";
// IP 詳細資料點規則／主機物件進來：?tab=rules|hosts&fw=<防火牆>&focus=<規則 id｜物件名稱>
const qTab = route.query.tab;
const tab = ref<Tab>(qTab === "rules" || qTab === "hosts" ? qTab : "firewalls");

const COLS = ["name", "api_url", "enabled", "sync_flags", "api_version", "last_sync_at", "last_error", "actions"];
const prefs = useColumnPrefs("sophos", COLS, COLS);
const picker = computed(() => [
  { key: "name", label: t("cols.name") },
  { key: "api_url", label: t("sophos.api_url") },
  { key: "enabled", label: t("cols.status") },
  { key: "sync_flags", label: t("cols.sync_items") },
  { key: "api_version", label: t("sophos.api_version") },
  { key: "last_sync_at", label: t("cols.last_sync") },
  { key: "last_error", label: t("cols.last_error") },
  { key: "actions", label: t("cols.actions") },
]);

const rows = ref<SophosFirewall[]>([]);
const loading = ref(false);
const show = ref(false);
const saving = ref(false);
const editing = ref<SophosFirewall | null>(null);

const diag = ref<SophosDiagnosis | null>(null);
const diagFor = ref("");
const diagOpen = ref(false);
const testing = ref<string | null>(null);

function blankForm() {
  return {
    name: "", api_url: "", username: "", password: "", enabled: true, verify_tls: true,
    sync_arp: true, sync_rules: true, sync_nat: true, sync_hosts: true, sync_vpn: true,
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
    rows.value = (await listSophos()).items;
    if (!viewFw.value && rows.value.length) {
      const fw = route.query.fw;
      viewFw.value = typeof fw === "string" && rows.value.some((r) => r.id === fw) ? fw : rows.value[0].id;
    }
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { loading.value = false; }
}

function openCreate() {
  editing.value = null;
  form.value = blankForm();
  show.value = true;
}

function openEdit(r: SophosFirewall) {
  editing.value = r;
  form.value = {
    name: r.name, api_url: r.api_url, username: r.username, password: "", enabled: r.enabled,
    verify_tls: r.verify_tls, sync_arp: r.sync_arp, sync_rules: r.sync_rules, sync_nat: r.sync_nat,
    sync_hosts: r.sync_hosts, sync_vpn: r.sync_vpn, sync_interval_seconds: r.sync_interval_seconds,
    description: r.description ?? "", scope_subnet_ids: r.scope_subnet_ids ?? [],
  };
  show.value = true;
}

async function submit() {
  const f = form.value;
  if (!editing.value && !f.password) { msg.warning(t("sophos.password_required")); return; }
  const payload: SophosWrite = {
    name: f.name.trim(), api_url: f.api_url.trim(), username: f.username.trim(), enabled: f.enabled,
    verify_tls: f.verify_tls, sync_arp: f.sync_arp, sync_rules: f.sync_rules, sync_nat: f.sync_nat,
    sync_hosts: f.sync_hosts, sync_vpn: f.sync_vpn, sync_interval_seconds: f.sync_interval_seconds,
    description: f.description ?? "", scope_subnet_ids: f.scope_subnet_ids,
  };
  if (f.password) payload.password = f.password;
  saving.value = true;
  try {
    if (editing.value) await updateSophos(editing.value.id, payload);
    else await createSophos(payload);
    show.value = false;
    msg.success(t("common.ok"));
    await refresh();
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { saving.value = false; }
}

async function test(r: SophosFirewall) {
  testing.value = r.id;
  try {
    diag.value = await testSophos(r.id);
    diagFor.value = r.name;
    diagOpen.value = true;
  } catch (e) {
    msg.error(apiErrMsg(e), { duration: 10_000, closable: true });
  } finally { testing.value = null; }
}

async function sync(id: string) {
  try {
    const r = await syncSophos(id);
    trackTask(r.task_id, { onDone: () => { void refresh(); void loadList(); } });
  } catch (e) { msg.error(apiErrMsg(e)); }
}

async function del(id: string) {
  try { await deleteSophos(id); if (viewFw.value === id) viewFw.value = null; await refresh(); }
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

const SYNC_TAGS = computed<[keyof SophosFirewall, string][]>(() => [
  ["sync_arp", "ARP"], ["sync_rules", t("sophos.rules")], ["sync_hosts", t("sophos.hosts")],
  ["sync_nat", "NAT"], ["sync_vpn", "VPN"],
]);

const allCols = computed<DataTableColumns<SophosFirewall>>(() => autoSort([
  { title: t("common.name"), key: "name", minWidth: 150, ellipsis: { tooltip: true } },
  { title: t("sophos.api_url"), key: "api_url", minWidth: 220, ellipsis: { tooltip: true } },
  {
    title: t("common.status"), key: "enabled", width: 100,
    render: (r) => h(NTag, { type: r.enabled ? "success" : "default", size: "small" },
      () => r.enabled ? t("common.enabled") : t("common.disabled")),
  },
  {
    title: t("common.sync"), key: "sync_flags", minWidth: 220,
    render: (r) => h(NSpace, { size: 3, wrap: true }, () =>
      SYNC_TAGS.value.filter(([k]) => r[k]).map(([, label]) =>
        h(NTag, { size: "tiny", type: "info", bordered: false }, () => label))),
  },
  { title: t("sophos.api_version"), key: "api_version", width: 110, render: (r) => r.api_version ?? "—" },
  { title: t("cols.last_sync"), key: "last_sync_at", width: 170, render: (r) => fmtDateTime(r.last_sync_at) },
  {
    title: t("cols.last_error"), key: "last_error", minWidth: 160,
    ellipsis: { tooltip: true }, render: (r) => r.last_error ?? "—",
  },
  {
    title: t("common.actions"), key: "actions", className: "col-actions", width: 176, fixed: "right",
    render: (r) => h(NSpace, { size: 2, wrapItem: false, wrap: false }, () => [
      iconAction(EditIcon, t("common.edit"), () => openEdit(r), "success", "sophos-edit"),
      iconAction(TestIcon, t("common.test"), () => test(r), undefined, "sophos-test", testing.value === r.id),
      iconAction(SyncIcon, t("common.pull"), () => sync(r.id), "primary", "sophos-sync"),
      h(NPopconfirm, { onPositiveClick: () => del(r.id) }, {
        trigger: () => iconAction(DeleteIcon, t("common.delete"), () => {}, "error", "sophos-delete"),
        default: () => t("common.confirm_delete"),
      }),
    ]),
  },
]));
const cols = computed<DataTableColumns<SophosFirewall>>(() =>
  prefs.orderColumns(allCols.value.filter((c: any) => prefs.visibleKeys.value.includes(c.key))),
);

// ── 規則／主機物件頁籤：上一次同步存下來的鏡像（筆數不大，整批載入、前端搜尋）──
const viewFw = ref<string | null>(null);
const fwOptions = computed(() => rows.value.map((r) => ({ label: r.name, value: r.id })));
const q = ref("");
const listLoading = ref(false);
const ruleRows = ref<SophosRule[]>([]);
const hostRows = ref<SophosHostObject[]>([]);

async function loadList() {
  const id = viewFw.value;
  if (!id || tab.value === "firewalls") return;
  listLoading.value = true;
  try {
    if (tab.value === "rules") ruleRows.value = await listSophosRules(id);
    else hostRows.value = await listSophosHosts(id);
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { listLoading.value = false; }
}
watch([tab, viewFw], () => { q.value = ""; void loadList(); });

const ruleFocus = useFocusRow(ruleRows, (r, key) => r.id === key, "rules");
const hostFocus = useFocusRow(hostRows, (o, key) => o.name === key, "hosts");
function matches(...vals: (string | null | undefined)[]) {
  const s = q.value.trim().toLowerCase();
  return !s || vals.some((v) => (v ?? "").toLowerCase().includes(s));
}
const ruleView = computed(() => ruleFocus.apply(ruleRows.value.filter((r) =>
  matches(r.name, r.source, r.destination, r.service, r.source_zones, r.dest_zones, r.description))));
const hostView = computed(() => hostFocus.apply(hostRows.value.filter((o) =>
  matches(o.name, o.value, o.description, ...(o.members ?? [])))));

function actionTag(a: string | null) {
  if (!a) return "—";
  const low = a.toLowerCase();
  const type = low === "accept" ? "success" : (low === "drop" || low === "reject") ? "error" : "default";
  return h(NTag, { size: "small", type, bordered: false }, () => a);
}
const ruleCols = computed<DataTableColumns<SophosRule>>(() => [
  { title: "#", key: "position", width: 60, align: "right" },
  { title: t("cols.name"), key: "name", minWidth: 180, ellipsis: { tooltip: true },
    render: (r) => h("span", { style: r.disabled ? "opacity:.5" : "" }, r.name) },
  { title: t("sophos.policy_type"), key: "policy_type", width: 100, render: (r) => r.policy_type || "—" },
  { title: t("sophos.zones"), key: "zones", minWidth: 160, ellipsis: { tooltip: true },
    render: (r) => `${r.source_zones || "Any"} → ${r.dest_zones || "Any"}` },
  { title: t("checkpoint.source"), key: "source", minWidth: 170, ellipsis: { tooltip: true },
    render: (r) => r.source || "Any" },
  { title: t("checkpoint.destination"), key: "destination", minWidth: 170, ellipsis: { tooltip: true },
    render: (r) => r.destination || "Any" },
  { title: t("checkpoint.service"), key: "service", minWidth: 130, ellipsis: { tooltip: true },
    render: (r) => r.service || "Any" },
  { title: t("checkpoint.action"), key: "action", width: 100, render: (r) => actionTag(r.action) },
  {
    title: t("cols.status"), key: "disabled", width: 90,
    render: (r) => h(NTag, { size: "small", type: r.disabled ? "default" : "success", bordered: false },
      () => r.disabled ? t("common.disabled") : t("common.enabled")),
  },
  { title: t("common.description"), key: "description", minWidth: 160, ellipsis: { tooltip: true },
    render: (r) => r.description || "—" },
]);
const hostCols = computed<DataTableColumns<SophosHostObject>>(() => [
  { title: t("cols.name"), key: "name", minWidth: 180, ellipsis: { tooltip: true } },
  { title: t("cols.type"), key: "kind", width: 150,
    render: (r) => h(NTag, { size: "small", bordered: false }, () => t(`sophos.kind_${r.kind}`)) },
  { title: t("checkpoint.value"), key: "value", minWidth: 220, ellipsis: { tooltip: true },
    render: (r) => r.value || "—" },
  { title: t("common.description"), key: "description", minWidth: 160, ellipsis: { tooltip: true },
    render: (r) => r.description || "—" },
]);

onMounted(() => { void refresh(); void loadSubnetOptions(); });
</script>

<template>
  <n-card>
    <template #header>
      <n-space align="center" :wrap-item="false">
        <n-icon :size="22"><FirewallIcon /></n-icon>
        <span>{{ t("sophos.title") }}</span>
        <n-tag size="small" type="warning" :bordered="false">Beta</n-tag>
      </n-space>
    </template>

    <n-tabs v-model:value="tab" type="line">
      <n-tab-pane name="firewalls">
        <template #tab>
          <span class="tab-label"><n-icon :size="16"><FirewallIcon /></n-icon>{{ t("sophos.tab_firewalls") }}</span>
        </template>
        <n-alert type="info" :bordered="false" style="margin-bottom: 12px">{{ t("sophos.intro") }}</n-alert>
        <n-space style="margin-bottom: 12px">
          <n-button @click="refresh" :loading="loading">
            <template #icon><n-icon><RefreshIcon /></n-icon></template>
            {{ t("common.refresh") }}
          </n-button>
          <n-button type="primary" data-testid="sophos-create" @click="openCreate">
            <template #icon><n-icon><PlusIcon /></n-icon></template>
            {{ t("common.create") }}
          </n-button>
          <ColumnPicker :all="picker" :visible="prefs.visibleKeys.value" @update:visible="prefs.setVisible"
                        @reset="prefs.reset" :order="prefs.order.value" @update:order="prefs.setOrder" />
        </n-space>
        <n-data-table :columns="cols" :data="rows" :loading="loading" :bordered="false" :scroll-x="1260"
                      data-testid="sophos-list" />
      </n-tab-pane>

      <n-tab-pane v-for="p in (['rules', 'hosts'] as const)" :key="p" :name="p">
        <template #tab>
          <span class="tab-label">
            <n-icon :size="16"><ListIcon v-if="p === 'rules'" /><SearchIcon v-else /></n-icon>
            {{ t(`sophos.tab_${p}`) }}
          </span>
        </template>
        <n-space style="margin-bottom: 12px" align="center">
          <n-select v-if="fwOptions.length > 1" v-model:value="viewFw" :options="fwOptions" style="width: 240px" />
          <n-input v-model:value="q" clearable :placeholder="t('checkpoint.search')" style="width: 280px"
                   :data-testid="`sophos-search-${p}`" />
          <n-button @click="loadList" :loading="listLoading" :disabled="!viewFw">
            <template #icon><n-icon><RefreshIcon /></n-icon></template>
            {{ t("common.refresh") }}
          </n-button>
        </n-space>
        <div class="form-hint" style="margin-bottom: 8px">{{ t(`sophos.${p}_hint`) }}</div>
        <template v-if="p === 'rules'">
          <FocusRowBanner :ctl="ruleFocus" :loading="listLoading" />
          <n-data-table :columns="ruleCols" :data="ruleView" :loading="listLoading" :bordered="false"
                        :scroll-x="1500" :pagination="{ pageSize: 100 }" data-testid="sophos-rules" />
        </template>
        <template v-else>
          <FocusRowBanner :ctl="hostFocus" :loading="listLoading" />
          <n-data-table :columns="hostCols" :data="hostView" :loading="listLoading" :bordered="false"
                        :scroll-x="900" :pagination="{ pageSize: 100 }" data-testid="sophos-hosts" />
        </template>
      </n-tab-pane>
    </n-tabs>

    <!-- 新增 / 編輯 -->
    <n-modal v-model:show="show" preset="card"
             :title="editing ? t('common.edit') : `${t('common.create')} — ${t('sophos.title')}`"
             style="width: min(620px, 100%)">
      <n-alert type="default" :bordered="false" :show-icon="true" style="margin-bottom: 12px">
        {{ t("sophos.setup_hint") }}
      </n-alert>
      <n-form>
        <n-form-item :label="t('common.name')">
          <n-input v-model:value="form.name" data-testid="sophos-name" />
        </n-form-item>
        <n-form-item :label="t('sophos.api_url')">
          <div style="width: 100%">
            <n-input v-model:value="form.api_url" placeholder="https://192.0.2.1:4444" data-testid="sophos-url" />
            <div class="form-hint">{{ t("sophos.api_url_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="t('sophos.username')">
          <n-input v-model:value="form.username" autocomplete="off" data-testid="sophos-username" />
        </n-form-item>
        <n-form-item :label="editing ? t('sophos.password_keep') : t('sophos.password')">
          <n-input v-model:value="form.password" type="password" show-password-on="click"
                   autocomplete="new-password" data-testid="sophos-password" />
        </n-form-item>
        <n-form-item :label="t('firewall_admin.verify_tls')">
          <n-switch v-model:value="form.verify_tls" />
        </n-form-item>
        <n-form-item :label="t('sophos.pull_what')">
          <n-space :size="16" :wrap="true">
            <n-checkbox v-model:checked="form.sync_arp">ARP</n-checkbox>
            <n-checkbox v-model:checked="form.sync_rules">{{ t("sophos.rules") }}</n-checkbox>
            <n-checkbox v-model:checked="form.sync_hosts">{{ t("sophos.hosts") }}</n-checkbox>
            <n-checkbox v-model:checked="form.sync_nat">NAT</n-checkbox>
            <n-checkbox v-model:checked="form.sync_vpn">{{ t("sophos.vpn_s2s") }}</n-checkbox>
          </n-space>
        </n-form-item>
        <n-form-item :label="t('adguard_admin.sync_interval')">
          <n-input-number v-model:value="form.sync_interval_seconds" :min="30" :max="86400" />
        </n-form-item>
        <n-form-item :label="t('common.enable')">
          <n-switch v-model:value="form.enabled" />
        </n-form-item>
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
        <n-button type="primary" :loading="saving" :disabled="saving" data-testid="sophos-save" @click="submit">
          <template #icon><n-icon><SaveIcon /></n-icon></template>
          {{ t("common.save") }}
        </n-button>
      </n-space>
    </n-modal>

    <!-- 連線診斷 -->
    <n-modal v-model:show="diagOpen" preset="card" :title="`${t('common.test')} — ${diagFor}`"
             style="width: min(560px, 100%)">
      <template v-if="diag">
        <n-space vertical :size="10" data-testid="sophos-diag">
          <div><strong>{{ t("sophos.api_version") }}：</strong>{{ diag.api_version || "—" }}</div>
          <n-alert :type="diag.ok_count === diag.checks.length ? 'success' : 'warning'" :bordered="false">
            {{ t("sophos.diag_summary", { ok: diag.ok_count, total: diag.checks.length }) }}
          </n-alert>
          <div v-for="c in diag.checks" :key="c.endpoint" class="diag-row">
            <n-tag :type="c.ok ? 'success' : 'error'" size="small" :bordered="false">{{ c.ok ? "OK" : "ERR" }}</n-tag>
            <span>{{ t(`sophos.ep_${c.endpoint}`) }}</span>
            <span v-if="c.ok" class="diag-note">{{ t("sophos.diag_rows", { n: c.rows ?? 0 }) }}</span>
            <span v-else class="diag-note">{{ c.error }}</span>
          </div>
        </n-space>
      </template>
    </n-modal>
  </n-card>
</template>

<style scoped>
.form-hint { font-size: 11.5px; opacity: .7; margin-top: 4px; line-height: 1.5; }
.tab-label { display: inline-flex; align-items: center; gap: 6px; }
.diag-row { display: flex; align-items: center; gap: 8px; font-size: 13px; flex-wrap: wrap; }
.diag-note { opacity: .7; }
</style>
