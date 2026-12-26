<script setup lang="ts">
/** 系統設定 Sunshine 卡片的內容：全站開關、同時連線數、時間上限，以及 Gateway 有沒有在跑。改了就存。 */
import { onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NInputNumber, NSelect, NSwitch, NTag, useMessage } from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { Sunshine, type SunshineSettings, type SunshineSettingsRead } from "@/api/sunshineAdmin";

const { t } = useI18n();
const msg = useMessage();
const cfg = ref<SunshineSettingsRead | null>(null);
const saving = ref(false);
const numbers = [
  { key: "capacity", min: 1, max: 4 }, { key: "idle_minutes", min: 5, max: 240 }, { key: "max_minutes", min: 15, max: 1440 },
] as const;
const rates = [30, 60, 90, 120, 144, 240].map((v) => ({ label: `${v} fps`, value: v }));

onMounted(async () => {
  try { cfg.value = await Sunshine.settings(); } catch (e) { msg.error(apiErrMsg(e)); }
});
async function save(change: Partial<SunshineSettings>) {
  if (!cfg.value) return;
  const { enabled, capacity, idle_minutes, max_minutes, max_fps } = cfg.value;
  saving.value = true;
  try {
    cfg.value = await Sunshine.saveSettings({ enabled, capacity, idle_minutes, max_minutes, max_fps, ...change });
    msg.success(t("common.saved"));
  } catch (e) { msg.error(apiErrMsg(e)); } finally { saving.value = false; }
}
</script>

<template>
  <div v-if="cfg">
    <div class="row">
      <div class="text"><label>{{ t("sunshine.sys_switch") }}</label><div class="hint">{{ t("sunshine.sys_switch_hint") }}</div></div>
      <div class="ctl">
        <n-switch :value="cfg.enabled" :loading="saving" data-testid="sunshine-site-switch"
                  @update:value="(v: boolean) => save({ enabled: v })" />
      </div>
    </div>
    <div class="row">
      <div class="text"><label>Sunshine Gateway</label><div class="hint">{{ t("sunshine.sys_gateway_hint") }}</div></div>
      <div class="ctl">
        <n-tag size="small" :bordered="false" :type="cfg.gateway.ok ? 'success' : 'error'" data-testid="sunshine-gateway">
          {{ t(cfg.gateway.ok ? "sunshine.gw_ok" : cfg.gateway.installed ? "sunshine.gw_down" : "sunshine.gw_missing") }}
        </n-tag>
      </div>
      <n-alert v-if="!cfg.gateway.ok" class="full" type="warning" :bordered="false">
        {{ t(cfg.gateway.installed ? "sunshine.gw_down_fix" : "sunshine.gw_missing_fix") }}
        <span v-if="cfg.gateway.detail" class="hint"> ({{ cfg.gateway.detail }})</span>
      </n-alert>
    </div>
    <template v-if="cfg.enabled">
      <div v-for="n in numbers" :key="n.key" class="row">
        <div class="text">
          <label>{{ t(`sunshine.sys_${n.key}`) }}</label><div class="hint">{{ t(`sunshine.sys_${n.key}_hint`) }}</div>
        </div>
        <div class="ctl">
          <n-input-number :value="cfg[n.key]" :min="n.min" :max="n.max" :update-value-on-input="false" :disabled="saving"
                          size="small" style="width: 140px" @update:value="(v: number | null) => v && save({ [n.key]: v })" />
        </div>
      </div>
      <div class="row">
        <div class="text"><label>{{ t("sunshine.sys_max_fps") }}</label><div class="hint">{{ t("sunshine.sys_max_fps_hint") }}</div></div>
        <div class="ctl">
          <n-select :value="cfg.max_fps" :options="rates" :disabled="saving" size="small" style="width: 140px"
                    data-testid="sunshine-site-fps" @update:value="(v: number) => save({ max_fps: v })" />
        </div>
      </div>
      <div class="hint">{{ t("sunshine.sys_counts", { hosts: cfg.hosts, live: cfg.live }) }}</div>
    </template>
  </div>
</template>

<style scoped>
/* 跟系統設定其他卡片同一個樣子：左邊名稱與說明、右邊控制項 */
.row { display: grid; grid-template-columns: minmax(0, 1fr) minmax(120px, 320px); gap: 8px 32px; align-items: center; padding: 12px 0; }
.row + .row { border-top: 1px solid var(--n-border-color, rgba(128, 128, 128, .16)); }
.row:first-child { padding-top: 2px; }
.text label { display: block; font-size: 13px; font-weight: 500; margin-bottom: 3px; }
.hint { font-size: 11px; opacity: .65; line-height: 1.6; max-width: 760px; }
.ctl { display: flex; justify-content: flex-end; }
.full { grid-column: 1 / -1; }
@media (max-width: 760px) { .row { grid-template-columns: 1fr; } .ctl { justify-content: flex-start; } }
</style>
