<script setup lang="ts">
/** 一條 Cloudflare Tunnel 的內容：發布了哪些服務、送到哪一台、cloudflared 從哪裡連出去、有哪些私有網路路由。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { NAlert, NTag, NTooltip } from "naive-ui";
import type { CfService, CfTunnel } from "@/api/cloudflare";
import CfLoginTag from "@/components/CfLoginTag.vue";
import { serviceLogin } from "@/utils/cloudflareAccess";
import { fmtDateTime } from "@/utils/datetime";

const props = defineProps<{ tunnel: CfTunnel }>();
const { t } = useI18n();
const router = useRouter();

const unserved = computed(() => props.tunnel.names.filter((n) => n.served === false).map((n) => n.name));
const foreign = computed(() => props.tunnel.connectors.filter((c) => c.foreign));
/** 這條服務在外面用哪些名稱連（沒有寫主機名稱、或用萬用字元的，看公開 DNS 上指過來的） */
const outside = (s: CfService) => (s.names.length ? s.names : [s.hostname ?? "*"]).map((n) => n + (s.path ?? ""));
/** 對不到主機的原因 */
function noTarget(s: CfService): string {
  if (!s.serves) return t("cf_tunnel.fixed_reply", { code: s.port ?? "" });
  if (s.scheme === "hello_world") return t("cf_tunnel.hello_world");
  if (s.target_hidden) return t("dns_records.target_hidden");
  if (s.resolved_by === "ambiguous") return t("cf_tunnel.target_ambiguous");
  return s.host ? t("cf_tunnel.target_unknown") : "—";
}
const goIp = (id: string) => void router.push({ name: "address-detail", params: { id } });
</script>

