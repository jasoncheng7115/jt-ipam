<script setup lang="ts">
/** 接線圖裡的一台設備。獨立成元件：線在動、滑鼠在移的時候，幾千筆的設備圖不用跟著重畫 */
import { rackTypeColor } from "@/utils/rackColors";
import type { Box } from "@/wiring/stage";

defineProps<{ box: Box }>();
</script>

<template>
  <g :data-device="box.id">
    <rect v-if="!box.drawn" :x="box.x + 1" :y="box.y + 1" :width="box.w - 2" :height="box.h - 2" rx="2" :fill="rackTypeColor(box.type)" />
    <text v-if="!box.drawn && !box.holes.length && !box.side" :x="box.x + box.w / 2" :y="box.y + box.h / 2" text-anchor="middle" dominant-baseline="central" font-size="14" fill="#fff">{{ box.name }}</text>
    <template v-if="!box.drawn"><rect v-for="q in box.holes" :key="q.id" :x="q.x - q.w / 2" :y="q.y - q.h / 2" :width="q.w" :height="q.h" rx="1.5" fill="#1d2126" stroke="#e8ebef" stroke-width="0.9" /></template>
    <g v-else :transform="box.transform"><path v-for="(s, i) in box.shapes" :key="i" :d="s.d" :fill="s.fill" :stroke="s.stroke" :stroke-width="s.sw" /></g>
  </g>
</template>
