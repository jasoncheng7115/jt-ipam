<script setup lang="ts">
/** 機櫃圖上的名稱標籤要不要蓋在設備圖上。只在有設備圖時才有意義。 */
import { useI18n } from "vue-i18n";
import { NButton, NIcon } from "naive-ui";
import { usePlateStyle } from "@/composables/usePlateStyle";
import { EyeIcon, EyeOffIcon } from "@/icons";

defineProps<{ size?: "tiny" | "small" | "medium" }>();
const { t } = useI18n();
const { plateStyle, showNames, setShowNames } = usePlateStyle();
</script>

<template>
  <n-button v-if="plateStyle !== 'off'" :size="size ?? 'medium'" :title="t('rack_diagram.names_hint')" data-testid="rack-names" :aria-pressed="showNames"
            @click="setShowNames(!showNames)">
    <template #icon><n-icon><component :is="showNames ? EyeOffIcon : EyeIcon" /></n-icon></template>
    {{ t(showNames ? "rack_diagram.names_hide" : "rack_diagram.names_show") }}
  </n-button>
</template>
