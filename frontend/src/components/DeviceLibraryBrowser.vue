<script setup lang="ts">
/**
 * 瀏覽型號庫：左邊廠牌、右邊型號，不必先搜尋。`multiple` 可以一次勾多個，否則按一列就選用。
 */
import { computed, h, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NDataTable, NIcon, NInput, NModal, NSelect, NSpace, NTag, useMessage, type DataTableColumns, type DataTableRowKey, type DataTableSortState } from "naive-ui";
import { browseLibrary, getLibraryEntry, listLibraryMakers, type LibraryEntry, type LibraryMaker } from "@/api/deviceModels";
import { apiErrMsg } from "@/api/client";
import ModelFaceplate from "@/components/ModelFaceplate.vue";
import PlateStylePicker from "@/components/PlateStylePicker.vue";
import type { PlateModel } from "@/faceplate";
import { CancelIcon, CheckIcon, ListIcon } from "@/icons";

const props = defineProps<{ show: boolean; multiple?: boolean; busy?: boolean }>();
const emit = defineEmits<{ (e: "update:show", v: boolean): void; (e: "pick", v: LibraryEntry[]): void }>();
const { t } = useI18n();
const msg = useMessage();

const makers = ref<LibraryMaker[]>([]);
const makerQ = ref("");
const maker = ref<string | null>(null);
const q = ref("");
const height = ref<number | null>(null);
const rows = ref<LibraryEntry[]>([]);
const total = ref(0);
const page = ref(1);
const loading = ref(false);
const chosen = ref(new Map<string, LibraryEntry>());
const sort = ref<{ key: string; desc: boolean } | null>(null);
const orderOf = (key: string) => (sort.value?.key === key ? (sort.value.desc ? "descend" : "ascend") : false);
function onSorter(s: DataTableSortState | DataTableSortState[] | null) {
  const x = Array.isArray(s) ? s[0] : s;
  sort.value = x?.order ? { key: String(x.columnKey), desc: x.order === "descend" } : null;
  void load();
}
const LIMIT = 50;

const shownMakers = computed(() => makers.value.filter((m) => m.name.toLowerCase().includes(makerQ.value.trim().toLowerCase())));
const groups = computed(() => [
  { key: "used", label: t("device_models.makers_used"), items: shownMakers.value.filter((m) => m.in_use) },
  { key: "all", label: t("device_models.makers_all"), items: shownMakers.value.filter((m) => !m.in_use) },
].filter((g) => g.items.length));
const makerOpts = computed(() => groups.value.map((g) => ({ type: "group" as const, key: g.key, label: g.label,
  children: g.items.map((m) => ({ label: `${m.name} (${m.models})`, value: m.name })) })));
const heightOpts = computed(() => [0, 1, 2, 3, 4, 5, 6, 7, 8, 10].map((u) => ({ label: `${u}U`, value: u })));

let seq = 0;
async function load(to = 1) {
  const mine = ++seq;
  page.value = to;
  loading.value = true;
  try {
    const r = await browseLibrary({ q: q.value, manufacturer: maker.value ?? undefined, u_height: height.value ?? undefined, page: to, limit: LIMIT,
      ...(sort.value ? { sort: sort.value.key, desc: sort.value.desc } : {}) });
    if (mine === seq) { rows.value = r.items; total.value = r.total; }
  } catch (e) { if (mine === seq) msg.error(apiErrMsg(e)); }
  finally { if (mine === seq) loading.value = false; }
}
let timer: ReturnType<typeof setTimeout> | null = null;
watch(q, () => { if (timer) clearTimeout(timer); timer = setTimeout(() => void load(), 250); });
watch([maker, height], () => void load());
watch(() => props.show, async (v) => {
  if (!v) return;
  chosen.value = new Map();
  void load(page.value);
  try { makers.value = await listLibraryMakers(); } catch (e) { msg.error(apiErrMsg(e)); }
}, { immediate: true });

