<script setup lang="ts">
/**
 * 共用裝置編輯／新增視窗（清單頁與裝置詳細資料頁都用，詳細資料頁可就地編輯不離頁）。
 * 含機櫃 U 位挑選器（半 U 感知）。自行載入 location / rack / customer / IP 清單。
 */
import { computed, ref, watch } from "vue";
import { RACK_SLOTS, WIDTH_PARTS, spanFor, slotFor, partsFor, posFor, usesLevels,
  deskRowText, isDesk, levelMm, rackDefaults, rackPickRows, rackRowIsTop, slotBoxPct, slotWhere } from "@/utils/rackSlots";
import { useI18n } from "vue-i18n";
import {
  NModal, NForm, NFormItem, NInput, NInputNumber, NInputGroup, NSelect, NSpace, NIcon,
  NButton, NCheckbox, NSpin, NTooltip, useMessage,
} from "naive-ui";
import {
  createDevice, updateDevice, type Device, type DeviceLifecycle, listLocations, listRacks, type Location, type Rack,
} from "@/api/basic";
import { getRackDiagram, type RackDiagram } from "@/api/racks";
import { alignOf, planStack, supportOf, type Size, type Spot, type StackAlign } from "@/utils/stacking";
import DeviceModelPicker, { type PickedModel } from "@/components/DeviceModelPicker.vue";
import { applyDeviceModel, cachedDeviceModel, libraryPlate, useLibraryModel } from "@/api/deviceModels";
import type { PlateModel } from "@/faceplate";
import { useAuthStore } from "@/stores/auth";
import JtDatePicker from "@/components/JtDatePicker.vue";
import { nextExpiry, LIFECYCLES } from "@/utils/deviceLifecycle";
import CustomFieldInputs from "@/components/CustomFieldInputs.vue";
import { resolveRackLocation } from "@/utils/rackLocation";
import { useIpOptions } from "@/composables/useIpOptions";
import { EditIcon, PlusIcon, SaveIcon, CancelIcon, RacksIcon } from "@/icons";
import { useCustomers } from "@/composables/useCustomers";
import { layoutOptions } from "@/composables/layoutLabel";
import { apiErrMsg } from "@/api/client";
import SideMountFields from "@/components/SideMountFields.vue";
import { hasSideChannel, type SideMount } from "@/utils/sideMount";

const props = defineProps<{ show: boolean; device: Device | null }>();
const emit = defineEmits<{ (e: "update:show", v: boolean): void; (e: "saved"): void }>();
// 自訂欄位：定義沒載到就不送（不清掉既有的值）
const cfRef = ref<InstanceType<typeof CustomFieldInputs> | null>(null);
function cfPart(): { custom_fields?: Record<string, unknown> } {
  const cf = cfRef.value?.payload();
  return cf === undefined ? {} : { custom_fields: cf };
}

const { t } = useI18n();
const msg = useMessage();
const { options: customerOptions, ensureLoaded: ensureCustomersLoaded } = useCustomers();

// ── 裝置型號：選了就補 U 數與廠牌型號，存檔後再加連接埠與電源 ──
const auth = useAuthStore();
const isAdmin = computed(() => !!auth.me?.is_admin);
const modelId = ref<string | null>(null);
const picked = ref<PickedModel | null>(null);
const addParts = ref(true);
/** 電源可抽換的型號：要建立幾個電源埠，預設是插槽數 */
const psuCount = ref<number | null>(null);
const hasParts = computed(() => !!picked.value && picked.value.ports + picked.value.power > 0);
function onPickModel(m: PickedModel | null) {
  const last = picked.value;
  picked.value = m;
  psuCount.value = m?.powerSlots ? m.power : null;
  modelId.value = m?.id ?? null;
  if (!m) return;
  // 空的才補；上一次從型號帶進來的可以換掉，自己打的不動
  const f = form.value;
  if (!f.vendor.trim() || f.vendor === last?.manufacturer) f.vendor = m.manufacturer;
  if (!f.model.trim() || f.model === last?.model) f.model = m.model;
  const units = m.u_height ? Math.max(1, Math.ceil(m.u_height)) : null;
  if (units && (f.u_size == null || (last && f.u_size === Math.max(1, Math.ceil(last.u_height))))) f.u_size = units;
  if (m.device_type && !props.device) f.type = m.device_type;
  if (!m.id && m.slug && !m.u_height) void libraryPlate(m.slug).then(suggestSide);
}
const detectFrom = computed(() => ({ device_id: props.device?.id, ip_id: form.value.primary_ip_id ?? undefined,
  vendor: form.value.vendor.trim() || undefined, model: form.value.model.trim() || undefined }));
const modelUnits = computed(() => (picked.value?.u_height ? Math.max(1, Math.ceil(picked.value.u_height)) : null));
const saving = ref(false);

const locations = ref<Location[]>([]);
const racks = ref<Rack[]>([]);

const form = ref<{
  name: string; fqdn: string; type: string; vendor: string; model: string; serial: string;
  description: string; location_id: string | null; rack_id: string | null;
  u_position: number | null; u_size: number | null;
  rack_face: "front" | "rear" | null; rack_slot: number; rack_slot_span: number; rack_ears: boolean; on_edge: boolean; front_bezel: boolean | null; front_layout: string; rear_layout: string; mgmt_address: string;
  customer_id: string | null; primary_ip_id: string | null;
  lifecycle: DeviceLifecycle; asset_tag: string;
  purchased_on: string | null; warranty_until: string | null; support_until: string | null; expires_on: string | null; replace_months: number | null;
}>({
  name: "", fqdn: "", type: "server", vendor: "", model: "", serial: "", description: "",
  location_id: null, rack_id: null, u_position: null, u_size: null, rack_face: null,
  rack_slot: 0, rack_slot_span: RACK_SLOTS, rack_ears: true, on_edge: false, front_bezel: null, front_layout: "", rear_layout: "", mgmt_address: "", customer_id: null, primary_ip_id: null, ...emptyAsset(),
});
function emptyAsset() {
  return { lifecycle: "active" as DeviceLifecycle, asset_tag: "", purchased_on: null, warranty_until: null, support_until: null, expires_on: null, replace_months: null };
}
/** 填了更換週期、還沒有到期日：從採購日（沒填就是今天）往後算 */
function fillExpiry(n: number | null) { if (n && !form.value.expires_on) form.value.expires_on = nextExpiry(n, form.value.purchased_on); }
const lifecycleOpts = computed(() => LIFECYCLES.map((v) => ({ label: t(`devices.life_${v}`), value: v })));

