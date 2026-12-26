<script setup lang="ts">
/**
 * 「慢在哪一段」的面板（規格 5.4），疊在遠端畫面上。資料由播放器一直收集，這裡只在開著的時候讀出來畫。
 *
 * - 每 250 ms 讀一次；時間軸一格也是 250 ms，更快只是重畫一樣的東西
 * - 操作遠端 PC 要照常：在面板上按滑鼠不搶焦點，鍵盤事件不攔
 */
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NButtonGroup, NIcon } from "naive-ui";
import { CancelIcon, ElapsedIcon, InfoIcon, OkIcon, PauseIcon, PendingIcon, PlayIcon, WarnIcon } from "@/icons";
import { CELL_MS, HISTORY_MS, mergeCells, SEGMENTS, type LatencyTrace, type TraceCell } from "@/sunweb/trace";
import { cellAt, CHART, drawTimeline, isStriped, type ChartColors } from "@/sunweb/traceChart";

const props = defineProps<{ trace: LatencyTrace }>();
defineEmits<{ (e: "close"): void }>();
const { t } = useI18n();

const REFRESH_MS = 250;
/** 時間軸的長度（秒）→ 幾格併成一格：120 秒時一格不到 1 px，併成 1 秒 */
const SPANS = { 30: 1, 120: 4 } as const;
type Span = keyof typeof SPANS;
const RATES = ["pc", "server", "browser", "shown"] as const;
const EXTRAS = ["hostRtt", "rtt", "lag", "audio", "late"] as const;

const rootEl = ref<HTMLElement | null>(null);
const chartEl = ref<HTMLCanvasElement | null>(null);
const span = ref<Span>(30);
const paused = ref(false);
const now = ref(performance.now());
const snap = shallowRef(props.trace.snapshot(now.value));
/** 時間軸上的資料；暫停時停在按下去的那一刻 */
const history = shallowRef<{ at: number; cells: TraceCell[] }>({ at: now.value, cells: [] });
/** 選取的那一格；pinned 是點過的，滑鼠移開也留著 */
const pick = ref<{ key: number; pinned: boolean } | null>(null);

const cells = computed(() => mergeCells(history.value.cells, SPANS[span.value]).slice(-(span.value * 1000) / (CELL_MS * SPANS[span.value])));
const picked = computed(() => cells.value.find((c) => c.key === pick.value?.key) ?? null);
const longest = computed(() => Math.round(Math.max(0, ...cells.value.map((c) => c.total ?? 0))));
const secondsAgo = (at: number) => Math.max(0, Math.round((now.value - at) / 1000));
const pickedAgo = computed(() => (picked.value ? secondsAgo((picked.value.key + 1) * CELL_MS * SPANS[span.value]) : 0));
const chartAgo = computed(() => secondsAgo(history.value.at));

const verdictIcon = computed(() => {
  const v = snap.value.verdict;
  return v === "smooth" ? OkIcon : v === "collecting" ? PendingIcon : v === "source" ? InfoIcon : WarnIcon;
});
const slow = computed(() => !["smooth", "collecting", "source"].includes(snap.value.verdict));

const ms = (v: number | null | undefined) => (v === null || v === undefined ? "-" : v < 10 ? v.toFixed(1) : String(Math.round(v)));
const rates = computed(() => RATES.map((k, i) => {
  const value = snap.value.rates[k];
  const before = i ? snap.value.rates[RATES[i - 1]] : null;
  // 每秒數出來的張數本來就會差一兩張，少很多才標
  return { key: k, value, less: value !== null && before !== null && value < before * 0.85 - 1 };
}));
const rows = computed(() => SEGMENTS.map((key, i) => ({
  key, ...snap.value.seg[i],
  picked: picked.value ? ms(i ? picked.value.seg[i - 1] : picked.value.gap) : "",
})));

/** 選取那一刻的其他數字：知道那時候聲音有沒有斷、哪一台在忙，才看得出原因 */
const moment = computed(() => {
  const c = picked.value;
  if (!c) return t("sunweb.trace_pick");
  const lost = c.lostDecode + c.lostPaint;
  return [
    ...(c.hidden ? [t("sunweb.trace_away")] : []),
    ...EXTRAS.filter((k) => c[k] !== null).map((k) => `${t(`sunweb.trace_x_${k}`)} ${ms(c[k])} ms`),
    ...(lost ? [`${t("sunweb.trace_x_dropped")} ${t("sunweb.trace_frames", { n: lost })}`] : []),
  ].join(" · ");
});

