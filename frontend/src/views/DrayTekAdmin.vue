<script setup lang="ts">
/**
 * DrayTek Vigor（使用者 2026-12-02 交付規格 v1.0；手邊沒有實機與 ACS → 依原廠文件實作、標 Beta）。
 * 兩個獨立來源：SSH 直連路由器（常數查詢指令）與 VigorACS 3（REST 清冊）。版面跟 VyOS / OpenWrt 頁同一套。
 * SSH 的規矩：新增、換帳密或位址、重新啟用前要勾選警語；主機金鑰取得後由管理員核對指紋才釘選。
 */
import { computed, h, onMounted, ref, watch } from "vue";
import { fmtDateTime, fmtDuration } from "@/utils/datetime";
import { useI18n } from "vue-i18n";
import { useRoute, RouterLink } from "vue-router";
import { trackTask } from "@/composables/useTaskTracker";
import ScopeOverlapWarning from "@/components/ScopeOverlapWarning.vue";
import {
  NCard, NDataTable, NSpace, NButton, NTag, NIcon, NTooltip, NAlert, NTabs, NTabPane, NModal, NForm,
  NFormItem, NInput, NInputNumber, NSwitch, NSelect, NCheckbox, NPopconfirm,
  useMessage, type DataTableColumns,
} from "naive-ui";
import { listSubnets } from "@/api/subnets";
import {
  listDrayTek, createDrayTek, updateDrayTek, deleteDrayTek, testDrayTek, syncDrayTek, fetchDrayTekHostKey,
  listDrayTekVLANs, listDrayTekPorts, listDrayTekACS, createDrayTekACS, updateDrayTekACS, deleteDrayTekACS,
  testDrayTekACS, syncDrayTekACS, listDrayTekACSDevices,
  type DrayTekRouter, type DrayTekRouterWrite, type DrayTekACS, type DrayTekACSWrite, type DrayTekDiagnosis,
  type DrayTekVLAN, type DrayTekPort, type DrayTekACSDevice, type DatasetStatus, type HostKey,
} from "@/api/draytek";
import {
  FirewallIcon, PlusIcon, EditIcon, DeleteIcon, RefreshIcon, SyncIcon, TestIcon, SaveIcon, CancelIcon,
  KeyIcon, VlansIcon, ListIcon, IntegrationsIcon, DevicesIcon, WarnIcon, CopyIcon,
} from "@/icons";
import { autoSort } from "@/composables/useTableSort";
import { apiErrMsg } from "@/api/client";

const { t } = useI18n();
const msg = useMessage();
const route = useRoute();

type Tab = "routers" | "acs" | "vlans" | "ports" | "acs_devices";
const TABS: Tab[] = ["routers", "acs", "vlans", "ports", "acs_devices"];
const qTab = route.query.tab;
const tab = ref<Tab>(TABS.includes(qTab as Tab) ? (qTab as Tab) : "routers");

const routers = ref<DrayTekRouter[]>([]);
const acsList = ref<DrayTekACS[]>([]);
const loading = ref(false);
const testing = ref<string | null>(null);

const diag = ref<DrayTekDiagnosis | null>(null);
const diagFor = ref("");
const diagOpen = ref(false);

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
    const [r, a] = await Promise.all([listDrayTek(), listDrayTekACS()]);
    routers.value = r.items;
    acsList.value = a.items;
    if (!viewRouter.value && routers.value.length) viewRouter.value = routers.value[0].id;
    if (!viewAcs.value && acsList.value.length) viewAcs.value = acsList.value[0].id;
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { loading.value = false; }
}

function iconAction(icon: any, label: string, onClick: () => void, type?: any, testid?: string, busy = false) {
  return h(NTooltip, null, {
    trigger: () => h(NButton, { size: "small", quaternary: true, type, "aria-label": label, "data-testid": testid,
      loading: busy, disabled: busy, onClick: (e: MouseEvent) => { e.stopPropagation(); onClick(); } },
      { icon: () => h(NIcon, null, () => h(icon)) }),
    default: () => label,
  });
}

function dsType(s: string): "success" | "warning" | "error" | "default" {
  if (s === "ok") return "success";
  if (s === "denied" || s === "error" || s === "host_key_changed") return "error";
  if (s === "partial" || s === "incomplete" || s === "format_unknown" || s === "not_provided") return "warning";
  return "default";
}
/** 每個資料集一個小標籤：名稱＋狀態，滑過看筆數、時間與錯誤 */
const DS_ORDER = ["login", "version", "wan", "ports", "vlans", "lan", "dhcp", "arp", "nat", "vpn",
  "inventory", "offline", "parameters"];
const dsRank = (k: string) => { const i = DS_ORDER.indexOf(k); return i < 0 ? DS_ORDER.length : i; };
// 版型認不出來時的原始輸出（客戶實機 2026-12-15：格式未知卻沒有樣本，只能請客戶另外登入路由器下指令）
const sampleOpen = ref(false);
const sampleTitle = ref("");
const sampleText = ref("");
function openSample(name: string, ds: string, text: string) {
  sampleTitle.value = t("draytek.sample_title", { name, ds: t(`draytek.ds.${ds}`) });
  sampleText.value = text;
  sampleOpen.value = true;
}
async function copySample() {
  try { await navigator.clipboard.writeText(sampleText.value); msg.success(t("common.copied_clipboard")); }
  catch { msg.error(t("errors.network")); }
}

