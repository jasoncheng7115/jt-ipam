<script setup lang="ts">
// 這台主機的憑證派送資訊：裝在上面的派送代理、jt-ipam 推憑證過去的推送目標。
// IP 頁與裝置頁共用（同一份資訊兩個入口，顯示要一致）；資料來自後端 services/cert_delivery。
import { computed, h } from "vue";
import { useI18n } from "vue-i18n";
import { RouterLink } from "vue-router";
import { NDataTable, NTag, NTooltip, type DataTableColumns } from "naive-ui";
import { fmtDateTime } from "@/utils/datetime";
import { autoSort } from "@/composables/useTableSort";
import { renderTlsState } from "@/composables/useAgentTrust";
import { useAuthStore } from "@/stores/auth";
import type { CertDelivery, CertDeliveryAgent, CertDeliveryPushTarget, CertStatusDeployment } from "@/api/certificates";

const props = defineProps<{ data: CertDelivery; narrow?: boolean }>();
const { t } = useI18n();
const auth = useAuthStore();

// 代理清單與推送目標都在「憑證」頁（管理員）；唯讀檢視者看得到的是「進階 → 憑證派送現況」
const agentsHref = computed(() => (auth.me?.is_admin ? "/certificates?tab=agents" : "/advanced/cert-status"));

function daysTag(days: number | null) {
  if (days === null) return null;
  const type = days < 0 ? "error" : days <= 21 ? "warning" : "success";
  return h(NTag, { size: "tiny", type, bordered: false },
    () => (days < 0 ? t("certStatus.expired") : t("certStatus.days_left", { n: days })));
}

function depLine(d: CertStatusDeployment) {
  const ok = d.up_to_date && d.status === "ok";
  return h("div", { class: "cd-dep", "data-testid": "cert-delivery-dep" }, [
    h("span", { class: "cd-dep-name" }, d.profile ? `${d.cert} / ${d.profile}` : (d.cert ?? "—")),
    h(NTooltip, null, {
      trigger: () => h(NTag, { size: "tiny", type: ok ? "success" : "warning", bordered: false },
        () => (ok ? t("certStatus.up_to_date") : t("certStatus.drift"))),
      default: () => (d.applied_at ? t("cert_delivery.applied_at", { at: fmtDateTime(d.applied_at) }) : t("certStatus.no_report")),
    }),
    daysTag(d.days_remaining),
  ]);
}

const agentCols = computed<DataTableColumns<CertDeliveryAgent>>(() => autoSort([
  { title: t("certStatus.col_agent"), key: "name", minWidth: 140,
    render: (a) => h("span", { class: "cd-name" }, [
      h(RouterLink, { to: agentsHref.value, class: "cd-link", "data-testid": "cert-delivery-agent" }, () => a.name),
      a.enabled ? null : h(NTag, { size: "tiny", bordered: false }, () => t("cert_delivery.disabled")),
    ]) },
  { title: t("cert_delivery.col_match"), key: "match", width: 120,
    render: (a) => h(NTooltip, null, {
      trigger: () => h(NTag, { size: "tiny", type: "info", bordered: false }, () => t(`cert_delivery.match_${a.match}`)),
      default: () => t(`cert_delivery.match_${a.match}_tip`, { ip: a.last_source_ip ?? "—" }),
    }) },
  { title: t("cols.version"), key: "agent_version", width: 110, render: (a) => (a.agent_version ? `v${a.agent_version}` : "—") },
  { title: t("certTrust.col"), key: "tls_mode", width: 120,
    render: (a) => renderTlsState(!!a.last_seen_at, a.tls_mode, "cert-delivery-tls", (st) => t(`certTrust.hint_${st}`), t) },
  { title: t("certStatus.col_updated"), key: "last_seen_at", width: 170,
    render: (a) => (a.last_seen_at ? fmtDateTime(a.last_seen_at) : "—") },
  { title: t("certStatus.col_cert"), key: "deployments", minWidth: 240,
    render: (a) => (a.deployments.length ? h("div", { class: "cd-deps" }, a.deployments.filter((d) => d.cert).map(depLine))
      : h("span", { style: "opacity:.6" }, t("certStatus.no_report"))) },
]));

function pushStatusTag(p: CertDeliveryPushTarget) {
  if (!p.last_status) return h("span", { style: "opacity:.6" }, "—");
  const type = p.last_status === "ok" ? "success" : p.last_status === "error" || p.last_status === "rolled_back" ? "error" : "warning";
  return h(NTag, { size: "tiny", type, bordered: false }, () => t(`certpush.status_${p.last_status}`));
}

const pushCols = computed<DataTableColumns<CertDeliveryPushTarget>>(() => autoSort([
  { title: t("cols.name"), key: "name", minWidth: 140,
    render: (p) => h("span", { class: "cd-name" }, [
      h(RouterLink, { to: "/certificates?tab=push", class: "cd-link", "data-testid": "cert-delivery-push" }, () => p.name),
      p.enabled ? null : h(NTag, { size: "tiny", bordered: false }, () => t("cert_delivery.disabled")),
    ]) },
  { title: t("certpush.device"), key: "kind", width: 150, render: (p) => t(`certpush.kind_${p.kind}`) },
  { title: t("certpush.certificate"), key: "certificate_name", minWidth: 130, render: (p) => p.certificate_name ?? "—" },
  { title: t("certpush.status"), key: "last_status", width: 150,
    render: (p) => h("div", { class: "cd-deps" }, [
      h("div", { class: "cd-dep" }, [pushStatusTag(p),
        p.last_status ? h(NTag, { size: "tiny", type: p.up_to_date ? "success" : "warning", bordered: false },
          () => (p.up_to_date ? t("certStatus.up_to_date") : t("certStatus.drift"))) : null]),
    ]) },
  { title: t("certpush.last_push_at"), key: "last_push_at", width: 170,
    render: (p) => (p.last_push_at ? fmtDateTime(p.last_push_at) : "—") },
  { title: t("certpush.auto_push"), key: "auto_push", width: 100,
    render: (p) => (p.auto_push ? t("certpush.auto_on") : "—") },
]));
</script>

<template>
  <div class="cd-panel" data-testid="cert-delivery-panel">
    <template v-if="props.data.agents.length">
      <div class="cd-sub">{{ t("cert_delivery.agents") }}</div>
      <n-data-table size="small" :bordered="true" :single-line="false" :columns="agentCols" :data="props.data.agents"
                    :row-key="(r: any) => r.id" :scroll-x="props.narrow ? undefined : 900" data-testid="cert-delivery-agents" />
    </template>
    <template v-if="props.data.push_targets.length">
      <div class="cd-sub">{{ t("cert_delivery.push_targets") }}</div>
      <n-data-table size="small" :bordered="true" :single-line="false" :columns="pushCols" :data="props.data.push_targets"
                    :row-key="(r: any) => r.id" :scroll-x="props.narrow ? undefined : 860" data-testid="cert-delivery-push-targets" />
    </template>
  </div>
</template>

<style scoped>
.cd-sub { font-size: 12px; opacity: .75; margin: 6px 0 4px; }
.cd-sub:first-child { margin-top: 0; }
</style>

<!-- render 函式產生的儲存格吃不到 scoped 樣式 -->
<style>
.cd-panel .cd-deps { display: flex; flex-direction: column; gap: 3px; }
.cd-panel .cd-dep { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.cd-panel .cd-name { display: inline-flex; align-items: center; gap: 6px; }
/* 跟全站關聯連結同一個樣子（useEntityLinks） */
.cd-panel .cd-link { color: var(--primary-color, #18a058); text-decoration: none; }
</style>
