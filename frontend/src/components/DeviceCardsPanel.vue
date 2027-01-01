<script setup lang="ts">
/** 裝置詳細資料的設備圖與擴充槽：有連到型號的裝置都畫正反面；型號有插槽的再列每一槽裝了什麼卡、用了哪些埠。 */
import { computed, h, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useMediaQuery } from "@vueuse/core";
import { NAlert, NButton, NCard, NDataTable, NIcon, NSelect, NSpace, NTag, NTooltip, NUpload, useMessage, type UploadFileInfo } from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { updateDevice } from "@/api/basic";
import { forgetCardFit, isDriveBay, listDeviceCards, type DeviceBay } from "@/api/deviceCards";
import { cachedDeviceModel, type DeviceModel } from "@/api/deviceModels";
import BoardPickerModal from "@/components/BoardPickerModal.vue";
import CardChangeModal, { type ChangeMode } from "@/components/CardChangeModal.vue";
import CardPickerModal from "@/components/CardPickerModal.vue";
import CardTitle from "@/components/CardTitle.vue";
import ModelFaceplate from "@/components/ModelFaceplate.vue";
import ModelPhoto from "@/components/ModelPhoto.vue";
import SlotTip from "@/components/SlotTip.vue";
import UprightPlate from "@/components/UprightPlate.vue";
import PlateExportButton from "@/components/PlateExportButton.vue";
import PlateStylePicker from "@/components/PlateStylePicker.vue";
import { useModelPhoto } from "@/composables/useModelPhoto";
import { useTablePagination } from "@/composables/useTablePagination";
import { autoSort } from "@/composables/useTableSort";
import { layoutOptions } from "@/composables/layoutLabel";
import { isTall, isUpright, layoutsOf } from "@/faceplate";
import { locateSlots } from "@/faceplate/locate";
import { usePlateStyle } from "@/composables/usePlateStyle";
import { DeleteIcon, EditIcon, ExpansionCardIcon, EyeIcon, EyeOffIcon, LinkIcon, MoveIcon, PlusIcon, RefreshIcon, ReplaceIcon, UndoIcon, UploadIcon } from "@/icons";

const props = defineProps<{ deviceId: string; /** 匯出檔的標題與檔名 */ name?: string; modelId?: string | null; admin: boolean; frontLayout?: string | null; rearLayout?: string | null; bezelSet?: boolean | null }>();
const emit = defineEmits<{ (e: "changed"): void }>();
const { t } = useI18n();
const msg = useMessage();
const pg = useTablePagination();
const plates = ref<HTMLElement | null>(null);
const { plateStyle, bezelShown, toggleBezel } = usePlateStyle();
/** 這一台有裝前蓋板才有得拆；拆下或裝上只換畫面，跟機櫃圖上單獨切換這一台是同一個狀態 */
const hasCover = ref(false), covered = computed(() => bezelShown(props.deviceId));
/** 手機：連接埠與按鈕併進卡片那一欄，不必左右捲動 */
const narrow = useMediaQuery("(max-width: 720px)");
const bays = ref<DeviceBay[]>([]), loading = ref(false), model = ref<DeviceModel | null>(null);
let seq = 0;
async function refresh() {
  const mine = ++seq;
  loading.value = true;
  try {
    const r = await listDeviceCards(props.deviceId), m = r.device_model_id ? await cachedDeviceModel(r.device_model_id) : null;
    if (mine === seq) { bays.value = r.bays.map((b) => (b.kind === "mb" ? { ...b, label: t("cards.board") } : b)).sort((a, b) => +(b.kind === "mb") - +(a.kind === "mb")); model.value = m; }
  } catch (e) { if (mine === seq) msg.error(apiErrMsg(e)); }
  finally { if (mine === seq) loading.value = false; }
}
watch(() => [props.deviceId, props.modelId], (_n, o) => { if (o && o[0] !== props.deviceId) bays.value = []; void refresh(); }, { immediate: true });
function done() { forgetCardFit(); void refresh(); emit("changed"); }

