<script setup lang="ts">
/** 對外開放服務的「加密與憑證」頁籤：每個網域在 Cloudflare 上的加密模式、最低 TLS 版本與憑證什麼時候到期。只讀取。 */
import { computed, h, ref } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NDataTable, NEmpty, NSpace, NTag, NTooltip, type DataTableColumns } from "naive-ui";
import type { CfCert, CfZone, CfZoneServer } from "@/api/cloudflare";
import CloudflareNotices from "@/components/CloudflareNotices.vue";
import { useTablePagination } from "@/composables/useTablePagination";
import { autoSort } from "@/composables/useTableSort";
import { SSL_TONE, daysLeft, filterZones, oldTls, sslText, zoneWarnings } from "@/utils/cloudflareZones";
import { fmtDateTime } from "@/utils/datetime";

const props = defineProps<{ zones: CfZone[]; servers: CfZoneServer[]; loading: boolean; search?: string }>();
const { t, te } = useI18n();
const pg = useTablePagination();
const shown = computed(() => filterZones(props.zones, props.search));

const tip = (trigger: () => unknown, text: string) => h(NTooltip, null, {
  trigger, default: () => h("div", { style: "max-width: 340px" }, text) } as never);
const unknown = () => h("span", { style: "opacity:.7" }, t("cf_tunnel.unknown"));
const names = (list: string[]) => list.slice(0, 50).join(t("cf_tunnel.list_sep")) + (list.length > 50 ? "…" : "");

function expiryCell(iso: string | null) {
  if (!iso) return "—";
  const d = daysLeft(iso);
  return h("span", { style: "display:inline-flex;align-items:center;gap:6px" }, [fmtDateTime(iso),
    d < 0 ? h(NTag, { size: "tiny", type: "error", bordered: false }, { default: () => t("cf_zone.expired") })
      : d < 30 ? h(NTag, { size: "tiny", type: d < 14 ? "warning" : "default", bordered: false }, { default: () => t("cf_zone.days_left", { n: d }) }) : null]);
}
const CERT_TONE: Record<string, "success" | "warning" | "error" | "default"> = { active: "success", expired: "error" };
const certStatus = (s: string) => (te(`cf_zone.cert_${s}`) ? t(`cf_zone.cert_${s}`) : s);

function detail(z: CfZone) {
  const line = (label: string, list: string[], type: "warning" | "error") => (list.length
    ? h(NAlert, { type, bordered: false, size: "small", style: "margin-bottom:10px" }, { default: () => t(label, { names: names(list) }) }) : null);
  const th = (k: string) => h("th", null, t(k));
  return h("div", { class: "cfz-detail", "data-testid": "cf-zone-detail" }, [
    line("cf_zone.uncovered_warn", z.uncovered, "error"),
    line("cf_zone.expiring_warn", z.expiring, "warning"),
    !z.certs_at ? h("p", null, t("cf_zone.certs_unread"))
      : !z.certs.length ? h("p", null, t("cf_zone.no_certs"))
        : h("div", { style: "overflow-x:auto" }, h("table", { "data-testid": "cf-zone-certs" }, [
          h("thead", null, h("tr", null, ["cf_zone.cert_hosts", "cf_zone.cert_type", "cf_zone.cert_issuer", "cf_zone.cert_status", "cf_zone.cert_expires"].map(th))),
          h("tbody", null, z.certs.map((c: CfCert) => h("tr", null, [
            h("td", null, names(c.hosts) || "—"),
            h("td", null, c.type ? (te(`cf_zone.type_${c.type}`) ? t(`cf_zone.type_${c.type}`) : c.type) : "—"),
            h("td", null, c.issuer || "—"),
            h("td", null, h(NTag, { size: "tiny", bordered: false, type: CERT_TONE[c.status] ?? "default" }, { default: () => certStatus(c.status) })),
            h("td", null, expiryCell(c.expires_at)),
          ]))),
        ])),
    h("p", { style: "margin:8px 0 0;opacity:.7" }, t("cf_zone.read_at", {
      settings: z.settings_at ? fmtDateTime(z.settings_at) : t("cf_tunnel.unknown"),
      certs: z.certs_at ? fmtDateTime(z.certs_at) : t("cf_tunnel.unknown") })),
  ]);
}

