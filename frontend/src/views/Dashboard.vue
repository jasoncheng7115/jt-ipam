<script setup lang="ts">
/**
 * Dashboard / IP 指示計
 *
 * phpIPAM 缺點：dashboard 只是堆數字。
 * jt-ipam：
 *   - IP 使用率：最多 4 個子網路各自的小圓環（自選，或自動挑使用率最高的）
 *   - 上線 / 離線 / 未知 三色指示燈
 *   - Top-N 最滿 subnet(capacity planning)
 *   - section heat：每個 section 的使用熱度條
 *   - 24h audit count
 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { usesLevels } from "@/utils/rackSlots";
import { apiClient } from "@/api/client";
import DashboardUptime from "@/components/DashboardUptime.vue";
import DashboardSubnetUsage from "@/components/DashboardSubnetUsage.vue";
import DashboardAIAudit from "@/components/DashboardAIAudit.vue";
import DashboardRacksCard from "@/components/DashboardRacksCard.vue";
import DashboardTrendSettings from "@/components/DashboardTrendSettings.vue";
import { useAuthStore } from "@/stores/auth";
import { useRouter } from "vue-router";
import { kpiTarget } from "@/utils/dashboardKpiTarget";
import {
  NCard,
  NH2,
  NSpace,
  NIcon,
  NProgress,
  NAlert,
  NSpin,
  NTag,
  NButton,
  useMessage,
} from "naive-ui";
import { getOverview, type DashboardOverview } from "@/api/dashboard";
import { listLocations, listRacks } from "@/api/basic";
import { usePinned } from "@/composables/usePinned";
import CardTitle from "@/components/CardTitle.vue";
import {
  DashboardIcon, SectionsIcon, SubnetsIcon, AddressesIcon, AuditIcon, LocationsIcon, RacksIcon, DevicesIcon, VirtualizationIcon,
  TopologyIcon, CustomersIcon, PinIcon, SettingsIcon,
} from "@/icons";
// 即時狀態卡片：用「訊號/天線」語意，與側邊選單的掃描代理同一顆
import { Antenna as LiveIcon } from "@iconoir/vue";
import { Database as CapacityIcon } from "@iconoir/vue";

const { t } = useI18n();
// AI 巡檢區的顯示條件：LLM 有啟用（跟 AI 對話小工具同一個判斷）**且**是管理員。
// 這個功能整支端點都限管理員 —— 非管理員看到區塊只會拿到 403，等於放一塊壞掉的畫面。
const aiEnabled = computed(() => {
  const me = useAuthStore().me;
  return !!me?.ai_enabled && !!me?.is_admin;
});
const router = useRouter();
const msg = useMessage();
const data = ref<DashboardOverview | null>(null);
const loading = ref(false);

async function load() {
  loading.value = true;
  try {
    data.value = await getOverview();
  } catch {
    msg.error(t("errors.network"));
  } finally {
    loading.value = false;
  }
}

const usePctColor = (pct: number): string => {
  if (pct >= 90) return "#ef4444";
  if (pct >= 75) return "#f59e0b";
  if (pct >= 50) return "#eab308";
  return "#22c55e";
};

// 即時狀態來源文字：依實際 enabled 的來源產生（後端回 status_sources）
const indicatorSourceText = computed(() => {
  const labels: Record<string, string> = {
    scanner: t("dashboard.src_scanner"), librenms: "LibreNMS",
    opnsense: t("dashboard.src_opnsense"), pfsense: t("dashboard.src_pfsense"),
  };
  const src = data.value?.status_sources ?? [];
  if (!src.length) return t("dashboard.indicator_source_none");
  return t("dashboard.indicator_source", { sources: src.map((k) => labels[k] ?? k).join(" + ") });
});

function fmtVal(v: number | string): string {
  return typeof v === "number" ? v.toLocaleString() : v;
}

// KPI 卡的視覺差異化：每張卡一個獨立 accent 色 + icon。
// 容量只算 IPv4（真實可規劃）；IPv6 位址數天文級 → 另出一張卡只顯示網段數（有 IPv6 才出現）。
const kpiTiles = computed(() => {
  const d = data.value;
  const tiles: { key: string; i18n: string; value: number | string; color: string; icon: unknown; sub?: string }[] = [
    { key: "sections",  i18n: "kpi_sections",       value: d?.sections ?? 0,        color: "#6366f1", icon: SectionsIcon },   // indigo
    { key: "subnets",   i18n: "kpi_subnets",        value: d?.subnets ?? 0,         color: "#0ea5e9", icon: SubnetsIcon },    // sky
    { key: "used",      i18n: "kpi_ips_allocated",  value: d?.used ?? 0,            color: "#22c55e", icon: AddressesIcon },  // green
    { key: "capacity",  i18n: "kpi_ipv4_capacity",  value: d?.ipv4_capacity ?? 0,   color: "#a855f7", icon: CapacityIcon },   // purple
    { key: "audit",     i18n: "kpi_audit_24h",      value: d?.audit_24h ?? 0,       color: "#f59e0b", icon: AuditIcon },      // amber
  ];
  if (d?.ipv6_subnets) {
    tiles.splice(4, 0, {
      key: "ipv6", i18n: "kpi_ipv6", color: "#8b5cf6", icon: SubnetsIcon,
      value: t("dashboard.kpi_ipv6_value", { n: d.ipv6_subnets }),
      sub: t("dashboard.kpi_ipv6_sub"),
    });
  }
  // 點卡片到對應清單（使用者 2026-10-08）；稽核頁限管理員，非管理員不可點
  const isAdmin = !!useAuthStore().me?.is_admin;
  return tiles.map((x) => ({ ...x, to: kpiTarget(x.key, isAdmin) }));
});

// ── 統計圖表（純 SVG/CSS，無圖表 lib）──
const DEVICE_TYPE_COLOR: Record<string, string> = {
  server: "#8b5cf6", switch: "#0ea5e9", router: "#6366f1", firewall: "#ef4444",
  ap: "#14b8a6", storage: "#f59e0b", ipmi: "#ec4899",
  patch_panel: "#0d9488", pdu: "#d97706", ups: "#ca8a04", workstation: "#0ea5e9", other: "#94a3b8",
};
const deviceTypes = computed(() => data.value?.device_types ?? []);
const deviceTypeMax = computed(() => Math.max(1, ...deviceTypes.value.map((d) => d.count)));
function deviceTypeColor(t: string) { return DEVICE_TYPE_COLOR[t] ?? "#94a3b8"; }

const rackUsage = computed(() => data.value?.rack_usage ?? []);

const custResources = computed(() => data.value?.customer_resources ?? []);
const custResMax = computed(() => Math.max(1, ...custResources.value.map((c) => c.subnets + c.devices + c.ips)));

// 趨勢折線：把 14 天的 audit / ip_changes 轉成 SVG polyline points
const trend = computed(() => data.value?.activity_trend ?? []);
const trendSettingsShow = ref(false);
/** 有套用排除時在圖例旁講明，免得以為數字是全部 */
const trendFilterText = computed(() => {
  const f = data.value?.activity_trend_filter;
  if (!f?.active) return "";
  const parts: string[] = [];
  if (f.excluded_subnets) parts.push(t("dashboard.trend_tag_subnets", { n: f.excluded_subnets }));
  if (f.exclude_dhcp) parts.push(t("dashboard.trend_tag_dhcp"));
  if (f.event_groups) parts.push(t("dashboard.trend_tag_groups", { n: f.event_groups.length }));
  return t("dashboard.trend_tag", { what: parts.join(t("dashboard.trend_tag_sep")) });
});
const trendMax = computed(() => Math.max(1, ...trend.value.flatMap((p) => [p.audit, p.ip_changes])));
const TREND_W = 320, TREND_H = 90, TREND_PAD = 4;
function trendPoints(key: "audit" | "ip_changes"): string {
  const n = trend.value.length;
  if (n < 2) return "";
  const innerW = TREND_W - TREND_PAD * 2, innerH = TREND_H - TREND_PAD * 2;
  return trend.value.map((p, i) => {
    const x = TREND_PAD + (i / (n - 1)) * innerW;
    const y = TREND_PAD + innerH - (p[key] / trendMax.value) * innerH;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
}
const trendTotals = computed(() => ({
  audit: trend.value.reduce((a, p) => a + p.audit, 0),
  ip: trend.value.reduce((a, p) => a + p.ip_changes, 0),
}));
// 座標換算（SVG user units）
function trendX(i: number): number {
  const n = trend.value.length;
  return n < 2 ? TREND_PAD : TREND_PAD + (i / (n - 1)) * (TREND_W - TREND_PAD * 2);
}
function trendY(v: number): number {
  const innerH = TREND_H - TREND_PAD * 2;
  return TREND_PAD + innerH - (v / trendMax.value) * innerH;
}
// hover：游標對應到最近的資料點
const trendHover = ref<number | null>(null);
const trendTip = ref<{ x: number; y: number }>({ x: 0, y: 0 });
function onTrendMove(e: MouseEvent) {
  const n = trend.value.length;
  if (n < 1) return;
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
  const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
  trendHover.value = Math.round(ratio * (n - 1));
  trendTip.value = { x: e.clientX - rect.left, y: e.clientY - rect.top };
}
function onTrendLeave() { trendHover.value = null; }
const trendHoverPt = computed(() => trendHover.value != null ? trend.value[trendHover.value] : null);

// ── 上下關係鏈：機房 → 機櫃 → 裝置 → IP 位址 → 子網路 → 區段 ──
// 每層放本系統該層物件總數；即使是 0 也照列，讓人看出完整層級與關聯。
// 虛擬化拆成 PVE 與 VMware 兩頁之後，這個節點的目的地不能再寫死。
// 實機回報：客戶只有 vCenter，點下 169 卻被送到 PVE 那一頁看到 0 筆，
// 於是以為 VM 沒有進來。改成依實際設定了哪個平台決定；兩個都有就先去 PVE，
// 那一頁會顯示「另有 N 台在 VMware」並附連結。
const intg = ref<Record<string, boolean>>({});
onMounted(async () => {
  try {
    const { data: p } = await apiClient.get("/api/v1/system/integration-presence");
    intg.value = p;
  } catch { /* 讀不到就用預設路由，交給頁面上的提示引導 */ }
});
// 兩個平台都在用時**不跳頁**：這個數字是兩邊的合計，送去任何一頁都只顯示一半，
// 看起來像資料少了。只有一邊時才有唯一正確的目的地。
const virtRoute = computed<string | null>(() => {
  const on = [["virt", !!intg.value.proxmox], ["virt_vmware", !!intg.value.esxi],
              ["virt_hyperv", !!intg.value.hyperv], ["virt_openstack", !!intg.value.openstack]].filter(([, v]) => v).map(([k]) => k as string);
  if (on.length > 1) return null;
  return on[0] ?? "virt";
});

const hierLayers = computed(() => [
  { key: "locations", label: "nav.locations",     icon: LocationsIcon,      value: data.value?.locations ?? 0, route: "locations", color: "#0ea5e9" },
  { key: "racks",     label: "nav.racks",         icon: RacksIcon,          value: data.value?.racks ?? 0,     route: "racks",     color: "#6366f1" },
  { key: "devices",   label: "nav.devices",       icon: DevicesIcon,        value: data.value?.devices ?? 0,   route: "devices",   color: "#8b5cf6" },
  { key: "vms",       label: "nav.virtualization", icon: VirtualizationIcon, value: data.value?.vms ?? 0,       route: virtRoute.value, color: "#ec4899" },
  { key: "addresses", label: "nav.addresses",     icon: AddressesIcon,      value: data.value?.addresses ?? 0, route: "addresses", color: "#18a058" },
  { key: "subnets",   label: "nav.subnets",       icon: SubnetsIcon,        value: data.value?.subnets ?? 0,   route: "subnets",   color: "#f59e0b" },
  { key: "sections",  label: "nav.sections",      icon: SectionsIcon,       value: data.value?.sections ?? 0,  route: "sections",  color: "#ef4444" },
]);

const statusTotal = computed(() => {
  const s = data.value?.status;
  if (!s) return 0;
  return s.online + s.stale + s.offline + s.unknown;
});
type LiveKind = "online" | "stale" | "offline" | "unknown";
const LIVE_DOT: Record<LiveKind, string> = { online: "dot-on", stale: "dot-stale", offline: "dot-off", unknown: "dot-unknown" };
const statusRows = computed(() => (Object.keys(LIVE_DOT) as LiveKind[]).map((kind) => ({
  kind, dot: LIVE_DOT[kind], label: t(`dashboard.status_${kind}`), hint: t(`dashboard.live_hint_${kind}`),
  count: data.value?.status[kind] ?? 0,
})));
function openLive(kind: LiveKind) {
  router.push({ name: "addresses", query: { live: kind } }).catch(() => {});
}

function go(name: string, params?: Record<string, string>) {
  router.push({ name, params }).catch(() => {});
}
/** 帶著機櫃 id 跳去機櫃頁並直接選到它 —— 只跳頁面會停在預設機櫃，等於沒帶到。 */
function goRack(id: string) {
  router.push({ name: "racks", query: { rack: id } }).catch(() => {});
}

// 區段熱度：使用率 → 顏色（與 n-progress status 對齊）
function heatColor(p: number): string {
  return p >= 90 ? "#d03050" : p >= 75 ? "#f0a020" : "#18a058";
}

// ── 常用機房 / 常用機櫃（localStorage 釘選）──
const locPin = usePinned("locations");
const rackPin = usePinned("racks");
const allLocations = ref<{ id: string; name: string; rack_count: number; device_count: number }[]>([]);
const allRacks = ref<{ id: string; name: string; location_id: string | null }[]>([]);
const pinnedLocations = computed(() => allLocations.value.filter((l) => locPin.isPinned(l.id)));
const pinnedRacks = computed(() => allRacks.value.filter((r) => rackPin.isPinned(r.id)));
// 釘選機房裡裝置數最大值 → 給橫條圖當基準
const maxLocDevices = computed(() => Math.max(1, ...pinnedLocations.value.map((l) => l.device_count)));
// 機櫃數 / 裝置數 各自取最寬位數，讓兩欄數字跨列上下對齊
const locRackDigits = computed(() => Math.max(1, ...pinnedLocations.value.map((l) => String(l.rack_count ?? 0).length)));
const locDevDigits = computed(() => Math.max(1, ...pinnedLocations.value.map((l) => String(l.device_count ?? 0).length)));
async function loadPins() {
  try {
    const [l, r] = await Promise.all([listLocations(), listRacks()]);
    allLocations.value = l.items.map((x: any) => ({
      id: x.id, name: x.name, rack_count: x.rack_count ?? 0, device_count: x.device_count ?? 0,
    }));
    allRacks.value = r.items.map((x: any) => ({ id: x.id, name: x.name, location_id: x.location_id }));
  } catch { /* silent */ }
}
function locName(id: string | null): string {
  return allLocations.value.find((l) => l.id === id)?.name ?? "—";
}

onMounted(() => { void load(); void loadPins(); });
</script>

<template>
  <n-spin :show="loading">
    <n-space v-if="data" vertical :size="16">
      <n-space align="center" :wrap-item="false" style="margin-bottom: 4px">
        <n-icon :size="24"><DashboardIcon /></n-icon>
        <n-h2 style="margin: 0">{{ t("dashboard.title") }}</n-h2>
      </n-space>
      <!-- KPI 列：每張卡有獨立 accent 色 + icon -->
      <div class="kpi-row">
        <n-card
          v-for="k in kpiTiles"
          :key="k.key"
          size="small"
          class="kpi-card"
          :class="{ 'kpi-card--link': !!k.to }"
          :style="{ '--accent': k.color }"
          :role="k.to ? 'link' : undefined"
          :tabindex="k.to ? 0 : undefined"
          :data-testid="`kpi-${k.key}`"
          @click="k.to && router.push(k.to).catch(() => {})"
          @keydown.enter="k.to && router.push(k.to).catch(() => {})"
          :content-style="{ padding: '12px 16px', display: 'flex', alignItems: 'center', gap: '12px' }"
        >
          <div class="kpi-icon">
            <n-icon :size="22" :color="k.color"><component :is="k.icon" /></n-icon>
          </div>
          <div class="kpi-body">
            <div class="kpi-label">{{ t(`dashboard.${k.i18n}`) }}</div>
            <div class="kpi-value">{{ fmtVal(k.value) }}</div>
            <div v-if="k.sub" class="kpi-sub">{{ k.sub }}</div>
          </div>
        </n-card>
      </div>

      <!-- 關係圖（上下層物件）：機房→機櫃→裝置→虛擬機→IP→子網路→區段，每層放本系統總數。
           每一層都列出（即使 0），讓人看出完整層級與上下關聯。 -->
      <n-card size="small" class="hier-card">
        <template #header>
          <CardTitle :icon="TopologyIcon" :text="t('dashboard.hierarchy_title')" />
        </template>
        <div class="hier-chain">
          <div v-for="(layer, i) in hierLayers" :key="layer.key" class="hier-seg">
            <span v-if="i > 0" class="hier-arrow">→</span>
            <div class="hier-node" :class="{ 'hier-node--static': !layer.route }"
                 :title="t(layer.label)" @click="layer.route && go(layer.route)">
              <div class="hier-top">
                <span class="hier-badge" :style="{ background: layer.color + '1f', color: layer.color }">
                  <n-icon :size="15"><component :is="layer.icon" /></n-icon>
                </span>
                <span class="hier-label">{{ t(layer.label) }}</span>
              </div>
              <div class="hier-count">{{ layer.value.toLocaleString() }}</div>
            </div>
          </div>
        </div>
      </n-card>

      <!-- 存活狀況追蹤：使用者自選 IP（上限 30），佔整列全寬 -->
      <DashboardUptime />

      <div class="row-2col">
        <!-- IP 使用率：最多 4 個子網路各自的小圓環（使用者自選或自動挑最高的 4 個；客戶 2026-10-23）。
             以前是全部加總的一個圓環，只要有一個 /8 就永遠接近 0%，網段一多就沒有用途 -->
        <DashboardSubnetUsage class="row-card" />

        <!-- 狀態指示燈。跟左邊 IP 使用率同一列、會被拉成一樣高：內容要填滿卡片（三列平均分布、進度條與來源
             說明在底部），不然下面空一大片（使用者 2026-11-05） -->
        <n-card class="row-card indicator-card">
          <template #header>
            <CardTitle :icon="LiveIcon" :text="t('dashboard.card_indicator')" />
          </template>
          <div class="indicator-body">
            <div class="indicator-rows">
              <!-- 數字跟 IP 位址清單的燈號同一套規則；點進去就是那幾筆（客戶 2026-12-26：找不到「未知」是哪一個） -->
              <button v-for="r in statusRows" :key="r.kind" type="button" class="indicator-row" :title="r.hint"
                      :data-testid="`dash-live-${r.kind}`" @click="openLive(r.kind)">
                <span class="dot" :class="r.dot"></span>
                <span class="indicator-label">{{ r.label }}</span>
                <span class="indicator-value">{{ r.count }}</span>
              </button>
            </div>
            <div class="indicator-foot">
              <n-progress
                v-if="statusTotal > 0"
                :percentage="(data.status.online / statusTotal) * 100"
                :show-indicator="false"
                status="success"
                type="line"
              />
              <p style="font-size: 12px; opacity: 0.7; margin: 0">
                {{ indicatorSourceText }}
              </p>
            </div>
          </div>
        </n-card>
      </div>

      <!-- 統計圖表 2×2 -->
      <div class="chart-grid">
        <!-- 裝置類型分布 -->
        <n-card size="small">
          <template #header>
            <CardTitle :icon="DevicesIcon" :text="t('dashboard.chart_device_types')" />
          </template>
          <div v-if="!deviceTypes.length" class="chart-empty">{{ t("common.no_data") }}</div>
          <div v-else class="hbars">
            <div v-for="d in deviceTypes" :key="d.type" class="hbar-row" @click="go('devices')">
              <span class="hbar-label">{{ t(`devices.type_${d.type}`) }}</span>
              <div class="hbar-track">
                <div class="hbar-fill" :style="{ width: (d.count / deviceTypeMax * 100) + '%', background: deviceTypeColor(d.type) }"></div>
              </div>
              <span class="hbar-val">{{ d.count }}</span>
            </div>
          </div>
        </n-card>

        <!-- 機櫃 U 使用率 -->
        <n-card size="small">
          <template #header>
            <CardTitle :icon="RacksIcon" :text="t('dashboard.chart_rack_usage')" />
          </template>
          <div v-if="!rackUsage.length" class="chart-empty">{{ t("common.no_data") }}</div>
          <div v-else class="hbars">
            <div v-for="r in rackUsage" :key="r.rack_id" class="hbar-row" @click="goRack(r.rack_id)">
              <span class="hbar-label">{{ r.name }}</span>
              <div class="hbar-track">
                <div class="hbar-fill" :style="{ width: r.pct + '%', background: usePctColor(r.pct) }"></div>
              </div>
              <!-- 層架的列是「層」不是 U：單位跟著每一列的型態走 -->
              <span class="hbar-val">{{ r.used_u }}/{{ usesLevels(r.kind)
                ? t("racks.rows_levels", { n: r.total_u }) : r.total_u + "U" }}</span>
            </div>
          </div>
        </n-card>

        <!-- 各單位資源占比 -->
        <n-card size="small">
          <template #header>
            <CardTitle :icon="CustomersIcon" :text="t('dashboard.chart_customer_res')" />
          </template>
          <div v-if="!custResources.length" class="chart-empty">{{ t("common.no_data") }}</div>
          <div v-else>
            <div class="chart-legend">
              <span><i style="background:#0ea5e9"></i>{{ t("nav.subnets") }}</span>
              <span><i style="background:#8b5cf6"></i>{{ t("nav.devices") }}</span>
              <span><i style="background:#22c55e"></i>IP</span>
            </div>
            <div class="hbars">
              <div v-for="c in custResources" :key="c.customer_id ?? c.label" class="hbar-row" @click="go('customers')">
                <span class="hbar-label">{{ c.label }}</span>
                <div class="hbar-track stack">
                  <div :style="{ width: (c.subnets / custResMax * 100) + '%', background: '#0ea5e9' }" :title="`${t('nav.subnets')}: ${c.subnets}`"></div>
                  <div :style="{ width: (c.devices / custResMax * 100) + '%', background: '#8b5cf6' }" :title="`${t('nav.devices')}: ${c.devices}`"></div>
                  <div :style="{ width: (c.ips / custResMax * 100) + '%', background: '#22c55e' }" :title="`IP: ${c.ips}`"></div>
                </div>
                <span class="hbar-val">{{ c.subnets + c.devices + c.ips }}</span>
              </div>
            </div>
          </div>
        </n-card>

        <!-- 近 14 日 稽核 / IP 異動 趨勢 -->
        <n-card size="small">
          <template #header>
            <CardTitle :icon="AuditIcon" :text="t('dashboard.chart_activity_trend')" />
          </template>
          <!-- 控制列放在內文最上方（卡片標題列只放標題）：設定可排除子網路／DHCP 範圍／異動類型 -->
          <div class="trend-head">
            <div class="chart-legend" style="margin-bottom: 0">
              <span><i style="background:#f59e0b"></i>{{ t("dashboard.chart_audit_events") }} · {{ trendTotals.audit }}</span>
              <span><i style="background:#0ea5e9"></i>{{ t("nav.ip_changes") }} · {{ trendTotals.ip }}</span>
              <n-tag v-if="trendFilterText" size="tiny" type="info" :bordered="true" data-testid="trend-filter-tag">
                {{ trendFilterText }}
              </n-tag>
            </div>
            <n-button size="small" data-testid="trend-settings-open" @click="trendSettingsShow = true">
              <template #icon><n-icon><SettingsIcon /></n-icon></template>
              {{ t("dashboard.trend_settings") }}
            </n-button>
          </div>
          <div class="trend-wrap" @mousemove="onTrendMove" @mouseleave="onTrendLeave">
            <svg class="trend-svg" :viewBox="`0 0 ${TREND_W} ${TREND_H}`" preserveAspectRatio="none">
              <polyline :points="trendPoints('audit')" fill="none" stroke="#f59e0b" stroke-width="2" stroke-linejoin="round" />
              <polyline :points="trendPoints('ip_changes')" fill="none" stroke="#0ea5e9" stroke-width="2" stroke-linejoin="round" />
              <template v-if="trendHover != null && trendHoverPt">
                <line :x1="trendX(trendHover)" :x2="trendX(trendHover)" :y1="TREND_PAD" :y2="TREND_H - TREND_PAD"
                      stroke="rgba(127,127,127,0.5)" stroke-width="1" stroke-dasharray="2 2" />
                <circle :cx="trendX(trendHover)" :cy="trendY(trendHoverPt.audit)" r="3" fill="#f59e0b" />
                <circle :cx="trendX(trendHover)" :cy="trendY(trendHoverPt.ip_changes)" r="3" fill="#0ea5e9" />
              </template>
            </svg>
            <div v-if="trendHover != null && trendHoverPt" class="trend-tip"
                 :style="{ left: Math.min(trendTip.x + 10, 240) + 'px', top: '2px' }">
              <div class="tt-day">{{ trendHoverPt.day }}</div>
              <div><i style="background:#f59e0b"></i>{{ t("dashboard.chart_audit_events") }} {{ trendHoverPt.audit }}</div>
              <div><i style="background:#0ea5e9"></i>{{ t("nav.ip_changes") }} {{ trendHoverPt.ip_changes }}</div>
            </div>
          </div>
          <div class="trend-axis"><span>{{ trend[0]?.day?.slice(5) }}</span><span>{{ trend[trend.length - 1]?.day?.slice(5) }}</span></div>
        </n-card>
        <DashboardTrendSettings v-model:show="trendSettingsShow" @saved="load" />
      </div>

      <!-- Pinned subnets(使用者釘選) -->
      <n-card v-if="data.pinned_subnets?.length" >
        <template #header>
          <CardTitle :icon="PinIcon" :text="t('dashboard.pinned_subnets')" />
        </template>
        <n-space vertical :size="8">
          <div
            v-for="row in data.pinned_subnets"
            :key="row.subnet_id"
            class="row-line"
            @click="go('subnet-detail', { id: row.subnet_id })"
          >
            <div class="row-cust">
              <n-tag v-if="row.customer_label" size="tiny" type="info" bordered>{{ row.customer_label }}</n-tag>
              <n-tag v-else size="tiny" bordered>—</n-tag>
            </div>
            <div class="row-cidr">{{ row.cidr }}</div>
            <div class="row-bar">
              <n-progress
                type="line"
                :percentage="row.used_pct"
                :status="row.used_pct >= 90 ? 'error' : row.used_pct >= 75 ? 'warning' : 'success'"
              />
            </div>
            <div class="row-num">{{ row.used }} / {{ row.total }}</div>
          </div>
        </n-space>
      </n-card>

      <!-- 常用機房 / 地點 -->
      <n-card v-if="pinnedLocations.length" >
        <template #header>
          <CardTitle :icon="PinIcon" :text="t('dashboard.pinned_locations')" />
        </template>
        <n-space vertical :size="8">
          <div v-for="l in pinnedLocations" :key="l.id" class="loc-row" @click="go('locations')">
            <n-icon :size="16" style="opacity:.6;flex:0 0 auto"><LocationsIcon /></n-icon>
            <span class="loc-name">{{ l.name }}</span>
            <!-- 中間橫式分布條（仿常用子網路），裝置數相對長度 -->
            <div class="loc-bar">
              <div class="loc-bar__fill" :style="{ width: (l.device_count / maxLocDevices * 100) + '%' }"></div>
            </div>
            <span class="loc-counts">
              <span class="loc-metric"><n-icon :size="13"><RacksIcon /></n-icon><span class="loc-num" :style="{ minWidth: locRackDigits + 'ch' }">{{ l.rack_count }}</span></span>
              <span class="loc-metric"><n-icon :size="13"><DevicesIcon /></n-icon><span class="loc-num" :style="{ minWidth: locDevDigits + 'ch' }">{{ l.device_count }}</span></span>
            </span>
          </div>
        </n-space>
      </n-card>

      <!-- 常用機櫃 -->
      <n-card v-if="pinnedRacks.length" >
        <template #header>
          <CardTitle :icon="PinIcon" :text="t('dashboard.pinned_racks')" />
        </template>
        <n-space vertical :size="6">
          <div v-for="r in pinnedRacks" :key="r.id" class="row-line" @click="goRack(r.id)">
            <n-icon :size="16" style="opacity:.6"><RacksIcon /></n-icon>
            <span style="margin-left:8px">{{ r.name }}</span>
            <span style="margin-left:auto; opacity:.55; font-size:12px">{{ locName(r.location_id) }}</span>
          </div>
        </n-space>
      </n-card>

      <!-- Top fullest subnets -->
      <n-card>
        <template #header>
          <CardTitle :icon="SubnetsIcon" :text="t('dashboard.card_top_full')" />
        </template>
        <n-space vertical :size="8">
          <div
            v-for="row in data.top_full_subnets"
            :key="row.subnet_id"
            class="row-line"
            @click="go('subnet-detail', { id: row.subnet_id })"
          >
            <div class="row-cust">
              <n-tag v-if="row.customer_label" size="tiny" type="info" bordered>{{ row.customer_label }}</n-tag>
              <n-tag v-else size="tiny" bordered>—</n-tag>
            </div>
            <div class="row-cidr">{{ row.cidr }}</div>
            <div class="row-bar">
              <n-progress
                type="line"
                :percentage="row.used_pct"
                :status="row.used_pct >= 90 ? 'error' : row.used_pct >= 75 ? 'warning' : 'success'"
              />
            </div>
            <div class="row-num">{{ row.used }} / {{ row.total }}</div>
          </div>
          <n-alert v-if="!data.top_full_subnets.length" type="info" size="small">
            {{ t("dashboard.no_subnet_data") }}
          </n-alert>
        </n-space>
      </n-card>

      <!-- Section heat：以「平均子網路使用率」為熱度（避免單一大網段把整體拉到 0），
           並列出各子網路使用率分布，讓卡片資訊更充實 -->
      <n-card>
        <template #header>
          <CardTitle :icon="SectionsIcon" :text="t('dashboard.card_section_heat')" />
        </template>
        <n-space vertical :size="16">
          <div
            v-for="row in data.section_heat"
            :key="row.section_id"
            class="heat-block"
          >
            <div class="heat-head">
              <span class="heat-name">
                <n-icon :component="SectionsIcon" class="heat-ic" />{{ row.name }}
              </span>
              <span class="heat-pct" :style="{ color: heatColor(row.avg_subnet_pct) }">
                {{ row.avg_subnet_pct }}%
              </span>
            </div>
            <n-progress
              type="line"
              :percentage="row.avg_subnet_pct"
              :show-indicator="false"
              :height="10"
              :status="row.avg_subnet_pct >= 90 ? 'error' : row.avg_subnet_pct >= 75 ? 'warning' : 'success'"
            />
            <div class="heat-foot">
              <span class="heat-tags">
                <span v-if="row.bands.full" class="band-tag band-full">{{ t("dashboard.heat_band_full") }} {{ row.bands.full }}</span>
                <span v-if="row.bands.high" class="band-tag band-high">{{ t("dashboard.heat_band_high") }} {{ row.bands.high }}</span>
                <span v-if="row.bands.mid" class="band-tag band-mid">{{ t("dashboard.heat_band_mid") }} {{ row.bands.mid }}</span>
                <span v-if="row.bands.low" class="band-tag band-low">{{ t("dashboard.heat_band_low") }} {{ row.bands.low }}</span>
              </span>
              <span class="heat-meta">
                {{ t("dashboard.heat_subnets_n", { n: row.subnet_count }) }}
                · {{ t("dashboard.heat_used_n", { n: row.used }) }} / {{ row.total_hosts }}
              </span>
            </div>
          </div>
        </n-space>
      </n-card>

      <!-- AI 巡檢摘要放最後：它是推測，不該排在實際資料前面。
           LLM 沒啟用就整塊不顯示（跟 AI 對話小工具同一個判斷）；
           無全域讀取權限者拿到 403 → 元件自行不顯示。 -->
      <DashboardAIAudit v-if="aiEnabled" />

      <!-- 機櫃：放最下面（使用者要求），可設定看哪個機房或挑哪幾個機櫃 -->
      <DashboardRacksCard :locations="allLocations" :racks="allRacks" />
    </n-space>
  </n-spin>
</template>

<style scoped>
/* IP 指示計：卡片內容撐滿整張卡（同列的 IP 使用率比較高時不留空白） */
.indicator-card { display: flex; flex-direction: column; }
.indicator-card :deep(.n-card-content) { flex: 1; display: flex; flex-direction: column; }
.indicator-body { flex: 1; display: flex; flex-direction: column; gap: 16px; }
.indicator-rows { flex: 1; display: flex; flex-direction: column; justify-content: space-around; gap: 4px; }
.indicator-foot { display: flex; flex-direction: column; gap: 10px; }
/* widget 標題列：加品牌色 tint 的標籤背景條（KPI 卡無 header，不受影響） */
:deep(.n-card > .n-card-header) {
  /* 中性灰底標題列：沉穩、有高級感，與頁面背景明顯區隔 */
  background: rgba(100, 116, 139, 0.10);
  border-radius: 10px 10px 0 0;
  padding-top: 12px;
  padding-bottom: 12px;
  /* 關鍵：標題列與下方內容之間留白（用 margin，不會被各卡的 content-style 內距覆蓋） */
  margin-bottom: 14px;
}
:deep(.n-card > .n-card-header .n-card-header__main) { font-weight: 600; }

/* ── 關係圖（上下層物件）── */
.hier-card { margin-bottom: 16px; }
/* 統計圖表 */
.chart-grid {
  display: grid; gap: 12px; margin-bottom: 16px;
  grid-template-columns: repeat(2, 1fr);
}
@media (max-width: 880px) { .chart-grid { grid-template-columns: 1fr; } }
.chart-empty { text-align: center; opacity: 0.5; font-size: 13px; padding: 20px 0; }
.hbars { display: flex; flex-direction: column; gap: 7px; }
.hbar-row { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.hbar-row:hover .hbar-track { filter: brightness(1.05); }
.hbar-label { flex: 0 0 96px; max-width: 96px; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hbar-label.mono { font-family: monospace; }
.hbar-track { flex: 1 1 auto; height: 12px; border-radius: 6px; background: rgba(127,127,127,0.14); overflow: hidden; }
.hbar-track.stack { display: flex; }
.hbar-track.stack > div { height: 100%; }
.hbar-fill { height: 100%; border-radius: 6px; transition: width .3s; }
.hbar-val { flex: 0 0 auto; min-width: 40px; text-align: right; font-size: 12px; font-variant-numeric: tabular-nums; opacity: 0.75; }
.trend-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 8px; flex-wrap: wrap; }
.chart-legend { display: flex; gap: 14px; font-size: 12px; opacity: 0.7; margin-bottom: 8px; flex-wrap: wrap; }
.chart-legend span { display: inline-flex; align-items: center; }
.chart-legend i { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 5px; flex: none; }
.trend-wrap { position: relative; }
.trend-svg { width: 100%; height: 90px; display: block; }
.trend-tip {
  position: absolute; pointer-events: none; z-index: 2;
  background: var(--n-color, #fff); border: 1px solid var(--n-border-color, rgba(127,127,127,0.25));
  border-radius: 6px; padding: 5px 8px; font-size: 11px; line-height: 1.5;
  box-shadow: 0 2px 8px rgba(0,0,0,0.12); white-space: nowrap;
}
.trend-tip .tt-day { font-weight: 600; margin-bottom: 2px; }
.trend-tip i { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 4px; vertical-align: middle; }
.trend-axis { display: flex; justify-content: space-between; font-size: 11px; opacity: 0.5; font-variant-numeric: tabular-nums; }
.hier-chain {
  display: flex;
  align-items: stretch;
  flex-wrap: wrap;
  gap: 6px;
  row-gap: 10px;
}
/* 箭頭與它後面那一格是一個整體。原本兩者是兄弟節點，換行時箭頭會留在上一列尾端
   指著空白處；而且落單的那一格會被 `flex: 1 1 0` 拉成整列寬（實測 974px）。 */
.hier-seg {
  display: flex;
  align-items: stretch;
  gap: 6px;
  flex: 1 1 auto;
  min-width: 0;
  max-width: 260px;     /* 換行後落單的一格不會被拉到整列寬 */
}
.hier-node {
  flex: 1 1 auto;
  min-width: 88px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px 14px;
  border: 1px solid rgba(127, 127, 127, 0.2);
  border-radius: 10px;
  /* 不用 var(--n-card-color)（scoped 取不到 → 深色模式變白底）；用半透明中性色兩種主題皆相容 */
  background: rgba(127, 127, 127, 0.07);
  cursor: pointer;
  transition: transform .12s, box-shadow .12s;
}
.hier-node:hover { transform: translateY(-2px); box-shadow: 0 4px 14px rgba(0, 0, 0, 0.08); }
/* 沒有唯一目的地的節點（例如同時用了兩套虛擬化）→ 不要看起來可以點。
   規則要寫在 .hier-node 之後：同樣是單一 class 選擇器，後面的才蓋得過去。 */
.hier-node--static { cursor: default; }
.hier-node--static:hover { transform: none; box-shadow: none; }
.hier-top { display: flex; align-items: center; gap: 7px; min-width: 0; }
.hier-badge {
  width: 26px; height: 26px; border-radius: 7px; flex: 0 0 auto;
  display: inline-flex; align-items: center; justify-content: center;
}
.hier-label {
  font-size: 12px; color: var(--n-text-color-3, #8a8a8a);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.hier-count { font-size: 24px; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1; }

/* 常用機房：單行 — 名稱 | 中間橫式分布條 | 機櫃/裝置數（仿常用子網路） */
.loc-row {
  cursor: pointer; padding: 4px 8px; border-radius: 6px; transition: background .15s;
  display: flex; align-items: center; gap: 8px;
}
.loc-row:hover { background: rgba(127, 127, 127, 0.08); }
.loc-name { font-weight: 500; flex: 0 0 132px; max-width: 132px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.loc-counts {
  flex: 0 0 auto; justify-content: flex-end;
  display: inline-flex; align-items: center; gap: 12px;
  font-size: 12px; opacity: 0.7; font-variant-numeric: tabular-nums;
}
.loc-metric { display: inline-flex; align-items: center; gap: 3px; }
.loc-num { text-align: right; font-variant-numeric: tabular-nums; }
.loc-bar {
  flex: 1 1 auto; height: 6px; border-radius: 3px;
  background: rgba(127, 127, 127, 0.15); overflow: hidden;
}
.loc-bar__fill {
  height: 100%; border-radius: 3px;
  background: linear-gradient(90deg, #18a058, #36ad6a);
  transition: width .3s;
}
.hier-arrow {
  display: flex; align-items: center;
  color: var(--n-text-color-3, #999); font-size: 16px; user-select: none;
}

.kpi-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}
/* KPI 卡用 n-card，與下方卡片同一表面樣式；只保留 icon／數值的 accent 色 */
.kpi-card {
  transition: transform 0.12s ease, box-shadow 0.12s ease;
}
/* 只有點得下去的卡片才有浮起與手形游標（不能點的看起來也要像不能點） */
.kpi-card--link { cursor: pointer; }
.kpi-card--link:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
}
.kpi-card--link:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.kpi-icon {
  width: 44px;
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: color-mix(in srgb, var(--accent) 14%, transparent);
  flex-shrink: 0;
}
.kpi-body {
  flex: 1;
  min-width: 0;
}
.kpi-label {
  font-size: 12px;
  opacity: 0.75;
  margin-bottom: 4px;
}
.kpi-value {
  font-size: 24px;
  font-weight: 700;
  line-height: 1.1;
  color: var(--accent);
}
.kpi-sub {
  font-size: 11px;
  opacity: 0.6;
  margin-top: 2px;
}
.row-2col {
  display: grid;
  grid-template-columns: minmax(0, 3fr) minmax(300px, 2fr);
  gap: 16px;
  align-items: stretch;
}
.row-2col > .row-card {
  height: 100%;
}
@media (max-width: 960px) {
  .row-2col {
    grid-template-columns: 1fr;
  }
}
.indicator-row {
  display: flex;
  align-items: center;
  gap: 12px;
  /* 是按鈕（點進去列出那些 IP），外觀維持一列文字 */
  width: calc(100% + 16px);
  margin: 0 -8px;
  padding: 6px 8px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: background .15s;
}
.indicator-row:hover, .indicator-row:focus-visible { background: rgba(127, 127, 127, 0.14); }
.indicator-row:focus-visible { outline: 2px solid var(--primary-color, #18a058); outline-offset: -2px; }
.dot {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  display: inline-block;
  box-shadow: 0 0 8px currentColor;
}
.dot-on {
  background: #22c55e;
  color: rgba(34, 197, 94, 0.5);
}
.dot-stale {
  background: #f59e0b;
  color: rgba(245, 158, 11, 0.5);
}
.dot-off {
  background: #ef4444;
  color: rgba(239, 68, 68, 0.5);
}
.dot-unknown {
  background: #9ca3af;
  color: rgba(156, 163, 175, 0.4);
}
.indicator-label {
  flex: 1;
  font-size: 14px;
}
.indicator-value {
  font-size: 18px;
  font-weight: 600;
  font-family: monospace;
}
/* 區段熱度 block：標題 + 平均使用率條 + 子網路分布 / 摘要 */
.heat-block {
  padding: 10px 12px;
  border: 1px solid rgba(127, 127, 127, 0.16);
  border-radius: 8px;
  background: rgba(127, 127, 127, 0.03);
}
.heat-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.heat-name {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  font-size: 14px;
}
.heat-ic { font-size: 16px; opacity: 0.7; }
.heat-pct { font-weight: 700; font-size: 15px; font-variant-numeric: tabular-nums; }
.heat-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.heat-tags { display: inline-flex; flex-wrap: wrap; gap: 6px; }
.band-tag {
  font-size: 12px;
  line-height: 1;
  padding: 4px 8px;
  border-radius: 999px;
  font-variant-numeric: tabular-nums;
}
.band-full { background: rgba(208, 48, 80, 0.14); color: #d03050; }
.band-high { background: rgba(240, 160, 32, 0.16); color: #c47d0a; }
.band-mid  { background: rgba(32, 128, 240, 0.14); color: #2080f0; }
.band-low  { background: rgba(24, 160, 88, 0.14); color: #18a058; }
.heat-meta { font-size: 12.5px; opacity: 0.7; font-variant-numeric: tabular-nums; margin-left: auto; }
.row-line {
  display: grid;
  grid-template-columns: 140px 160px 1fr 120px;
  gap: 12px;
  align-items: center;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 4px;
  transition: background 0.15s;
}
.row-line:hover {
  background: rgba(127, 127, 127, 0.08);
}
.row-cust {
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.row-cidr {
  font-family: monospace;
  font-size: 13px;
}
.row-num {
  text-align: right;
  font-family: monospace;
  font-size: 12px;
  opacity: 0.85;
}

/* 手機：固定四欄網格(140 160 1fr 120 ≈ 456px)會比窄卡片寬 → 右側 CIDR/數量
   被推出畫面外。改 flex 換行：單位+CIDR 一行、使用率長條獨佔一行、數量靠右。
   對只有 icon+名稱的「常用機房/機櫃」列也安全（無 bar/num，就單純並排）。 */
@media (max-width: 640px) {
  .row-line {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    column-gap: 8px;
    row-gap: 4px;
  }
  .row-line > * { min-width: 0; }
  .row-cust { flex: 0 1 auto; overflow: hidden; }
  .row-cidr { flex: 1 1 auto; }
  .row-bar  { flex: 1 1 100%; }
  .row-num  { flex: 0 0 auto; margin-left: auto; }
}
</style>
