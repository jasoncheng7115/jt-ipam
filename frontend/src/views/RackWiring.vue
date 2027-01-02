<script setup lang="ts">
/**
 * 機櫃接線圖。一個畫面做完：看線（點一條，整條路徑亮起來）、接線（點兩個孔）、調整走線（拖線）。
 * 只讀已登錄的線；打開畫面不會寫入任何東西。畫法的設定記在瀏覽器，拖過的線記在那條線上。
 */
import { computed, h, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { NAlert, NButton, NCard, NCheckbox, NDropdown, NEmpty, NForm, NFormItem, NIcon, NInput, NInputNumber, NModal, NPopconfirm, NRadioButton, NRadioGroup, NSelect, NSpace, NSpin, NTag, useMessage, useThemeVars, type SelectRenderTag } from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { cachedDeviceModel, type DeviceModel } from "@/api/deviceModels";
import { Physical, type PortTrace } from "@/api/phase3";
import { getRackDiagram, type RackDiagram } from "@/api/racks";
import { apiClient } from "@/api/client";
import { listDeviceCards, mapCardPorts, type DeviceBay } from "@/api/deviceCards";
import { Wiring, type EndRef, type WiringCable, type WiringEnd } from "@/api/wiring";
import BoardPickerModal from "@/components/BoardPickerModal.vue";
import CardPickerModal from "@/components/CardPickerModal.vue";
import KeyHint from "@/components/KeyHint.vue";
import CableAttrFields, { blankCableAttrs, type CableAttrs } from "@/components/CableAttrFields.vue";
import TracePath from "@/components/TracePath.vue";
import { useFillHeight } from "@/composables/usePageFill";
import WiringCanvas, { type CanvasWire } from "@/components/WiringCanvas.vue";
import WiringLooseEnd from "@/components/WiringLooseEnd.vue";
import ZoomSlider from "@/components/ZoomSlider.vue";
import { useExportBusy } from "@/composables/useExportBusy";
import { usePlateStyle } from "@/composables/usePlateStyle";
import type { PlateModel } from "@/faceplate";
import { ChevronRightIcon, CableInferIcon, CancelIcon, CheckIcon, MoveIcon, UndoIcon, DeleteIcon, EditIcon, ExportIcon, FitIcon, PlusIcon, RacksIcon, RestoreIcon, SaveIcon, SearchIcon, PinIcon, LinkIcon } from "@/icons";
import { finishColors } from "@/utils/rackFinish";
import { rackRowNames, rackSpotText } from "@/utils/rackSlots";
import { exportTable, type ExportColumn, type ExportFormat } from "@/utils/tableExport";
import { buildWiringDrawio } from "@/wiring/export";
import { useAuthStore } from "@/stores/auth";
import { svgToPng } from "@/utils/platePictures";
import { saveBlob } from "@/utils/saveFile";
import { dragged, layout, segmentAt, shapeOf, type CableRoute, type EndAt, type Pt, type ShapeMode, type SideMode, type Wire, crossOf, type CrossMode } from "@/wiring/route";
import { buildStage, everyDevice, foldAt, cableColor, cableVlan, vlanColors, nextLabel, runFrom, type Box, type Face, type Hole, type Layer, POWER_COLORS, powerColors, powerSide, standIns, type WiringPort, shortPort } from "@/wiring/stage";
import { noSocket } from "@/wiring/match";

const { t } = useI18n(), msg = useMessage(), route = useRoute(), router = useRouter(), auth = useAuthStore(), { plateStyle } = usePlateStyle();
/** 進來只看；管理員按「編輯」才能接線、改接、拖線與改畫法 */
const admin = computed(() => !!auth.me?.is_admin), editOn = ref(false), canEdit = computed(() => admin.value && editOn.value);
const MAX_RACKS = 8;

// ─── 選哪幾座、哪一面 ───
interface RackRow { id: string; name: string; location_name?: string | null }
const racks = ref<RackRow[]>([]), chosen = ref<string[]>([]), face = ref<"front" | "rear" | "both">("front");
const rackOpts = computed(() => racks.value.map((r) => ({ value: r.id, label: r.name, where: r.location_name })));
/** 選單裡寫出機房；選好之後的標籤只寫機櫃名稱，放得下才看得到選了哪幾座 */
const rackLabel = (o: { label?: unknown; where?: unknown }) => (o.where ? `${o.label} (${o.where})` : String(o.label));
const rackTag: SelectRenderTag = ({ option, handleClose }) => h(NTag, { size: "small", closable: true, onClose: (e: MouseEvent) => { e.stopPropagation(); handleClose(); } }, { default: () => String(option.label) });
const rackMatch = (q: string, o: { label?: unknown; where?: unknown }) => rackLabel(o).toLowerCase().includes(q.trim().toLowerCase());
const diagrams = shallowRef<RackDiagram[]>([]), models = shallowRef(new Map<string, PlateModel>()), ports = shallowRef<WiringPort[]>([]), cables = shallowRef<WiringCable[]>([]);
const loading = ref(false), failed = ref("");
/** 看哪一種線。進來一律先看網路線；電力線多半在背面，切過去時換到有線的那一面 */
type Show = "net" | "power" | "all";
const layer = ref<Show>("net"), layers = computed<Layer[]>(() => (layer.value === "all" ? ["net", "power"] : [layer.value]));
const inLayer = (c: WiringCable) => layer.value === "all" || (layer.value === "power") === !!c.power;
/** 目前這一種的線 */
const shownCables = computed(() => cables.value.filter(inLayer));
function onLayer(v: Show) { layer.value = v; clear(); if (face.value !== "both") face.value = bestFace(); }

// ─── 畫法：記在瀏覽器 ───
const KEY = "jt.wiring";
const shape = ref<ShapeMode>("auto"), side = ref<SideMode>("smart"), cross = ref<CrossMode>("auto"), own = ref<number | null>(null);
/** 右邊的線清單：收起來時圖用整個寬度，點了線或設備才在圖上面浮出那一塊說明 */
const listOpen = ref(true);
/** 網路線的顏色代表什麼：登錄的顏色與線的類型，或 VLAN */
const tint = ref<"cable" | "vlan">("cable"), TINTS = ["cable", "vlan"] as const;
const CROSS: CrossMode[] = ["auto", "over", "under", "direct"];
const SHAPES: ShapeMode[] = ["auto", "side", "horizontal", "direct", "orthogonal"], SIDES: SideMode[] = ["smart", "balanced", "left", "right"];
try {
  const v = JSON.parse(localStorage.getItem(KEY) ?? "{}");
  if (SHAPES.includes(v.shape)) shape.value = v.shape;
  if (SIDES.includes(v.side)) side.value = v.side;
  if (CROSS.includes(v.cross)) cross.value = v.cross;
  if (TINTS.includes(v.tint)) tint.value = v.tint;
  if (v.zoom >= 0.1 && v.zoom <= 2.5) own.value = v.zoom;
  if (v.list === false) listOpen.value = false;
} catch { /* 讀不到就用預設 */ }
watch([shape, side, cross, own, listOpen, tint], () => { try { localStorage.setItem(KEY, JSON.stringify({ shape: shape.value, side: side.value, cross: cross.value, zoom: own.value, list: listOpen.value, tint: tint.value })); } catch { /* 忽略 */ } });
const shapeOpts = computed(() => SHAPES.map((v) => ({ value: v, label: t(`wiring.shape_${v}`) }))), sideOpts = computed(() => SIDES.map((v) => ({ value: v, label: t(`wiring.side_${v}`) }))), crossOpts = computed(() => CROSS.map((v) => ({ value: v, label: t(`wiring.cross_${v}`) }))), tintOpts = computed(() => TINTS.map((v) => ({ value: v, label: t(`wiring.tint_${v}`) })));

let round = 0, fetches = 0, applied = 0, shownFor = "";
/** 整頁載入與改線後的重讀可能同時在跑：晚開始的那一次讀到的才是新的，先回來也算 */
function take(n: number, data: { ports: WiringPort[]; cables: WiringCable[] }) { if (n > applied) { applied = n; ports.value = data.ports; cables.value = data.cables; } }
async function load(fresh: boolean) {
  const mine = ++round, n = ++fetches, ids = [...chosen.value], key = ids.join();
  // 換了機櫃：先前那幾台的圖不留著，讀失敗時才不會看著舊的機櫃卻以為是新的
  if (key !== shownFor) { diagrams.value = []; ports.value = []; cables.value = []; shownFor = key; }
  if (!ids.length) { loading.value = false; failed.value = ""; return; }
  loading.value = true; failed.value = "";
  try {
    const [ds, data] = await Promise.all([Promise.all(ids.map(getRackDiagram)), Wiring.load(ids)]);
    const want = [...new Set(ds.flatMap((d) => everyDevice(d).map((x) => x.photo?.id).filter((x): x is string => !!x)))], got = new Map<string, PlateModel>();
    await Promise.all(want.map(async (id) => { const m = await cachedDeviceModel(id); if (m) got.set(id, m as unknown as PlateModel); }));
    if (mine !== round) return;
    models.value = got; diagrams.value = ds;
    take(n, data);
    if (fresh) face.value = bestFace();
  } catch (e) { if (mine === round) failed.value = apiErrMsg(e); } finally { if (mine === round) loading.value = false; }
}
/** 動手之前先記下來：等伺服器的時候使用者換了機櫃、或點了別條線，做完就不要再動他的選擇 */
function here() { const at = chosen.value.join(), on = picked.value; return () => at === chosen.value.join() && on === picked.value; }
/** 改了線之後重新讀；途中換了機櫃、或又改了一次，較早的結果就不收 */
async function refresh(): Promise<void> {
  const at = chosen.value.join(), n = ++fetches, data = await Wiring.load(chosen.value);
  if (at === chosen.value.join()) take(n, data);
}
onMounted(async () => {
  try { racks.value = (await apiClient.get<{ items: RackRow[] }>("/api/v1/racks", { params: { page: 1, page_size: 500 } })).data.items; } catch (e) { msg.error(apiErrMsg(e)); }
  const q = [route.query.rack ?? []].flat().filter((x): x is string => typeof x === "string");
  chosen.value = q.filter((id) => racks.value.some((r) => r.id === id)).slice(0, MAX_RACKS);
  await load(true);
});
async function onRacks(ids: string[]) {
  chosen.value = ids.slice(0, MAX_RACKS); clear();
  void router.replace({ query: { rack: chosen.value } });
  await load(true);
}

// ─── 底圖與兩端的位置 ───
const style = computed(() => (plateStyle.value === "line" ? "line" as const : "real" as const));
/** 接了線的埠是什麼線：推定主機的孔時用 */
const wiredTypes = computed(() => new Map(cables.value.flatMap((c) => [c.a, c.b].flatMap((e) => (e?.port_id ? [[e.port_id, c.type] as const] : [])))));
const linked = computed(() => cables.value.flatMap((c) => (c.a?.port_id && c.b?.port_id && !c.power ? [[c.a.port_id, c.b.port_id] as [string, string]] : [])));
const stageOf = (faces: Face[], show: Layer[] = layers.value, more: Partial<Parameters<typeof buildStage>[0]> = {}) => buildStage({ ...more, layers: show, rowNames: Object.fromEntries(diagrams.value.map((d) => [d.rack_id, rackRowNames(d.kind, t)])), wired: wiredTypes.value, links: linked.value, racks: diagrams.value, faces, models: models.value, ports: ports.value, style: style.value });
/** 線多半接在哪一面，就先看哪一面；兩面都有就並排 */
function bestFace(): "front" | "rear" | "both" {
  const n = { front: 0, rear: 0 }, used = new Set(shownCables.value.flatMap((c) => [c.a?.port_id, c.b?.port_id]));
  for (const p of stageOf(["front", "rear"]).panels) for (const b of p.boxes) for (const h of b.holes) if (h.port && used.has(h.port.id)) n[p.face]++;
  return n.front && n.rear ? "both" : n.rear || (!n.front && layer.value === "power") ? "rear" : "front";
}
const faces = computed<Face[]>(() => (face.value === "both" ? ["front", "rear"] : [face.value]));
const base = computed(() => stageOf(faces.value));
interface Spot { panel: number; box: Box; hole: Hole }
const spots = computed(() => { const m = new Map<string, Spot>(); base.value.panels.forEach((p, panel) => { for (const box of p.boxes) for (const hole of box.holes) if (hole.port) m.set(hole.port.id, { panel, box, hole }); }); for (const [id, h] of stands.value) { const s = h.port && m.get(h.port.id); if (s) m.set(id, s); } return m; });
/** 不管現在看哪一面，圖上找得到孔的埠 */
const wholeStage = computed(() => stageOf(["front", "rear"], ["net", "power"]));
/** 橋接（vmbr0）、改名前的網卡、拆分埠：線畫在它實際用的那一孔 */
const stands = computed(() => standIns(wholeStage.value.panels, ports.value, wiredTypes.value));
/** 這一端實際在哪個埠的孔上 */
const seat = (e: WiringEnd | null | undefined) => (e?.port_id ? stands.value.get(e.port_id)?.port?.id ?? e.port_id : null);
/** 每一台設備的網路孔、電源孔在哪一面比較多：還不知道是哪一孔的線，至少接在對的那一面 */
const homeFace = computed(() => { const n = new Map<string, number>(); for (const p of wholeStage.value.panels) for (const b of p.boxes) for (const h of b.holes) { const k = `${b.id};${powerSide(h) ? "p" : "n"}`; n.set(k, (n.get(k) ?? 0) + (p.face === "rear" ? 1 : -1)); } return n; });
const homeOf = (device: string, power: boolean): Face | null => { const n = homeFace.value.get(`${device};${power ? "p" : "n"}`) ?? 0; return n > 0 ? "rear" : n < 0 ? "front" : null; };
const placed = computed(() => { const s = new Set<string>(stands.value.keys()); for (const p of wholeStage.value.panels) for (const b of p.boxes) for (const h of b.holes) if (h.port) s.add(h.port.id); return s; });
/** 位置是推定的埠：仍列在清單，可以改到對的孔 */
const guessed = computed(() => { const s = new Set<string>(); for (const p of wholeStage.value.panels) for (const b of p.boxes) for (const h of b.holes) if (h.port && h.guess) s.add(h.port.id); return s; });
const unplaced = computed(() => {
  const drawn = new Map(diagrams.value.flatMap((d) => everyDevice(d)).filter((d) => d.photo && models.value.has(d.photo.id)).map((d) => [d.device_id, d.name])), used = usedPorts.value;
  return ports.value.filter((p) => drawn.has(p.device_id) && layers.value.includes(powerPort(p) ? "power" : "net") && (used.has(p.id) || (!powerPort(p) && !noSocket(p.name))) && (!placed.value.has(p.id) || guessed.value.has(p.id) || (stands.value.has(p.id) && !noSocket(p.name)))).map((p) => ({ port: p, device: drawn.get(p.device_id)!, used: used.has(p.id), guess: guessed.value.has(p.id) }))
    .sort((a, b) => +b.used - +a.used || +a.guess - +b.guess || a.device.localeCompare(b.device) || a.port.name.localeCompare(b.port.name, undefined, { numeric: true }));
});
const usedPorts = computed(() => { const m = new Map<string, WiringCable>(); for (const c of cables.value) for (const e of [c.a, c.b]) if (e?.port_id) { const had = m.get(e.port_id); if (!had || had.status === "planned") m.set(e.port_id, c); } for (const [id, h] of stands.value) { const c = m.get(id); if (c && h.port && !m.has(h.port.id)) m.set(h.port.id, c); } return m; });

/** 這個埠是電源或插座 */
const powerPort = (p: WiringPort) => p.type === "power" || p.type === "outlet";

const live = shallowRef<{ id: string; route: CableRoute } | null>(null);       // 拖到一半的
const endText = (e: WiringEnd | null) => (!e ? t("wiring.end_none") : e.kind === "port" ? `${e.device_name} ${e.port_name}` : e.kind === "outlet" ? [e.feed, e.port_name].filter(Boolean).join(" ") : e.kind === "external" ? e.port_name ?? "" : t(`wiring.end_${e.kind}`));
const titleOf = (c: WiringCable) => c.label || `${endText(c.a)} ↔ ${endText(c.b)}`;

/** 每條線的兩端在哪裡（還沒留走線的位置），以及每一座要留多少位置 */
const traffic = computed(() => {
  const found = spots.value, ps = base.value.panels, loose = new Map<string, number>(), out: { c: WiringCable; a: EndAt; b: EndAt | null; tag: string | null; ends: ("ok" | "guess" | "edge")[]; /** 畫的起點是 B 端（A 端不在圖上） */ flip: boolean }[] = [];
  const at = (s: Spot): EndAt => ({ panel: s.panel, x: s.hole.x, y: s.hole.y, half: s.hole.h / 2, top: s.box.y, bottom: s.box.y + s.box.h, device: s.box.id });
  /** 沒有孔可以對的：畫在設備的右緣，看得出接到哪一台；另一端在左邊的機櫃就畫在左緣，線不必穿過整台設備 */
  const edge = (e: WiringEnd, near: number | null, power: boolean): EndAt | null => {
    if (e.kind !== "port" || (placed.value.has(e.port_id!) && !found.has(e.port_id!))) return null;
    const cand = ps.flatMap((p, panel) => p.boxes.filter((b) => b.id === e.device_id).map((box) => ({ panel, box, face: p.face })));
    // 兩面都在畫面上：接到有孔的那一面；只看一面、孔都在另一面：不畫在這一面，線標寫明在哪一面
    const home = homeOf(e.device_id!, power), right = home ? cand.filter((x) => x.face === home) : cand;
    if (home && !right.length && faces.value.length === 1) return null;
    const hit = right.find((x) => x.panel === near) ?? right[0] ?? cand.find((x) => x.panel === near) ?? cand.find((x) => x.face === "rear") ?? cand[0];
    if (!hit) return null;
    const left = near !== null && near < hit.panel, k = `${hit.panel};${hit.box.id};${left}`, n = loose.get(k) ?? 0;
    loose.set(k, n + 1);
    return { panel: hit.panel, x: left ? hit.box.x + 9 + (n % 6) * 18 : hit.box.x + hit.box.w - 9 - (n % 6) * 18, y: hit.box.y + hit.box.h / 2 + [0, -11, 11, -22, 22][Math.floor(n / 6) % 5], half: 3, top: hit.box.y, bottom: hit.box.y + hit.box.h, device: hit.box.id };
  };
  for (const c of shownCables.value) {
    const [sa, sb] = [c.a, c.b].map((e) => (e?.port_id ? found.get(e.port_id) : undefined));
    const a = sa ? at(sa) : c.a ? edge(c.a, sb?.panel ?? null, !!c.power) : null, b = sb ? at(sb) : c.b ? edge(c.b, a?.panel ?? null, !!c.power) : null;
    // 另一端就在這幾座機櫃裡，只是現在沒看那一面：寫出來是哪一面
    const say = (e: WiringEnd | null) => shortPort(endText(e)) + (e?.port_id && faces.value.length === 1 && (placed.value.has(e.port_id) || (e.device_id && homeOf(e.device_id, !!c.power) && homeOf(e.device_id, !!c.power) !== faces.value[0])) ? ` (${t(`racks.face_${faces.value[0] === "front" ? "rear" : "front"}`)})` : "");
    const how = (s: Spot | undefined) => (!s ? "edge" as const : s.hole.guess ? "guess" as const : "ok" as const);
    if (a) out.push({ c, a, b, tag: b ? null : say(c.b), ends: [how(sa), how(sb)], flip: false }); else if (b) out.push({ c, a: b, b: null, tag: say(c.a), ends: [how(sb)], flip: true });
  }
  // 照線的多寡留走線的位置，有標籤的右邊多留一塊：整張重排一次，兩端跟著平移
  const key = (e: EndAt) => `${ps[e.panel].rack};${ps[e.panel].face}`, tags = new Set<string>(), load = new Map<string, number>();
  for (const x of out) { if (!x.b) tags.add(key(x.a)); if (x.b && x.a.panel === x.b.panel && ["direct", "orthogonal"].includes(shapeOf({ id: x.c.id, a: x.a, b: x.b, route: x.c.route }, shape.value, ps))) continue; for (const k of new Set([x.a, x.b].filter((e): e is EndAt => !!e).map(key))) load.set(k, (load.get(k) ?? 0) + 1); }
  return { out, tags, load };
});
/** 照線的多寡留好位置的底圖；`first`＝分成上下兩排時，上排放幾座 */
function arrange(first?: number) {
  const { out, tags, load } = traffic.value, ps = base.value.panels, ids = [...new Set(ps.map((p) => p.rack))], split = ps.map((p) => ({ ...p, row: first && ids.indexOf(p.rack) >= first ? 1 : 0 }));
  const via = out.map((x) => crossOf({ id: x.c.id, a: x.a, b: x.b, route: x.c.route }, cross.value, split)), n = (k: string, row?: number) => via.filter((v, i) => v === k && (row == null || split[out[i].a.panel].row === row)).length;
  return { via, stage: stageOf(faces.value, layers.value, { tags, load, first, over: n("over", 0), over2: n("over", 1), gap: first ? n("under", 0) + n("row") : 0, under: n("under", first ? 1 : 0) }) };
}
const oneRow = computed(() => arrange());
/** 機櫃多、排成一排會縮得太小時分成上下兩排。窄螢幕（照一般頁面捲）沒有固定的高度，維持一排 */
const fold = computed<number | null>((had) => foldAt(oneRow.value.stage.panels, oneRow.value.stage, { w: avail.value, h: fill.height.value ? availH.value : 0 }, had ?? null));
const picture = computed(() => {
  const ps = base.value.panels, { out } = traffic.value, { stage, via } = fold.value ? arrange(fold.value) : oneRow.value, by = stage.panels.map((p, i) => ({ x: p.left - ps[i].left, y: p.top - ps[i].top }));
  const move = (e: EndAt | null) => e && { ...e, x: e.x + by[e.panel].x, y: e.y + by[e.panel].y, top: e.top + by[e.panel].y, bottom: e.bottom + by[e.panel].y };
  return { stage, crossing: new Set(out.filter((_x, i) => via[i] && via[i] !== "row").map((x) => x.c.id)), list: out.map((x) => ({ ...x, a: move(x.a)!, b: move(x.b) })) };
});
const wires = computed<Wire[]>(() => picture.value.list.map(({ c, a, b }) => ({ id: c.id, a, b, route: live.value?.id === c.id ? live.value.route : c.route })));
const drawn = computed(() => layout(picture.value.stage.panels, wires.value, { shape: shape.value, side: side.value, cross: cross.value }));
const canvasWires = computed<CanvasWire[]>(() => drawn.value.map((d, i) => {
  const { c, tag, ends } = picture.value.list[i];
  return { drawn: d, ends, power: !!c.power, color: colorOf(c), planned: c.status === "planned", auto: c.source === "auto", tag: tag && tag.length > 30 ? `${tag.slice(0, 29)}…` : tag,
           tip: [titleOf(c), ...(c.power && c.a?.feed && c.a.kind === "port" ? [`${t("wiring.col_feed")} ${c.a.feed}`] : []), ...(c.label ? [`${endText(c.a)} ↔ ${endText(c.b)}`] : []), [c.power ? "" : c.type, c.power ? "" : vlanText(c), c.length_m != null ? `${c.length_m} m` : "", c.status === "planned" ? t("physical.cable_status_planned") : "", c.source === "auto" ? t("cable_infer.source_auto") : ""].filter(Boolean).join(" · "), ...(ends.includes("guess") ? [t("wiring.key_guess")] : []), ...(ends.includes("edge") ? [t("wiring.key_edge")] : [])].filter(Boolean).join("\n") };
}));
/** 電力線一個來源（PDU，或沒有指定設備的迴路）一個顏色；照名稱排，跟看哪一座無關 */
const sources = computed(() => { const m = new Map<string, string>(); for (const c of cables.value) if (c.power) m.set(sourceOf(c), c.a?.device_name ?? c.a?.feed ?? endText(c.a)); const pick = powerColors(m.size, cables.value.filter((c) => !c.power).map((c) => cableColor(c.color, c.type))); return new Map([...m].sort((a, b) => a[1].localeCompare(b[1], undefined, { numeric: true })).map(([k, name], i) => [k, { name, color: pick[i] }])); });
const sourceOf = (c: WiringCable) => c.a?.device_id ?? c.a?.feed ?? c.a?.port_id ?? "";
/** 有埠帶著 VLAN 資料才能選；換到沒有資料的機櫃就照線的類型 */
const hasVlan = computed(() => cables.value.some((c) => !c.power && cableVlan(c)));
const byVlan = computed(() => tint.value === "vlan" && hasVlan.value), vlanColor = computed(() => vlanColors(cables.value.filter((c) => !c.power)));
const vlanText = (c: WiringCable) => { const v = cableVlan(c); return v === "trunk" ? t("ports.vlan_trunk") : v ? `VLAN ${v.join(" / ")}` : ""; };
const colorOf = (c: WiringCable) => (c.power ? sources.value.get(sourceOf(c))?.color ?? POWER_COLORS[0] : byVlan.value ? vlanColor.value(c) : cableColor(c.color, c.type));
const powerKeys = computed(() => (layer.value === "net" ? [] : [...new Set(picture.value.list.filter((x) => x.c.power).map((x) => sourceOf(x.c)))].map((k) => sources.value.get(k)!).filter(Boolean)));
/** 圖例。照類型上色時只有一種顏色就不用說明 */
const colorKeys = computed(() => {
  const m = new Map<string, Set<string>>();
  for (const { c } of picture.value.list) if (!c.power) { const k = colorOf(c); m.set(k, (m.get(k) ?? new Set()).add(byVlan.value ? vlanText(c) || t("wiring.key_no_vlan") : [c.type || t("wiring.key_untyped"), c.color].filter(Boolean).join(" "))); }
  return m.size > 1 || byVlan.value || (m.size && powerKeys.value.length) ? [...m].map(([color, names]) => ({ color, name: [...names].sort(byNumber).join(byVlan.value ? ", " : " / ") })).sort((a, b) => (byVlan.value ? byNumber(a.name, b.name) : 0)) : [];
});
const byNumber = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true });
/** 圖例：畫面上有的才列 */
const keys = computed(() => {
  const l = picture.value.list, has = (k: string) => l.some((x) => x.ends.includes(k as "ok"));
  return [has("guess") && "guess", has("edge") && "edge", l.some((x) => x.c.source === "auto") && "auto", l.some((x) => x.c.status === "planned") && "planned"].filter((x): x is string => !!x);
});
const busy = computed(() => { const m = new Map<string, "connected" | "planned">(); for (const p of picture.value.stage.panels) for (const b of p.boxes) for (const h of b.holes) { const c = h.port && usedPorts.value.get(h.port.id); if (c) m.set(h.id, c.status === "planned" ? "planned" : "connected"); } return m; });
const deviceName = computed(() => new Map(diagrams.value.flatMap((d) => everyDevice(d).map((x) => [x.device_id, x.name] as const))));
const nameOf = (h: Hole) => h.port?.name ?? h.name;
const holeText = (h: Hole) => `${deviceName.value.get(h.device) ?? ""} ${nameOf(h)}`;
function tips(h: Hole): string[] {
  const c = h.port && usedPorts.value.get(h.port.id);
  if (!c) return [holeText(h), t("wiring.free")];
  return [holeText(h), t("wiring.goes_to", { end: endText(seat(c.a) === h.port!.id ? c.b : c.a) }), ...(c.label ? [c.label] : [])];
}

