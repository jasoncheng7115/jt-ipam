<script setup lang="ts">
import { computed, h, onMounted, ref } from "vue";
import { useRouter, useRoute } from "vue-router";
import { useI18n } from "vue-i18n";
import {
  NCard, NSpace, NInput, NButton, NIcon, NTag, NDataTable, NCheckbox, NAlert, NSelect, NTabs, NTabPane,
  useMessage, type DataTableColumns, type SelectOption,
} from "naive-ui";
import { DnsIcon, SearchIcon, RefreshIcon } from "@/icons";
import { listDnsRecords, listDnsSources, listDnsRecordTypeCounts, type DnsRecord } from "@/api/integrations";
import { listCfZones, listTunnels, type CfServer, type CfTunnel, type CfZone, type CfZoneServer } from "@/api/cloudflare";
import CloudflareTunnels from "@/components/CloudflareTunnels.vue";
import CloudflareZones from "@/components/CloudflareZones.vue";
import PublicDnsChanges from "@/components/PublicDnsChanges.vue";
import { filterTunnels } from "@/utils/cloudflareTunnels";
import { filterZones } from "@/utils/cloudflareZones";
import { autoSort } from "@/composables/useTableSort";
import { useColumnPrefs } from "@/composables/useColumnPrefs";
import { useTablePagination } from "@/composables/useTablePagination";
import ColumnPicker from "@/components/ColumnPicker.vue";

const { t } = useI18n();
const msg = useMessage();
const router = useRouter();
const route = useRoute();
const pg = useTablePagination();

const rows = ref<DnsRecord[]>([]);
const total = ref(0);
const loading = ref(false);
const q = ref("");
const ipLookup = ref("");
const missingOnly = ref(false);
const serverId = ref<string | null>(null);
const serverOptions = ref<SelectOption[]>([]);
const rtype = ref<string | null>(null);
// 比對群組裡相同的紀錄合併成一筆（預設開；關掉就逐台列出）
const merge = ref(true);
const typeOptions = ref<SelectOption[]>([{ label: t("dns_records.all_types"), value: "" }]);

// 型別下拉帶各型別筆數，例如 A (12)；筆數套用除「型別」外的相同篩選
async function loadTypeCounts() {
  try {
    const counts = await listDnsRecordTypeCounts({
      q: q.value.trim() || undefined,
      ip: ipLookup.value.trim() || undefined,
      missing_ip: missingOnly.value || undefined,
      server_id: serverId.value || undefined,
      merge: merge.value,
    });
    const total = counts.reduce((s, c) => s + c.count, 0);
    typeOptions.value = [
      { label: `${t("dns_records.all_types")} (${total})`, value: "" },
      ...counts.map((c) => ({ label: `${c.type} (${c.count})`, value: c.type })),
    ];
  } catch {
    typeOptions.value = [{ label: t("dns_records.all_types"), value: "" }];
  }
}

const ALL_KEYS = ["name", "type", "value", "matched_ip_id", "consistency_state", "ttl", "source"];
const { visibleKeys, setVisible, reset, isVisible, order, setOrder, orderColumns } = useColumnPrefs(
  "dns_records", ALL_KEYS, ALL_KEYS,
);
const pickerCols = computed(() => [
  { key: "name", label: t("dns_records.col_name") },
  { key: "type", label: t("dns_records.col_type") },
  { key: "value", label: t("dns_records.col_value") },
  { key: "matched_ip_id", label: t("dns_records.col_has_ip") },
  { key: "consistency_state", label: t("dns_records.col_consistency") },
  { key: "ttl", label: "TTL" },
  { key: "source", label: t("dns_records.col_source") },
]);

async function loadServers() {
  try {
    const sources = await listDnsSources();
    serverOptions.value = [
      { label: t("dns_records.all_servers"), value: "" },
      ...sources.map((s) => ({ label: s.name, value: s.id })),
    ];
  } catch {
    serverOptions.value = [{ label: t("dns_records.all_servers"), value: "" }];
  }
}

async function load() {
  loading.value = true;
  try {
    const res = await listDnsRecords({
      q: q.value.trim() || undefined,
      ip: ipLookup.value.trim() || undefined,
      missing_ip: missingOnly.value || undefined,
      server_id: serverId.value || undefined,
      rtype: rtype.value || undefined,
      merge: merge.value,
      page: 1, page_size: 500,
    });
    rows.value = res.items;
    total.value = res.total;
    void loadTypeCounts();
  } catch {
    msg.error(t("errors.network"));
  } finally {
    loading.value = false;
  }
}

const consistencyTag = (s: string): { type: any; label: string } => {
  if (s === "consistent") return { type: "success", label: t("dns_records.c_consistent") };
  if (s === "dns_only") return { type: "warning", label: t("dns_records.c_dns_only") };
  if (s === "ipam_only") return { type: "info", label: t("dns_records.c_ipam_only") };
  if (s === "mismatch") return { type: "error", label: t("dns_records.c_mismatch") };
  return { type: "default", label: s };
};

