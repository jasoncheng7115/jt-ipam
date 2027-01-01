<script setup lang="ts">
import { useAuthStore } from "@/stores/auth";
const _authBtn = useAuthStore();
import { computed, h, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { useI18n } from "vue-i18n";
import { trackTask } from "@/composables/useTaskTracker";
import { apiClient, apiErrMsg } from "@/api/client";
import {
  NCard, NDataTable, NSpace, NIcon, NButton,
  NInput, NSelect, NPopconfirm, NTag, NTooltip, NTabs, NTabPane,
  useMessage, type DataTableColumns, type DataTableRowKey,
} from "naive-ui";
import {
  listDevices, updateDevice, deleteDevice, bulkDeleteDevices, type Device, type DeviceDue, type DeviceLifecycle,
  listLocations, listRacks, type Location, type Rack,
} from "@/api/basic";
import { getDeviceModel } from "@/api/deviceModels";
import {
  DevicesIcon, PlusIcon, EditIcon, UploadIcon, DeleteIcon, RefreshIcon, CancelIcon, EyeIcon, LinkIcon,
  SnmpIcon, GroupIcon, ServiceIcon, ArchiveIcon,
} from "@/icons";
import DeviceGroupsPanel from "@/components/DeviceGroupsPanel.vue";
import DeviceModelsPanel from "@/components/DeviceModelsPanel.vue";
import DeviceLifecycleBulk from "@/components/DeviceLifecycleBulk.vue";
import DueDate from "@/components/DueDate.vue";
import { EXPIRY_SOON_DAYS, LIFECYCLES, LIFECYCLE_TAG } from "@/utils/deviceLifecycle";
import DeviceEditModal from "@/components/DeviceEditModal.vue";
import { rackSpotText } from "@/utils/rackSlots";
import { cmpNatural } from "@/utils/sort";
import { listSubnets } from "@/api/subnets";
import SnmpBulkAssign from "@/components/SnmpBulkAssign.vue";
import ColumnPicker from "@/components/ColumnPicker.vue";
import ExportButton from "@/components/ExportButton.vue";
import DeviceImportModal from "@/components/DeviceImportModal.vue";
import { withExportValue } from "@/utils/tableExport";
import { useColumnPrefs } from "@/composables/useColumnPrefs";
import { useCustomFieldColumns } from "@/composables/useCustomFieldColumns";
import { useCustomers } from "@/composables/useCustomers";
import { useEntityLinks } from "@/composables/useEntityLinks";

const { labelFor: customerLabelFor, ensureLoaded: ensureCustomersLoaded } = useCustomers();

const router = useRouter();
const links = useEntityLinks(router);
const checkedKeys = ref<DataTableRowKey[]>([]);
const bulkBusy = ref(false);
const snmpBulkShow = ref(false);
const assetBulkShow = ref(false);

async function doBulkDelete() {
  if (!checkedKeys.value.length) return;
  bulkBusy.value = true;
  try {
    const ids = checkedKeys.value.map((k) => String(k));
    const res = await bulkDeleteDevices(ids);
    if (res.failed > 0) msg.warning(t("common.deleted_failed", { deleted: res.deleted, failed: res.failed }));
    else msg.success(t("common.deleted_n", { n: res.deleted }));
    checkedKeys.value = [];
    await refresh();
  } catch (e: any) {
    msg.error(e?.response?.data?.detail ?? t("errors.network"));
  } finally { bulkBusy.value = false; }
}

const { t } = useI18n();
const msg = useMessage();
const rows = ref<Device[]>([]);
// 搜尋全交給伺服器（名稱、FQDN、型號、序號、說明與連到這台的 IP）。以前另外在前端再過濾一次已載入的資料，
// 只比對畫面上的欄位，於是靠「非主要 IP」命中的裝置被前端濾掉：用 IP 找不到（使用者 2026-11-06）
const filterQ = ref("");
// 伺服器端有多少筆（不是已載入的筆數）。畫面只載一頁，兩者不一樣時要講出來，
// 否則使用者會以為看到的就是全部 —— 客戶回報「新增的裝置看不到也搜不到」正是這個。
const totalOnServer = ref(0);
// 清單一次載入的上限。超過就靠伺服器端搜尋，並在畫面上明說只顯示了一部分。
const MAX_ROWS = 5000;
let searchTimer: ReturnType<typeof setTimeout> | null = null;

/** 搜尋交給後端做：只在已載入的那一頁上過濾，找不到超出範圍的裝置。 */
function onFilterInput() {
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { void refresh(); }, 300);
}