const typeOpts = ["server", "switch", "router", "firewall", "ap", "storage", "ipmi",
  "patch_panel", "pdu", "ups", "workstation", "other"]
  .map((v) => ({ label: t(`devices.type_${v}`), value: v }));
const rackFaceOpts = computed(() => [
  { label: t("devices.rack_face_front"), value: "front" },
  { label: t("devices.rack_face_rear"), value: "rear" },
]);
/** 所選機櫃是不是以「層」計 —— 表單標籤要跟著換，不然層架上會寫「U 位」。 */
const rackUsesLevels = computed(() =>
  usesLevels((racks.value.find((r) => r.id === form.value.rack_id) as any)?.kind));
/** 辦公桌：位置用選的（桌面、桌下），一台一定只佔一層 */
const onDesk = computed(() => isDesk((racks.value.find((r) => r.id === form.value.rack_id) as any)?.kind));
const deskOpts = computed(() => [2, 1].map((u) => ({ label: deskRowText(u, t), value: u })));
watch(onDesk, (on) => { if (on && (form.value.u_position ?? 0) > 2) form.value.u_position = null; });
/** 存著的位置不是整齊的幾分之一（照實際尺寸排的）：多一個「目前的位置」，不動它就原樣存回去 */
const keptH = ref<{ at: number; span: number } | null>(null), keptV = ref<{ at: number; span: number } | null>(null);
const kept = (at: number, span: number) => ((WIDTH_PARTS as readonly number[]).includes(RACK_SLOTS / span) && at % span === 0 ? null : { at, span });
const keptOpt = (k: { at: number; span: number } | null) => (k ? [{ label: t("devices.slot_kept", { n: Math.round((k.span / RACK_SLOTS) * 100) }), value: 0 }] : []);
const hBox = () => (widthParts.value === 0 && keptH.value ? keptH.value : { at: slotFor(widthParts.value, widthPos.value), span: spanFor(widthParts.value) });
const vBox = () => (heightParts.value === 0 && keptV.value ? keptV.value : { at: slotFor(heightParts.value, heightPos.value), span: spanFor(heightParts.value) });
const rackSideOpts = computed(() => [
  // 層架上「整 U」要寫成「整層」—— 同一組選項在兩種機架上用字不同
  { label: rackUsesLevels.value ? t("devices.rack_height_full") : t("devices.rack_width_full"),
    value: 1 },
  ...WIDTH_PARTS.filter((n) => n > 1).map((n) => ({ label: t("devices.rack_width_nth", { n }), value: n })), ...keptOpt(keptH.value),
]);
// 寬度／位置是介面用的暫存，送出時換算回 rack_slot / rack_slot_span（issue #31）
const widthParts = ref<number>(1);
const widthPos = ref<number>(1);
const widthPosOpts = computed(() => Array.from({ length: widthParts.value }, (_, i) => ({
  label: t("devices.rack_pos_nth", { n: i + 1 }), value: i + 1,
})));
// 層內的「佔高 + 第幾格」—— 與佔寬同一套換算（只是軸換成垂直）。層架一層放得下疊起來
// 的兩三台，而且不一定放滿；機櫃沒有這個概念，所以只在層架類顯示。
const heightParts = ref<number>(1);
const heightPos = ref<number>(1);
const rackHeightOpts = computed(() => [
  { label: t("devices.rack_height_full"), value: 1 },
  ...WIDTH_PARTS.filter((n) => n > 1).map((n) => ({ label: t("devices.rack_width_nth", { n }), value: n })), ...keptOpt(keptV.value),
]);
const heightPosOpts = computed(() => Array.from({ length: heightParts.value }, (_, i) => ({
  label: t("devices.rack_vpos_nth", { n: i + 1 }), value: i + 1,
})));
// 安裝方式：佔 U 位、直立裝在側邊走線空間（長條 PDU），或放在機櫃頂端
const mount = ref<"u" | "side" | "top">("u");
const side = ref<SideMount>(newSide());
function newSide(): SideMount { return { side_mount: "left", side_col: 0, side_u: 1, side_len: 40, side_flip: false, rack_face: "rear" }; }
const rackHeight = computed(() => racks.value.find((r) => r.id === form.value.rack_id)?.u_height);
const canSide = computed(() => !!form.value.rack_id && hasSideChannel((racks.value.find((r) => r.id === form.value.rack_id) as any)?.kind));
const onSide = computed(() => canSide.value && mount.value === "side");
/** 放在機櫃頂端：左右位置沿用橫向格位，沒有第幾 U */
const onTop = computed(() => canSide.value && mount.value === "top"), offU = computed(() => onSide.value || onTop.value);
const mountOpts = computed(() => [{ value: "u", label: t("devices.mount_u") }, { value: "side", label: t("devices.mount_side") }, { value: "top", label: t("devices.mount_top") }]);
/** 型號是直立裝的長條：帶入長度；還沒放位置的就先選直立 */
async function suggestSide(m: PlateModel | null) {
  if (!m) return;
  const f = await import("@/faceplate");
  if (!f.isUpright(m)) {      // 桌上型的沒有「幾 U」：放進機櫃時照實際高度算
    if (!m.u_height && form.value.u_size == null) { await f.loadPlates(m.manufacturer).catch(() => undefined); form.value.u_size ??= Math.max(1, Math.ceil(f.faceSizes(m).h / 44.45)); }
    return;
  }
  if (props.device?.side_mount && props.device.device_model_id === modelId.value) return;
  side.value = { ...side.value, side_len: f.uprightUnits(m) };
  if (form.value.u_position == null) mount.value = "side";
}
// 主要 IP：搜尋走後端，見 useIpOptions 的說明（GitHub issue #27）
const { options: ipOptions, loading: ipLoading, search: searchIps,
        onSearch: onIpSearch, ensure: ensureIp } = useIpOptions();
