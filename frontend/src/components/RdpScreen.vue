<script setup lang="ts">
import { credSuffix, defaultCredId } from "@/utils/savedCreds";
import { wsErrorText, revokedCloseText } from "@/utils/wsError";
import ConnElapsed from "@/components/ConnElapsed.vue";
import ConsoleRouteNote from "@/components/ConsoleRouteNote.vue";
/**
 * RDP 畫面（原生 canvas）。先換 ticket → 開 WebSocket → 橋接後端 aardwolf。
 * 後端把畫面以 PNG tile 串流過來畫到 canvas；鍵鼠/滾輪事件回送。
 * 帳密只在連線時送出，前端不保存（或選已存帳密以 reference 連線）。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";
import {
  NForm, NFormItem, NInput, NInputNumber, NButton, NSpace, NAlert, NIcon, NSpin, NTag,
  NSelect, NSwitch, NPopconfirm, NCard, NDropdown, NTooltip, useMessage,
} from "naive-ui";
import {
  requestRdpTicket, buildRdpWsUrl,
  listRdpCredentials, createRdpCredential, deleteRdpCredential, type RdpCredential,
} from "@/api/rdp";
import { buildSendKeysMenu, makeSendCombo, KEY_COMBOS } from "@/composables/useSendKeys";
import GuacView from "@/components/GuacView.vue";
import { consoleEndpoint } from "@/utils/relayWs";
import { consoleEngineLabel } from "@/utils/consoleEngine";
import { DisplayIcon, CancelIcon, RefreshIcon, DeleteIcon, ChevronDownIcon, ExpandIcon, KeyIcon, PasteIcon } from "@/icons";
import ConsoleDisconnectedOverlay from "@/components/ConsoleDisconnectedOverlay.vue";

const props = withDefaults(defineProps<{
  addressId: string;
  ip: string;
  hostname?: string | null;
  deviceName?: string | null;
  fullHeight?: boolean;
}>(), { fullHeight: false, hostname: null, deviceName: null });

const { t } = useI18n();
const msg = useMessage();

// 解析度選項（auto = 依目前視窗大小）
const resOptions = computed(() => [
  { label: t("rdp.res_auto"), value: "auto" },
  { label: "1280 × 800", value: "1280x800" },
  { label: "1366 × 768", value: "1366x768" },
  { label: "1600 × 900", value: "1600x900" },
  { label: "1920 × 1080", value: "1920x1080" },
]);
// 依 auto/固定值決定要送給後端的畫面尺寸（後端會再 clamp 到 640–2560）
function resolveSize(): [number, number] {
  if (form.resolution === "auto") {
    // 量測實際 canvas 容器（full-height 模式下 flex 填滿剩餘空間）→ 完全吻合、無捲軸
    const box = canvasBoxEl.value;
    const w = Math.max(640, Math.min(2560, Math.floor(box?.clientWidth || (window.innerWidth - 24))));
    const h = Math.max(480, Math.min(2560, Math.floor(box?.clientHeight || (window.innerHeight - 80))));
    return [w, h];
  }
  const [w, h] = form.resolution.split("x").map((n) => parseInt(n, 10));
  return [w, h];
}

// 已存帳密（by-user，RDP）
const savedCreds = ref<RdpCredential[]>([]);
const selectedCredId = ref<string | null>(null);
const remember = ref(false);
const rememberLabel = ref("");
const credOptions = ref<{ label: string; value: string }[]>([]);

async function loadCreds() {
  try {
    savedCreds.value = await listRdpCredentials(props.addressId);
    credOptions.value = [
    { label: t('ssh.cred_manual'), value: null as unknown as string },
    ...savedCreds.value.map((c) => ({
      label: `${c.label}（${c.domain ? c.domain + "\\" : ""}${c.username}）${credSuffix(t, c)}`,
      value: c.id,
    }))];
    // 位址換手前存的不自動帶入：RDP 不驗憑證，會直接把帳密送給現在這台（utils/savedCreds）
    if (!selectedCredId.value) selectedCredId.value = defaultCredId(savedCreds.value);
  } catch { /* 靜默 */ }
}
async function delSelectedCred() {
  if (!selectedCredId.value) return;
  try {
    await deleteRdpCredential(selectedCredId.value);
    selectedCredId.value = null;
    await loadCreds();
    msg.success(t("common.ok"));
  } catch { msg.error(t("errors.server")); }
}
onMounted(loadCreds);

