<script setup lang="ts">
/**
 * Cloudflare 整合的說明：只讀什麼，以及 API token 要給哪些權限（必要與選用分開）。
 * 步驟與名稱照 Cloudflare 後台 2026-12 的畫面與文件（policy 分 Zone 與 Account 兩種），使用者才對得起來。
 */
import { useI18n } from "vue-i18n";
import { NAlert, NTag } from "naive-ui";

const { t } = useI18n();
const GROUPS = [
  { step: "zone", perms: [
    { perm: "Zone", key: "zone", required: true },
    { perm: "DNS", key: "dns", required: true },
    { perm: "SSL and Certificates", key: "ssl", required: false },
    { perm: "Zone Settings", key: "settings", required: false },
  ] },
  { step: "account", perms: [
    { perm: "Cloudflare Tunnel", key: "tunnel", required: false },
    { perm: "Access: Apps and Policies", key: "access", required: false },
  ] },
];
// Cloudflare 文件給的捷徑：登入後直接開到這個帳號的 API tokens 頁
const TOKENS_URL = "https://dash.cloudflare.com/?to=/:account/settings/profile/api-tokens";
</script>

<template>
  <n-alert type="default" :bordered="false" :show-icon="false" style="margin-bottom: 12px" data-testid="cf-token-help">
    <p class="cth-p">{{ t("dns_admin.help_cloudflare") }}</p>
    <ol class="cth-steps">
      <li>
        {{ t("dns_admin.cf_step_open") }}
        <a :href="TOKENS_URL" target="_blank" rel="noopener noreferrer">{{ t("dns_admin.cf_step_open_link") }}</a>
      </li>
      <li>{{ t("dns_admin.cf_step_scratch") }}</li>
      <li v-for="g in GROUPS" :key="g.step" :data-testid="`cf-policy-${g.step}`">
        {{ t(`dns_admin.cf_step_${g.step}`) }}
        <table class="cth-table">
          <tbody>
            <tr v-for="p in g.perms" :key="p.key">
              <td class="cth-perm">{{ p.perm }}</td>
              <td class="cth-read">Read</td>
              <td>{{ t(`dns_admin.cf_perm_${p.key}`) }}</td>
              <td>
                <n-tag size="small" :bordered="false" :type="p.required ? 'warning' : 'default'">
                  {{ p.required ? t("dns_admin.cf_perm_required") : t("dns_admin.cf_perm_optional") }}
                </n-tag>
              </td>
            </tr>
          </tbody>
        </table>
      </li>
      <li>{{ t("dns_admin.cf_step_create") }}</li>
      <li>{{ t("dns_admin.cf_step_test") }}</li>
    </ol>
    <p class="cth-p cth-note">{{ t("dns_admin.cf_token_note") }}</p>
  </n-alert>
</template>

<style scoped>
.cth-p { margin: 0 0 8px; line-height: 1.6; }
.cth-note { margin: 8px 0 0; }
.cth-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.cth-table td { padding: 5px 8px 5px 0; vertical-align: top; border-bottom: 1px solid rgba(128, 128, 128, .22); }
.cth-table td:last-child { padding-right: 0; white-space: nowrap; }
.cth-perm { font-weight: 600; width: 28%; }
.cth-read { white-space: nowrap; opacity: .75; }
.cth-steps { margin: 0; padding-left: 20px; line-height: 1.7; }
.cth-steps li { margin-bottom: 6px; }
</style>