/** 這一台的硬碟配置（同一型號有 24×2.5 吋、12×3.5 吋等好幾種）：選了就存，圖立刻換 */
type Side = "front" | "rear";
const SIDES: Side[] = ["front", "rear"];
/** 直立裝的長條 PDU：立起來看 */
const upright = computed(() => !!model.value && isUpright(model.value) && !model.value.has_front_image && !model.value.has_rear_image);
const beside = computed(() => !!model.value && isTall(model.value));   // 高的設備正反面左右並排
const layout = ref<Record<Side, string>>({ front: "", rear: "" }), saving = ref(false);
watch(() => [props.frontLayout, props.rearLayout], ([f, r]) => { layout.value = { front: f ?? "", rear: r ?? "" }; }, { immediate: true });
const choices = computed(() => ({ front: model.value ? layoutOptions(layoutsOf(model.value, "front"), t) : [], rear: model.value ? layoutOptions(layoutsOf(model.value, "rear"), t) : [] }));
async function setLayout(side: Side, v: string) {
  const had = layout.value;
  layout.value = { ...had, [side]: v }; saving.value = true;
  try { await updateDevice(props.deviceId, { [`${side}_layout`]: v || null }); emit("changed"); }
  catch (e) { layout.value = had; msg.error(apiErrMsg(e)); }
  finally { saving.value = false; }
}
const cards = computed(() => bays.value.flatMap((b) => (b.card ? [{ id: b.card.id, bay_key: b.key, height: b.card.card.height, ports: b.card.card.ports, drives: b.card.card.drives, span: b.card.card.span, panel: b.card.card.panel }] : [])));
/** 這一槽現在是什麼：卡名、被哪個抽取架占著、或空的 */
const nowIn = (b: DeviceBay) => cardName(b) || (b.covered_by ? t("cards.covered", { card: b.covered_by }) : t("cards.empty"));
const usable = (b: DeviceBay) => !b.card && !b.covered_by;
const cardName = (b: DeviceBay) => (b.card ? `${b.card.card.manufacturer} ${b.card.card.model}`.trim() : "");
/** 圖上標得出位置的插槽在哪一面（圖上有畫、型號規格沒列的外接槽不算） */
const drawn = computed(() => (model.value && plateStyle.value !== "off" ? locateSlots({ ...model.value, layout: layout.value }).filter((s) => bays.value.some((b) => b.key === s.key)) : []));
const sideOf = (key: string) => drawn.value.find((s) => s.key === key)?.side ?? null;
/** 自己上傳了照片的那一面用照片，要點插槽的那一面用圖 */
const photo = (s: Side) => !!(s === "front" ? model.value?.has_front_image : model.value?.has_rear_image) && !drawn.value.some((x) => x.side === s);
const tips = computed(() => Object.fromEntries(bays.value.map((b) => [b.key, {
  text: `${b.label}: ${nowIn(b)}`,
  ports: Object.fromEntries((b.card?.ports ?? []).map((p) => [p.no, [p.name, ...p.cables.map((c) => c.far && `→ ${c.far}`)].filter(Boolean).join(" ")])),
}])));
/** 空槽在圖上也能點；清單有同樣的按鈕，圖太小點不準時用清單 */
const freeKeys = computed(() => (props.admin ? bays.value.filter(usable).map((b) => b.key) : []));
function pickKey(key: string) { const b = bays.value.find((x) => x.key === key); if (b) pick(b); }
/** 換成自己的照片，或換回畫的圖。圖跟著型號走，同型號的裝置會一起換；有插槽可以點的那一面不換 */
const photos = useModelPhoto(), photoBusy = ref<Side | null>(null);
const canPhoto = (s: Side) => props.admin && !!model.value && !drawn.value.some((x) => x.side === s);
async function setPhoto(s: Side, file: File | null | undefined) {
  if (!model.value || file === undefined) return;
  photoBusy.value = s;
  try { if (await photos.change(model.value.id, s, file)) { await refresh(); emit("changed"); } }
  catch (e) { msg.error(apiErrMsg(e)); }
  finally { photoBusy.value = null; }
}
const onPhoto = (s: Side, o: { file: UploadFileInfo }) => setPhoto(s, o.file.file);
/** 圖上標不出位置的插槽：畫成一排放在圖下面，一樣點得到 */
const loose = computed(() => (model.value && plateStyle.value !== "off" ? bays.value.filter((b) => !sideOf(b.key)) : []));
const hover = ref<string | null>(null);
/** 滑到圖上（或圖下面那一排）的插槽：旁邊彈出裝得下哪些卡 */
const tipAt = ref<DOMRect | null>(null), tipKey = ref<string | null>(null);
const tipBay = computed(() => bays.value.find((b) => b.key === tipKey.value) ?? null);
function onHover(key: string | null, at: DOMRect | null) { hover.value = key; tipKey.value = key; tipAt.value = at; }
const rectOf = (e: Event) => (e.currentTarget as Element).getBoundingClientRect();