// ─── 大小：沒拉過就符合畫面寬度 ───
const theme = useThemeVars();
const canvas = ref<InstanceType<typeof WiringCanvas> | null>(null), avail = ref(0), availH = ref(0);
// 垂直捲軸的位置一律先扣掉：用 clientWidth 算的話，捲軸出現→圖縮小→捲軸消失→圖放大，畫面會一直閃
let bar = 12;
watch(() => canvas.value?.wrap, (el, _old, stop) => { if (!el || typeof ResizeObserver === "undefined") return; const ro = new ResizeObserver(() => { bar = Math.max(bar, el.offsetWidth - 2 - el.clientWidth); avail.value = el.offsetWidth - 2 - bar; availH.value = el.offsetHeight - 2; }); ro.observe(el); stop(() => ro.disconnect()); });
/** 這頁只有一張卡片：佔滿視窗高度，圖與右欄各自捲動，水平捲軸一直在畫面裡（窄螢幕上下排，照一般頁面捲） */
const card = ref<HTMLElement | null>(null), main = ref<HTMLElement | null>(null);
const fill = useFillHeight(main, card, { min: 360, page: true });
/** 符合畫面：一排時符合寬度；分成兩排就是為了一眼看完，高度也要放得下 */
const zoom = computed(() => own.value ?? (avail.value ? Math.min(1.3, Math.max(0.1, Math.floor(Math.min(avail.value / picture.value.stage.w, fold.value ? availH.value / picture.value.stage.h : Infinity) * 200) / 200)) : 1));

