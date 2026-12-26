<script setup lang="ts">
/**
 * 另開分頁的全頁遠端畫面播放器。網址帶 IP 的 id，query 的 profile 是要開的項目編號、ip 只用來顯示。
 * 權限由後端在換票券時判斷，這裡不先查 IP。
 */
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { useI18n } from "vue-i18n";
import { NAlert, NResult } from "naive-ui";
import { createSunshineSession, sunshineWsUrl } from "@/api/sunshine";
import SunshineScreen from "@/components/SunshineScreen.vue";
import type { StreamLimits } from "@/sunweb/quality";
import { relayUnreachable, reloadOnce, watchCsp, type RelayOffer } from "@/utils/relayWs";

const route = useRoute();
const { t } = useI18n();
const first = (v: unknown) => (typeof v === "string" ? v : Array.isArray(v) && typeof v[0] === "string" ? v[0] : "");
const profile = computed(() => first(route.query.profile));
const ip = computed(() => first(route.query.ip));

/** 這台 PC 的上限：選單只列得到的解析度與更新率 */
const limits = ref<StreamLimits>();
const hostOs = ref<string | null>(null);

/** 經由哪個轉送節點；直接由 jt-ipam 處理時是 null */
const relay = ref<RelayOffer | null>(null);
const blocked = ref(false);
const title = computed(() => (relay.value ? `${ip.value} · ${t("relayNodes.via")} ${relay.value.name}` : ip.value));
let unwatch: (() => void) | undefined;
onBeforeUnmount(() => unwatch?.());

async function requestTicket() {
  const s = await createSunshineSession(String(route.params.id), profile.value);
  const m = s.limits;
  if (m) limits.value = { maxWidth: m.width, maxHeight: m.height, maxFps: m.fps, maxBitrateKbps: m.bitrate_kbps };
  hostOs.value = s.host_os ?? null;
  unwatch?.();
  unwatch = undefined;
  relay.value = s.relay ?? null;
  if (!s.relay) return { ticket: s.ticket, wsUrl: sunshineWsUrl(s.ws_path) };
  // 這一頁在節點啟用之前就開著：瀏覽器會擋下連線，重新載入一次拿到新的安全設定
  const { url } = s.relay;
  unwatch = watchCsp(url, () => { if (!reloadOnce()) blocked.value = true; });
  return { ticket: s.ticket, wsUrl: url };
}

onMounted(() => { if (ip.value) document.title = `Sunshine · ${ip.value}`; });
</script>

<template>
  <div class="sun-page">
    <n-result v-if="!profile" status="404" :title="t('sunweb.err_link')" />
    <n-alert v-if="blocked && relay" type="error" class="relay-blocked" data-testid="sun-relay-blocked">
      {{ relayUnreachable(relay.name, relay.url, true) }}
    </n-alert>
    <SunshineScreen v-if="profile" :title="title" :limits="limits" :host-os="hostOs" :request-ticket="requestTicket" />
  </div>
</template>

<style scoped>
/* 獨立全頁 route（不在 MainLayout 內），需自己跟著主題上底色。 */
.sun-page { position: fixed; inset: 0; display: flex; flex-direction: column;
  padding: 16px; box-sizing: border-box; overflow: hidden; background: #eef1f8; color: #1f2937; }
.relay-blocked { flex: none; margin-bottom: 12px; }
html[data-theme="dark"] .sun-page { background: #070b14; color: #e8f0fb; }
</style>