const locationOpts = computed(() => locations.value.map((l) => ({ label: l.name, value: l.id })));
const filteredRackOpts = computed(() => {
  const all = racks.value.map((r) => ({
    label: r.location_id
      ? `${locations.value.find((l) => l.id === r.location_id)?.name ?? "?"} / ${r.name}`
      : r.name,
    value: r.id, location_id: r.location_id,
  }));
  if (!form.value.location_id) return all;
  return all.filter((r) => r.location_id === form.value.location_id);
});

async function loadLists() {
  try {
    const [l, rk] = await Promise.all([listLocations(), listRacks()]);
    locations.value = l.items; racks.value = rk.items;
  } catch { /* silent */ }
  if (!ipOptions.value.length) await searchIps();
  await ensureIp(form.value.primary_ip_id);
  void ensureCustomersLoaded();
}

/** 型號有畫前蓋板才問有沒有裝；設備圖的描述檔很大，要用到時才載入 */
const bezel = ref<{ included: boolean } | null>(null), layouts = ref<{ side: "front" | "rear"; options: { value: string; label: string }[] }[]>([]);
watch([modelId, () => props.show], async ([id, show]) => {
  bezel.value = null; layouts.value = []; desktop.value = false;
  if (!id || !show) return;
  const [m, f] = await Promise.all([cachedDeviceModel(id), import("@/faceplate")]);
  if (!m || modelId.value !== id) return;
  bezel.value = f.bezelOf(m); desktop.value = !m.u_height && !f.isUpright(m);
  void suggestSide(m);
  layouts.value = (["front", "rear"] as const).map((side) => ({ side, options: layoutOptions(f.layoutsOf(m, side), t) })).filter((x) => x.options.length);
  // 換了型號：這個型號沒有的配置就回到預設，畫面上選的才等於存進去的
  for (const side of ["front", "rear"] as const) if (!f.layoutsOf(m, side).slice(1).some((x) => x.key === form.value[`${side}_layout`])) form.value[`${side}_layout`] = "";
});
/** 桌上型設備才問要不要立起來擺 */
const desktop = ref(false);
const bezelChoice = computed({
  get: () => (form.value.front_bezel === null ? "model" : form.value.front_bezel ? "yes" : "no"),
  set: (v: string) => { form.value.front_bezel = v === "model" ? null : v === "yes"; },
});
const bezelOpts = computed(() => [
  { value: "model", label: t("devices.front_bezel_default", { s: t(bezel.value?.included ? "devices.front_bezel_yes" : "devices.front_bezel_no") }) },
  { value: "yes", label: t("devices.front_bezel_yes") }, { value: "no", label: t("devices.front_bezel_no") },
]);

function fillForm(d: Device | null) {
  if (d) {
    form.value = {
      name: d.name, fqdn: d.fqdn ?? "", type: d.type, vendor: d.vendor ?? "", model: d.model ?? "",
      serial: d.serial ?? "", description: d.description ?? "",
      location_id: d.location_id, rack_id: d.rack_id, u_position: d.u_position, u_size: d.u_size,
      rack_face: (d as any).rack_face ?? null,
      rack_slot: (d as any).rack_slot ?? 0,
      rack_slot_span: (d as any).rack_slot_span ?? RACK_SLOTS, rack_ears: d.rack_ears ?? true, on_edge: !!d.on_edge, front_bezel: d.front_bezel ?? null, front_layout: d.front_layout ?? "", rear_layout: d.rear_layout ?? "", mgmt_address: d.mgmt_address ?? "",
      customer_id: d.customer_id ?? null, primary_ip_id: (d as any).primary_ip_id ?? null,
      lifecycle: d.lifecycle ?? "active", asset_tag: d.asset_tag ?? "", purchased_on: d.purchased_on ?? null,
      warranty_until: d.warranty_until ?? null, support_until: d.support_until ?? null, expires_on: d.expires_on ?? null, replace_months: d.replace_months ?? null,
    };
    // 既有資料還原成介面上的「寬度 + 第幾格」
    keptH.value = d.rack_id ? kept(d.rack_slot ?? 0, d.rack_slot_span ?? RACK_SLOTS) : null;
    keptV.value = d.rack_id ? kept(d.rack_vslot ?? 0, d.rack_vslot_span ?? RACK_SLOTS) : null;
    widthParts.value = keptH.value ? 0 : partsFor((d as any).rack_slot_span);
    if (!keptH.value) widthPos.value = posFor((d as any).rack_slot, widthParts.value);
    heightParts.value = keptV.value ? 0 : partsFor((d as any).rack_vslot_span);
    if (!keptV.value) heightPos.value = posFor((d as any).rack_vslot, heightParts.value);
    mount.value = d.side_mount === "top" ? "top" : d.side_mount ? "side" : "u";
    side.value = d.side_mount && d.side_mount !== "top" ? { side_mount: d.side_mount, side_col: d.side_col ?? 0, side_u: d.side_u ?? 1, side_len: d.side_len ?? 1, side_flip: !!d.side_flip, rack_face: d.rack_face ?? "rear" } : newSide();
  } else {
    mount.value = "u"; side.value = newSide(); keptH.value = keptV.value = null;
    form.value = {
      name: "", fqdn: "", type: "server", vendor: "", model: "", serial: "", description: "",
      location_id: null, rack_id: null, u_position: null, u_size: null, rack_face: null,
      rack_slot: 0, rack_slot_span: RACK_SLOTS, rack_ears: true, on_edge: false, front_bezel: null, front_layout: "", rear_layout: "", mgmt_address: "", customer_id: null, primary_ip_id: null, ...emptyAsset(),
    };
  }
}

watch(() => props.show, (v) => {
  if (!v) return;
  fillForm(props.device);
  picked.value = null;
  addParts.value = true;
  modelId.value = props.device?.device_model_id ?? null;
  uPickerDiagram.value = null;
  void loadLists();
});

