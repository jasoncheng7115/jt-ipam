<script setup lang="ts">
/**
 * 對外開放服務的「Cloudflare Tunnel」頁籤：每條 tunnel 發布了什麼、送到哪一台、cloudflared 跑在哪裡。
 *
 * cloudflared 是從裡面連出去的，防火牆上沒有對應的開口 —— 只看 NAT 與規則看不到這些服務。
 * jt-ipam 只讀 Cloudflare；這裡唯一能改的是「cloudflared 跑在哪台」（推不出來時由管理員指定），存在 jt-ipam。
 */
import { computed, h, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import {
  NAlert, NButton, NDataTable, NEmpty, NForm, NFormItem, NIcon, NModal, NSelect, NSpace, NTag, NTooltip, useMessage,
  type DataTableColumns,
} from "naive-ui";
import { CancelIcon, EditIcon, SaveIcon } from "@/icons";
import { apiErrMsg } from "@/api/client";
import { setTunnelHost, type CfServer, type CfTunnel } from "@/api/cloudflare";
import CloudflareNotices from "@/components/CloudflareNotices.vue";
import CloudflareTunnelDetail from "@/components/CloudflareTunnelDetail.vue";
import { useEntityLinks } from "@/composables/useEntityLinks";
import { useIpOptions } from "@/composables/useIpOptions";
import { useTablePagination } from "@/composables/useTablePagination";
import { autoSort } from "@/composables/useTableSort";
import { useAuthStore } from "@/stores/auth";
import { fmtDateTime } from "@/utils/datetime";
import { filterTunnels, tunnelWarnings } from "@/utils/cloudflareTunnels";

const props = defineProps<{ tunnels: CfTunnel[]; servers: CfServer[]; loading: boolean; search?: string }>();
const emit = defineEmits<{ (e: "changed", tunnel: CfTunnel): void }>();

const { t } = useI18n();
const msg = useMessage();
const auth = useAuthStore();
const links = useEntityLinks(useRouter());
const pg = useTablePagination();

const shown = computed(() => filterTunnels(props.tunnels, props.search));

// 每個整合讀不讀得到 tunnel 與 Access 登入（權限各自選用）
const tunnelSources = computed(() => props.servers.map((s) => ({ id: s.id, name: s.name, feature: s.tunnel })));
// 還沒有任何 tunnel 時不必提 Access；整合還沒同步過的只講一次
const accessSources = computed(() => (props.tunnels.length
  ? props.servers.filter((s) => s.tunnel && s.access).map((s) => ({ id: s.id, name: s.name, feature: s.access })) : []));

const TONE: Record<string, "success" | "warning" | "error" | "default"> = {
  healthy: "success", degraded: "warning", down: "error", inactive: "default", unknown: "warning" };
const STATUSES = Object.keys(TONE);
const statusText = (s: string) => (STATUSES.includes(s) ? t(`cf_tunnel.status_${s}`) : s);

function hostCell(r: CfTunnel) {
  const edit = auth.me?.is_admin
    ? h(NButton, { size: "tiny", quaternary: true, title: t("cf_tunnel.set_host"), "data-testid": "cf-tunnel-set-host",
                   onClick: () => openHost(r) }, { icon: () => h(NIcon, null, { default: () => h(EditIcon) }) })
    : null;
  const body = r.host
    ? h("span", null, [links.ipById(r.host.ip_id, r.host.ip),
                       r.host.hostname ? h("span", { style: "opacity:.7" }, ` ${r.host.hostname}`) : null])
    : h("span", { style: "opacity:.7" }, t(r.host_hidden ? "dns_records.target_hidden" : "cf_tunnel.host_unknown"));
  return h("span", { style: "display:inline-flex;align-items:center;gap:6px" }, [
    r.host_by ? h(NTooltip, null, { trigger: () => body, default: () => t(`cf_tunnel.host_by_${r.host_by}`) }) : body, edit]);
}

const cols = computed<DataTableColumns<CfTunnel>>(() => autoSort([
  { type: "expand", expandable: () => true, renderExpand: (r: CfTunnel) => h(CloudflareTunnelDetail, { tunnel: r }) },
  { title: () => t("cf_tunnel.col_tunnel"), key: "name", minWidth: 180, ellipsis: { tooltip: true } },
  { title: () => t("cf_tunnel.col_status"), key: "status", width: 150,
    render: (r: CfTunnel) => h(NTag, { size: "small", type: TONE[r.status] ?? "default" }, { default: () => statusText(r.status) }) },
  { title: () => t("cf_tunnel.col_services"), key: "services", width: 110,
    sortValue: (r: CfTunnel) => (r.config_ok ? r.services.filter((s) => s.serves).length : null),
    render: (r: CfTunnel) => (r.config_ok ? String(r.services.filter((s) => s.serves).length) : t("cf_tunnel.unknown")) },
  { title: () => t("cf_tunnel.col_warnings"), key: "warnings", width: 230,
    sortValue: (r: CfTunnel) => tunnelWarnings(r).length,
    render: (r: CfTunnel) => {
      const w = tunnelWarnings(r);
      return w.length ? h(NSpace, { size: [4, 4] }, () => w.map((k) =>
        h(NTag, { size: "small", bordered: false, type: k === "foreign" ? "error" : "warning" },
          { default: () => t(`cf_tunnel.warn_${k}`) }))) : "—";
    } },
  { title: () => t("cf_tunnel.col_host"), key: "host", width: 260,
    sortValue: (r: CfTunnel) => r.host?.ip ?? null, render: hostCell },
  { title: () => t("cf_tunnel.col_connectors"), key: "connectors", width: 130,
    sortValue: (r: CfTunnel) => r.connectors.length, render: (r: CfTunnel) => String(r.connectors.length) },
  { title: () => t("cf_tunnel.col_server"), key: "server", width: 170, ellipsis: { tooltip: true },
    render: (r: CfTunnel) => (r.account ? `${r.server} · ${r.account}` : r.server) },
  { title: () => t("cf_tunnel.col_seen"), key: "last_seen_at", width: 160,
    render: (r: CfTunnel) => (r.last_seen_at ? fmtDateTime(r.last_seen_at) : "—") },
] as DataTableColumns<CfTunnel>));
const SCROLL_X = 40 + 180 + 150 + 110 + 230 + 260 + 130 + 170 + 160;

// 展開哪幾條：條數少時直接全部展開（多數站台只有一兩條），之後由人自己開關
const AUTO_EXPAND = 3;
const picked = ref<string[] | null>(null);
const expanded = computed(() => picked.value ?? (props.tunnels.length <= AUTO_EXPAND ? props.tunnels.map((x) => x.id) : []));

// ── 指定 cloudflared 所在主機 ──
const editing = ref<CfTunnel | null>(null);
const hostId = ref<string | null>(null);
const saving = ref(false);
const { options, loading: searching, search: searchIps, onSearch, ensure } = useIpOptions();
async function openHost(r: CfTunnel) {
  editing.value = r;
  hostId.value = r.host_by === "manual" ? r.host?.ip_id ?? null : null;
  await searchIps();
  await ensure(hostId.value);
}
async function saveHost() {
  if (!editing.value) return;
  saving.value = true;
  try {
    emit("changed", await setTunnelHost(editing.value.id, hostId.value));
    msg.success(t("common.saved"));
    editing.value = null;
  } catch (e) { msg.error(apiErrMsg(e)); } finally { saving.value = false; }
}
</script>

<template>
  <div data-testid="cf-tunnels" class="cf-tunnels">
    <n-alert type="info" :bordered="false" size="small" class="gap">{{ t("cf_tunnel.hint") }}</n-alert>
    <CloudflareNotices section="cf_tunnel" :servers="tunnelSources" />
    <CloudflareNotices section="cf_access" :servers="accessSources" />
    <n-data-table v-if="loading || tunnels.length" :columns="cols" :data="shown" :loading="loading" size="small" :scroll-x="SCROLL_X"
                  :row-key="(r: CfTunnel) => r.id" :expanded-row-keys="expanded" :pagination="pg" :bordered="false"
                  @update:expanded-row-keys="(k) => (picked = k as string[])" />
    <n-empty v-else-if="servers.some((s) => s.tunnel?.ok)" class="empty" :description="t('cf_tunnel.empty')" />

    <n-modal :show="!!editing" preset="card" style="width: 480px; max-width: 95vw"
             :title="t('cf_tunnel.set_host_title', { name: editing?.name ?? '' })" @update:show="(v) => { if (!v) editing = null; }">
      <p class="hint">{{ t("cf_tunnel.set_host_hint") }}</p>
      <n-form label-placement="top">
        <n-form-item :label="t('cf_tunnel.col_host')">
          <n-select v-model:value="hostId" :options="options" :loading="searching" filterable remote clearable
                    :placeholder="t('cf_tunnel.host_auto')" data-testid="cf-tunnel-host-pick" @search="onSearch" />
        </n-form-item>
      </n-form>
      <template #footer>
        <n-space justify="end">
          <n-button @click="editing = null">
            <template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}
          </n-button>
          <n-button type="primary" :loading="saving" :disabled="saving" data-testid="cf-tunnel-host-save" @click="saveHost">
            <template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}
          </n-button>
        </n-space>
      </template>
    </n-modal>
  </div>
</template>

<style scoped>
.cf-tunnels { container-type: inline-size; }
.gap { margin-bottom: 10px; }
.empty { margin: 24px 0; }
.hint { font-size: 12.5px; opacity: .75; margin: 0 0 12px; }
</style>
