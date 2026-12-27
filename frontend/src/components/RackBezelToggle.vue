<script setup lang="ts">
/** 機櫃圖上，有裝前蓋板的設備要蓋上還是打開。單一台的切換在設備圖右上角。 */
import { useI18n } from "vue-i18n";
import { NButton, NIcon } from "naive-ui";
import { usePlateStyle } from "@/composables/usePlateStyle";
import { EyeIcon, EyeOffIcon } from "@/icons";

defineProps<{ size?: "tiny" | "small" | "medium" }>();
const { t } = useI18n();
const { plateStyle, showBezels, setShowBezels } = usePlateStyle();
</script>

<template>
  <n-button v-if="plateStyle !== 'off'" :size="size ?? 'medium'" :title="t('rack_diagram.bezels_hint')" data-testid="rack-bezels" :aria-pressed="showBezels"
            @click="setShowBezels(!showBezels)">
    <template #icon><n-icon><component :is="showBezels ? EyeOffIcon : EyeIcon" /></n-icon></template>
    {{ t(showBezels ? "rack_diagram.bezels_hide" : "rack_diagram.bezels_show") }}
  </n-button>
</template>
