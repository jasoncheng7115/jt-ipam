<script setup lang="ts">
/** 機櫃圖上的名稱標籤靠左、置中還是靠右。只影響自己的瀏覽器，全站預設在系統設定。 */
import { useI18n } from "vue-i18n";
import { NButton, NButtonGroup, NIcon } from "naive-ui";
import { usePlateStyle } from "@/composables/usePlateStyle";
import { AlignCenterIcon, AlignLeftIcon, AlignRightIcon } from "@/icons";

defineProps<{ size?: "tiny" | "small" | "medium"; /** 這一排有設備圖：名稱藏起來時就不必選對齊 */ hasPhotos?: boolean }>();
const { t } = useI18n();
const { plateStyle, showNames, nameAlign, setNameAlign } = usePlateStyle();
const CHOICES = [["left", AlignLeftIcon], ["center", AlignCenterIcon], ["right", AlignRightIcon]] as const;
</script>

<template>
  <n-button-group v-if="showNames || !hasPhotos || plateStyle === 'off'" :size="size ?? 'medium'" data-testid="rack-name-align">
    <n-button v-for="[v, icon] in CHOICES" :key="v" :type="nameAlign === v ? 'primary' : 'default'" :ghost="nameAlign === v" :title="t(`rack_diagram.name_${v}`)" :aria-label="t(`rack_diagram.name_${v}`)"
              :aria-pressed="nameAlign === v" :data-testid="`rack-name-${v}`" @click="setNameAlign(v)"><template #icon><n-icon><component :is="icon" /></n-icon></template></n-button>
  </n-button-group>
</template>
