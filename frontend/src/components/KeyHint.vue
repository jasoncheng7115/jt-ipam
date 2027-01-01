<script setup lang="ts">
/** 操作說明：文字裡的 `[[Ctrl]]` 畫成按鍵的樣子（跟 AI 對話輸入框下方的說明同一種）。 */
import { computed } from "vue";

const props = defineProps<{ text: string }>();
const parts = computed(() => props.text.split(/(\[\[.+?\]\])/).filter(Boolean).map((s) => (s.startsWith("[[") ? { key: true, s: s.slice(2, -2) } : { key: false, s })));
</script>

<template>
  <span class="key-hint"><template v-for="(p, i) in parts" :key="i"><kbd v-if="p.key">{{ p.s }}</kbd><template v-else>{{ p.s }}</template></template></span>
</template>

<style scoped>
.key-hint { line-height: 1.9; }
kbd {
  display: inline-block; margin: 0 2px; padding: 1px 6px; font: 600 11px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; white-space: nowrap;
  border: 1px solid rgba(127, 127, 127, 0.45); border-bottom-width: 2px; border-radius: 4px; background: rgba(127, 127, 127, 0.1);
}
</style>