const truncated = computed(() => totalOnServer.value > rows.value.length);
import { useTablePagination } from "@/composables/useTablePagination";
const pg = useTablePagination();
const locations = ref<Location[]>([]);
const racks = ref<Rack[]>([]);
const loading = ref(false);
const show = ref(false);
// 裝置匯入（issue #46）
const showImport = ref(false);
function onImportQueued(taskId: string) {
  // 匯入在背景跑：右下角的「背景作業」面板顯示進度與結果，跑完重抓清單
  trackTask(taskId, { onDone: () => void refresh() });
}
const editing = ref<Device | null>(null);
/** 分頁抓到完（上限 MAX_ROWS）。清單只抓第一頁的話，排序落在後面的裝置會整台消失。 */
async function fetchDevices(q?: string): Promise<{ items: Device[]; total: number }> {
  const all: Device[] = [];
  const big = 500;   // 後端 page_size 上限
  let total = 0;
  for (let p = 1; ; p += 1) {
    const res = await listDevices({ page: p, pageSize: big, q, ...serverFilters() });
    total = res.total;
    all.push(...res.items);
    if (res.items.length === 0 || all.length >= res.total || all.length >= MAX_ROWS) break;
  }
  return { items: all, total };
}

async function refresh() {
  loading.value = true;
  try {
    const [d, l, rk] = await Promise.all([
      fetchDevices(filterQ.value.trim() || undefined),
      listLocations(),
      listRacks(),
    ]);
    rows.value = d.items;
    totalOnServer.value = d.total;
    locations.value = l.items;
    racks.value = rk.items;
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { loading.value = false; }
}

// 匯出全部：分頁抓完整裝置清單（清單畫面預設只載前 200 筆）
async function fetchAllForExport(): Promise<Device[]> {
  const all: Device[] = [];
  const big = 500;   // 後端 page_size 上限
  let p = 1;
  for (;;) {
    const res = await listDevices({ page: p, pageSize: big, ...serverFilters() });
    all.push(...res.items);
    if (res.items.length === 0 || all.length >= res.total) break;
    p++;
  }
  return all;
}

function openCreate() {
  editing.value = null;
  show.value = true;
}
function openEdit(r: Device) {
  editing.value = r;
  show.value = true;
}

async function del(r: Device) {
  try { await deleteDevice(r.id); await refresh(); }
  catch (e: any) { msg.error(e?.response?.data?.detail ?? t("errors.server")); }
}

// 依子網路篩選裝置：「這個網段要停電維護，會影響哪些機器」是每次維護前都要問的事。
// 篩選在**後端**做（EXISTS on ip_addresses），不是把整份清單抓回來再過濾 ——
// 這個專案已經因為「只載第一頁再前端過濾」讓客戶看不到自己的裝置一次。
const subnetFilter = ref<string | null>(null);
// 資產狀態與保固、停止支援（通知的連結是 /devices?due=soon）。同樣在後端篩
const lifeFilter = ref<DeviceLifecycle | null>(null);
const dueFilter = ref<DeviceDue | null>(null);
const lifeOptions = computed(() => LIFECYCLES.map((v) => ({ label: t(`devices.life_${v}`), value: v })));
const dueOptions = computed(() => (["soon", "expired", "missing"] as const).map((v) => ({ label: t(`devices.filter_due_${v}`), value: v })));
/** 型號頁的「裝置數」點進來：/devices?model=<型號代號>。只看這個型號，標籤關掉就回到全部 */
const modelFilter = ref<{ id: string; name: string } | null>(null);
async function takeModel(v: unknown) {
  const id = typeof v === "string" && /^[0-9a-f-]{36}$/i.test(v) ? v : null;
  modelFilter.value = id ? { id, name: "" } : null;
  if (!id) return;
  try { const m = await getDeviceModel(id); if (modelFilter.value?.id === id) modelFilter.value = { id, name: `${m.manufacturer} ${m.model}` }; }
  catch { /* 型號已經刪掉：清單是空的，標籤仍可關掉 */ }
}
function clearModel() {
  const q = { ...route.query };
  delete q.model;
  void router.replace({ query: q });      // 由下面的 watch 重新載入
}
const dueOf = (v: unknown): DeviceDue | null => (v === "soon" || v === "expired" || v === "missing" ? v : null);
function serverFilters() {
  return { subnetId: subnetFilter.value, lifecycle: lifeFilter.value, due: dueFilter.value, modelId: modelFilter.value?.id };
}
const subnetOptions = ref<{ label: string; value: string }[]>([]);
async function loadSubnetOptions() {
  try {
    const rows = await listSubnets({ pageSize: 500 });
    const items = Array.isArray(rows) ? rows : (rows as any).items ?? [];
    subnetOptions.value = items.map((x: any) => ({
      label: x.description ? `${x.cidr}（${x.description}）` : x.cidr, value: x.id }));
  } catch { /* 沒權限就不顯示選項，篩選仍可留空 */ }
}

// 自訂欄位也列進「欄位」選單（GitHub issue #62），預設不顯示
const cf = useCustomFieldColumns("device");
// 資產欄位預設不顯示；用保固篩選時自動帶出日期（見 cols）
const ASSET_COLS = ["lifecycle", "asset_tag", "purchased_on", "warranty_until", "support_until", "expires_on", "mgmt_address"];
const { visibleKeys, setVisible, reset, order, setOrder, orderColumns } = useColumnPrefs(
  "devices",
  // 全部可選欄位 / 預設顯示的欄位。**新增欄位要兩份都加** —— 只加到 catCols 的話，
  // 欄位存在卻不在預設清單裡，使用者得自己去「欄位」勾才看得到（真實瀏覽器巡檢抓到）。
  () => ["name", "ip", "fqdn", "type", "is_virtual", "vendor", "model", "location_id", "rack_id",
   "group", "customer_id", ...ASSET_COLS, "actions", ...cf.keys.value],
  ["name", "ip", "type", "is_virtual", "vendor", "model", "location_id", "rack_id",
   "group", "customer_id", "actions"],
);
const columnPickerItems = computed(() => cf.withPickerItems([
  { key: "name", label: t("cols.name") },
  { key: "ip", label: "IP" },
  { key: "fqdn", label: "FQDN" },
  { key: "type", label: t("cols.type") },
  { key: "is_virtual", label: t("devices.virtuality") },
  { key: "vendor", label: t("cols.vendor") },
  { key: "model", label: t("cols.model") },
  { key: "location_id", label: t("cols.location") },
  { key: "rack_id", label: t("cols.rack") },
  { key: "group", label: t("device_groups.group") },
  { key: "customer_id", label: t("cols.unit") },
  ...ASSET_COLS.map((k) => ({ key: k, label: t(`devices.${k}`) })),
  { key: "actions", label: t("cols.actions") },
]));
async function linkMatchingIp(r: Device) {
  if (!r.ip_match_id) return;
  try {
    await updateDevice(r.id, { primary_ip_id: r.ip_match_id } as any);
    msg.success(t("common.ok"));
    await refresh();
  } catch (e: any) { msg.error(e?.response?.data?.detail ?? t("errors.server")); }
}
function iconAction(icon: any, label: string, onClick: () => void, type?: any) {
  return h(NTooltip, null, {
    trigger: () => h(NButton, { size: "small", quaternary: true, type,
      onClick: (e: MouseEvent) => { e.stopPropagation(); onClick(); } },
      { icon: () => h(NIcon, null, () => h(icon)) }),
    default: () => label,
  });
}

const allCols = computed<DataTableColumns<Device>>(() => [
  { type: "selection" },
  {
    // 主欄位要有最小寬度：沒設時固定 scroll-x 下它分到的最少，手機上「sw-demo-core」這種名稱會被斷成三行
    title: t("common.name"), key: "name", width: 160,
    // 不是「使用中」的標出來：不必打開資產狀態欄也看得出這台是庫存或已除役
    render: (r) => (r.lifecycle && r.lifecycle !== "active"
      ? h("span", { style: "display:inline-flex;flex-wrap:wrap;align-items:center;gap:2px 6px" }, [
        links.device(r.id, r.name) as any,
        h(NTag, { size: "tiny", bordered: false, type: LIFECYCLE_TAG[r.lifecycle] }, () => t(`devices.life_${r.lifecycle}`))])
      : links.device(r.id, r.name)),
    sorter: (a, b) => cmpNatural(a.name, b.name),
  },
  {
    title: "IP", key: "ip",
    render: (r) => {
      if (!r.ip) return "—";
      // 有對應的 IP 位址物件 → 可點，帶去該位址
      if (r.ip_address_id) {
        return h("a", {
          href: "#",
          style: "color: var(--primary-color, #18a058); text-decoration: none; cursor: pointer;",
          onClick: (e: MouseEvent) => {
            e.preventDefault(); e.stopPropagation();
            router.push({ name: "addresses", query: { q: r.ip } });
          },
        }, r.ip);
      }
      return r.ip;
    },
    sorter: (a, b) => cmpNatural(a.ip ?? "", b.ip ?? ""),
  },
  {
    title: "FQDN", key: "fqdn",
    render: (r) => r.fqdn ?? "—",
    ellipsis: { tooltip: true },
    sorter: (a, b) => (a.fqdn ?? "").localeCompare(b.fqdn ?? ""),
  },
  withExportValue({
    // 給足寬度：最長的標籤是「無線基地台 (AP)」，沒有寬度時會溢出、壓到隔壁的「虛實」
    title: t("devices.type"), key: "type", width: 148,
    render: (r: Device) => h(NTag, { size: "small", type: "info" }, () => t(`devices.type_${r.type}`)),
    sorter: (a: Device, b: Device) => a.type.localeCompare(b.type),
  // 匯出寫顯示文字（匯入認得三種語言的文字，也認得代碼）
  }, (r: Device) => t(`devices.type_${r.type}`)),
  withExportValue({
    // 虛擬 / 實體：同步進來的虛擬機在清單上與實體機長得一模一樣，
    // 分不出來的話，「這台可以斷電維護嗎」這種問題就得逐台去查。
    title: t("devices.virtuality"), key: "is_virtual", width: 92,
    render: (r: Device) => h(NTag, { size: "small", type: r.is_virtual ? "warning" : "default",
                             bordered: false },
      () => t(r.is_virtual ? "devices.virtual" : "devices.physical")),
    sorter: (a: Device, b: Device) => Number(!!a.is_virtual) - Number(!!b.is_virtual),
  }, (r: Device) => t(r.is_virtual ? "devices.virtual" : "devices.physical")),
  {
    title: t("devices.vendor"), key: "vendor",
    render: (r) => r.vendor ?? "—",
    sorter: (a, b) => (a.vendor ?? "").localeCompare(b.vendor ?? ""),
  },
  {
    title: t("devices.model"), key: "model",
    render: (r) => r.model ?? "—",
    sorter: (a, b) => (a.model ?? "").localeCompare(b.model ?? ""),
  },
  withExportValue({
    title: t("devices.location"), key: "location_id",
    render: (r) => links.location(r.location_id, locations.value.find((l) => l.id === r.location_id)?.name ?? "—"),
    sorter: (a, b) => {
      const an = locations.value.find((l) => l.id === a.location_id)?.name ?? "";
      const bn = locations.value.find((l) => l.id === b.location_id)?.name ?? "";
      return an.localeCompare(bn);
    },
  // 匯出寫名稱：以前匯出的是內部 UUID，檔案看不懂、也匯不回來（issue #46）
  }, (r: Device) => locations.value.find((l) => l.id === r.location_id)?.name ?? ""),
  withExportValue({
    title: t("devices.rack"), key: "rack_id",
    render: (r) => {
      const rk = racks.value.find((x) => x.id === r.rack_id);
      if (!rk) return "—";
      const label = rackSpotText(rk.name, rk.kind, r.u_position, t);
      return links.rack(r.rack_id, label);
    },
    sorter: (a, b) => {
      const an = racks.value.find((x) => x.id === a.rack_id)?.name ?? "";
      const bn = racks.value.find((x) => x.id === b.rack_id)?.name ?? "";
      return an.localeCompare(bn);
    },
  }, (r: Device) => racks.value.find((x) => x.id === r.rack_id)?.name ?? ""),
  withExportValue({
    // 裝置群組：名稱＋角色／序號（「N2048P-stack · 主控 #1」），點了帶去群組頁籤
    title: t("device_groups.group"), key: "group", width: 170, ellipsis: { tooltip: true },
    render: (r: Device) => {
      const g = r.group;
      if (!g) return "—";
      const meta = [g.role ? t(`device_groups.role_${g.role}`) : "", g.order ? `#${g.order}` : ""].filter(Boolean).join(" ");
      return h("a", { href: "#", "data-testid": "device-group-cell",
        onClick: (e: MouseEvent) => { e.preventDefault(); e.stopPropagation();
          // 只改網址，頁籤由 watch(route.query.tab) 跟上 —— 群組面板掛上時就讀得到 ?group=
          void router.replace({ query: { ...route.query, tab: "groups", group: g.id } }); } },
        meta ? `${g.name} · ${meta}` : g.name);
    },
    sorter: (a: Device, b: Device) => (a.group?.name ?? "").localeCompare(b.group?.name ?? ""),
  }, (r: Device) => r.group?.name ?? ""),
  withExportValue({
    title: t("nav.customers"), key: "customer_id", width: 160,
    ellipsis: { tooltip: true },
    render: (r) => links.customer(r.customer_id, customerLabelFor(r.customer_id)),
    sorter: (a, b) => customerLabelFor(a.customer_id).localeCompare(customerLabelFor(b.customer_id)),
  }, (r: Device) => (r.customer_id ? customerLabelFor(r.customer_id) : "")),
  withExportValue({
    title: t("devices.lifecycle"), key: "lifecycle", width: 110,
    render: (r: Device) => h(NTag, { size: "small", bordered: false, type: LIFECYCLE_TAG[r.lifecycle] },
      () => t(`devices.life_${r.lifecycle}`)),
    sorter: (a: Device, b: Device) => LIFECYCLES.indexOf(a.lifecycle) - LIFECYCLES.indexOf(b.lifecycle),
  }, (r: Device) => t(`devices.life_${r.lifecycle}`)),
  {
    title: t("devices.asset_tag"), key: "asset_tag", width: 130, ellipsis: { tooltip: true },
    render: (r) => r.asset_tag ?? "—",
    sorter: (a, b) => cmpNatural(a.asset_tag ?? "", b.asset_tag ?? ""),
  },
  ...(["purchased_on", "warranty_until", "support_until", "expires_on"] as const).map((k) => withExportValue({
    title: t(`devices.${k}`), key: k, width: k === "purchased_on" ? 116 : 190,
    render: (r: Device) => (k === "purchased_on" ? r[k] ?? "—" : h(DueDate, { day: r[k], lifecycle: r.lifecycle, soon: k === "expires_on" ? EXPIRY_SOON_DAYS : undefined })),
    // 沒填的排最後
    sorter: (a: Device, b: Device) => (a[k] ?? "9999").localeCompare(b[k] ?? "9999"),
  }, (r: Device) => r[k] ?? "")),
  {
    title: t("devices.mgmt_address"), key: "mgmt_address", width: 170, ellipsis: { tooltip: true },
    render: (r) => r.mgmt_address ?? "—",
    sorter: (a, b) => cmpNatural(a.mgmt_address ?? "", b.mgmt_address ?? ""),
  },
  {
    // 釘在右側 + 放得下四顆（連結 IP／檢視／編輯／刪除）：欄位一多表格就橫向溢出，
    // 最後一顆會被推到可視範圍外（實機回報「刪除鈕跑出右邊」）。
    title: t("common.actions"), key: "actions", className: "col-actions",
    width: 172, fixed: "right",
    render: (r) => h(NSpace, { size: 2, wrapItem: false, wrap: false }, () => [
      ...(r.ip_match_id ? [iconAction(LinkIcon, t("devices.link_matching_ip"), () => linkMatchingIp(r), "primary")] : []),
      iconAction(EyeIcon, t("common.view"),
        () => router.push({ name: "device-detail", params: { id: r.id } })),
      iconAction(EditIcon, t("common.edit"), () => openEdit(r)),
      h(NPopconfirm, { onPositiveClick: () => del(r) }, {
        trigger: () => iconAction(DeleteIcon, t("common.delete"), () => {}, "error"),
        default: () => t("common.confirm_delete"),
      }),
    ]),
  },
]);

const DUE_COLS = ["warranty_until", "support_until", "expires_on"];
const shownKeys = computed(() => new Set([
  ...visibleKeys.value, ...(dueFilter.value ? DUE_COLS : []),
]));
const cols = computed<DataTableColumns<Device>>(() => {
  const list = orderColumns(cf.withColumns(allCols.value).filter((c: any) => c.type === "selection" || shownKeys.value.has(c.key))) as any[];
  if (!dueFilter.value) return list;
  // 用保固篩選時要看的就是日期：移到名稱旁邊，不必橫向捲動
  const rest = list.filter((c) => !DUE_COLS.includes(c.key));
  rest.splice(rest.findIndex((c) => c.key === "name") + 1, 0, ...list.filter((c) => DUE_COLS.includes(c.key)));
  return rest;
});
/** 打開幾個資產欄位就加寬幾欄，不然其他欄會被擠扁 */
const scrollX = computed(() => 1180 + ASSET_COLS.filter((k) => shownKeys.value.has(k)).length * 150);

import { useRoute } from "vue-router";
const route = useRoute();
// 頁籤跟著網址走：機櫃圖的「管理群組」帶 ?tab=groups 進來；切換時也寫回網址，重新整理還在同一頁籤
type Tab = "devices" | "groups" | "models";
const tabOf = (v: unknown): Tab => (v === "groups" || v === "models" ? v : "devices");
const tab = ref<Tab>(tabOf(route.query.tab));
watch(tab, (v) => {
  if (tabOf(route.query.tab) === v) return;
  const q = { ...route.query };
  if (v === "devices") delete q.tab; else q.tab = v;
  if (v !== "groups") delete q.group;
  void router.replace({ query: q });
});
watch(() => route.query.tab, (v) => { tab.value = tabOf(v); });
// 已經在這一頁時點通知：網址變了就跟著篩
watch(() => route.query.due, (v) => {
  if (dueOf(v) === dueFilter.value) return;
  dueFilter.value = dueOf(v);
  void refresh();
});
watch(() => route.query.model, (v) => {
  if ((v ?? null) === (modelFilter.value?.id ?? null)) return;
  void takeModel(v);
  void refresh();
});
function onDueFilter() {
  const q = { ...route.query };
  if (dueFilter.value) q.due = dueFilter.value; else delete q.due;
  void router.replace({ query: q });
  void refresh();
}
onMounted(async () => {
  void loadSubnetOptions();
  // 從別處帶關鍵字進來（例如 AI 巡檢的依據資料點裝置名稱、找不到精確裝置時的退路）——
  // 沒有這段的話，連結會把人帶到未篩選的整份清單，等於什麼都沒做。要在第一次載入**之前**設好，
  // 才會走伺服器端搜尋（以前載完才設，只在第一頁裡找）
  if (typeof route.query.q === "string" && route.query.q) filterQ.value = route.query.q;
  dueFilter.value = dueOf(route.query.due);
  void takeModel(route.query.model);
  await refresh();
  void ensureCustomersLoaded();
  // 從裝置細節頁帶 ?edit=<id> 進來 → 直接開該裝置的編輯
  const editId = route.query.edit as string | undefined;
  if (editId) {
    let r = rows.value.find((d) => d.id === editId);
    if (!r) {
      try { const { data } = await apiClient.get(`/api/v1/devices/${editId}`); r = data; } catch { /* ignore */ }
    }
    if (r) openEdit(r);
  }
});
</script>

<template>
  <n-card>
    <template #header>
      <n-space align="center" :wrap-item="false">
        <n-icon :size="22"><DevicesIcon /></n-icon>
        <span>{{ t("nav.devices") }}</span>
      </n-space>
    </template>
    <!-- 裝置群組（堆疊／HA／叢集，2026-11-05）放在第二個頁籤，跟 VLAN 頁的做法一樣 -->
    <n-tabs v-model:value="tab" type="line" data-testid="devices-tabs">
    <n-tab-pane name="devices">
      <template #tab>
        <span class="tab-label"><n-icon :size="16"><DevicesIcon /></n-icon>{{ t("device_groups.tab_devices") }}</span>
      </template>
    <n-space style="margin-bottom: 12px" align="center">
      <n-input v-model:value="filterQ" :placeholder="t('devices.search_ph')" clearable
               style="width: 220px" @update:value="onFilterInput" />

        <!-- 尺寸跟著同一列的搜尋框與按鈕走：漏寫 size 會退回元件預設，同一列就出現兩種高度 -->
        <n-select v-model:value="subnetFilter" clearable filterable
                  style="width: 220px" :options="subnetOptions"
                  :placeholder="t('devices.filter_subnet_all')"
                  @update:value="() => refresh()" />
      <n-select v-model:value="lifeFilter" clearable style="width: 160px" :options="lifeOptions" data-testid="device-life-filter"
                :placeholder="t('devices.filter_life_all')" @update:value="() => refresh()" />
      <n-select v-model:value="dueFilter" clearable style="width: 180px" :options="dueOptions" data-testid="device-due-filter"
                :placeholder="t('devices.filter_due_all')" @update:value="onDueFilter" />
      <n-tag v-if="modelFilter" closable type="success" :bordered="false" data-testid="device-model-filter" @close="clearModel">
        {{ t("devices.filter_model", { m: modelFilter.name || "…" }) }}
      </n-tag>
      <!-- 只載入一頁時要明講還有多少沒顯示，不能讓人以為這就是全部 -->
      <n-tag v-if="truncated" size="small" type="warning" :bordered="false">
        {{ t("devices.truncated", { shown: rows.length, total: totalOnServer }) }}
      </n-tag>
      <n-button @click="refresh" :loading="loading">
        <template #icon><n-icon><RefreshIcon /></n-icon></template>
        {{ t("common.refresh") }}
      </n-button>
      <ColumnPicker :all="columnPickerItems" :visible="visibleKeys"
                    @update:visible="setVisible" @reset="reset"
                    :order="order" @update:order="setOrder" />
      <ExportButton :columns="cols" :rows="rows" :fetch-all="fetchAllForExport"
                    filename="devices" :title="t('nav.devices')" />
      <n-button v-if="_authBtn.me?.is_admin" data-testid="device-import-open" @click="showImport = true">
        <template #icon><n-icon><UploadIcon /></n-icon></template>
        {{ t("device_import.open") }}
      </n-button>
      <n-button type="primary" :disabled="!_authBtn.canCreate('device')"
                :title="_authBtn.canCreate('device') ? undefined : t('errors.create_needs_write')" @click="openCreate">
        <template #icon><n-icon><PlusIcon /></n-icon></template>
        {{ t("common.create") }}
      </n-button>
    </n-space>
    <n-space v-if="checkedKeys.length" align="center" style="margin-bottom: 8px; padding: 8px 12px; background: rgba(127,127,127,0.08); border-radius: 6px;">
      <span>{{ t("common.selected_n", { n: checkedKeys.length }) }}</span>
      <n-popconfirm @positive-click="doBulkDelete">
        <template #trigger>
          <n-button type="error" size="small" :loading="bulkBusy">
            <template #icon><n-icon><DeleteIcon /></n-icon></template>
            {{ t("common.bulk_delete") }}
          </n-button>
        </template>
        {{ t("common.confirm_delete_n", { n: checkedKeys.length }) }}
      </n-popconfirm>
      <n-button size="small" data-testid="device-asset-bulk" @click="assetBulkShow = true">
        <template #icon><n-icon><ArchiveIcon /></n-icon></template>
        {{ t("devices.bulk_asset") }}
      </n-button>
      <n-button v-if="_authBtn.me?.is_admin" size="small" data-testid="device-snmp-bulk" @click="snmpBulkShow = true">
        <template #icon><n-icon><SnmpIcon /></n-icon></template>
        {{ t("snmp.bulk_button") }}
      </n-button>
      <n-button size="small" @click="checkedKeys = []">
        <template #icon><n-icon><CancelIcon /></n-icon></template>
        {{ t("common.clear_selection") }}
      </n-button>
    </n-space>
    <SnmpBulkAssign v-if="_authBtn.me?.is_admin" v-model:show="snmpBulkShow"
                    :device-ids="checkedKeys.map((k) => String(k))" @done="refresh" />
    <DeviceLifecycleBulk v-model:show="assetBulkShow" :device-ids="checkedKeys.map((k) => String(k))" @done="refresh" />
    <n-data-table
      :columns="cols"
      :data="rows"
      :loading="loading"
      :bordered="false"
      :scroll-x="scrollX"
      :pagination="pg"
      :row-key="(row: Device) => row.id"
      :checked-row-keys="checkedKeys"
      @update:checked-row-keys="(keys: DataTableRowKey[]) => checkedKeys = keys"
      :row-props="(row: Device) => ({
        style: 'cursor: pointer',
        onClick: (e: MouseEvent) => {
          const target = e.target as HTMLElement;
          if (target.closest('.n-checkbox')) return;
          router.push({ name: 'device-detail', params: { id: row.id } });
        },
      })"
    />
    </n-tab-pane>
    <n-tab-pane name="groups" display-directive="if">
      <template #tab>
        <span class="tab-label" data-testid="devices-tab-groups"><n-icon :size="16"><GroupIcon /></n-icon>{{ t("device_groups.tab_groups") }}</span>
      </template>
      <DeviceGroupsPanel />
    </n-tab-pane>
    <!-- 裝置型號：型號庫、站台的型號、替既有裝置找型號 -->
    <n-tab-pane name="models" display-directive="if">
      <template #tab>
        <span class="tab-label" data-testid="devices-tab-models"><n-icon :size="16"><ServiceIcon /></n-icon>{{ t("device_models.tab") }}</span>
      </template>
      <DeviceModelsPanel @changed="refresh" />
    </n-tab-pane>
    </n-tabs>

    <DeviceEditModal v-model:show="show" :device="editing" @saved="refresh" />
    <DeviceImportModal v-model:show="showImport" @queued="onImportQueued" />
  </n-card>
</template>

<style scoped>
.tab-label { display: inline-flex; align-items: center; gap: 6px; }
</style>