function read() {
  now.value = performance.now();
  snap.value = props.trace.snapshot(now.value);
  if (!paused.value) history.value = { at: now.value, cells: props.trace.cells(now.value, HISTORY_MS / CELL_MS) };
  if (pick.value && !picked.value) pick.value = null;
}

function colors(): ChartColors {
  const css = getComputedStyle(rootEl.value!);
  const v = (name: string) => css.getPropertyValue(name).trim();
  return {
    seg: [1, 2, 3, 4, 5].map((n) => v(`--seg-${n}`)), surface: v("--panel"), ink: v("--soft"), grid: v("--line"),
    gap: v("--gap"), audio: v("--audio"), bad: v("--bad"), away: v("--away"),
  };
}
function draw() {
  const el = chartEl.value;
  const g = el?.getContext("2d");
  if (!el || !g || !rootEl.value) return;
  const width = el.clientWidth;
  const dpr = window.devicePixelRatio || 1;
  const [w, h] = [Math.round(width * dpr), Math.round(CHART.height * dpr)];
  if (el.width !== w || el.height !== h) { el.width = w; el.height = h; }
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  drawTimeline(g, {
    cells: cells.value, width, colors: colors(), pick: pick.value?.key ?? null,
    gapLabel: t("sunweb.trace_t_gap"), audioLabel: t("sunweb.trace_t_audio"),
  });
}
let raf = 0;
function redraw() {
  cancelAnimationFrame(raf);
  raf = requestAnimationFrame(draw);
}

function keyFrom(e: MouseEvent): number | null {
  const box = chartEl.value!.getBoundingClientRect();
  const i = cellAt(e.clientX - box.left, box.width, cells.value.length);
  return i === null ? null : cells.value[i].key;
}
function hover(e: MouseEvent) {
  if (pick.value?.pinned) return;
  const key = keyFrom(e);
  pick.value = key === null ? null : { key, pinned: false };
  redraw();
}
function unhover() {
  if (pick.value?.pinned) return;
  pick.value = null;
  redraw();
}
function choose(e: MouseEvent) {
  const key = keyFrom(e);
  const same = pick.value?.pinned && pick.value.key === key;
  pick.value = key === null || same ? null : { key, pinned: true };
  redraw();
}
function setSpan(v: Span) {
  span.value = v;
  pick.value = null;
  redraw();
}
function togglePause() {
  paused.value = !paused.value;
  read();
  redraw();
}

read();
let timer: ReturnType<typeof setInterval> | null = null;
onMounted(() => {
  draw();
  timer = setInterval(() => { read(); redraw(); }, REFRESH_MS);
});
onBeforeUnmount(() => {
  if (timer) clearInterval(timer);
  cancelAnimationFrame(raf);
});
</script>

