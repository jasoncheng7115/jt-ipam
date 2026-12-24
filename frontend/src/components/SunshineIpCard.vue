<script setup lang="ts">
/** IP 詳細頁的 Sunshine 卡片：可以開的項目、配對狀態、誰在用。能連的人或已經有設定時才出現。 */
import { computed, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { NAlert, NButton, NCard, NIcon, NTag } from "naive-ui";
import { Sunshine, sunshineRoute, type SunshineHost } from "@/api/sunshineAdmin";
import SunshineApps from "@/components/SunshineApps.vue";
import SunshineSessions from "@/components/SunshineSessions.vue";
import SunshineSetupModal from "@/components/SunshineSetupModal.vue";
import { PendingIcon as RecordsIcon, SettingsIcon, SunshineIcon } from "@/icons";
import { openInNewTab } from "@/utils/openInNewTab";
import type { IPAddress } from "@/types";

const props = defineProps<{ address: Pick<IPAddress, "id" | "ip"> }>();
const emit = defineEmits<{ (e: "changed"): void }>();
const { t } = useI18n();
const router = useRouter();
const host = ref<SunshineHost | null>(null);
const setup = ref(false);
const history = ref(false);
const shown = computed(() => !!host.value && (host.value.can_connect || !!host.value.config));
const state = computed(() => host.value?.config?.pair_state ?? (host.value?.paired ? "paired" : "unpaired"));

async function load() {
  try { host.value = await Sunshine.host(props.address.id); }
  catch { host.value = null; }                                    // 看不到就不顯示這張卡片
}
function changed(h: SunshineHost) { host.value = h; emit("changed"); }
function start(profile: string) { openInNewTab(router.resolve(sunshineRoute(props.address, profile)).href); }
onMounted(load);
</script>

<template>
  <n-card v-if="shown && host" size="small" data-testid="sunshine-card">
    <template #header>
      <span class="head"><n-icon :component="SunshineIcon" :size="18" /> Sunshine</span>
      <n-tag size="small" type="warning" :bordered="false" style="margin-left: 6px">Beta</n-tag>
    </template>
    <div class="body">
      <div class="bar">
        <n-tag size="small" :bordered="false" :type="state === 'paired' ? 'success' : state === 'frozen' ? 'error' : 'default'">
          {{ t(`sunshine.pair_${state}`) }}
        </n-tag>
        <n-tag v-if="host.config && !host.config.enabled" size="small" :bordered="false">{{ t("sunshine.host_off") }}</n-tag>
        <span v-if="host.host_name">{{ host.host_name }}</span>
        <span style="flex: 1" />
        <n-button v-if="host.can_manage" size="small" data-testid="sunshine-settings" @click="setup = true">
          <template #icon><n-icon><SettingsIcon /></n-icon></template>{{ t("sunshine.settings") }}
        </n-button>
        <n-button size="small" quaternary @click="history = !history">
          <template #icon><n-icon><RecordsIcon /></n-icon></template>{{ t(history ? "sunshine.hide_sessions" : "sunshine.show_sessions") }}
        </n-button>
      </div>
      <n-alert v-if="!host.site_enabled" type="warning" :bordered="false">{{ t("sunshine.site_off") }}</n-alert>
      <n-alert v-if="host.config?.frozen_reason" type="error" :bordered="false">
        {{ t(`sunshine.frozen_${host.config.frozen_reason}`, { ip: host.config.paired_address ?? "" }) }}
      </n-alert>
      <SunshineApps v-if="host.can_connect" :host="host" @start="start" />
      <div v-else class="hint">{{ t("sunshine.not_on_list") }}</div>
      <SunshineSessions v-if="history" :address-id="address.id" @changed="load" />
    </div>
    <SunshineSetupModal v-if="host.can_manage" v-model:show="setup" :address-id="address.id"
                        :ip="String(address.ip).split('/')[0]" @changed="changed" />
  </n-card>
</template>

<style scoped>
.head { display: inline-flex; align-items: center; gap: 8px; }
.body { display: flex; flex-direction: column; gap: 12px; }
.bar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.hint { font-size: 12px; opacity: .7; line-height: 1.6; }
</style>
