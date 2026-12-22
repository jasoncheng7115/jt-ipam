<script setup lang="ts">
/** 從外面連要不要先登入（Cloudflare Access）：滑過看是哪個應用程式、哪些路徑不一樣。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NTag, NTooltip } from "naive-ui";
import type { CfLogin } from "@/api/cloudflare";
import { LOGIN_TONE, loginLines, loginText, type LoginState } from "@/utils/cloudflareAccess";

const props = defineProps<{ state: LoginState; login?: CfLogin | null; /** 補充說明，例如 cloudflared 也會檢查 */ note?: string }>();
const { t } = useI18n();
const lines = computed(() => [...loginLines(props.state, props.login, t), ...(props.note ? [props.note] : [])]);
</script>

<template>
  <n-tooltip>
    <template #trigger>
      <n-tag size="tiny" :type="LOGIN_TONE[state]" :bordered="false" style="cursor: help" data-testid="cf-login" :data-state="state">
        {{ loginText(state, t) }}
      </n-tag>
    </template>
    <div style="max-width: 360px"><div v-for="(l, i) in lines" :key="i">{{ l }}</div></div>
  </n-tooltip>
</template>
