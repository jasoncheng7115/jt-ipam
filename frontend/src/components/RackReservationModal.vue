<script setup lang="ts">
/** 預留 U 位：新增、修改、延長、取消，或把裝置放進預留的位置。 */
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NAlert, NButton, NForm, NFormItem, NIcon, NInput, NInputNumber, NModal, NPopconfirm, NSelect, NSpace, useMessage } from "naive-ui";
import { createReservation, deleteReservation, placeFromReservation, updateReservation, type Face, type Reservation } from "@/api/rackSpace";
import { listDevices } from "@/api/basic";
import { apiErrMsg } from "@/api/client";
import DeviceModelPicker, { type PickedModel } from "@/components/DeviceModelPicker.vue";
import JtDatePicker from "@/components/JtDatePicker.vue";
import { useLibraryModel } from "@/api/deviceModels";
import { useCustomers } from "@/composables/useCustomers";
import { CancelIcon, CheckIcon, DeleteIcon, ReservedIcon, SaveIcon } from "@/icons";

export interface ReservationDraft {
  rack_id: string; rack_name: string; u_position: number; u_size: number; rack_face: Face | null;
  planning_w?: number | null; model?: PickedModel | null;
}
const props = defineProps<{ show: boolean; reservation: Reservation | null; draft: ReservationDraft | null }>();
const emit = defineEmits<{ (e: "update:show", v: boolean): void; (e: "changed", rackId: string): void }>();
const { t } = useI18n();
const msg = useMessage();
const { options: customerOptions, ensureLoaded } = useCustomers();
const DAY = 86_400_000;

const form = ref({ name: "", u_position: 1 as number | null, u_size: 1 as number | null, face: "both", customer_id: null as string | null,
  planning_w: null as number | null, expires: null as number | null, description: "" });
const model = ref<PickedModel | null>(null);
const modelId = ref<string | null>(null);
const busy = ref<"" | "save" | "delete" | "place">("");
const faceOpts = computed(() => [
  { label: t("rack_space.face_both"), value: "both" }, { label: t("rack_space.face_front"), value: "front" }, { label: t("rack_space.face_rear"), value: "rear" }]);
const rackName = computed(() => props.reservation?.rack_name ?? props.draft?.rack_name ?? "");

watch(() => props.show, (v) => {
  if (!v) return;
  void ensureLoaded();
  deviceId.value = null;
  const r = props.reservation, d = props.draft;
  model.value = d?.model ?? null;
  modelId.value = r?.device_model_id ?? d?.model?.id ?? null;
  form.value = r ? {
    name: r.name, u_position: r.u_position, u_size: r.u_size, face: r.rack_face ?? "both", customer_id: r.customer_id,
    planning_w: r.planning_w, expires: r.expires_at ? Date.parse(r.expires_at) : null, description: r.description ?? "",
  } : {
    name: "", u_position: d?.u_position ?? 1, u_size: d?.u_size ?? 1, face: d?.rack_face ?? "both", customer_id: null,
    planning_w: d?.planning_w ?? null, expires: endOfDay(Date.now() + 30 * DAY), description: "",
  };
  if (r) void loadDevices("");
});
/** 選的是「哪一天到期」：那一天整天都還算預留 */
function endOfDay(ts: number): number { const d = new Date(ts); d.setHours(23, 59, 59, 0); return d.getTime(); }
function onPick(m: PickedModel | null) {
  model.value = m;
  modelId.value = m?.id ?? null;
  if (!m) return;
  if (m.u_height) form.value.u_size = Math.max(1, Math.ceil(m.u_height));
  if (m.planning_w) form.value.planning_w = m.planning_w;
}
async function run(what: "save" | "delete" | "place", fn: () => Promise<void>, rackId: string) {
  busy.value = what;
  try { await fn(); emit("changed", rackId); emit("update:show", false); }
  catch (e) { msg.error(apiErrMsg(e), { duration: 10000, closable: true }); }
  finally { busy.value = ""; }
}
function save() {
  const f = form.value;
  const rackId = props.reservation?.rack_id ?? props.draft?.rack_id;
  if (!rackId) return;
  if (!f.name.trim()) { msg.error(t("rack_space.need_name")); return; }
  void run("save", async () => {
    let mid = modelId.value;
    if (!mid && model.value?.slug) mid = (await useLibraryModel(model.value.slug)).id;
    const body = { name: f.name.trim(), u_position: f.u_position ?? 1, u_size: f.u_size ?? 1, rack_face: f.face === "both" ? null : f.face,
      customer_id: f.customer_id, planning_w: f.planning_w, expires_at: f.expires ? new Date(endOfDay(f.expires)).toISOString() : null,
      description: f.description.trim() || null, device_model_id: mid };
    if (props.reservation) await updateReservation(props.reservation.id, body);
    else await createReservation({ rack_id: rackId, ...body });
    msg.success(t("rack_space.saved"));
  }, rackId);
}
function remove() {
  const r = props.reservation;
  if (r) void run("delete", () => deleteReservation(r.id), r.rack_id);
}

