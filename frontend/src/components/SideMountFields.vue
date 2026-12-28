<script setup lang="ts">
/** 直立安裝的欄位：哪一側、第幾排、下緣與長度、電源線出口、裝在哪一面。裝置表單與機櫃頁共用。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NFormItem, NInputNumber, NSelect } from "naive-ui";
import type { SideMount } from "@/utils/sideMount";

const props = defineProps<{ value: SideMount; rackHeight?: number }>();
const emit = defineEmits<{ (e: "update:value", v: SideMount): void }>();
const { t } = useI18n();
const set = (v: Partial<SideMount>) => emit("update:value", { ...props.value, ...v });
const sides = computed(() => (["left", "right"] as const).map((v) => ({ value: v, label: t(`devices.side_${v}`) })));
const cols = computed(() => [0, 1, 2].map((v) => ({ value: v, label: v ? t("devices.side_col_n", { n: v + 1 }) : t("devices.side_col_1") })));
const cords = computed(() => [{ value: "up", label: t("devices.side_cord_up") }, { value: "down", label: t("devices.side_cord_down") }]);
const faces = computed(() => [{ value: "rear", label: t("devices.rack_face_rear") }, { value: "front", label: t("devices.rack_face_front") }]);
</script>

<template>
  <div class="smf" data-testid="side-mount-fields">
    <n-form-item :label="t('devices.rack_face')"><n-select :value="value.rack_face" :options="faces" @update:value="(v: 'front' | 'rear') => set({ rack_face: v })" /></n-form-item>
    <n-form-item :label="t('devices.side_which')"><n-select :value="value.side_mount" :options="sides" data-testid="side-which" @update:value="(v: 'left' | 'right') => set({ side_mount: v })" /></n-form-item>
    <n-form-item :label="t('devices.side_col')"><n-select :value="value.side_col" :options="cols" data-testid="side-col" @update:value="(v: number) => set({ side_col: v })" /></n-form-item>
    <n-form-item :label="t('devices.side_u')"><n-input-number :value="value.side_u" :min="1" :max="rackHeight ?? 99" :precision="0" @update:value="(v: number | null) => set({ side_u: v ?? 1 })" /></n-form-item>
    <n-form-item :label="t('devices.side_len')"><n-input-number :value="value.side_len" :min="1" :max="99" :precision="0" data-testid="side-len" @update:value="(v: number | null) => set({ side_len: v ?? 1 })" /></n-form-item>
    <n-form-item :label="t('devices.side_cord')"><n-select :value="value.side_flip ? 'down' : 'up'" :options="cords" data-testid="side-cord" @update:value="(v: string) => set({ side_flip: v === 'down' })" /></n-form-item>
    <p>{{ t("devices.side_hint") }}</p>
  </div>
</template>

<style scoped>
.smf { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0 12px; width: 100%; }
.smf > p { grid-column: 1 / -1; margin: -6px 0 12px; font-size: 12px; opacity: .65; }
@media (max-width: 560px) { .smf { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