function datasetTags(status: Record<string, DatasetStatus> | null, name = "") {
  const entries = Object.entries(status ?? {}).sort(([a], [b]) => dsRank(a) - dsRank(b));
  if (!entries.length) return "—";
  return h(NSpace, { size: 3, wrap: true }, () => entries.map(([k, v]) =>
    h(NTooltip, null, {
      trigger: () => h(NTag, {
        size: "tiny", bordered: false, type: dsType(v.status),
        // 有原始輸出的：點一下看、可以複製
        ...(v.sample ? { style: "cursor: pointer", "data-testid": `draytek-sample-${k}`,
          onClick: (e: MouseEvent) => { e.stopPropagation(); openSample(name, k, v.sample as string); } } : {}),
      }, () => `${t(`draytek.ds.${k}`)}${v.status === "ok" ? "" : ` · ${t(`draytek.st.${v.status}`)}`}`),
      default: () => [
        v.count != null ? `${t("router_int.diag_rows", { n: v.count })}` : "",
        v.at ? ` · ${fmtDateTime(v.at)}` : "",
        v.error ? ` · ${v.error}` : "",
        v.sample ? ` · ${t("draytek.sample_click")}` : "",
      ].join("") || t(`draytek.st.${v.status}`),
    })));
}

async function runTest(kind: "router" | "acs", id: string, name: string) {
  testing.value = id;
  try {
    diag.value = kind === "router" ? await testDrayTek(id) : await testDrayTekACS(id);
    diagFor.value = name;
    diagOpen.value = true;
  } catch (e) { msg.error(apiErrMsg(e), { duration: 10_000, closable: true }); }
  finally { testing.value = null; }
}
async function runSync(kind: "router" | "acs", id: string) {
  try {
    const r = kind === "router" ? await syncDrayTek(id) : await syncDrayTekACS(id);
    trackTask(r.task_id, { onDone: () => { void refresh(); void loadList(); } });
  } catch (e) { msg.error(apiErrMsg(e)); }
}

// ─────────────────── 路由器 ───────────────────
const SYNC_KEYS = ["sync_ports", "sync_vlans", "sync_dhcp", "sync_arp", "sync_nat", "sync_vpn"] as const;
const syncLabel = (k: typeof SYNC_KEYS[number]) => ({
  sync_ports: t("draytek.ds.ports"), sync_vlans: "VLAN", sync_dhcp: "DHCP", sync_arp: "ARP", sync_nat: "NAT",
  sync_vpn: t("draytek.vpn"),
}[k]);

function blankRouter() {
  return {
    name: "", host: "", port: 22, username: "", password: "", enabled: true,
    sync_ports: true, sync_vlans: true, sync_dhcp: true, sync_arp: true, sync_nat: true, sync_vpn: true,
    sync_interval_seconds: 900, description: "", scope_subnet_ids: [] as string[],
  };
}
const rShow = ref(false);
const rSaving = ref(false);
const rEditing = ref<DrayTekRouter | null>(null);
const rForm = ref(blankRouter());
const ack = ref(false);
const fetchedKey = ref<HostKey | null>(null);
const keyConfirmed = ref(false);
const fetchingKey = ref(false);

function openCreateRouter() {
  rEditing.value = null; rForm.value = blankRouter();
  ack.value = false; fetchedKey.value = null; keyConfirmed.value = false; rShow.value = true;
}
function openEditRouter(r: DrayTekRouter) {
  rEditing.value = r;
  rForm.value = {
    name: r.name, host: r.host, port: r.port, username: r.username, password: "", enabled: r.enabled,
    sync_ports: r.sync_ports, sync_vlans: r.sync_vlans, sync_dhcp: r.sync_dhcp, sync_arp: r.sync_arp,
    sync_nat: r.sync_nat, sync_vpn: r.sync_vpn, sync_interval_seconds: r.sync_interval_seconds,
    description: r.description ?? "", scope_subnet_ids: r.scope_subnet_ids ?? [],
  };
  ack.value = false; fetchedKey.value = null; keyConfirmed.value = false; rShow.value = true;
}

const hostChanged = computed(() => !!rEditing.value &&
  (rForm.value.host.trim() !== rEditing.value.host || rForm.value.port !== rEditing.value.port));
/** 這次儲存需不需要重新確認警語（後端也會擋，這裡先提示） */
const needsAck = computed(() => {
  const e = rEditing.value;
  if (!e) return true;
  const f = rForm.value;
  const ackStale = e.ssh_ack_version !== e.warning_version || !e.ssh_ack_at;
  return !!f.password || hostChanged.value || f.username.trim() !== e.username
    || (f.enabled && !e.enabled && ackStale);
});