type Phase = "form" | "connecting" | "connected" | "closed" | "error";
const phase = ref<Phase>("form");
// 這條連線是否經由跳板（issue #24）：畫面上的位址是目標，實際路徑多了一跳
const viaJump = ref("");
const viaKind = ref("jump");   // "jump"／"agent"（經由掃描代理中繼，issue #24 階段二）
const errorMsg = ref("");

const form = reactive({
  username: "",
  password: "",
  domain: "",
  resolution: "auto",
  // 連接埠（使用者 2026-10-11：VNC 可以選，RDP 沒有）
  port: 3389,
});

const canvasEl = ref<HTMLCanvasElement | null>(null);
const canvasBoxEl = ref<HTMLElement | null>(null);
let ctx: CanvasRenderingContext2D | null = null;
let ws: WebSocket | null = null;
// heartbeat：每 20s 送 ping；45s 內沒收到任何訊息（含 pong）→ 判定斷線
let pingTimer: ReturnType<typeof setInterval> | null = null;
let watchdogTimer: ReturnType<typeof setInterval> | null = null;
let lastRecv = 0;
let lastMove = 0;
const PING_MS = 20_000;
const DEAD_MS = 45_000;
const MOVE_THROTTLE = 30;

// 畫面縮放：fit=自動調整大小（CSS 縮放符合視窗、跟著視窗變動、不出捲軸）/ native=原始解析度（1:1）
// 註：aardwolf RDP 無法連線中熱改解析度，故 framebuffer 維持連線當下的尺寸，fit 只縮放顯示。
const scaleMode = ref<"fit" | "native">("fit");
let srvW = 0, srvH = 0;
let ro: ResizeObserver | null = null;
let sessionCfg: Record<string, unknown> | null = null;  // 本次連線憑證，供「重新調整大小」重連複用
// guacd 引擎（系統設定選的）：畫面與鍵鼠交給 GuacView，這個元件只留表單與工具列
const guacRef = ref<InstanceType<typeof GuacView> | null>(null);
// 狀態列的「引擎」標示（這次連線實際用的引擎，來自票證）
const engineLabel = ref("");
const guacSession = ref<{ key: number; url: string; relay: string; config: Record<string, unknown>;
  fixedSize: [number, number] | null } | null>(null);
function applyScale() {
  const c = canvasEl.value, box = canvasBoxEl.value;
  if (!c || !box || !srvW || !srvH) return;
  if (scaleMode.value === "native") { c.style.width = ""; c.style.height = ""; return; }
  const s = Math.min(box.clientWidth / srvW, box.clientHeight / srvH);
  c.style.width = Math.max(1, Math.round(srvW * s)) + "px";
  c.style.height = Math.max(1, Math.round(srvH * s)) + "px";
}
function mapXY(e: MouseEvent): { x: number; y: number } {
  const c = canvasEl.value;
  if (!c || !c.clientWidth || !c.clientHeight) return { x: e.offsetX, y: e.offsetY };
  return { x: Math.round(e.offsetX * (c.width / c.clientWidth)), y: Math.round(e.offsetY * (c.height / c.clientHeight)) };
}

function wsSend(obj: Record<string, unknown>) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

