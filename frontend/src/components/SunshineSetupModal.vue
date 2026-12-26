<script setup lang="ts">
/**
 * 一個 IP 的 Sunshine 設定：配對、可以開的項目、畫質上限、可以連的人。
 *
 * 配對與檢查會改到伺服器上的版次，但不會動到還沒存的欄位；如果同時被別人改了內容，就擋住儲存、請人重新載入。
 */
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import {
  NAlert, NButton, NDivider, NForm, NFormItem, NIcon, NInput, NInputNumber, NModal, NPopconfirm, NSelect, NSpin,
  NTag, useMessage, type SelectOption,
} from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { Sunshine, type SunshineHost, type SunshineHostWrite, type SunshinePairingStarted } from "@/api/sunshineAdmin";
import AgentTrustPicker from "@/components/AgentTrustPicker.vue";
import CopyButton from "@/components/CopyButton.vue";
import { useAgentTrust } from "@/composables/useAgentTrust";
import { CancelIcon, DeleteIcon, LinkIcon, RefreshIcon, SaveIcon, TerminalIcon, TestIcon, DisconnectedIcon } from "@/icons";
import { fmtDateTime } from "@/utils/datetime";
import { sameSunshineForm, sunshineForm } from "@/utils/sunshine";

const props = defineProps<{ show: boolean; addressId: string; ip: string }>();
const emit = defineEmits<{ (e: "update:show", v: boolean): void; (e: "changed", h: SunshineHost): void }>();
const { t } = useI18n();
const msg = useMessage();

const host = ref<SunshineHost | null>(null);
const form = ref<SunshineHostWrite>(sunshineForm(null));
let baseline = sunshineForm(null);
const conflict = ref(false);
const loading = ref(false);
const busy = ref<"" | "save" | "check" | "pair" | "unpair">("");
const config = computed(() => host.value?.config ?? null);
const check = computed(() => config.value?.last_check ?? null);
const adminPage = computed(() => `https://localhost:${form.value.base_port + 1}`);

function accept(h: SunshineHost, reset = false) {
  host.value = h;
  const fresh = sunshineForm(h.config);
  if (reset || sameSunshineForm(form.value, baseline)) {
    form.value = fresh;
    baseline = sunshineForm(h.config);
    conflict.value = false;
  } else if (sameSunshineForm(fresh, baseline)) {
    form.value.revision = fresh.revision;
  } else {
    conflict.value = true;
  }
  seedPeople(h);
}
async function load() {
  loading.value = true;
  try { accept(await Sunshine.host(props.addressId), true); }
  catch (e) { msg.error(apiErrMsg(e)); emit("update:show", false); }
  finally { loading.value = false; }
}
async function run(what: "save" | "check" | "unpair", call: () => Promise<SunshineHost>, reset = false): Promise<boolean> {
  busy.value = what;
  try {
    const h = await call();
    accept(h, reset);
    emit("changed", h);
    return true;
  } catch (e) { msg.error(apiErrMsg(e)); return false; } finally { busy.value = ""; }
}
const persist = () => run("save", () => Sunshine.saveHost(props.addressId, form.value), true);
async function save() {
  if (await persist()) { msg.success(t("common.saved")); emit("update:show", false); }
}

// ── 配對 ──
const pairing = ref<SunshinePairingStarted | null>(null);
const secondsLeft = ref(0);
let timer: ReturnType<typeof setInterval> | undefined;

function stopWaiting() { clearInterval(timer); timer = undefined; pairing.value = null; }
async function pair() {
  if (!config.value || !sameSunshineForm(form.value, baseline)) {   // 配對用的是已經存下來的埠
    if (!await persist()) return;
  }
  busy.value = "pair";
  try {
    const p = await Sunshine.startPairing(props.addressId);
    pairing.value = p;
    let ticks = 0;
    const tick = () => { secondsLeft.value = Math.max(0, Math.round((Date.parse(p.expires_at) - Date.now()) / 1000)); };
    tick();
    timer = setInterval(() => { tick(); if (++ticks % 2 === 0) void poll(p.pairing_id); }, 1000);
  } catch (e: any) {
    msg.error(apiErrMsg(e), { duration: 10_000 });
    if (e?.response?.data?.detail_code === "sun_not_running") openLinux(true);
  } finally { busy.value = ""; }
}
async function poll(id: string) {
  let state;
  try { state = await Sunshine.pairing(id); }
  catch { return; }                                 // 一次讀不到不算失敗，下一輪再問
  if (pairing.value?.pairing_id !== id || state.state === "waiting") return;
  stopWaiting();
  if (state.state === "paired") {
    msg.success(t("sunshine.pair_done", { name: state.host_name }));
    await run("check", () => Sunshine.check(props.addressId));       // 順便取回這台 PC 的應用程式清單
  } else if (state.state === "failed") {
    msg.error(t(`errors.${state.error ?? "sun_pair_failed"}`) + (state.detail ? ` (${state.detail})` : ""),
              { duration: 10_000 });
  }
}
async function cancelPairing() {
  const id = pairing.value?.pairing_id;
  stopWaiting();
  if (id) await Sunshine.cancelPairing(id).catch(() => undefined);
}

