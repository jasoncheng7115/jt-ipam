<script setup lang="ts">
/** 放大看一個型號的設備圖：正面與背面，有前蓋板的多一張蓋上的樣子。`model` 有值就打開。 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NIcon, NModal, NSelect, NSpace } from "naive-ui";
import { getLibraryEntry } from "@/api/deviceModels";
import ModelFaceplate from "@/components/ModelFaceplate.vue";
import ModelPhoto from "@/components/ModelPhoto.vue";
import PlateExportButton from "@/components/PlateExportButton.vue";
import PlateStylePicker from "@/components/PlateStylePicker.vue";
import UprightPlate from "@/components/UprightPlate.vue";
import { layoutLabel } from "@/composables/layoutLabel";
import { isTall, isUpright, layoutsOf, loadPlates, type PlateModel } from "@/faceplate";
import { usePlateStyle } from "@/composables/usePlateStyle";
import { CancelIcon, EyeIcon } from "@/icons";

/** 站台的型號（可能有自己上傳的照片），或型號庫的一筆（清單上沒帶規格時自己去讀） */
export interface ZoomModel {
  manufacturer: string; model: string; u_height: number; slug?: string; components?: PlateModel["components"] | null;
  id?: string; has_front_image?: boolean; has_rear_image?: boolean; updated_at?: string | null;
}
const props = defineProps<{ model: ZoomModel | null }>();
const emit = defineEmits<{ (e: "close"): void }>();
const { t } = useI18n();
const shown = ref<ZoomModel | null>(null), spec = ref<PlateModel | null>(null), bezel = ref(false), failed = ref(false);
watch(() => props.model, async (m) => {
  if (!m) return;
  shown.value = m; bezel.value = false; failed.value = false; pick.value = {};
  spec.value = null;
  if (m.components) { const own = { ...m, components: m.components }; await loadPlates(m.manufacturer).catch(() => undefined); if (props.model === m) spec.value = own; return; }
  if (!m.slug) return;
  try { const e = await getLibraryEntry(m.slug); if (props.model === m && e.components) spec.value = { ...e, components: e.components }; }
  catch { failed.value = true; }
}, { immediate: true });
const title = computed(() => (shown.value ? `${shown.value.manufacturer} ${shown.value.model}` : ""));
/** 同一型號的硬碟配置（2.5 吋 24 顆、3.5 吋 12 顆……）：選了就換圖，蓋板後面看到的也跟著換 */
const pick = ref<{ front?: string; rear?: string }>({});
const choices = computed(() => (["front", "rear"] as const).flatMap((side) => {
  const all = spec.value ? layoutsOf(spec.value, side) : [];
  return all.length > 1 ? [{ side, value: pick.value[side] ?? all[0].key, options: all.map((x) => ({ value: x.key, label: layoutLabel(x.key, t) })) }] : [];
}));
/** 高的設備正面與背面左右並排（使用者 2026-12-28） */
const beside = computed(() => !!spec.value && isTall(spec.value));
/** 直立裝的長條 PDU：立起來看。有上傳照片的照原樣排 */
const upright = computed(() => !!spec.value && isUpright(spec.value) && !photo("front") && !photo("rear"));
const fit = computed<[string, string]>(() => ["100%", beside.value ? "58vh" : "46vh"]);
const photo = (side: "front" | "rear") => !!shown.value?.id && !!(side === "front" ? shown.value.has_front_image : shown.value.has_rear_image);
const { plateStyle } = usePlateStyle(), box = ref<HTMLElement | null>(null);
</script>

<template>
  <n-modal :show="!!model" preset="card" style="width: min(1240px, 96vw)" @update:show="(v: boolean) => { if (!v) emit('close'); }">
    <template #header><span class="pz-title"><n-icon :size="20"><EyeIcon /></n-icon>{{ title }}<small v-if="shown">{{ shown.u_height }}U</small></span></template>
    <div v-if="spec && choices.length" class="pz-pick" data-testid="plate-zoom-layout">
      <label v-for="c in choices" :key="c.side">{{ t(c.side === "front" ? "devices.front_layout" : "devices.rear_layout") }}
        <n-select :value="c.value" :options="c.options" size="small" :consistent-menu-width="false" @update:value="(v: string) => { pick = { ...pick, [c.side]: v }; }" /></label>
    </div>
    <div ref="box"><UprightPlate v-if="spec && upright" :model="spec" :layout="pick" height="68vh" data-testid="plate-zoom" />
    <div v-else-if="spec" class="pz" :class="{ beside }" data-testid="plate-zoom">
      <figure v-if="bezel" :data-face="t('device_models.face_bezel')"><figcaption>{{ t("device_models.face_bezel") }}</figcaption><ModelFaceplate :model="spec" side="front" bezel :fit="fit" :layout="pick" :bezel-set="true" /></figure>
      <figure v-for="s in (['front', 'rear'] as const)" :key="s" :data-face="t(s === 'front' ? 'racks.face_front' : 'racks.face_rear')">
        <figcaption>{{ t(s === "front" ? "racks.face_front" : "racks.face_rear") }}</figcaption>
        <ModelPhoto v-if="photo(s) && !pick[s]" :model-id="shown!.id!" :side="s" :alt="title" :version="shown!.updated_at" />
        <ModelFaceplate v-else :model="spec" :side="s" :fit="fit" :layout="pick" :bezel-set="true" @bezel="(v: boolean) => { if (v && s === 'front') bezel = true; }" />
      </figure>
    </div>
    <div v-else>{{ t(failed ? "device_models.zoom_failed" : "common.loading") }}</div></div>
    <p class="pz-note">{{ t("device_models.plate_own") }} {{ t("device_models.plate_notice") }}</p>
    <n-space justify="end">
      <plate-style-picker />
      <PlateExportButton :from="box" :model="title" :disabled="!spec || plateStyle === 'off'" />
      <n-button data-testid="plate-zoom-close" @click="emit('close')"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.close") }}</n-button>
    </n-space>
  </n-modal>
</template>

<style scoped>
.pz-title { display: inline-flex; align-items: center; gap: 8px; }
.pz-title small { opacity: .6; font-weight: 400; }
.pz { display: flex; flex-direction: column; gap: 14px; max-height: 68vh; overflow: auto; }
.pz-pick { display: flex; flex-wrap: wrap; gap: 8px 20px; margin-bottom: 12px; }
.pz-pick label { display: inline-flex; white-space: nowrap; align-items: center; gap: 8px; font-size: 13px; }
.pz-pick :deep(.n-select) { min-width: 190px; }
.pz figure { margin: 0; }
.pz figcaption { font-size: 12px; opacity: .65; margin-bottom: 4px; }
/* 機架式的撐滿寬度；高的（NAS、直立主機、無線基地台）不超過畫面高度 */
.pz :deep(img) { width: 100%; max-height: 46vh; }
/* 並排：兩張以上一起放得下，窄的畫面自動換行 */
.pz.beside { flex-flow: row wrap; justify-content: center; }
/* 高度不同的（正面有天線、背面只有機身）下緣對齊，像放在同一個桌面上 */
.pz.beside figure { flex: 1 1 260px; max-width: 580px; display: flex; flex-direction: column; }
.pz.beside figcaption + * { margin-top: auto; }
.pz.beside :deep(img) { max-height: 58vh; }
.pz-note { font-size: 12px; opacity: .65; margin: 12px 0; }
</style>
