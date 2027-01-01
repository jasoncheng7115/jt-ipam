<script setup lang="ts">
/** 顯示大小：「−」、拉桿、「+」與百分比。按鈕一次 10%（落在整數的十位），按住拉桿照 5% 細調。 */
import { NButton, NIcon, NSlider } from "naive-ui";
import { useI18n } from "vue-i18n";
import { ZoomInIcon, ZoomOutIcon } from "@/icons";

const props = withDefaults(defineProps<{ value: number; min?: number; max?: number; width?: number }>(), { min: 0.2, max: 2.5, width: 110 });
const emit = defineEmits<{ (e: "update:value", v: number): void }>();
const { t } = useI18n();
function step(dir: 1 | -1) {
  const ten = props.value * 10, next = dir > 0 ? Math.floor(ten + 1.001) : Math.ceil(ten - 1.001);
  emit("update:value", Math.min(props.max, Math.max(props.min, next / 10)));
}
</script>

<template>
  <span class="zoom-ctl" :title="t('rack_diagram.zoom')">
    <n-button size="small" circle quaternary :disabled="value <= min" :title="t('floorplan.zoom_out')" :aria-label="t('floorplan.zoom_out')" data-testid="zoom-out" @click="step(-1)"><template #icon><n-icon><ZoomOutIcon /></n-icon></template></n-button>
    <n-slider :value="value" :min="min" :max="max" :step="0.05" :format-tooltip="(v: number) => Math.round(v * 100) + '%'" :style="{ width: `${width}px` }" @update:value="(v: number) => emit('update:value', v)" />
    <n-button size="small" circle quaternary :disabled="value >= max" :title="t('floorplan.zoom_in')" :aria-label="t('floorplan.zoom_in')" data-testid="zoom-in" @click="step(1)"><template #icon><n-icon><ZoomInIcon /></n-icon></template></n-button>
    <span class="zoom-ctl__val">{{ Math.round(value * 100) }}%</span>
  </span>
</template>

<style scoped>
.zoom-ctl { display: inline-flex; align-items: center; gap: 5px; }
.zoom-ctl__val { font-size: 13px; min-width: 40px; text-align: right; font-variant-numeric: tabular-nums; }
</style>