function onLocationChange() {
  const ok = racks.value.find((r) => r.id === form.value.rack_id)?.location_id === form.value.location_id;
  if (!ok) { form.value.rack_id = null; uPickerDiagram.value = null; }
}
function onRackChange(rackId: string | null) {
  uPickerDiagram.value = null;
  // 選了機櫃就把地點帶出來 —— 機櫃本來就屬於某個地點，不該再要求使用者選一次。
  // 反過來要求「先選地點」只是把一個查得到的答案丟回去問人。
  const rack = racks.value.find((r) => r.id === rackId);
  if (rack?.location_id) form.value.location_id = rack.location_id;
}

// ── 機櫃 U 位挑選器（半 U 感知）──
const showUPicker = ref(false);
const uPickerDiagram = ref<RackDiagram | null>(null);
const uPickerLoading = ref(false);
/** 每個 U 的逐格占用：slots[i] = 佔住第 i 格的裝置名稱（null = 空）。 */
/**
 * 每一列上已經有誰，連**佔哪一塊**一起記（橫向 h、層內垂直 v 兩個區間）。
 *
 * 以前只記橫向、而且是逐格塗名字：層架上「只佔下半層」的裝置會被當成整層都滿，
 * 結果同一層想再放一台就選不到那一列。判斷改成二維區間相交，與後端的重疊規則一致。
 */
interface Occupant { name: string; h0: number; h1: number; v0: number; v1: number }
const uHalf = computed<Record<number, Occupant[]>>(() => {
  const m: Record<number, Occupant[]> = {};
  for (const d of uPickerDiagram.value?.devices ?? []) {
    if (props.device && d.device_id === props.device.id) continue;
    const h0 = Number((d as any).rack_slot ?? 0);
    const h1 = h0 + Number((d as any).rack_slot_span ?? RACK_SLOTS);
    const v0 = Number((d as any).rack_vslot ?? 0);
    const v1 = v0 + Number((d as any).rack_vslot_span ?? RACK_SLOTS);
    for (let u = d.u_position; u < d.u_position + d.u_size; u++)
      (m[u] ??= []).push({ name: d.name, h0, h1, v0, v1 });
  }
  // 預留的 U 位也不能選（只擋這台要放的那一面）
  for (const r of uPickerDiagram.value?.reservations ?? []) {
    if (r.rack_face && r.rack_face !== (form.value.rack_face ?? "front")) continue;
    for (let u = r.u_position; u < r.u_position + r.u_size; u++)
      (m[u] ??= []).push({ name: t("rack_space.reserved_label", { name: r.name }), h0: 0, h1: RACK_SLOTS, v0: 0, v1: RACK_SLOTS });
  }
  return m;
});
/** 這台「將要佔的那一塊」——橫向依佔寬、垂直依佔高（機櫃沒有佔高＝整格）。 */
function wantBox() {
  const h = hBox(), v = rackUsesLevels.value ? vBox() : { at: 0, span: RACK_SLOTS };
  return { h0: h.at, h1: h.at + h.span, v0: v.at, v1: v.at + v.span };
}
function uPickable(u: number): boolean {
  const occ = uHalf.value[u];
  if (!occ || !occ.length) return true;
  const w = wantBox();
  // 兩個方向都相交才算撞到 —— 並排或上下疊都是合法的
  return !occ.some((o) => w.h0 < o.h1 && o.h0 < w.h1 && w.v0 < o.v1 && o.v0 < w.v1);
}
/** 小地圖上的一塊；百分比換算與「垂直由下往上」都交給 slotBoxPct，兩支表單共用同一份。 */
function blkStyle(o: { h0: number; h1: number; v0: number; v1: number }): Record<string, string> {
  const b = slotBoxPct(o);
  return { left: `${b.left}%`, width: `${b.width}%`, bottom: `${b.bottom}%`, height: `${b.height}%` };
}
/** 「nas2（右半）」—— 只列名字的話，同一層放兩台就分不出誰在左誰在右。 */
function occupantText(o: Occupant): string {
  const where = slotWhere(o).map((d) => {
    if (d.parts === 2) {
      return d.axis === "h" ? t(d.pos === 1 ? "devices.pos_left" : "devices.pos_right")
                            : t(d.pos === 1 ? "devices.pos_lower" : "devices.pos_upper");
    }
    return t(d.axis === "h" ? "devices.pos_of_h" : "devices.pos_of_v",
             { n: d.parts, k: d.pos });
  });
  return where.length ? t("devices.occupant_at", { name: o.name, where: where.join("·") }) : o.name;
}
function uCellText(u: number): string {
  const occ = uHalf.value[u];
  if (!occ || !occ.length) return t("devices.u_free");
  // 由左而右、同一格由上而下 —— 照畫面上的順序唸，才對得起來
  const ordered = occ.slice().sort((a, b) => a.h0 - b.h0 || b.v0 - a.v0);
  return Array.from(new Set(ordered.map(occupantText))).join("、");
}
const uRows = computed(() => rackPickRows(uPickerDiagram.value as any));
/** 列首的字：開放頂多出來的那一列標「頂」，其餘標層號／U 號。 */
function uRowLabel(u: number): string {
  return rackRowIsTop(uPickerDiagram.value as any, u) ? t("racks.level_top") : isDesk(uPickerDiagram.value?.kind) ? deskRowText(u, t) : String(u);
}
async function openUPicker() {
  if (!form.value.rack_id) return;
  uPickerLoading.value = true;
  showUPicker.value = true;
  try { uPickerDiagram.value = await getRackDiagram(form.value.rack_id); }
  catch (e) { msg.error(apiErrMsg(e)); }
  finally { uPickerLoading.value = false; }
}
function pickU(u: number) {
  form.value.u_position = u;
  if (!form.value.u_size) form.value.u_size = 1;
  showUPicker.value = false;
}