// ─── 看：選一條線，整條路徑亮起來 ───
const picked = ref<string | null>(null), hot = ref<string | null>(null), path = shallowRef<PortTrace | null>(null);
const current = computed(() => cables.value.find((c) => c.id === picked.value) ?? null);
/** 點了哪一台設備：只看它的線，其他的變淡 */
const focus = ref<string | null>(null);
const touches = (c: WiringCable, id: string) => c.a?.device_id === id || c.b?.device_id === id;
function onDevice(id: string) { if (from.value || placing.value || moving.value) return; const same = focus.value === id && !picked.value; void select(null); focus.value = same ? null : id; }
const lit = computed(() => new Set(!picked.value && focus.value ? shownCables.value.filter((c) => touches(c, focus.value!)).map((c) => c.id) : picked.value ? [picked.value, ...(path.value?.hops ?? []).map((h) => h.cable_id).filter((x): x is string => !!x)] : []));
let asked = 0;
async function select(id: string | null) {
  picked.value = id; path.value = null;
  const mine = ++asked, c = current.value, start = c?.a?.port_id ?? c?.b?.port_id;
  if (!c || !start || c.power) return;
  try {
    // 先走到一頭，再從那一頭走回來，才是從頭到尾的整條
    const one = await Physical.tracePort(start, c.id), end = [...one.nodes].reverse().find((n) => n.port_id)?.port_id;
    const all = end && end !== start ? await Physical.tracePort(end) : one;
    if (mine === asked) path.value = all.hops.some((h) => h.cable_id === c.id) ? all : one;
  } catch { /* 沒有路徑就只亮這一條 */ }
}
/** 圖放大、線很多時：在清單點一條，圖捲到它的線頭；在圖上點一條，清單捲到那一列 */
async function show(id: string | null) {
  void select(id);
  await nextTick();
  const dot = id && canvas.value?.svg?.querySelector(`[data-cable="${id}"] circle`), seen = canvas.value?.wrap?.getBoundingClientRect();
  if (!dot || !seen) return;
  const q = dot.getBoundingClientRect();
  if (q.left < seen.left || q.right > seen.right || q.top < seen.top || q.bottom > seen.bottom) dot.scrollIntoView({ block: "center", inline: "center" });
}
function pickCable(id: string | null) { if (!id) focus.value = null; void select(id); void nextTick(() => document.querySelector(`[data-cable-row="${id}"]`)?.scrollIntoView({ block: "nearest" })); }
/** 面板的正面與背面（不是線）：兩面都在畫面上時用虛線連起來 */
const links = computed(() => {
  const by = new Map<string, Hole>(), out: { id: string; a: Pt; b: Pt }[] = [], tr = path.value;
  if (!tr) return out;
  for (const p of picture.value.stage.panels) for (const b of p.boxes) for (const h of b.holes) if (h.port) by.set(h.port.id, h);
  tr.hops.forEach((h, i) => { const a = by.get(tr.nodes[i]?.port_id ?? ""), b = by.get(tr.nodes[i + 1]?.port_id ?? ""); if (h.kind === "panel_passthrough" && a && b) out.push({ id: `${a.id}${b.id}`, a, b }); });
  return out;
});
function clear() { from.value = null; placing.value = null; moving.value = null; focus.value = null; void select(null); }
/** 組裝的主機：在圖上按機殼的開口就能選主機板，選好馬上有孔可以接 */
const boardFor = ref<{ device: string; bay: DeviceBay } | null>(null), boardShow = ref(false);
const cardFor = shallowRef<{ device: string; bay: DeviceBay; cards: InstanceType<typeof CardPickerModal>["$props"]["cards"]; model: DeviceModel | null; side: Face | null } | null>(null), cardShow = ref(false);
/** 正在幫這個埠找孔時去選卡或主機板：選好之後接著點它是哪一孔 */
let next: { port: WiringPort; device: string } | null = null;
async function openBoard(device: string, key: string) {
  const p = moving.value ? loosePort(moving.value) : placing.value?.port ?? null;
  next = p?.device_id === device ? { port: p, device: deviceName.value.get(device) ?? "" } : null;
  moving.value = null; placing.value = null;
  try {
    const { bays, device_model_id } = await listDeviceCards(device), bay = bays.find((b) => b.key === key);
    if (!bay) return;
    if (bay.kind === "mb") { boardFor.value = { device, bay }; boardShow.value = true; return; }
    const cards = bays.flatMap((b) => (b.card ? [{ id: b.card.id, bay_key: b.key, height: b.card.card.height, ports: b.card.card.ports, drives: b.card.card.drives, span: b.card.card.span, panel: b.card.card.panel }] : []));
    cardFor.value = { device, bay, cards, model: device_model_id ? await cachedDeviceModel(device_model_id) : null, side: base.value.panels.flatMap((q) => q.boxes).find((b) => b.id === device && b.slots?.some((s) => s.key === key))?.plate ?? null };
    cardShow.value = true;
  } catch (e) { msg.error(apiErrMsg(e)); }
}
async function fitted() {
  const want = next;
  next = null;
  await load(false);
  const p = want && ports.value.find((x) => x.id === want.port.id);
  if (p && lost(p)) placing.value = { port: p, device: want.device };
}
function toggleEdit() { editOn.value = !editOn.value; clear(); }