function onCheck(keys: DataTableRowKey[]) {
  const next = new Map<string, LibraryEntry>();
  for (const k of keys.map(String)) { const e = chosen.value.get(k) ?? rows.value.find((r) => r.slug === k); if (e) next.set(k, e); }
  chosen.value = next;
}
const specs = ref<Record<string, PlateModel>>({});
/** 有前蓋板的型號：展開時蓋上、打開各畫一張 */
const bezels = ref(new Set<string>());
async function onExpand(keys: DataTableRowKey[]) {
  for (const k of keys.map(String)) if (!specs.value[k]) {
    try { const e = await getLibraryEntry(k); specs.value = { ...specs.value, [k]: { ...e, components: e.components! } }; }
    catch (e) { msg.error(apiErrMsg(e)); }
  }
}
const cols = computed<DataTableColumns<LibraryEntry>>(() => [
  ...(props.multiple ? [{ type: "selection" as const, disabled: (e: LibraryEntry) => !!e.model_id }] : []),
  { type: "expand", renderExpand: (e) => (specs.value[e.slug]
    ? h("div", { class: "dlb-plates" }, (["front", "rear"] as const).flatMap((side) => [
      ...(side === "front" && bezels.value.has(e.slug) ? [h("div", { class: "dlb-side" }, t("device_models.face_bezel")), h(ModelFaceplate, { model: specs.value[e.slug], side, bezel: true, bezelSet: true })] : []),
      h("div", { class: "dlb-side" }, t(side === "front" ? "racks.face_front" : "racks.face_rear")), h(ModelFaceplate, { model: specs.value[e.slug], side, bezelSet: true,
        onBezel: (v: boolean) => { if (v && side === "front") bezels.value = new Set(bezels.value).add(e.slug); } })]))
    : t("common.loading")) },
  { title: t("devices.vendor"), key: "manufacturer", width: 130, sorter: true, sortOrder: orderOf("manufacturer"), ellipsis: { tooltip: true } },
  { title: t("devices.model"), key: "model", minWidth: 190, sorter: true, sortOrder: orderOf("model"), render: (e) => h("div", null, [h("b", null, e.model),
    e.model_id ? h(NTag, { size: "tiny", bordered: false, type: "success", style: "margin-left:6px" }, () => t("device_models.in_site")) : null,
    e.part_number && e.part_number !== e.model ? h("div", { class: "dlb-part" }, e.part_number) : null]) },
  { title: t("device_models.height"), key: "u_height", width: 78, sorter: true, sortOrder: orderOf("u_height"), render: (e) => `${e.u_height}U` },
  { title: t("device_models.ports"), key: "ports", width: 92, sorter: true, sortOrder: orderOf("ports"), align: "right", render: (e) => e.ports || "—" },
  { title: t("device_models.power"), key: "power", width: 78, sorter: true, sortOrder: orderOf("power"), align: "right", render: (e) => e.power || "—" },
  ...(props.multiple ? [] : [{ title: "", key: "use", width: 92, fixed: "right" as const, render: (e: LibraryEntry) =>
    h(NButton, { size: "small", type: "primary", ghost: true, "data-testid": "dlb-use", onClick: () => emit("pick", [e]) },
      { icon: () => h(NIcon, null, () => h(CheckIcon)), default: () => t("device_models.use") }) }]),
]);
</script>