// ── PC 是 Linux：在 PC 上執行一次的設定指令 ──
const trust = useAgentTrust();
const linuxShow = ref(false);
const linuxCmd = computed(() => `curl ${trust.linux.value[0]} ${window.location.origin}/api/v1/sunshine/pc-setup.sh | bash`);
const undoCmd = computed(() => `${linuxCmd.value} -s -- --undo`);
function openLinux(v: boolean) {
  linuxShow.value = v;
  if (v && !trust.serverId.value) void trust.load();
}
// 檢查發現 Sunshine 沒在執行：多半是 Linux 桌面在等人按允許，直接把指令打開
watch(() => check.value?.error, (e) => { if (e === "sun_not_running") openLinux(true); });

// ── 可以開的項目 ──
const addable = computed<SelectOption[]>(() => (check.value?.apps ?? [])
  .filter((a) => !form.value.apps.some((x) => x.app_id === a.app_id)).map((a) => ({ label: a.name, value: a.app_id })));
const gone = (appId: number) => !!check.value && !check.value.error && !check.value.apps.some((a) => a.app_id === appId);
function addApp(appId: number) {
  const a = check.value?.apps.find((x) => x.app_id === appId);
  if (a) form.value.apps.push({ ...a, note: "", end_mode: "keep", keep_seconds: 1800 });
}
const endModes = computed(() => (["keep", "quit"] as const).map((v) => ({ label: t(`sunshine.end_mode_${v}`), value: v })));
function setMode(i: number, mode: "keep" | "quit") {
  form.value.apps[i].end_mode = mode;
  form.value.apps[i].keep_seconds = mode === "keep" ? 1800 : 30;
}

// ── 畫質上限 ──
const sizes = computed(() => {
  const known = ["1280x720", "1920x1080", "2560x1440", "3440x1440", "3840x2160"];
  const now = `${form.value.max_width}x${form.value.max_height}`;
  return [...(known.includes(now) ? [] : [now]), ...known].map((v) => ({ label: v.replace("x", "×"), value: v }));
});
const size = computed({
  get: () => `${form.value.max_width}x${form.value.max_height}`,
  set: (v: string) => { [form.value.max_width, form.value.max_height] = v.split("x").map(Number); },
});
/** 全站上限比這台設的低：存得進去，但實際照全站的，要講出來 */
const fpsCapped = computed(() => (host.value && form.value.max_fps > host.value.site_max_fps
  ? t("sunshine.fps_capped", { n: host.value.site_max_fps }) : undefined));
const rates = computed(() => [...new Set([30, 60, 90, 120, 144, 240, form.value.max_fps])].sort((a, b) => a - b)
  .map((v) => ({ label: `${v} fps`, value: v })));

// ── 可以連的人 ──
const people = ref<SelectOption[]>([]);
const searching = ref(false);
const userOption = (u: { id: string; name: string; display_name?: string | null }) =>
  ({ label: u.display_name ? `${u.name} (${u.display_name})` : u.name, value: `u:${u.id}` });
const groupOption = (g: { id: string; name: string }) => ({ label: t("sunshine.group_item", { name: g.name }), value: `g:${g.id}` });
const known = new Map<string, SelectOption>();          // 選過的都記得，搜尋別人時已選的才不會變成一串代號
function remember(list: SelectOption[]) { list.forEach((o) => known.set(String(o.value), o)); return list; }
const picked = computed({
  get: () => [...form.value.user_ids.map((i) => `u:${i}`), ...form.value.group_ids.map((i) => `g:${i}`)],
  set: (v: string[]) => {
    form.value.user_ids = v.filter((x) => x.startsWith("u:")).map((x) => x.slice(2));
    form.value.group_ids = v.filter((x) => x.startsWith("g:")).map((x) => x.slice(2));
  },
});
function listPeople(list: SelectOption[]) {
  const ids = new Set(list.map((o) => o.value));
  people.value = [...list, ...picked.value.filter((v) => !ids.has(v)).map((v) => known.get(v)!).filter(Boolean)];
}
function seedPeople(h: SunshineHost) {
  remember([...(h.config?.users ?? []).map(userOption), ...(h.config?.groups ?? []).map(groupOption)]);
  listPeople([]);
}
let asked = 0;
async function search(q: string) {
  const mine = ++asked;
  if (!q.trim()) { listPeople([]); return; }
  searching.value = true;
  try {
    const r = await Sunshine.principals(props.addressId, q.trim());
    if (mine === asked) listPeople(remember([...r.groups.map(groupOption), ...r.users.map(userOption)]));
  } catch (e) { msg.error(apiErrMsg(e)); } finally { if (mine === asked) searching.value = false; }
}