const current = ref<DeviceBay | null>(null), showPick = ref(false), showBoard = ref(false), showChange = ref(false), mode = ref<ChangeMode>("move");
function pick(b: DeviceBay) { onHover(null, null); current.value = b; (b.kind === "mb" ? showBoard : showPick).value = true; }
function change(b: DeviceBay, m: ChangeMode) { current.value = b; mode.value = m; showChange.value = true; }
function act(icon: any, label: string, id: string, onClick: () => void, type?: any, disabled = false) {
  return h(NTooltip, null, { default: () => label, trigger: () => h(NButton, { size: "tiny", quaternary: true, type, disabled, "aria-label": label, "data-testid": id, onClick }, { icon: () => h(NIcon, null, () => h(icon)) }) });
}
const portTags = (b: DeviceBay) => h("div", { class: "dcp-ports" }, (b.card?.ports ?? []).map((p) => h(NTag, { size: "small", bordered: false, type: p.cables.length ? "success" : "default",
  title: p.cables.map((c) => [c.label, c.far && `→ ${c.far}`].filter(Boolean).join(" ")).join("\n") }, () => p.name)));
const actions = (b: DeviceBay) => (b.card
  ? h(NSpace, { size: 2, wrap: false, wrapItem: false }, () => [
      b.missing ? null : b.kind === "mb" ? act(EditIcon, t("cards.board_edit"), `card-replace-${b.key}`, () => pick(b), "success") : act(ReplaceIcon, t("cards.replace"), `card-replace-${b.key}`, () => pick(b)),
      b.kind === "mb" ? null : act(MoveIcon, t("cards.do_move"), `card-move-${b.key}`, () => change(b, "move")),
      isDriveBay(b.kind) ? null : act(LinkIcon, t("cards.do_map"), `card-map-${b.key}`, () => change(b, "map"), undefined, !b.card!.card.ports.length),
      b.kind === "mb" ? null : act(EditIcon, t("cards.do_edit"), `card-edit-${b.key}`, () => change(b, "edit"), "success"),
      act(DeleteIcon, t("cards.do_remove"), `card-remove-${b.key}`, () => change(b, "remove"), "error"),
    ])
  : b.covered_by ? null : h(NButton, { size: "tiny", type: "primary", ghost: true, "data-testid": `card-install-${b.key}`, onClick: () => pick(b) }, { icon: () => h(NIcon, null, () => h(PlusIcon)), default: () => t(b.kind === "mb" ? "cards.board_choose" : "cards.install") }));
const cols = computed(() => autoSort<DeviceBay>([
  { title: t("cards.col_slot"), key: "label", width: narrow.value ? 96 : 116, render: (b) => h("div", null, [h("b", null, b.label),
    h("div", { class: "dcp-tags" }, [b.height ? h(NTag, { size: "tiny", bordered: false }, () => t(`cards.h_${b.height}`)) : null, b.missing ? h(NTag, { size: "tiny", type: "warning", bordered: false }, () => t("cards.missing")) : null])]) },
  { title: t("cards.col_card"), key: "card", sortValue: (b) => cardName(b) || null, ...(narrow.value ? {} : { minWidth: 170 }), render: (b) => h("div", { class: "dcp-card" }, [
    b.card ? h("span", null, cardName(b)) : h("span", { class: "dcp-dim" }, nowIn(b)),
    b.card?.card.description ? h("small", { class: "dcp-desc", title: b.card.card.description }, b.card.card.description) : null,
    b.card?.serial ? h("small", null, `S/N ${b.card.serial}`) : null, b.card?.notes ? h("small", null, b.card.notes) : null,
    ...(narrow.value ? [b.card?.ports.length ? portTags(b) : null, props.admin ? h("div", null, [actions(b)]) : null] : [])]) },
  ...(narrow.value ? [] : [{ title: t("cards.col_ports"), key: "ports", minWidth: 150, sortValue: (b: DeviceBay) => b.card?.ports.length || null, render: (b: DeviceBay) => (b.card?.ports.length ? portTags(b) : h("span", { class: "dcp-dim" }, "—")) },
    ...(props.admin ? [{ title: t("common.actions"), key: "actions", width: 176, render: actions }] : [])]),
]));
const rowProps = (b: DeviceBay) => ({ "data-testid": `slot-${b.key}`, onMouseenter: () => { hover.value = b.key; }, onMouseleave: () => { hover.value = null; } });
defineExpose({ refresh });
</script>

