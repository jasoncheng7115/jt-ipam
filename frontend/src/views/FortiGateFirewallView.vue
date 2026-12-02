<script setup lang="ts">
/**
 * FortiGate 防火牆檢視（唯讀）：政策 / 位址物件，可依 VDOM 篩選。
 * 資料由 FortiGate 整合同步進來；本頁不呼叫 FortiGate、也不修改任何設定。
 */
import { computed, h, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import {
  NCard, NDataTable, NSpace, NSelect, NIcon, NEmpty, NTabs, NTabPane, NTag, NTooltip, NAlert,
  useMessage, type DataTableColumns,
} from "naive-ui";
import { FirewallIcon } from "@/icons";
import {
  listFortiGate, listFortiGatePolicies, listFortiGateAddresses, getFortiGateSdwan,
  type FortiGateFirewall, type FortiGatePolicy, type FortiGateAddressObject, type FortiGateSdwan,
  type FortiGateSdwanMember, type FortiGateSdwanHealth, type FortiGateSdwanRule,
} from "@/api/fortigate";
import { autoSort } from "@/composables/useTableSort";
import { apiErrMsg } from "@/api/client";
import { useRoute } from "vue-router";
import { useFocusRow } from "@/composables/useFocusRow";
import FocusRowBanner from "@/components/FocusRowBanner.vue";

const { t } = useI18n();
const msg = useMessage();

const firewalls = ref<FortiGateFirewall[]>([]);
const route = useRoute();
// IP 詳細頁點進來：?fw=<id>&focus=<政策 id>
const fwId = ref<string | null>(typeof route.query.fw === "string" ? route.query.fw : null);
const vdom = ref<string | null>(null);
const policies = ref<FortiGatePolicy[]>([]);
const addresses = ref<FortiGateAddressObject[]>([]);
const sdwan = ref<FortiGateSdwan>({ members: [], health: [], rules: [] });
const tab = ref<string>(route.query.tab === "sdwan" || route.query.tab === "addresses" ? route.query.tab : "policies");
const loading = ref(false);

const fwOptions = computed(() => firewalls.value.map((f) => ({ label: f.name, value: f.id })));
const vdomOptions = computed(() => {
  const set = new Set<string>();
  for (const p of policies.value) set.add(p.vdom);
  for (const a of addresses.value) set.add(a.vdom);
  for (const m of sdwan.value.members) set.add(m.vdom);
  return [...set].sort().map((v) => ({ label: v, value: v }));
});

async function loadFirewalls() {
  try {
    firewalls.value = (await listFortiGate()).items;
    if (!fwId.value && firewalls.value.length) fwId.value = firewalls.value[0].id;
  } catch (e) { msg.error(apiErrMsg(e)); }
}

async function loadData() {
  if (!fwId.value) return;
  loading.value = true;
  try {
    [policies.value, addresses.value, sdwan.value] = await Promise.all([
      listFortiGatePolicies(fwId.value, vdom.value ?? undefined),
      listFortiGateAddresses(fwId.value, vdom.value ?? undefined),
      getFortiGateSdwan(fwId.value, vdom.value ?? undefined),
    ]);
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { loading.value = false; }
}

const policyFocus = useFocusRow(policies, (p, k) => p.id === k);
const policiesShown = computed(() => policyFocus.apply(policies.value));
watch(fwId, (_n, old) => { if (old != null) policyFocus.clear(); });   // 換了防火牆，那一筆就不在這裡了
watch([fwId, vdom], () => { void loadData(); });
onMounted(async () => { await loadFirewalls(); await loadData(); });

const policyCols = computed<DataTableColumns<FortiGatePolicy>>(() => autoSort([
  { title: "VDOM", key: "vdom", width: 110 },
  { title: "ID", key: "policyid", width: 80 },
  { title: t("common.name"), key: "name", minWidth: 140, ellipsis: { tooltip: true },
    render: (r) => r.name || "—" },
  { title: t("fortigate.col_action"), key: "action", width: 90,
    render: (r) => r.action
      ? { accept: "✔ accept", deny: "✘ deny" }[r.action] ?? r.action : "—" },
  { title: t("common.status"), key: "status", width: 90, render: (r) => r.status ?? "—" },
  { title: t("fortigate.col_src"), key: "srcintf", minWidth: 150, ellipsis: { tooltip: true },
    render: (r) => `${r.srcintf ?? "—"} / ${r.srcaddr ?? "—"}` },
  { title: t("fortigate.col_dst"), key: "dstintf", minWidth: 150, ellipsis: { tooltip: true },
    render: (r) => `${r.dstintf ?? "—"} / ${r.dstaddr ?? "—"}` },
  { title: t("fortigate.col_service"), key: "service", minWidth: 110, ellipsis: { tooltip: true },
    render: (r) => r.service ?? "—" },
  { title: "NAT", key: "nat", width: 70, render: (r) => (r.nat ? "✔" : "—") },
  { title: t("sections.description"), key: "comments", minWidth: 120,
    ellipsis: { tooltip: true }, render: (r) => r.comments ?? "—" },
]));

const addrCols = computed<DataTableColumns<FortiGateAddressObject>>(() => autoSort([
  { title: "VDOM", key: "vdom", width: 110 },
  { title: t("common.name"), key: "name", minWidth: 160, ellipsis: { tooltip: true } },
  { title: t("common.type"), key: "kind", width: 110,
    render: (r) => r.kind === "group" ? t("fortigate.kind_group") : (r.obj_type ?? "—") },
  { title: t("fortigate.col_value"), key: "value", minWidth: 180, ellipsis: { tooltip: true },
    render: (r) => r.kind === "group"
      ? (r.members ?? []).join(", ") || "—"
      : (r.value ?? "—") },
  { title: t("sections.description"), key: "comment", minWidth: 140,
    ellipsis: { tooltip: true }, render: (r) => r.comment ?? "—" },
]));

// ── SD-WAN（Beta）──
/** 成員的即時狀態：所有效能 SLA 都 up＝up；任一 down＝down；都沒回報＝未知 */
function memberState(m: FortiGateSdwanMember): string | null {
  const st = sdwan.value.health.filter((x) => x.vdom === m.vdom && x.interface === m.interface && x.status);
  if (!st.length) return null;
  return st.some((x) => x.status !== "up") ? "down" : "up";
}
function stateTag(st: string | null) {
  if (!st) return h(NTag, { size: "small", bordered: false }, () => t("fortigate.sdwan_state_unknown"));
  return h(NTag, { size: "small", bordered: false, type: st === "up" ? "success" : "error" }, () => st);
}
const fmtNum = (v: number | null, unit: string) => (v == null ? "—" : `${v}${unit}`);
const memberCols = computed<DataTableColumns<FortiGateSdwanMember>>(() => autoSort([
  { title: "VDOM", key: "vdom", width: 100 },
  { title: "#", key: "seq_num", width: 60 },
  { title: t("fortigate.sdwan_interface"), key: "interface", minWidth: 130, render: (m) => m.interface ?? "—" },
  { title: t("fortigate.sdwan_zone"), key: "zone", minWidth: 130, render: (m) => m.zone ?? "—" },
  { title: t("fortigate.sdwan_gateway"), key: "gateway", minWidth: 130,
    render: (m) => m.gateway ?? t("fortigate.sdwan_dynamic") },
  { title: t("fortigate.sdwan_priority_cost"), key: "priority", width: 120,
    render: (m) => `${m.priority ?? "—"} / ${m.cost ?? "—"}` },
  { title: t("common.status"), key: "enabled", width: 150,
    render: (m) => h(NSpace, { size: 3, wrap: false }, () => [
      m.enabled ? stateTag(memberState(m)) : h(NTag, { size: "small", bordered: false }, () => t("common.disabled")),
    ]) },
  { title: t("sections.description"), key: "comment", minWidth: 120, ellipsis: { tooltip: true },
    render: (m) => m.comment ?? "—" },
]));
const healthCols = computed<DataTableColumns<FortiGateSdwanHealth>>(() => autoSort([
  { title: "VDOM", key: "vdom", width: 100 },
  { title: t("fortigate.sdwan_health_check"), key: "name", minWidth: 130, ellipsis: { tooltip: true } },
  { title: t("fortigate.sdwan_interface"), key: "interface", minWidth: 140,
    render: (x) => x.parent ? h(NTooltip, null, {
      trigger: () => h("span", null, `↳ ${x.interface}`), default: () => t("fortigate.sdwan_shortcut", { parent: x.parent }),
    }) : x.interface },
  { title: t("fortigate.sdwan_server"), key: "server", minWidth: 150, ellipsis: { tooltip: true },
    render: (x) => [x.protocol, x.server].filter(Boolean).join(" ") || "—" },
  { title: t("common.status"), key: "status", width: 100, render: (x) => stateTag(x.status) },
  { title: t("fortigate.sdwan_latency"), key: "latency_ms", width: 100, render: (x) => fmtNum(x.latency_ms, " ms") },
  { title: t("fortigate.sdwan_jitter"), key: "jitter_ms", width: 100, render: (x) => fmtNum(x.jitter_ms, " ms") },
  { title: t("fortigate.sdwan_loss"), key: "packet_loss", width: 100, render: (x) => fmtNum(x.packet_loss, "%") },
  { title: "SLA", key: "sla_met", width: 130,
    render: (x) => x.sla_targets.length
      ? h(NSpace, { size: 3 }, () => x.sla_targets.map((s) => h(NTooltip, null, {
        trigger: () => h(NTag, { size: "tiny", bordered: false,
          type: x.status == null ? "default" : x.sla_met.includes(s.id ?? -1) ? "success" : "warning" }, () => `#${s.id}`),
        default: () => t("fortigate.sdwan_sla_target", { latency: s.latency ?? "—", jitter: s.jitter ?? "—",
          loss: s.packetloss ?? "—" }),
      })))
      : "—" },
]));
const ruleCols = computed<DataTableColumns<FortiGateSdwanRule>>(() => autoSort([
  { title: "VDOM", key: "vdom", width: 100 },
  { title: "ID", key: "rule_id", width: 70 },
  { title: t("common.name"), key: "name", minWidth: 130, ellipsis: { tooltip: true }, render: (r) => r.name ?? "—" },
  { title: t("fortigate.sdwan_mode"), key: "mode", width: 120, render: (r) => r.mode ?? "—" },
  { title: t("checkpoint.source"), key: "src", minWidth: 120, ellipsis: { tooltip: true }, render: (r) => r.src ?? "—" },
  { title: t("checkpoint.destination"), key: "dst", minWidth: 120, ellipsis: { tooltip: true }, render: (r) => r.dst ?? "—" },
  { title: t("fortigate.sdwan_members"), key: "members", minWidth: 160, ellipsis: { tooltip: true },
    render: (r) => r.members.join(" → ") || "—" },
  { title: t("fortigate.sdwan_health_check"), key: "health_checks", minWidth: 120,
    render: (r) => r.health_checks.join(", ") || "—" },
  { title: t("common.status"), key: "enabled", width: 90,
    render: (r) => h(NTag, { size: "small", bordered: false, type: r.enabled ? "success" : "default" },
      () => r.enabled ? t("common.enabled") : t("common.disabled")) },
]));
</script>

<template>
  <n-card>
    <template #header>
      <n-space align="center" :wrap-item="false">
        <n-icon :size="22"><FirewallIcon /></n-icon>
        <span>{{ t("fortigate.view_title") }}</span>
      </n-space>
    </template>

    <n-space style="margin-bottom: 12px" align="center">
      <n-select v-model:value="fwId" :options="fwOptions" style="width: 220px"
                :placeholder="t('fortigate.pick_firewall')" />
      <n-select v-model:value="vdom" :options="vdomOptions" clearable style="width: 180px"
                :placeholder="t('fortigate.all_vdoms')" />
    </n-space>

    <n-empty v-if="!firewalls.length" :description="t('fortigate.none_configured')" />
    <n-tabs v-else v-model:value="tab" type="line">
      <n-tab-pane name="policies" :tab="t('fortigate.policies')">
        <FocusRowBanner :ctl="policyFocus" :loading="loading" />
        <n-data-table :columns="policyCols" :data="policiesShown" :loading="loading"
                      :bordered="false" :scroll-x="1180" />
      </n-tab-pane>
      <n-tab-pane name="addresses" :tab="t('fortigate.addresses')">
        <n-data-table :columns="addrCols" :data="addresses" :loading="loading"
                      :bordered="false" :scroll-x="900" />
      </n-tab-pane>
      <n-tab-pane name="sdwan">
        <template #tab>
          <span style="display: inline-flex; align-items: center; gap: 6px">SD-WAN
            <n-tag size="tiny" type="warning" :bordered="false">Beta</n-tag></span>
        </template>
        <n-alert type="info" :bordered="false" style="margin-bottom: 12px">{{ t("fortigate.sdwan_intro") }}</n-alert>
        <n-empty v-if="!sdwan.members.length && !loading" :description="t('fortigate.sdwan_none')" />
        <template v-else>
          <h4 class="sec">{{ t("fortigate.sdwan_members") }}</h4>
          <n-data-table :columns="memberCols" :data="sdwan.members" :loading="loading" :bordered="false"
                        :scroll-x="1000" data-testid="fgt-sdwan-members" />
          <h4 class="sec">{{ t("fortigate.sdwan_sla") }}</h4>
          <n-data-table :columns="healthCols" :data="sdwan.health" :loading="loading" :bordered="false"
                        :scroll-x="1100" data-testid="fgt-sdwan-health" />
          <h4 class="sec">{{ t("fortigate.sdwan_rules") }}</h4>
          <n-data-table :columns="ruleCols" :data="sdwan.rules" :loading="loading" :bordered="false"
                        :scroll-x="1100" data-testid="fgt-sdwan-rules" />
        </template>
      </n-tab-pane>
    </n-tabs>
  </n-card>
</template>

<style scoped>
.sec { margin: 16px 0 8px; font-size: 14px; font-weight: 600; }
</style>
