<script setup lang="ts">
/** 型號的設備圖（自己畫的）。給規格直接畫；只有 id 時先讀型號。`stretch`：撐滿外框（機櫃圖）。 */
import { computed, ref, watch } from "vue";
import { cachedDeviceModel } from "@/api/deviceModels";
import { faceSizes, hasBezel, loadPlates, plateOf, platesReady, type PlateModel } from "@/faceplate";
import { CHASSIS_W, PANEL_W, type SlotCard } from "@/faceplate/draw";
import { usePlateStyle } from "@/composables/usePlateStyle";

const props = defineProps<{ model?: PlateModel | null; modelId?: string; side?: "front" | "rear"; hideName?: boolean; stretch?: boolean; noEars?: boolean;
  /** 正面與背面擺在一起時：[最大寬, 最高]。兩面用同一個比例縮放，有天線、一面比較高的設備才不會一大一小 */
  fit?: [string, string];
  /** 前蓋板：畫蓋上的樣子。`bezelSet` 是裝置上的設定（null＝照型號預設），`bezel` 是現在要不要蓋 */
  bezel?: boolean; bezelSet?: boolean | null;
  /** 這一台的硬碟配置（沒給就照型號預設） */
  layout?: PlateModel["layout"];
  /** 裝在插槽裡的擴充卡；`tips` 是滑過插槽與卡片插孔時的說明，`active` 是要框起來的插槽 */
  cards?: SlotCard[]; tips?: Record<string, { text: string; ports?: Record<number, string> }>; active?: string | null; /** 按得下去的插槽（空槽）：發出 slot */ clickable?: string[];
  /** 滑過插槽時由外面顯示提示框（發出 hover），這裡就不放瀏覽器自己的小提示 */
  popup?: boolean;
  /** 立起來畫（長條 PDU）：`up` 電源線那一頭朝上、`down` 朝下。型號名稱照樣橫著，跟實機的螢幕一樣 */
  turn?: "up" | "down";
  /** 照實際大小畫（層架、並排的裝置）：每 mm 幾 px 與最多多大；放不下就等比縮小 */
  real?: { x: number; y: number; maxW: number; maxH: number } }>();
const emit = defineEmits<{ /** 照實際大小畫時，畫出來多高、多寬（px） */ (e: "drawn", px: number, wide: number): void; (e: "bezel", has: boolean): void; (e: "slot", key: string): void; (e: "hover", key: string | null, at: DOMRect | null): void }>();
const { plateStyle } = usePlateStyle();
const loaded = ref<PlateModel | null>(null);
watch(() => props.modelId, async (id) => {
  loaded.value = null;
  const m = id ? await cachedDeviceModel(id) : null;
  if (id === props.modelId) loaded.value = m;
}, { immediate: true });
/** 描述依廠牌分檔載入：還沒到之前先不畫，免得先看到自動排的圖再換掉 */
const wanted = computed(() => (props.model ?? loaded.value)?.manufacturer ?? ""), have = ref("");
watch(wanted, async (maker) => {
  if (!platesReady(maker)) await loadPlates(maker).catch(() => undefined);
  if (maker === wanted.value) have.value = maker;
}, { immediate: true });
const spec = computed<PlateModel | null>(() => { const x = props.model ?? loaded.value, m = x && have.value === x.manufacturer ? x : null; return m && props.layout ? { ...m, layout: props.layout } : m; });
/** 這台有沒有裝蓋板（型號有畫蓋板、而且裝置設定或型號預設是有裝） */
const fitted = computed(() => !!spec.value && hasBezel(spec.value, props.bezelSet));
watch(fitted, (v) => emit("bezel", v), { immediate: true });
const plate = computed(() => (spec.value && plateStyle.value !== "off" ? plateOf(spec.value, props.side ?? "front", plateStyle.value, !props.noEars, !!props.bezel && fitted.value, props.cards) : null));
/** 機箱比含機架耳的面板窄：不撐滿時兩側留白，正面、背面並排看才是同一個比例 */
const view = computed(() => {
  const p = plate.value!, pad = !props.stretch && !props.real && p.w === CHASSIS_W ? (PANEL_W - CHASSIS_W) / 2 : 0;
  return props.turn ? `0 0 ${p.h} ${p.w}` : `${-pad} 0 ${p.w + 2 * pad} ${p.h}`;
});
const label = computed(() => (spec.value ? `${spec.value.manufacturer} ${spec.value.model}` : ""));
const turned = computed(() => { const p = plate.value; return !p || !props.turn ? undefined : props.turn === "up" ? `translate(${p.h} 0) rotate(90)` : `translate(0 ${p.w}) rotate(-90)`; });
const nameAt = computed(() => {
  const p = plate.value, n = p?.name;
  if (!p || !n) return null;
  const long = label.value.length * 0.58, fits = long * n.size <= n.max;
  if (!props.turn) return { x: n.x, y: n.y, size: n.size, anchor: "start" as const, squeeze: fits ? {} : { textLength: n.max, lengthAdjust: "spacingAndGlyphs" } };
  const mid = n.x + Math.min(n.max, long * n.size) / 2;
  return { x: props.turn === "up" ? p.h - n.y : n.y, y: props.turn === "up" ? mid : p.w - mid, size: Math.min(n.size, (p.h * 0.84) / long), anchor: "middle" as const, squeeze: {} };
});
const fitStyle = computed(() => {
  if (props.real && plate.value) {
    const { x, y, maxW, maxH } = props.real, [w, h] = props.turn ? [plate.value.h, plate.value.w] : [plate.value.w, plate.value.h], k = Math.min(1, maxW / (w * x), maxH / (h * y));
    return { width: `${w * x * k}px`, height: `${h * y * k}px`, maxWidth: "none" };
  }
  if (!props.fit || !spec.value || !plate.value) return undefined;
  const { w, h } = faceSizes(spec.value), [, , own] = view.value.split(" ").map(Number), share = Math.min(1, own / w);
  return { width: `${share * 100}%`, maxWidth: `calc(min(${props.fit[0]}, ${props.fit[1]} * ${w / h}) * ${share})`, maxHeight: "none" };
});
watch(() => (props.real && fitStyle.value?.height ? [fitStyle.value.height, fitStyle.value.width].map(parseFloat) : [0, 0]), ([px, wide], old) => { if (px !== old?.[0] || wide !== old?.[1]) emit("drawn", px, wide); }, { immediate: true });
/** 型號規格沒列、只是圖上有畫的外接槽不給滑過（`tips` 有列的才算） */
const known = computed(() => (plate.value?.slots ?? []).filter((s) => !props.tips || s.key in props.tips || s.key === props.active));
</script>