<template>
  <n-card v-if="bays.length || (model && plateStyle !== 'off')" size="small" data-testid="device-cards">
    <template #header><CardTitle :icon="ExpansionCardIcon" :text="bays.length ? `${t('cards.title_plate')} (${cards.length} / ${bays.length})` : t('cards.plate')" /></template>
    <n-space align="center" justify="end" style="margin-bottom: 10px">
      <PlateStylePicker v-if="model" />
      <PlateExportButton v-if="model && plateStyle !== 'off'" size="small" :from="plates" :name="name" :model="`${model.manufacturer} ${model.model}`" />
      <n-button size="small" :loading="loading" @click="refresh"><template #icon><n-icon><RefreshIcon /></n-icon></template>{{ t("common.refresh") }}</n-button>
    </n-space>
    <div ref="plates" class="dcp-body" :class="{ narrow }">
    <UprightPlate v-if="model && upright && plateStyle !== 'off'" :model="model" :layout="layout" height="440px" />
    <div v-else-if="model && plateStyle !== 'off'" class="dcp-plates" :class="{ beside }">
    <div v-for="s in SIDES" :key="s" class="dcp-plate" :data-face="t(s === 'front' ? 'racks.face_front' : 'racks.face_rear')" :data-testid="`cards-plate-${s}`">
      <span>{{ t(s === "front" ? "racks.face_front" : "racks.face_rear") }}
        <n-select v-if="choices[s].length" size="tiny" class="dcp-layout" :value="layout[s]" :options="choices[s]" :disabled="!admin" :loading="saving" :consistent-menu-width="false"
                  :aria-label="t(s === 'front' ? 'devices.front_layout' : 'devices.rear_layout')" :data-testid="`cards-layout-${s}`" @update:value="(v: string) => setLayout(s, v)" />
        <n-button v-if="s === 'front' && hasCover && !photo(s)" size="tiny" :title="t('cards.cover_hint')" :aria-pressed="covered" data-testid="cards-bezel" @click="toggleBezel(deviceId)">
          <template #icon><n-icon><component :is="covered ? EyeOffIcon : EyeIcon" /></n-icon></template>{{ t(covered ? "cards.cover_off" : "cards.cover_on") }}
        </n-button>
        <n-upload v-if="canPhoto(s)" class="dcp-up" :show-file-list="false" :default-upload="false" accept="image/png,image/jpeg,image/webp" :data-testid="`cards-photo-${s}`" @change="onPhoto(s, $event)">
          <n-button size="tiny" :loading="photoBusy === s" :disabled="!!photoBusy" :title="t('cards.own_photo_hint')"><template #icon><n-icon><UploadIcon /></n-icon></template>{{ t("cards.own_photo") }}</n-button>
        </n-upload>
        <n-button v-if="canPhoto(s) && photo(s)" size="tiny" :disabled="!!photoBusy" :title="t('cards.own_photo_hint')" :data-testid="`cards-photo-reset-${s}`" @click="setPhoto(s, null)"><template #icon><n-icon><UndoIcon /></n-icon></template>{{ t("cards.own_photo_reset") }}</n-button>
      </span>
      <div v-if="photo(s)" class="dcp-photo"><ModelPhoto :model-id="model!.id" :side="s" :alt="`${model!.manufacturer} ${model!.model}`" :version="model!.updated_at" /></div>
      <div v-else><ModelFaceplate :model="model" :layout="layout" :side="s" :fit="beside ? ['420px', '320px'] : ['900px', '260px']" :cards="cards" :tips="tips" :active="hover" :clickable="freeKeys" popup :bezel-set="bezelSet" :bezel="covered" @bezel="(v: boolean) => { if (s === 'front') hasCover = v; }" @slot="pickKey" @hover="onHover" /></div>
    </div>
    <div v-if="loose.length" class="dcp-loose" data-testid="cards-loose">
      <span>{{ t("cards.loose") }}</span>
      <button v-for="b in loose" :key="b.key" type="button" :class="{ used: !!b.card, on: hover === b.key }" :disabled="!admin || !usable(b)"
              @click="pick(b)" @mouseenter="(e: MouseEvent) => onHover(b.key, rectOf(e))" @mouseleave="onHover(null, null)"><b>{{ b.label }}</b><small>{{ nowIn(b) }}</small></button>
    </div>
    </div>
      <div v-if="bays.length">
    <n-data-table :columns="cols" :data="bays" :row-key="(b: DeviceBay) => b.key" :row-props="rowProps" :loading="loading" size="small" :bordered="false" :pagination="pg" />
    <n-alert v-if="bays.some((b) => b.missing)" type="warning" style="margin-top: 10px">{{ t("cards.missing_hint") }}</n-alert>
      </div>
    </div>

    <SlotTip :bay="tipBay" :at="tipAt" :admin="admin" />
    <CardPickerModal v-model:show="showPick" :device-id="deviceId" :model="model" :bay="current" :cards="cards" :side="current ? sideOf(current.key) : null" @done="done" />
    <BoardPickerModal v-model:show="showBoard" :device-id="deviceId" :bay="current" @done="done" />
    <CardChangeModal v-model:show="showChange" :mode="mode" :device-id="deviceId" :bay="current" :bays="bays" @done="done" />
  </n-card>