// 控制端貼上文字到被控端（需管理者於系統設定開啟；單向、純文字）
const clipboardPaste = ref(false);
async function pasteToRemote() {
  if (guacSession.value) {
    // guacd：寫進被控端剪貼簿，再由使用者在遠端按 Ctrl+V（跟另外兩個引擎一樣）
    const r = await guacRef.value?.paste();
    if (r === "denied") msg.error(t("rdp.paste_denied"));
    else if (r === "empty") msg.warning(t("rdp.paste_empty"));
    else msg.success(t("rdp.paste_set"));
    guacRef.value?.focus();
    return;
  }
  let text = "";
  try { text = await navigator.clipboard.readText(); }
  catch { msg.error(t("rdp.paste_denied")); return; }
  if (!text) { msg.warning(t("rdp.paste_empty")); return; }
  wsSend({ type: "clip", text });   // 後端回 clip_ack 才提示實際送出字數
  canvasEl.value?.focus();
}

// 送出特殊按鍵（RDP 一律 Windows 目標 → 不含 macOS 組合）
const sendKeysMenu = buildSendKeysMenu(false);
const _sendCombo = makeSendCombo(wsSend);
function onSendKey(key: string) {
  if (guacSession.value) { guacRef.value?.sendCombo(KEY_COMBOS[key] || []); return; }
  _sendCombo(key); canvasEl.value?.focus();
}

function onVisibility() {
  // 分頁切回前景：重置計時窗，避免背景期間 lastRecv 變舊 → 一回前景就被 watchdog 誤判斷線
  if (!document.hidden) lastRecv = Date.now();
}
function stopHeartbeat() {
  if (pingTimer) { clearInterval(pingTimer); pingTimer = null; }
  if (watchdogTimer) { clearInterval(watchdogTimer); watchdogTimer = null; }
  document.removeEventListener("visibilitychange", onVisibility);
}
function startHeartbeat() {
  stopHeartbeat();
  lastRecv = Date.now();
  document.addEventListener("visibilitychange", onVisibility);
  pingTimer = setInterval(() => wsSend({ type: "ping" }), PING_MS);
  watchdogTimer = setInterval(() => {
    // 背景分頁：瀏覽器節流 setInterval、heartbeat 不準 → 不判定斷線（連線由 WS 傳輸層
    // uvicorn ws-ping/pong 維持，真正斷線走 ws.onclose）。切走再切回不會誤斷。
    if (document.hidden) return;
    if (phase.value === "connected" && Date.now() - lastRecv > DEAD_MS) {
      teardown();
      phase.value = "closed";
    }
  }, 5_000);
}

function teardown() {
  stopHeartbeat();
  guacRef.value?.disconnect();
  try { ws?.close(); } catch { /* noop */ }
  ws = null;
  ro?.disconnect(); ro = null;
  sessionCfg = null;
}

// ── 輸入事件 → 後端 ──
const BMAP: Record<number, number> = { 0: 0, 2: 1, 1: 2 }; // 瀏覽器 button → RDP（左/右/中）
function onMouseMove(e: MouseEvent) {
  const now = Date.now();
  if (now - lastMove < MOVE_THROTTLE) return;
  lastMove = now;
  wsSend({ type: "m", move: true, ...mapXY(e) });
}
function onMouseDown(e: MouseEvent) {
  e.preventDefault();
  canvasEl.value?.focus();
  wsSend({ type: "m", b: BMAP[e.button] ?? 0, p: true, ...mapXY(e) });
}
function onMouseUp(e: MouseEvent) {
  e.preventDefault();
  wsSend({ type: "m", b: BMAP[e.button] ?? 0, p: false, ...mapXY(e) });
}
function onWheel(e: WheelEvent) {
  e.preventDefault();
  wsSend({ type: "m", wheel: true, dir: e.deltaY < 0 ? 1 : -1, ...mapXY(e) });
}
function onKey(e: KeyboardEvent, pressed: boolean) {
  e.preventDefault();
  wsSend({ type: "k", key: e.key, code: e.code, ch: e.key && e.key.length === 1 ? e.key : "", p: pressed });
}

