<script setup lang="ts">
/** 不知道插在哪一孔的線頭：虛線圈裡一個沒插上的插頭，跟「?」（推定的孔）與實心圓點（確定的孔）分得開。 */
withDefaults(defineProps<{ x: number; y: number; color: string; /** 接頭朝哪裡（度，0＝朝右） */ turn?: number }>(), { turn: 0 });
</script>

<template>
  <g :transform="`translate(${x} ${y})`">
    <circle r="8.4" fill="#fff" :stroke="color" stroke-width="1.6" stroke-dasharray="3.4 3.2" stroke-linecap="round" />
    <g :transform="`rotate(${turn})`"><rect x="-4.9" y="-3.6" width="6" height="7.2" rx="1.3" :fill="color" /><path d="M1 -1.9H5M1 1.9H5" :stroke="color" stroke-width="1.6" stroke-linecap="round" /></g>
  </g>
</template>