const allColumns = computed<DataTableColumns<DnsRecord>>(() => [
  { title: t("dns_records.col_name"), key: "name", minWidth: 220, ellipsis: { tooltip: true } },
  { title: t("dns_records.col_type"), key: "type", width: 80,
    render: (r) => h(NTag, { size: "small", bordered: false }, () => r.type) },
  { title: t("dns_records.col_value"), key: "value", minWidth: 200, ellipsis: { tooltip: true },
    render: (r) => r.proxied || r.comment
      ? h("span", { style: "display:inline-flex;align-items:center;gap:6px;max-width:100%" }, [
          h("span", { style: "font-family: monospace;overflow:hidden;text-overflow:ellipsis" }, r.value),
          r.proxied ? h(NTag, { size: "tiny", type: "success", bordered: false }, () => t("dns_records.proxied")) : null,
          r.comment ? h("span", { style: "opacity:.65;font-size:12px" }, r.comment) : null])
      : h("span", { style: "font-family: monospace" }, r.value) },
  { title: t("dns_records.col_has_ip"), key: "matched_ip_id", width: 150,
    // 有 IP → A/AAAA 卻沒有 IP（紅字）→ 其他型別（—）
    sortValue: (r: DnsRecord) => (r.matched_ip_id || (r.public && r.target_owner) ? 0 : r.target_hidden ? 1.5 : r.public ? 2 : (r.type === "A" || r.type === "AAAA") ? 1 : null),
    render: (r) => {
      if (r.matched_ip_id) {
        return h("a", {
          style: "color: var(--ok,#36ad6a); cursor: pointer",
          onClick: () => router.push({ name: "address-detail", params: { id: r.matched_ip_id } }),
        }, "✓ " + t("dns_records.has_ip"));
      }
      // 有登錄，只是這個帳號看不到那筆 IP：不可以說成「沒有 IP」
      if (r.target_hidden) return h("span", { style: "opacity:.7" }, t("dns_records.target_hidden"));
      // 公開 DNS：值是公網位址，IPAM 通常沒有登錄；講它是我方哪裡（防火牆、公網網段），不是我方也照實說
      if (r.public) {
        if (r.type !== "A" && r.type !== "AAAA") return "—";
        return r.target_owner ? h("span", null, r.target_owner)
          : h("span", { style: "opacity:.7" }, t("surface.ext_not_ours"));
      }
      // A/AAAA 沒對應 IP → 紅字提醒；其他型別顯示 —
      return (r.type === "A" || r.type === "AAAA")
        ? h("span", { style: "color: #d03050" }, "✗ " + t("dns_records.no_ip"))
        : "—";
    } },
  { title: t("dns_records.col_consistency"), key: "consistency_state", width: 120,
    render: (r) => { if (r.public) return "—"; const c = consistencyTag(r.consistency_state); return h(NTag, { size: "small", type: c.type, bordered: false }, () => c.label); } },
  { title: "TTL", key: "ttl", width: 90 },
  { title: t("dns_records.col_source"), key: "source", minWidth: 170,
    render: (r) => {
      const servers = r.servers?.length ? r.servers : [r.server_name || r.source || "—"];
      if (servers.length === 1 && !r.compare_group_name) return servers[0];
      // 合併的紀錄：哪幾台都有，前面標出比對群組
      return h(NSpace, { size: 4, wrapItem: false, align: "center" }, () => [
        r.compare_group_name ? h(NTag, { size: "small", type: "info", bordered: false, round: true },
                              () => t("dns_records.group_badge", { name: r.compare_group_name })) : null,
        ...servers.map((n) => h(NTag, { size: "small", bordered: false }, () => n)),
      ]);
    } },
]);

const columns = computed<DataTableColumns<DnsRecord>>(() =>
  autoSort(orderColumns(allColumns.value.filter((c) => isVisible((c as any).key)))));

// ── Cloudflare：看得到的帳號與網域（依授權，後端過濾）。都沒有時不出現頁籤 ──
const tab = ref("records");
const cfSearch = ref("");
const cfLoading = ref(false);
const tunnels = ref<CfTunnel[]>([]);
const cfServers = ref<CfServer[]>([]);
const cfZones = ref<CfZone[]>([]);
const zoneServers = ref<CfZoneServer[]>([]);
const changeTotal = ref<number | null>(null);
const tunnelsShown = computed(() => filterTunnels(tunnels.value, cfSearch.value));
const zonesShown = computed(() => filterZones(cfZones.value, cfSearch.value));
const hasCloudflare = computed(() => !!(cfServers.value.length || cfZones.value.length));
async function loadCloudflare() {
  cfLoading.value = true;
  try {
    const [a, b] = await Promise.all([listTunnels(), listCfZones()]);
    tunnels.value = a.tunnels; cfServers.value = a.servers;
    cfZones.value = b.zones; zoneServers.value = b.servers;
  } catch { /* 讀不到就不出現頁籤，紀錄照常顯示 */ } finally { cfLoading.value = false; }
}
function onTunnelChanged(c: CfTunnel) {
  tunnels.value = tunnels.value.map((x) => (x.id === c.id ? c : x));
}

