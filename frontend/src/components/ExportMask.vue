<script setup lang="ts">
/** 匯出中：整個畫面蓋一層灰色並轉圈，做完自動解除。狀態由 useExportBusy 統一管理，每一頁的匯出都一樣。 */
import { useI18n } from "vue-i18n";
import { exportMask } from "@/composables/useExportBusy";

const { t } = useI18n();
</script>

<template>
  <Teleport to="body">
    <div v-if="exportMask" class="export-mask" role="status" aria-live="assertive" data-testid="export-mask">
      <div class="export-mask__box"><i class="export-mask__spin" aria-hidden="true" />{{ t("common.exporting") }}</div>
    </div>
  </Teleport>
</template>

<style scoped>
.export-mask { position: fixed; inset: 0; z-index: 9000; display: flex; align-items: center; justify-content: center; background: rgba(71, 79, 92, 0.5); cursor: progress; }
.export-mask__box {
  display: flex; align-items: center; gap: 14px; padding: 18px 28px; border-radius: 12px; font-size: 16px; font-weight: 600;
  background: #fff; color: #1f2937; box-shadow: 0 12px 40px rgba(15, 23, 42, 0.28);
}
html[data-theme="dark"] .export-mask__box { background: #1a2638; color: #e8f0fb; }
/* 只動 transform：產檔時主執行緒在忙，轉圈由合成器畫，不會停住 */
.export-mask__spin { width: 24px; height: 24px; border-radius: 50%; border: 3px solid rgba(24, 160, 88, 0.25); border-top-color: #18a058; will-change: transform; animation: export-spin 0.8s linear infinite; }
@keyframes export-spin { to { transform: rotate(360deg); } }
</style>
