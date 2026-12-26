<script setup lang="ts">
/** 型號的設備圖（自己畫的）。給規格直接畫；只有 id 時先讀型號。`stretch`：撐滿外框（機櫃圖）。 */
import { computed, ref, watch } from "vue";
import { cachedDeviceModel } from "@/api/deviceModels";
import { plateOf, type PlateModel } from "@/faceplate";
import { CHASSIS_W, PANEL_W } from "@/faceplate/draw";
import { usePlateStyle } from "@/composables/usePlateStyle";

const props = defineProps<{ model?: PlateModel | null; modelId?: string; side?: "front" | "rear"; hideName?: boolean; stretch?: boolean; noEars?: boolean }>();
const { plateStyle } = usePlateStyle();
const loaded = ref<PlateModel | null>(null);
watch(() => props.modelId, async (id) => {
  loaded.value = null;
  const m = id ? await cachedDeviceModel(id) : null;
  if (id === props.modelId) loaded.value = m;
}, { immediate: true });
const spec = computed(() => props.model ?? loaded.value);
const plate = computed(() => (spec.value && plateStyle.value !== "off" ? plateOf(spec.value, props.side ?? "front", plateStyle.value, !props.noEars) : null));
/** 機箱比含機架耳的面板窄：不撐滿時兩側留白，正面、背面並排看才是同一個比例 */
const view = computed(() => {
  const p = plate.value!, pad = !props.stretch && p.w === CHASSIS_W ? (PANEL_W - CHASSIS_W) / 2 : 0;
  return `${-pad} 0 ${p.w + 2 * pad} ${p.h}`;
});
const label = computed(() => (spec.value ? `${spec.value.manufacturer} ${spec.value.model}` : ""));
</script>

<template>
  <svg v-if="plate" class="faceplate" :viewBox="view" :preserveAspectRatio="stretch && plate.w > 430 ? 'none' : 'xMidYMid meet'"
       role="img" :aria-label="label" data-testid="faceplate">
    <path v-for="(s, i) in plate.shapes" :key="i" :d="s.d" :fill="s.fill" :stroke="s.stroke" :stroke-width="s.sw" />
    <text v-if="plate.name && !hideName" :x="plate.name.x" :y="plate.name.y" :font-size="plate.name.size" :fill="plate.name.fill"
          font-weight="600" font-family="sans-serif" dominant-baseline="central"
          v-bind="label.length * plate.name.size * 0.58 > plate.name.max ? { textLength: plate.name.max, lengthAdjust: 'spacingAndGlyphs' } : {}">{{ label }}</text>
  </svg>
</template>

<style scoped>
.faceplate { display: block; max-width: 100%; }
</style>