onMounted(() => {
  // 從全域搜尋點 DNS 記錄進來時，帶 ?q= 把該記錄名稱代入搜尋欄
  const qq = route.query.q;
  if (typeof qq === "string" && qq.trim()) q.value = qq.trim();
  loadServers();
  load();
  void loadCloudflare();
});
</script>

<template>
  <n-card>
    <template #header>
      <n-space align="center" :wrap-item="false">
        <n-icon :size="22"><DnsIcon /></n-icon>
        <span>{{ t("dns_records.title") }} ({{ total }})</span>
      </n-space>
    </template>
    <n-input v-if="tab !== 'records'" v-model:value="cfSearch" clearable style="width: 240px; margin-bottom: 10px"
             :placeholder="t('common.search')">
      <template #prefix><n-icon><SearchIcon /></n-icon></template>
    </n-input>
    <!-- 沒有 Cloudflare 時不顯示頁籤列，畫面跟以前一樣 -->
    <n-tabs v-model:value="tab" type="line" :tab-style="hasCloudflare ? undefined : { display: 'none' }" data-testid="dns-tabs">
    <n-tab-pane name="records" :tab="`${t('dns_records.title')} (${total})`" display-directive="show">
    <n-space vertical :size="14">
      <n-alert type="info" :show-icon="true">{{ t("dns_records.intro") }}</n-alert>

      <n-space align="center" :wrap="true">
        <n-select v-model:value="serverId" :options="serverOptions" style="width: 150px"
                  :consistent-menu-width="false"
                  :placeholder="t('dns_records.all_servers')" @update:value="load" />
        <n-select v-model:value="rtype" :options="typeOptions" style="width: 110px"
                  :consistent-menu-width="false"
                  :placeholder="t('dns_records.all_types')" @update:value="load" />
        <n-input v-model:value="q" clearable style="width: 170px" :placeholder="t('dns_records.search_ph')"
                 @keyup.enter="load">
          <template #prefix><n-icon><SearchIcon /></n-icon></template>
        </n-input>
        <n-input v-model:value="ipLookup" clearable style="width: 170px"
                 :placeholder="t('dns_records.ip_lookup_ph')" @keyup.enter="load" />
        <n-checkbox v-model:checked="missingOnly" @update:checked="load">
          {{ t("dns_records.only_missing") }}
        </n-checkbox>
        <n-checkbox v-model:checked="merge" data-testid="dns-records-merge" @update:checked="load">
          {{ t("dns_records.merge_groups") }}
        </n-checkbox>
        <n-button type="primary" size="small" @click="load">
          <template #icon><n-icon><SearchIcon /></n-icon></template>
          {{ t("common.search") }}
        </n-button>
        <n-button size="small" :loading="loading" @click="load">
          <template #icon><n-icon><RefreshIcon /></n-icon></template>
          {{ t("common.refresh") }}
        </n-button>
        <ColumnPicker :all="pickerCols" :visible="visibleKeys"
                      @update:visible="setVisible" @reset="reset"
                      :order="order" @update:order="setOrder" />
      </n-space>

      <n-data-table
        :columns="columns" :data="rows" :loading="loading" size="small" :scroll-x="900"
        :pagination="pg" :row-key="(r: DnsRecord) => r.id"
      />
    </n-space>
    </n-tab-pane>
    <n-tab-pane v-if="cfServers.length" name="tunnel" :tab="`${t('surface.tab_tunnel')} (${tunnelsShown.length})`">
      <CloudflareTunnels :tunnels="tunnels" :servers="cfServers" :loading="cfLoading" :search="cfSearch" @changed="onTunnelChanged" />
    </n-tab-pane>
    <n-tab-pane v-if="hasCloudflare" name="zones" :tab="`${t('surface.tab_zones')} (${zonesShown.length})`">
      <CloudflareZones :zones="cfZones" :servers="zoneServers" :loading="cfLoading" :search="cfSearch" />
    </n-tab-pane>
    <n-tab-pane v-if="hasCloudflare" name="changes"
                :tab="changeTotal === null ? t('surface.tab_changes') : `${t('surface.tab_changes')} (${changeTotal})`">
      <PublicDnsChanges :search="cfSearch" @total="(n) => (changeTotal = n)" />
    </n-tab-pane>
    </n-tabs>
  </n-card>
</template>
