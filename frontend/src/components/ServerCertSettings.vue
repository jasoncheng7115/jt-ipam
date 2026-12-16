<script setup lang="ts">
/**
 * 本站 SSL 憑證（管理 → 系統設定；使用者 2026-12-15）。
 *
 * 只在直接模式（uvicorn 自己終結 HTTPS）提供網頁更換：上傳 → 檢查 → 套用 → 在時限內按「確認保留」。
 * 換上後重啟失敗、送出的不是新憑證、或沒在時限內確認（例如瀏覽器不信任新憑證、頁面連不上），
 * root 端的套用程式會自動換回舊憑證。nginx 模式的憑證歸 nginx 管：使用者定案走憑證派送，這裡只引導過去。
 */
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import {
  NAlert, NButton, NForm, NFormItem, NIcon, NInput, NModal, NRadioButton, NRadioGroup, NSelect, NSpace,
  NSpin, NTag, useDialog, useMessage,
} from "naive-ui";
import {
  CancelIcon, CheckIcon, FailIcon, GoToIcon, OkIcon, PendingIcon, RefreshIcon, RestoreIcon, TestIcon, UploadIcon, WarnIcon,
} from "@/icons";
import { apiErrMsg } from "@/api/client";
import {
  applyServerCert, cancelServerCert, confirmServerCert, discardServerCert, getServerCert, prepareServerCert,
  restoreServerCert, rollbackServerCert, type ApplyStatus, type CertWarning, type PreparedCert, type ServerCertOverview,
} from "@/api/serverCert";
import { listCertificates, type Certificate } from "@/api/certificates";
import { fmtDateTime } from "@/utils/datetime";

const { t, te } = useI18n();
const msg = useMessage();
const dialog = useDialog();
const router = useRouter();

const ov = ref<ServerCertOverview | null>(null);
const loadErr = ref("");
/** 套用中（後端會重啟）連續讀不到的秒數 */
const unreachableSince = ref<number | null>(null);
const nowSec = ref(Math.floor(Date.now() / 1000));
let clockOffset = 0;      // 伺服器時間 - 瀏覽器時間
let timer: number | undefined;
let ticker: number | undefined;

const ACTIVE = ["applying", "awaiting_confirm", "rolling_back"];
const st = computed<ApplyStatus>(() => ov.value?.status ?? {});
const active = computed(() => ACTIVE.includes(st.value.phase ?? "") || !!ov.value?.pending);
const remaining = computed(() => Math.max(0, (st.value.deadline ?? 0) - (nowSec.value + clockOffset)));

async function load(): Promise<void> {
  try {
    const r = await getServerCert();
    ov.value = r;
    clockOffset = r.now - Math.floor(Date.now() / 1000);
    loadErr.value = "";
    unreachableSince.value = null;
  } catch (e) {
    if (active.value) {
      // 直接模式套用時後端會重啟；也可能是瀏覽器不信任新憑證 —— 都不當錯誤彈出來
      unreachableSince.value ??= Date.now();
    } else {
      loadErr.value = apiErrMsg(e);
    }
  }
  schedule();
}

function schedule(): void {
  window.clearTimeout(timer);
  if (active.value) timer = window.setTimeout(load, 2000);
}

onMounted(() => {
  void load();
  ticker = window.setInterval(() => { nowSec.value = Math.floor(Date.now() / 1000); }, 1000);
});
onBeforeUnmount(() => { window.clearTimeout(timer); window.clearInterval(ticker); });

const unreachableSecs = computed(() => unreachableSince.value
  ? Math.floor((nowSec.value * 1000 - unreachableSince.value) / 1000) : 0);

