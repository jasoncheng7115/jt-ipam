<script setup lang="ts">
/** 接線圖滑鼠旁的說明。自己一個元件：滑過一個孔只更新這一小塊 */
import { shallowRef } from "vue";
const tip = shallowRef<{ x: number; y: number; lines: string[] } | null>(null);
defineExpose({ show: (x: number, y: number, lines: string[]) => { tip.value = { x, y, lines }; }, hide: () => { tip.value = null; } });
</script>

<template>
  <div v-if="tip" class="wc-tip" :style="{ left: `${tip.x + 14}px`, top: `${tip.y + 14}px` }" data-testid="wiring-tip"><div v-for="(l, i) in tip.lines" :key="i" :class="{ 'wc-tip__h': !i }">{{ l }}</div></div>
</template>

<style scoped>
.wc-tip { position: fixed; z-index: 3000; pointer-events: none; max-width: 320px; padding: 6px 10px; border-radius: 5px; background: rgba(24, 28, 34, 0.94); color: #fff; font-size: 12.5px; line-height: 1.5; }
.wc-tip__h { font-weight: 600; }
</style>
