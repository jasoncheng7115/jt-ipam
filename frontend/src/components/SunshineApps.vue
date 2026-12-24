<script setup lang="ts">
/** 這台 PC 可以開的項目，加上「現在有人在用」的說明。連線按鈕的選單與 IP 詳細頁的卡片共用。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NButton, NIcon } from "naive-ui";
import type { SunshineHost } from "@/api/sunshineAdmin";
import { PlayIcon } from "@/icons";
import { fmtDateTime } from "@/utils/datetime";
import { sunshineKeep } from "@/utils/sunshine";

const props = defineProps<{ host: SunshineHost }>();
const emit = defineEmits<{ (e: "start", profile: string): void }>();
const { t } = useI18n();

const busyText = computed(() => {
  const b = props.host.busy;
  if (!b) return "";
  const who = b.mine ? "mine" : b.user ? "named" : "other";
  return t(`sunshine.busy_${b.live ? "live" : "kept"}_${who}`,
           { user: b.user ?? "", app: b.app ?? "", at: fmtDateTime(b.until ?? b.since ?? "") });
});
/** 別人在用，或別人的程式還留著：不能連 */
const blocked = computed(() => !props.host.paired || (!!props.host.busy && !props.host.busy.mine));
</script>

<template>
  <div class="sap" data-testid="sunshine-apps">
    <n-alert v-if="!host.paired" type="warning" :bordered="false">{{ t("errors.sun_not_paired") }}</n-alert>
    <n-alert v-else-if="host.busy" :type="host.busy.mine ? 'info' : 'warning'" :bordered="false"
             data-testid="sunshine-busy">{{ busyText }}</n-alert>
    <div v-if="!host.apps.length" class="hint">{{ t("sunshine.no_apps") }}</div>
    <div v-for="a in host.apps" :key="a.id" class="sap-row" data-testid="sunshine-app">
      <div class="sap-text">
        <div class="sap-name">{{ a.name }}</div>
        <div v-if="a.note" class="hint">{{ a.note }}</div>
        <div class="hint">{{ t(`sunshine.after_${a.end_mode}`, { t: sunshineKeep(t, a.keep_seconds) }) }}</div>
      </div>
      <n-button v-if="host.can_connect" type="primary" size="small" :disabled="blocked" @click="emit('start', a.id)">
        <template #icon><n-icon><PlayIcon /></n-icon></template>{{ t("sunshine.start") }}
      </n-button>
    </div>
  </div>
</template>

<style scoped>
.sap { display: flex; flex-direction: column; gap: 10px; }
.sap-row { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 10px 12px;
           border: 1px solid rgba(128, 128, 128, .2); border-radius: 6px; }
.sap-text { min-width: 0; }
.sap-name { font-weight: 600; overflow-wrap: anywhere; }
.hint { font-size: 12px; opacity: .7; margin-top: 2px; line-height: 1.5; }
</style>