<template>
  <section ref="rootEl" class="tr" :aria-label="t('sunweb.trace_title')" data-testid="sun-trace" @mousedown.prevent>
    <div class="tr-head">
      <span class="tr-title">{{ t("sunweb.trace_title") }}</span>
      <n-button size="tiny" quaternary data-testid="sun-trace-close" @click="$emit('close')">
        <template #icon><n-icon :component="CancelIcon" /></template>{{ t("sunweb.trace_close") }}
      </n-button>
    </div>

    <div class="tr-verdict" :class="{ 'tr-slow': slow }" role="status" data-testid="sun-trace-verdict" :data-verdict="snap.verdict">
      <n-icon class="tr-verdict-icon" :component="verdictIcon" :size="18" />
      <div>
        <div class="tr-verdict-title">{{ t(`sunweb.trace_v_${snap.verdict}`) }}</div>
        <div>{{ t(`sunweb.trace_v_${snap.verdict}_note`) }}</div>
      </div>
    </div>

    <div class="tr-label">{{ t("sunweb.trace_rates") }}</div>
    <ol class="tr-rates" data-testid="sun-trace-rates">
      <li v-for="r in rates" :key="r.key" :class="{ 'tr-less': r.less }">
        <span class="tr-rate-name">{{ t(`sunweb.trace_r_${r.key}`) }}</span>
        <span class="tr-rate"><template v-if="r.less">▼ </template>{{ r.value ?? "-" }}</span>
      </li>
    </ol>

    <div class="tr-tools">
      <n-button-group size="tiny">
        <n-button v-for="n in ([30, 120] as const)" :key="n" :type="span === n ? 'primary' : 'default'" :aria-pressed="span === n"
                  :data-testid="`sun-trace-${n}`" @click="setSpan(n)">
          <template #icon><n-icon><ElapsedIcon /></n-icon></template>{{ t("sunweb.trace_span", { n }) }}
        </n-button>
      </n-button-group>
      <n-button size="tiny" :type="paused ? 'primary' : 'default'" data-testid="sun-trace-pause" @click="togglePause">
        <template #icon><n-icon :component="paused ? PlayIcon : PauseIcon" /></template>
        {{ paused ? t("sunweb.trace_resume") : t("sunweb.trace_pause") }}
      </n-button>
    </div>
    <canvas ref="chartEl" class="tr-chart" role="img" :style="{ height: `${CHART.height}px` }"
            :aria-label="t('sunweb.trace_chart', { n: span, ms: longest })" data-testid="sun-trace-chart"
            @pointermove="hover" @pointerleave="unhover" @click="choose" />
    <div class="tr-axis" :style="{ paddingLeft: `${CHART.gutter}px` }" data-testid="sun-trace-axis">
      <span>{{ t("sunweb.trace_ago", { n: span + chartAgo }) }}</span>
      <span>{{ paused ? t("sunweb.trace_ago", { n: chartAgo }) : t("sunweb.trace_now") }}</span>
    </div>
    <div class="tr-keys">
      <span><i class="tr-key-decode" />{{ t("sunweb.trace_lost_decode") }}</span>
      <span><i class="tr-key-paint" />{{ t("sunweb.trace_lost_paint") }}</span>
    </div>

    <table class="tr-table">
      <thead>
        <tr>
          <th scope="col">{{ t("sunweb.trace_seg") }}</th>
          <th scope="col">{{ t("sunweb.trace_now") }}</th>
          <th scope="col">{{ t("sunweb.trace_max") }}</th>
          <th scope="col" class="tr-picked">
            <span v-if="picked" data-testid="sun-trace-pick">{{ t("sunweb.trace_ago", { n: pickedAgo }) }}</span>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(r, i) in rows" :key="r.key" :class="{ 'tr-over': r.over }" :data-testid="`sun-trace-seg-${r.key}`">
          <th scope="row">
            <i class="tr-swatch" :class="{ 'tr-striped': i > 0 && isStriped(i - 1) }"
               :style="{ backgroundColor: i ? `var(--seg-${i})` : 'var(--gap)' }" />
            {{ t(`sunweb.trace_s_${r.key}`) }}
            <span v-if="r.over" class="tr-flag"><n-icon :component="WarnIcon" :size="12" />{{ t("sunweb.trace_slow") }}</span>
          </th>
          <td>{{ ms(r.now) }}</td>
          <td>{{ ms(r.max) }}</td>
          <td class="tr-picked">{{ r.picked }}</td>
        </tr>
      </tbody>
    </table>
    <div class="tr-note tr-moment" data-testid="sun-trace-moment">{{ moment }}</div>

    <dl class="tr-extra" data-testid="sun-trace-extra">
      <div v-for="k in EXTRAS" :key="k" :class="{ 'tr-over': snap.extra[k].over }" :data-testid="`sun-trace-x-${k}`">
        <dt>{{ t(`sunweb.trace_x_${k}`) }}</dt>
        <dd>
          <span v-if="snap.extra[k].over" class="tr-flag" role="img" :aria-label="t('sunweb.trace_slow')">
            <n-icon :component="WarnIcon" :size="13" />
          </span>
          {{ snap.extra[k].value === null ? "-" : `${ms(snap.extra[k].value)} ms` }}
        </dd>
      </div>
      <div><dt>{{ t("sunweb.trace_x_dropped") }}</dt><dd>{{ t("sunweb.trace_frames", { n: snap.extra.dropped }) }}</dd></div>
    </dl>
    <div class="tr-note">{{ t("sunweb.trace_note") }}</div>
  </section>
</template>

<style scoped>
/* 底色幾乎不透明：後面的遊戲畫面什麼顏色都有，太透明文字就看不清楚 */
.tr { --panel: #ffffff; --ink: #1f2937; --soft: #4b5563; --line: rgba(31, 41, 55, .16); --bad: #b4232f; --bad-bg: rgba(180, 35, 47, .10);
  --away: rgba(31, 41, 55, .12); --gap: #7b8494; --audio: #a3abb8;
  --seg-1: #257de0; --seg-2: #f47230; --seg-3: #00b894; --seg-4: #f2a600; --seg-5: #ee7fac;
  position: absolute; z-index: 18; top: 10px; left: 10px; width: 460px; max-height: calc(100% - 20px); overflow-y: auto;
  box-sizing: border-box; padding: 8px 12px 10px; border-radius: 10px; background: rgba(255, 255, 255, .96); color: var(--ink);
  box-shadow: 0 6px 24px rgba(0, 0, 0, .4); font-size: 12px; line-height: 1.5; user-select: none; -webkit-user-select: none; }