async function fetchKey() {
  const f = rForm.value;
  if (!f.host.trim()) { msg.warning(t("draytek.key_need_host")); return; }
  fetchingKey.value = true;
  try {
    fetchedKey.value = await fetchDrayTekHostKey(f.host.trim(), f.port);
    keyConfirmed.value = false;
  } catch (e) { msg.error(apiErrMsg(e), { duration: 10_000, closable: true }); }
  finally { fetchingKey.value = false; }
}

async function submitRouter() {
  const f = rForm.value;
  const e = rEditing.value;
  if (!e && !f.password) { msg.warning(t("draytek.password_required")); return; }
  if (needsAck.value && !ack.value) { msg.warning(t("draytek.warning_ack_required")); return; }
  if (fetchedKey.value && !keyConfirmed.value) { msg.warning(t("draytek.key_confirm_required")); return; }
  const payload: DrayTekRouterWrite = {
    name: f.name.trim(), host: f.host.trim(), port: f.port, username: f.username.trim(), enabled: f.enabled,
    sync_ports: f.sync_ports, sync_vlans: f.sync_vlans, sync_dhcp: f.sync_dhcp, sync_arp: f.sync_arp,
    sync_nat: f.sync_nat, sync_vpn: f.sync_vpn, sync_interval_seconds: f.sync_interval_seconds,
    description: f.description ?? "", scope_subnet_ids: f.scope_subnet_ids, acknowledge_warning: ack.value,
  };
  if (f.password) payload.password = f.password;
  if (fetchedKey.value && keyConfirmed.value) payload.host_key = fetchedKey.value.known_host;
  rSaving.value = true;
  try {
    if (e) await updateDrayTek(e.id, payload);
    else await createDrayTek(payload);
    rShow.value = false;
    msg.success(t("common.ok"));
    await refresh();
  } catch (err) { msg.error(apiErrMsg(err)); }
  finally { rSaving.value = false; }
}

async function delRouter(id: string) {
  try { await deleteDrayTek(id); if (viewRouter.value === id) viewRouter.value = null; await refresh(); }
  catch (e) { msg.error(apiErrMsg(e)); }
}

const routerCols = computed<DataTableColumns<DrayTekRouter>>(() => autoSort([
  { title: t("common.name"), key: "name", minWidth: 150, ellipsis: { tooltip: true } },
  { title: t("draytek.host"), key: "host", minWidth: 160, ellipsis: { tooltip: true },
    render: (r) => r.port === 22 ? r.host : `${r.host}:${r.port}` },
  { title: t("common.status"), key: "enabled", minWidth: 170,
    render: (r) => h(NSpace, { size: 3, wrap: true }, () => [
      h(NTag, { type: r.enabled ? "success" : "default", size: "small", bordered: false },
        () => r.enabled ? t("common.enabled") : t("common.disabled")),
      r.blocked_reason
        ? h(NTag, { type: "warning", size: "small", bordered: false, "data-testid": "draytek-blocked" },
          { icon: () => h(NIcon, null, () => h(WarnIcon)), default: () => t(`draytek.blocked.${r.blocked_reason}`) })
        : h(NTag, { type: "info", size: "small", bordered: false }, () => t("draytek.status_ready")),
    ]) },
  { title: t("draytek.host_key"), key: "host_key_fingerprint", minWidth: 170, ellipsis: { tooltip: true },
    render: (r) => r.host_key_fingerprint ?? t("draytek.key_none") },
  { title: t("draytek.model_fw"), key: "model", minWidth: 150, ellipsis: { tooltip: true },
    render: (r) => [r.model, r.firmware].filter(Boolean).join(" / ") || "—" },
  { title: t("draytek.datasets"), key: "dataset_status", minWidth: 280,
    render: (r) => datasetTags(r.dataset_status, r.name) },
  { title: t("cols.last_sync"), key: "last_sync_at", width: 170, render: (r) => fmtDateTime(r.last_sync_at) },
  { title: t("cols.last_error"), key: "last_error", minWidth: 160, ellipsis: { tooltip: true },
    render: (r) => r.last_error ?? "—" },
  { title: t("common.actions"), key: "actions", className: "col-actions", width: 176, fixed: "right",
    render: (r) => h(NSpace, { size: 2, wrapItem: false, wrap: false }, () => [
      iconAction(EditIcon, t("common.edit"), () => openEditRouter(r), "success", "draytek-edit"),
      iconAction(TestIcon, t("common.test"), () => runTest("router", r.id, r.name), undefined, "draytek-test",
        testing.value === r.id),
      iconAction(SyncIcon, t("common.pull"), () => runSync("router", r.id), "primary", "draytek-sync"),
      h(NPopconfirm, { onPositiveClick: () => delRouter(r.id) }, {
        trigger: () => iconAction(DeleteIcon, t("common.delete"), () => {}, "error", "draytek-delete"),
        default: () => t("common.confirm_delete"),
      }),
    ]) },
]));

