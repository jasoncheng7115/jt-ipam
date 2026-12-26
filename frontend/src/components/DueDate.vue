<script setup lang="ts">
/** 保固、停止支援的日期：快到期或已過期時加上顏色與剩幾天。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NTag } from "naive-ui";
import type { DeviceLifecycle } from "@/api/basic";
import { dueInfo } from "@/utils/deviceLifecycle";

const props = defineProps<{ day: string | null | undefined; lifecycle?: DeviceLifecycle }>();
const { t } = useI18n();
const info = computed(() => dueInfo(props.day, props.lifecycle));
</script>

<template>
  <span v-if="!day">—</span>
  <span v-else class="due">
    <span>{{ day }}</span>
    <n-tag v-if="info && info.level !== 'ok'" size="small" :bordered="false"
           :type="info.level === 'expired' ? 'error' : 'warning'">{{ t(info.key, { n: info.days }) }}</n-tag>
  </span>
</template>

<style scoped>
.due { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 2px 6px; }
</style>