async function connect() {
  errorMsg.value = "";
  if (!selectedCredId.value && !form.username.trim()) { errorMsg.value = t("rdp.err_username"); return; }
  phase.value = "connecting";

  let credId: string | null = selectedCredId.value;
  if (!credId && remember.value) {
    try {
      const saved = await createRdpCredential({
        label: rememberLabel.value.trim() || `${form.username.trim()}@${props.ip}`,
        username: form.username.trim(),
        domain: form.domain.trim() || null,
        target_ip_id: props.addressId,
        password: form.password,
      });
      credId = saved.id;
      // 記進本地狀態 → 同一分頁「重新連線」直接沿用剛存的憑證，不再跳帳密輸入
      selectedCredId.value = saved.id;
      remember.value = false;
      void loadCreds();
    } catch (e: any) {
      phase.value = "error";
      errorMsg.value = e?.response?.data?.detail || t("rdp.err_save_cred");
      return;
    }
  }

  // 記住本次連線憑證，供「重新調整大小」重連時複用（不再向使用者詢問）
  sessionCfg = credId
    ? { credential_id: credId, port: form.port }
    : { username: form.username.trim(), password: form.password, domain: form.domain.trim() || undefined,
        port: form.port };
  form.password = "";  // UI 不留明文（sessionCfg 已持有副本供重連）
  await nextTick();
  const [w, h] = resolveSize();   // 在 nextTick 後量測容器（auto 才能對齊實際可用空間）
  await startSession(w, h);
}

// 開一條 RDP session（取 ticket → 開 WS → 送 config）。connect 與 reconnectFit 共用。
async function startSession(w: number, h: number) {
  let ticket;
  try {
    ticket = await requestRdpTicket(props.addressId);
  } catch (e: any) {
    phase.value = "error";
    errorMsg.value = e?.response?.data?.detail || t("rdp.err_ticket");
    return;
  }
  clipboardPaste.value = !!ticket.clipboard_paste;
  engineLabel.value = consoleEngineLabel(ticket.engine);
  if (ticket.engine === "guacd") {
    // 解析度選「自動」就讓 guacd 跟著視窗大小走（display-update），選固定值就固定
    const to = consoleEndpoint(ticket, buildRdpWsUrl);
    viaJump.value = "";
    guacSession.value = {
      key: Date.now(), url: to.url, relay: to.relay,
      config: { ...(sessionCfg || {}), ...to.hello },
      fixedSize: form.resolution === "auto" ? null : [w, h],
    };
    return;
  }
  guacSession.value = null;
  await nextTick();
  if (!canvasEl.value) { phase.value = "error"; errorMsg.value = t("rdp.err_ticket"); return; }
  canvasEl.value.width = w; canvasEl.value.height = h;
  srvW = w; srvH = h;
  ctx = canvasEl.value.getContext("2d");
  nextTick(() => {
    applyScale();
    if (!ro && canvasBoxEl.value) { ro = new ResizeObserver(() => applyScale()); ro.observe(canvasBoxEl.value); }
  });
  ws = new WebSocket(buildRdpWsUrl(ticket.ws_path, ticket.ticket));
  ws.onopen = () => { wsSend({ type: "config", ...(sessionCfg || {}), width: w, height: h }); startHeartbeat(); };
  ws.onmessage = (ev) => {
    lastRecv = Date.now();
    let payload: any;
    try { payload = JSON.parse(ev.data); } catch { return; }
    switch (payload.type) {
      case "pong": break;
      case "img": {
        const im = new Image();
        im.onload = () => ctx?.drawImage(im, payload.x, payload.y);
        im.src = "data:image/png;base64," + payload.d;
        break;
      }
      case "status":
        if (payload.state === "connected") {
          // 後端回報的才是實際尺寸（FreeRDP 會把寬度捨成偶數）。照要求的尺寸開 canvas
          // 會多出一欄永遠黑著的像素，mapXY 的比例也跟著差那一格 —— 愈靠右偏得愈多。
          const aw = Number(payload.width) || 0, ah = Number(payload.height) || 0;
          if (aw > 0 && ah > 0 && canvasEl.value
              && (canvasEl.value.width !== aw || canvasEl.value.height !== ah)) {
            canvasEl.value.width = aw; canvasEl.value.height = ah;
            srvW = aw; srvH = ah;
            applyScale();
          }
          phase.value = "connected"; nextTick(() => canvasEl.value?.focus());
        }
        else if (payload.state === "via_jump") { viaJump.value = payload.via || ""; viaKind.value = payload.via_kind || "jump"; }
        else if (payload.state === "disconnected") phase.value = "closed";
        break;
      case "notice":
        // 非致命提醒（例如「這個字元打不出來」）。後端已經自己節流成一次一連線。
        msg.warning(wsErrorText(payload));
        break;
      case "clip_ack":
        if (payload.ok && payload.n > 0) msg.success(t("rdp.paste_sent", { n: payload.n }));
        else msg.warning(t("rdp.paste_empty"));
        break;
      case "error":
        phase.value = "error";
        errorMsg.value = wsErrorText(payload, t("rdp.err_generic"));
        break;
    }
  };
  ws.onclose = (ev) => {
    const revoked = revokedCloseText(ev);
    if (revoked) { phase.value = "error"; errorMsg.value = revoked; return; }
    if (phase.value !== "error") phase.value = "closed";
  };
  ws.onerror = () => {
    if (phase.value !== "error" && phase.value !== "connected") {
      phase.value = "error";
      errorMsg.value = t("rdp.err_ws");
    }
  };
}