<template>
  <n-modal :show="show" preset="card" style="width: min(1120px, 96vw)" @update:show="emit('update:show', $event)">
    <template #header><span class="dlb-title"><n-icon :size="20"><ListIcon /></n-icon>{{ t("device_models.browse_title") }}</span></template>
    <div class="dlb" data-testid="library-browser">
      <aside class="dlb-makers">
        <n-input v-model:value="makerQ" clearable :placeholder="t('device_models.maker_filter')" />
        <div class="dlb-list">
          <button type="button" :class="{ on: !maker }" @click="maker = null">{{ t("device_models.maker_any") }}</button>
          <template v-for="g in groups" :key="g.key">
            <div class="dlb-group">{{ g.label }}</div>
            <button v-for="m in g.items" :key="m.name" type="button" :class="{ on: maker === m.name }" @click="maker = m.name">
              <span>{{ m.name }}</span><small>{{ m.models }}</small>
            </button>
          </template>
        </div>
      </aside>
      <div class="dlb-main">
        <n-space align="center" :size="8">
          <n-select v-model:value="maker" class="dlb-maker-select" :options="makerOpts" filterable clearable :placeholder="t('device_models.maker_any')" />
          <n-input v-model:value="q" clearable :placeholder="t('device_models.pick_ph')" style="width: 260px" data-testid="dlb-q" />
          <n-select v-model:value="height" :options="heightOpts" clearable :placeholder="t('device_models.height_any')" style="width: 130px" />
          <plate-style-picker />
        </n-space>
        <n-data-table remote size="small" :columns="cols" :data="rows" :loading="loading" :bordered="false" :scroll-x="640" :max-height="460"
                      :row-key="(e: LibraryEntry) => e.slug" :checked-row-keys="[...chosen.keys()]" data-testid="dlb-table"
                      :pagination="{ page, pageSize: LIMIT, itemCount: total, prefix: ({ itemCount }) => t('common.total_rows', { n: itemCount ?? 0 }), onUpdatePage: (p: number) => void load(p) }"
                      @update:sorter="onSorter" @update:checked-row-keys="onCheck" @update:expanded-row-keys="onExpand">
          <template #empty>{{ t("device_models.pick_empty") }}</template>
        </n-data-table>
        <div class="dlb-notice">{{ t("device_models.plate_notice") }}</div>
        <n-space justify="end">
          <n-button @click="emit('update:show', false)"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
          <n-button v-if="multiple" type="primary" :disabled="!chosen.size || busy" :loading="busy" data-testid="dlb-add" @click="emit('pick', [...chosen.values()])">
            <template #icon><n-icon><CheckIcon /></n-icon></template>{{ t("device_models.add_n", { n: chosen.size }) }}
          </n-button>
        </n-space>
      </div>
    </div>
  </n-modal>
</template>

<style scoped>
.dlb-title { display: inline-flex; align-items: center; gap: 8px; }
.dlb { display: flex; gap: 16px; }
/* 廠牌欄與型號清單要一眼看出是兩塊：只用底色 */
.dlb-makers { flex: 0 0 226px; display: flex; flex-direction: column; gap: 8px; padding: 10px; border-radius: 8px;
  background: rgba(127, 127, 127, .07); }
.dlb-list { overflow-y: auto; max-height: 540px; }
.dlb-list button { display: flex; justify-content: space-between; gap: 8px; width: 100%; padding: 6px 8px; border: 0; border-radius: 4px;
  background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.dlb-list button:hover { background: rgba(127, 127, 127, .12); }
.dlb-list button.on { background: rgba(24, 160, 88, .16); font-weight: 600; }
.dlb-list small { opacity: .6; }
.dlb-notice { font-size: 12px; opacity: .65; }
.dlb-group { padding: 10px 8px 4px; font-size: 12px; opacity: .6; }
/* 上緣跟廠牌欄的內距一樣，兩邊的輸入格才會對齊 */
.dlb-main { flex: 1 1 0; min-width: 0; padding-top: 10px; display: flex; flex-direction: column; gap: 12px; }
.dlb-maker-select { display: none; width: 260px; }
.dlb-main :deep(.dlb-part), .dlb-main :deep(.dlb-side) { font-size: 12px; opacity: .65; }
/* 「正面」「背面」放在圖的左邊同一欄：背面沒有機架耳、比較窄，標題放在圖上方時兩邊的左緣會對不齊 */
.dlb-main :deep(.dlb-plates) { display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: center; gap: 10px 14px; max-width: 670px; }
.dlb-main :deep(.dlb-plates svg) { max-height: 170px; }
@media (max-width: 760px) { .dlb-makers { display: none; } .dlb-main { padding-top: 0; } .dlb-maker-select { display: block; } }
</style>
