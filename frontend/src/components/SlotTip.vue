<script setup lang="ts">
/** 滑過設備圖上的插槽：空槽列出裝得進去的卡各類型幾種，裝了卡的列出那張卡與它的埠。 */
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NPopover, NSpin } from "naive-ui";
import { cardsThatFit, isDriveBay, type CardFit, type DeviceBay } from "@/api/deviceCards";

const props = defineProps<{ bay: DeviceBay | null; /** 插槽在畫面上的位置 */ at: DOMRect | null; /** 可以按下去安裝 */ admin?: boolean }>();
const { t } = useI18n();
const fit = ref<CardFit | null>(null), failed = ref(false);
watch(() => props.bay, async (b) => {
  fit.value = null; failed.value = false;
  if (!b || b.card || b.covered_by || b.kind === "mb") return;
  try { const r = await cardsThatFit(b.kind, b.height, b.room); if (props.bay === b) fit.value = r; }
  catch { if (props.bay === b) failed.value = true; }
}, { immediate: true });
</script>

<template>
  <n-popover trigger="manual" placement="top" :show="!!bay && !!at" :x="at ? at.left + at.width / 2 : 0" :y="at ? at.top : 0" :style="{ maxWidth: '340px', pointerEvents: 'none' }">
    <div v-if="bay" class="st" data-testid="slot-tip">
      <div class="st-h"><b>{{ bay.label }}</b><span v-if="bay.height">{{ t(`cards.h_${bay.height}`) }}</span></div>
      <template v-if="bay.card">
        <div>{{ `${bay.card.card.manufacturer} ${bay.card.card.model}`.trim() }}</div>
        <div v-if="bay.card.card.description" class="st-dim">{{ bay.card.card.description }}</div>
        <div v-if="bay.card.serial" class="st-dim">S/N {{ bay.card.serial }}</div>
        <div v-for="p in bay.card.ports" :key="p.id" class="st-row"><span>{{ p.name }}</span><span class="st-dim">{{ p.cables.map((c) => c.far && `→ ${c.far}`).filter(Boolean).join(" ") }}</span></div>
      </template>
      <div v-else-if="bay.covered_by" class="st-dim" data-testid="slot-tip-covered">{{ t("cards.covered", { card: bay.covered_by }) }}</div>
      <div v-else-if="bay.kind === 'mb'" class="st-dim">{{ t(admin ? "cards.board_tip_admin" : "cards.empty") }}</div>
      <template v-else>
        <div v-if="fit" class="st-dim" data-testid="slot-tip-total">{{ t(isDriveBay(bay.kind) ? "cards.fit_total_drives" : "cards.fit_total", { n: fit.total }) }}</div>
        <n-spin v-else-if="!failed" size="small" />
        <div v-for="x in fit?.types ?? []" :key="x.type" class="st-row" :data-testid="`slot-tip-${x.type}`">
          <span>{{ t(`cards.type_${x.type}`) }}<small v-if="x.speeds.length" class="st-dim">{{ x.speeds.join(" ") }}</small></span><b>{{ x.n }}</b>
        </div>
        <div v-if="admin" class="st-dim st-foot">{{ t(isDriveBay(bay.kind) ? "cards.fit_click_drives" : "cards.fit_click") }}</div>
      </template>
    </div>
  </n-popover>
</template>

<style scoped>
.st { display: grid; gap: 4px; min-width: 210px; font-size: 13px; }
.st-h { display: flex; justify-content: space-between; gap: 16px; font-size: 14px; }
.st-h span, .st-dim { opacity: .65; font-size: 12px; }
.st-row { display: flex; justify-content: space-between; align-items: baseline; gap: 20px; }
.st-row small { margin-left: 6px; }
.st-row > b { font-variant-numeric: tabular-nums; }
.st-foot { margin-top: 2px; }
</style>
