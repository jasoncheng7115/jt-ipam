<script setup lang="ts">
/**
 * 遠端畫面播放器的畫面元件。連線、解碼、輸入與重連的規則都在 src/sunweb/，這裡只有版面與選單。
 *
 * - 票券一律經 requestTicket，元件不直接呼叫 API；每一次連線（含重連）都會再要一張
 * - 全螢幕時工具列蓋在畫面上並自動收起：滑鼠移到上緣、Ctrl+Alt+Shift+T、或觸控裝置上緣的小把手才出現
 * - 選單開著時遊戲控制器照樣能用；選單關掉之後焦點要回到畫面，否則鍵盤不會送到主機
 */
import { computed, h, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import {
  NAlert, NButton, NButtonGroup, NDropdown, NIcon, NInput, NModal, NPopconfirm, NPopover, NSlider, NSpace, NSpin,
  NSwitch, NTag, NTooltip, useMessage, useThemeVars, type DropdownOption,
} from "naive-ui";
import { apiErrMsg } from "@/api/client";
import ConnElapsed from "@/components/ConnElapsed.vue";
import ConsoleDisconnectedOverlay from "@/components/ConsoleDisconnectedOverlay.vue";
import SunshineTrace from "@/components/SunshineTrace.vue";
import {
  CancelIcon, CheckIcon, ChevronDownIcon, ExpandIcon, FullscreenIcon, GameMouseIcon, GamepadIcon, KeyIcon, LogoutIcon,
  NetDiagIcon, PasteIcon, QualityIcon, ReduceIcon, RefreshIcon, ResolutionIcon, SendIcon, SoundIcon, SoundOffIcon, renderIcon,
} from "@/icons";
import type { SunError } from "@/sunweb/errors";
import { MAX_PADS } from "@/sunweb/gamepad";
import type { SpecialKey } from "@/sunweb/keyboard";
import { initialState, SunPlayer, type PlayerState } from "@/sunweb/player";
import { nativeCssSize, refreshRate } from "@/sunweb/present";
import {
  CODEC_PREFS, codecLabel, fpsChoices, loadPrefs, lowerQuality, MAX_KBPS, MIN_KBPS, QUALITIES, resolutionChoices,
  savePrefs, SENSITIVITY_MAX, SENSITIVITY_MIN, type CodecPref, type Quality, type Resolution, type StreamLimits,
  type SunPrefs,
} from "@/sunweb/quality";
import { TEXT_MAX_CHARS, textLength } from "@/sunweb/text";
import type { LatencyTrace } from "@/sunweb/trace";
import { WakeLock } from "@/sunweb/wakeLock";
import { fmtClock } from "@/utils/datetime";
import { sunshineKeep } from "@/utils/sunshine";

interface MenuItem { key: string; label?: string; type?: string; icon?: unknown; disabled?: boolean; children?: MenuItem[]; render?: () => unknown }
type MenuName = "quality" | "picture" | "sound" | "keys" | "mouse" | "pads" | "end";

const props = defineProps<{
  /** 顯示用，例如 IP 與主機名稱 */
  title: string;
  requestTicket: () => Promise<{ ticket: string; wsUrl: string }>;
  limits?: StreamLimits;
  /** 主機的作業系統（linux、windows 等），不知道時是 null；只用來決定傳送文字的預設送法 */
  hostOs?: string | null;
}>();
const emit = defineEmits<{ (e: "ended", reason: string): void; (e: "connected"): void }>();
const { t, te } = useI18n();
const message = useMessage();
const theme = useThemeVars();

const topEl = ref<HTMLElement | null>(null);
const boxEl = ref<HTMLElement | null>(null);
const canvasEl = ref<HTMLCanvasElement | null>(null);
const state = reactive(initialState()) as PlayerState;
const prefs = reactive<SunPrefs>(loadPrefs());
const mac = /mac|iphone|ipad/i.test(navigator.platform);
const wake = new WakeLock();
let player: SunPlayer | null = null;

const live = computed(() => state.phase === "live");
const stopped = computed(() => state.phase === "ended" || state.phase === "error");
/** 轉圈的那幾種狀態 */
const busy = computed(() => !live.value && !stopped.value && state.phase !== "retrying");
/** 自動重連、改設定重連都算同一次連線，時間不歸零 */
const resuming = computed(() => state.hasFrame && !stopped.value && !live.value);

const busyText = computed(() => {
  if (state.phase === "leaving") return t("sunweb.state_leaving");
  if (state.phase === "switching") return t("sunweb.state_switching");
  return t(`sunweb.stage_${state.stage}`);
});
const statusText = computed(() => (busy.value ? busyText.value : t(`sunweb.state_${state.phase}`)));
const mbps = (kbps: number) => (kbps / 1000).toFixed(1);
const codecText = computed(() => codecLabel(state.ready?.codec));

// ── 錯誤與結束的文字 ──

function errorText(e: SunError): string {
  if (e.code === "sun_busy" && typeof e.params.user === "string" && e.params.user) {
    return t("errors.sun_busy_by", { user: e.params.user });
  }
  const k = `errors.${e.code}`;
  return te(k) ? t(k) : t("sunweb.err_unknown", { code: e.code });
}
const problem = computed(() => {
  if (state.error) return errorText(state.error);
  return state.ticketError ? apiErrMsg(state.ticketError) : "";
});
/** 主機上的工作階段接下來會怎樣（6.4） */
const keepText = computed(() => {
  const r = state.ready;
  if (!r) return "";
  return r.endMode === "quit" ? t("sunweb.leave_quit", { n: r.keepSeconds }) : t("sunweb.leave_keep", { time: sunshineKeep(t, r.keepSeconds) });
});
/** 接起幾個句子；前一句以全形標點結尾就不空格 */
const sentences = (...parts: string[]) => parts.filter(Boolean)
  .reduce((all, one) => (all ? `${all}${/[。？！）」]$/.test(all) ? "" : " "}${one}` : one), "");
/** 最後一次按的是哪一個按鈕；ended 的原因只說是使用者自己結束的 */
const how = ref<"leave" | "quit">("leave");
const overlay = computed<{ title: string; hint: string } | null>(() => {
  if (state.phase === "retrying") {
    const r = state.retry;
    return {
      title: t("sunweb.retry_title"),
      hint: sentences(problem.value, r ? t("sunweb.retry_hint", { n: r.seconds, k: r.attempt, total: r.total }) : ""),
    };
  }
  if (state.phase === "error") {
    return { title: t(state.hasFrame ? "sunweb.retry_title" : "sunweb.state_error"), hint: t("sunweb.reconnect_hint") };
  }
  if (state.phase !== "ended") return null;
  const why = state.endedReason ?? "";
  const lines = why === "user"
    ? (how.value === "quit" ? [t("sunweb.ended_quit")] : [t("sunweb.ended_user"), keepText.value])
    : [t(te(`sunweb.ended_${why}`) ? `sunweb.ended_${why}` : "sunweb.ended_unknown")];
  return { title: t("sunweb.ended_title"), hint: sentences(...lines, t("sunweb.reconnect_hint")) };
});

// ── 慢在哪一段（5.4）：資料由播放器一直收集，面板開著時才讀 ──

const trace = shallowRef<LatencyTrace | null>(null);
const traceOpen = ref(false);
/** 焦點回到畫面，操作遠端才不會中斷 */
function toggleTrace() {
  traceOpen.value = !traceOpen.value;
  focusScreen();
}

// ── 選單 ──

const menu = ref<MenuName | null>(null);
let keepMenu = false;            // 選了「自訂位元率」：選單留著，讓使用者調滑桿

function setMenu(name: MenuName, show: boolean) {
  if (show) { menu.value = name; return; }
  if (keepMenu) { keepMenu = false; return; }
  if (menu.value !== name) return;
  menu.value = null;
  focusScreen();
}
function focusScreen() {
  void nextTick(() => {
    if (live.value && !menu.value && !dlg.show) canvasEl.value?.focus({ preventScroll: true });
  });
}
const checkIcon = (on: boolean) => (on ? renderIcon(CheckIcon, 16) : undefined);
const noteItem = (key: string, text: string): MenuItem => ({
  type: "render", key,
  render: () => h("div", { style: "padding:4px 14px 6px;max-width:240px;font-size:11px;line-height:1.5;opacity:.7" }, text),
});

const fpsList = computed(() => fpsChoices(props.limits));
const shownFps = computed(() => (fpsList.value.includes(prefs.fps) ? prefs.fps : fpsList.value[fpsList.value.length - 1]));
const canDecode = (c: CodecPref) => c === "auto" || !state.codecs || state.codecs.includes(c);
const codecName = (c: CodecPref) => (c === "auto" ? t("sunweb.codec_auto") : codecLabel(c));

const qualityMenu = computed<MenuItem[]>(() => [
  { type: "group", key: "g_q", label: t("sunweb.quality"),
    children: QUALITIES.map((q) => ({ key: `q:${q}`, label: t(`sunweb.q_${q}`), icon: checkIcon(prefs.quality === q) })) },
  ...(prefs.quality === "custom" ? [{ type: "render", key: "q_slider", render: renderBitrate }] : []),
  { type: "divider", key: "d1" },
  { type: "group", key: "g_codec", label: t("sunweb.codec"),
    children: CODEC_PREFS.map((c) => ({
      key: `codec:${c}`, icon: checkIcon(prefs.codec === c), disabled: !canDecode(c),
      label: canDecode(c) ? codecName(c) : t("sunweb.codec_no", { name: codecName(c) }),
    })) },
  { type: "divider", key: "d2" },
  { key: "stats:toggle", label: t("sunweb.stats"), icon: checkIcon(prefs.showStats) },
  { type: "divider", key: "d3" },
  noteItem("note", t("sunweb.reconnect_note")),
]);
const pictureMenu = computed<MenuItem[]>(() => [
  { type: "group", key: "g_r", label: t("sunweb.picture"),
    children: resolutionChoices(props.limits).map((r) => ({
      key: `res:${r}`, label: r === "window" ? t("sunweb.res_window") : r, icon: checkIcon(prefs.resolution === r),
    })) },
  { type: "divider", key: "d1" },
  { type: "group", key: "g_f", label: t("sunweb.fps"),
    children: fpsList.value.map((n) => ({
      key: `fps:${n}`, label: t("sunweb.fps_item", { n }), icon: checkIcon(shownFps.value === n),
    })) },
  { type: "divider", key: "d2" },
  noteItem("note", t("sunweb.reconnect_note")),
]);
const KEY_LABELS: readonly [SpecialKey, string][] = [
  ["win", "Win"], ["altTab", "Alt+Tab"], ["altF4", "Alt+F4"], ["esc", "Esc"], ["taskManager", "Ctrl+Shift+Esc"],
];
const keysMenu = computed<MenuItem[]>(() =>
  KEY_LABELS.map(([key, label]) => ({ key, label, icon: renderIcon(KeyIcon, 16) as unknown })));
const asOptions = (m: MenuItem[]) => m as unknown as DropdownOption[];

const customMbps = ref(Math.round(prefs.customKbps / 1000));
let rateTimer: ReturnType<typeof setTimeout> | null = null;
function renderBitrate() {
  const max = Math.min(MAX_KBPS, props.limits?.maxBitrateKbps ?? MAX_KBPS);
  return h("div", { style: "padding:2px 14px 8px;width:220px", "data-testid": "sun-custom" }, [
    h("div", { style: "font-size:12px;margin-bottom:2px" }, t("sunweb.q_custom_value", { n: customMbps.value })),
    h(NSlider, {
      value: customMbps.value, min: MIN_KBPS / 1000, max: Math.round(max / 1000), step: 1, tooltip: false,
      onUpdateValue: (v: number) => {
        customMbps.value = v;
        // 每拖一格就重連一次太頻繁，停下來才套用
        if (rateTimer) clearTimeout(rateTimer);
        rateTimer = setTimeout(() => change({ customKbps: v * 1000 }), 600);
      },
    }),
  ]);
}

/** 會影響串流參數的設定：存起來並重新連線 */
function change(patch: Partial<SunPrefs>) {
  if (Object.entries(patch).every(([k, v]) => prefs[k as keyof SunPrefs] === v)) return;
  Object.assign(prefs, patch);
  void player?.applySettings();
}
function onQuality(key: string) {
  const [kind, val] = key.split(":");
  if (kind === "stats") { prefs.showStats = !prefs.showStats; return; }
  if (kind === "codec") { change({ codec: val as CodecPref }); return; }
  if (val !== "custom") { change({ quality: val as Quality }); return; }
  keepMenu = true;
  if (prefs.quality === "custom") return;
  // 從目前的位元率開始調：數值沒有變，拉了滑桿才需要重新連線
  const now = player?.bitrateKbps;
  if (now) Object.assign(prefs, { quality: "custom", customKbps: Math.max(MIN_KBPS, Math.min(MAX_KBPS, now)) });
  else change({ quality: "custom" });
}
function onPicture(key: string) {
  const [kind, val] = key.split(":");
  change(kind === "fps" ? { fps: Number(val) } : { resolution: val as Resolution });
}
function lower() { change(lowerQuality(prefs, player?.bitrateKbps ?? prefs.customKbps)); }

watch(prefs, () => savePrefs({ ...prefs }));
watch(() => [prefs.volume, prefs.muted], () => player?.setVolume());
watch(() => prefs.rumble, (v) => player?.input.rumble.setEnabled(v));
watch(() => prefs.customKbps, (v) => { customMbps.value = Math.round(v / 1000); });
/** 看過就關掉的提示，同一頁不再出現 */
const loweredSeen = ref(false);
const codecSeen = ref(false);
const audioSeen = ref(false);
watch(() => state.loweredTo, () => { loweredSeen.value = false; });
const silent = computed(() => prefs.muted || prefs.volume === 0);
const audioIssue = computed(() => state.audio === "unsupported" || state.audio === "failed");

// ── 版面：縮放與全螢幕 ──

const dpr = ref(window.devicePixelRatio || 1);
const canvasStyle = computed(() => {
  if (prefs.scale === "fit" || !state.video.width) return undefined;
  const s = nativeCssSize(state.video.width, state.video.height, dpr.value);
  return { width: `${s.w}px`, height: `${s.h}px` };
});
const fs = ref(false);
/** 全螢幕時工具列有沒有叫出來 */
const barOpen = ref(false);
/** 滑鼠到過工具列上，離開之後才收；用快速鍵叫出來時滑鼠還在別處，不可以馬上收掉 */
let barTouched = false;
const barShown = computed(() => !fs.value || barOpen.value || menu.value !== null || !live.value);
const dlg = reactive({ show: false, text: "", active: false, done: 0, total: 0 });
let textAbort: AbortController | null = null;

function openBar(v: boolean) {
  barOpen.value = v;
  barTouched = false;
}
type KeyboardLock = { lock?: () => Promise<void>; unlock?: () => void };
const keyboardLock = (navigator as Navigator & { keyboard?: KeyboardLock }).keyboard;

async function setFullscreen(on: boolean) {
  if (on && document.fullscreenEnabled) {
    // 選單與對話框都掛在 body 底下，所以是整頁全螢幕，播放器再用 CSS 蓋滿
    try { await document.documentElement.requestFullscreen({ navigationUI: "hide" }); } catch { applyFullscreen(true); }
  } else if (!on && document.fullscreenElement) {
    await document.exitFullscreen().catch(() => { /* 已經離開了 */ });
  } else {
    applyFullscreen(on);         // iPhone 沒有這個 API：只用 CSS 蓋滿
  }
  focusScreen();
}
function applyFullscreen(on: boolean) {
  if (on === fs.value) return;
  fs.value = on;
  openBar(false);
  if (on) {
    // 短按 Esc、Alt+Tab 等才會送到主機；長按 Esc 仍然可以離開
    keyboardLock?.lock?.().catch(() => { /* 不支援就由瀏覽器處理 */ });
    if (live.value) message.info(t("sunweb.fullscreen_hint"));
  } else keyboardLock?.unlock?.();
}
const onFullscreenChange = () => applyFullscreen(!!document.fullscreenElement);
function onPointerMove(e: PointerEvent) {
  if (!fs.value || e.pointerType === "touch") return;
  if (e.clientY < 4) { if (!barOpen.value) openBar(true); return; }
  if (!barOpen.value || menu.value) return;
  const bottom = topEl.value?.getBoundingClientRect().bottom ?? 0;
  if (e.clientY <= bottom) barTouched = true;
  else if (barTouched && e.clientY > bottom + 16) openBar(false);
}
const onResize = () => { dpr.value = window.devicePixelRatio || 1; };

// ── 滑鼠與遊戲控制器 ──

const inside = ref(false);
const hideCursor = computed(() => live.value && inside.value && !prefs.localCursor);
const mouseSupported = typeof HTMLElement.prototype.requestPointerLock === "function"
  && (typeof matchMedia !== "function" || matchMedia("(any-pointer: fine)").matches);
const escNote = computed(() => t(!keyboardLock?.lock ? "sunweb.mouse_esc_never"
  : fs.value ? "sunweb.mouse_esc_full" : "sunweb.mouse_esc_window"));

function toggleMouse() {
  menu.value = null;
  if (state.lock !== "off") player?.input.gameMouse.exit();
  else if (mouseSupported) void player?.input.gameMouse.enter();
  else message.warning(t("sunweb.mouse_none"));
  focusScreen();
}
watch(() => state.lock, (now, old) => { if (now === "active" && old === "off") message.info(t("sunweb.mouse_on")); });

function onHotkey(k: "mouse" | "toolbar") {
  if (k === "mouse") { toggleMouse(); return; }
  player?.input.gameMouse.exit();
  if (fs.value) openBar(!barOpen.value);
}
function padNote(p: PlayerState["pads"][number]): string {
  if (!p.standard) return t("sunweb.pads_unknown");
  return p.slot === null ? t("sunweb.pads_many", { n: MAX_PADS }) : "";
}

// ── 傳送文字（關掉視窗就停止，並清掉內容） ──

const textCount = computed(() => textLength(dlg.text));
const linuxHost = computed(() => props.hostOs === "linux");
/** 沒有改過就依主機決定，改過就照使用者的 */
const textKeys = computed({
  get: () => (prefs.textMode === "auto" ? linuxHost.value : prefs.textMode === "keys"),
  set: (v: boolean) => { prefs.textMode = v ? "keys" : "unicode"; },
});
function openText() {
  menu.value = null;
  player?.input.gameMouse.exit();
  Object.assign(dlg, { show: true, text: "", active: false, done: 0, total: 0 });
}
function closeText() {
  textAbort?.abort();
  dlg.show = false;
  dlg.text = "";
}
async function submitText() {
  if (!player || dlg.active || !dlg.text) return;
  const abort = textAbort = new AbortController();
  dlg.active = true;
  dlg.done = 0;
  dlg.total = textCount.value;
  const r = await player.sendText(dlg.text, textKeys.value ? "keys" : "unicode", abort.signal, (n) => { dlg.done = n; });
  dlg.active = false;
  if (r === "done") {
    message.success(t("sunweb.send_text_done"));
    if (abort === textAbort) closeText();
  } else if (r === "disconnected") message.warning(t("sunweb.send_text_lost"));
}

// ── 連線 ──

function leave(v: "leave" | "quit") {
  how.value = v;
  menu.value = null;
  void player?.leave(v);
}
function reconnect() {
  how.value = "leave";
  player?.start();
}

/** 螢幕的更新率比選擇的低時講一次就好，同一個選擇不重複 */
const warnedFps = new Set<number>();
let rafId = 0;
function checkScreen() {
  const want = shownFps.value;
  if (warnedFps.has(want) || typeof requestAnimationFrame !== "function") return;
  const times: number[] = [];
  cancelAnimationFrame(rafId);
  const step = (at: number) => {
    times.push(at);
    if (times.length < 40) { rafId = requestAnimationFrame(step); return; }
    const hz = refreshRate(times);
    if (hz === null || document.hidden || hz >= want * 0.9) return;
    warnedFps.add(want);
    message.warning(t("sunweb.fps_screen", { hz, fps: want }), { duration: 8000, closable: true });
  };
  rafId = requestAnimationFrame(step);
}

watch(live, (v) => {
  wake.set(v);
  if (!v) {
    // 其他選單的按鈕只有連線時才有，跟著收掉
    if (menu.value !== "quality" && menu.value !== "picture") menu.value = null;
    return;
  }
  focusScreen();
  checkScreen();
});

/** 部分瀏覽器（電視、遊戲機）預設把遊戲控制器當成方向鍵與滑鼠用，改成直接交給網頁 */
type PadNavigator = { gamepadInputEmulation?: string };
const padNavigator = navigator as unknown as PadNavigator;
let oldEmulation: string | undefined;

onMounted(() => {
  if (padNavigator.gamepadInputEmulation !== undefined) {
    oldEmulation = padNavigator.gamepadInputEmulation;
    padNavigator.gamepadInputEmulation = "gamepad";
  }
  document.addEventListener("fullscreenchange", onFullscreenChange);
  window.addEventListener("pointermove", onPointerMove);
  window.addEventListener("resize", onResize);
  if (!canvasEl.value) return;
  player = new SunPlayer({
    canvas: canvasEl.value, mac,
    requestTicket: () => props.requestTicket(),
    prefs: () => prefs, limits: () => props.limits,
    windowSize: () => ({
      width: boxEl.value?.clientWidth || window.innerWidth, height: boxEl.value?.clientHeight || window.innerHeight,
      dpr: window.devicePixelRatio || 1,
    }),
    update: (patch) => { Object.assign(state, patch); },
    connected: () => emit("connected"),
    ended: (reason) => { closeText(); emit("ended", reason); },
    hotkey: onHotkey,
    inside: (v) => { inside.value = v; },
  });
  trace.value = player.trace;
  player.start();
});
onBeforeUnmount(() => {
  document.removeEventListener("fullscreenchange", onFullscreenChange);
  window.removeEventListener("pointermove", onPointerMove);
  window.removeEventListener("resize", onResize);
  if (rateTimer) clearTimeout(rateTimer);
  cancelAnimationFrame(rafId);
  textAbort?.abort();
  player?.dispose();
  player = null;
  wake.dispose();
  if (oldEmulation !== undefined) padNavigator.gamepadInputEmulation = oldEmulation;
  keyboardLock?.unlock?.();
  if (fs.value && document.fullscreenElement) void document.exitFullscreen().catch(() => { /* 已經離開了 */ });
});
</script>

<template>
  <div class="sun-wrap" :class="{ 'sun-fs': fs }" data-testid="sun-screen">
    <div v-show="barShown" ref="topEl" class="sun-top" data-testid="sun-top">
      <div class="sun-toolbar">
        <span class="sun-status" :data-state="state.phase" data-testid="sun-status">
          <n-spin v-if="busy" :size="12" />
          <span v-else class="sun-dot" />
          <span>{{ statusText }}</span>
          <span class="sun-title">{{ title }}</span>
          <template v-if="live">
            <n-tag v-if="codecText" size="small" :bordered="false" round data-testid="sun-codec">{{ codecText }}</n-tag>
            <n-tooltip :delay="200">
              <template #trigger>
                <button type="button" class="sun-rate" :aria-expanded="traceOpen" data-testid="sun-rate" @click="toggleTrace">
                  <n-icon :component="NetDiagIcon" />
                  {{ t("sunweb.rate", { fps: state.stats.fps, mbps: mbps(state.stats.kbps) }) }}
                </button>
              </template>
              {{ t("sunweb.trace_open") }}
            </n-tooltip>
          </template>
          <ConnElapsed :active="live" :paused="resuming" />
        </span>
        <n-space :size="8" align="center">
          <!-- 連線中與斷線後也能改：編碼解不了、畫質太高連不上時，要先改設定才連得回去 -->
          <n-dropdown trigger="click" size="small" :options="asOptions(qualityMenu)" :show="menu === 'quality'"
                      @update:show="(v: boolean) => setMenu('quality', v)" @select="onQuality">
            <n-button size="tiny" data-testid="sun-quality">
              <template #icon><n-icon :component="QualityIcon" /></template>
              {{ t("sunweb.quality") }}<n-icon :component="ChevronDownIcon" style="margin-left:2px" />
            </n-button>
          </n-dropdown>
          <n-dropdown trigger="click" size="small" :options="asOptions(pictureMenu)" :show="menu === 'picture'"
                      @update:show="(v: boolean) => setMenu('picture', v)" @select="onPicture">
            <n-button size="tiny" data-testid="sun-picture">
              <template #icon><n-icon :component="ResolutionIcon" /></template>
              {{ t("sunweb.picture") }}<n-icon :component="ChevronDownIcon" style="margin-left:2px" />
            </n-button>
          </n-dropdown>
          <template v-if="live">
            <n-button-group size="tiny">
              <n-button :type="prefs.scale === 'fit' ? 'primary' : 'default'" data-testid="sun-fit"
                        @click="prefs.scale = 'fit'; focusScreen()">
                <template #icon><n-icon :component="ExpandIcon" /></template>{{ t("vnc.scale_fit") }}
              </n-button>
              <n-button :type="prefs.scale === 'native' ? 'primary' : 'default'" data-testid="sun-native"
                        @click="prefs.scale = 'native'; focusScreen()">
                <template #icon><n-icon :component="ReduceIcon" /></template>{{ t("vnc.scale_native") }}
              </n-button>
            </n-button-group>
            <n-popover trigger="click" placement="bottom" :show="menu === 'sound'"
                       @update:show="(v: boolean) => setMenu('sound', v)">
              <template #trigger>
                <n-button size="tiny" data-testid="sun-sound">
                  <template #icon><n-icon :component="silent || !state.audio || audioIssue ? SoundOffIcon : SoundIcon" /></template>
                  {{ t("sunweb.sound") }}<n-icon :component="ChevronDownIcon" style="margin-left:2px" />
                </n-button>
              </template>
              <div class="sun-pop">
                <div v-if="!state.audio" class="sun-note">{{ t("sunweb.sound_no_stream") }}</div>
                <div v-else-if="audioIssue" class="sun-note">{{ t("sunweb.sound_none") }}</div>
                <template v-else>
                  <label class="sun-row">
                    <n-switch size="small" :value="!prefs.muted" data-testid="sun-mute"
                              @update:value="(v: boolean) => { prefs.muted = !v; }" />
                    <span>{{ t("sunweb.sound_on") }}</span>
                  </label>
                  <div class="sun-label">{{ t("sunweb.volume", { n: Math.round(prefs.volume * 100) }) }}</div>
                  <n-slider v-model:value="prefs.volume" :min="0" :max="1" :step="0.05" :tooltip="false"
                            :disabled="prefs.muted" />
                </template>
              </div>
            </n-popover>
            <n-button size="tiny" data-testid="sun-send-text" @click="openText">
              <template #icon><n-icon :component="PasteIcon" /></template>{{ t("sunweb.send_text") }}
            </n-button>
            <n-dropdown trigger="click" size="small" :options="asOptions(keysMenu)" :show="menu === 'keys'"
                        @update:show="(v: boolean) => setMenu('keys', v)"
                        @select="(k: SpecialKey) => { void player?.specialKey(k); }">
              <n-button size="tiny" data-testid="sun-keys">
                <template #icon><n-icon :component="KeyIcon" /></template>
                {{ t("sunweb.keys") }}<n-icon :component="ChevronDownIcon" style="margin-left:2px" />
              </n-button>
            </n-dropdown>
            <n-popover trigger="click" placement="bottom" :show="menu === 'mouse'"
                       @update:show="(v: boolean) => setMenu('mouse', v)">
              <template #trigger>
                <n-button size="tiny" :type="state.lock === 'off' ? 'default' : 'primary'" data-testid="sun-mouse">
                  <template #icon><n-icon :component="GameMouseIcon" /></template>
                  {{ t("sunweb.mouse") }}<n-icon :component="ChevronDownIcon" style="margin-left:2px" />
                </n-button>
              </template>
              <div class="sun-pop">
                <div v-if="!mouseSupported" class="sun-note">{{ t("sunweb.mouse_none") }}</div>
                <template v-else>
                  <n-button size="small" type="primary" data-testid="sun-mouse-toggle" @click="toggleMouse">
                    <template #icon><n-icon :component="state.lock === 'off' ? GameMouseIcon : CancelIcon" /></template>
                    {{ state.lock === "off" ? t("sunweb.mouse_enter") : t("sunweb.mouse_exit") }}
                  </n-button>
                  <div class="sun-note">{{ t("sunweb.mouse_note") }}</div>
                  <div class="sun-note" data-testid="sun-esc-note">{{ escNote }}</div>
                  <div class="sun-label">{{ t("sunweb.sensitivity", { n: prefs.sensitivity }) }}</div>
                  <n-slider v-model:value="prefs.sensitivity" :min="SENSITIVITY_MIN" :max="SENSITIVITY_MAX" :step="0.25"
                            :tooltip="false" />
                </template>
                <label class="sun-row">
                  <n-switch v-model:value="prefs.localCursor" size="small" data-testid="sun-local-cursor" />
                  <span>{{ t("sunweb.local_cursor") }}</span>
                </label>
                <div class="sun-note">{{ t("sunweb.local_cursor_note") }}</div>
              </div>
            </n-popover>
            <n-popover trigger="click" placement="bottom" :show="menu === 'pads'"
                       @update:show="(v: boolean) => setMenu('pads', v)">
              <template #trigger>
                <n-button size="tiny" data-testid="sun-pads">
                  <template #icon><n-icon :component="GamepadIcon" /></template>
                  {{ t("sunweb.pads") }}<span v-if="state.pads.length" class="sun-count">{{ state.pads.length }}</span>
                  <n-icon :component="ChevronDownIcon" style="margin-left:2px" />
                </n-button>
              </template>
              <div class="sun-pop" data-testid="sun-pads-panel">
                <template v-if="!state.pads.length">
                  <div>{{ t("sunweb.pads_none") }}</div>
                  <div class="sun-note">{{ t("sunweb.pads_none_note") }}</div>
                </template>
                <div v-for="p in state.pads" :key="p.index" class="sun-pad">
                  <div class="sun-pad-head">
                    <n-tag v-if="p.slot !== null" size="small" type="success" :bordered="false" round>
                      {{ t("sunweb.pads_slot", { n: p.slot + 1 }) }}
                    </n-tag>
                    <span class="sun-pad-name" :title="p.name">{{ p.name }}</span>
                  </div>
                  <div v-if="padNote(p)" class="sun-note">{{ padNote(p) }}</div>
                  <n-button v-else-if="p.canRumble" size="tiny" :disabled="!prefs.rumble"
                            @click="player?.input.rumble.test(p.slot ?? 0)">
                    <template #icon><n-icon :component="GamepadIcon" /></template>{{ t("sunweb.pads_test") }}
                  </n-button>
                  <div v-else class="sun-note">{{ t("sunweb.pads_no_rumble") }}</div>
                </div>
                <label class="sun-row">
                  <n-switch v-model:value="prefs.swapAB" size="small" data-testid="sun-swap" />
                  <span>{{ t("sunweb.pads_swap") }}</span>
                </label>
                <label class="sun-row">
                  <n-switch v-model:value="prefs.rumble" size="small" /><span>{{ t("sunweb.pads_rumble") }}</span>
                </label>
              </div>
            </n-popover>
          </template>
          <n-button size="tiny" data-testid="sun-fullscreen" @click="setFullscreen(!fs)">
            <template #icon><n-icon :component="fs ? ReduceIcon : FullscreenIcon" /></template>
            {{ fs ? t("sunweb.fullscreen_exit") : t("sunweb.fullscreen") }}
          </n-button>
          <template v-if="state.phase === 'retrying'">
            <n-button size="tiny" data-testid="sun-retry-now" @click="player?.reconnectNow()">
              <template #icon><n-icon :component="RefreshIcon" /></template>{{ t("sunweb.retry_now") }}
            </n-button>
            <n-button size="tiny" type="error" ghost data-testid="sun-retry-cancel" @click="player?.cancelRetry()">
              <template #icon><n-icon :component="CancelIcon" /></template>{{ t("common.cancel") }}
            </n-button>
          </template>
          <n-button v-else-if="stopped" size="tiny" type="primary" data-testid="sun-reconnect" @click="reconnect">
            <template #icon><n-icon :component="RefreshIcon" /></template>{{ t("vnc.reconnect") }}
          </n-button>
          <template v-else>
            <n-tooltip :delay="200" :disabled="!keepText">
              <template #trigger>
                <n-button size="tiny" type="error" ghost :disabled="state.phase === 'leaving'"
                          :loading="state.leaving === 'leave'" data-testid="sun-leave" @click="leave('leave')">
                  <template #icon><n-icon :component="CancelIcon" /></template>{{ t("sunweb.leave") }}
                </n-button>
              </template>
              <span class="sun-tip">{{ keepText }}</span>
            </n-tooltip>
            <n-popconfirm v-if="live || state.leaving === 'quit'" :show="menu === 'end'"
                          @update:show="(v: boolean) => setMenu('end', v)" @positive-click="leave('quit')">
              <template #trigger>
                <n-button size="tiny" type="error" :disabled="state.phase === 'leaving'"
                          :loading="state.leaving === 'quit'" data-testid="sun-end">
                  <template #icon><n-icon :component="LogoutIcon" /></template>{{ t("sunweb.end") }}
                </n-button>
              </template>
              <span class="sun-tip">{{ t("sunweb.end_confirm") }}</span>
            </n-popconfirm>
          </template>
        </n-space>
      </div>
      <!-- 統計資料獨立一行：跟按鈕擠在同一行時，寬度不夠會把整排按鈕推到第二行 -->
      <div v-if="live && prefs.showStats && state.ready" class="sun-stats-row">
        <n-tooltip :delay="200">
          <template #trigger>
            <span class="sun-stats" data-testid="sun-stats">
              {{ t("sunweb.stats_line", {
                codec: codecText, w: state.video.width, h: state.video.height, want: mbps(state.ready.bitrateKbps),
                decode: state.stats.decodeMs.toFixed(1), delay: state.stats.delayMs, dropped: state.stats.dropped,
              }) }}<template v-if="state.stats.rttMs !== null"> · {{ t("sunweb.stats_rtt", { n: state.stats.rttMs }) }}</template>
            </span>
          </template>
          <span class="sun-tip">{{ t("sunweb.stats_hint") }}</span>
        </n-tooltip>
      </div>
      <n-alert v-if="state.phase === 'error'" type="error" :show-icon="true" style="margin:8px 0" data-testid="sun-error">
        {{ problem }}
        <div v-if="state.error?.detail" class="sun-detail" data-testid="sun-detail">{{ state.error.detail }}</div>
      </n-alert>
    </div>

    <!-- 觸控裝置沒有滑鼠可以移到上緣，也沒有快速鍵 -->
    <button v-if="!barShown" type="button" class="sun-handle" :aria-label="t('sunweb.show_toolbar')"
            data-testid="sun-handle" @click="openBar(true)">
      <n-icon :component="ChevronDownIcon" :size="16" />
    </button>

    <div class="sun-disp">
      <div ref="boxEl" class="sun-box" :class="[`sun-${prefs.scale}`, { 'term-dim': state.hasFrame && !live }]"
           @pointerdown="openBar(false)">
        <canvas ref="canvasEl" class="sun-canvas" :class="{ 'sun-hide-cursor': hideCursor }" :style="canvasStyle"
                tabindex="0" data-testid="sun-canvas" />
      </div>

      <SunshineTrace v-if="live && traceOpen && trace" :trace="trace" @close="toggleTrace" />
      <div v-if="live" class="sun-notices" :class="{ 'sun-notices-low': traceOpen }">
        <n-button v-if="state.audio === 'suspended' && !silent" size="small" type="primary" data-testid="sun-enable-sound"
                  @click="player?.resumeAudio(); focusScreen()">
          <template #icon><n-icon :component="SoundIcon" /></template>{{ t("sunweb.sound_enable") }}
        </n-button>
        <n-alert v-if="state.idleSoon !== null" type="warning" class="sun-notice" data-testid="sun-idle-soon">
          {{ t("errors.sun_idle_soon", { n: state.idleSoon }) }}
        </n-alert>
        <n-alert v-if="state.maxSoon !== null" type="warning" class="sun-notice" data-testid="sun-max-soon">
          {{ t("errors.sun_max_soon", { t: fmtClock(state.maxSoon) }) }}
        </n-alert>
        <n-alert v-if="state.congested" type="warning" closable class="sun-notice" data-testid="sun-congested"
                 @close="player?.dismissCongestion()">
          <span class="sun-notice-row">
            <template v-if="(state.ready?.bitrateKbps ?? 0) > MIN_KBPS">
              {{ t("sunweb.congested") }}
              <n-button size="tiny" data-testid="sun-lower" @click="lower">
                <template #icon><n-icon :component="QualityIcon" /></template>{{ t("sunweb.lower") }}
              </n-button>
            </template>
            <template v-else>{{ t("sunweb.congested_min") }}</template>
          </span>
        </n-alert>
        <n-alert v-if="state.loweredTo !== null && !loweredSeen" type="info" closable class="sun-notice"
                 data-testid="sun-lowered" @close="loweredSeen = true">
          <span class="sun-notice-row">
            {{ t("sunweb.lowered", { n: mbps(state.loweredTo) }) }}
            <n-button size="tiny" data-testid="sun-restore" @click="player?.restoreQuality()">
              <template #icon><n-icon :component="RefreshIcon" /></template>{{ t("sunweb.restore") }}
            </n-button>
          </span>
        </n-alert>
        <n-alert v-if="state.unsupported && !codecSeen" type="info" closable class="sun-notice"
                 data-testid="sun-codec-fallback" @close="codecSeen = true">
          {{ t("sunweb.codec_fallback", { name: codecLabel(state.unsupported) }) }}
        </n-alert>
        <n-alert v-if="audioIssue && !audioSeen" type="info" closable class="sun-notice" data-testid="sun-audio-none"
                 @close="audioSeen = true">
          {{ t("sunweb.sound_none") }}
        </n-alert>
      </div>
      <div v-if="live && state.lock === 'paused'" class="sun-center" data-testid="sun-resume">
        <span class="sun-resume">{{ t("sunweb.mouse_resume") }}</span>
      </div>
      <div v-if="busy" class="sun-center" data-testid="sun-wait">
        <div class="sun-wait"><n-spin :size="22" /><div>{{ busyText }}</div></div>
      </div>
      <ConsoleDisconnectedOverlay :show="overlay !== null" :error="state.phase === 'error'" :message="overlay?.title"
                                  :hint="overlay?.hint" />
    </div>

    <n-modal :show="dlg.show" preset="card" :title="t('sunweb.send_text')" style="width:560px;max-width:92vw"
             data-testid="sun-text-modal" @update:show="(v: boolean) => { if (!v) closeText(); }"
             @after-leave="focusScreen">
      <n-input v-model:value="dlg.text" type="textarea" :autosize="{ minRows: 6, maxRows: 14 }" :disabled="dlg.active"
               :placeholder="t('sunweb.send_text_ph')" data-testid="sun-text-input" />
      <div class="sun-note sun-note-row">
        <span>{{ t("sunweb.send_text_note", { max: TEXT_MAX_CHARS }) }}</span>
        <span :class="{ 'sun-over': textCount > TEXT_MAX_CHARS }">
          {{ t("sunweb.send_text_count", { n: textCount, max: TEXT_MAX_CHARS }) }}
        </span>
      </div>
      <label class="sun-row sun-text-opt">
        <n-switch v-model:value="textKeys" size="small" :disabled="dlg.active" :aria-label="t('sunweb.send_text_keys')"
                  data-testid="sun-text-keys" />
        <span>{{ t("sunweb.send_text_keys") }}</span>
      </label>
      <div class="sun-note">{{ t("sunweb.send_text_keys_note") }}</div>
      <n-alert v-if="linuxHost" type="warning" class="sun-text-opt" data-testid="sun-text-linux">
        {{ t("sunweb.send_text_linux") }}
      </n-alert>
      <div v-if="dlg.active" class="sun-progress" data-testid="sun-text-progress">
        <n-spin :size="12" />{{ t("sunweb.send_text_progress", { done: dlg.done, total: dlg.total }) }}
      </div>
      <template #footer>
        <n-space justify="end">
          <n-button v-if="dlg.active" size="small" type="warning" data-testid="sun-text-stop" @click="textAbort?.abort()">
            <template #icon><n-icon :component="CancelIcon" /></template>{{ t("sunweb.send_text_stop") }}
          </n-button>
          <n-button v-else size="small" @click="closeText">
            <template #icon><n-icon :component="CancelIcon" /></template>{{ t("common.cancel") }}
          </n-button>
          <n-button size="small" type="primary" :loading="dlg.active" data-testid="sun-text-submit"
                    :disabled="!live || dlg.active || !textCount || textCount > TEXT_MAX_CHARS" @click="submitText">
            <template #icon><n-icon :component="SendIcon" /></template>{{ t("sunweb.send_text_submit") }}
          </n-button>
        </n-space>
      </template>
    </n-modal>
  </div>
</template>

<style scoped>
.sun-wrap { flex: 1; width: 100%; min-width: 0; min-height: 0; display: flex; flex-direction: column; position: relative; }
.sun-toolbar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; padding: 4px 2px; gap: 8px; }
.sun-status { font-size: 13px; display: inline-flex; align-items: center; gap: 7px; padding: 3px 11px;
  border-radius: 999px; font-weight: 500; background: rgba(128, 128, 128, .12); color: #888;
  flex-wrap: wrap; row-gap: 4px; max-width: 100%; min-width: 0; }
