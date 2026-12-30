<script setup lang="ts">
/** 直立的長條 PDU：左邊是整支的縮圖，右邊是放大的正面與背面，上下捲動看細節（整支塞進畫面高度會細到看不清）。 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import ModelFaceplate from "@/components/ModelFaceplate.vue";
import type { PlateModel } from "@/faceplate";

const props = withDefaults(defineProps<{ model: PlateModel; height?: string; layout?: PlateModel["layout"]; turn?: "up" | "down" }>(), { height: "60vh", layout: undefined, turn: "up" });
const { t } = useI18n();
const box = ref<HTMLElement | null>(null), at = ref({ top: 0, part: 0.3 });
function sync() {
  const b = box.value;
  if (b?.scrollHeight) at.value = { top: b.scrollTop / b.scrollHeight, part: Math.min(1, b.clientHeight / b.scrollHeight) };
}
/** 點或拖縮圖：放大圖捲到那裡 */
function go(e: PointerEvent) {
  if (e.type === "pointermove" && !(e.buttons & 1)) return;
  const map = e.currentTarget as HTMLElement, r = map.getBoundingClientRect(), b = box.value;
  if (b) b.scrollTop = ((e.clientY - r.top) / r.height - at.value.part / 2) * b.scrollHeight;
}
const frame = computed(() => ({ top: `${at.value.top * 100}%`, height: `${at.value.part * 100}%` }));
</script>

<template>
  <div class="up" :style="{ height }" data-testid="upright-plate">
    <div class="up-map" aria-hidden="true" @pointerdown="go" @pointermove="go"><ModelFaceplate :model="props.model" :layout="props.layout" side="front" :turn="props.turn" hide-name /><i :style="frame" /></div>
    <div ref="box" class="up-box" tabindex="0" @scroll.passive="sync">
      <figure v-for="s in (['front', 'rear'] as const)" :key="s" :data-face="t(s === 'front' ? 'racks.face_front' : 'racks.face_rear')">
        <figcaption>{{ t(s === "front" ? "racks.face_front" : "racks.face_rear") }}</figcaption>
        <ModelFaceplate :model="props.model" :layout="props.layout" :side="s" :turn="props.turn" @vue:mounted="sync" />
      </figure>
    </div>
  </div>
</template>

<style scoped>
.up { display: flex; justify-content: center; gap: 28px; width: 100%; }
.up-map { position: relative; flex: none; height: 100%; width: 22px; cursor: pointer; touch-action: none; }
.up-map :deep(.faceplate) { height: 100%; width: 100%; }
.up-map i { position: absolute; left: -4px; right: -4px; box-sizing: border-box; border: 2px solid var(--primary-color, #18a058); border-radius: 4px; background: rgba(24, 160, 88, .14); pointer-events: none; }
.up-box { flex: none; display: flex; gap: 28px; height: 100%; overflow-y: auto; padding-right: 16px; }
.up-box figure { margin: 0; width: 88px; }
.up-box figcaption { position: sticky; top: 0; z-index: 1; text-align: center; font-size: 12px; line-height: 22px; background: var(--n-color, var(--n-color-modal, #fff)); }
.up-box :deep(.faceplate) { width: 100%; height: auto; }
</style>