watch(() => props.show, (v) => { if (v) void load(); else void cancelPairing(); }, { immediate: true });
onBeforeUnmount(() => { void cancelPairing(); });
const pairTag = computed(() => ({ paired: "success", frozen: "error", unpaired: "default" } as const)[config.value?.pair_state ?? "unpaired"]);
const stages = computed(() => {
  const c = check.value;
  if (!c) return [];
  return [
    { key: "gateway", ok: c.gateway },
    ...(c.gateway ? [{ key: "reachable", ok: c.reachable }] : []),
    ...(c.reachable ? [{ key: "paired", ok: c.paired }] : []),
    ...(c.paired ? [{ key: "identity", ok: c.identity === true }] : []),
  ];
});
</script>

<template>
  <n-modal :show="show" preset="card" :title="t('sunshine.setup_title', { ip })" :mask-closable="false"
           style="width: min(780px, 96vw)" @update:show="(v: boolean) => emit('update:show', v)">
    <n-spin :show="loading">
      <div class="sun-setup" data-testid="sunshine-setup">
        <n-alert v-if="host && !host.site_enabled" type="warning" :bordered="false">{{ t("sunshine.site_off") }}</n-alert>
        <n-alert v-if="conflict" type="error" :bordered="false" data-testid="sunshine-conflict">
          {{ t("errors.sun_conflict") }}
          <n-button size="tiny" style="margin-left: 8px" @click="load">
            <template #icon><n-icon><RefreshIcon /></n-icon></template>{{ t("sunshine.reload") }}
          </n-button>
        </n-alert>

        <!-- 配對與檢查 -->
        <section>
          <h4>{{ t("sunshine.sec_pair") }}</h4>
          <div class="line">
            <n-tag size="small" :bordered="false" :type="pairTag" data-testid="sunshine-pair-state">
              {{ t(`sunshine.pair_${config?.pair_state ?? "unpaired"}`) }}
            </n-tag>
            <span v-if="config?.host_name">{{ config.host_name }}</span>
            <span v-if="config?.paired_at" class="hint">{{ t("sunshine.paired_at", { at: fmtDateTime(config.paired_at) }) }}</span>
          </div>
          <n-alert v-if="config?.pair_state === 'frozen'" type="error" :bordered="false" data-testid="sunshine-frozen">
            {{ t(`sunshine.frozen_${config.frozen_reason}`, { ip: config.paired_address ?? "" }) }}
          </n-alert>

          <div v-if="pairing" class="pin-box" data-testid="sunshine-pin">
            <div class="pin">{{ pairing.pin }} <CopyButton :text="pairing.pin" /></div>
            <ol>
              <li>{{ t("sunshine.pin_step1", { url: adminPage }) }}</li>
              <li>{{ t("sunshine.pin_step2") }}</li>
              <li>{{ t("sunshine.pin_step3") }}</li>
            </ol>
            <div class="line">
              <span class="hint">{{ t("sunshine.pin_left", { n: secondsLeft }) }}</span>
              <n-button size="small" @click="cancelPairing">
                <template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("sunshine.pair_cancel") }}
              </n-button>
            </div>
          </div>
          <div v-else class="line">
            <n-button size="small" :type="config?.pair_state === 'paired' ? 'default' : 'primary'" :loading="busy === 'pair'" :disabled="!!busy || conflict"
                      data-testid="sunshine-pair" @click="pair">
              <template #icon><n-icon><LinkIcon /></n-icon></template>
              {{ t(config && config.pair_state !== "unpaired" ? "sunshine.pair_again" : "sunshine.pair") }}
            </n-button>
            <n-button v-if="config" size="small" :loading="busy === 'check'" :disabled="!!busy"
                      data-testid="sunshine-check" @click="run('check', () => Sunshine.check(addressId))">
              <template #icon><n-icon><TestIcon /></n-icon></template>{{ t("sunshine.check") }}
            </n-button>
            <n-popconfirm v-if="config && config.pair_state !== 'unpaired'"
                          @positive-click="run('unpair', () => Sunshine.unpair(addressId))">
              <template #trigger>
                <n-button size="small" type="error" ghost :loading="busy === 'unpair'" :disabled="!!busy">
                  <template #icon><n-icon><DisconnectedIcon /></n-icon></template>{{ t("sunshine.unpair") }}
                </n-button>
              </template>
              <div style="max-width: 320px">{{ t("sunshine.unpair_confirm") }}</div>
            </n-popconfirm>
          </div>
          <div class="hint">{{ t("sunshine.pair_hint") }}</div>

          <div v-if="check" class="checks" data-testid="sunshine-check-result">
            <n-tag v-for="s in stages" :key="s.key" size="small" :bordered="false" :type="s.ok ? 'success' : 'error'">
              {{ t(`sunshine.stage_${s.key}_${s.ok ? "ok" : "bad"}`) }}
            </n-tag>
            <span v-if="check.version" class="hint">{{ t("sunshine.version", { v: check.version }) }}</span>
            <span class="hint">{{ fmtDateTime(config?.last_check_at ?? "") }}</span>
          </div>
          <div v-if="check?.error" class="bad">
            {{ t(`errors.${check.error}`) }}<span v-if="check.detail" class="hint"> ({{ check.detail }})</span>
          </div>

          <div>
            <n-button size="small" quaternary data-testid="sunshine-linux" @click="openLinux(!linuxShow)">
              <template #icon><n-icon><TerminalIcon /></n-icon></template>{{ t("sunshine.linux_title") }}
            </n-button>
          </div>
          <div v-if="linuxShow" class="linux" data-testid="sunshine-linux-box">
            <div class="hint">{{ t("sunshine.linux_intro") }}</div>
            <ul>
              <li>{{ t("sunshine.linux_does_ask") }}</li>
              <li>{{ t("sunshine.linux_does_hang") }}</li>
              <li>{{ t("sunshine.linux_does_start") }}</li>
            </ul>
            <AgentTrustPicker :trust="trust" testid="sunshine-trust" :title="t('sunshine.linux_trust')" />
            <div class="cmd"><code data-testid="sunshine-linux-cmd">{{ linuxCmd }}</code><CopyButton :text="linuxCmd" /></div>
            <div class="hint">{{ t("sunshine.linux_consent") }}</div>
            <div class="hint">{{ t("sunshine.linux_login") }}</div>
            <div class="cmd small"><span class="hint">{{ t("sunshine.linux_undo") }}</span><code>{{ undoCmd }}</code><CopyButton :text="undoCmd" /></div>
          </div>
        </section>
        <n-divider />

        <n-form label-placement="top" size="small" :show-feedback="false">
          <!-- 可以開的項目 -->
          <section>
            <h4>{{ t("sunshine.sec_apps") }}</h4>
            <div class="hint">{{ t("sunshine.apps_hint") }}</div>
            <div v-for="(a, i) in form.apps" :key="a.app_id" class="app" data-testid="sunshine-approved">
              <div class="app-head">
                <b>{{ a.name }}</b>
                <n-tag v-if="gone(a.app_id)" size="tiny" type="error" :bordered="false">{{ t("sunshine.app_gone") }}</n-tag>
                <span style="flex: 1" />
                <n-button size="tiny" type="error" ghost :title="t('common.delete')" @click="form.apps.splice(i, 1)">
                  <template #icon><n-icon><DeleteIcon /></n-icon></template>
                </n-button>
              </div>
              <div class="grid">
                <n-form-item :label="t('sunshine.end_mode')">
                  <n-select :value="a.end_mode" :options="endModes" @update:value="(v: 'keep' | 'quit') => setMode(i, v)" />
                </n-form-item>
                <n-form-item :label="t('sunshine.keep_for')">
                  <n-input-number v-if="a.end_mode === 'keep'" :value="Math.round(a.keep_seconds / 60)" :min="1" :max="1440"
                                  style="width: 100%" @update:value="(v: number | null) => v && (a.keep_seconds = v * 60)">
                    <template #suffix>{{ t("sunshine.minutes") }}</template>
                  </n-input-number>
                  <n-input-number v-else v-model:value="a.keep_seconds" :min="10" :max="86400" style="width: 100%">
                    <template #suffix>{{ t("sunshine.seconds") }}</template>
                  </n-input-number>
                </n-form-item>
                <n-form-item :label="t('sunshine.app_note')">
                  <n-input v-model:value="a.note" :maxlength="500" :placeholder="t('sunshine.app_note_ph')" />
                </n-form-item>
              </div>
            </div>
            <n-select v-if="addable.length && form.apps.length < 32" :value="null" :options="addable" filterable
                      :placeholder="t('sunshine.add_app')" style="margin-top: 10px" data-testid="sunshine-add-app"
                      @update:value="addApp" />
            <div v-else-if="!check?.apps.length" class="hint" style="margin-top: 8px">{{ t("sunshine.apps_after_check") }}</div>
          </section>
          <n-divider />

          <!-- 可以連的人 -->
          <section>
            <h4>{{ t("sunshine.sec_people") }}</h4>
            <n-select v-model:value="picked" multiple filterable remote clearable :options="people" :loading="searching"
                      :placeholder="t('sunshine.people_ph')" data-testid="sunshine-people" @search="search" />
            <div class="hint">{{ t("sunshine.people_hint") }}</div>
          </section>
          <n-divider />

          <!-- 上限與其他 -->
          <section>
            <h4>{{ t("sunshine.sec_limits") }}</h4>
            <div class="grid">
              <n-form-item :label="t('sunshine.max_size')"><n-select v-model:value="size" :options="sizes" /></n-form-item>
              <n-form-item :label="t('sunshine.max_fps')" :validation-status="fpsCapped ? 'warning' : undefined">
                <n-select v-model:value="form.max_fps" :options="rates" />
              </n-form-item>
              <n-form-item :label="t('sunshine.max_bitrate')">
                <n-input-number :value="form.max_bitrate_kbps / 1000" :min="1" :max="150" style="width: 100%"
                                @update:value="(v: number | null) => v && (form.max_bitrate_kbps = Math.round(v * 1000))">
                  <template #suffix>Mbit/s</template>
                </n-input-number>
              </n-form-item>
              <n-form-item :label="t('sunshine.base_port')">
                <n-input-number v-model:value="form.base_port" :min="1024" :max="65514" :show-button="false" style="width: 100%" />
              </n-form-item>
            </div>
            <n-alert v-if="fpsCapped" type="warning" :bordered="false" style="margin: 8px 0" data-testid="sunshine-fps-capped">{{ fpsCapped }}</n-alert>
            <div class="hint">{{ t("sunshine.limits_hint") }}</div>
          </section>
        </n-form>
      </div>
    </n-spin>
    <template #footer>
      <div class="foot">
        <n-button @click="emit('update:show', false)">
          <template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}
        </n-button>
        <n-button type="success" :loading="busy === 'save'" :disabled="!!busy || conflict || !host"
                  data-testid="sunshine-save" @click="save">
          <template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}
        </n-button>
      </div>
    </template>
  </n-modal>
