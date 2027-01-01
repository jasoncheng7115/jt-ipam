<script setup lang="ts">
/** 檢視模式點了機櫃之後的摘要：使用率、裝置數、電力、有問題的裝置，與「打開機櫃」。 */
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NIcon } from "naive-ui";
import { CancelIcon, RacksIcon } from "@/icons";
import { usagePct, type RackStat } from "@/utils/floorStyle";
import { noPower, watts } from "@/utils/floorText";

const props = defineProps<{
  name: string; subtitle: string; /** 寬 × 深 */ size: string; /** 高 */ tall: string; stat: RackStat | null; alertsVisible: boolean; /** 搜尋符合的裝置 */ matches: string[];
}>();
const emit = defineEmits<{ (e: "open"): void; (e: "close"): void; (e: "device", id: string): void }>();
const { t } = useI18n();
const pct = computed(() => (props.stat ? Math.round(usagePct(props.stat)) : 0));
const more = computed(() => (props.stat ? props.stat.problem_devices - props.stat.problems.length : 0));
</script>

<template>
  <div class="panel" data-testid="fp-rack-panel">
    <div class="head">
      <div style="min-width: 0">
        <div class="name">{{ name }}</div>
        <div class="sub">{{ subtitle }}</div>
      </div>
      <n-button size="tiny" quaternary circle :title="t('common.close')" :aria-label="t('common.close')" @click="emit('close')">
        <template #icon><n-icon><CancelIcon /></n-icon></template>
      </n-button>
    </div>
    <dl class="size">
      <dt>{{ t("floorplan.size_wd") }}</dt><dd>{{ size }}</dd>
      <dt>{{ t("floorplan.size_h") }}</dt><dd>{{ tall }}</dd>
    </dl>
    <template v-if="stat">
      <div class="meter-row"><span>{{ stat.unit === "u" ? t("floorplan.usage_u") : t("floorplan.usage_level") }}</span><b>{{ stat.used }} / {{ stat.rows }}{{ t("floorplan.paren", { text: `${pct}%` }) }}</b></div>
      <div class="meter"><i :class="{ hot: pct >= 90 }" :style="{ width: `${pct}%` }" /></div>
      <dl>
        <dt>{{ t("floorplan.devices") }}</dt><dd>{{ stat.devices }}</dd>
        <dt>{{ t("rack_power.known_total") }}</dt>
        <dd>{{ noPower(stat) ? t("floorplan.not_filled") : watts(stat.known_total_w) }}<small v-if="!noPower(stat) && stat.completeness && stat.completeness.known < stat.completeness.included">
          {{ t("floorplan.power_filled", { n: stat.completeness.known, m: stat.completeness.included }) }}</small></dd>
        <dt>{{ t("floorplan.offline") }}</dt><dd :class="{ bad: stat.offline }">{{ stat.offline }}</dd>
        <template v-if="alertsVisible"><dt>{{ t("floorplan.alerts") }}</dt><dd :class="{ warn: stat.alerts }">{{ stat.alerts ?? 0 }}</dd></template>
      </dl>
      <template v-if="stat.problems.length">
        <div class="sec">{{ t("floorplan.problems") }}</div>
        <ul>
          <li v-for="p in stat.problems" :key="p.id">
            <a @click="emit('device', p.id)">{{ p.name }}</a>
            <span :class="p.offline ? 'bad' : 'warn'">{{ p.offline ? t("floorplan.offline") : t("floorplan.alerts_n", { n: p.alerts }) }}</span>
          </li>
        </ul>
        <div v-if="more > 0" class="sub">{{ t("floorplan.more_n", { n: more }) }}</div>
      </template>
    </template>
    <template v-if="matches.length">
      <div class="sec">{{ t("floorplan.matched_devices") }}</div>
      <div class="sub">{{ matches.slice(0, 6).join(t("floorplan.list_sep")) }}<template v-if="matches.length > 6">…</template></div>
    </template>
    <n-button size="small" type="primary" block style="margin-top: 12px" data-testid="fp-open-rack" @click="emit('open')">
      <template #icon><n-icon><RacksIcon /></n-icon></template>{{ t("floorplan.open_rack") }}
    </n-button>
  </div>
</template>

<style scoped>
.panel { padding: 12px 14px 14px; font-size: 13px; }
.head { display: flex; justify-content: space-between; gap: 8px; margin-bottom: 10px; }
.name { font-size: 16px; font-weight: 650; overflow-wrap: anywhere; line-height: 1.3; }
.sub, small { font-size: 12px; opacity: 0.68; }
.meter-row { display: flex; justify-content: space-between; }
.meter { height: 6px; border-radius: 3px; background: rgba(127, 127, 127, 0.22); margin: 5px 0 10px; overflow: hidden; }
.meter i { display: block; height: 100%; border-radius: 3px; background: #18a058; }
.meter i.hot { background: #d97706; }
dl { display: grid; grid-template-columns: auto 1fr; gap: 4px 12px; margin: 0; }
dl.size { margin-bottom: 8px; }
dt { opacity: 0.68; }
dd { margin: 0; text-align: right; font-weight: 600; }
dd small { font-weight: 400; margin-left: 4px; }
.sec { font-weight: 600; margin: 10px 0 4px; }
ul { list-style: none; margin: 0; padding: 0; max-height: 132px; overflow: auto; }
li { display: flex; justify-content: space-between; gap: 8px; padding: 2px 0; }
li a { cursor: pointer; color: #18a058; overflow-wrap: anywhere; }
li span { white-space: nowrap; font-size: 12px; }
.bad { color: #c62f30; }
.warn { color: #a35400; }
html[data-theme="dark"] .bad { color: #ff8f90; }
html[data-theme="dark"] .warn { color: #fbbf24; }
html[data-theme="dark"] li a { color: #63e2b7; }
</style>