// ── 把裝置放進來 ──
const deviceId = ref<string | null>(null);
const deviceOpts = ref<{ label: string; value: string }[]>([]);
const devLoading = ref(false);
let seq = 0;
let timer: ReturnType<typeof setTimeout> | null = null;
async function loadDevices(q: string) {
  const mine = ++seq;
  devLoading.value = true;
  try {
    const r = await listDevices({ pageSize: 100, q: q || undefined });
    if (mine === seq) {
      deviceOpts.value = [...r.items].sort((a, b) => Number(!!a.rack_id) - Number(!!b.rack_id))
        .map((d) => ({ label: d.ip ? `${d.name} (${d.ip})` : d.name, value: d.id }));
    }
  } catch { /* 選單空著就好，按下去時後端會講原因 */ }
  finally { if (mine === seq) devLoading.value = false; }
}
function onDevSearch(q: string) { if (timer) clearTimeout(timer); timer = setTimeout(() => void loadDevices(q), 250); }
function place() {
  const r = props.reservation, d = deviceId.value;
  if (r && d) void run("place", async () => { await placeFromReservation(r.id, d); msg.success(t("rack_space.placed")); }, r.rack_id);
}
</script>

<template>
  <n-modal :show="show" preset="card" style="width: 540px" @update:show="(v: boolean) => emit('update:show', v)">
    <template #header>
      <span class="rr-title"><n-icon :size="20"><ReservedIcon /></n-icon>{{ t(reservation ? "rack_space.edit_title" : "rack_space.new_title", { rack: rackName }) }}</span>
    </template>
    <n-alert v-if="reservation?.expired" type="warning" style="margin-bottom: 12px">{{ t("rack_space.expired_note") }}</n-alert>
    <div v-if="reservation && !reservation.expired" class="rr-place">
      <span class="rr-place__t">{{ t("rack_space.place_here") }}</span>
      <div class="rr-place__row">
        <n-select v-model:value="deviceId" :options="deviceOpts" filterable remote clearable :loading="devLoading"
                  :placeholder="t('racks.pick_device_ph')" data-testid="rr-device" @search="onDevSearch" />
        <n-button type="primary" :disabled="!deviceId || !!busy" :loading="busy === 'place'" data-testid="rr-place" @click="place">
          <template #icon><n-icon><CheckIcon /></n-icon></template>{{ t("racks.place_device") }}
        </n-button>
      </div>
    </div>
    <n-form label-placement="top" data-testid="rack-reservation-form">
      <n-form-item :label="t('rack_space.name')" required>
        <n-input v-model:value="form.name" :maxlength="128" :placeholder="t('rack_space.name_ph')" data-testid="rr-name" />
      </n-form-item>
      <n-form-item :label="t('rack_space.model')"><DeviceModelPicker :model-id="modelId" @pick="onPick" /></n-form-item>
      <div class="rr-row">
        <n-form-item :label="t('rack_space.lowest_u')"><n-input-number v-model:value="form.u_position" :min="1" :max="99" style="width: 100%" /></n-form-item>
        <n-form-item :label="t('racks.u_size')"><n-input-number v-model:value="form.u_size" :min="1" :max="99" style="width: 100%" /></n-form-item>
        <n-form-item :label="t('rack_space.face')"><n-select v-model:value="form.face" :options="faceOpts" /></n-form-item>
      </div>
      <div class="rr-row">
        <n-form-item :label="t('rack_space.planning_w')"><n-input-number v-model:value="form.planning_w" :min="0" :max="1000000" clearable style="width: 100%" /></n-form-item>
        <n-form-item :label="t('rack_space.expires')">
          <JtDatePicker v-model:value="form.expires" type="date" clearable style="width: 100%" :placeholder="t('rack_space.no_expiry')" />
        </n-form-item>
      </div>
      <n-form-item :label="t('nav.customers')"><n-select v-model:value="form.customer_id" :options="customerOptions" clearable filterable :placeholder="t('common.not_specified')" /></n-form-item>
      <n-form-item :label="t('common.description')"><n-input v-model:value="form.description" type="textarea" :rows="2" :maxlength="1024" /></n-form-item>
    </n-form>
    <div class="rr-foot">
      <n-popconfirm v-if="reservation" @positive-click="remove">
        <template #trigger>
          <n-button type="error" ghost :loading="busy === 'delete'" :disabled="!!busy" data-testid="rr-release">
            <template #icon><n-icon><DeleteIcon /></n-icon></template>{{ t("rack_space.release") }}
          </n-button>
        </template>
        {{ t("rack_space.release_confirm") }}
      </n-popconfirm>
      <n-space style="margin-left: auto">
        <n-button @click="emit('update:show', false)"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
        <n-button type="primary" :loading="busy === 'save'" :disabled="!!busy" data-testid="rr-save" @click="save">
          <template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}
        </n-button>
      </n-space>
    </div>
  </n-modal>
</template>

<style scoped>
.rr-title { display: inline-flex; align-items: center; gap: 8px; }
.rr-row { display: flex; flex-wrap: wrap; gap: 0 12px; }
.rr-row > * { flex: 1 1 140px; min-width: 0; }
.rr-place { padding: 10px 12px; margin-bottom: 14px; border-radius: 8px; background: rgba(127, 127, 127, .1); }
.rr-place__t { display: block; font-weight: 600; margin-bottom: 6px; }
.rr-place__row { display: flex; gap: 8px; }
.rr-place__row > *:first-child { flex: 1 1 0; min-width: 0; }
.rr-foot { display: flex; align-items: center; gap: 8px; }
</style>
