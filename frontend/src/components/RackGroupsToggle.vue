<script setup lang="ts">
/** 機櫃右邊的群組括線與標籤要不要顯示。跟設備圖無關，所以「不顯示設備圖」時也有這顆。 */
import { useI18n } from "vue-i18n";
import { NButton, NIcon } from "naive-ui";
import { usePlateStyle } from "@/composables/usePlateStyle";
import { EyeIcon, EyeOffIcon } from "@/icons";

defineProps<{ size?: "tiny" | "small" | "medium" }>();
const { t } = useI18n();
const { showGroups, setShowGroups } = usePlateStyle();
</script>

<template>
  <n-button :size="size ?? 'medium'" :title="t('rack_diagram.groups_hint')" data-testid="rack-groups" :aria-pressed="showGroups"
            @click="setShowGroups(!showGroups)">
    <template #icon><n-icon><component :is="showGroups ? EyeOffIcon : EyeIcon" /></n-icon></template>
    {{ t(showGroups ? "rack_diagram.groups_hide" : "rack_diagram.groups_show") }}
  </n-button>
</template>