const query = ref(""), onlyHere = ref(false);
const listed = computed(() => {
  const q = query.value.trim().toLowerCase(), here = new Set(picture.value.list.map((x) => x.c.id));
  const natural = (a: WiringCable, b: WiringCable) => titleOf(a).localeCompare(titleOf(b), undefined, { numeric: true });
  return shownCables.value.filter((c) => (!focus.value || touches(c, focus.value)) && (!onlyHere.value || here.has(c.id)) && (!q || [c.label, c.type, c.color, c.description, endText(c.a), endText(c.b)].some((x) => x?.toLowerCase().includes(q)))).sort(natural);
});
const hidden = computed(() => !!current.value && inLayer(current.value) && !picture.value.list.some((x) => x.c.id === picked.value));

// ─── 拖線 ───
let grabbed: { wire: Wire; drawn: (typeof drawn.value)[number]; seg: ReturnType<typeof segmentAt> } | null = null;
function onDrag(id: string, at: Pt, first: boolean) {
  if (first) {
    const w = wires.value.find((x) => x.id === id), d = drawn.value.find((x) => x.id === id);
    grabbed = w && d && w.b ? { wire: w, drawn: d, seg: segmentAt(d, at) } : null;
    if (grabbed && picked.value !== id) void select(id);
  }
  if (grabbed) live.value = { id, route: dragged(grabbed.wire, grabbed.drawn, grabbed.seg, at, picture.value.stage.panels) };
}
async function onDrop(id: string) {
  const to = live.value;
  grabbed = null;
  if (!to || to.id !== id) return;
  await saveRoute(id, to.route);
  live.value = null;
}
async function saveRoute(id: string, r: CableRoute) {
  try { const kept = await (cables.value.find((c) => c.id === id)?.power ? Wiring.setPowerRoute(id, r) : Wiring.setRoute(id, r)); cables.value = cables.value.map((c) => (c.id === id ? { ...c, route: kept } : c)); } catch (e) { msg.error(apiErrMsg(e)); }
}

// ─── 指定孔、接線 ───
const from = shallowRef<Hole | null>(null), placing = shallowRef<{ port: WiringPort; device: string } | null>(null);
const joining = shallowRef<{ a: Hole; b: Hole; max: number; runs: Hole[][] } | null>(null), joinShow = ref(false), saving = ref(false);
const attrs = ref<CableAttrs>(blankCableAttrs()), count = ref<number | null>(1), asPort = ref<[string | null, string | null]>([null, null]);
/** 正在找孔的埠是哪一台的 */
const seek = computed(() => placing.value?.port.device_id ?? (moving.value ? loosePort(moving.value)?.device_id ?? null : null));
/** 改接：這條線的這一端要換到下一個點的孔。拖線頭，或在右邊按「改接」再點孔 */
const moving = shallowRef<{ cable: WiringCable; side: "A" | "B" } | null>(null), landing = shallowRef<{ cable: WiringCable; side: "A" | "B"; hole: Hole } | null>(null), landShow = ref(false);
const movingAt = computed(() => {
  const m = moving.value, x = m && picture.value.list.find((q) => q.c.id === m.cable.id);
  if (!m || !x) return null;
  const far = (m.side === "A") !== x.flip ? x.b : x.a;                      // 另一端；沒畫在圖上就從原本的孔拉
  return { id: m.cable.id, at: far ?? x.a };
});
function onPlug(id: string | null, h: Hole | null, end: number) {
  const x = picture.value.list.find((q) => (id ? q.c.id === id : h?.port && [seat(q.c.a), seat(q.c.b)].includes(h.port.id)));
  if (!x) return;
  const side = h?.port ? (seat(x.c.a) === h.port.id ? "A" : "B") : (end === 0) !== x.flip ? "A" : "B";
  if (picked.value !== x.c.id) void select(x.c.id);
  moving.value = { cable: x.c, side };
}
/** 還不知道在哪一孔的埠（推定的也算） */
const lost = (p: WiringPort) => !p.card_id && (!placed.value.has(p.id) || guessed.value.has(p.id));
/** 這條線的這一端還沒定位：放到同一台的孔上，意思是「這個埠就是這一孔」，線不用改接。橋接、VLAN 這類沒有孔的埠不算，照樣是改接 */
function loosePort(m: { cable: WiringCable; side: "A" | "B" }): WiringPort | null {
  const id = (m.side === "A" ? m.cable.a : m.cable.b)?.port_id, p = ports.value.find((x) => x.id === id);
  return p && lost(p) && (powerPort(p) || !noSocket(p.name)) ? p : null;
}
/** 這一孔可以指定給這個埠：同一台、還沒登錄成別的埠（推定的可以換；裝卡時自動建立、沒接線的埠讓位） */
const canPin = (p: WiringPort, h: Hole) => h.device === p.device_id && powerSide(h) === (p.type === "outlet" ? "out" : p.type === "power" ? "in" : null) && (!h.port || !!h.guess || !!h.port.blank && !usedPorts.value.has(h.port.id));
async function pin(p: WiringPort, h: Hole) {
  saving.value = true;
  const card = /^card:(.+):(\d+)$/.exec(h.key), say = { port: p.name, hole: h.name };
  const put = (on: boolean): Promise<unknown> => (powerPort(p) ? Wiring.placePower(p.type as "outlet" | "power", p.id, on ? { device_id: h.device, model_port: h.key } : p.model_port ? { device_id: p.device_id, model_port: p.model_port } : p.type === "outlet" ? { device_id: p.device_id, model_port: h.key } : null) : card ? mapCardPorts(p.device_id, card[1], { ports: [{ no: Number(card[2]), port_id: on ? p.id : null }] }) : Physical.updatePort(p.id, { model_port: on ? h.key : p.model_port } as never));
  try {
    await put(true);
    await refresh();
    told(t("wiring.pinned", say), async () => { try { await put(false); await refresh(); } catch (e) { msg.error(apiErrMsg(e)); } });
  } catch (e) { msg.error(apiErrMsg(e)); } finally { saving.value = false; }
}
/** 放在一個孔上：能直接接就接；圖上還沒登錄的孔要問是哪個埠、叫什麼名字 */
async function land(m: { cable: WiringCable; side: "A" | "B" }, h: Hole) {
  moving.value = null;
  if (!h.port && (spare(h).length || h.key.startsWith("@"))) { landing.value = { ...m, hole: h }; asPort.value = [null, null]; newName.value = [h.name, ""]; landShow.value = true; return; }
  await moveTo(m, ref_(h), holeText(h));
}
/** 只留最近一次改接的復原：前一次的已經對不上現在的接法 */
let undoMsg: { destroy: () => void } | null = null;
function told(text: string, undo: (() => unknown) | null) {
  const run = async () => { try { await undo?.(); } catch (e) { msg.error(apiErrMsg(e)); } };
  undoMsg?.destroy();
  const done = undoMsg = msg.success(() => h("span", { class: "wr-undo" }, [text, undo ? h(NButton, { size: "tiny", style: "margin-left: 10px", "data-testid": "wiring-undo", onClick: () => { done.destroy(); void run(); } }, { icon: () => h(NIcon, null, () => h(UndoIcon)), default: () => t("wiring.undo") }) : null]), { duration: 8000, closable: true });
}
async function moveTo(m: { cable: WiringCable; side: "A" | "B" }, to: EndRef, where: string, still = here()) {
  saving.value = true;
  try {
    if (m.cable.power) {
      const r = await Wiring.movePower(m.cable.id, m.side, to), old = endText(m.side === "A" ? m.cable.a : m.cable.b);
      await refresh();
      if (still()) void select(r.id);
      const now = cables.value.find((c) => c.id === r.id);
      if (r.changed && now) told(t("wiring.moved", { cable: t("wiring.this_cable"), port: where }), () => void moveTo({ cable: now, side: m.side }, { port_id: r.from_port_id }, old));
      return;
    }
    const r = await Wiring.moveEnd(m.cable.id, m.side, to);
    landShow.value = false;
    await refresh();
    if (still()) void select(m.cable.id);
    if (!r.changed) return;
    const back = r.from_port_id;
    told(t("wiring.moved", { cable: m.cable.label || t("wiring.this_cable"), port: where }), back ? () => void moveTo(m, { port_id: back }, endText(m.side === "A" ? m.cable.a : m.cable.b)) : null);
  } catch (e) { msg.error(apiErrMsg(e)); } finally { saving.value = false; }
}
async function landOk() {
  const l = landing.value!, id = asPort.value[0], still = here();
  saving.value = true;
  if (id) { try { await Physical.updatePort(id, { model_port: l.hole.key } as never); } catch (e) { msg.error(apiErrMsg(e)); saving.value = false; return; } }
  await moveTo(l, id ? { port_id: id } : ref_(l.hole, newName.value[0]), id ? l.hole.name : `${deviceName.value.get(l.hole.device) ?? ""} ${l.hole.key.startsWith("@") ? newName.value[0].trim() || l.hole.name : l.hole.name}`, still);
}
/** 選到的線有哪幾端可以改接（另一端是外部、看不到的裝置也可以換成這裡的孔） */
const plugEnds = computed(() => { const c = current.value; return c ? ([["A", c.a], ["B", c.b]] as const).filter(([, e]) => e?.kind !== "no_permission").map(([side, e]) => ({ side, text: shortPort(endText(e)) })) : []; });
const boxOf = (h: Hole) => picture.value.stage.panels.flatMap((p) => p.boxes).find((b) => b.holes.some((x) => x.id === h.id))!;
const pairs = computed(() => { const j = joining.value; return j ? j.runs[0].slice(0, count.value ?? 1).map((a, i) => [a, j.runs[1][i]] as const) : []; });