const cols = computed<DataTableColumns<CfZone>>(() => autoSort([
  { type: "expand", expandable: () => true, renderExpand: detail },
  { title: () => t("cf_zone.col_zone"), key: "zone", minWidth: 180, ellipsis: { tooltip: true } },
  { title: () => t("cf_zone.col_ssl"), key: "ssl", width: 200, sortValue: (z: CfZone) => z.ssl_mode,
    render: (z: CfZone) => (z.ssl_mode ? tip(() => h(NTag, { size: "small", type: SSL_TONE[z.ssl_mode!] ?? "default", style: "cursor:help" },
      { default: () => sslText(z, t) }), te(`cf_zone.ssl_tip_${z.ssl_mode}`) ? t(`cf_zone.ssl_tip_${z.ssl_mode}`) : z.ssl_mode) : unknown()) },
  { title: () => t("cf_zone.col_min_tls"), key: "min_tls_version", width: 140,
    render: (z: CfZone) => (!z.min_tls_version ? unknown() : !oldTls(z) ? `TLS ${z.min_tls_version}`
      : tip(() => h(NTag, { size: "small", type: "warning", bordered: false, style: "cursor:help" }, { default: () => `TLS ${z.min_tls_version}` }), t("cf_zone.old_tls_tip"))) },
  { title: () => t("cf_zone.col_https"), key: "always_use_https", width: 150,
    render: (z: CfZone) => (z.always_use_https == null ? unknown() : z.always_use_https ? t("common.yes") : t("common.no")) },
  { title: () => t("cf_zone.col_expires"), key: "expires_at", width: 230,
    render: (z: CfZone) => (z.certs_at ? expiryCell(z.expires_at) : unknown()) },
  { title: () => t("cf_zone.col_warnings"), key: "warnings", width: 230, sortValue: (z: CfZone) => zoneWarnings(z).length,
    render: (z: CfZone) => {
      const w = zoneWarnings(z);
      return w.length ? h(NSpace, { size: [4, 4] }, () => w.map((k) =>
        h(NTag, { size: "small", bordered: false, type: k === "expiring" ? "warning" : "error" }, { default: () => t(`cf_zone.warn_${k}`) }))) : "—";
    } },
  { title: () => t("cf_zone.col_names"), key: "names", width: 130, render: (z: CfZone) => String(z.names) },
  { title: () => t("cf_zone.col_server"), key: "server", width: 170, ellipsis: { tooltip: true } },
] as DataTableColumns<CfZone>));
const SCROLL_X = 40 + 180 + 200 + 140 + 150 + 230 + 230 + 130 + 170;

// 網域少時直接展開（與 Tunnel 頁籤相同），之後由人自己開關
const AUTO_EXPAND = 2;
const picked = ref<string[] | null>(null);
const expanded = computed(() => picked.value ?? (props.zones.length <= AUTO_EXPAND ? props.zones.map((z) => z.zone) : []));
const sources = computed(() => props.servers.map((s) => ({ id: s.id, name: s.name, feature: s.zone_tls })));
</script>

<template>
  <div data-testid="cf-zones" class="cf-zones">
    <n-alert type="info" :bordered="false" size="small" style="margin-bottom: 10px">{{ t("cf_zone.hint") }}</n-alert>
    <CloudflareNotices section="cf_zone" :servers="sources" />
    <n-data-table v-if="loading || zones.length" :columns="cols" :data="shown" :loading="loading" size="small" :scroll-x="SCROLL_X"
                  :row-key="(z: CfZone) => z.zone" :expanded-row-keys="expanded" :pagination="pg" :bordered="false"
                  @update:expanded-row-keys="(k) => (picked = k as string[])" />
    <n-empty v-else style="margin: 24px 0" :description="t('cf_zone.empty')" />
  </div>
</template>

<style scoped>
/* 展開的內容跟著看得到的寬度走（與 Tunnel 頁籤相同）：不然它跟表格一樣寬，要左右捲才看得完 */
.cf-zones { container-type: inline-size; }
.cf-zones :deep(.cfz-detail) { position: sticky; left: 8px; width: calc(100cqw - 24px); max-width: 100%; padding: 4px 0 8px; font-size: 12.5px; }
.cf-zones :deep(.cfz-detail p) { margin: 0; }
.cf-zones :deep(.cfz-detail table) { width: 100%; border-collapse: collapse; font-size: 13px; }
.cf-zones :deep(.cfz-detail th) { text-align: left; font-weight: 500; opacity: .7; font-size: 12px; white-space: nowrap; }
.cf-zones :deep(.cfz-detail th), .cf-zones :deep(.cfz-detail td) {
  padding: 5px 12px 5px 0; border-bottom: 1px solid rgba(128, 128, 128, .22); vertical-align: top; word-break: break-word; min-width: 90px; }
</style>