// ─────────────────── VigorACS ───────────────────
function blankAcs() {
  return {
    name: "", base_url: "", username: "", password: "", verify_tls: true, group_name: "", tree_type: 1,
    read_parameters: false, enabled: true, sync_interval_seconds: 900, description: "",
  };
}
const aShow = ref(false);
const aSaving = ref(false);
const aEditing = ref<DrayTekACS | null>(null);
const aForm = ref(blankAcs());
const treeOptions = computed(() => [
  { label: t("draytek.tree_all"), value: 1 }, { label: t("draytek.tree_enabled"), value: 2 }]);

function openCreateAcs() { aEditing.value = null; aForm.value = blankAcs(); aShow.value = true; }
function openEditAcs(a: DrayTekACS) {
  aEditing.value = a;
  aForm.value = {
    name: a.name, base_url: a.base_url, username: a.username, password: "", verify_tls: a.verify_tls,
    group_name: a.group_name ?? "", tree_type: a.tree_type, read_parameters: a.read_parameters, enabled: a.enabled,
    sync_interval_seconds: a.sync_interval_seconds, description: a.description ?? "",
  };
  aShow.value = true;
}
async function submitAcs() {
  const f = aForm.value;
  if (!aEditing.value && !f.password) { msg.warning(t("draytek.password_required")); return; }
  const payload: DrayTekACSWrite = {
    name: f.name.trim(), base_url: f.base_url.trim(), username: f.username.trim(), verify_tls: f.verify_tls,
    group_name: f.group_name.trim() || null, tree_type: f.tree_type, read_parameters: f.read_parameters,
    enabled: f.enabled, sync_interval_seconds: f.sync_interval_seconds, description: f.description ?? "",
  };
  if (f.password) payload.password = f.password;
  aSaving.value = true;
  try {
    if (aEditing.value) await updateDrayTekACS(aEditing.value.id, payload);
    else await createDrayTekACS(payload);
    aShow.value = false;
    msg.success(t("common.ok"));
    await refresh();
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { aSaving.value = false; }
}
async function delAcs(id: string) {
  try { await deleteDrayTekACS(id); if (viewAcs.value === id) viewAcs.value = null; await refresh(); }
  catch (e) { msg.error(apiErrMsg(e)); }
}

const acsCols = computed<DataTableColumns<DrayTekACS>>(() => autoSort([
  { title: t("common.name"), key: "name", minWidth: 150, ellipsis: { tooltip: true } },
  { title: t("draytek.base_url"), key: "base_url", minWidth: 220, ellipsis: { tooltip: true } },
  { title: t("draytek.group_name"), key: "group_name", minWidth: 120, render: (a) => a.group_name || "—" },
  { title: t("common.status"), key: "enabled", width: 100,
    render: (a) => h(NTag, { type: a.enabled ? "success" : "default", size: "small", bordered: false },
      () => a.enabled ? t("common.enabled") : t("common.disabled")) },
  { title: t("draytek.datasets"), key: "dataset_status", minWidth: 240, render: (a) => datasetTags(a.dataset_status, a.name) },
  { title: t("cols.last_sync"), key: "last_sync_at", width: 170, render: (a) => fmtDateTime(a.last_sync_at) },
  { title: t("cols.last_error"), key: "last_error", minWidth: 160, ellipsis: { tooltip: true },
    render: (a) => a.last_error ?? "—" },
  { title: t("common.actions"), key: "actions", className: "col-actions", width: 176, fixed: "right",
    render: (a) => h(NSpace, { size: 2, wrapItem: false, wrap: false }, () => [
      iconAction(EditIcon, t("common.edit"), () => openEditAcs(a), "success", "draytek-acs-edit"),
      iconAction(TestIcon, t("common.test"), () => runTest("acs", a.id, a.name), undefined, "draytek-acs-test",
        testing.value === a.id),
      iconAction(SyncIcon, t("common.pull"), () => runSync("acs", a.id), "primary", "draytek-acs-sync"),
      h(NPopconfirm, { onPositiveClick: () => delAcs(a.id) }, {
        trigger: () => iconAction(DeleteIcon, t("common.delete"), () => {}, "error", "draytek-acs-delete"),
        default: () => t("common.confirm_delete"),
      }),
    ]) },
]));

// ─────────────────── 唯讀檢視（VLAN / 連接埠 / ACS 裝置）───────────────────
const viewRouter = ref<string | null>(typeof route.query.fw === "string" ? route.query.fw : null);
const viewAcs = ref<string | null>(typeof route.query.acs === "string" ? route.query.acs : null);
const routerOptions = computed(() => routers.value.map((r) => ({ label: r.name, value: r.id })));
const acsOptions = computed(() => acsList.value.map((a) => ({ label: a.name, value: a.id })));
const listLoading = ref(false);
const vlanRows = ref<DrayTekVLAN[]>([]);
const portRows = ref<DrayTekPort[]>([]);
const deviceRows = ref<DrayTekACSDevice[]>([]);
async function loadList() {
  listLoading.value = true;
  try {
    if (tab.value === "vlans" && viewRouter.value) vlanRows.value = await listDrayTekVLANs(viewRouter.value);
    else if (tab.value === "ports" && viewRouter.value) portRows.value = await listDrayTekPorts(viewRouter.value);
    else if (tab.value === "acs_devices" && viewAcs.value) deviceRows.value = await listDrayTekACSDevices(viewAcs.value);
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { listLoading.value = false; }
}
watch([tab, viewRouter, viewAcs], () => { void loadList(); });
const vlanGlobalOff = computed(() => vlanRows.value.some((v) => v.global_enabled === false));

const vlanCols = computed<DataTableColumns<DrayTekVLAN>>(() => [
  { title: t("draytek.vlan_index"), key: "vlan_index", width: 80, align: "right" },
  { title: t("draytek.vid"), key: "vid", width: 90, render: (v) => v.vid ?? "—" },
  { title: t("cols.status"), key: "enabled", width: 100,
    render: (v) => h(NTag, { size: "small", type: v.enabled ? "success" : "default", bordered: false },
      () => v.enabled ? t("common.enabled") : t("common.disabled")) },
  { title: t("draytek.subnet"), key: "subnet", width: 100, render: (v) => v.subnet || "—" },
  { title: t("draytek.priority"), key: "priority", width: 90, render: (v) => v.priority ?? "—" },
  { title: t("draytek.members"), key: "members", minWidth: 280,
    render: (v) => v.members.length
      ? h(NSpace, { size: 3, wrap: true }, () => v.members.map((m) => h(NTag, { size: "tiny", bordered: false }, () => m)))
      : "—" },
  { title: t("cols.last_sync"), key: "last_sync_at", width: 170, render: (v) => fmtDateTime(v.last_sync_at) },
]);
const portCols = computed<DataTableColumns<DrayTekPort>>(() => [
  { title: t("draytek.port_name"), key: "port", minWidth: 120 },
  { title: t("draytek.link"), key: "link", width: 120, render: (p) => p.link ?? "—" },
  { title: t("draytek.speed"), key: "speed", width: 120, render: (p) => p.speed ?? "—" },
  { title: t("draytek.duplex"), key: "duplex", width: 120, render: (p) => p.duplex ?? "—" },
  { title: t("cols.last_sync"), key: "last_sync_at", width: 170, render: (p) => fmtDateTime(p.last_sync_at) },
]);
const ACS_STATE_TYPE: Record<string, "error" | "default" | "warning"> = {
  offline: "error", not_listed_offline: "default", unknown: "warning", not_in_inventory: "warning" };
const deviceCols = computed<DataTableColumns<DrayTekACSDevice>>(() => autoSort([
  { title: t("draytek.device_name"), key: "device_name", minWidth: 160, ellipsis: { tooltip: true },
    render: (d) => d.device_name || `#${d.acs_device_id}` },
  { title: t("draytek.serial"), key: "serial", minWidth: 140, render: (d) => d.serial || "—" },
  { title: t("draytek.reported_ip"), key: "reported_ip", minWidth: 140, render: (d) => d.reported_ip || "—" },
  { title: t("cols.status"), key: "acs_state", width: 150,
    render: (d) => h(NTooltip, null, {
      trigger: () => h(NTag, { size: "small", bordered: false, type: ACS_STATE_TYPE[d.acs_state] ?? "default" },
        () => t(`draytek.acs_state.${d.acs_state}`)),
      default: () => t("draytek.acs_state_hint"),
    }) },
  { title: t("draytek.model_fw"), key: "model", minWidth: 150, ellipsis: { tooltip: true },
    render: (d) => [d.model, d.firmware].filter(Boolean).join(" / ") || "—" },
  { title: t("draytek.wan_ip"), key: "wan_ip", minWidth: 130, render: (d) => d.wan_ip || "—" },
  { title: t("draytek.uptime"), key: "uptime_seconds", width: 130,
    render: (d) => d.uptime_seconds != null ? fmtDuration(d.uptime_seconds) : "—" },
  { title: t("draytek.linked_device"), key: "device_id", width: 110,
    sortValue: (d) => (d.device_id ? 0 : null),   // 有連結的排前面
    render: (d) => d.device_id
      ? h(RouterLink, { to: { name: "device-detail", params: { id: d.device_id } } },
        () => h(NIcon, { size: 16 }, () => h(DevicesIcon)))
      : "—" },
  { title: t("draytek.last_seen"), key: "last_seen_at", width: 170, render: (d) => fmtDateTime(d.last_seen_at) },
]));

onMounted(() => { void refresh().then(loadList); void loadSubnetOptions(); });
</script>

<template>
  <n-card>
    <template #header>
      <n-space align="center" :wrap-item="false">
        <n-icon :size="22"><FirewallIcon /></n-icon>
        <span>{{ t("draytek.title") }}</span>
        <n-tag size="small" type="warning" :bordered="false">Beta</n-tag>
      </n-space>
    </template>

    <n-alert type="warning" :bordered="false" style="margin-bottom: 12px" data-testid="draytek-beta-note">
      {{ t("draytek.beta_note") }}
    </n-alert>

    <n-tabs v-model:value="tab" type="line">
      <n-tab-pane name="routers">
        <template #tab>
          <span class="tab-label"><n-icon :size="16"><FirewallIcon /></n-icon>{{ t("router_int.tab_routers") }}</span>
        </template>
        <n-alert type="info" :bordered="false" style="margin-bottom: 12px">
          {{ t("draytek.intro") }}
          <div style="margin-top: 6px" data-testid="draytek-syslog-note">{{ t("draytek.syslog_note") }}</div>
        </n-alert>
        <n-space style="margin-bottom: 12px">
          <n-button @click="refresh" :loading="loading">
            <template #icon><n-icon><RefreshIcon /></n-icon></template>
            {{ t("common.refresh") }}
          </n-button>
          <n-button type="primary" data-testid="draytek-create" @click="openCreateRouter">
            <template #icon><n-icon><PlusIcon /></n-icon></template>
            {{ t("common.create") }}
          </n-button>
        </n-space>
        <n-data-table :columns="routerCols" :data="routers" :loading="loading" :bordered="false" :scroll-x="1500"
                      data-testid="draytek-list" />
        <div class="form-hint" style="margin-top: 8px">{{ t("draytek.vpn_note") }}</div>
      </n-tab-pane>

      <n-tab-pane name="acs">
        <template #tab>
          <span class="tab-label"><n-icon :size="16"><IntegrationsIcon /></n-icon>{{ t("draytek.tab_acs") }}</span>
        </template>
        <n-alert type="info" :bordered="false" style="margin-bottom: 12px">{{ t("draytek.acs_intro") }}</n-alert>
        <n-space style="margin-bottom: 12px">
          <n-button @click="refresh" :loading="loading">
            <template #icon><n-icon><RefreshIcon /></n-icon></template>
            {{ t("common.refresh") }}
          </n-button>
          <n-button type="primary" data-testid="draytek-acs-create" @click="openCreateAcs">
            <template #icon><n-icon><PlusIcon /></n-icon></template>
            {{ t("common.create") }}
          </n-button>
        </n-space>
        <n-data-table :columns="acsCols" :data="acsList" :loading="loading" :bordered="false" :scroll-x="1300"
                      data-testid="draytek-acs-list" />
      </n-tab-pane>

      <n-tab-pane v-for="p in (['vlans', 'ports'] as const)" :key="p" :name="p">
        <template #tab>
          <span class="tab-label">
            <n-icon :size="16"><VlansIcon v-if="p === 'vlans'" /><ListIcon v-else /></n-icon>
            {{ t(p === 'vlans' ? 'draytek.tab_vlans' : 'draytek.tab_ports') }}
          </span>
        </template>
        <n-space style="margin-bottom: 12px" align="center">
          <n-select v-if="routerOptions.length > 1" v-model:value="viewRouter" :options="routerOptions" style="width: 240px" />
          <n-button @click="loadList" :loading="listLoading" :disabled="!viewRouter">
            <template #icon><n-icon><RefreshIcon /></n-icon></template>
            {{ t("common.refresh") }}
          </n-button>
        </n-space>
        <div class="form-hint" style="margin-bottom: 8px">{{ t(`draytek.${p}_hint`) }}</div>
        <template v-if="p === 'vlans'">
          <n-alert v-if="vlanGlobalOff" type="default" :bordered="false" style="margin-bottom: 8px">
            {{ t("draytek.vlan_global_off") }}
          </n-alert>
          <n-data-table :columns="vlanCols" :data="vlanRows" :loading="listLoading" :bordered="false"
                        :scroll-x="1000" data-testid="draytek-vlans" />
        </template>
        <n-data-table v-else :columns="portCols" :data="portRows" :loading="listLoading" :bordered="false"
                      :scroll-x="700" data-testid="draytek-ports" />
      </n-tab-pane>

      <n-tab-pane name="acs_devices">
        <template #tab>
          <span class="tab-label"><n-icon :size="16"><DevicesIcon /></n-icon>{{ t("draytek.tab_acs_devices") }}</span>
        </template>
        <n-space style="margin-bottom: 12px" align="center">
          <n-select v-if="acsOptions.length > 1" v-model:value="viewAcs" :options="acsOptions" style="width: 240px" />
          <n-button @click="loadList" :loading="listLoading" :disabled="!viewAcs">
            <template #icon><n-icon><RefreshIcon /></n-icon></template>
            {{ t("common.refresh") }}
          </n-button>
        </n-space>
        <div class="form-hint" style="margin-bottom: 8px">{{ t("draytek.acs_devices_hint") }}</div>
        <n-data-table :columns="deviceCols" :data="deviceRows" :loading="listLoading" :bordered="false"
                      :scroll-x="1400" :pagination="{ pageSize: 100 }" data-testid="draytek-acs-devices" />
      </n-tab-pane>
    </n-tabs>

    <!-- 路由器表單 -->
    <n-modal v-model:show="rShow" preset="card"
             :title="rEditing ? t('common.edit') : `${t('common.create')} — ${t('draytek.title')}`"
             style="width: min(640px, 100%)">
      <n-form>
        <n-form-item :label="t('common.name')"><n-input v-model:value="rForm.name" data-testid="draytek-name" /></n-form-item>
        <n-form-item :label="t('draytek.host')">
          <div style="width: 100%">
            <n-space :wrap="false" :wrap-item="false" style="width: 100%">
              <n-input v-model:value="rForm.host" placeholder="192.0.2.1" data-testid="draytek-host" style="flex: 1" />
              <n-input-number v-model:value="rForm.port" :min="1" :max="65535" :show-button="false" style="width: 90px"
                              :aria-label="t('draytek.port')" />
            </n-space>
            <div class="form-hint">{{ t("draytek.host_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="t('draytek.username')">
          <n-input v-model:value="rForm.username" autocomplete="off" data-testid="draytek-username" />
        </n-form-item>
        <n-form-item :label="rEditing ? t('draytek.password_keep') : t('draytek.password')">
          <n-input v-model:value="rForm.password" type="password" show-password-on="click" autocomplete="new-password"
                   data-testid="draytek-password" />
        </n-form-item>

        <n-form-item :label="t('draytek.host_key')">
          <div style="width: 100%">
            <n-space align="center" :size="8">
              <n-button size="small" :loading="fetchingKey" :disabled="fetchingKey" data-testid="draytek-fetch-key"
                        @click="fetchKey">
                <template #icon><n-icon><KeyIcon /></n-icon></template>
                {{ t("draytek.fetch_key") }}
              </n-button>
              <span v-if="!fetchedKey" class="mono">
                {{ hostChanged ? t("draytek.key_none") : (rEditing?.host_key_fingerprint ?? t("draytek.key_none")) }}
              </span>
            </n-space>
            <div v-if="fetchedKey" class="key-box" data-testid="draytek-fetched-key">
              <div><strong>{{ t("draytek.key_fp") }}：</strong><span class="mono">{{ fetchedKey.fingerprint }}</span></div>
              <div class="mono dim">{{ fetchedKey.key_type }}</div>
              <n-checkbox v-model:checked="keyConfirmed" data-testid="draytek-key-confirm">{{ t("draytek.key_confirm") }}</n-checkbox>
            </div>
            <div class="form-hint">{{ t("draytek.key_hint") }}</div>
          </div>
        </n-form-item>

        <n-form-item :label="t('draytek.pull_what')">
          <n-space :size="16" :wrap="true">
            <n-checkbox v-for="k in SYNC_KEYS" :key="k" v-model:checked="rForm[k]">{{ syncLabel(k) }}</n-checkbox>
          </n-space>
        </n-form-item>
        <n-form-item :label="t('adguard_admin.sync_interval')" :feedback="t('draytek.interval_hint')">
          <n-input-number v-model:value="rForm.sync_interval_seconds" :min="300" :max="86400" />
        </n-form-item>
        <n-form-item :label="t('common.enable')"><n-switch v-model:value="rForm.enabled" /></n-form-item>
        <n-form-item :label="t('adguard_admin.scope_subnets')">
          <div style="width: 100%">
            <n-select v-model:value="rForm.scope_subnet_ids" :options="subnetOptions"
                      multiple filterable clearable :placeholder="t('adguard_admin.scope_all')" />
            <ScopeOverlapWarning :scope-empty="!rForm.scope_subnet_ids?.length" />
          </div>
        </n-form-item>
        <n-form-item :label="t('common.description')">
          <n-input v-model:value="rForm.description" type="textarea" :rows="2" />
        </n-form-item>

        <n-alert type="warning" :title="t('draytek.warning_title')" :bordered="false" style="margin-bottom: 12px">
          <div>{{ t("draytek.warning_text") }}</div>
          <div v-if="rEditing?.ssh_ack_at" class="form-hint">
            {{ t("draytek.warning_acked", { by: rEditing.ssh_ack_by ?? "—", at: fmtDateTime(rEditing.ssh_ack_at) }) }}
          </div>
          <div class="form-hint">{{ t("draytek.warning_reack_hint") }}</div>
          <n-checkbox v-model:checked="ack" style="margin-top: 6px" data-testid="draytek-ack">
            {{ t("draytek.warning_ack") }}
          </n-checkbox>
        </n-alert>
      </n-form>
      <n-space justify="end">
        <n-button @click="rShow = false">
          <template #icon><n-icon><CancelIcon /></n-icon></template>
          {{ t("common.cancel") }}
        </n-button>
        <n-button type="primary" :loading="rSaving" :disabled="rSaving" data-testid="draytek-save" @click="submitRouter">
          <template #icon><n-icon><SaveIcon /></n-icon></template>
          {{ t("common.save") }}
        </n-button>
      </n-space>
    </n-modal>

    <!-- ACS 表單 -->
    <n-modal v-model:show="aShow" preset="card"
             :title="aEditing ? t('common.edit') : `${t('common.create')} — VigorACS`"
             style="width: min(620px, 100%)">
      <n-form>
        <n-form-item :label="t('common.name')"><n-input v-model:value="aForm.name" data-testid="draytek-acs-name" /></n-form-item>
        <n-form-item :label="t('draytek.base_url')">
          <div style="width: 100%">
            <n-input v-model:value="aForm.base_url" placeholder="https://acs.example.com:8443" data-testid="draytek-acs-url" />
            <div class="form-hint">{{ t("draytek.base_url_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="t('draytek.username')">
          <n-input v-model:value="aForm.username" autocomplete="off" data-testid="draytek-acs-username" />
        </n-form-item>
        <n-form-item :label="aEditing ? t('draytek.password_keep') : t('draytek.password')">
          <n-input v-model:value="aForm.password" type="password" show-password-on="click" autocomplete="new-password"
                   data-testid="draytek-acs-password" />
        </n-form-item>
        <n-form-item :label="t('firewall_admin.verify_tls')">
          <div style="width: 100%">
            <n-switch v-model:value="aForm.verify_tls" />
            <div class="form-hint">{{ t("draytek.verify_tls_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="t('draytek.group_name')">
          <div style="width: 100%">
            <n-input v-model:value="aForm.group_name" />
            <div class="form-hint">{{ t("draytek.group_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="t('draytek.tree_type')">
          <n-select v-model:value="aForm.tree_type" :options="treeOptions" style="width: 240px" />
        </n-form-item>
        <n-form-item :label="t('draytek.read_parameters')">
          <div style="width: 100%">
            <n-switch v-model:value="aForm.read_parameters" />
            <div class="form-hint">{{ t("draytek.read_parameters_hint") }}</div>
          </div>
        </n-form-item>
        <n-form-item :label="t('adguard_admin.sync_interval')">
          <n-input-number v-model:value="aForm.sync_interval_seconds" :min="300" :max="86400" />
        </n-form-item>
        <n-form-item :label="t('common.enable')"><n-switch v-model:value="aForm.enabled" /></n-form-item>
        <n-form-item :label="t('common.description')">
          <n-input v-model:value="aForm.description" type="textarea" :rows="2" />
        </n-form-item>
      </n-form>
      <n-space justify="end">
        <n-button @click="aShow = false">
          <template #icon><n-icon><CancelIcon /></n-icon></template>
          {{ t("common.cancel") }}
        </n-button>
        <n-button type="primary" :loading="aSaving" :disabled="aSaving" data-testid="draytek-acs-save" @click="submitAcs">
          <template #icon><n-icon><SaveIcon /></n-icon></template>
          {{ t("common.save") }}
        </n-button>
      </n-space>
    </n-modal>

    <!-- 版型認不出來時的原始輸出 -->
    <n-modal v-model:show="sampleOpen" preset="card" :title="sampleTitle" style="width: min(820px, 100%)">
      <n-space vertical :size="10" data-testid="draytek-sample">
        <n-alert type="info" :bordered="false">{{ t("draytek.sample_hint") }}</n-alert>
        <pre class="mono sample-pre">{{ sampleText }}</pre>
        <n-space justify="end">
          <n-button type="primary" @click="copySample">
            <template #icon><n-icon><CopyIcon /></n-icon></template>
            {{ t("common.copy") }}
          </n-button>
        </n-space>
      </n-space>
    </n-modal>

    <!-- 測試結果 -->
    <n-modal v-model:show="diagOpen" preset="card" :title="`${t('common.test')} — ${diagFor}`" style="width: min(580px, 100%)">
      <n-space v-if="diag" vertical :size="10" data-testid="draytek-diag">
        <div v-if="diag.model || diag.firmware">
          {{ t("draytek.diag_model", { model: diag.model || "—", firmware: diag.firmware || "—" }) }}
        </div>
        <n-alert :type="diag.ok_count === diag.checks.length ? 'success' : 'warning'" :bordered="false">
          {{ t("draytek.diag_summary", { ok: diag.ok_count, total: diag.checks.length }) }}
        </n-alert>
        <div v-for="c in diag.checks" :key="c.endpoint" class="diag-row">
          <n-tag :type="dsType(c.status)" size="small" :bordered="false">{{ t(`draytek.st.${c.status}`) }}</n-tag>
          <span>{{ t(`draytek.ds.${c.endpoint}`) }}</span>
          <span v-if="c.ok && c.rows != null" class="diag-note">{{ t("router_int.diag_rows", { n: c.rows }) }}</span>
          <span v-else-if="c.error" class="diag-note">{{ c.error }}</span>
        </div>
      </n-space>
    </n-modal>
  </n-card>
</template>

<style scoped>
.sample-pre { max-height: 55vh; overflow: auto; margin: 0; padding: 10px; white-space: pre; word-break: normal;
  background: var(--jt-code-bg, rgba(127, 127, 127, .08)); border-radius: 6px; }
.form-hint { font-size: 11.5px; opacity: .7; margin-top: 4px; line-height: 1.5; }
.tab-label { display: inline-flex; align-items: center; gap: 6px; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; word-break: break-all; }
.dim { opacity: .65; }
.key-box { margin-top: 8px; padding: 8px 10px; border-radius: 6px; background: var(--n-color-embedded, rgba(128,128,128,.08));
  display: flex; flex-direction: column; gap: 4px; }
.diag-row { display: flex; align-items: center; gap: 8px; font-size: 13px; flex-wrap: wrap; }
.diag-note { opacity: .7; }
</style>