/** 起點選好、正在改接或指定孔時，哪些孔可以接：電源接插座、網路孔接網路孔 */
function fits(h: Hole): boolean {
  if (placing.value) return canKind(placing.value.port, h);
  const m = moving.value, s = powerSide(h);
  if (m) return m.cable.power ? s === (m.side === "A" ? "out" : "in") : !s;
  const a = from.value && powerSide(from.value);
  return !from.value || from.value.id === h.id || (a ? !!s && s !== a && h.device !== from.value.device : !s);
}
const canKind = (p: WiringPort, h: Hole) => powerSide(h) === (p.type === "outlet" ? "out" : p.type === "power" ? "in" : null);
/** 電力線沒有別的欄位要填：點完兩個孔就接好，可以馬上復原 */
async function plugIn(a: Hole, b: Hole) {
  const [out, into] = powerSide(a) === "out" ? [a, b] : [b, a], still = here();
  saving.value = true;
  try {
    const id = await Wiring.plug(ref_(out), ref_(into));
    await refresh();
    if (still()) void select(id);
    told(t("wiring.connected", { n: 1 }), () => void unplug(id));
  } catch (e) { msg.error(apiErrMsg(e)); } finally { saving.value = false; }
}
async function unplug(id: string) { try { await Wiring.unplug(id); if (picked.value === id) await select(null); await refresh(); msg.success(t("common.deleted")); } catch (e) { msg.error(apiErrMsg(e)); } }

async function onHole(h: Hole) {
  if (placing.value) {
    const p = placing.value;
    if (h.device !== p.port.device_id) { msg.warning(t("wiring.place_other", { device: p.device })); return; }
    if (!canPin(p.port, h)) { msg.warning(t("wiring.place_taken", { port: nameOf(h) })); return; }
    placing.value = null; await pin(p.port, h);
    return;
  }
  const c = h.port && usedPorts.value.get(h.port.id);
  if (moving.value) {
    const p = loosePort(moving.value);
    if (p && canPin(p, h)) { moving.value = null; await pin(p, h); return; }
    if (c && c.id === moving.value.cable.id && h.port!.id === seat(moving.value.side === "A" ? c.a : c.b)) { moving.value = null; return; }
    if (c) { msg.warning(t("wiring.port_busy", { port: holeText(h) })); return; }
    if (!fits(h)) { msg.warning(t("wiring.kind_mix")); return; }
    const m = moving.value, wall = m.cable.power && m.side === "A" && m.cable.a?.kind === "outlet" ? m.cable.a.port_id : null;
    // 只登錄在迴路上的插座（A-01）放到 PDU 還沒登錄的孔：就是它，線與迴路都不變
    if (wall && !h.port) { moving.value = null; saving.value = true; try { const before = await Wiring.placePower("outlet", wall, { device_id: h.device, model_port: h.key }); await refresh(); told(t("wiring.pinned", { port: m.cable.a!.port_name, hole: h.name }), () => Wiring.placePower("outlet", wall, null, before).then(refresh)); } catch (e) { msg.error(apiErrMsg(e)); } finally { saving.value = false; } return; }
    await land(m, h); return;
  }
  if (c) { if (from.value) msg.warning(t("wiring.port_busy", { port: holeText(h) })); else void select(c.id); return; }
  if (!canEdit.value) { onDevice(h.device); return; }
  if (!from.value) { void select(null); focus.value = null; from.value = h; return; }
  if (from.value.id === h.id) { from.value = null; return; }
  if (!fits(h)) { msg.warning(t(powerSide(h) && powerSide(from.value) ? "wiring.power_need_outlet" : "wiring.kind_mix")); return; }
  if (powerSide(h)) { const a = from.value; from.value = null; await plugIn(a, h); return; }
  const a = from.value, ahead = [a, h].map((x) => runFrom(boxOf(x), x, (q) => busy.value.has(q.id))), max = Math.min(...ahead.map((x) => x.length));
  // 同一排裡接兩個孔（自己接自己）不能整排接：會用到同一個孔
  joining.value = { a, b: h, runs: ahead, max: a.device === h.device && boxOf(a).id === boxOf(h).id && a.group === h.group ? 1 : Math.max(1, max) };
  count.value = 1; asPort.value = [null, null]; newName.value = [a.name, h.name]; attrs.value = { ...attrs.value, type: [a, h].some((x) => /;q?sfp$/.test(x.group)) ? "fiber-mm" : [a, h].some((x) => /;sas$/.test(x.group)) ? null : "cat6", label: "", description: "", length_m: null };
  from.value = null; joinShow.value = true;
}
/** 這個孔還沒登錄，但這台有登錄了卻看不出是哪一孔的埠：讓使用者選「就是那一個」，不然會多建一個重複的 */
const spare = (h: Hole) => (h.port || powerSide(h) ? [] : unplaced.value.filter((x) => x.port.device_id === h.device && !x.used && !x.guess && x.port.type !== "rear" && x.port.type !== "front").map((x) => ({ value: x.port.id, label: x.port.name })));
const asOpts = computed(() => { const j = joining.value; return j ? [j.a, j.b].map((h) => ({ hole: h, opts: spare(h) })) : []; });
const ref_ = (h: Hole, name?: string): EndRef => (h.port ? { port_id: h.port.id } : { device_id: h.device, model_port: h.key, ...(h.key.startsWith("@") ? { name: name?.trim() || h.name } : {}) });
/** 型號資料沒有名稱的孔：接線時可以順手取名 */
const newName = ref<string[]>(["", ""]);
const unnamed = computed(() => { const j = joining.value; return j && (count.value ?? 1) === 1 ? [j.a, j.b].map((hole, i) => ({ hole, i })).filter((x) => !x.hole.port && x.hole.key.startsWith("@") && !asPort.value[x.i]) : []; });
async function connect() {
  const j = joining.value, still = here();
  if (!j) return;
  saving.value = true;
  try {
    const ids: (string | null)[] = count.value === 1 ? asPort.value : [null, null];
    for (const [i, h] of [j.a, j.b].entries()) if (ids[i]) await Physical.updatePort(ids[i]!, { model_port: h.key } as never);
    const v = attrs.value, many = pairs.value.length > 1;
    const made = await Wiring.connect({ links: pairs.value.map(([a, b], i) => ({ a: ids[0] ? { port_id: ids[0] } : ref_(a, many ? undefined : newName.value[0]), b: ids[1] ? { port_id: ids[1] } : ref_(b, many ? undefined : newName.value[1]), label: nextLabel(v.label, i, many) })),
      type: v.type || null, color: v.color.trim() || null, length_m: v.length_m, description: v.description.trim() || null, status: v.status });
    joinShow.value = false;
    await refresh();
    told(t("wiring.connected", { n: made.length }), () => takeOff(made));
    if (still()) void select(made[0] ?? null);
  } catch (e) { msg.error(apiErrMsg(e)); } finally { saving.value = false; }
}

/** 復原剛接的這一批：一次全部拿掉；中途失敗也重讀，畫面上剩下的就是還在的 */
async function takeOff(ids: string[]) {
  try { for (const id of ids) { await Physical.deleteCable(id); if (picked.value === id) await select(null); } msg.success(t("common.deleted")); } finally { await refresh(); }
}

// ─── 編輯與刪除 ───
const editing = ref(false), edit = ref<CableAttrs>(blankCableAttrs());
function openEdit() { const c = current.value!; edit.value = { type: c.type, label: c.label ?? "", color: c.color ?? "", length_m: c.length_m, description: c.description ?? "", status: c.status }; editing.value = true; }
async function saveEdit() {
  saving.value = true;
  try {
    const v = edit.value;
    await Physical.updateCable(picked.value!, { type: v.type || null, label: v.label.trim() || null, color: v.color.trim() || null, length_m: v.length_m, description: v.description.trim() || null, status: v.status });
    editing.value = false; await refresh(); msg.success(t("common.saved"));
    if (picked.value && !current.value) void select(null);
  } catch (e) { msg.error(apiErrMsg(e)); } finally { saving.value = false; }
}
async function remove() {
  const id = picked.value!;
  try { await Physical.deleteCable(id); if (picked.value === id) await select(null); await refresh(); msg.success(t("common.deleted")); } catch (e) { msg.error(apiErrMsg(e)); }
}

