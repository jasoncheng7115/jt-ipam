<template>
  <div class="uptime">
    <div class="uptime-head">
      <span class="uptime-title">{{ t("uptime.title") }}</span>
      <n-tooltip v-if="!loading && data && !data.has_source" trigger="hover">
        <template #trigger>
          <n-tag size="small" round :bordered="false">{{ t("uptime.no_source") }}</n-tag>
        </template>
        {{ t("uptime.no_source_hint") }}
      </n-tooltip>
    </div>

    <UptimeCells v-if="loading" :items="null" :count="days" :gap="2" :height="34" />
    <UptimeCells v-else-if="data" :items="data.items" :gap="2" :height="34" />

    <div class="uptime-foot">
      <span>{{ t("uptime.days_ago", { n: days }) }}</span>
      <span class="uptime-pct">
        <template v-if="data && data.uptime_pct !== null">
          {{ data.uptime_pct }}% {{ t("uptime.uptime") }}
          <span class="uptime-basis">{{ t("uptime.basis", { n: data.known_days }) }}</span>
        </template>
        <template v-else>{{ t("uptime.no_data") }}</template>
      </span>
      <span v-if="data?.observed_from" class="uptime-basis" :title="t('uptime.observed_hint')">
        {{ t("uptime.observed_from", { d: data.observed_from }) }}
      </span>
      <span>{{ t("uptime.today") }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NTag, NTooltip } from "naive-ui";
import { apiClient, apiErrMsg } from "@/api/client";
import UptimeCells from "@/components/UptimeCells.vue";

// 同一個元件服務兩種來源：IP 詳細資料頁與裝置詳細資料頁（裝置會合併它名下所有 IP）
const props = withDefaults(
  defineProps<{ addressId?: string; deviceId?: string; days?: number }>(),
  { addressId: undefined, deviceId: undefined, days: 90 },
);
const { t } = useI18n();

interface UptimeDay { date: string; status: "up" | "partial" | "down" | "unknown" }
interface UptimeData {
  days: number;
  items: UptimeDay[];
  uptime_pct: number | null;
  known_days: number;
  down_days: number;
  has_source: boolean;
  /** 逐日觀測的起點；更早的日子只能依狀態轉換推估 */
  observed_from?: string | null;
}

const data = ref<UptimeData | null>(null);
const loading = ref(true);

async function load() {
  loading.value = true;
  try {
    const url = props.deviceId
      ? `/api/v1/devices/${props.deviceId}/uptime`
      : `/api/v1/addresses/${props.addressId}/uptime`;
    const r = await apiClient.get(url, { params: { days: props.days } });
    data.value = r.data;
  } catch {
    // 讀不到就維持骨架（不彈錯誤打擾使用者）；apiErrMsg 供未來需要時使用
    void apiErrMsg;
    data.value = null;
  } finally {
    loading.value = false;
  }
}

onMounted(load);
watch(() => [props.addressId, props.deviceId], load);
</script>

<style scoped>
.uptime { width: 100%; }
.uptime-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.uptime-title { font-size: 13px; font-weight: 600; color: var(--n-text-color); }

.uptime-foot {
  display: flex; justify-content: space-between; align-items: baseline;
  margin-top: 8px; font-size: 12px; color: var(--n-text-color-disabled);
}
.uptime-pct { font-weight: 700; color: var(--n-text-color); }
.uptime-basis { font-weight: 400; font-size: 11.5px; color: var(--n-text-color-disabled); margin-left: 6px; }
</style>