// ── 層架：同一層上下疊放 ──
const stackOn = ref<string | null>(null), stackAlign = ref<StackAlign | null>("center"), stackWas = ref<{ on: string | null; align: StackAlign | null; u: number | null; model: string | null } | null>(null);
const alignOpts = computed(() => (["left", "center", "right"] as const).map((v) => ({ label: t(`devices.stack_${v}`), value: v })));
const spotOf = (d: RackDiagram["devices"][number]): Spot => ({ id: d.device_id, name: d.name, h0: d.rack_slot ?? 0, h1: (d.rack_slot ?? 0) + (d.rack_slot_span ?? RACK_SLOTS), v0: d.rack_vslot ?? 0, v1: (d.rack_vslot ?? 0) + (d.rack_vslot_span ?? RACK_SLOTS) });
/** 同一層、同一面的其他裝置 */
const levelMates = computed(() => (!rackUsesLevels.value || form.value.u_position == null ? [] : (uPickerDiagram.value?.devices ?? []).filter((d) => d.device_id !== props.device?.id && (d.rack_face ?? "front") === (form.value.rack_face ?? "front")
  && d.u_position <= form.value.u_position! && d.u_position + d.u_size > form.value.u_position!)));
const stackOpts = computed(() => [{ label: t("devices.stack_none"), value: "" }, ...levelMates.value.map((d) => ({ label: t("devices.stack_on", { name: d.name }), value: d.device_id }))]);
const stackPick = computed({ get: () => stackOn.value ?? "", set: (v: string) => { stackOn.value = v || null; stackAlign.value = "center"; if (!v && keptV.value) keptV.value = { ...keptV.value, at: 0 }; } });
watch(levelMates, (l) => { if (stackOn.value && !l.some((d) => d.device_id === stackOn.value)) stackOn.value = null; });
watch([() => props.show, () => form.value.rack_id, rackUsesLevels], async ([show, rack, levels]) => {
  if (!show || !rack || !levels) { stackOn.value = null; stackWas.value = null; return; }
  const dia = uPickerDiagram.value?.rack_id === rack ? uPickerDiagram.value : await getRackDiagram(rack).catch(() => null);
  if (!dia || form.value.rack_id !== rack || !props.show) return;
  uPickerDiagram.value = dia;
  const me = dia.devices.find((d) => d.device_id === props.device?.id);
  if (!me || me.u_position !== form.value.u_position) return;
  const under = supportOf(spotOf(me), levelMates.value.map(spotOf));
  stackOn.value = under?.id ?? null; stackAlign.value = under ? alignOf(spotOf(me), under) : "center";
  stackWas.value = { on: stackOn.value, align: stackAlign.value, u: me.u_position, model: modelId.value };
});
/** 型號畫得出來才知道實際尺寸；機架式的有沒有機架耳、桌上型的有沒有立起來都算進去 */
async function sizeOf(id: string | null | undefined, ears: boolean, edge: boolean): Promise<Size | null> {
  const [m, f] = id ? await Promise.all([cachedDeviceModel(id), import("@/faceplate")]) : [null, null];
  if (!m || !f) return null;
  await f.loadPlates(m.manufacturer).catch(() => undefined);
  const { w, h } = f.faceSizes(m), wide = m.u_height && !ears ? w - 43 : w;
  return edge ? { w: h, h: wide } : { w: wide, h };
}
/** 疊放的位置：沒改過就原樣留著，改了才重算。放不下會說明並停下來 */
async function stackBox(): Promise<Partial<Record<"rack_slot" | "rack_slot_span" | "rack_vslot" | "rack_vslot_span", number>> | null> {
  const below = levelMates.value.find((d) => d.device_id === stackOn.value), was = stackWas.value;
  if (!rackUsesLevels.value || !below || (was && was.on === stackOn.value && was.align === stackAlign.value && was.u === form.value.u_position && was.model === modelId.value)) return {};
  const rack = racks.value.find((r) => r.id === form.value.rack_id) as any, d = rackDefaults(rack?.kind), u = form.value.u_position!;
  const level: Size = { w: rack?.width_mm || d.width, h: levelMm(rack, u) };
  const plan = planStack({ id: props.device?.id ?? "", below: spotOf(below), others: levelMates.value.map(spotOf), level, span: hBox().span, vspan: vBox().span, open: onDesk.value ? u > 1 : u > (rack?.u_height ?? u), align: stackAlign.value ?? "center",
    size: await sizeOf(modelId.value, form.value.rack_ears, form.value.on_edge), belowSize: await sizeOf(below.photo?.id, below.rack_ears !== false, !!below.on_edge) });
  if (!plan.ok) { msg.error(t(plan.reason === "tall" ? "devices.stack_too_tall" : "devices.stack_no_room", { name: below.name, n: plan.free }), { duration: 8000, closable: true }); return null; }
  if (plan.belowSpan != null) await updateDevice(below.device_id, { rack_vslot_span: plan.belowSpan });
  return { rack_slot: plan.slot, rack_slot_span: plan.span, rack_vslot: plan.vslot, rack_vslot_span: plan.vspan };
}

