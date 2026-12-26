<script setup lang="ts">
/** 設備圖要畫成擬真、單色線稿，還是不顯示。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NDropdown, NIcon } from "naive-ui";
import { usePlateStyle, type PlateChoice } from "@/composables/usePlateStyle";
import { EyeIcon, EyeOffIcon } from "@/icons";

defineProps<{ size?: "tiny" | "small" | "medium" }>();
const { t } = useI18n();
const { plateStyle, setPlateStyle } = usePlateStyle();
const options = computed(() => (["real", "line", "off"] as const).map((k) => ({ key: k, label: t(`device_models.plate_${k}`) })));
</script>

<template>
  <n-dropdown trigger="click" :options="options" :value="plateStyle" @select="(k: PlateChoice) => setPlateStyle(k)">
    <n-button :size="size ?? 'medium'" data-testid="plate-style">
      <template #icon><n-icon><component :is="plateStyle === 'off' ? EyeOffIcon : EyeIcon" /></n-icon></template>
      {{ t("device_models.plate_label", { s: t(`device_models.plate_${plateStyle}`) }) }}
    </n-button>
  </n-dropdown>
</template>
