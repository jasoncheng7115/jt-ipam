<script setup lang="ts">
// VyOS／OpenWrt 的「測試」結果：版本，加逐項讀不讀得到與筆數（兩家共用；項目名稱在 router_int.ep_*）。
import { useI18n } from "vue-i18n";
import { NModal, NSpace, NAlert, NTag } from "naive-ui";
import type { RouterDiagnosis } from "@/api/vyos";

defineProps<{ diag: RouterDiagnosis | null; name: string; testid: string }>();
const show = defineModel<boolean>("show", { required: true });
const { t } = useI18n();
</script>

<template>
  <n-modal v-model:show="show" preset="card" :title="`${t('common.test')} — ${name}`" style="width: min(560px, 100%)">
    <n-space v-if="diag" vertical :size="10" :data-testid="testid">
      <div><strong>{{ t("router_int.version") }}：</strong>{{ diag.version || "—" }}</div>
      <n-alert :type="diag.ok_count === diag.checks.length ? 'success' : 'warning'" :bordered="false">
        {{ t("router_int.diag_summary", { ok: diag.ok_count, total: diag.checks.length }) }}
      </n-alert>
      <div v-for="c in diag.checks" :key="c.endpoint" class="diag-row">
        <n-tag :type="c.ok ? 'success' : 'error'" size="small" :bordered="false">{{ c.ok ? "OK" : "ERR" }}</n-tag>
        <span>{{ t(`router_int.ep_${c.endpoint}`) }}</span>
        <span v-if="c.ok" class="diag-note">{{ t("router_int.diag_rows", { n: c.rows ?? 0 }) }}</span>
        <span v-else class="diag-note">{{ c.error }}</span>
      </div>
    </n-space>
  </n-modal>
</template>

<style scoped>
.diag-row { display: flex; align-items: center; gap: 8px; font-size: 13px; flex-wrap: wrap; }
.diag-note { opacity: .7; }
</style>
