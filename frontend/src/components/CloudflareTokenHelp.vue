<script setup lang="ts">
/**
 * Cloudflare 整合的說明：只讀什麼，以及 API token 要給哪些權限（必要與選用分開）。
 * 權限名稱照 Cloudflare 後台的英文寫法，三段依序是「範圍、項目、讀取」，建立 token 時才對得起來。
 */
import { useI18n } from "vue-i18n";
import { NAlert, NTag } from "naive-ui";

const { t } = useI18n();
const PERMS = [
  { perm: "Zone / Zone / Read", key: "zone", required: true },
  { perm: "Zone / DNS / Read", key: "dns", required: true },
  { perm: "Account / Cloudflare Tunnel / Read", key: "tunnel", required: false },
  { perm: "Account / Access: Apps and Policies / Read", key: "access", required: false },
  { perm: "Zone / SSL and Certificates / Read", key: "ssl", required: false },
  { perm: "Zone / Zone Settings / Read", key: "settings", required: false },
];
</script>

<template>
  <n-alert type="default" :bordered="false" :show-icon="false" style="margin-bottom: 12px" data-testid="cf-token-help">
    <p class="cth-p">{{ t("dns_admin.help_cloudflare") }}</p>
    <p class="cth-p">{{ t("dns_admin.cf_token_how") }}</p>
    <table class="cth-table">
      <thead>
        <tr><th>{{ t("dns_admin.cf_perm") }}</th><th>{{ t("dns_admin.cf_perm_for") }}</th><th></th></tr>
      </thead>
      <tbody>
        <tr v-for="p in PERMS" :key="p.key">
          <td class="cth-perm">{{ p.perm }}</td>
          <td>{{ t(`dns_admin.cf_perm_${p.key}`) }}</td>
          <td>
            <n-tag size="small" :bordered="false" :type="p.required ? 'warning' : 'default'">
              {{ p.required ? t("dns_admin.cf_perm_required") : t("dns_admin.cf_perm_optional") }}
            </n-tag>
          </td>
        </tr>
      </tbody>
    </table>
    <p class="cth-p cth-note">{{ t("dns_admin.cf_token_note") }}</p>
  </n-alert>
</template>

<style scoped>
.cth-p { margin: 0 0 8px; line-height: 1.6; }
.cth-note { margin: 8px 0 0; }
.cth-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.cth-table th { text-align: left; font-weight: 600; opacity: .75; }
.cth-table th, .cth-table td { padding: 5px 8px 5px 0; vertical-align: top; border-bottom: 1px solid rgba(128, 128, 128, .22); }
.cth-table td:last-child, .cth-table th:last-child { padding-right: 0; white-space: nowrap; }
.cth-perm { font-weight: 600; }
</style>