async function submit() {
  if (!form.value.name.trim()) { msg.error(t("devices.error_name_required")); return; }
  // 機櫃本身就掛在地點上 —— 能推的就別叫使用者再講一次（見 utils/rackLocation）
  const loc = resolveRackLocation(form.value.rack_id, form.value.location_id, racks.value);
  if (!loc.ok) { msg.error(t("devices.error_location_mismatch")); return; }
  form.value.location_id = loc.location_id;
  saving.value = true;
  try {
    // 型號庫裡還沒選用過的型號：先加進站台
    if (picked.value && !picked.value.id && picked.value.slug) {
      const m = await useLibraryModel(picked.value.slug);
      picked.value = { ...picked.value, id: m.id };
      modelId.value = m.id;
    }
    const stacked = await stackBox();
    if (!stacked) return;
    const h = hBox(), v = vBox(), levels = form.value.rack_id && rackUsesLevels.value;
    const payload = {
      name: form.value.name, fqdn: form.value.fqdn || null, type: form.value.type,
      vendor: form.value.vendor?.trim() || null, model: form.value.model?.trim() || null,
      serial: form.value.serial?.trim() || null, description: form.value.description ?? "",
      location_id: form.value.location_id, rack_id: form.value.rack_id,
      ...(onSide.value ? { ...side.value, u_position: null } : onTop.value ? { side_mount: "top" as const, u_position: null, rack_face: form.value.rack_face ?? "front" } : { side_mount: null, u_position: form.value.u_position, rack_face: form.value.rack_id ? form.value.rack_face : null }),
      u_size: onDesk.value ? 1 : form.value.u_size,
      rack_slot: form.value.rack_id ? h.at : 0,
      rack_slot_span: form.value.rack_id ? h.span : RACK_SLOTS, rack_ears: form.value.rack_ears, on_edge: form.value.on_edge && !offU.value, front_bezel: form.value.front_bezel,
      front_layout: form.value.front_layout || null, rear_layout: form.value.rear_layout || null, mgmt_address: form.value.mgmt_address.trim() || null,
      // 層架才有層內位置；機櫃一律整層佔滿，與改版前行為相同
      rack_vslot: levels ? v.at : 0,
      rack_vslot_span: levels ? v.span : RACK_SLOTS,
      ...stacked,
      customer_id: form.value.customer_id, primary_ip_id: form.value.primary_ip_id, device_model_id: modelId.value,
      lifecycle: form.value.lifecycle, asset_tag: form.value.asset_tag.trim() || null, purchased_on: form.value.purchased_on,
      warranty_until: form.value.warranty_until, support_until: form.value.support_until, expires_on: form.value.expires_on, replace_months: form.value.replace_months,
      ...cfPart(),
    };
    const dev = props.device ? await updateDevice(props.device.id, payload) : await createDevice(payload);
    if (picked.value && modelId.value && hasParts.value && addParts.value && isAdmin.value) {
      try {
        const plan = await applyDeviceModel(dev.id, { device_model_id: modelId.value, set_u: false, set_names: false,
          ...(picked.value.powerSlots && psuCount.value != null ? { power_count: psuCount.value } : {}) });
        if (plan.ports.length || plan.power.length) msg.success(t("device_models.parts_added", { p: plan.ports.length, w: plan.power.length }));
        else if (plan.network_ports_skipped || plan.power_skipped) msg.info(t("device_models.parts_kept"));
      } catch (e) {
        // 裝置已經存好了，只有連接埠沒加上：講清楚，不要讓人以為整筆失敗又存一次
        msg.warning(t("device_models.parts_failed", { e: apiErrMsg(e) }), { duration: 10000, closable: true });
      }
    }
    emit("saved");
    emit("update:show", false);
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { saving.value = false; }
}
</script>

<template>
  <n-modal :show="show" preset="card" style="width: 540px" @update:show="(v) => emit('update:show', v)">
    <template #header>
      <n-space align="center">
        <n-icon :size="20"><component :is="device ? EditIcon : PlusIcon" /></n-icon>
        <span>{{ device ? t("common.edit") : t("common.create") }}</span>
      </n-space>
    </template>
    <n-form label-placement="top">
      <n-form-item :label="t('common.name')"><n-input v-model:value="form.name" /></n-form-item>
      <n-form-item label="FQDN"><n-input v-model:value="form.fqdn" placeholder="sw1.dc.example.com" /></n-form-item>
      <n-form-item :label="t('devices.type')"
                   :feedback="form.type === 'workstation' ? t('devices.type_workstation_hint') : undefined">
        <n-select v-model:value="form.type" :options="typeOpts" />
      </n-form-item>
      <n-form-item :label="t('device_models.pick')">
        <DeviceModelPicker :model-id="modelId" :detect-from="detectFrom" @pick="onPickModel" />
        <template v-if="picked" #feedback>
          <div class="dev-model" data-testid="device-model-summary">
            <span>{{ t("device_models.summary", { u: picked.u_height, p: picked.ports, w: picked.power }) }}{{ picked.weight_kg ? t("device_models.summary_kg", { kg: picked.weight_kg }) : "" }}</span>
            <span v-if="modelUnits && form.u_size && form.u_size !== modelUnits" class="dev-model__warn">{{ t("device_models.u_differs", { now: form.u_size, n: modelUnits }) }}</span>
            <n-checkbox v-if="hasParts && isAdmin" v-model:checked="addParts" size="small" data-testid="device-model-parts">{{ t("device_models.add_parts") }}</n-checkbox>
            <span v-if="hasParts && isAdmin && picked.powerSlots" class="dev-model__psu">
              {{ t("device_models.psu_count") }}
              <n-input-number v-model:value="psuCount" size="tiny" :min="0" :max="picked.power" :disabled="!addParts" style="width: 84px" data-testid="device-model-psu" />
              <span class="dev-model__dim">{{ t("device_models.psu_count_hint", { n: picked.power }) }}</span>
            </span>
            <span v-else-if="hasParts">{{ t("device_models.parts_admin_only") }}</span>
          </div>
        </template>
      </n-form-item>
      <n-space>
        <n-form-item :label="t('devices.vendor')" style="min-width: 220px">
          <n-input v-model:value="form.vendor" placeholder="Cisco / Juniper / Dell …" />
        </n-form-item>
        <n-form-item :label="t('devices.model')" style="min-width: 220px">
          <n-input v-model:value="form.model" placeholder="Catalyst 9300-48P …" />
        </n-form-item>
      </n-space>
      <n-form-item :label="t('devices.serial')"><n-input v-model:value="form.serial" /></n-form-item>
      <n-form-item :label="t('devices.primary_ip')">
        <n-select v-model:value="form.primary_ip_id" :options="ipOptions" filterable clearable
                  remote :loading="ipLoading" @search="onIpSearch"
                  :placeholder="t('common.not_specified')" />
      </n-form-item>
      <n-form-item :label="t('devices.mgmt_address')" :feedback="t('devices.mgmt_hint')">
        <n-input v-model:value="form.mgmt_address" :maxlength="255" :placeholder="t('devices.mgmt_ph')" data-testid="device-mgmt-address" />
      </n-form-item>

      <h4 style="margin: 8px 0 4px 0">{{ t("devices.placement_section") }}</h4>
      <div class="dev-row">
        <n-form-item :label="t('devices.location')">
          <n-select v-model:value="form.location_id" :options="locationOpts" filterable clearable
                    :placeholder="t('devices.location_placeholder')" @update:value="onLocationChange" style="width: 100%" />
        </n-form-item>
        <n-form-item :label="t('devices.rack')">
          <n-select v-model:value="form.rack_id" :options="filteredRackOpts" filterable clearable
                    :placeholder="t('devices.rack_placeholder')"
                    style="width: 100%" @update:value="onRackChange" />
        </n-form-item>
      </div>
      <n-form-item v-if="canSide" :label="t('devices.mount_mode')">
        <n-select v-model:value="mount" :options="mountOpts" data-testid="device-mount" />
      </n-form-item>
      <SideMountFields v-if="onSide" v-model:value="side" :rack-height="rackHeight" />
      <p v-if="onTop" class="dev-hint" data-testid="device-top-hint">{{ t("devices.top_hint") }}</p>
      <div v-if="!offU" class="dev-row">
        <n-form-item :label="rackUsesLevels ? t('devices.level_position') : t('devices.u_position')">
          <n-input-group>
            <n-select v-if="onDesk" v-model:value="form.u_position" :options="deskOpts" clearable style="flex: 1" data-testid="device-desk-position" />
            <n-input-number v-else v-model:value="form.u_position" :min="1" :max="99" clearable
                            :disabled="!form.rack_id" style="flex: 1" />
            <n-button :disabled="!form.rack_id" @click="openUPicker"
                      :title="rackUsesLevels ? t('devices.pick_level') : t('devices.pick_u')">
              <template #icon><n-icon><RacksIcon /></n-icon></template>
            </n-button>
          </n-input-group>
        </n-form-item>
        <n-form-item v-if="!onDesk" :label="rackUsesLevels ? t('devices.level_size') : t('devices.u_size')">
          <n-input-number v-model:value="form.u_size" :min="1" :max="99" clearable
                          :disabled="!form.rack_id" style="width: 100%" />
        </n-form-item>
      </div>
      <div v-if="rackUsesLevels && !onSide && (levelMates.length || stackOn)" class="dev-row">
        <n-form-item :label="t('devices.stack')" style="flex: 2 1 0; min-width: 0">
          <n-select v-model:value="stackPick" :options="stackOpts" :consistent-menu-width="false" data-testid="device-stack" />
        </n-form-item>
        <n-form-item v-if="stackOn" :label="t('devices.stack_align')" style="flex: 1 1 0; min-width: 0">
          <n-select v-model:value="stackAlign" :options="alignOpts" :placeholder="t('devices.stack_keep')" data-testid="device-stack-align" />
        </n-form-item>
      </div>
      <div class="dev-row">
        <n-form-item v-if="!onSide" :label="t('devices.rack_face')">
          <n-select v-model:value="form.rack_face" :options="rackFaceOpts" clearable
                    :disabled="!form.rack_id" :placeholder="t('devices.rack_face_front')" style="width: 100%" />
        </n-form-item>
        <n-form-item v-if="!onSide && !stackOn" class="slot-col" :label="t('devices.rack_width')">
          <!-- 固定 120px 兩個併排會超出欄寬而換行：改成等分並允許縮，一列放得下 -->
          <div class="slot-pair">
            <n-select v-model:value="widthParts" :options="rackSideOpts" :disabled="!form.rack_id"
                      :consistent-menu-width="false" @update:value="widthPos = 1" />
            <n-select v-if="widthParts > 1" v-model:value="widthPos" :options="widthPosOpts"
                      :disabled="!form.rack_id" :consistent-menu-width="false" />
          </div>
        </n-form-item>
        <n-form-item v-if="form.rack_id && !rackUsesLevels && !offU" :label="t('devices.rack_ears_label')">
          <n-tooltip :style="{ maxWidth: '340px' }">
            <template #trigger>
              <n-checkbox v-model:checked="form.rack_ears" data-testid="device-rack-ears">{{ t("devices.rack_ears") }}</n-checkbox>
            </template>
            {{ t("devices.rack_ears_hint") }}
          </n-tooltip>
        </n-form-item>
        <n-form-item v-if="form.rack_id && !offU && (desktop || form.on_edge)" :label="t('devices.on_edge_label')">
          <n-checkbox v-model:checked="form.on_edge" data-testid="device-on-edge">{{ t("devices.on_edge") }}</n-checkbox>
        </n-form-item>
        <n-form-item v-if="form.rack_id && !rackUsesLevels && bezel" :label="t('devices.front_bezel')">
          <n-select v-model:value="bezelChoice" :options="bezelOpts" :consistent-menu-width="false" data-testid="device-front-bezel" />
        </n-form-item>
        <n-form-item v-for="l in layouts" :key="l.side" :label="t(l.side === 'front' ? 'devices.front_layout' : 'devices.rear_layout')">
          <n-select v-model:value="form[`${l.side}_layout`]" :options="l.options" :consistent-menu-width="false" :data-testid="`device-${l.side}-layout`" />
        </n-form-item>
        <!-- 層內的上下位置：層架一層放得下疊起來的兩三台，也可以不放滿。
             機櫃沒有這個概念（一台就是佔滿整個 U），所以只在層架類出現。 -->
        <n-form-item v-if="rackUsesLevels && !stackOn" class="slot-col" :label="t('devices.rack_height')">
          <div class="slot-pair">
            <n-select v-model:value="heightParts" :options="rackHeightOpts" :disabled="!form.rack_id"
                      :consistent-menu-width="false" @update:value="heightPos = 1" />
            <n-select v-if="heightParts > 1" v-model:value="heightPos" :options="heightPosOpts"
                      :disabled="!form.rack_id" :consistent-menu-width="false" />
          </div>
        </n-form-item>
      </div>

      <h4 style="margin: 8px 0 4px 0">{{ t("devices.asset_section") }}</h4>
      <div class="dev-row">
        <n-form-item :label="t('devices.lifecycle')">
          <n-select v-model:value="form.lifecycle" :options="lifecycleOpts" data-testid="device-lifecycle" />
        </n-form-item>
        <n-form-item :label="t('devices.asset_tag')">
          <n-input v-model:value="form.asset_tag" :maxlength="128" data-testid="device-asset-tag" />
        </n-form-item>
      </div>
      <div class="dev-row dev-dates">
        <n-form-item v-for="k in (['purchased_on', 'warranty_until', 'support_until'] as const)" :key="k" :label="t(`devices.${k}`)">
          <JtDatePicker v-model:formatted-value="form[k]" type="date" value-format="yyyy-MM-dd" clearable
                        style="width: 100%" :placeholder="t('common.not_specified')" :data-testid="`device-${k}`" />
        </n-form-item>
      </div>
      <div class="dev-row">
        <n-form-item :label="t('devices.expires_on')">
          <JtDatePicker v-model:formatted-value="form.expires_on" type="date" value-format="yyyy-MM-dd" clearable style="width: 100%" :placeholder="t('common.not_specified')" data-testid="device-expires_on" />
        </n-form-item>
        <n-form-item :label="t('devices.replace_months')">
          <n-input-number v-model:value="form.replace_months" :min="1" :max="120" :precision="0" clearable style="width: 100%" :placeholder="t('common.not_specified')" data-testid="device-replace-months" @update:value="fillExpiry" />
        </n-form-item>
      </div>
      <p class="dev-hint">{{ t("devices.asset_hint") }}</p>

      <n-form-item :label="t('nav.customers')" style="margin-top: 8px">
        <n-select v-model:value="form.customer_id" :options="customerOptions"
                  :placeholder="t('common.not_specified')" clearable filterable />
      </n-form-item>
      <n-form-item :label="t('sections.description')" style="margin-top: 8px">
        <n-input v-model:value="form.description" type="textarea" :rows="2" />
      </n-form-item>
      <CustomFieldInputs ref="cfRef" object-type="device" :initial="props.device?.custom_fields ?? null" />
    </n-form>
    <n-space justify="end">
      <n-button @click="emit('update:show', false)">
        <template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}
      </n-button>
      <n-button type="primary" :loading="saving" :disabled="saving" data-testid="device-save" @click="submit">
        <template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}
      </n-button>
    </n-space>

    <!-- 機櫃 U 位挑選器（半 U 感知）-->
    <n-modal v-model:show="showUPicker" preset="card" style="width: 400px"
             :title="rackUsesLevels ? t('devices.pick_level') : t('devices.pick_u')">
      <n-spin :show="uPickerLoading">
        <p style="font-size:12px; opacity:.65; margin:0 0 8px">{{ rackUsesLevels ? t("devices.pick_level_hint") : t("devices.pick_u_hint") }}</p>
        <div class="upick-rack">
          <div v-for="u in uRows" :key="u" class="upick-row"
               :class="{ occupied: !uPickable(u), cur: form.u_position === u }"
               @click="uPickable(u) && pickU(u)">
            <span class="upick-u">{{ uRowLabel(u) }}</span>
            <span class="upick-map" :title="uCellText(u)">
              <!-- 照實際的佔寬／層內位置畫，才看得出「這一層只被占了一半、旁邊還放得下」 -->
              <span v-for="(o, i) in uHalf[u] ?? []" :key="i" class="upick-blk" :style="blkStyle(o)" />
              <span v-if="uPickable(u)" class="upick-want" :style="blkStyle(wantBox())" />
            </span>
            <span class="upick-body">{{ uCellText(u) }}</span>
          </div>
        </div>
      </n-spin>
    </n-modal>
  </n-modal>
