<script setup lang="ts">
/** 自動排列：每排幾台、走道多寬，正面對正面。下面的預覽就是套用後的樣子。 */
import { computed, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NButton, NCheckbox, NIcon, NInputNumber, NModal, NRadioButton, NRadioGroup, NSpace } from "naive-ui";
import FloorScene, { type SceneRack } from "@/components/floorplan/FloorScene.vue";
import { AutoArrangeIcon, CancelIcon } from "@/icons";
import { fitView, perRowFor, planArrange, type Canvas, type FloorItem, type Sized } from "@/utils/floorplan";
import type { FloorTheme } from "@/utils/floorStyle";

const props = defineProps<{
  show: boolean; canvas: Canvas; items: FloorItem[]; /** 全部機櫃（畫布單位的大小），依名稱排好 */ racks: (Sized & { id: string })[];
  scene: Map<string, SceneRack>; theme: FloorTheme; objectNames: Record<string, string>;
  /** 有底圖：房間大小要跟底圖一致，不能自動加大 */ fixed: boolean;
}>();
const emit = defineEmits<{ (e: "update:show", v: boolean): void; (e: "apply", v: { items: FloorItem[]; canvas: Canvas }): void }>();
const { t } = useI18n();
const o = reactive({ scope: "rest" as "rest" | "all", vertical: false, perRow: 6, cold: 120, hot: 100, aisles: true, grow: true });
const placed = computed(() => new Set(props.items.filter((i) => i.kind === "rack").map((i) => i.id)));
const rest = computed(() => props.racks.filter((r) => !placed.value.has(r.id)));
watch(() => props.show, (v) => {
  if (!v) return;
  o.scope = rest.value.length ? "rest" : "all";
  o.perRow = perRowFor((o.scope === "rest" ? rest.value : props.racks).length);
}, { immediate: true });

const plan = computed(() => planArrange({
  canvas: props.canvas, items: props.items, racks: o.scope === "rest" ? rest.value : props.racks, replace: o.scope === "all",
  perRow: o.perRow || 1, cold: (o.cold || 0) * 10, hot: (o.hot || 0) * 10, vertical: o.vertical, aisles: o.aisles, grow: o.grow && !props.fixed && props.canvas.real,
}));
const VW = 600, VH = 260;
const view = computed(() => fitView(plan.value.canvas, VW, VH, 12));
const box = ref<HTMLElement | null>(null);
function apply() { emit("apply", { items: plan.value.items, canvas: plan.value.canvas }); emit("update:show", false); }
</script>

<template>
  <n-modal :show="show" preset="card" :title="t('floorplan.arrange')" style="width: min(660px, 96vw)" data-testid="fp-arrange-modal" @update:show="emit('update:show', $event)">
    <div ref="box" class="opts">
      <div class="row"><span>{{ t("floorplan.arr_scope") }}</span>
        <n-radio-group v-model:value="o.scope" size="small">
          <n-radio-button value="rest" :disabled="!rest.length">{{ t("floorplan.arr_rest", { n: rest.length }) }}</n-radio-button>
          <n-radio-button value="all">{{ t("floorplan.arr_all", { n: racks.length }) }}</n-radio-button>
        </n-radio-group></div>
      <div class="row"><span>{{ t("floorplan.arr_dir") }}</span>
        <n-radio-group v-model:value="o.vertical" size="small">
          <n-radio-button :value="false">{{ t("floorplan.arr_h") }}</n-radio-button><n-radio-button :value="true">{{ t("floorplan.arr_v") }}</n-radio-button>
        </n-radio-group></div>
      <div class="nums">
        <label>{{ t("floorplan.arr_per") }}<n-input-number v-model:value="o.perRow" size="small" :min="1" :max="60" :precision="0" data-testid="fp-arr-per" /></label>
        <label>{{ t("floorplan.arr_cold") }}<n-input-number v-model:value="o.cold" size="small" :min="0" :max="600" :step="10"><template #suffix>cm</template></n-input-number></label>
        <label>{{ t("floorplan.arr_hot") }}<n-input-number v-model:value="o.hot" size="small" :min="0" :max="600" :step="10"><template #suffix>cm</template></n-input-number></label>
      </div>
      <n-space :size="18">
        <n-checkbox v-model:checked="o.aisles">{{ t("floorplan.arr_aisles") }}</n-checkbox>
        <n-checkbox v-if="canvas.real && !fixed" v-model:checked="o.grow">{{ t("floorplan.arr_grow") }}</n-checkbox>
      </n-space>
    </div>
    <svg class="pv" :viewBox="`0 0 ${VW} ${VH}`" :style="{ background: theme.outside }" role="img" :aria-label="t('floorplan.arr_preview')">
      <g :transform="`translate(${view.tx} ${view.ty}) scale(${view.k})`">
        <FloorScene :canvas="plan.canvas" :items="plan.items" :racks="scene" :theme="theme" :k="view.k" :fill="new Map()" :object-names="objectNames" />
      </g>
    </svg>
    <div class="note">{{ t("floorplan.arr_note", { rows: plan.rows }) }}</div>
    <n-alert v-if="!plan.fits" type="warning" style="margin-top: 8px">{{ t("floorplan.arr_no_room") }}</n-alert>
    <template #footer>
      <n-space justify="end">
        <n-button @click="emit('update:show', false)"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
        <n-button type="primary" :disabled="!plan.fits || !racks.length" data-testid="fp-arr-apply" @click="apply"><template #icon><n-icon><AutoArrangeIcon /></n-icon></template>{{ t("floorplan.arr_apply") }}</n-button>
      </n-space>
    </template>
  </n-modal>
</template>

<style scoped>
.opts { display: grid; gap: 12px; margin-bottom: 14px; }
.row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.row > span { min-width: 64px; font-size: 13px; opacity: 0.8; }
.nums { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.nums label { font-size: 12px; display: grid; gap: 4px; align-content: end; }
.pv { display: block; width: 100%; border: 1px solid rgba(127, 127, 127, 0.25); border-radius: 10px; }
.note { font-size: 12px; opacity: 0.7; margin-top: 8px; line-height: 1.6; }
</style>
