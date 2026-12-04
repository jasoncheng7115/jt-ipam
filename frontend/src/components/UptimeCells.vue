<script setup lang="ts">
/**
 * 可用性長條的一排格子（IP / 裝置詳細頁與儀表板「可用性追蹤」共用）。
 * 客戶 2026-12-03 回報：100% 與以下的縮放時格子會「合併」（flex 等分＋1px 間隔被四捨五入成 0）。
 * 改成在實體像素上分配（utils/pixelCells），用 SVG 畫：viewBox 以實體像素為單位、crispEdges，
 * 每個間隔至少 1 個實體像素。量不到寬度之前用 flex 等分當退路。
 */
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { NTooltip } from "naive-ui";
import { usePixelCells } from "@/composables/usePixelCells";

export interface UptimeCell { date: string; status: "up" | "partial" | "down" | "unknown" }

const props = withDefaults(defineProps<{
  /** null＝載入中的骨架（count 格灰色） */
  items: UptimeCell[] | null;
  count?: number;
  gap?: number;
  height?: number;
}>(), { count: 90, gap: 1, height: 22 });
const { t } = useI18n();

const box = ref<HTMLElement | null>(null);
const n = computed(() => props.items?.length ?? props.count);
const { cells, devWidth, dpr } = usePixelCells(box, n, props.gap);
const placed = computed(() => cells.value.length === n.value && n.value > 0);
const devHeight = computed(() => Math.max(1, Math.round(props.height * dpr.value)));
const rows = computed(() => (props.items ?? Array.from({ length: props.count }, () => null)) as (UptimeCell | null)[]);
</script>

<template>
  <div ref="box" class="cells" :style="{ height: `${height}px`, gap: `${gap}px` }" data-testid="uptime-cells"
       :class="{ placed }">
    <svg v-if="placed" class="svg" :width="devWidth / dpr" :height="devHeight / dpr"
         :viewBox="`0 0 ${devWidth} ${devHeight}`" shape-rendering="crispEdges" preserveAspectRatio="none">
      <template v-for="(d, i) in rows" :key="d?.date ?? i">
        <n-tooltip v-if="d" trigger="hover" :delay="80">
          <template #trigger>
            <rect class="cell" :class="`cell-${d.status}`" :x="cells[i].x" y="0" :width="cells[i].w" :height="devHeight" />
          </template>
          <div>
            <div class="tip-date">{{ d.date }}</div>
            <div>{{ t(`uptime.st_${d.status}`) }}</div>
          </div>
        </n-tooltip>
        <rect v-else class="cell cell-unknown" :x="cells[i].x" y="0" :width="cells[i].w" :height="devHeight" />
      </template>
    </svg>
    <template v-else>
      <span v-for="(d, i) in rows" :key="d?.date ?? i" class="flex-cell" :class="`cell-${d?.status ?? 'unknown'}`" />
    </template>
  </div>
</template>

<style scoped>
.cells { display: flex; align-items: stretch; width: 100%; }
.cells.placed { display: block; line-height: 0; }
.svg { display: block; }
.flex-cell { flex: 1 1 0; min-width: 0; }
.cell { cursor: pointer; transition: opacity .12s ease; }
.cell:hover { opacity: .75; }

/* 綠／橘／紅是狀態語意色，深淺主題下都成立 → 固定色；「無資料」跟著主題走，深色模式才不刺眼。
   橘＝當天有斷也有通（短暫中斷）；紅＝整天都不通。SVG 用 fill、退路的 span 用 background */
.cell-up { fill: #18a058; background: #18a058; }
.cell-partial { fill: #f0a020; background: #f0a020; }
.cell-down { fill: #d03050; background: #d03050; }
.cell-unknown { fill: var(--n-border-color); background: var(--n-border-color); }
.tip-date { font-weight: 600; margin-bottom: 2px; }
</style>