<template>
  <div class="cft" data-testid="cf-tunnel-detail">
    <n-alert v-if="foreign.length" type="error" :bordered="false" size="small" data-testid="cf-tunnel-foreign">
      {{ t("cf_tunnel.foreign_warn", { ips: foreign.map((c) => c.origin_ip).join(t("cf_tunnel.list_sep")) }) }}
    </n-alert>
    <n-alert v-if="unserved.length" type="warning" :bordered="false" size="small" data-testid="cf-tunnel-unserved">
      {{ t("cf_tunnel.unserved_warn", { names: unserved.join(t("cf_tunnel.list_sep")) }) }}
    </n-alert>

    <section>
      <h4>{{ t("cf_tunnel.services") }}</h4>
      <p v-if="!tunnel.config_ok" class="muted">{{ t("cf_tunnel.config_unread") }}</p>
      <p v-else-if="!tunnel.services.length" class="muted">{{ t("cf_tunnel.no_services") }}</p>
      <div v-else class="scroll">
        <table data-testid="cf-tunnel-services">
          <thead><tr>
            <th>{{ t("cf_tunnel.col_name") }}</th><th>{{ t("cf_tunnel.col_service") }}</th>
            <th>{{ t("cf_tunnel.col_target") }}</th><th>{{ t("cf_tunnel.col_access") }}</th>
          </tr></thead>
          <tbody>
            <tr v-for="(s, i) in tunnel.services" :key="i" :class="{ dim: !s.serves }">
              <td>
                <div v-for="n in outside(s)" :key="n">{{ n }}</div>
                <n-tag v-if="s.published === false" size="tiny" :bordered="false">{{ t("cf_tunnel.not_published") }}</n-tag>
              </td>
              <td>
                <span class="mono">{{ s.service }}</span>
                <n-tooltip v-if="s.no_tls_verify">
                  <template #trigger>
                    <n-tag size="tiny" type="warning" :bordered="false" class="help">{{ t("cf_tunnel.no_tls_verify") }}</n-tag>
                  </template>
                  <div class="tip">{{ t("cf_tunnel.no_tls_verify_tip") }}</div>
                </n-tooltip>
              </td>
              <td>
                <template v-if="s.target">
                  <a href="#" class="mono" @click.prevent="goIp(s.target.ip_id)">{{ s.target.ip }}</a>
                  <span v-if="s.target.hostname" class="muted host">{{ s.target.hostname }}</span>
                </template>
                <span v-else class="muted">{{ noTarget(s) }}</span>
              </td>
              <td>
                <CfLoginTag v-if="s.serves" :state="serviceLogin(s)" :login="s.login"
                            :note="s.access_required ? t('cf_tunnel.access_yes_tip') : undefined" />
                <template v-else>—</template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="tunnel.routes.length">
      <h4>{{ t("cf_tunnel.routes") }}</h4>
      <p class="muted">{{ t("cf_tunnel.routes_hint") }}</p>
      <div class="scroll">
        <table data-testid="cf-tunnel-routes">
          <thead><tr><th>{{ t("cf_tunnel.col_network") }}</th><th>{{ t("cf_tunnel.col_vnet") }}</th><th>{{ t("cf_tunnel.col_comment") }}</th></tr></thead>
          <tbody>
            <tr v-for="r in tunnel.routes" :key="`${r.network}|${r.virtual_network}`">
              <td class="mono">{{ r.network }}</td><td>{{ r.virtual_network || "—" }}</td><td>{{ r.comment || "—" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section>
      <h4>{{ t("cf_tunnel.connectors") }}</h4>
      <p v-if="!tunnel.connectors.length" class="muted">
        {{ tunnel.inactive_at ? t("cf_tunnel.no_connectors_since", { at: fmtDateTime(tunnel.inactive_at) }) : t("cf_tunnel.no_connectors") }}
      </p>
      <div v-else class="scroll">
        <table data-testid="cf-tunnel-connectors">
          <thead><tr>
            <th>{{ t("cf_tunnel.col_origin_ip") }}</th><th>{{ t("cf_tunnel.col_firewall") }}</th><th>{{ t("cf_tunnel.col_version") }}</th>
            <th>{{ t("cf_tunnel.col_colos") }}</th><th>{{ t("cf_tunnel.col_since") }}</th>
          </tr></thead>
          <tbody>
            <tr v-for="c in tunnel.connectors" :key="c.id">
              <td class="mono">{{ c.origin_ip || "—" }}</td>
              <td>
                <n-tag v-if="c.foreign" size="tiny" type="error" :bordered="false">{{ t("cf_tunnel.foreign") }}</n-tag>
                <template v-else>{{ c.firewall || "—" }}</template>
              </td>
              <td>{{ [c.version, c.arch].filter(Boolean).join(" · ") || "—" }}</td>
              <td>{{ c.colos.join(t("cf_tunnel.list_sep")) || "—" }}</td>
              <td>{{ c.since ? fmtDateTime(c.since) : "—" }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
/* 展開的內容跟著看得到的寬度走（外層 .cf-tunnels 是容器）：不然它跟表格一樣寬，要左右捲才看得完 */
.cft { display: flex; flex-direction: column; gap: 14px; padding: 4px 0 8px;
       position: sticky; left: 8px; width: calc(100cqw - 24px); max-width: 100%; }
h4 { margin: 0 0 6px; font-size: 13.5px; }
p { margin: 0 0 6px; font-size: 12.5px; }
.muted { opacity: .7; font-size: 12.5px; }
.host { margin-left: 8px; }
.scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { text-align: left; font-weight: 500; opacity: .7; font-size: 12px; white-space: nowrap; }
th, td { padding: 5px 12px 5px 0; border-bottom: 1px solid var(--n-border-color, rgba(128, 128, 128, .22)); vertical-align: top; }
td { word-break: break-word; min-width: 90px; }
.dim td { opacity: .6; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }
.help { cursor: help; margin-left: 6px; }
td > .help:first-child { margin-left: 0; }
.tip { max-width: 340px; }
a { color: var(--primary-color, #18a058); text-decoration: none; }
a:hover { text-decoration: underline; }
</style>
