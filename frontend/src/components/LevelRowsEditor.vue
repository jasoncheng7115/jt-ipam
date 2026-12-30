<script setup lang="ts">
/**
 * 層架各層的高度，由上而下列出（跟機櫃圖同一個方向）。拖曳把手改變順序，滑鼠、觸控都可以；
 * 用鍵盤時把手上按上下鍵。原本那一層的裝置會跟著走（存檔時送 level_order）。
 */
import { computed, nextTick, onBeforeUnmount, ref } from "vue";
import { NInputNumber } from "naive-ui";
import { useI18n } from "vue-i18n";
import { levelEditOrder } from "@/utils/rackSlots";
import { moveLevelRow, type LevelRow } from "@/utils/levelRows";

const props = defineProps<{ rows: LevelRow[]; numbering?: string | null; editing?: boolean }>();
const emit = defineEmits<{ "update:rows": [LevelRow[]] }>();
const { t } = useI18n();

/** 畫面由上而下 → rows 的索引 */
const order = computed(() => levelEditOrder(props.rows.length, props.numbering));
/** 順序或層數變了才標「原第 N 層」，平常不佔位置 */
const changed = computed(() => !!props.editing && props.rows.some((r, i) => r.from !== i + 1));

const box = ref<HTMLElement | null>(null);
const dragging = ref<number | null>(null);          // 正在拖的那一列的 id
let pointerY = 0, raf = 0, scrolledAt = 0;

function move(id: number, toScreen: number) {
  const from = props.rows.findIndex((r) => r.id === id), to = order.value[toScreen];
  if (from >= 0 && to !== undefined && from !== to) emit("update:rows", moveLevelRow(props.rows, from, to));
}
/** 鍵盤：列換位置時 DOM 會搬動、焦點會掉，放回同一列的把手才能連續按 */
async function step(id: number, toScreen: number) {
  move(id, toScreen);
  await nextTick();
  const s = order.value.findIndex((i) => props.rows[i].id === id);
  const grip = box.value?.querySelectorAll<HTMLElement>(".level-row__grip")[s];
  grip?.focus();
  grip?.scrollIntoView({ block: "nearest" });
}
/** 游標在哪一列上就換到那一列；到了看得見的上下緣就一列一列往外捲（清單或整個視窗，看哪個被切到） */
function tick(now: number) {
  const el = box.value;
  if (dragging.value === null || !el) return;
  const kids = [...el.querySelectorAll<HTMLElement>(".level-row")];
  const r = el.getBoundingClientRect(), top = Math.max(r.top, 0), bottom = Math.min(r.bottom, window.innerHeight);
  const y = Math.min(Math.max(pointerY, top + 1), bottom - 1);
  // 取中心最近的一列：列與列之間有空隙，只認「剛好在列上」會停在差一列的地方
  let hit = 0, best = Infinity;
  kids.forEach((k, i) => {
    const b = k.getBoundingClientRect(), d = Math.abs((b.top + b.bottom) / 2 - y);
    if (d < best) { best = d; hit = i; }
  });
  move(dragging.value, hit);
  const edge = 28, dir = pointerY < top + edge ? -1 : pointerY > bottom - edge ? 1 : 0;
  if (dir && now - scrolledAt > 90) {
    scrolledAt = now;
    kids[Math.min(Math.max(hit + dir, 0), kids.length - 1)]?.scrollIntoView({ block: "nearest" });
  }
  raf = requestAnimationFrame(tick);
}
const onMove = (e: PointerEvent) => { pointerY = e.clientY; };
function stop() {
  dragging.value = null;
  cancelAnimationFrame(raf);
  window.removeEventListener("pointermove", onMove);
  window.removeEventListener("pointerup", stop);
  window.removeEventListener("pointercancel", stop);
}
function start(e: PointerEvent, id: number) {
  if (e.button !== 0) return;
  stop();
  pointerY = e.clientY; dragging.value = id;
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", stop);
  window.addEventListener("pointercancel", stop);
  raf = requestAnimationFrame(tick);
}
onBeforeUnmount(stop);

function setMm(i: number, v: number | null) {
  if (v === null) return;
  emit("update:rows", props.rows.map((r, j) => (j === i ? { ...r, mm: v } : r)));
}
</script>

<template>
  <div ref="box" class="level-rows">
    <div v-for="(i, s) in order" :key="rows[i].id" class="level-row" :class="{ 'is-dragging': dragging === rows[i].id }">
      <button type="button" class="level-row__grip" data-testid="level-grip"
              :title="t('racks.level_drag')" :aria-label="`${t('racks.level_n', { n: i + 1 })}：${t('racks.level_drag')}`"
              @pointerdown="start($event, rows[i].id)"
              @keydown.up.prevent="step(rows[i].id, s - 1)" @keydown.down.prevent="step(rows[i].id, s + 1)">⠿</button>
      <span class="level-row__label">{{ t("racks.level_n", { n: i + 1 }) }}</span>
      <n-input-number :value="rows[i].mm" :min="10" :max="1000" :step="10" size="small"
                      style="flex: 1 1 0; min-width: 0" @update:value="(v: number | null) => setMm(i, v)">
        <template #suffix>mm</template>
      </n-input-number>
      <span v-if="changed" class="level-row__from" :class="{ 'is-new': rows[i].from === null }" data-testid="level-from">{{
        rows[i].from === null ? t("racks.level_new") : t("racks.level_was", { n: rows[i].from }) }}</span>
    </div>
  </div>
</template>

<style scoped>
.level-rows { display: flex; flex-direction: column; gap: 6px; max-height: 340px; overflow-y: auto;
  overflow-anchor: none; /* 列換位置時瀏覽器會自己調捲動位置，跟拖曳互相拉扯 */ }
.level-row { display: flex; align-items: center; gap: 8px; border-radius: 6px; }
.level-row.is-dragging { background: rgba(24, 160, 88, .16); }
.level-row__grip { flex: none; padding: 4px 6px; border: 0; background: none; color: inherit; font-size: 14px; line-height: 1; opacity: .55;
  cursor: grab; touch-action: none; user-select: none; border-radius: 4px; }
.level-row__grip:hover, .level-row__grip:focus-visible { opacity: 1; }
.is-dragging .level-row__grip { cursor: grabbing; }
.level-row__label { flex: 0 0 62px; font-size: 12px; opacity: 0.7; }
.level-row__from { flex: 0 0 68px; font-size: 11px; opacity: .7; }
.level-row__from.is-new { color: var(--primary-color, #18a058); opacity: 1; }
</style>
