<script setup lang="ts">
/**
 * 「Sunshine」連線按鈕：IP 詳細頁與連線管理共用。
 * 一台 PC 可以核准好幾個項目（桌面、Steam、虛擬螢幕…），所以按下去先列出可以開的；只有一個就直接開。
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { NButton, NIcon, NModal, NTooltip, useMessage } from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { Sunshine, sunshineRoute, type SunshineHost } from "@/api/sunshineAdmin";
import SunshineApps from "@/components/SunshineApps.vue";
import { SunshineIcon } from "@/icons";
import { openInNewTab } from "@/utils/openInNewTab";
import type { IPAddress } from "@/types";

const props = defineProps<{ address: Pick<IPAddress, "id" | "ip" | "hostname">; compact?: boolean }>();
const { t } = useI18n();
const router = useRouter();
const msg = useMessage();
const loading = ref(false);
const host = ref<SunshineHost | null>(null);
const show = ref(false);

function start(profile: string) {
  show.value = false;
  openInNewTab(router.resolve(sunshineRoute(props.address, profile)).href);
}
async function open() {
  loading.value = true;
  try {
    host.value = await Sunshine.host(props.address.id);
    const { apps, busy, paired } = host.value;
    if (apps.length === 1 && paired && (!busy || busy.mine)) start(apps[0].id);
    else show.value = true;
  } catch (e) { msg.error(apiErrMsg(e)); } finally { loading.value = false; }
}
</script>

<template>
  <span class="scb">
    <n-tooltip :delay="200">
      <template #trigger>
        <n-button type="info" size="small" :loading="loading" data-testid="sunshine-connect" @click="open">
          <template #icon><n-icon><SunshineIcon /></n-icon></template>
          <span v-if="!compact">Sunshine</span>
        </n-button>
      </template>
      {{ t("sunshine.connect_tip") }}
    </n-tooltip>
    <n-modal v-model:show="show" preset="card" style="max-width: 560px"
             :title="t('sunshine.pick_title', { name: host?.host_name || address.hostname || address.ip })">
      <SunshineApps v-if="host" :host="host" @start="start" />
    </n-modal>
  </span>
</template>

<style scoped>
.scb { display: inline-flex; }
</style>