.sun-status > * { flex: none; max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@media (max-width: 640px) { .sun-status { border-radius: 14px; } }
.sun-status[data-state="live"] { color: #18a058; background: rgba(24, 160, 88, .14); }
.sun-status[data-state="connecting"], .sun-status[data-state="retrying"], .sun-status[data-state="switching"],
.sun-status[data-state="leaving"] { color: #d99812; background: rgba(217, 152, 18, .14); }
.sun-status[data-state="error"] { color: #d03050; background: rgba(208, 48, 80, .14); }
.sun-dot { width: 8px; height: 8px; border-radius: 50%; background: currentColor; }
.sun-title { opacity: .7; font-variant-numeric: tabular-nums; }
/* 數字每秒在變，給固定寬度，後面的項目與換行位置才不會跟著跳 */
.sun-rate { font: inherit; font-variant-numeric: tabular-nums; min-width: 142px; display: inline-flex; align-items: center; gap: 4px;
  padding: 0 6px; border: 0; border-radius: 6px; background: none; color: inherit; cursor: pointer; }
.sun-rate:hover, .sun-rate[aria-expanded="true"] { background: rgba(128, 128, 128, .22); }
.sun-rate:focus-visible { outline: 2px solid currentColor; outline-offset: -2px; }
.sun-stats-row { display: flex; padding: 0 2px 4px 13px; }
.sun-stats { font-size: 11px; opacity: .7; line-height: 16px; font-variant-numeric: tabular-nums; }
.sun-detail { margin-top: 4px; font-size: 12px; opacity: .8; word-break: break-word; }

.sun-disp { position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column; }
.sun-box { flex: 1; min-height: 0; background: #000; border-radius: 10px; border: 1px solid #2b2b30; position: relative;
  box-shadow: 0 10px 30px rgba(0, 0, 0, .30), 0 3px 10px rgba(0, 0, 0, .20); }
.sun-box.sun-fit { overflow: hidden; }
.sun-box.sun-native { overflow: auto; }
.sun-canvas { display: block; width: 100%; height: 100%; object-fit: contain; outline: none; background: #000;
  touch-action: none; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none; }
/* 主機的游標已經在畫面裡，影像範圍內不再顯示本地的；黑邊上照常顯示 */
.sun-hide-cursor { cursor: none; }
.term-dim { filter: grayscale(1) brightness(.45); pointer-events: none; transition: filter .25s; }

/* 提示浮在畫面上緣，不佔版面，出現與消失時畫面才不會跳動 */
.sun-notices { position: absolute; z-index: 20; top: 10px; left: 0; right: 0; padding: 0 10px; pointer-events: none;
  display: flex; flex-direction: column; align-items: center; gap: 8px; }
/* 「慢在哪一段」開著時讓開：寬的畫面排到它右邊，窄的改到下緣，不蓋住結論 */
.sun-notices-low { left: 470px; }
@media (max-width: 900px) { .sun-notices-low { left: 0; top: auto; bottom: 10px; } }
.sun-notices > * { pointer-events: auto; max-width: min(640px, 100%); }
/* 深色主題的提示底色是半透明的，蓋在畫面上會看不清楚，所以墊一層不透明的底 */
.sun-notice { box-shadow: 0 4px 16px rgba(0, 0, 0, .35); background-color: v-bind("theme.popoverColor") !important;
  background-image: linear-gradient(var(--n-color), var(--n-color)); }
.sun-notice-row { display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.sun-center { position: absolute; inset: 0; z-index: 15; display: flex; align-items: center; justify-content: center;
  padding: 16px; pointer-events: none; }
.sun-wait { display: flex; flex-direction: column; align-items: center; gap: 12px; color: #d8dee9; font-size: 14px; text-align: center; }
.sun-resume { padding: 8px 18px; border-radius: 999px; background: rgba(0, 0, 0, .72); color: #fff; font-size: 15px; }

.sun-pop { width: 260px; max-width: 80vw; display: flex; flex-direction: column; gap: 8px; }
.sun-row { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.sun-label { font-size: 12px; }
.sun-note { font-size: 11px; opacity: .7; line-height: 1.5; }
.sun-note-row { margin-top: 6px; display: flex; justify-content: space-between; gap: 12px; }
.sun-text-opt { margin-top: 12px; }
.sun-note-row > :last-child { flex: none; font-variant-numeric: tabular-nums; }
.sun-over { color: #d03050; font-weight: 600; }
.sun-tip { display: inline-block; max-width: min(320px, calc(100vw - 150px)); line-height: 1.5; }
.sun-count { margin-left: 4px; font-variant-numeric: tabular-nums; }
.sun-pad { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; }
.sun-pad-head { display: flex; align-items: center; gap: 6px; max-width: 100%; }
.sun-pad-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; }
.sun-progress { display: flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 12.5px; }

/* 全螢幕：蓋滿整頁，工具列浮在畫面上。選單與對話框（Naive 從 2000 起）仍然在上面 */
.sun-wrap.sun-fs { position: fixed; inset: 0; z-index: 1000; background: #000; }
.sun-fs .sun-top { position: absolute; z-index: 40; top: 0; left: 0; right: 0; padding: 4px 10px;
  background: #eef1f8; color: #1f2937; box-shadow: 0 6px 20px rgba(0, 0, 0, .45); }
html[data-theme="dark"] .sun-fs .sun-top { background: #101828; color: #e8f0fb; }
.sun-fs .sun-box { border: 0; border-radius: 0; box-shadow: none; }
.sun-handle { display: none; position: absolute; z-index: 40; top: 0; left: 50%; transform: translateX(-50%);
  width: 64px; height: 24px; align-items: center; justify-content: center; border: 0; border-radius: 0 0 10px 10px;
  background: rgba(20, 24, 34, .55); color: #fff; cursor: pointer; }
@media (any-pointer: coarse) { .sun-handle { display: inline-flex; } }
</style>
