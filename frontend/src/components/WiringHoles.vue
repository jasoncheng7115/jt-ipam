<script setup lang="ts">
/** 接線圖的孔（透明、疊在最上面接收滑鼠）。幾百到上千個：事件掛在外層一次收，只有起點、已接的孔變了才重畫 */
import { computed } from "vue";
import type { Hole, StagePanel } from "@/wiring/stage";

const props = defineProps<{ panels: StagePanel[]; from: string | null; busy: Map<string, "connected" | "planned">; fits: (h: Hole) => boolean }>();
const emit = defineEmits<{ (e: "down", ev: PointerEvent, h: Hole): void; (e: "up", h: Hole): void; (e: "enter", ev: PointerEvent, h: Hole): void; (e: "leave"): void }>();
const all = computed(() => props.panels.flatMap((p) => p.boxes.flatMap((b) => b.holes.map((q) => ({ q, k: `${p.rack}${p.face}${b.id}${q.id}` })))));
const of = (e: PointerEvent) => { const i = (e.target as SVGElement).dataset?.i; return i === undefined ? null : all.value[+i]?.q ?? null; };
function down(e: PointerEvent) { const h = of(e); if (h) emit("down", e, h); }
function up(e: PointerEvent) { const h = of(e); if (h) emit("up", h); }
function over(e: PointerEvent) { const h = of(e); if (h) emit("enter", e, h); }
</script>

<template>
  <g @pointerdown="down" @pointerup="up" @pointerover="over" @pointerout="emit('leave')">
    <rect v-for="(x, i) in all" :key="x.k" :x="x.q.x - x.q.w / 2 - 1" :y="x.q.y - x.q.h / 2 - 1" :width="x.q.w + 2" :height="x.q.h + 2" rx="1.5" class="wc-hole" :class="{ 'wc-hole--from': from === x.q.id, 'wc-hole--busy': busy.has(x.q.id), 'wc-hole--no': !fits(x.q) }"
          fill="transparent" :data-i="i" :data-hole="x.q.id" :data-port="x.q.port?.name ?? x.q.name" />
  </g>
</template>
