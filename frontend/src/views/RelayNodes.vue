<script setup lang="ts">
/**
 * 轉送節點（使用者 2026-12-25）：RDP、VNC、Sunshine 的連線改由別台主機處理，減輕 jt-ipam 主機的負擔。
 * 預設沒有節點，全部由 jt-ipam 自己處理；節點要在另一台主機裝好、檢查清單全部通過才能啟用。
 */
import { computed, h, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import {
  NAlert, NButton, NCard, NCheckbox, NCheckboxGroup, NDataTable, NForm, NFormItem, NIcon, NInput, NInputNumber, NModal,
  NPopconfirm, NRadio, NRadioButton, NRadioGroup, NSelect, NSpace, NTabPane, NTabs, NTag, useMessage,
  type DataTableColumns, type SelectOption,
} from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { listCertificates } from "@/api/certificates";
import { Relay, type RelayCheck, type RelayFallback, type RelayKind, type RelayNode, type RelayNodeInput, type RelaySession } from "@/api/relayNodes";
import { fetchAllSections } from "@/api/sections";
import { listSubnets } from "@/api/subnets";
import AgentTrustPicker from "@/components/AgentTrustPicker.vue";
import { renderTlsState, useAgentTrust } from "@/composables/useAgentTrust";
import { RelayTestError, testRelayNode } from "@/composables/useRelayTest";
import { autoSort } from "@/composables/useTableSort";
import {
  CancelIcon, CloneIcon, DeleteIcon, DownloadIcon, EditIcon, EndAppIcon, OkIcon, PlusIcon, PowerIcon, RefreshIcon,
  RelayNodesIcon, SaveIcon, TestIcon, WarnIcon,
} from "@/icons";
import { fmtDateTime } from "@/utils/datetime";
import { fmtBytes } from "@/utils/bytes";
import { SUDO } from "@/utils/sudo";
import { lastOnly } from "@/utils/lastOnly";

const { t, te } = useI18n();
const msg = useMessage();
const KINDS: RelayKind[] = ["rdp", "vnc", "sunshine"];
const kindName = (k: string) => (k === "sunshine" ? "Sunshine" : k.toUpperCase());

const rows = ref<RelayNode[]>([]);
const fallback = ref<RelayFallback>("main");
const loading = ref(false);
const loaded = ref(false);
const busy = ref("");                       // 正在做的動作（節點 id＋動作），按鈕據此反灰與轉圈
const tab = ref("nodes");

async function load(quiet = false) {
  if (!quiet) loading.value = true;
  try {
    const r = await Relay.list();
    rows.value = r.items;
    if (busy.value !== "fallback") fallback.value = r.settings.fallback;
    loaded.value = true;
    if (tab.value === "sessions") await loadSessions();
  } catch (e) { if (!quiet) msg.error(apiErrMsg(e)); } finally { loading.value = false; }
}
async function act(key: string, fn: () => Promise<unknown>, done = "") {
  busy.value = key;
  try { await fn(); if (done) msg.success(done); await load(true); return true; }
  catch (e) { msg.error(apiErrMsg(e)); return false; } finally { busy.value = ""; }
}
let timer: ReturnType<typeof setInterval> | undefined;
onMounted(() => {
  void load();
  void trust.load();
  timer = setInterval(() => { if (!document.hidden) void load(true); }, 5_000);
});
onBeforeUnmount(() => clearInterval(timer));

// ── 檢查清單與測試 ──
const checkId = ref<string | null>(null);
const checking = computed(() => rows.value.find((r) => r.id === checkId.value) ?? null);
const testProblem = ref("");
const failed = (r: RelayNode) => r.checks.filter((c) => !c.ok);
function checkTitle(c: RelayCheck) {
  return c.key.startsWith("component_") ? t("relayNodes.check_component", { kind: kindName(c.params.kind ?? "") })
    : t(`relayNodes.check_${c.key}`);
}
function checkText(c: RelayCheck) {
  const p: Record<string, string> = { ...c.params };
  for (const k of ["not_after", "at"]) if (p[k]) p[k] = fmtDateTime(p[k]);
  const key = `relayNodes.why_${c.code}`;
  return te(key) ? t(key, p) : "";
}
async function runTest(r: RelayNode) {
  busy.value = `${r.id}:test`;
  testProblem.value = "";
  try {
    await testRelayNode(r.id);
    msg.success(t("relayNodes.test_ok"));
  } catch (e) {
    testProblem.value = e instanceof RelayTestError
      ? t(`relayNodes.test_${e.problem}`, { url: r.public_url, reason: e.detail }) : apiErrMsg(e);
  } finally { busy.value = ""; }
  await load(true);
}
function openCheck(r: RelayNode) { testProblem.value = ""; checkId.value = r.id; }
const setEnabled = (r: RelayNode, enabled: boolean) =>
  act(`${r.id}:enable`, () => Relay.update(r.id, { enabled }), t(enabled ? "relayNodes.enabled_done" : "relayNodes.disabled_done"));

// ── 新增與編輯 ──
const blank = (): RelayNodeInput => ({ name: "", description: "", public_url: "https://", kinds: [...KINDS], max_sessions: 20,
  priority: 100, all_subnets: true, scopes: [], tls_source: "managed", certificate_id: null });
const editing = ref<RelayNode | null>(null);
const showEdit = ref(false);
const form = reactive<RelayNodeInput>(blank());
const sectionIds = ref<string[]>([]);
const subnetIds = ref<string[]>([]);
const certs = ref<SelectOption[]>([]);
const sections = ref<SelectOption[]>([]);
const subnets = ref<SelectOption[]>([]);
const subnetsLoading = ref(false);
let known: SelectOption[] = [];             // 已選的子網路要一直有名字，不管目前搜尋到什麼

const subnetTurn = lastOnly();
async function searchSubnets(q: string) {
  const mine = subnetTurn();
  subnetsLoading.value = true;
  try {
    const found = (await listSubnets({ q: q.trim() || undefined, pageSize: 100 })).items
      .map((s) => ({ value: s.id, label: s.description ? `${s.cidr}  ${s.description}` : s.cidr }));
    if (!mine()) return;
    known = [...known.filter((k) => subnetIds.value.includes(String(k.value))), ...found]
      .filter((o, i, a) => a.findIndex((x) => x.value === o.value) === i);
    subnets.value = known;
  } catch (e) { if (mine()) msg.error(apiErrMsg(e)); } finally { if (mine()) subnetsLoading.value = false; }
}
async function openEdit(r: RelayNode | null) {
  editing.value = r;
  Object.assign(form, blank(), r ? Object.fromEntries(Object.keys(blank()).map((k) => [k, (r as unknown as Record<string, unknown>)[k]])) : {});
  form.kinds = [...form.kinds];
  sectionIds.value = form.scopes.filter((s) => s.object_type === "section").map((s) => s.object_id);
  const picked = form.scopes.filter((s) => s.object_type === "subnet");
  subnetIds.value = picked.map((s) => s.object_id);
  known = picked.map((s) => ({ value: s.object_id, label: s.label ?? s.object_id }));
  subnets.value = known;
  showEdit.value = true;
  void searchSubnets("");          // 先送：等憑證與區段時使用者已經在搜尋的話，不會被這一次蓋掉
  try {
    const [c, s] = await Promise.all([listCertificates(), fetchAllSections()]);
    certs.value = c.items.map((x) => ({ value: x.id, label: x.name }));
    sections.value = s.map((x) => ({ value: x.id, label: x.name }));
  } catch (e) { msg.error(apiErrMsg(e)); }
}
const formProblem = computed(() => {
  if (!form.name.trim()) return t("common.name_required");
  if (!/^https:\/\/[^\s/]+$/.test(form.public_url.trim().replace(/\/$/, ""))) return t("relayNodes.url_bad");
  if (!form.kinds.length) return t("relayNodes.kinds_required");
  if (!form.all_subnets && !sectionIds.value.length && !subnetIds.value.length) return t("relayNodes.scope_required");
  if (form.tls_source === "managed" && !form.certificate_id) return t("relayNodes.cert_required");
  return "";
});
async function save() {
  const body: RelayNodeInput = {
    ...form, name: form.name.trim(), description: form.description?.trim() || null, public_url: form.public_url.trim(),
    certificate_id: form.tls_source === "managed" ? form.certificate_id : null,
    scopes: form.all_subnets ? [] : [
      ...sectionIds.value.map((id) => ({ object_type: "section" as const, object_id: id })),
      ...subnetIds.value.map((id) => ({ object_type: "subnet" as const, object_id: id }))],
  };
  const was = editing.value;
  await act("save", async () => {
    if (was) await Relay.update(was.id, body);
    else {
      const made = await Relay.create(body);
      reveal(made);
    }
    showEdit.value = false;
  }, t("common.saved"));
}
async function remove(r: RelayNode) {
  if (await act(`${r.id}:delete`, () => Relay.remove(r.id), t("common.deleted"))) showEdit.value = false;
}

// ── 安裝指令 ──
const trust = useAgentTrust({ explicitCa: false, noInsecure: true });
const showInstall = ref(false);
const install = reactive({ name: "", code: "", expires: "" });
const origin = window.location.origin;
function reveal(r: RelayNode & { enroll_code: string }) {
  Object.assign(install, { name: r.name, code: r.enroll_code, expires: r.enroll_expires_at ?? "" });
  showInstall.value = true;
}
const command = computed(() => `curl ${trust.linux.value[0]} ${origin}/api/v1/relay-node/installer.sh | ${SUDO} env `
  + `JT_IPAM_URL=${origin}${trust.linux.value[1] || " JT_IPAM_PIN="} JT_IPAM_RELAY_CODE=${install.code} bash`);
const newCode = (r: RelayNode) => act(`${r.id}:code`, async () => reveal(await Relay.code(r.id)));
async function copy(text: string) {
  try { await navigator.clipboard.writeText(text); msg.success(t("common.copied_clipboard")); }
  catch { msg.error(t("common.fail")); }
}

// ── 設定 ──
const saveFallback = (v: RelayFallback) => { fallback.value = v; void act("fallback", () => Relay.setFallback(v), t("common.saved")); };

// ── 連線 ──
const live = ref(true);
const sessions = ref<RelaySession[]>([]);
async function loadSessions() {
  try { sessions.value = await Relay.sessions(live.value); } catch (e) { msg.error(apiErrMsg(e)); }
}
const open = (s: RelaySession) => s.status === "connecting" || s.status === "active";
function endReason(s: RelaySession) {
  if (!s.reason) return "";
  for (const k of [`relayNodes.end_${s.reason}`, `errors.${s.reason}`]) if (te(k)) return t(k, { reason: "", name: s.node_name, host: s.address }).replace(/[：:]\s*$/, "");
  return s.reason;
}

const icon = (i: unknown) => () => h(NIcon, null, () => h(i as never));
const muted = { style: "font-size:12px;opacity:.7" };
const columns = computed<DataTableColumns<RelayNode>>(() => autoSort([
  { title: t("common.name"), key: "name", minWidth: 220, render: (r) => h("div", null, [
    h("div", { style: "font-weight:600" }, r.name),
    h("div", { style: "font-size:12px;opacity:.7;overflow-wrap:anywhere" }, r.public_url)]) },
  { title: t("common.status"), key: "enabled", width: 130, render: (r) => {
    const n = failed(r).length;
    const [type, text] = r.enabled
      ? (n ? ["error", t("relayNodes.st_problem", { n })] : ["success", t("relayNodes.st_on")])
      : !r.registered ? ["default", t("relayNodes.st_new")]
        : n ? ["warning", t("relayNodes.st_checks", { n })] : ["info", t("relayNodes.st_ready")];
    return h(NTag, { size: "small", type: type as never, bordered: false, style: "cursor:pointer", "data-testid": "relay-state",
                     onClick: () => openCheck(r) }, () => text);
  } },
  { title: t("relayNodes.col_kinds"), key: "kinds", minWidth: 100, sorter: false, render: (r) => r.kinds.map(kindName).join(", ") },
  { title: t("relayNodes.col_scope"), key: "scope", minWidth: 130, sorter: false, render: (r) => r.all_subnets ? t("relayNodes.scope_all")
    : h("div", { style: "overflow-wrap:anywhere" }, r.scopes.slice(0, 3).map((s) => s.label ?? "?").join(", ")
        + (r.scopes.length > 3 ? ` +${r.scopes.length - 3}` : "")) },
  { title: t("relayNodes.col_sessions"), key: "active_sessions", width: 100, render: (r) => `${r.active_sessions} / ${r.max_sessions}` },
  { title: t("relayNodes.col_load"), key: "load", minWidth: 110, sorter: false, render: (r) => {
    const s = r.status?.system;
    if (!r.online || !s) return "—";
    return h("div", null, [s.cpu_percent == null ? "" : h("div", null, t("relayNodes.load_cpu", { n: Math.round(s.cpu_percent) })),
                           s.memory_percent == null ? "" : h("div", muted, t("relayNodes.load_mem", { n: Math.round(s.memory_percent) }))]);
  } },
  { title: t("relayNodes.col_priority"), key: "priority", width: 100 },
  { title: t("certTrust.col"), key: "tls_mode", width: 120, sorter: false,
    render: (r) => renderTlsState(!!r.last_seen_at, r.tls_mode, "relay-tls", (s) => t(`certTrust.hint_${s}`), t) },
  { title: t("common.actions"), key: "actions", width: 290, render: (r) => h(NSpace, { size: 6, wrap: true }, () => [
    h(NButton, { size: "tiny", onClick: () => openCheck(r), "data-testid": "relay-check" },
      { icon: icon(TestIcon), default: () => t("relayNodes.check") }),
    r.enabled
      ? h(NPopconfirm, { onPositiveClick: () => setEnabled(r, false) }, {
        trigger: () => h(NButton, { size: "tiny", type: "warning", ghost: true, disabled: !!busy.value, loading: busy.value === `${r.id}:enable` },
                         { icon: icon(PowerIcon), default: () => t("relayNodes.disable") }),
        default: () => t("relayNodes.disable_confirm") })
      : h(NButton, { size: "tiny", type: "success", ghost: true, disabled: !!busy.value || failed(r).length > 0,
                     loading: busy.value === `${r.id}:enable`, onClick: () => setEnabled(r, true) },
          { icon: icon(PowerIcon), default: () => t("common.enable") }),
    h(NButton, { size: "tiny", disabled: !!busy.value, loading: busy.value === `${r.id}:code`, onClick: () => newCode(r) },
      { icon: icon(DownloadIcon), default: () => t("relayNodes.install") }),
    h(NButton, { size: "tiny", type: "success", ghost: true, onClick: () => openEdit(r), "data-testid": "relay-edit" },
      { icon: icon(EditIcon), default: () => t("common.edit") }),
  ]) },
]));

const sessionColumns = computed<DataTableColumns<RelaySession>>(() => autoSort([
  { title: t("relayNodes.col_node"), key: "node_name", minWidth: 130 },
  { title: t("common.type"), key: "kind", width: 100, render: (s) => kindName(s.kind) },
  { title: t("relayNodes.col_target"), key: "address", minWidth: 140, render: (s) => s.address_id
    ? h(RouterLink, { to: `/addresses/${s.address_id}`, style: "color:#18a058;text-decoration:none" }, () => s.address) : s.address },
  { title: t("sunshine.col_user"), key: "username", minWidth: 120, render: (s) => h("div", null, [
    s.username, s.client_ip ? h("div", muted, s.client_ip) : ""]) },
  { title: t("sunshine.col_started"), key: "started_at", width: 170, render: (s) => fmtDateTime(s.started_at) },
  live.value
    ? { title: t("common.actions"), key: "actions", width: 130, render: (s) => h(NPopconfirm, {
      onPositiveClick: () => act(`stop:${s.id}`, () => Relay.stop(s.id), t("relayNodes.stop_sent")) }, {
      trigger: () => h(NButton, { size: "tiny", type: "error", ghost: true, disabled: !!busy.value || !!s.stop_reason,
                                  loading: busy.value === `stop:${s.id}` || !!s.stop_reason },
                       { icon: icon(EndAppIcon), default: () => t("relayNodes.stop") }),
      default: () => t("relayNodes.stop_confirm", { user: s.username, address: s.address }) }) }
    : { title: t("sunshine.col_ended"), key: "ended_at", minWidth: 220, render: (s) => open(s) ? "—" : h("div", null, [
      [s.ended_at ? fmtDateTime(s.ended_at) : "", endReason(s)].filter(Boolean).join(" · "),
      s.stats?.bytes_to_browser ? h("div", muted, t("relayNodes.traffic", { n: fmtBytes(s.stats.bytes_to_browser) })) : ""]) },
]));
</script>

<template>
  <n-card :bordered="false">
    <template #header>
      <span style="display:flex;align-items:center;gap:8px">
        <n-icon :component="RelayNodesIcon" :size="20" /><span>{{ t("nav.relay_nodes") }}</span>
      </span>
    </template>
    <p class="intro">{{ t("relayNodes.intro") }}</p>
    <n-tabs v-model:value="tab" type="line" @update:value="(v: string) => v === 'sessions' && loadSessions()">
      <n-tab-pane name="nodes" :tab="t('relayNodes.tab_nodes')">
        <n-space align="center" style="margin-bottom: 12px">
          <n-button type="primary" data-testid="relay-create" @click="openEdit(null)">
            <template #icon><n-icon><PlusIcon /></n-icon></template>{{ t("common.create") }}
          </n-button>
          <n-button :loading="loading" @click="load()">
            <template #icon><n-icon><RefreshIcon /></n-icon></template>{{ t("common.refresh") }}
          </n-button>
        </n-space>
        <n-alert v-if="loaded && !rows.length" type="info" :show-icon="false" data-testid="relay-empty" style="margin-bottom: 12px">
          <div style="font-weight:600;margin-bottom:4px">{{ t("relayNodes.empty_title") }}</div>
          <ol class="steps"><li v-for="n in 4" :key="n">{{ t(`relayNodes.step_${n}`) }}</li></ol>
        </n-alert>
        <n-data-table v-else size="small" :bordered="false" :columns="columns" :data="rows" :loading="loading"
                      :row-key="(r: RelayNode) => r.id" :scroll-x="1300" />
        <div v-if="rows.length" class="fallback">
          <div class="fb-title">{{ t("relayNodes.fallback_title") }}</div>
          <n-radio-group :value="fallback" :disabled="busy === 'fallback'" data-testid="relay-fallback" @update:value="saveFallback">
            <n-space vertical :size="4">
              <n-radio value="main">{{ t("relayNodes.fallback_main") }}</n-radio>
              <n-radio value="refuse">{{ t("relayNodes.fallback_refuse") }}</n-radio>
            </n-space>
          </n-radio-group>
        </div>
      </n-tab-pane>
      <n-tab-pane name="sessions" :tab="t('relayNodes.tab_sessions')">
        <n-space align="center" style="margin-bottom: 12px">
          <n-radio-group v-model:value="live" size="small" @update:value="loadSessions">
            <n-radio-button :value="true">{{ t("relayNodes.sessions_live") }}</n-radio-button>
            <n-radio-button :value="false">{{ t("relayNodes.sessions_all") }}</n-radio-button>
          </n-radio-group>
        </n-space>
        <n-data-table size="small" :bordered="false" :columns="sessionColumns" :data="sessions" :scroll-x="950"
                      :row-key="(s: RelaySession) => s.id" data-testid="relay-sessions" />
      </n-tab-pane>
    </n-tabs>

    <!-- 檢查清單 -->
    <n-modal :show="!!checking" preset="card" style="width: 640px; max-width: 94vw"
             :title="t('relayNodes.check_title', { name: checking?.name ?? '' })" @update:show="checkId = null">
      <template v-if="checking">
        <p class="hint">{{ t("relayNodes.check_hint") }}</p>
        <div v-for="c in checking.checks" :key="c.key" class="check" :data-testid="`relay-check-${c.key}`" :data-ok="c.ok">
          <n-icon :size="18" :color="c.ok ? '#18a058' : '#d03050'"><OkIcon v-if="c.ok" /><WarnIcon v-else /></n-icon>
          <div>
            <div style="font-weight:600">{{ checkTitle(c) }}</div>
            <div class="why">{{ checkText(c) }}</div>
          </div>
        </div>
        <n-alert v-if="testProblem" type="error" style="margin-top: 10px" data-testid="relay-test-problem">{{ testProblem }}</n-alert>
        <div class="foot">
          <n-button :loading="busy === `${checking.id}:test`" :disabled="!!busy || !checking.online" data-testid="relay-test"
                    @click="runTest(checking)">
            <template #icon><n-icon><TestIcon /></n-icon></template>{{ t("relayNodes.test") }}
          </n-button>
          <n-button v-if="!checking.enabled" type="primary" :loading="busy === `${checking.id}:enable`" data-testid="relay-enable"
                    :disabled="!!busy || failed(checking).length > 0" @click="setEnabled(checking, true)">
            <template #icon><n-icon><PowerIcon /></n-icon></template>{{ t("common.enable") }}
          </n-button>
        </div>
      </template>
    </n-modal>

    <!-- 新增／編輯 -->
    <n-modal v-model:show="showEdit" preset="card" style="width: 680px; max-width: 94vw" :mask-closable="false"
             :title="editing ? t('relayNodes.edit_title', { name: editing.name }) : t('relayNodes.create_title')">
      <n-form label-placement="top" size="small" class="form">
        <n-form-item :label="t('common.name')"><n-input v-model:value="form.name" :maxlength="128" data-testid="relay-name" /></n-form-item>
        <n-form-item :label="t('relayNodes.url')">
          <div class="field">
            <n-input v-model:value="form.public_url" placeholder="https://relay1.example.com" data-testid="relay-url" />
            <div class="hint">{{ t("relayNodes.url_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="t('relayNodes.col_kinds')">
          <n-checkbox-group v-model:value="form.kinds">
            <n-space><n-checkbox v-for="k in KINDS" :key="k" :value="k" :label="kindName(k)" /></n-space>
          </n-checkbox-group>
        </n-form-item>
        <n-form-item :label="t('relayNodes.tls')">
          <div class="field">
            <n-radio-group v-model:value="form.tls_source">
              <n-space vertical :size="4">
                <n-radio value="managed">{{ t("relayNodes.tls_managed") }}</n-radio>
                <n-radio value="file">{{ t("relayNodes.tls_file") }}</n-radio>
              </n-space>
            </n-radio-group>
            <n-select v-if="form.tls_source === 'managed'" v-model:value="form.certificate_id" :options="certs" filterable
                      :placeholder="t('relayNodes.cert_ph')" style="margin-top: 8px" data-testid="relay-cert" />
            <div v-else class="hint">{{ t("relayNodes.tls_file_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="t('relayNodes.col_scope')">
          <div class="field">
            <n-radio-group v-model:value="form.all_subnets">
              <n-space vertical :size="4">
                <n-radio :value="true">{{ t("relayNodes.scope_all") }}</n-radio>
                <n-radio :value="false">{{ t("relayNodes.scope_some") }}</n-radio>
              </n-space>
            </n-radio-group>
            <template v-if="!form.all_subnets">
              <n-select v-model:value="sectionIds" multiple filterable :options="sections" :placeholder="t('relayNodes.scope_sections')"
                        style="margin-top: 8px" />
              <n-select v-model:value="subnetIds" multiple filterable remote :options="subnets" :loading="subnetsLoading"
                        :placeholder="t('relayNodes.scope_subnets')" style="margin-top: 8px" @search="searchSubnets" />
            </template>
            <div class="hint">{{ t("relayNodes.scope_hint") }}</div>
          </div>
        </n-form-item>
        <div class="two">
          <n-form-item :label="t('relayNodes.max')"><n-input-number v-model:value="form.max_sessions" :min="1" :max="500" style="width:100%" /></n-form-item>
          <n-form-item :label="t('relayNodes.col_priority')">
            <div class="field">
              <n-input-number v-model:value="form.priority" :min="0" :max="1000" style="width:100%" />
              <div class="hint">{{ t("relayNodes.priority_hint") }}</div>
            </div>
          </n-form-item>
        </div>
        <n-form-item :label="t('common.description')"><n-input v-model:value="form.description" :maxlength="1024" /></n-form-item>
      </n-form>
      <n-alert v-if="editing?.enabled && form.public_url.trim() !== editing.public_url" type="warning" style="margin-bottom: 12px">
        {{ t("relayNodes.url_changes") }}
      </n-alert>
      <div class="foot between">
        <n-popconfirm v-if="editing" @positive-click="remove(editing!)">
          <template #trigger>
            <n-button type="error" ghost :disabled="!!busy" :loading="busy === `${editing.id}:delete`">
              <template #icon><n-icon><DeleteIcon /></n-icon></template>{{ t("common.delete") }}
            </n-button>
          </template>
          {{ t("relayNodes.delete_confirm") }}
        </n-popconfirm>
        <span v-else />
        <n-space align="center">
          <span class="hint" style="margin: 0">{{ formProblem }}</span>
          <n-button @click="showEdit = false"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
          <n-button type="primary" :disabled="!!formProblem || !!busy" :loading="busy === 'save'" data-testid="relay-save" @click="save">
            <template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}
          </n-button>
        </n-space>
      </div>
    </n-modal>

    <!-- 安裝指令 -->
    <n-modal v-model:show="showInstall" preset="card" style="width: 700px; max-width: 94vw"
             :title="t('relayNodes.install_title', { name: install.name })">
      <p class="hint">{{ t("relayNodes.install_hint") }}</p>
      <AgentTrustPicker :trust="trust" testid="relay-trust" />
      <pre data-testid="relay-command">{{ command }}</pre>
      <n-button size="small" @click="copy(command)"><template #icon><n-icon><CloneIcon /></n-icon></template>{{ t("common.copy") }}</n-button>
      <p class="hint">{{ t("relayNodes.install_expires", { at: install.expires ? fmtDateTime(install.expires) : "" }) }}</p>
      <ul class="steps">
        <li>{{ t("relayNodes.install_os") }}</li>
        <li>{{ t("relayNodes.install_net", { origin }) }}</li>
        <li>{{ t("relayNodes.install_offline") }}</li>
        <li>{{ t("relayNodes.install_next") }}</li>
      </ul>
    </n-modal>
  </n-card>
</template>

<style scoped>
.intro { margin: 0 0 8px; font-size: 13px; opacity: .8; line-height: 1.7; }
.hint { font-size: 12px; opacity: .7; line-height: 1.6; margin: 6px 0; }
.steps { margin: 6px 0 0; padding-left: 20px; font-size: 13px; line-height: 1.8; }
.fallback { margin-top: 20px; }
.fb-title { font-weight: 600; margin-bottom: 6px; }
.check { display: flex; gap: 10px; padding: 8px 0; }
.check .n-icon { flex: none; margin-top: 2px; }
.why { font-size: 13px; opacity: .8; line-height: 1.6; overflow-wrap: anywhere; }
.foot { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
.foot.between { justify-content: space-between; }
.field { width: 100%; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 0 16px; align-items: start; }
@media (max-width: 560px) { .two { grid-template-columns: 1fr; } }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 12px; padding: 10px; border-radius: 6px; margin: 8px 0;
      background: rgba(128, 128, 128, .12); }
</style>