<template>
  <svg v-if="plate" class="faceplate" :class="{ 'fp-narrow': stretch && plate.w <= 430 }" :viewBox="view" :preserveAspectRatio="real || turn || (stretch && plate.w > 430) ? 'none' : 'xMidYMid meet'"
       role="img" :style="fitStyle" :aria-label="label" data-testid="faceplate">
    <g :transform="turned"><path v-for="(s, i) in plate.shapes" :key="i" :d="s.d" :fill="s.fill" :stroke="s.stroke" :stroke-width="s.sw" /></g>
    <text v-if="nameAt && !hideName" :x="nameAt.x" :y="nameAt.y" :font-size="nameAt.size" :fill="plate.name!.fill" :text-anchor="nameAt.anchor"
          font-weight="600" font-family="sans-serif" dominant-baseline="central" v-bind="nameAt.squeeze">{{ label }}</text>
    <template v-if="tips || active">
      <rect v-for="s in known" :key="s.key" :x="s.x" :y="s.y" :width="s.w" :height="s.h" fill="transparent" :class="{ 'fp-active': s.key === active, 'fp-click': clickable?.includes(s.key) }" :data-slot="s.key" @click="clickable?.includes(s.key) && emit('slot', s.key)"
            @mouseenter="(e: MouseEvent) => emit('hover', s.key, (e.currentTarget as Element).getBoundingClientRect())" @mouseleave="emit('hover', null, null)">
        <title v-if="!popup && tips?.[s.key]">{{ tips[s.key].text }}</title>
      </rect>
      <rect v-for="s in plate.cardSockets" :key="`${s.bay}-${s.no}`" :x="s.x" :y="s.y" :width="s.w" :height="s.h" fill="transparent" :data-socket="`${s.bay}-${s.no}`">
        <title v-if="tips?.[s.bay]?.ports?.[s.no]">{{ tips[s.bay].ports![s.no] }}</title>
      </rect>
    </template>
  </svg>
</template>

<style scoped>
.faceplate { display: block; max-width: 100%; }
/* 窄的設備放在機櫃裡：兩側露出來的類型底色壓暗，不搶過設備本身 */
.fp-click { cursor: pointer; }
.fp-click:hover { stroke: #2080f0; stroke-width: 2.4; }
.fp-active { stroke: #2080f0; stroke-width: 2.4; }
.fp-narrow { background: rgba(13, 17, 23, 0.62); }
</style>