</template>

<style scoped>
/* 佔寬的「幾分之一 + 第幾格」要併在同一列 */
.slot-pair { display: flex; gap: 6px; width: 100%; }
/* 左邊只放「1/2」這種短字串，右邊要放「第 3 格（由下往上）」——
   對半分會把右邊擠成「第 …」，所以左邊給固定窄寬、剩下都給右邊。 */
.slot-pair > *:first-child { flex: 0 0 76px; min-width: 0; }
.slot-pair > *:last-child { flex: 1 1 auto; min-width: 0; }

.dev-model { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 12px; padding: 4px 0 18px; font-size: 12px; }
.dev-model__warn { color: #d08a10; }
.dev-model__psu { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 4px 6px; }
.dev-model__dim { opacity: .65; }
.dev-row { display: flex; gap: 12px; }
.dev-hint { margin: -14px 0 8px; font-size: 12px; opacity: .65; }
@media (max-width: 640px) { .dev-dates { flex-direction: column; gap: 0; } }
.dev-row > * { flex: 1 1 0; min-width: 0; }
/* 「佔寬／佔高」欄位裡是兩個下拉併排，需要的寬度比單一下拉多；平均分會把右邊那個
   擠成「第 …」。連同下拉選單的 consistent-menu-width=false，兩邊都看得到全文。 */
.dev-row > .slot-col { flex: 1.6 1 0; }
.upick-rack { border: 1px solid var(--n-border-color, rgba(127,127,127,.25)); border-radius: 8px; overflow: hidden; max-height: 60vh; overflow-y: auto; }
.upick-row { display: flex; align-items: center; gap: 8px; height: 26px; padding: 0 8px; font-size: 12px; border-bottom: 1px dashed rgba(127,127,127,.18); cursor: pointer; }
.upick-row:last-child { border-bottom: none; }
.upick-row.occupied { cursor: not-allowed; opacity: .55; }
.upick-row.cur { background: rgba(24,160,88,.14); }
.upick-row:not(.occupied):hover { background: rgba(24,160,88,.08); }
.upick-u { width: 28px; text-align: right; opacity: .7; font-variant-numeric: tabular-nums; }
.upick-body { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* 這一層的小地圖：整條＝一整層，塊＝已經占住的那一塊，虛線＝目前這台會放進去的位置。
   只列名字看不出「一層只被占了一半」，而那正是層架跟機櫃最大的差別。 */
.upick-map { position: relative; flex: 0 0 84px; height: 18px; border-radius: 4px;
             background: rgba(127,127,127,.10); overflow: hidden; }
.upick-blk { position: absolute; border-radius: 2px; background: rgba(127,127,127,.45); }
.upick-want { position: absolute; border: 1px dashed rgba(24,160,88,.95);
              background: rgba(24,160,88,.18); border-radius: 2px; }
</style>