// 「重新調整大小」：以目前視窗大小重新連線。RDP 本身沒有連線中改解析度的路（那要 display-control
// 通道），兩個引擎都一樣 → 重建 session 取得原生清晰畫面。
async function reconnectFit() {
  if (guacSession.value) { guacRef.value?.refit(); return; }   // guacd 可以連線中直接改解析度
  if (!sessionCfg) return;
  phase.value = "connecting";
  stopHeartbeat();
  const old = ws; ws = null;
  if (old) { old.onclose = null; old.onmessage = null; old.onerror = null; try { old.close(); } catch { /* noop */ } }
  await nextTick();
  const box = canvasBoxEl.value;
  const w = Math.max(640, Math.min(2560, Math.floor(box?.clientWidth || (window.innerWidth - 24))));
  const h = Math.max(480, Math.min(2560, Math.floor(box?.clientHeight || (window.innerHeight - 80))));
  await startSession(w, h);
}

function disconnect() {
  wsSend({ type: "close" });
  teardown();
  phase.value = "closed";
}
function backToForm() {
  teardown();
  guacSession.value = null;
  phase.value = "form";
}
function onGuacError(text: string) { phase.value = "error"; errorMsg.value = text; }

onBeforeUnmount(teardown);
</script>

<template>
  <div class="rdp-wrap" :class="{ 'rdp-full': fullHeight, 'rdp-center': fullHeight && phase === 'form' }">
    <!-- 連線設定表單 -->
    <div v-if="phase === 'form'" class="rdp-form">
      <n-card size="small" :bordered="true" class="console-connect-card">
        <template #header>
          <span style="display:flex;align-items:center;gap:8px">
            <n-icon :component="DisplayIcon" :size="18" />
            <span>{{ t("rdp.connect_to", { ip }) }}</span>
          </span>
        </template>
        <!-- 已存帳密 -->
        <div v-if="savedCreds.length" class="rdp-saved-row">
          <span class="rdp-saved-label">{{ t("rdp.saved_cred") }}</span>
          <n-select v-model:value="selectedCredId" :options="credOptions" clearable size="small"
                    :placeholder="t('rdp.saved_cred_ph')" style="flex:1" />
          <n-popconfirm v-if="selectedCredId" @positive-click="delSelectedCred">
            <template #trigger>
              <n-button quaternary type="error" size="small">
                <template #icon><n-icon :component="DeleteIcon" /></template>
              </n-button>
            </template>
            {{ t("rdp.saved_cred_del_confirm") }}
          </n-popconfirm>
        </div>

        <n-form label-placement="left" :label-width="92" size="small">
          <template v-if="!selectedCredId">
            <n-form-item :label="t('rdp.username')">
              <n-input v-model:value="form.username" placeholder="Administrator" autofocus
                       @keyup.enter="connect" />
            </n-form-item>
            <n-form-item :label="t('rdp.password')">
              <n-input v-model:value="form.password" type="password" show-password-on="click"
                       @keyup.enter="connect" />
            </n-form-item>
            <n-form-item :label="t('rdp.domain')">
              <n-input v-model:value="form.domain" :placeholder="t('rdp.domain_ph')"
                       @keyup.enter="connect" />
            </n-form-item>
          </template>

          <n-form-item :label="t('rdp.resolution')">
            <n-select v-model:value="form.resolution" :options="resOptions"
                      :consistent-menu-width="false" style="width:180px" />
          </n-form-item>

          <n-form-item :label="t('rdp.port')">
            <n-input-number v-model:value="form.port" :min="1" :max="65535" style="width:140px"
                            data-testid="rdp-port" />
          </n-form-item>

          <n-form-item v-if="!selectedCredId" :label="t('rdp.remember')">
            <n-space vertical :size="4" style="width:100%">
              <n-switch v-model:value="remember" />
              <n-input v-if="remember" v-model:value="rememberLabel" size="small"
                       :placeholder="t('rdp.remember_label_ph')" />
            </n-space>
          </n-form-item>

          <!-- 按連線之前就看得到會走哪條路（直連／跳板／掃描代理）、走不通的話原因 -->

          <ConsoleRouteNote :address-id="props.addressId" />

          <n-alert :show-icon="false" type="info" style="margin-bottom:10px">
            {{ selectedCredId ? t("rdp.use_saved_hint") : (remember ? t("rdp.store_hint") : t("rdp.no_store_hint")) }}
          </n-alert>
          <n-space justify="end">
            <n-button type="primary" @click="connect">
              <template #icon><n-icon :component="DisplayIcon" /></template>
              {{ t("rdp.connect") }}
            </n-button>
          </n-space>
        </n-form>
      </n-card>
    </div>

    <!-- 畫面 -->
    <div v-show="phase !== 'form'" class="rdp-screen-area" :class="{ 'rdp-full': fullHeight }">
      <div class="rdp-toolbar">
        <span class="rdp-status" :data-state="phase">
          <n-spin v-if="phase === 'connecting'" :size="12" />
          <span v-else class="rdp-dot" />
          <span>{{ t(`rdp.state_${phase}`) }}</span>
          <span class="rdp-ip">{{ ip }}</span>
          <n-tag v-if="hostname" size="small" :bordered="false" round>{{ hostname }}</n-tag>
          <span class="conn-proto conn-proto--rdp">RDP</span>
          <n-tag v-if="viaJump" size="small" type="warning" :bordered="false" round>
            {{ viaKind === "agent" ? t("relay.via_agent") : viaKind === "node" ? t("relayNodes.via") : t("jump_hosts.via") }}：{{ viaJump }}
          </n-tag>
          <n-tag v-if="deviceName" size="small" type="info" :bordered="false" round>{{ deviceName }}</n-tag>
          <n-tag v-if="engineLabel" size="small" :bordered="false" round class="conn-engine"
                 :title="t('common.console_engine_title')">{{ engineLabel }}</n-tag>
          <ConnElapsed :active="phase === 'connected'" />
        </span>
        <n-space :size="6" align="center">
          <n-dropdown v-if="phase === 'connected'" trigger="click" :options="sendKeysMenu"
                      size="small" @select="onSendKey">
            <n-button size="tiny">
              <template #icon><n-icon :component="KeyIcon" /></template>
              {{ t("rdp.send_keys") }}<n-icon :component="ChevronDownIcon" style="margin-left:2px" />
            </n-button>
          </n-dropdown>
          <!-- 控制端貼上文字到被控端（管理者開啟才出現）：寫入被控端剪貼簿，再於遠端 Ctrl+V -->
          <n-tooltip v-if="phase === 'connected' && clipboardPaste">
            <template #trigger>
              <n-button size="tiny" @click="pasteToRemote">
                <template #icon><n-icon :component="PasteIcon" /></template>{{ t("rdp.paste") }}
              </n-button>
            </template>
            {{ t("rdp.paste_hint") }}
          </n-tooltip>
          <!-- 重新調整大小：以目前視窗大小重連，取得原生清晰畫面（RDP 無法連線中熱改解析度） -->
          <n-button v-if="phase === 'connected'" size="tiny" @click="reconnectFit">
            <template #icon><n-icon :component="ExpandIcon" /></template>{{ t("rdp.refit") }}
          </n-button>
          <n-button v-if="phase === 'connected'" size="tiny" type="error" ghost @click="disconnect">
            <template #icon><n-icon :component="CancelIcon" /></template>{{ t("rdp.disconnect") }}
          </n-button>
          <n-button v-if="phase === 'closed' || phase === 'error'" size="tiny" @click="backToForm">
            <template #icon><n-icon :component="RefreshIcon" /></template>{{ t("rdp.reconnect") }}
          </n-button>
        </n-space>
      </div>
      <n-alert v-if="phase === 'error'" type="error" :show-icon="true" style="margin:8px 0">
        {{ errorMsg }}
      </n-alert>
      <div class="rdp-disp" :class="{ 'rdp-full': fullHeight }">
      <div ref="canvasBoxEl" class="rdp-canvas-box"
           :class="{ 'rdp-full': fullHeight, 'rdp-fit': scaleMode === 'fit', 'rdp-native': scaleMode !== 'fit', 'term-dim': phase === 'closed', 'rdp-guac-box': !!guacSession }">
        <GuacView v-if="guacSession" :key="guacSession.key" ref="guacRef" class="rdp-guac"
                  :ws-url="guacSession.url" :relay="guacSession.relay" :config="guacSession.config" protocol="rdp"
                  :scale-mode="scaleMode" :fixed-size="guacSession.fixedSize" :resize-remote="true"
                  @connected="phase = 'connected'" @closed="phase = 'closed'" @error="onGuacError"
                  @via-jump="(v: string, k: string) => { viaJump = v; viaKind = k || 'jump'; }" @notice="(m: string) => msg.warning(m)" />
        <canvas v-else ref="canvasEl" class="rdp-canvas" tabindex="0"
                @mousemove="onMouseMove" @mousedown="onMouseDown" @mouseup="onMouseUp"
                @wheel.prevent="onWheel" @contextmenu.prevent
                @keydown="onKey($event, true)" @keyup="onKey($event, false)" />
      </div>
      <ConsoleDisconnectedOverlay :show="phase === 'closed' || phase === 'error'" :error="phase === 'error'" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.rdp-wrap { width: 100%; }
