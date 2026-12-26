<script setup lang="ts">
/** 找空位：要幾 U、多少瓦，列出放得下的機櫃；另一個頁籤列出所有預留。 */
import { computed, h, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import {
  NAlert, NButton, NCheckbox, NDataTable, NFormItem, NIcon, NInputNumber, NModal, NSelect, NSpace, NTabPane, NTabs, NTag,
  useMessage, type DataTableColumns,
} from "naive-ui";
import { findSpace, listReservations, type Face, type Reservation, type SpaceItem, type SpaceResult } from "@/api/rackSpace";
import { apiErrMsg } from "@/api/client";
import DeviceModelPicker, { type PickedModel } from "@/components/DeviceModelPicker.vue";
import type { ReservationDraft } from "@/components/RackReservationModal.vue";
import { fmtDate } from "@/utils/datetime";
import { cmpNatural } from "@/utils/sort";
import { useTablePagination } from "@/composables/useTablePagination";
import { EditIcon, EyeIcon, ReservedIcon, SearchIcon } from "@/icons";

const props = defineProps<{ show: boolean; locationId: string | null; locationOptions: { label: string; value: string }[]; canReserve: boolean; reload: number }>();
const emit = defineEmits<{
  (e: "update:show", v: boolean): void; (e: "open-rack", rackId: string): void;
  (e: "reserve", d: ReservationDraft): void; (e: "edit", r: Reservation): void;
}>();
const { t } = useI18n();
const msg = useMessage();
const pg = useTablePagination();
const pgR = useTablePagination();
const tab = ref<"find" | "list">("find");

const u = ref<number | null>(1);
const watts = ref<number | null>(null);
const face = ref<string>("both");
const location = ref<string | null>(null);
const model = ref<PickedModel | null>(null);
const result = ref<SpaceResult | null>(null);
const asked = ref({ u: 1, face: "both", watts: null as number | null });
const busy = ref(false);
const faceOpts = computed(() => [
  { label: t("rack_space.face_both"), value: "both" }, { label: t("rack_space.face_front"), value: "front" }, { label: t("rack_space.face_rear"), value: "rear" }]);
const asFace = (v: string): Face | null => (v === "both" ? null : (v as Face));

function onPick(m: PickedModel | null) {
  model.value = m;
  if (!m) return;
  if (m.u_height) u.value = Math.max(1, Math.ceil(m.u_height));
  if (m.planning_w) watts.value = m.planning_w;
}
async function search() {
  busy.value = true;
  try {
    const q = { u: u.value || 1, face: face.value, watts: watts.value };
    result.value = await findSpace({ u_size: q.u, rack_face: asFace(q.face), power_w: q.watts, location_id: location.value });
    asked.value = q;
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { busy.value = false; }
}

const reservations = ref<Reservation[]>([]);
const withExpired = ref(false);
const listLoading = ref(false);
async function loadList() {
  listLoading.value = true;
  try { reservations.value = await listReservations({ include_expired: withExpired.value }); }
  catch (e) { msg.error(apiErrMsg(e)); }
  finally { listLoading.value = false; }
}
watch(() => props.show, (v) => { if (v) { location.value = props.locationId; result.value = null; void loadList(); } });
watch(withExpired, () => void loadList());
// 在另一個視窗預留或取消之後，這裡的結果跟著更新
watch(() => props.reload, () => { if (props.show) { void loadList(); if (result.value) void search(); } });

const range = (pos: number, size: number) => (size > 1 ? `U${pos}–U${pos + size - 1}` : `U${pos}`);
const cols = computed<DataTableColumns<SpaceItem>>(() => [
  { title: t("nav.racks"), key: "rack", minWidth: 150, sorter: (a, b) => cmpNatural(a.rack, b.rack),
    render: (r) => h("div", null, [h("b", null, r.rack), r.location ? h("div", { class: "rs-dim" }, r.location) : null]) },
  { title: t("rack_space.blocks"), key: "blocks", minWidth: 190, render: (r) => h("div", null, [
    h("span", null, r.blocks.slice(0, 3).map((b) => t("rack_space.block", { range: range(b.u_position, b.u_size), n: b.u_size })).join(t("rack_space.sep"))),
    r.unplaced_devices ? h("div", { class: "rs-warn" }, t("rack_space.unplaced", { n: r.unplaced_devices })) : null]) },
  ...(result.value?.power_visible ? [{ title: t("rack_space.power"), key: "power", width: 190, render: (r: SpaceItem) => {
    const p = r.power;
    if (!p) return "—";
    const type = p.status === "ok" ? "success" : p.status === "short" ? "error" : "default";
    return h("div", null, [
      h(NTag, { size: "small", bordered: false, type }, () => t(asked.value.watts || p.status === "unknown" ? `rack_space.power_${p.status}` : "rack_space.power_left_ok")),
      p.remaining_w != null ? h("div", { class: "rs-dim" }, t("rack_space.power_left", { w: p.remaining_w.toLocaleString() })) : null]);
  } }] : []),
  { title: t("common.actions"), key: "actions", width: 190, className: "col-actions", render: (r) => h(NSpace, { size: 6, wrap: false }, () => [
    h(NButton, { size: "small", onClick: () => emit("open-rack", r.rack_id) }, { icon: () => h(NIcon, null, () => h(EyeIcon)), default: () => t("common.view") }),
    ...(props.canReserve ? [h(NButton, { size: "small", type: "primary", "data-testid": "rs-reserve", onClick: () => emit("reserve", {
      rack_id: r.rack_id, rack_name: r.rack, u_position: r.blocks[0].u_position, u_size: asked.value.u, rack_face: asFace(asked.value.face),
      planning_w: asked.value.watts, model: model.value,
    }) }, { icon: () => h(NIcon, null, () => h(ReservedIcon)), default: () => t("rack_space.reserve") })] : []),
  ]) },
]);
const listCols = computed<DataTableColumns<Reservation>>(() => [
  { title: t("rack_space.name"), key: "name", minWidth: 160, sorter: (a, b) => cmpNatural(a.name, b.name), render: (r) => h("div", null, [
    h("b", null, r.name), r.device_model ? h("div", { class: "rs-dim" }, r.device_model) : null]) },
  { title: t("rack_space.where"), key: "rack", minWidth: 170, sorter: (a, b) => cmpNatural(a.rack_name ?? "", b.rack_name ?? ""),
    render: (r) => `${r.rack_name ?? "?"} · ${range(r.u_position, r.u_size)}` },
  { title: t("rack_space.planning_w"), key: "w", width: 110, align: "right", render: (r) => (r.planning_w != null ? `${r.planning_w} W` : "—") },
  { title: t("rack_space.expires"), key: "expires_at", width: 150, sorter: (a, b) => (a.expires_at ?? "9").localeCompare(b.expires_at ?? "9"),
    render: (r) => (r.expired ? h(NTag, { size: "small", type: "warning", bordered: false }, () => t("rack_space.expired_at", { d: fmtDate(r.expires_at) }))
      : r.expires_at ? fmtDate(r.expires_at) : t("rack_space.no_expiry")) },
  { title: t("rack_space.by"), key: "by", width: 130, render: (r) => r.created_by_name ?? "—" },
  ...(props.canReserve ? [{ title: t("common.actions"), key: "actions", width: 110, className: "col-actions",
    render: (r: Reservation) => h(NButton, { size: "small", onClick: () => emit("edit", r) }, { icon: () => h(NIcon, null, () => h(EditIcon)), default: () => t("common.edit") }) }] : []),
]);
</script>

<template>
  <n-modal :show="show" preset="card" style="width: min(900px, 96vw)" @update:show="(v: boolean) => emit('update:show', v)">
    <template #header><span class="rs-title"><n-icon :size="20"><SearchIcon /></n-icon>{{ t("rack_space.title") }}</span></template>
    <n-tabs v-model:value="tab" type="line">
      <n-tab-pane name="find">
        <template #tab><span class="rs-tab"><n-icon :size="16"><SearchIcon /></n-icon>{{ t("rack_space.tab_find") }}</span></template>
        <n-form-item :label="t('rack_space.model')"><DeviceModelPicker @pick="onPick" /></n-form-item>
        <div class="rs-row">
          <n-form-item :label="t('rack_space.need_u')"><n-input-number v-model:value="u" :min="1" :max="60" style="width: 100%" data-testid="rs-u" @keyup.enter="search" /></n-form-item>
          <n-form-item :label="t('rack_space.need_w')"><n-input-number v-model:value="watts" :min="0" :max="1000000" clearable style="width: 100%" data-testid="rs-w" @keyup.enter="search" /></n-form-item>
          <n-form-item :label="t('rack_space.face')"><n-select v-model:value="face" :options="faceOpts" /></n-form-item>
          <n-form-item :label="t('nav.locations')"><n-select v-model:value="location" :options="locationOptions" clearable filterable :placeholder="t('rack_space.any_location')" /></n-form-item>
        </div>
        <n-button type="primary" :loading="busy" data-testid="rs-search" @click="search"><template #icon><n-icon><SearchIcon /></n-icon></template>{{ t("rack_space.search") }}</n-button>
        <template v-if="result">
          <p class="rs-dim" style="margin: 14px 0 8px" data-testid="rs-summary">
            {{ t("rack_space.summary", { n: result.total, m: result.racks_checked }) }}
            <template v-if="result.shelves_skipped"> {{ t("rack_space.shelves_skipped", { n: result.shelves_skipped }) }}</template>
          </p>
          <n-data-table v-if="result.items.length" :columns="cols" :data="result.items" :bordered="false" size="small" :pagination="pg"
                        :scroll-x="720" :row-key="(r: SpaceItem) => r.rack_id" data-testid="rs-table" />
          <n-alert v-else type="info">{{ t("rack_space.none") }}</n-alert>
        </template>
      </n-tab-pane>
      <n-tab-pane name="list">
        <template #tab><span class="rs-tab"><n-icon :size="16"><ReservedIcon /></n-icon>{{ t("rack_space.tab_list", { n: reservations.filter((r) => !r.expired).length }) }}</span></template>
        <n-checkbox v-model:checked="withExpired" style="margin-bottom: 8px">{{ t("rack_space.show_expired") }}</n-checkbox>
        <n-data-table :columns="listCols" :data="reservations" :loading="listLoading" :bordered="false" size="small" :pagination="pgR"
                      :scroll-x="820" :row-key="(r: Reservation) => r.id" data-testid="rs-list" />
      </n-tab-pane>
    </n-tabs>
  </n-modal>
</template>

<style scoped>
.rs-title, .rs-tab { display: inline-flex; align-items: center; gap: 8px; }
.rs-tab { gap: 6px; }
.rs-row { display: flex; flex-wrap: wrap; gap: 0 12px; }
.rs-row > * { flex: 1 1 160px; min-width: 0; }
:deep(.rs-dim), .rs-dim { font-size: 12px; opacity: .65; }
:deep(.rs-warn) { font-size: 12px; color: #d08a10; }
</style>
