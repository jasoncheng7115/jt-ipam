<script setup lang="ts">
/**
 * 另開分頁的全頁遠端畫面播放器。網址帶 IP 的 id，query 的 profile 是要開的項目編號、ip 只用來顯示。
 * 權限由後端在換票券時判斷，這裡不先查 IP。
 */
import { computed, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { useI18n } from "vue-i18n";
import { NResult } from "naive-ui";
import { createSunshineSession, sunshineWsUrl } from "@/api/sunshine";
import SunshineScreen from "@/components/SunshineScreen.vue";
import type { StreamLimits } from "@/sunweb/quality";

const route = useRoute();
const { t } = useI18n();
const first = (v: unknown) => (typeof v === "string" ? v : Array.isArray(v) && typeof v[0] === "string" ? v[0] : "");
const profile = computed(() => first(route.query.profile));
const ip = computed(() => first(route.query.ip));

/** 這台 PC 的上限：選單只列得到的解析度與更新率 */
const limits = ref<StreamLimits>();
const hostOs = ref<string | null>(null);

async function requestTicket() {
  const s = await createSunshineSession(String(route.params.id), profile.value);
  const m = s.limits;
  if (m) limits.value = { maxWidth: m.width, maxHeight: m.height, maxFps: m.fps, maxBitrateKbps: m.bitrate_kbps };
  hostOs.value = s.host_os ?? null;
  return { ticket: s.ticket, wsUrl: sunshineWsUrl(s.ws_path) };
}

onMounted(() => { if (ip.value) document.title = `Sunshine · ${ip.value}`; });
</script>

<template>
  <div class="sun-page">
    <n-result v-if="!profile" status="404" :title="t('sunweb.err_link')" />
    <SunshineScreen v-else :title="ip" :limits="limits" :host-os="hostOs" :request-ticket="requestTicket" />
  </div>
</template>

<style scoped>
/* 獨立全頁 route（不在 MainLayout 內），需自己跟著主題上底色。 */
.sun-page { position: fixed; inset: 0; display: flex; flex-direction: column;
  padding: 16px; box-sizing: border-box; overflow: hidden; background: #eef1f8; color: #1f2937; }
html[data-theme="dark"] .sun-page { background: #070b14; color: #e8f0fb; }
</style>