</template>

<style scoped>
.dcp-loose { display: flex; flex-wrap: wrap; align-items: stretch; gap: 8px; width: 100%; }
.dcp-loose > span { width: 100%; font-size: 12px; opacity: .65; }
.dcp-loose button { display: flex; flex-direction: column; align-items: flex-start; gap: 2px; min-width: 120px; padding: 6px 12px; font: inherit; color: inherit; text-align: left; border: 1px dashed var(--n-border-color, #8a9096); border-radius: 6px; background: transparent; cursor: pointer; }
.dcp-loose button small { opacity: .65; }
.dcp-loose button.used { border-style: solid; }
.dcp-loose button:disabled { cursor: default; }
.dcp-loose button:not(:disabled):hover, .dcp-loose button.on { border-color: #18a058; }
:deep(.dcp-tags) { display: flex; flex-wrap: wrap; gap: 4px; }
:deep(.dcp-card) { display: grid; gap: 2px; justify-items: start; overflow-wrap: anywhere; }
:deep(.dcp-card .dcp-desc) { display: -webkit-box; -webkit-line-clamp: 1; -webkit-box-orient: vertical; overflow: hidden; }
:deep(.dcp-card small) { opacity: 0.65; font-size: 12px; white-space: pre-line; }
:deep(.dcp-ports) { display: flex; flex-wrap: wrap; gap: 4px; }
:deep(.dcp-dim) { opacity: 0.55; }
/* 圖在上、清單在下；手機上清單先，圖小到點不準 */
.dcp-body { display: flex; flex-direction: column; gap: 14px; }
.dcp-body > * { min-width: 0; }
.dcp-body.narrow { flex-direction: column-reverse; }
.dcp-plate > span { font-size: 12px; opacity: 0.8; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; min-height: 24px; margin-bottom: 4px; }
.dcp-photo :deep(img) { max-width: min(900px, 100%); max-height: 260px; }
.dcp-plates.beside .dcp-photo :deep(img) { max-height: 318px; }      /* 跟畫的圖一樣大 */
.dcp-up { width: auto; }
.dcp-layout { width: 240px; max-width: 100%; }
.dcp-plates { display: flex; flex-direction: column; gap: 14px; }
.dcp-plates.beside { flex-flow: row wrap; gap: 14px 40px; }
.dcp-plate { min-width: 0; }
.dcp-plate > div { overflow-x: auto; }
/* 圖要看得清插孔：手機上保持寬度、左右捲動 */
.dcp-plate :deep(.faceplate) { min-width: 640px; }
.dcp-plates.beside .dcp-plate { flex: 1 1 260px; max-width: 420px; display: flex; flex-direction: column; }
.dcp-plates.beside .dcp-plate > div { margin-top: auto; }          /* 高度不同時下緣對齊 */
.dcp-plates.beside :deep(.faceplate) { min-width: 0; }
</style>
