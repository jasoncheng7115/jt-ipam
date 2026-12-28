<script setup lang="ts">
/** 編輯模式側邊的「未擺放機櫃」：滑鼠拖進平面圖，或點一下放到空位（手機用點的）。 */
import { onBeforeUnmount, ref } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NIcon } from "naive-ui";
import { AutoArrangeIcon, OkIcon, RacksIcon } from "@/icons";

defineProps<{ racks: { id: string; name: string; text: string }[]; total: number }>();
const emit = defineEmits<{
  (e: "place", id: string): void; (e: "arrange"): void;
  /** 拖著走：放開時 done＝true */ (e: "drag", id: string, x: number, y: number, done: boolean): void; (e: "drag-cancel"): void;
}>();
const { t } = useI18n();
let from: { id: string; x: number; y: number } | null = null;
const dragging = ref(false);
/** 剛拖完會再收到一次 click，那一次不算 */
let justDragged = false;

function down(id: string, ev: PointerEvent) {
  justDragged = false;
  if (ev.pointerType === "touch" || ev.button !== 0) return;
  from = { id, x: ev.clientX, y: ev.clientY };
  window.addEventListener("pointermove", move); window.addEventListener("pointerup", up); window.addEventListener("pointercancel", stop);
  window.addEventListener("keydown", esc);
}
function move(ev: PointerEvent) {
  if (!from) return;
  if (!dragging.value && Math.hypot(ev.clientX - from.x, ev.clientY - from.y) < 5) return;
  dragging.value = true; emit("drag", from.id, ev.clientX, ev.clientY, false);
}
function up(ev: PointerEvent) {
  if (from && dragging.value) { justDragged = true; emit("drag", from.id, ev.clientX, ev.clientY, true); }
  clean();
}
function stop() { if (dragging.value) emit("drag-cancel"); clean(); }
function esc(ev: KeyboardEvent) { if (ev.key === "Escape") stop(); }
function clean() {
  from = null; dragging.value = false;
  window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); window.removeEventListener("pointercancel", stop);
  window.removeEventListener("keydown", esc);
}
function click(id: string) { if (justDragged) { justDragged = false; return; } emit("place", id); }
onBeforeUnmount(clean);
</script>

<template>
  <div class="tray" :class="{ done: !racks.length }">
    <template v-if="racks.length">
      <div class="tray-label">{{ t("racks.fp_unplaced_count", { n: racks.length }) }}</div>
      <n-button size="small" block :title="t('floorplan.arrange_hint')" data-testid="fp-arrange-tray" @click="emit('arrange')">
        <template #icon><n-icon><AutoArrangeIcon /></n-icon></template>{{ t("floorplan.arrange") }}
      </n-button>
      <div class="tray-hint">{{ t("floorplan.tray_hint") }}</div>
      <div class="list">
        <button v-for="r in racks" :key="r.id" type="button" class="chip" :title="r.name" :data-testid="`fp-tray-${r.name}`"
                @pointerdown="down(r.id, $event)" @click="click(r.id)">
          <n-icon :size="15"><RacksIcon /></n-icon><span class="nm">{{ r.name }}</span><span class="sz">{{ r.text }}</span>
        </button>
      </div>
    </template>
    <div v-else class="empty"><n-icon :size="16"><OkIcon /></n-icon><span>{{ total ? t("floorplan.tray_done") : t("floorplan.tray_none") }}</span></div>
  </div>
</template>

<style scoped>
.tray {
  display: flex; flex-direction: column; gap: 8px; width: 196px; flex: none; min-height: 0; box-sizing: border-box;
  padding: 10px; border: 1px solid rgba(127, 127, 127, 0.25); border-radius: 10px; user-select: none; -webkit-user-select: none;
}
.tray-label { font-size: 13px; font-weight: 650; color: #8a5300; }
html[data-theme="dark"] .tray-label { color: #fbbf24; }
.tray-hint { font-size: 12px; opacity: 0.72; line-height: 1.5; }
.list { display: flex; flex-direction: column; gap: 6px; overflow: auto; min-height: 0; }
.chip {
  display: flex; align-items: center; gap: 7px; padding: 6px 8px; font: inherit; font-size: 13px; color: inherit; text-align: left; cursor: grab;
  background: rgba(127, 127, 127, 0.08); border: 1px solid rgba(127, 127, 127, 0.28); border-radius: 7px; touch-action: manipulation; flex: none;
}
.chip:hover, .chip:focus-visible { border-color: #18a058; outline: none; background: rgba(24, 160, 88, 0.1); }
.nm { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; }
.sz { font-size: 11px; opacity: 0.7; white-space: nowrap; }
.empty { display: flex; gap: 6px; align-items: flex-start; font-size: 13px; opacity: 0.75; line-height: 1.5; }
.empty .n-icon { margin-top: 2px; color: #18a058; }
@media (max-width: 768px) {
  .tray { width: 100%; }
  .list { flex-flow: row wrap; max-height: 150px; }
  .chip { max-width: 100%; }
}
</style>