.rdp-wrap.rdp-full { height: 100%; display: flex; flex-direction: column; }
.rdp-wrap.rdp-center { justify-content: center; align-items: center; }
.rdp-wrap.rdp-center .rdp-form { width: 560px; max-width: 92vw; }
.rdp-form { max-width: 560px; }
.rdp-screen-area { display: flex; flex-direction: column; }
.rdp-disp { position: relative; }
.rdp-disp.rdp-full { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.rdp-screen-area.rdp-full { flex: 1; min-height: 0; }
.rdp-toolbar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; padding: 4px 2px; gap: 8px; }
.rdp-status { font-size: 13px; display: inline-flex; align-items: center; gap: 7px;
  padding: 3px 11px; border-radius: 999px; font-weight: 500;
  background: rgba(128, 128, 128, .12); color: #888; }
/* 手機：內容放不下時整顆標籤換到下一行，不要把「連線錯誤」擠成直排、也不要超出畫面 */
.rdp-status { flex-wrap: wrap; row-gap: 4px; max-width: 100%; min-width: 0; }
.rdp-status > * { flex: none; max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@media (max-width: 640px) { .rdp-status { border-radius: 14px; } }
.rdp-dot { width: 8px; height: 8px; border-radius: 50%; background: currentColor; flex: none; }
.rdp-ip { opacity: .7; font-variant-numeric: tabular-nums; }
.rdp-status[data-state="connected"] { color: #18a058; background: rgba(24, 160, 88, .14); }
.rdp-status[data-state="connected"] .rdp-dot { animation: rdp-pulse 1.8s infinite; }
.rdp-status[data-state="connecting"] { color: #d99812; background: rgba(217, 152, 18, .14); }
.rdp-status[data-state="error"] { color: #d03050; background: rgba(208, 48, 80, .14); }
.rdp-status[data-state="closed"] { color: #888; background: rgba(128, 128, 128, .14); }
@keyframes rdp-pulse {
  0%   { box-shadow: 0 0 0 0 rgba(24, 160, 88, .5); }
  70%  { box-shadow: 0 0 0 6px rgba(24, 160, 88, 0); }
  100% { box-shadow: 0 0 0 0 rgba(24, 160, 88, 0); }
}
.rdp-canvas-box { background: #000; padding: 0; border-radius: 10px; border: 1px solid #2b2b30;
  box-shadow: 0 10px 30px rgba(0,0,0,.30), 0 3px 10px rgba(0,0,0,.20); overflow: auto; display: inline-block; max-width: 100%; }
/* 協定標籤（主機名稱右邊）：RDP / VNC / SSH */
.conn-proto { font-weight: 700; font-size: 11px; letter-spacing: .4px; line-height: 1;
  padding: 2px 7px; border-radius: 999px; }
.conn-proto--rdp { color: #2080f0; background: rgba(32,128,240,.16); }
.rdp-canvas-box.rdp-full { flex: 1; min-height: 0; display: block; }
.rdp-canvas-box.rdp-fit { overflow: hidden; display: flex; align-items: center; justify-content: center; }
.rdp-canvas-box.rdp-native { overflow: auto; }
.rdp-canvas { display: block; outline: none; background: #000; }
/* guacd：畫面大小由容器決定（GuacView 自己縮放），容器要有高度 */
.rdp-canvas-box.rdp-guac-box { display: block; width: 100%; height: 70vh; }
.rdp-canvas-box.rdp-guac-box.rdp-full { height: auto; }
.rdp-guac { width: 100%; height: 100%; }
/* 卡片標題 icon+文字垂直置中 */
:deep(.n-card > .n-card-header) { display: flex; align-items: center; padding-top: 12px; padding-bottom: 12px; }
/* 「已存帳密」列：flex 列，label 與下拉/刪除鈕保證同一行垂直置中 */
.rdp-saved-row { display: flex; align-items: center; margin-bottom: 18px; }
.rdp-saved-label { width: 92px; flex: none; box-sizing: border-box; text-align: right;
  padding-right: 12px; font-size: 14px; }
.rdp-saved-row :deep(.n-button) { margin-left: 6px; }
/* 已斷線：整個畫面反灰並停用互動，讓使用者一眼看出已中斷 */
.term-dim { filter: grayscale(1) brightness(.45); pointer-events: none; transition: filter .25s; }
</style>
