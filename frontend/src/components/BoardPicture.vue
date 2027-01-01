<script setup lang="ts">
/** 一塊主機板背板的圖（跟裝在機殼裡看到的一樣） */
import { computed } from "vue";
import type { BoardPart } from "@/faceplate/board";
import { drawBoard } from "@/faceplate/draw";

const props = defineProps<{ panel: BoardPart[]; label?: string }>();
const plate = computed(() => drawBoard(props.panel));
</script>

<template>
  <svg :viewBox="`0 0 ${plate.w} ${plate.h}`" role="img" :aria-label="label" style="display: block; width: 100%"><path v-for="(s, i) in plate.shapes" :key="i" :d="s.d" :fill="s.fill" :stroke="s.stroke" :stroke-width="s.sw" /><slot /></svg>
</template>