function fp(s: string | null | undefined): string {
  return s ? (s.match(/.{2}/g) ?? []).join(":").toUpperCase() : "—";
}
function mmss(s: number): string {
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
function errText(code: string | undefined, params: Record<string, unknown> = {}): string {
  if (!code) return "";
  return te(`errors.${code}`) ? t(`errors.${code}`, params) : code;
}
function warnText(w: CertWarning): string {
  return t(`server_cert.w_${w.code}`, w.params);
}
function stepText(step: string): string {
  return te(`server_cert.step_${step}`) ? t(`server_cert.step_${step}`) : step;
}

const servedDiffers = computed(() => !!(ov.value?.served_fingerprint && ov.value.current
  && ov.value.served_fingerprint !== ov.value.current.fingerprint_sha256));

// ── 上傳 ──
const showUpload = ref(false);
const upMode = ref<"file" | "paste" | "pfx" | "cert">("file");
const upCert = ref<File | null>(null);
const upKey = ref<File | null>(null);
const upChain = ref<File | null>(null);
const upPfx = ref<File | null>(null);
const pasteCert = ref("");
const pasteKey = ref("");
const pasteChain = ref("");
const keyPassword = ref("");
const pfxPassword = ref("");
const certId = ref<string | null>(null);
const certs = ref<Certificate[]>([]);
const busy = ref(false);
const prepared = ref<PreparedCert | null>(null);
const confirmSeconds = ref(300);

const certOptions = computed(() => certs.value.filter((c) => c.version_count > 0).map((c) => ({
  label: `${c.name}${c.domains?.length ? `（${c.domains.join(", ")}）` : ""}`, value: c.id,
})));
const confirmOptions = computed(() => (ov.value?.confirm_choices ?? [120, 300, 600, 900]).map((s) => ({
  label: t("server_cert.confirm_minutes", { n: s / 60 }), value: s,
})));

function openUpload(): void {
  upMode.value = "file";
  upCert.value = upKey.value = upChain.value = upPfx.value = null;
  pasteCert.value = pasteKey.value = pasteChain.value = keyPassword.value = pfxPassword.value = "";
  certId.value = null;
  prepared.value = null;
  confirmSeconds.value = 300;
  showUpload.value = true;
  listCertificates().then((r) => { certs.value = r.items; }).catch(() => { certs.value = []; });
}
function pick(ev: Event, slot: "cert" | "key" | "chain" | "pfx"): void {
  const f = (ev.target as HTMLInputElement).files?.[0] ?? null;
  if (slot === "cert") upCert.value = f; else if (slot === "key") upKey.value = f;
  else if (slot === "pfx") upPfx.value = f; else upChain.value = f;
}
function pem(text: string, name: string): File {
  return new File([text], name, { type: "application/x-pem-file" });
}

async function doPrepare(): Promise<void> {
  let input: Parameters<typeof prepareServerCert>[0];
  if (upMode.value === "cert") {
    if (!certId.value) { msg.warning(t("server_cert.need_certificate")); return; }
    input = { certificateId: certId.value };
  } else if (upMode.value === "pfx") {
    if (!upPfx.value) { msg.warning(t("certs.need_pfx")); return; }
    input = { pfx: upPfx.value, pfxPassword: pfxPassword.value, chain: upChain.value };
  } else if (upMode.value === "paste") {
    if (!pasteCert.value.trim() || !pasteKey.value.trim()) { msg.warning(t("certs.need_cert_key")); return; }
    input = { cert: pem(pasteCert.value, "cert.pem"), key: pem(pasteKey.value, "key.pem"),
              chain: pasteChain.value.trim() ? pem(pasteChain.value, "chain.pem") : null,
              keyPassword: keyPassword.value };
  } else {
    if (!upCert.value || !upKey.value) { msg.warning(t("certs.need_cert_key")); return; }
    input = { cert: upCert.value, key: upKey.value, chain: upChain.value, keyPassword: keyPassword.value };
  }
  busy.value = true;
  try { prepared.value = await prepareServerCert(input); }
  catch (e) { msg.error(apiErrMsg(e)); }
  finally { busy.value = false; }
}

async function closeUpload(): Promise<void> {
  const p = prepared.value;
  showUpload.value = false;
  prepared.value = null;
  if (p) await discardServerCert(p.stage_id).catch(() => undefined);
}

async function doApply(): Promise<void> {
  const p = prepared.value;
  if (!p) return;
  busy.value = true;
  try {
    await applyServerCert(p.stage_id, confirmSeconds.value);
    prepared.value = null;
    showUpload.value = false;
    msg.info(t("server_cert.apply_started"));
    await load();
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { busy.value = false; }
}

function askRestore(): void {
  dialog.warning({
    title: t("server_cert.restore"),
    content: t("server_cert.restore_confirm", { n: 5 }),
    positiveText: t("server_cert.restore"),
    negativeText: t("common.cancel"),
    onPositiveClick: async () => {
      try { await restoreServerCert(300); msg.info(t("server_cert.apply_started")); await load(); }
      catch (e) { msg.error(apiErrMsg(e)); }
    },
  });
}

const answering = ref<"" | "confirm" | "rollback">("");
async function answer(kind: "confirm" | "rollback"): Promise<void> {
  const id = st.value.id;
  if (!id) return;
  answering.value = kind;
  try {
    if (kind === "confirm") await confirmServerCert(id); else await rollbackServerCert(id);
    await load();
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { answering.value = ""; }
}

async function doCancel(): Promise<void> {
  try { await cancelServerCert(); await load(); } catch (e) { msg.error(apiErrMsg(e)); }
}

const resultType = computed(() => ({
  confirmed: "success", rolled_back: "warning", rollback_failed: "error", refused: "error",
} as Record<string, "success" | "warning" | "error">)[st.value.phase ?? ""] ?? "info");
</script>

<template>
  <div data-testid="server-cert">
    <div v-if="loadErr" class="hint">{{ loadErr }}</div>
    <n-spin v-else-if="!ov" size="small" />

    <!-- nginx 模式：憑證歸 nginx，走憑證派送 -->
    <template v-else-if="ov.mode !== 'direct'">
      <n-alert type="info" :bordered="false" data-testid="server-cert-nginx">
        {{ t("server_cert.nginx_mode") }}
      </n-alert>
      <n-space style="margin-top: 10px">
        <n-button size="small" @click="router.push('/certificates')">
          <template #icon><n-icon :component="GoToIcon" /></template>{{ t("server_cert.go_cert_agents") }}
        </n-button>
      </n-space>
    </template>

    <template v-else>
      <div class="hint" style="line-height: 1.6; margin-bottom: 10px">{{ t("server_cert.intro") }}</div>
      <n-alert v-if="!ov.helper_installed" type="warning" :bordered="false" style="margin-bottom: 10px"
               data-testid="server-cert-no-helper">
        {{ t("server_cert.helper_missing") }}
      </n-alert>
      <n-alert v-else-if="ov.problem" type="warning" :bordered="false" style="margin-bottom: 10px">
        {{ errText(ov.problem) }}
      </n-alert>

      <!-- 目前的憑證 -->
      <dl v-if="ov.current" class="sc-dl" data-testid="server-cert-current">
        <dt>{{ t("server_cert.subject") }}</dt><dd>{{ ov.current.subject }}</dd>
        <dt>{{ t("server_cert.domains") }}</dt>
        <dd>
          {{ ov.current.domains.join(", ") || "—" }}
          <n-tag v-if="!ov.current.host_covered" size="small" type="warning" :bordered="false">
            {{ t("server_cert.host_not_covered", { host: ov.public_host }) }}
          </n-tag>
        </dd>
        <dt>{{ t("server_cert.issuer") }}</dt>
        <dd>
          {{ ov.current.issuer }}
          <n-tag v-if="ov.current.self_signed" size="small" :bordered="false">{{ t("server_cert.self_signed") }}</n-tag>
        </dd>
        <dt>{{ t("server_cert.valid") }}</dt>
        <dd>
          {{ fmtDateTime(ov.current.not_before) }} ～ {{ fmtDateTime(ov.current.not_after) }}
          <n-tag size="small" :bordered="false" :type="ov.current.days_remaining < 30 ? 'warning' : 'success'">
            {{ t("server_cert.days_left", { n: ov.current.days_remaining }) }}
          </n-tag>
        </dd>
        <dt>{{ t("server_cert.fingerprint") }}</dt><dd class="sc-mono">{{ fp(ov.current.fingerprint_sha256) }}</dd>
        <dt>{{ t("server_cert.files") }}</dt><dd class="sc-mono">{{ ov.cert_file }}<br>{{ ov.key_file }}</dd>
      </dl>
      <div v-else class="hint">{{ t("server_cert.cert_unreadable", { path: ov.cert_file }) }}</div>
      <n-alert v-if="servedDiffers" type="warning" :bordered="false" style="margin-top: 8px">
        {{ t("server_cert.served_differs") }}
      </n-alert>

      <!-- 進行中／上一次的結果 -->
      <div v-if="ov.pending && st.id !== ov.pending.id" class="sc-box"
           data-testid="server-cert-pending">
        <n-space align="center">
          <n-spin size="small" />
          <span>{{ t("server_cert.pending") }}</span>
        </n-space>
        <n-alert v-if="ov.helper_stalled" type="error" :bordered="false" style="margin-top: 8px">
          {{ t("server_cert.helper_stalled") }}
          <div style="margin-top: 8px">
            <n-button size="small" @click="doCancel">
              <template #icon><n-icon :component="CancelIcon" /></template>{{ t("server_cert.cancel_request") }}
            </n-button>
          </div>
        </n-alert>
      </div>

      <div v-else-if="st.phase" class="sc-box" data-testid="server-cert-status" :data-phase="st.phase">
        <div class="sc-box__title">
          {{ t(st.kind === "restore" ? "server_cert.title_restore" : "server_cert.title_apply") }}
          <span class="hint">{{ st.started_at ? fmtDateTime(new Date(st.started_at * 1000).toISOString()) : "" }}
            {{ st.requested_by ? `· ${st.requested_by}` : "" }}</span>
        </div>

        <!-- 等待確認 -->
        <template v-if="st.phase === 'awaiting_confirm'">
          <n-alert type="warning" :bordered="false" data-testid="server-cert-awaiting">
            <div>{{ t("server_cert.awaiting", { time: mmss(remaining) }) }}</div>
            <n-space style="margin-top: 10px">
              <n-button type="success" size="small" :loading="answering === 'confirm'" :disabled="!!answering"
                        data-testid="server-cert-confirm" @click="answer('confirm')">
                <template #icon><n-icon :component="CheckIcon" /></template>{{ t("server_cert.keep") }}
              </n-button>
              <n-button type="error" size="small" :loading="answering === 'rollback'" :disabled="!!answering"
                        data-testid="server-cert-rollback" @click="answer('rollback')">
                <template #icon><n-icon :component="RestoreIcon" /></template>{{ t("server_cert.rollback_now") }}
              </n-button>
            </n-space>
          </n-alert>
        </template>
        <template v-else-if="ACTIVE.includes(st.phase)">
          <n-space align="center">
            <n-spin size="small" />
            <span>{{ t(`server_cert.phase_${st.phase}`) }}</span>
          </n-space>
          <n-alert v-if="unreachableSecs > 15" type="info" :bordered="false" style="margin-top: 8px">
            {{ t("server_cert.restarting", { s: unreachableSecs }) }}
          </n-alert>
        </template>
        <n-alert v-else :type="resultType" :bordered="false" data-testid="server-cert-result">
          <div>{{ t(st.phase === "confirmed" && st.kind === "restore"
            ? "server_cert.phase_confirmed_restore" : `server_cert.phase_${st.phase}`) }}</div>
          <div v-if="st.reason" style="margin-top: 4px">{{ errText(st.reason) }}</div>
          <div v-if="st.detail" class="sc-mono sc-detail">{{ st.detail }}</div>
        </n-alert>
        <n-alert v-if="st.phase === 'awaiting_confirm' && unreachableSecs > 15" type="info" :bordered="false"
                 style="margin-top: 8px">
          {{ t("server_cert.unreachable_hint", { time: mmss(remaining) }) }}
        </n-alert>

        <ol class="sc-steps">
          <li v-for="(s, i) in st.steps ?? []" :key="i">
            <n-icon :component="s.ok ? OkIcon : FailIcon" :class="s.ok ? 'ok' : 'bad'" />
            <span>{{ stepText(s.step) }}</span>
            <span v-if="s.detail" class="hint sc-mono">{{ s.detail }}</span>
          </li>
        </ol>
      </div>

      <n-space style="margin-top: 12px">
        <n-button type="primary" size="small" :disabled="active || !ov.supported || !ov.helper_installed"
                  data-testid="server-cert-upload" @click="openUpload">
          <template #icon><n-icon :component="UploadIcon" /></template>{{ t("server_cert.replace") }}
        </n-button>
        <n-button v-if="ov.restorable" size="small" :disabled="active || !ov.supported || !ov.helper_installed"
                  data-testid="server-cert-restore" @click="askRestore">
          <template #icon><n-icon :component="RestoreIcon" /></template>{{ t("server_cert.restore") }}
        </n-button>
        <n-button size="small" quaternary @click="load">
          <template #icon><n-icon :component="RefreshIcon" /></template>{{ t("common.refresh") }}
        </n-button>
      </n-space>
    </template>

    <!-- 上傳／檢查／套用 -->
    <n-modal :show="showUpload" preset="card" :title="t('server_cert.replace')" style="max-width: 560px"
             :mask-closable="false" @update:show="(v: boolean) => { if (!v) void closeUpload(); }">
      <template v-if="!prepared">
        <n-radio-group v-model:value="upMode" size="small" style="margin-bottom: 12px">
          <n-radio-button value="file">{{ t("certs.mode_file") }}</n-radio-button>
          <n-radio-button value="paste">{{ t("certs.mode_paste") }}</n-radio-button>
          <n-radio-button value="pfx">{{ t("certs.mode_pfx") }}</n-radio-button>
          <n-radio-button value="cert" data-testid="server-cert-mode-cert">{{ t("server_cert.mode_cert") }}</n-radio-button>
        </n-radio-group>
        <n-form v-if="upMode === 'cert'">
          <n-form-item :label="t('server_cert.pick_certificate')">
            <n-select v-model:value="certId" :options="certOptions" filterable
                      :placeholder="t('server_cert.pick_certificate_ph')" data-testid="server-cert-pick" />
          </n-form-item>
        </n-form>
        <n-form v-else-if="upMode === 'pfx'">
          <n-form-item :label="t('certs.pfx_file')">
            <input type="file" accept=".pfx,.p12" data-testid="server-cert-pfx" @change="(e) => pick(e, 'pfx')" />
          </n-form-item>
          <n-form-item :label="t('certs.pfx_password')">
            <n-input v-model:value="pfxPassword" type="password" show-password-on="click"
                     :input-props="{ autocomplete: 'off' }" />
          </n-form-item>
        </n-form>
        <n-form v-else-if="upMode === 'file'">
          <n-form-item :label="t('certs.crt_file')">
            <input type="file" accept=".crt,.pem,.cer" data-testid="server-cert-crt" @change="(e) => pick(e, 'cert')" />
          </n-form-item>
          <n-form-item :label="t('certs.key_file')">
            <input type="file" accept=".key,.pem" data-testid="server-cert-key" @change="(e) => pick(e, 'key')" />
          </n-form-item>
          <n-form-item :label="t('certs.chain_file')">
            <input type="file" accept=".crt,.pem,.cer" data-testid="server-cert-chain" @change="(e) => pick(e, 'chain')" />
          </n-form-item>
        </n-form>
        <n-form v-else>
          <n-form-item :label="t('certs.crt_file')">
            <n-input v-model:value="pasteCert" type="textarea" :rows="4" placeholder="-----BEGIN CERTIFICATE-----" />
          </n-form-item>
          <n-form-item :label="t('certs.key_file')">
            <n-input v-model:value="pasteKey" type="textarea" :rows="4" placeholder="-----BEGIN PRIVATE KEY-----" />
          </n-form-item>
          <n-form-item :label="t('certs.chain_file')">
            <n-input v-model:value="pasteChain" type="textarea" :rows="3" :placeholder="t('certs.chain_ph')" />
          </n-form-item>
        </n-form>
        <n-form v-if="upMode === 'file' || upMode === 'paste'">
          <n-form-item :label="t('server_cert.key_password')">
            <n-input v-model:value="keyPassword" type="password" show-password-on="click"
                     :placeholder="t('server_cert.key_password_ph')" :input-props="{ autocomplete: 'off' }" />
          </n-form-item>
        </n-form>
        <div class="hint">{{ t("server_cert.upload_hint") }}</div>
      </template>

      <!-- 檢查結果 -->
      <template v-else>
        <dl class="sc-dl" data-testid="server-cert-prepared">
          <dt>{{ t("server_cert.subject") }}</dt><dd>{{ prepared.subject }}</dd>
          <dt>{{ t("server_cert.domains") }}</dt><dd>{{ prepared.domains.join(", ") || "—" }}</dd>
          <dt>{{ t("server_cert.issuer") }}</dt><dd>{{ prepared.issuer }}</dd>
          <dt>{{ t("server_cert.valid") }}</dt>
          <dd>{{ fmtDateTime(prepared.not_before) }} ～ {{ fmtDateTime(prepared.not_after) }}
            （{{ t("server_cert.days_left", { n: prepared.days_remaining }) }}）</dd>
          <dt>{{ t("server_cert.key_type") }}</dt><dd>{{ prepared.key_type }}</dd>
          <dt>{{ t("server_cert.chain") }}</dt>
          <dd>{{ t("server_cert.chain_n", { n: prepared.chain_len }) }}
            <span v-if="prepared.chain_completed" class="hint">{{ t("server_cert.chain_completed") }}</span></dd>
          <dt>{{ t("server_cert.fingerprint") }}</dt><dd class="sc-mono">{{ fp(prepared.fingerprint_sha256) }}</dd>
        </dl>
        <n-alert v-if="!prepared.warnings.length" type="success" :bordered="false" style="margin: 10px 0">
          {{ t("server_cert.checks_ok") }}
        </n-alert>
        <n-alert v-for="w in prepared.warnings" :key="w.code" type="warning" :bordered="false" style="margin: 10px 0"
                 data-testid="server-cert-warning">
          <template #icon><n-icon :component="WarnIcon" /></template>{{ warnText(w) }}
        </n-alert>
        <n-form>
          <n-form-item :label="t('server_cert.confirm_window')">
            <n-select v-model:value="confirmSeconds" :options="confirmOptions" style="max-width: 220px" />
          </n-form-item>
        </n-form>
        <n-alert type="info" :bordered="false">
          <template #icon><n-icon :component="PendingIcon" /></template>
          {{ t("server_cert.apply_explain", { port: ov?.port ?? 0, n: confirmSeconds / 60 }) }}
        </n-alert>
      </template>

      <template #footer>
        <n-space justify="end">
          <n-button @click="closeUpload">
            <template #icon><n-icon :component="CancelIcon" /></template>{{ t("common.cancel") }}
          </n-button>
          <n-button v-if="!prepared" type="primary" :loading="busy" :disabled="busy" data-testid="server-cert-check"
                    @click="doPrepare">
            <template #icon><n-icon :component="TestIcon" /></template>{{ t("server_cert.check") }}
          </n-button>
          <n-button v-else type="primary" :loading="busy" :disabled="busy" data-testid="server-cert-apply"
                    @click="doApply">
            <template #icon><n-icon :component="UploadIcon" /></template>{{ t("server_cert.apply") }}
          </n-button>
        </n-space>
      </template>
    </n-modal>
  </div>
</template>

<style scoped>
.sc-dl { display: grid; grid-template-columns: max-content 1fr; gap: 4px 14px; margin: 0; font-size: 13px; }
.sc-dl dt { opacity: .7; }
.sc-dl dd { margin: 0; word-break: break-all; }
.sc-mono { font-family: var(--jt-mono, ui-monospace, monospace); font-size: 12px; }
.sc-box { margin-top: 12px; padding: 10px 12px; border-radius: 6px; background: var(--n-color-embedded, rgba(128, 128, 128, .08)); }
.sc-box__title { font-weight: 600; margin-bottom: 8px; display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; }
.sc-steps { margin: 10px 0 0; padding-left: 0; list-style: none; font-size: 12px; }
.sc-steps li { display: flex; gap: 6px; align-items: baseline; flex-wrap: wrap; padding: 2px 0; }
.sc-steps .ok { color: var(--jt-ok, #18a058); }
.sc-steps .bad { color: var(--jt-bad, #d03050); }
.sc-detail { margin-top: 6px; white-space: pre-wrap; max-height: 160px; overflow: auto; }
.hint { font-size: 11px; opacity: .65; }
@media (max-width: 640px) {
  .sc-dl { grid-template-columns: 1fr; }
  .sc-dl dt { margin-top: 6px; }
}
</style>