// ─── 匯出 ───
const { exporting, run } = useExportBusy();
const formats = computed(() => [{ label: "SVG", key: "svg" }, { label: "PNG", key: "png" }, { label: "draw.io", key: "drawio" }, { type: "divider", key: "d1" },
  { label: "CSV", key: "csv" }, { label: "Excel (.xlsx)", key: "xlsx" }, { label: "OpenDocument (.ods)", key: "ods" }, { label: "Markdown (.md)", key: "md" }, { label: t("export.fmt_txt"), key: "txt" }]);
const rackText = (e: WiringEnd | null) => (e?.rack_name ? rackSpotText(e.rack_name, e.rack_kind, e.u_position, t) : "");
/** 清單：現在列出來的線（種類、搜尋、選到的設備都照畫面） */
function exportList(fmt: ExportFormat, name: string, title: string) {
  const cols: ExportColumn[] = [
    { key: "kind", label: t("wiring.col_kind"), value: (c) => t(c.power ? "wiring.kind_power" : "wiring.kind_net") }, { key: "label", label: t("physical.cable_label") },
    { key: "from", label: t("wiring.col_from"), value: (c) => c.a?.device_name ?? (c.a?.kind === "outlet" ? c.a.feed ?? "" : c.a && c.a.kind !== "port" ? endText(c.a) : "") }, { key: "from_port", label: t("wiring.col_from_port"), value: (c) => c.a?.port_name ?? "" }, { key: "from_rack", label: t("wiring.col_from_rack"), value: (c) => rackText(c.a) },
    { key: "to", label: t("wiring.col_to"), value: (c) => c.b?.device_name ?? (c.b && c.b.kind !== "port" ? endText(c.b) : "") }, { key: "to_port", label: t("wiring.col_to_port"), value: (c) => c.b?.port_name ?? "" }, { key: "to_rack", label: t("wiring.col_to_rack"), value: (c) => rackText(c.b) },
    { key: "type", label: t("cols.type"), value: (c) => (c.power ? "" : c.type ?? "") }, { key: "color", label: t("physical.cable_color"), value: (c) => c.color ?? "", fill: (c) => (c.power ? colorOf(c as WiringCable) : cableColor(c.color, c.type)) },
    ...(hasVlan.value && layer.value !== "power" ? [{ key: "vlan", label: "VLAN", value: (c: Record<string, any>) => (c.power ? "" : vlanText(c as WiringCable)) }] : []), { key: "length_m", label: t("physical.cable_length_m") },
    ...(layer.value === "net" ? [] : [{ key: "feed", label: t("wiring.col_feed"), value: (c: Record<string, any>) => c.a?.feed ?? "" }]),
    { key: "status", label: t("common.status"), value: (c) => t(`physical.cable_status_${c.status}`) }, { key: "description", label: t("sections.description") },
  ];
  exportTable(fmt, name, cols, listed.value, title);
}
function onExport(fmt: string) {
  void run(async () => {
    const copy = canvas.value?.snapshot(), { w, h, panels, text: size } = picture.value.stage, title = diagrams.value.map((d) => d.name).join(", ");
    const name = `wiring-${diagrams.value.map((d) => d.name).join("-")}${layer.value === "power" ? "-power" : ""}`.replace(/[\\/:*?"<>|\s]+/g, "_").slice(0, 120);
    if (["csv", "xlsx", "ods", "md", "txt"].includes(fmt)) { exportList(fmt as ExportFormat, name, `${t("wiring.title")} ${title}`); return; }
    if (fmt === "drawio") {
      const wires = canvasWires.value.map((x, i) => { const { c, a, b } = picture.value.list[i]; return { drawn: x.drawn, color: x.color, planned: x.planned, power: x.power, tag: x.tag, on: [a.device, b?.device ?? null] as [string, string | null], data: { cable: c.label ?? "", from: endText(c.a), to: endText(c.b), cable_type: c.power ? t("wiring.kind_power") : c.type ?? "", length: c.length_m != null ? `${c.length_m} m` : "" } }; });
      const xml = buildWiringDrawio({ title, panels, wires, text: size, caption: (p) => `${p.name} · ${t(`racks.face_${p.face}`)}`, colors: (p) => { const f = finish.value[p.rack], q = finishColors(f?.kind, f?.finish); return { shell: q.side ?? "#e6e9ed", edge: q.edge ?? "#888888", inner: q.inner ?? "#f1f3f5" }; } });
      saveBlob(`${name}.drawio`, new Blob([xml], { type: "application/xml" }), "application/xml", { source: "rack-wiring" }); return;
    }
    if (!copy) return;
    copy.querySelectorAll("[data-hole], [data-tool]").forEach((x) => x.remove());
    for (const x of copy.querySelectorAll(".wc-halo")) for (const [k, v] of [["stroke", "#ffffff"], ["stroke-linejoin", "round"], ["paint-order", "stroke"]]) x.setAttribute(k, v);     // 樣式表不會跟著檔案走
    copy.setAttribute("width", String(w)); copy.setAttribute("height", String(h)); copy.style.color = "#1f2329";
    const bg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
    bg.setAttribute("width", String(w)); bg.setAttribute("height", String(h)); bg.setAttribute("fill", "#ffffff"); copy.prepend(bg);
    const text = new XMLSerializer().serializeToString(copy).replace(/ data-v-[0-9a-f]+=""/g, ""), png = fmt === "png" ? await svgToPng(text, w, h) : null;
    const blob = fmt === "svg" ? new Blob([text], { type: "image/svg+xml" }) : png;
    if (blob) saveBlob(`${name}.${fmt}`, blob, blob.type, { source: "rack-wiring" });
  });
}

function onKey(e: KeyboardEvent) { if (e.key === "Escape" && !joinShow.value && !editing.value && !landShow.value) clear(); }
/** AI 對話剛照規劃接了一批線：圖上馬上看得到 */
const onAi = (e: Event) => { if ((e as CustomEvent<{ tool: string }>).detail?.tool === "apply_cabling" && chosen.value.length) void refresh(); };
onMounted(() => { window.addEventListener("keydown", onKey); window.addEventListener("jt:ai-action", onAi); });
onBeforeUnmount(() => { window.removeEventListener("keydown", onKey); window.removeEventListener("jt:ai-action", onAi); });
const finish = computed(() => Object.fromEntries(diagrams.value.map((d) => [d.rack_id, { kind: d.kind, finish: d.finish }])));
</script>

<template>
  <div ref="card"><n-card>
    <template #header>
      <n-space align="center" :wrap-item="false"><n-icon :size="18"><CableInferIcon /></n-icon><span>{{ t("wiring.title") }}</span></n-space>
    </template>
    <template #header-extra>
      <n-button v-if="admin && chosen.length" size="small" :type="editOn ? 'primary' : 'success'" :secondary="!editOn" style="margin-right: 10px" data-testid="wiring-mode" @click="toggleEdit"><template #icon><n-icon><component :is="editOn ? CheckIcon : EditIcon" /></n-icon></template>{{ t(editOn ? "wiring.edit_done" : "common.edit") }}</n-button>
      <n-button size="small" data-testid="wiring-back" @click="router.push({ name: 'racks', query: chosen.length ? { rack: chosen[0] } : {} })"><template #icon><n-icon><RacksIcon /></n-icon></template>{{ t("wiring.to_racks") }}</n-button>
    </template>
    <div class="wr-bar">
      <n-select :value="chosen" multiple filterable :options="rackOpts" :render-label="rackLabel" :render-tag="rackTag" :filter="rackMatch" :placeholder="t('wiring.pick_racks')" max-tag-count="responsive" class="wr-racks" data-testid="wiring-racks" @update:value="onRacks" />
      <n-radio-group v-model:value="face" size="small" data-testid="wiring-face">
        <n-radio-button value="front">{{ t("racks.face_front") }}</n-radio-button><n-radio-button value="rear">{{ t("racks.face_rear") }}</n-radio-button><n-radio-button value="both">{{ t("wiring.both") }}</n-radio-button>
      </n-radio-group>
      <n-radio-group :value="layer" size="small" data-testid="wiring-layer" @update:value="onLayer">
        <n-radio-button value="net">{{ t("wiring.layer_net") }}</n-radio-button><n-radio-button value="power">{{ t("wiring.layer_power") }}</n-radio-button><n-radio-button value="all">{{ t("wiring.layer_all") }}</n-radio-button>
      </n-radio-group>
      <!-- 畫法：看圖時收起來；沒有編輯權的人沒有編輯模式，一直看得到 -->
      <template v-if="canEdit || !admin">
      <label class="wr-opt">{{ t("wiring.shape") }}<n-select v-model:value="shape" :options="shapeOpts" :consistent-menu-width="false" data-testid="wiring-shape" /></label>
      <label class="wr-opt">{{ t("wiring.side") }}<n-select v-model:value="side" :options="sideOpts" :consistent-menu-width="false" data-testid="wiring-side" /></label>
      <label v-if="picture.crossing.size" class="wr-opt">{{ t("wiring.cross") }}<n-select v-model:value="cross" :options="crossOpts" :consistent-menu-width="false" data-testid="wiring-cross" /></label>
      </template>
      <label v-if="hasVlan && layer !== 'power'" class="wr-opt">{{ t("wiring.tint") }}<n-select v-model:value="tint" :options="tintOpts" :consistent-menu-width="false" data-testid="wiring-tint" /></label>
      <span class="wr-opt"><zoom-slider :value="zoom" :min="0.1" :width="90" @update:value="(v: number) => (own = v)" /><n-button v-if="own != null" size="small" data-testid="wiring-fit" @click="own = null"><template #icon><n-icon><FitIcon /></n-icon></template>{{ t("wiring.fit") }}</n-button></span>
      <n-dropdown trigger="click" :options="formats" :disabled="exporting || !diagrams.length" @select="onExport"><n-button size="small" :loading="exporting" :disabled="exporting || !diagrams.length" data-testid="wiring-export"><template #icon><n-icon><ExportIcon /></n-icon></template>{{ t("common.export") }}</n-button></n-dropdown>
    </div>
    <n-alert v-if="failed" type="error" :bordered="false" style="margin-top: 12px">{{ failed }}</n-alert>
    <n-spin :show="loading">
      <div ref="main" class="wr-main" :class="{ 'wr-main--wide': !listOpen }" :style="fill.height.value ? { '--wr-h': `${fill.height.value}px` } : undefined">
        <n-empty v-if="!chosen.length" :description="t('wiring.pick_racks')" class="wr-empty" />
        <template v-else><div class="wr-stage">
          <div v-if="keys.length || powerKeys.length || colorKeys.length" class="wr-keys" data-testid="wiring-keys"><span v-for="k in colorKeys" :key="k.color" data-key="color"><span class="wr-dash" :style="{ background: k.color }" />{{ k.name }}</span><span v-for="k in powerKeys" :key="k.name" data-key="source"><span class="wr-dot" :style="{ background: k.color, margin: 0 }" />{{ k.name }}</span><span v-for="k in keys" :key="k" :data-key="k"><svg :width="k === 'edge' ? 20 : k === 'guess' ? 14 : 26" :height="k === 'edge' ? 20 : 14" :viewBox="k === 'edge' ? '3.2 -2.8 19.6 19.6' : k === 'guess' ? '6 0 14 14' : '0 0 26 14'" aria-hidden="true">
            <template v-if="k === 'guess'"><circle cx="13" cy="7" r="6" fill="#f0a020" /><text x="13" y="7.4" font-size="10" font-weight="700" fill="#fff" text-anchor="middle" dominant-baseline="central">?</text></template>
            <wiring-loose-end v-else-if="k === 'edge'" :x="13" :y="7" color="#2f7de1" />
            <template v-else><path d="M1 7H25" stroke="#2f7de1" stroke-width="3.4" stroke-linecap="round" :stroke-dasharray="k === 'planned' ? '6 5' : undefined" /><path v-if="k === 'auto'" d="M4 7H24" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-dasharray="0.1 6" /></template></svg>{{ t(k === "edge" && canEdit ? "wiring.key_edge_edit" : `wiring.key_${k}`) }}</span></div>
          <wiring-canvas ref="canvas" :panels="picture.stage.panels" :w="picture.stage.w" :h="picture.stage.h" :text="picture.stage.text" :zoom="zoom" :wires="canvasWires" :lit="lit" :hot="hot" :focus="picked ? null : focus" :fits="fits" @device="onDevice" :from="from" :busy="busy" :placing="!!placing" :moving="movingAt" :seek="seek" @plug="onPlug" @unplug="moving = null"
                         :can-edit="canEdit" :links="links" :finish="finish" :tips="tips" @hole="onHole" @cable="pickCable" @hover="hot = $event" @drag="onDrag" @drop="onDrop" @board="openBoard" />
          <!-- 平常的說明一直佔著位置，操作中的提示蓋在上面：提示換字時圖不能跟著上下跳，不然拖到一半孔就跑掉 -->
          <div class="wr-msg" :class="{ 'wr-msg--on': from || placing || moving }" data-testid="wiring-message">
            <KeyHint class="wr-hint0" :text="canEdit ? t('wiring.hint_edit') : t('wiring.hint_view')" />
            <div v-if="from || placing || moving" class="wr-now">
              <span><template v-if="placing">{{ t("wiring.place_now", { device: placing.device, port: placing.port.name }) }}</template>
              <template v-else-if="from">{{ t("wiring.pick_second", { port: holeText(from) }) }}</template>
              <template v-else-if="moving">{{ t(loosePort(moving) ? "wiring.pin_now" : "wiring.move_now", { port: shortPort(endText(moving.side === "A" ? moving.cable.a : moving.cable.b)) }) }}</template></span>
              <n-button size="tiny" @click="clear"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
            </div>
          </div>
        </div>
        <button type="button" class="wr-fold" :title="t(listOpen ? 'wiring.list_hide' : 'wiring.list_show')" :aria-label="t(listOpen ? 'wiring.list_hide' : 'wiring.list_show')" :aria-expanded="listOpen" data-testid="wiring-list-toggle" @click="listOpen = !listOpen"><n-icon :size="14" :class="{ 'wr-fold__back': !listOpen }"><ChevronRightIcon /></n-icon></button>
        <div v-if="listOpen || current || focus" class="wr-side">
          <div v-if="current" class="wr-cur" data-testid="wiring-current">
            <div class="wr-cur__h"><span class="wr-dot" :style="{ background: colorOf(current) }" />{{ titleOf(current) }}</div>
            <div class="wr-cur__m">{{ [current.power ? t("wiring.kind_power") : current.type, current.power && current.a?.kind === "port" && current.a.feed ? `${t("wiring.col_feed")} ${current.a.feed}` : "", current.length_m != null ? `${current.length_m} m` : "", t(`physical.cable_status_${current.status}`), current.source === "auto" ? t("cable_infer.source_auto") : ""].filter(Boolean).join(" · ") }}</div>
            <div v-if="hidden" class="wr-cur__m">{{ t("wiring.other_face") }}</div>
            <n-space v-if="canEdit" :size="6" style="margin: 8px 0">
              <n-button v-if="!current.power" size="tiny" type="success" secondary data-testid="wiring-edit" @click="openEdit"><template #icon><n-icon><EditIcon /></n-icon></template>{{ t("common.edit") }}</n-button>
              <n-button v-if="current.route" size="tiny" data-testid="wiring-auto" @click="saveRoute(current.id, {})"><template #icon><n-icon><RestoreIcon /></n-icon></template>{{ t("wiring.back_auto") }}</n-button>
              <n-popconfirm v-if="current.power" @positive-click="unplug(current.id)"><template #trigger><n-button size="tiny" type="error" secondary data-testid="wiring-unplug"><template #icon><n-icon><DeleteIcon /></n-icon></template>{{ t("wiring.unplug") }}</n-button></template>{{ t("wiring.unplug_ask") }}</n-popconfirm>
              <n-popconfirm v-else @positive-click="remove"><template #trigger><n-button size="tiny" type="error" secondary data-testid="wiring-delete"><template #icon><n-icon><DeleteIcon /></n-icon></template>{{ t("common.delete") }}</n-button></template>{{ t("common.confirm_delete") }}</n-popconfirm>
            </n-space>
            <n-space v-if="canEdit" :size="6" style="margin-bottom: 8px"><n-button v-for="x in plugEnds" :key="x.side" size="tiny" :type="moving?.side === x.side ? 'primary' : undefined" :data-testid="`wiring-move-${x.side}`" @click="from = null; placing = null; moving = moving?.side === x.side ? null : { cable: current, side: x.side }"><template #icon><n-icon><MoveIcon /></n-icon></template>{{ t("wiring.move_end", { port: x.text }) }}</n-button></n-space>
            <label v-if="canEdit && picture.crossing.has(current.id)" class="wr-opt" style="margin-bottom: 8px">{{ t("wiring.cross_this") }}<n-select :value="current.route?.cross ?? 'auto'" size="tiny" :options="crossOpts.map((x) => (x.value === 'auto' ? { ...x, label: t('wiring.cross_same') } : x))" :consistent-menu-width="false" data-testid="wiring-cross-this" @update:value="(v: CrossMode) => saveRoute(current!.id, { ...(current!.route ?? {}), cross: v === 'auto' ? null : v })" /></label>
            <trace-path v-if="path" :trace="path" />
          </div>
          <div v-else-if="focus" class="wr-cur" data-testid="wiring-device">
            <div class="wr-cur__h">{{ t("wiring.device_lines", { device: deviceName.get(focus) ?? "" }) }}</div>
            <n-space :size="6" style="margin-top: 8px"><n-button size="tiny" data-testid="wiring-device-all" @click="focus = null"><template #icon><n-icon><RestoreIcon /></n-icon></template>{{ t("wiring.device_all") }}</n-button>
              <n-button size="tiny" @click="router.push({ name: 'device-detail', params: { id: focus }, query: { from: 'rack', rack: chosen[0] } })"><template #icon><n-icon><LinkIcon /></n-icon></template>{{ t("wiring.device_open") }}</n-button></n-space>
          </div>
          <template v-if="listOpen"><n-input v-model:value="query" size="small" clearable :placeholder="t('wiring.search')" data-testid="wiring-search"><template #prefix><n-icon><SearchIcon /></n-icon></template></n-input>
          <div class="wr-cap">{{ t("wiring.cables", { n: listed.length }) }}<n-checkbox v-model:checked="onlyHere" size="small">{{ t("wiring.only_here") }}</n-checkbox></div>
          <div class="wr-list" data-testid="wiring-list">
            <button v-for="c in listed" :key="c.id" type="button" class="wr-row" :class="{ 'wr-row--on': c.id === picked }" :data-cable-row="c.id" @click="show(c.id === picked ? null : c.id)" @mouseenter="hot = c.id" @mouseleave="hot = null">
              <span class="wr-dot" :style="{ background: colorOf(c) }" />
              <span class="wr-row__t"><b v-if="c.label">{{ c.label }}</b><span :title="`${endText(c.a)} ↔ ${endText(c.b)}`">{{ shortPort(endText(c.a)) }} ↔ {{ shortPort(endText(c.b)) }}</span></span>
              <n-tag v-if="c.status === 'planned'" size="tiny" type="warning" :bordered="false">{{ t("physical.cable_status_planned") }}</n-tag>
              <n-tag v-if="c.source === 'auto'" size="tiny" type="info" :bordered="false">{{ t("cable_infer.source_auto") }}</n-tag>
            </button>
            <div v-if="!listed.length" class="wr-none">{{ t(shownCables.length ? "wiring.no_match" : layer === "power" ? (canEdit ? "wiring.empty_power_edit" : "wiring.empty_power") : canEdit ? "wiring.empty_edit" : admin ? "wiring.empty_admin" : "wiring.empty") }}</div>
          </div>
          <template v-if="unplaced.length && canEdit">
            <div class="wr-cap">{{ t("wiring.unplaced", { n: unplaced.length }) }}</div>
            <div class="wr-hint">{{ t("wiring.unplaced_hint") }}</div>
            <div class="wr-list wr-list--s" data-testid="wiring-unplaced">
              <button v-for="u in unplaced" :key="u.port.id" type="button" class="wr-row" :class="{ 'wr-row--on': placing?.port.id === u.port.id }" @click="from = null; moving = null; placing = placing?.port.id === u.port.id ? null : u">
                <n-icon><PinIcon /></n-icon><span class="wr-row__t"><span>{{ u.device }} {{ u.port.name }}</span></span><n-tag v-if="u.guess" size="tiny" type="info" :bordered="false" :title="t('wiring.guessed_hint')">{{ t("wiring.guessed") }}</n-tag><n-tag v-if="u.used" size="tiny" :bordered="false">{{ t("wiring.has_cable") }}</n-tag>
              </button>
            </div>
          </template></template>
        </div></template>
      </div>
    </n-spin>

    <n-modal v-model:show="joinShow" preset="card" :title="t('wiring.connect')" style="max-width: 520px" data-testid="wiring-connect">
      <template v-if="joining">
        <div class="wr-pair" data-testid="wiring-pair">{{ holeText(joining.a) }} ↔ {{ holeText(joining.b) }}</div>
        <n-form label-placement="top" size="small">
          <n-form-item v-if="joining.max > 1" :label="t('wiring.count')">
            <div style="width: 100%"><n-input-number v-model:value="count" :min="1" :max="joining.max" style="width: 140px" data-testid="wiring-count" />
              <div class="wr-hint">{{ (count ?? 1) > 1 ? t("wiring.count_to", { a: nameOf(pairs[pairs.length - 1][0]), b: nameOf(pairs[pairs.length - 1][1]) }) : t("wiring.count_hint", { n: joining.max }) }}</div></div>
          </n-form-item>
          <template v-if="(count ?? 1) === 1"><n-form-item v-for="(x, i) in asOpts.filter((o) => o.opts.length)" :key="x.hole.id" :label="t('wiring.as_port', { hole: holeText(x.hole) })">
            <n-select v-model:value="asPort[x.hole === joining.a ? 0 : 1]" :options="x.opts" clearable filterable :placeholder="t('wiring.as_new', { port: x.hole.name })" :data-testid="`wiring-as-${i}`" />
          </n-form-item></template>
          <n-form-item v-for="x in unnamed" :key="`n${x.i}`" :label="t('wiring.name_port', { hole: holeText(x.hole) })"><n-input v-model:value="newName[x.i]" maxlength="128" :placeholder="x.hole.name" :data-testid="`wiring-name-${x.i}`" /></n-form-item>
          <cable-attr-fields v-model="attrs" creating />
        </n-form>
      </template>
      <template #footer><n-space justify="end">
        <n-button @click="joinShow = false"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
        <n-button type="primary" :loading="saving" :disabled="saving || !pairs.length" data-testid="wiring-connect-ok" @click="connect"><template #icon><n-icon><PlusIcon /></n-icon></template>{{ t("wiring.connect_n", { n: pairs.length }) }}</n-button>
      </n-space></template>
    </n-modal>
    <BoardPickerModal v-if="boardFor" v-model:show="boardShow" :device-id="boardFor.device" :bay="boardFor.bay" @done="fitted" />
    <CardPickerModal v-if="cardFor" v-model:show="cardShow" :device-id="cardFor.device" :bay="cardFor.bay" :cards="cardFor.cards" :model="cardFor.model" :side="cardFor.side" @done="fitted" />
    <n-modal v-model:show="landShow" preset="card" :title="t('wiring.move_title')" style="max-width: 480px" data-testid="wiring-land">
      <template v-if="landing">
        <div class="wr-pair">{{ shortPort(endText(landing.side === "A" ? landing.cable.a : landing.cable.b)) }} → {{ holeText(landing.hole) }}</div>
        <n-form label-placement="top" size="small">
          <n-form-item v-if="spare(landing.hole).length" :label="t('wiring.as_port', { hole: holeText(landing.hole) })"><n-select v-model:value="asPort[0]" :options="spare(landing.hole)" clearable filterable :placeholder="t('wiring.as_new', { port: landing.hole.name })" data-testid="wiring-land-as" /></n-form-item>
          <n-form-item v-if="!asPort[0] && landing.hole.key.startsWith('@')" :label="t('wiring.name_port', { hole: holeText(landing.hole) })"><n-input v-model:value="newName[0]" maxlength="128" :placeholder="landing.hole.name" data-testid="wiring-land-name" /></n-form-item>
        </n-form>
      </template>
      <template #footer><n-space justify="end">
        <n-button @click="landShow = false"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
        <n-button type="primary" :loading="saving" :disabled="saving" data-testid="wiring-land-ok" @click="landOk"><template #icon><n-icon><MoveIcon /></n-icon></template>{{ t("wiring.move_title") }}</n-button>
      </n-space></template>
    </n-modal>
    <n-modal v-model:show="editing" preset="card" :title="t('physical.edit_cable')" style="max-width: 520px">
      <n-form label-placement="top" size="small"><cable-attr-fields v-model="edit" /></n-form>
      <template #footer><n-space justify="end">
        <n-button @click="editing = false"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
        <n-button type="primary" :loading="saving" :disabled="saving" data-testid="wiring-edit-ok" @click="saveEdit"><template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}</n-button>
      </n-space></template>
    </n-modal>
  </n-card></div>
</template>

<style scoped>
.wr-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 14px; }
.wr-racks { width: 260px; max-width: 100%; }
.wr-opt { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; white-space: nowrap; }
.wr-opt :deep(.n-select) { min-width: 116px; }
.wr-main { position: relative; display: grid; grid-template-columns: minmax(0, 1fr) 20px 320px; grid-template-rows: minmax(0, 1fr); margin-top: 12px; height: var(--wr-h, 70vh); }
.wr-main--wide { grid-template-columns: minmax(0, 1fr) 20px; }
.wr-fold { align-self: center; justify-self: center; display: grid; place-items: center; width: 14px; height: 56px; padding: 0; border: 1px solid rgba(127, 127, 127, 0.3); border-radius: 7px; background: none; color: inherit; cursor: pointer; }
.wr-fold:hover { background: rgba(127, 127, 127, 0.14); }
.wr-fold__back { transform: rotate(180deg); }
.wr-main--wide .wr-side { position: absolute; z-index: 3; top: 34px; right: 40px; width: 320px; max-width: calc(100% - 60px); max-height: calc(100% - 90px); border: 1px solid rgba(127, 127, 127, 0.28); border-radius: 6px; background: v-bind("theme.popoverColor"); box-shadow: 0 4px 18px rgba(0, 0, 0, 0.22); }
.wr-main--wide .wr-side::after { content: none; }
.wr-empty { grid-column: 1 / -1; align-self: center; }
.wr-stage { display: flex; flex-direction: column; min-width: 0; min-height: 0; }
.wr-stage :deep(.wc-wrap) { flex: 1 1 0; min-height: 0; border: 1px solid var(--n-border-color, rgba(127, 127, 127, 0.25)); border-radius: 6px; }
.wr-msg { position: relative; flex: none; display: flex; align-items: center; gap: 10px; min-height: 26px; margin: 4px 0 -12px; padding: 0 10px; border-radius: 5px; font-size: 13px; }
.wr-hint0 { margin-left: -10px; }                                              /* 左右留白是給操作中的底色用的，平常的說明跟圖對齊 */
.wr-msg--on > :not(.wr-now) { visibility: hidden; }
.wr-now { position: absolute; inset: 0; display: flex; align-items: center; gap: 10px; padding: 0 10px; }
.wr-now > span { min-width: 0; overflow: hidden; line-height: 1.3; max-height: 100%; }
.wr-keys { display: flex; flex: none; flex-wrap: wrap; gap: 4px 16px; margin-bottom: 8px; font-size: 12.5px; opacity: 0.85; }
.wr-dash { width: 20px; height: 4px; border-radius: 2px; }
.wr-keys > span { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
.wr-msg--on { background: rgba(24, 160, 88, 0.14); font-weight: 600; }
.wr-side { display: flex; flex-direction: column; gap: 8px; min-height: 0; overflow: auto; }
.wr-side > * { flex: none; }
.wr-cur { padding: 10px 12px; border-radius: 6px; background: rgba(32, 128, 240, 0.09); }
.wr-cur__h { font-weight: 600; word-break: break-word; }
.wr-cur__m { margin-top: 2px; font-size: 12.5px; opacity: 0.8; }
.wr-dot { display: inline-block; flex: none; width: 10px; height: 10px; margin-right: 6px; border-radius: 50%; }
.wr-cap { display: flex; justify-content: space-between; align-items: center; font-size: 13px; font-weight: 600; }
.wr-hint { font-size: 12.5px; opacity: 0.75; line-height: 1.5; }
.wr-side > .wr-list { flex: 0 1 auto; }
.wr-side::after { content: ""; flex: none; height: 56px; }                      /* 右下角的 AI 對話按鈕不蓋住最後一列 */
.wr-list { min-height: 40px; overflow: auto; border: 1px solid rgba(127, 127, 127, 0.22); border-radius: 6px; }
.wr-list--s { min-height: 76px; }
.wr-row { display: flex; align-items: center; gap: 6px; width: 100%; padding: 6px 8px; border: 0; border-bottom: 1px solid rgba(127, 127, 127, 0.14); background: none; color: inherit; font: inherit; font-size: 12.5px; text-align: left; cursor: pointer; }
.wr-row:hover:not(:disabled) { background: rgba(127, 127, 127, 0.1); }
.wr-row:disabled { cursor: default; }
.wr-row--on { background: rgba(32, 128, 240, 0.14); }
.wr-row__t { display: flex; flex-direction: column; flex: 1; min-width: 0; word-break: break-word; }
.wr-none { padding: 14px; font-size: 13px; opacity: 0.75; }
.wr-pair { margin-bottom: 12px; font-weight: 600; word-break: break-word; }
@media (max-width: 900px) { .wr-main, .wr-main--wide { grid-template-columns: minmax(0, 1fr); grid-template-rows: none; gap: 10px; height: auto; } .wr-msg { margin-bottom: 0; } .wr-fold { width: 64px; height: 18px; } .wr-fold .n-icon { transform: rotate(-90deg); } .wr-fold .wr-fold__back { transform: rotate(90deg); } .wr-main--wide .wr-side { position: static; width: auto; max-width: none; max-height: none; box-shadow: none; } .wr-stage :deep(.wc-wrap) { flex: none; max-height: 65vh; } .wr-list { max-height: 45vh; } }
</style>
