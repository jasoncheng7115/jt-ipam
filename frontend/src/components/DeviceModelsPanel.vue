<script setup lang="ts">
/**
 * 裝置型號（裝置頁的頁籤）：站台在用的型號、型號庫的狀態與自動更新、替既有裝置找型號。
 * 看：登入即可。新增與修改：裝置的萬用寫入權。更新型號庫：管理員。
 */
import { computed, h, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import {
  NAlert, NButton, NDataTable, NForm, NFormItem, NIcon, NInput, NInputNumber, NModal, NPopconfirm, NSelect,
  NSpace, NSwitch, NTag, NTooltip, NUpload, useMessage, type DataTableColumns, type DataTableRowKey, type UploadFileInfo,
} from "naive-ui";
import {
  applySuggestions, createDeviceModel, deleteDeviceModel, deleteModelImage, forgetDeviceModel, forgetModelImage, getLibraryStatus, listDeviceModels,
  listSuggestions, resetDeviceModel, setLibraryAutoUpdate, updateDeviceModel, updateLibrary, uploadModelImage, useLibraryModel,
  type ApplyError, type DeviceModel, type LibraryEntry, type LibraryStatus, type Suggestion,
} from "@/api/deviceModels";
import DeviceLibraryBrowser from "@/components/DeviceLibraryBrowser.vue";
import ModelFaceplate from "@/components/ModelFaceplate.vue";
import PlateStylePicker from "@/components/PlateStylePicker.vue";
import ModelPhoto from "@/components/ModelPhoto.vue";
import { formatPorts, formatPower, parsePorts, parsePower } from "@/utils/modelComponents";
import { apiErrMsg } from "@/api/client";
import { fmtDate, fmtDateTime } from "@/utils/datetime";
import { cmpNatural } from "@/utils/sort";
import { useAuthStore } from "@/stores/auth";
import { useTablePagination } from "@/composables/useTablePagination";
import {
  CancelIcon, CheckIcon, DeleteIcon, EditIcon, PlusIcon, RefreshIcon, RestoreIcon, SaveIcon, SearchIcon, SyncIcon, UploadIcon,
} from "@/icons";

const emit = defineEmits<{ (e: "changed"): void }>();
const { t, te } = useI18n();
const msg = useMessage();
const auth = useAuthStore();
const isAdmin = computed(() => !!auth.me?.is_admin);
const canEdit = computed(() => auth.canCreate("device"));
const pg = useTablePagination();
const pgSug = useTablePagination();
const long = { duration: 10000, closable: true };

// ── 型號庫 ──
const lib = ref<LibraryStatus | null>(null);
const updating = ref(false);
const savingAuto = ref(false);
async function loadStatus() {
  try { lib.value = await getLibraryStatus(); } catch (e) { msg.error(apiErrMsg(e)); }
}
async function updateNow() {
  updating.value = true;
  try {
    const r = await updateLibrary();
    lib.value = r.status;
    if (r.result.status === "error") msg.error(t("device_models.update_failed", { e: r.result.error ?? "" }), long);
    else if (r.result.status === "updated") {
      msg.success(t("device_models.updated", { changed: r.result.changed ?? 0, removed: r.result.removed ?? 0, models: r.result.models }));
      await refresh();
    } else msg.success(t("device_models.up_to_date"));
  } catch (e) { msg.error(apiErrMsg(e), long); }
  finally { updating.value = false; }
}
async function toggleAuto(v: boolean) {
  savingAuto.value = true;
  try { lib.value = await setLibraryAutoUpdate(v); } catch (e) { msg.error(apiErrMsg(e)); }
  finally { savingAuto.value = false; }
}

// ── 站台的型號 ──
const rows = ref<DeviceModel[]>([]);
const loading = ref(false);
const filterQ = ref("");
async function refresh() {
  loading.value = true;
  try {
    const all: DeviceModel[] = [];
    for (let p = 1; ; p += 1) {
      const r = await listDeviceModels("", p);
      all.push(...r.items);
      if (!r.items.length || all.length >= r.total) break;
    }
    rows.value = all;
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { loading.value = false; }
}
const shown = computed(() => {
  const words = filterQ.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return rows.value.filter((m) => {
    const s = `${m.manufacturer} ${m.model} ${m.part_number ?? ""}`.toLowerCase();
    return words.every((w) => s.includes(w));
  });
});
const nameOf = (m: { manufacturer: string; model: string }) => `${m.manufacturer} ${m.model}`;

function iconAction(icon: any, label: string, onClick: () => void, type?: any, testid?: string) {
  return h(NTooltip, null, {
    trigger: () => h(NButton, { size: "small", quaternary: true, type, "data-testid": testid,
      onClick: (e: MouseEvent) => { e.stopPropagation(); onClick(); } }, { icon: () => h(NIcon, null, () => h(icon)) }),
    default: () => label,
  });
}
const cols = computed<DataTableColumns<DeviceModel>>(() => [
  { title: t("device_models.photo"), key: "photo", width: 196,
    render: (m) => h("div", { style: "width:170px;height:44px;display:flex;align-items:center" }, m.has_front_image
      ? h(ModelPhoto, { modelId: m.id, side: "front", alt: nameOf(m), version: m.updated_at, style: "max-width:100%;max-height:100%" })
      : h(ModelFaceplate, { model: m, side: "front", style: "max-height:100%" })) },
  { title: t("devices.vendor"), key: "manufacturer", width: 150, sorter: (a, b) => cmpNatural(a.manufacturer, b.manufacturer) },
  { title: t("devices.model"), key: "model", minWidth: 200, sorter: (a, b) => cmpNatural(a.model, b.model),
    render: (m) => h("div", null, [h("b", null, m.model),
      m.part_number && m.part_number !== m.model ? h("div", { style: "font-size:12px;opacity:.65" }, m.part_number) : null]) },
  { title: t("device_models.height"), key: "u_height", width: 80, sorter: (a, b) => a.u_height - b.u_height, render: (m) => `${m.u_height}U` },
  { title: t("device_models.ports"), key: "ports", width: 90, align: "right",
    sorter: (a, b) => a.components.ports.length - b.components.ports.length, render: (m) => m.components.ports.length || "—" },
  { title: t("device_models.power"), key: "power", width: 80, align: "right", render: (m) => m.components.power.length || "—" },
  { title: t("device_models.weight"), key: "weight_kg", width: 100, align: "right",
    sorter: (a, b) => (a.weight_kg ?? -1) - (b.weight_kg ?? -1), render: (m) => (m.weight_kg != null ? `${m.weight_kg} kg` : "—") },
  { title: t("device_models.used_by"), key: "device_count", width: 100, align: "right", sorter: (a, b) => a.device_count - b.device_count },
  { title: t("device_models.source"), key: "source", width: 130,
    render: (m) => h(NTag, { size: "small", bordered: false, type: !m.library_slug ? "default" : m.customized ? "warning" : "success" },
      () => t(!m.library_slug ? "device_models.src_custom" : m.customized ? "device_models.src_edited" : "device_models.src_library")) },
  ...(canEdit.value ? [{ title: t("common.actions"), key: "actions", width: 96, fixed: "right" as const, className: "col-actions",
    render: (m: DeviceModel) => h(NSpace, { size: 2, wrap: false, wrapItem: false }, () => [
      iconAction(EditIcon, t("common.edit"), () => openEdit(m), "success", "dm-edit"),
      h(NPopconfirm, { onPositiveClick: () => del(m) }, {
        trigger: () => iconAction(DeleteIcon, t("common.delete"), () => {}, "error", "dm-delete"),
        default: () => t("common.confirm_delete"),
      }),
    ]) }] : []),
]);
async function del(m: DeviceModel) {
  try { await deleteDeviceModel(m.id); await refresh(); } catch (e) { msg.error(apiErrMsg(e), long); }
}

// ── 從型號庫加入 ──
const showAdd = ref(false);
const adding = ref(false);
async function addPicked(entries: LibraryEntry[]) {
  adding.value = true;
  let n = 0;
  try {
    for (const e of entries) { await useLibraryModel(e.slug); n += 1; }
    showAdd.value = false;
  } catch (e) { msg.error(apiErrMsg(e), long); }
  finally { adding.value = false; }
  if (n) { msg.success(t("device_models.added_n", { n })); await refresh(); }
}

// ── 新增／編輯 ──
const TYPES = ["server", "switch", "router", "firewall", "ap", "storage", "ipmi", "patch_panel", "pdu", "ups", "workstation", "other"];
const typeOpts = computed(() => TYPES.map((v) => ({ label: t(`devices.type_${v}`), value: v })));
const depthOpts = computed(() => [{ label: t("device_models.depth_full"), value: "full" }, { label: t("device_models.depth_half"), value: "half" }]);
const showEdit = ref(false);
const editing = ref<DeviceModel | null>(null);
const saving = ref(false);
const blank = () => ({ manufacturer: "", model: "", part_number: "", device_type: null as string | null, u_height: 1 as number | null,
  depth: null as string | null, weight_kg: null as number | null, planning_w: null as number | null, notes: "",
  ports: "", power: "", outlets: "" });
const form = ref(blank());
let before = blank();
function openEdit(m: DeviceModel | null) {
  editing.value = m;
  form.value = m ? {
    manufacturer: m.manufacturer, model: m.model, part_number: m.part_number ?? "", device_type: m.device_type, u_height: m.u_height,
    depth: m.full_depth == null ? null : m.full_depth ? "full" : "half", weight_kg: m.weight_kg, planning_w: m.planning_w,
    notes: m.notes ?? "", ports: formatPorts(m.components.ports), power: formatPower(m.components.power), outlets: formatPower(m.components.outlets),
  } : blank();
  before = { ...form.value };
  showEdit.value = true;
}
async function save() {
  const f = form.value;
  if (!f.manufacturer.trim() || !f.model.trim()) { msg.error(t("device_models.need_name")); return; }
  const body: Record<string, unknown> = {
    manufacturer: f.manufacturer.trim(), model: f.model.trim(), part_number: f.part_number.trim() || null, device_type: f.device_type,
    u_height: f.u_height ?? 0, full_depth: f.depth == null ? null : f.depth === "full", weight_kg: f.weight_kg,
    planning_w: f.planning_w, notes: f.notes.trim() || null,
  };
  // 連接埠文字沒動就不送：型號庫的名稱可能有逗號，讀回來再寫會走樣
  if (f.ports !== before.ports || f.power !== before.power || f.outlets !== before.outlets) {
    const parsed = { ports: parsePorts(f.ports), power: parsePower(f.power), outlets: parsePower(f.outlets) };
    for (const [k, r] of Object.entries(parsed)) {
      if (!r.ok) { msg.error(t("device_models.bad_line", { field: t(`device_models.${k}`), line: r.line }), long); return; }
    }
    body.components = Object.fromEntries(Object.entries(parsed).map(([k, r]) => [k, r.ok ? r.items : []]));
  }
  saving.value = true;
  try {
    if (editing.value) { await updateDeviceModel(editing.value.id, body); forgetDeviceModel(editing.value.id); }
    else await createDeviceModel(body);
    showEdit.value = false;
    await refresh();
    emit("changed");
  } catch (e) { msg.error(apiErrMsg(e), long); }
  finally { saving.value = false; }
}
const resetting = ref(false);
async function doReset() {
  if (!editing.value) return;
  resetting.value = true;
  try { forgetDeviceModel(editing.value.id); openEdit(await resetDeviceModel(editing.value.id)); await refresh(); }
  catch (e) { msg.error(apiErrMsg(e), long); }
  finally { resetting.value = false; }
}
const imgBusy = ref<string | null>(null);
async function changeImage(side: "front" | "rear", file: File | null) {
  if (!editing.value) return;
  imgBusy.value = side;
  try {
    const id = editing.value.id;
    if (file) editing.value = await uploadModelImage(id, side, file);
    else { await deleteModelImage(id, side); editing.value = { ...editing.value, [`has_${side}_image`]: false, updated_at: new Date().toISOString() }; }
    forgetModelImage(id);
    await refresh();
    emit("changed");
  } catch (e) { msg.error(apiErrMsg(e), long); }
  finally { imgBusy.value = null; }
}
function onPickFile(side: "front" | "rear", o: { file: UploadFileInfo }) {
  if (o.file.file) void changeImage(side, o.file.file);
}
const imgSides = computed(() => (["front", "rear"] as const).map((side) => ({
  side, label: t(side === "front" ? "racks.face_front" : "racks.face_rear"), has: !!editing.value?.[`has_${side}_image`] })));

// ── 替既有裝置找型號 ──
const suggestions = ref<Suggestion[]>([]);
const showSug = ref(false);
const sugLoading = ref(false);
const sugChecked = ref<DataTableRowKey[]>([]);
const applying = ref(false);
const sugErrors = ref<ApplyError[]>([]);
async function openSuggestions() {
  showSug.value = true;
  sugErrors.value = [];
  sugLoading.value = true;
  try {
    suggestions.value = await listSuggestions();
    // 完全相同的先勾好；只有尾段相同的要人看過再勾
    sugChecked.value = suggestions.value.filter((s) => s.match === "exact").map((s) => s.device_id);
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { sugLoading.value = false; }
}
async function doApply() {
  const items = suggestions.value.filter((s) => sugChecked.value.includes(s.device_id));
  applying.value = true;
  try {
    const r = await applySuggestions(items.map((s) => ({ device_id: s.device_id, slug: s.slug })));
    if (r.applied) msg.success(t("device_models.sug_applied", { n: r.applied }));
    await openSuggestions();
    sugErrors.value = r.errors;
    await refresh();
    emit("changed");
  } catch (e) { msg.error(apiErrMsg(e), long); }
  finally { applying.value = false; }
}
const errText = (e: ApplyError) => `${e.device ?? e.device_id}：${te(`errors.${e.code}`) ? t(`errors.${e.code}`, e.params) : e.code}`;
const sugCols = computed<DataTableColumns<Suggestion>>(() => [
  { type: "selection" },
  { title: t("device_models.sug_device"), key: "device", minWidth: 150, sorter: (a, b) => cmpNatural(a.device, b.device), render: (s) => h("b", null, s.device) },
  { title: t("device_models.sug_now"), key: "current", minWidth: 180, render: (s) => [s.vendor, s.current_model].filter(Boolean).join(" ") || "—" },
  { title: t("device_models.sug_found"), key: "found", minWidth: 220, sorter: (a, b) => cmpNatural(nameOf(a), nameOf(b)), render: (s) => nameOf(s) },
  { title: t("device_models.sug_match"), key: "match", width: 120,
    render: (s) => h(NTag, { size: "small", bordered: false, type: s.match === "exact" ? "success" : "warning" }, () => t(`device_models.match_${s.match}`)) },
  { title: t("device_models.height"), key: "u", width: 150,
    render: (s) => (s.u_size == null ? t("device_models.sug_u_fill", { n: s.u_height })
      : s.u_size === Math.max(1, Math.ceil(s.u_height)) ? `${s.u_size}U` : t("device_models.sug_u_keep", { now: s.u_size, n: s.u_height })) },
]);

onMounted(() => { void loadStatus(); void refresh(); });
</script>

<template>
  <n-space vertical :size="14">
    <div v-if="lib" class="dm-lib" data-testid="device-library">
      <div class="dm-lib__main">
        <b>{{ t("device_models.library") }}</b>
        <span v-if="lib.installed">{{ t("device_models.lib_count", { n: lib.models.toLocaleString(), m: lib.manufacturers.toLocaleString() }) }}</span>
        <span v-else class="dm-bad">{{ t("device_models.lib_missing") }}</span>
        <span v-if="lib.extra" class="dm-dim">{{ t("device_models.lib_extra", { n: lib.extra.toLocaleString() }) }}</span>
        <span v-if="lib.commit_date" class="dm-dim">{{ t("device_models.lib_version", { d: fmtDate(lib.commit_date) }) }}</span>
        <span v-if="lib.checked_at" class="dm-dim">{{ t("device_models.lib_checked", { d: fmtDateTime(lib.checked_at) }) }}</span>
        <a :href="lib.project_url" target="_blank" rel="noopener" class="dm-link">netbox-community/devicetype-library</a>
      </div>
      <n-space v-if="isAdmin" align="center" :wrap-item="false">
        <span>{{ t("device_models.auto_update") }}</span>
        <n-switch :value="lib.auto_update" :loading="savingAuto" size="small" data-testid="dm-auto" @update:value="toggleAuto" />
        <n-button size="small" :loading="updating" :disabled="updating" data-testid="dm-update" @click="updateNow">
          <template #icon><n-icon><SyncIcon /></n-icon></template>{{ t("device_models.update_now") }}
        </n-button>
      </n-space>
      <div v-if="lib.error" class="dm-err">{{ t("device_models.update_failed", { e: lib.error }) }}</div>
    </div>

    <n-space align="center">
      <n-input v-model:value="filterQ" clearable :placeholder="t('common.filter')" style="width: 200px" />
      <n-button :loading="loading" @click="refresh">
        <template #icon><n-icon><RefreshIcon /></n-icon></template>{{ t("common.refresh") }}
      </n-button>
      <n-button data-testid="dm-suggest" @click="openSuggestions">
        <template #icon><n-icon><SearchIcon /></n-icon></template>{{ t("device_models.suggest") }}
      </n-button>
      <plate-style-picker />
      <n-button v-if="canEdit" data-testid="dm-create" @click="openEdit(null)">
        <template #icon><n-icon><EditIcon /></n-icon></template>{{ t("device_models.create_custom") }}
      </n-button>
      <n-button v-if="canEdit" type="primary" data-testid="dm-add" @click="showAdd = true">
        <template #icon><n-icon><PlusIcon /></n-icon></template>{{ t("device_models.add_from_library") }}
      </n-button>
    </n-space>
    <n-data-table :columns="cols" :data="shown" :loading="loading" :bordered="false" :pagination="pg" :scroll-x="1226"
                  :row-key="(m: DeviceModel) => m.id" data-testid="dm-table" />
  </n-space>

  <DeviceLibraryBrowser v-model:show="showAdd" multiple :busy="adding" @pick="addPicked" />

  <n-modal v-model:show="showEdit" preset="card" style="width: 640px">
    <template #header>
      <span class="dm-title"><n-icon :size="20"><component :is="editing ? EditIcon : PlusIcon" /></n-icon>{{ editing ? nameOf(editing) : t("device_models.create_custom") }}</span>
    </template>
    <n-alert v-if="editing?.library_slug" :type="editing.customized ? 'warning' : 'info'" style="margin-bottom: 12px">
      {{ t(editing.customized ? "device_models.edited_note" : "device_models.library_note") }}
      <n-button v-if="editing.customized" size="tiny" style="margin-left: 8px" :loading="resetting" @click="doReset">
        <template #icon><n-icon><RestoreIcon /></n-icon></template>{{ t("device_models.reset") }}
      </n-button>
    </n-alert>
    <n-form label-placement="top">
      <div class="dm-row">
        <n-form-item :label="t('devices.vendor')" required><n-input v-model:value="form.manufacturer" /></n-form-item>
        <n-form-item :label="t('devices.model')" required><n-input v-model:value="form.model" /></n-form-item>
        <n-form-item :label="t('device_models.part_number')"><n-input v-model:value="form.part_number" /></n-form-item>
      </div>
      <div class="dm-row">
        <n-form-item :label="t('devices.type')"><n-select v-model:value="form.device_type" :options="typeOpts" clearable :placeholder="t('common.not_specified')" /></n-form-item>
        <n-form-item :label="t('device_models.height_u')"><n-input-number v-model:value="form.u_height" :min="0" :max="99" :step="0.5" style="width: 100%" /></n-form-item>
        <n-form-item :label="t('device_models.depth')"><n-select v-model:value="form.depth" :options="depthOpts" clearable :placeholder="t('common.not_specified')" /></n-form-item>
      </div>
      <div class="dm-row">
        <n-form-item :label="t('device_models.weight_kg')"><n-input-number v-model:value="form.weight_kg" :min="0" :max="99999" clearable style="width: 100%" /></n-form-item>
        <n-form-item :label="t('device_models.planning_w')"><n-input-number v-model:value="form.planning_w" :min="0" :max="1000000" clearable style="width: 100%" /></n-form-item>
      </div>
      <n-form-item :label="t('device_models.ports')">
        <n-input v-model:value="form.ports" type="textarea" :rows="5" class="dm-mono" placeholder="GigabitEthernet1/0/[1-48], network, 1000base-t" />
        <template #feedback>{{ t("device_models.ports_hint") }}</template>
      </n-form-item>
      <div class="dm-row" style="margin-top: 14px">
        <n-form-item :label="t('device_models.power')"><n-input v-model:value="form.power" type="textarea" :rows="2" class="dm-mono" placeholder="PSU[1-2], 750" /></n-form-item>
        <n-form-item :label="t('device_models.outlets')"><n-input v-model:value="form.outlets" type="textarea" :rows="2" class="dm-mono" placeholder="Outlet [1-8]" /></n-form-item>
      </div>
      <n-form-item v-if="editing" :label="t('device_models.photos')">
        <div class="dm-photos">
          <span class="dm-dim" style="flex: 1 0 100%">{{ t("device_models.plate_hint") }} {{ t("device_models.plate_notice") }}</span>
          <div v-for="s in imgSides" :key="s.side" class="dm-photo">
            <span>{{ s.label }}</span>
            <div class="dm-photo__box">
              <ModelPhoto v-if="s.has" :model-id="editing.id" :side="s.side" :version="editing.updated_at" />
              <ModelFaceplate v-else :model="editing" :side="s.side" style="max-height: 170px" />
            </div>
            <n-space :size="6">
              <n-upload :show-file-list="false" :default-upload="false" accept="image/png,image/jpeg,image/webp" @change="onPickFile(s.side, $event)">
                <n-button size="tiny" :loading="imgBusy === s.side"><template #icon><n-icon><UploadIcon /></n-icon></template>{{ t("device_models.upload") }}</n-button>
              </n-upload>
              <n-button v-if="s.has" size="tiny" type="error" ghost :disabled="!!imgBusy" @click="changeImage(s.side, null)">
                <template #icon><n-icon><DeleteIcon /></n-icon></template>{{ t("common.delete") }}
              </n-button>
            </n-space>
          </div>
        </div>
      </n-form-item>
      <n-form-item :label="t('common.description')"><n-input v-model:value="form.notes" type="textarea" :rows="2" /></n-form-item>
    </n-form>
    <n-space justify="end">
      <n-button @click="showEdit = false"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
      <n-button type="primary" :loading="saving" data-testid="dm-save" @click="save"><template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}</n-button>
    </n-space>
  </n-modal>

  <n-modal v-model:show="showSug" preset="card" style="width: min(980px, 96vw)">
    <template #header><span class="dm-title"><n-icon :size="20"><SearchIcon /></n-icon>{{ t("device_models.suggest") }}</span></template>
    <p class="dm-dim" style="margin: 0 0 10px">{{ t("device_models.sug_hint") }}</p>
    <n-alert v-if="sugErrors.length" type="warning" :title="t('device_models.sug_failed', { n: sugErrors.length })" style="margin-bottom: 10px">
      <div v-for="e in sugErrors" :key="e.device_id">{{ errText(e) }}</div>
    </n-alert>
    <n-data-table v-model:checked-row-keys="sugChecked" :columns="sugCols" :data="suggestions" :loading="sugLoading" :bordered="false"
                  size="small" :pagination="pgSug" :scroll-x="900" :row-key="(s: Suggestion) => s.device_id" data-testid="dm-sug-table" />
    <n-space justify="end" style="margin-top: 12px">
      <n-button @click="showSug = false"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.close") }}</n-button>
      <n-button type="primary" :disabled="!sugChecked.length" :loading="applying" data-testid="dm-sug-apply" @click="doApply">
        <template #icon><n-icon><CheckIcon /></n-icon></template>{{ t("device_models.sug_apply", { n: sugChecked.length }) }}
      </n-button>
    </n-space>
  </n-modal>
</template>

<style scoped>
.dm-title { display: inline-flex; align-items: center; gap: 8px; }
.dm-lib { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px;
  padding: 10px 14px; border-radius: 8px; background: rgba(127, 127, 127, .08); }
.dm-lib__main { display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: baseline; }
.dm-dim { font-size: 12px; opacity: .65; }
.dm-bad { color: #d03050; }
.dm-err { flex: 1 0 100%; font-size: 12px; color: #d03050; overflow-wrap: anywhere; }
.dm-link { font-size: 12px; color: var(--primary-color, #18a058); text-decoration: none; }
.dm-link:hover { text-decoration: underline; }
.dm-row { display: flex; flex-wrap: wrap; gap: 0 12px; }
.dm-row > * { flex: 1 1 170px; min-width: 0; }
.dm-mono :deep(textarea) { font-family: ui-monospace, monospace; font-size: 12px; }
.dm-photos { display: flex; flex-wrap: wrap; gap: 14px; width: 100%; }
.dm-photo { flex: 1 1 240px; min-width: 0; display: grid; gap: 6px; }
.dm-photo__box { display: flex; align-items: center; justify-content: center; min-height: 48px; padding: 6px; border-radius: 6px;
  background: rgba(127, 127, 127, .1); }
.dm-photo__box :deep(img) { max-width: 100%; max-height: 120px; }
</style>
