<script setup lang="ts">
/** 房間尺寸與底圖。尺寸與透明度按「套用」後還是跟機櫃位置一起存；底圖的上傳與移除是立即的。 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NButton, NCheckbox, NIcon, NInputNumber, NModal, NPopconfirm, NSlider, NSpace } from "naive-ui";
import { CancelIcon, DeleteIcon, SaveIcon, UploadIcon } from "@/icons";
import { TILE } from "@/utils/floorplan";

const props = defineProps<{
  show: boolean; room: { w: number; h: number } | null; suggested: { w: number; h: number };
  image: { url: string; w: number; h: number } | null; opacity: number; /** 第一次設定（還沒有任何配置） */ first: boolean; busy: boolean;
}>();
const emit = defineEmits<{
  (e: "update:show", v: boolean): void; (e: "upload"): void; (e: "remove"): void;
  (e: "apply", v: { room: { w: number; h: number } | null; opacity: number }): void;
}>();
const { t } = useI18n();
const w = ref<number | null>(null), h = ref<number | null>(null), op = ref(100), lock = ref(true);
const m = (mm: number) => Math.round(mm / 10) / 100;
watch(() => props.show, (v) => {
  if (!v) return;
  // 有底圖、還沒設尺寸：不要預填，讓人看著底圖填真正的寬度
  const r = props.room ?? (props.image ? null : props.suggested);
  w.value = r ? m(r.w) : null; h.value = r ? m(r.h) : null; op.value = props.opacity;
  lock.value = !!props.image && (!r || Math.abs(r.h / r.w - props.image.h / props.image.w) < 0.02);
}, { immediate: true });
watch(() => props.image, (v, old) => { if (v && !old) { lock.value = !props.room; follow(); } });
function follow() { if (lock.value && props.image && w.value) h.value = Math.round(((w.value * props.image.h) / props.image.w) * 100) / 100; }
const tiles = computed(() => (w.value && h.value ? { a: Math.round((w.value * 10_000) / TILE) / 10, b: Math.round((h.value * 10_000) / TILE) / 10 } : null));
/** 有底圖可以不設尺寸（照原本的方式擺）；沒有底圖就一定要有 */
const ok = computed(() => (w.value && h.value ? w.value >= 1 && w.value <= 200 && h.value >= 1 && h.value <= 200 : !!props.image && !w.value && !h.value));
function apply() {
  emit("apply", { room: w.value && h.value ? { w: Math.round(w.value * 1000), h: Math.round(h.value * 1000) } : null, opacity: op.value });
  emit("update:show", false);
}
</script>

<template>
  <n-modal :show="show" preset="card" :title="first ? t('floorplan.start') : t('floorplan.room_title')" style="width: min(520px, 94vw)" data-testid="fp-room-modal" @update:show="emit('update:show', $event)">
    <div class="sec">{{ t("floorplan.room_size") }}</div>
    <div class="size">
      <label>{{ t("floorplan.room_w") }}<n-input-number v-model:value="w" :min="1" :max="200" :step="0.6" :precision="2" clearable data-testid="fp-room-w" @update:value="follow"><template #suffix>m</template></n-input-number></label>
      <span class="x">×</span>
      <label>{{ t("floorplan.room_d") }}<n-input-number v-model:value="h" :min="1" :max="200" :step="0.6" :precision="2" clearable :disabled="lock && !!image" data-testid="fp-room-d"><template #suffix>m</template></n-input-number></label>
    </div>
    <n-checkbox v-if="image" v-model:checked="lock" style="margin-top: 8px" @update:checked="follow">{{ t("floorplan.lock_ratio") }}</n-checkbox>
    <div class="hint">{{ tiles ? t("floorplan.room_tiles", { a: tiles.a, b: tiles.b }) : image ? t("floorplan.room_none_hint") : t("floorplan.room_hint") }}</div>

    <div class="sec" style="margin-top: 18px">{{ t("floorplan.image") }}</div>
    <div v-if="image" class="thumb"><img :src="image.url" :alt="t('floorplan.image')" :style="{ opacity: op / 100 }" /></div>
    <div v-else class="hint" style="margin: 0 0 8px">{{ t("floorplan.image_hint") }}</div>
    <n-space align="center" :size="8">
      <n-button size="small" :loading="busy" :disabled="busy" @click="emit('upload')">
        <template #icon><n-icon><UploadIcon /></n-icon></template>{{ image ? t("racks.fp_replace") : t("racks.fp_upload") }}
      </n-button>
      <n-popconfirm v-if="image" @positive-click="emit('remove')">
        <template #trigger>
          <n-button size="small" type="error" ghost :disabled="busy"><template #icon><n-icon><DeleteIcon /></n-icon></template>{{ t("racks.fp_remove") }}</n-button>
        </template>
        {{ t("racks.fp_remove_confirm") }}
      </n-popconfirm>
    </n-space>
    <div v-if="image" class="op"><span>{{ t("floorplan.opacity") }}</span><n-slider v-model:value="op" :min="10" :max="100" :step="5" /><b>{{ op }}%</b></div>
    <n-alert v-if="image && !room && w && h" type="info" :show-icon="false" style="margin-top: 12px">{{ t("floorplan.scale_note") }}</n-alert>

    <template #footer>
      <n-space justify="end">
        <n-button @click="emit('update:show', false)"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
        <n-button type="primary" :disabled="!ok" data-testid="fp-room-apply" @click="apply"><template #icon><n-icon><SaveIcon /></n-icon></template>{{ first ? t("floorplan.start_go") : t("floorplan.apply") }}</n-button>
      </n-space>
    </template>
  </n-modal>
</template>

<style scoped>
.sec { font-weight: 600; margin-bottom: 8px; }
.size { display: flex; align-items: flex-end; gap: 10px; }
.size label { flex: 1; min-width: 0; font-size: 12px; display: grid; gap: 4px; }
.x { padding-bottom: 6px; opacity: 0.6; }
.hint { font-size: 12px; opacity: 0.68; margin-top: 6px; line-height: 1.6; }
.thumb { margin-bottom: 10px; border: 1px solid rgba(127, 127, 127, 0.25); border-radius: 8px; overflow: hidden; background: #fff; }
.thumb img { display: block; width: 100%; max-height: 200px; object-fit: contain; }
.op { display: grid; grid-template-columns: auto 1fr 44px; gap: 14px; align-items: center; margin-top: 12px; font-size: 13px; }
.op b { text-align: right; }
</style>
