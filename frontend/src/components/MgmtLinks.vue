<script setup lang="ts">
/** 裝置的遠端管理介面：類型＋位址，點了在新分頁開它的網頁（iDRAC、iLO、IPMI、Intel vPro…）。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NIcon, NTag, NTooltip } from "naive-ui";
import type { DeviceMgmtLink } from "@/api/basic";
import { OpenNewWindowIcon } from "@/icons";

const props = defineProps<{ links?: DeviceMgmtLink[] | null }>();
const { t } = useI18n();
const KIND: Record<DeviceMgmtLink["kind"], string> = {
  idrac: "iDRAC", ilo: "iLO", xcc: "XCC", cimc: "CIMC", irmc: "iRMC", ipmi: "IPMI / BMC", amt: "Intel vPro (AMT)",
  kvm: "KVM over IP", other: "",
};
// 後端只回 http／https；這裡再擋一次，連結不可以變成別的東西
const shown = computed(() => (props.links ?? []).filter((l) => /^https?:\/\//i.test(l.url)));
</script>

<template>
  <span v-if="!shown.length">—</span>
  <div v-else class="mgmt-links">
    <span v-for="l in shown" :key="l.url" class="mgmt-link">
      <n-tag size="small" :bordered="false">{{ KIND[l.kind] || t("devices.mgmt_other") }}</n-tag>
      <n-tooltip>
        <template #trigger>
          <a :href="l.url" target="_blank" rel="noopener noreferrer" class="entity-link" data-testid="mgmt-link">
            <n-icon><OpenNewWindowIcon /></n-icon>{{ l.text }}</a>
        </template>
        {{ t("devices.mgmt_open") }}: {{ l.url }}
        <div v-if="l.source === 'ip'">{{ t("devices.mgmt_found") }}{{ l.hostname ? ` (${l.hostname})` : "" }}</div>
      </n-tooltip>
    </span>
  </div>
</template>

<style scoped>
.mgmt-links { display: flex; flex-wrap: wrap; gap: 4px 14px; }
.mgmt-link { display: inline-flex; align-items: center; gap: 6px; }
.mgmt-link a { display: inline-flex; align-items: center; gap: 4px; overflow-wrap: anywhere; }
</style>