</template>

<style scoped>
.sun-setup { display: flex; flex-direction: column; gap: 12px; }
section { display: flex; flex-direction: column; gap: 8px; }
h4 { margin: 0; font-size: 14px; }
.line, .checks { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.hint { font-size: 12px; opacity: .7; line-height: 1.6; }
.bad { font-size: 13px; color: #d03050; }
.pin-box { padding: 14px 16px; border-radius: 6px; background: rgba(128, 128, 128, .1); }
.pin { font: 700 34px / 1.2 ui-monospace, Menlo, monospace; letter-spacing: 8px; display: flex; align-items: center; }
.pin-box ol { margin: 10px 0; padding-left: 20px; line-height: 1.8; font-size: 13px; }
.linux { padding: 10px 12px; border: 1px solid rgba(128, 128, 128, .2); border-radius: 6px; display: flex; flex-direction: column; gap: 6px; }
.linux ul { margin: 0; padding-left: 20px; font-size: 13px; line-height: 1.7; }
.cmd { display: flex; align-items: center; gap: 6px; min-width: 0; }
.cmd code { flex: 1; min-width: 0; padding: 8px 10px; border-radius: 4px; background: rgba(128, 128, 128, .12); font-size: 12px; overflow-wrap: anywhere; }
.cmd.small { flex-wrap: wrap; }
.cmd.small code { flex: 1 1 260px; }
.app { padding: 10px 12px; border: 1px solid rgba(128, 128, 128, .2); border-radius: 6px; }
.app-head { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px 14px; }
.foot { display: flex; justify-content: flex-end; gap: 8px; }
.n-divider { margin: 6px 0; }
form .n-divider { margin: 18px 0 14px; }
</style>