html[data-theme="dark"] .tr { --panel: #101828; --ink: #e8f0fb; --soft: #a9b6c9; --line: rgba(232, 240, 251, .2); --bad: #ff8d92;
  --bad-bg: rgba(255, 141, 146, .16); --away: rgba(232, 240, 251, .14); --gap: #8793a8; --audio: #67738a;
  --seg-1: #338ced; --seg-2: #e76624; --seg-3: #00a888; --seg-4: #d28e05; --seg-5: #e24d8b;
  background: rgba(16, 24, 40, .95); }
@media (max-width: 600px) { .tr { left: 6px; right: 6px; top: 6px; width: auto; max-height: calc(100% - 12px); } }

.tr-head, .tr-tools, .tr-axis, .tr-keys { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.tr-title { font-size: 13px; font-weight: 600; }
.tr-verdict { display: flex; gap: 8px; margin: 4px 0 8px; padding: 6px 10px; border-radius: 8px; background: rgba(128, 128, 128, .14);
  min-height: 56px; }
.tr-verdict-icon { flex: none; margin-top: 1px; }
.tr-verdict-title { font-size: 14px; font-weight: 600; }
.tr-slow { background: var(--bad-bg); }
.tr-slow .tr-verdict-icon, .tr-slow .tr-verdict-title { color: var(--bad); }
.tr-label { color: var(--soft); }
.tr-rates { display: flex; margin: 0 0 8px; padding: 0; list-style: none; }
.tr-rates li { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.tr-rates li + li::before { content: "→"; position: absolute; transform: translateX(-18px); color: var(--soft); }
.tr-rate-name { color: var(--soft); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tr-rate { font-size: 17px; font-weight: 600; line-height: 1.25; font-variant-numeric: tabular-nums; }
.tr-less .tr-rate { color: var(--bad); }
.tr-chart { display: block; width: 100%; margin-top: 6px; cursor: crosshair; }
.tr-axis { color: var(--soft); font-size: 11px; font-variant-numeric: tabular-nums; }
.tr-keys { justify-content: flex-start; flex-wrap: wrap; gap: 0 14px; color: var(--soft); font-size: 11px; }
.tr-keys i { display: inline-block; margin-right: 5px; vertical-align: middle; }
.tr-key-decode { border: 4px solid transparent; border-top: 7px solid var(--bad); border-bottom: 0; }
.tr-key-paint { width: 4px; height: 4px; border-radius: 50%; background: var(--soft); }

.tr-table { width: 100%; margin-top: 6px; border-collapse: collapse; table-layout: fixed; font-variant-numeric: tabular-nums; }
.tr-table th, .tr-table td { padding: 1px 4px; text-align: right; font-weight: 400; }
.tr-table th:first-child { width: 48%; text-align: left; }
.tr-table thead th { color: var(--soft); font-size: 11px; border-bottom: 1px solid var(--line); vertical-align: bottom; }
.tr-table td { font-weight: 600; }
.tr-swatch { display: inline-block; width: 11px; height: 11px; margin-right: 6px; border-radius: 2px; vertical-align: -1px; }
.tr-striped { background-image: repeating-linear-gradient(var(--panel) 0 1px, transparent 1px 3px); }
.tr-over { background: var(--bad-bg); }
.tr-flag { display: inline-flex; align-items: center; gap: 2px; color: var(--bad); font-weight: 600; white-space: nowrap; }
.tr-table .tr-picked { border-left: 1px solid var(--line); }
.tr-extra { display: grid; grid-template-columns: 1fr 1fr; gap: 0 16px; margin: 8px 0 0; padding-top: 6px; border-top: 1px solid var(--line); }
.tr-extra > div { display: flex; justify-content: space-between; gap: 6px; min-width: 0; margin: 0 -4px; padding: 0 4px; border-radius: 4px; }
.tr-extra dt { color: var(--soft); }
.tr-extra dd { margin: 0; display: inline-flex; align-items: center; gap: 4px; font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; }
.tr-note { margin-top: 4px; color: var(--soft); font-size: 11px; }
/* 固定兩行，點選時下面的內容才不會跳 */
.tr-moment { min-height: 33px; }
@media (max-width: 420px) { .tr-extra { grid-template-columns: 1fr; } }
</style>
