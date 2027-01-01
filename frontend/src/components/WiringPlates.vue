<script setup lang="ts">
/**
 * 接線圖的底圖：機櫃與設備圖，幾千筆路徑。自己一張 SVG、自己一個圖層，只有資料或縮放變了才重畫；
 * 線、孔與滑鼠的反應畫在上面另一張，滑過一條線、拖曳畫面時這一層完全不動。
 */
import { ref } from "vue";
import { useI18n } from "vue-i18n";
import WiringBox from "@/components/WiringBox.vue";
import { finishColors } from "@/utils/rackFinish";
import type { StagePanel } from "@/wiring/stage";

const props = defineProps<{ panels: StagePanel[]; w: number; h: number; text: number; finish: Record<string, { kind?: string | null; finish?: string | null }> }>();
const { t } = useI18n(), svg = ref<SVGSVGElement | null>(null);
defineExpose({ svg });
const colors = (p: StagePanel) => { const f = props.finish[p.rack], c = finishColors(f?.kind, f?.finish); return { shell: c.side ?? "#e6e9ed", edge: c.edge ?? "#888", inner: c.inner ?? "#f1f3f5" }; };
</script>

<template>
  <svg ref="svg" class="wc-plates" :viewBox="`0 0 ${w} ${h}`" xmlns="http://www.w3.org/2000/svg" font-family="system-ui, sans-serif">
    <g v-for="p in panels" :key="`${p.rack}-${p.face}`" :data-panel="`${p.rack}-${p.face}`">
      <text :x="(p.left + p.right) / 2" :y="text * 1.8" text-anchor="middle" :font-size="text * 1.5" font-weight="600" fill="currentColor">{{ p.name }} · {{ t(`racks.face_${p.face}`) }}</text>
      <!-- 層架與 LackRack 照實際的樣子（與機櫃頁匯出同一份畫法；內容只有座標與顏色） -->
      <!-- eslint-disable-next-line vue/no-v-html -->
      <g v-if="p.open" :transform="`translate(${p.left} ${p.top}) scale(${p.open.sx} ${p.open.sy})`" data-testid="wiring-frame" v-html="p.open.under" />
      <template v-else>
        <rect :x="p.x" :y="p.y" :width="p.w" :height="p.h" rx="4" :fill="colors(p).shell" :stroke="colors(p).edge" stroke-width="2" />
        <rect :x="p.left" :y="p.top" :width="p.right - p.left" :height="p.bottom - p.top" :fill="colors(p).inner" :stroke="colors(p).edge" stroke-width="1" />
      </template>
      <g v-for="r in p.rows" :key="r.u">
        <line v-if="!p.open" :x1="p.left" :x2="p.right" :y1="r.y + r.h" :y2="r.y + r.h" :stroke="colors(p).edge" stroke-width="0.6" opacity="0.4" />
        <text :x="p.left + 5" :y="r.y + r.h / 2" :font-size="p.shelf ? text * 0.8 : 11" fill="#7a828c" dominant-baseline="central">{{ r.label }}</text>
      </g>
      <wiring-box v-for="b in p.boxes" :key="b.id" :box="b" />
      <text v-for="b in p.boxes.filter((q) => q.side)" :key="`s-${b.id}`" :transform="`translate(${b.x + b.w / 2} ${b.y + b.h / 2}) rotate(-90)`" text-anchor="middle" dominant-baseline="central" :font-size="text" fill="#fff" stroke="#1d2024" :stroke-width="text * 0.35" stroke-linejoin="round" paint-order="stroke">{{ b.name }}</text>
      <!-- eslint-disable-next-line vue/no-v-html -->
      <g v-if="p.open?.over" :transform="`translate(${p.left} ${p.top}) scale(${p.open.sx} ${p.open.sy})`" v-html="p.open.over" />
    </g>
  </svg>
</template>
