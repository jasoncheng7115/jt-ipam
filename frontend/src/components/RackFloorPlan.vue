<script setup lang="ts">
/**
 * 機房平面圖：俯視的機房，機櫃照真實大小與朝向擺放。
 *
 * - 地點有設定房間寬深：畫成真實比例（60 公分地板格線、公尺尺標、公分距離）；底圖選用，墊在下面。
 * - 只有底圖、沒設尺寸（舊資料）：照原本的比例與座標顯示，畫面不變；設定尺寸後才是真實大小。
 * - 位置都存成 0..1，機櫃位置、房間尺寸、物件、底圖透明度一起存，同一個版本檢查（別人剛存過回 409）。
 *
 * 檢視：依使用率 / 電力 / 狀態 / 類型上色、搜尋機櫃與裝置、點機櫃看摘要。
 * compact（機房總覽）：點機櫃只送出 select，摘要由外面的面板負責。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { onBeforeRouteLeave, useRouter } from "vue-router";
import { NButton, NDropdown, NIcon, NInput, NSelect, NSpin, useDialog, useMessage } from "naive-ui";
import { apiErrMsg } from "@/api/client";
import { getLocationDevices } from "@/api/basic";
import {
  deleteFloorplan, getFloorLayout, getFloorplanImage, getFloorStats, listRacksByLocation, saveFloorLayout, uploadFloorplan, type FloorLayout, type Rack,
} from "@/api/racks";
import FloorArrangeModal from "@/components/floorplan/FloorArrangeModal.vue";
import FloorCanvas from "@/components/floorplan/FloorCanvas.vue";
import FloorRackPanel from "@/components/floorplan/FloorRackPanel.vue";
import FloorRoomModal from "@/components/floorplan/FloorRoomModal.vue";
import type { SceneRack } from "@/components/floorplan/FloorScene.vue";
import FloorSelectionBar from "@/components/floorplan/FloorSelectionBar.vue";
import FloorTray from "@/components/floorplan/FloorTray.vue";
import KeyHint from "@/components/KeyHint.vue";
import { useExportBusy } from "@/composables/useExportBusy";
import { useFloorplanReplace } from "@/composables/useFloorplanReplace";
import {
  AutoArrangeIcon, CancelIcon, EditIcon, ExportIcon, FitIcon, FLOOR_OBJECT_ICONS, FloorImageIcon, MarqueeIcon, PlusIcon, PrintIcon, RacksIcon, RedoIcon, renderIcon,
  RoomSizeIcon, SaveIcon, SearchIcon, SnapIcon, UndoIcon, UploadIcon, ZoomInIcon, ZoomOutIcon,
} from "@/icons";
import { useUiStore } from "@/stores/ui";
import { exportFloor } from "@/utils/floorExport";
import {
  aabb, alignItems, boundsOf, clampDelta, convertCanvas, distribute, findFree, FloorHistory, footprint, fractionOf, imageCanvas, isFlat, legacySize, lineUp,
  MAX_OBJECTS, newId, OBJECT_SIZES, OBJECT_TYPES, overlapping, roomCanvas, rotateItems, snapMove, suggestRoom, TILE, unitOf,
  type AlignMode, type Canvas, type FloorItem, type FloorObjectType,
} from "@/utils/floorplan";
import { COLOR_BY, colorize, floorTheme, isColorBy, usagePct, type ColorBy, type LegendItem, type RackStat } from "@/utils/floorStyle";
import { metres, noPower, usagePercent, usageText, wattRange, watts } from "@/utils/floorText";
import { rackRowsText, rackTallMm } from "@/utils/rackSlots";
import { cmpNatural } from "@/utils/sort";

const props = defineProps<{ locationId: string; canEdit: boolean; compact?: boolean; /** 匯出的標題與檔名 */ title?: string }>();
const emit = defineEmits<{ (e: "select", rackId: string): void; (e: "open", rackId: string): void }>();

const { t } = useI18n();
const msg = useMessage();
const dialog = useDialog();
const router = useRouter();
const ui = useUiStore();
const replacer = useFloorplanReplace();
const { exporting, run: runExport } = useExportBusy();

// ── 資料 ──
interface State { room: { w: number; h: number } | null; items: FloorItem[]; opacity: number }
const racks = ref<Rack[]>([]);
const stats = ref(new Map<string, RackStat>());
const alertsVisible = ref(false);
const image = ref<{ url: string; blob: Blob; w: number; h: number } | null>(null);
const state = ref<State>({ room: null, items: [], opacity: 100 });
/** 沒設尺寸也沒底圖但有擺過機櫃（底圖被移除了）：先用估的大小顯示，儲存時才寫進去 */
const assumed = ref(false);
// 載入時的版本：存檔時帶回去，別人剛存過會 409（兩個入口編輯同一份座標）
const revision = ref<string | null>(null);
const loading = ref(false), saving = ref(false), uploading = ref(false);
const editing = ref(false);
const saved = ref("");
const dirty = computed(() => editing.value && JSON.stringify(state.value) !== saved.value);
const plan = ref<InstanceType<typeof FloorCanvas> | null>(null);
const fileInput = ref<HTMLInputElement | null>(null);

const canvas = computed<Canvas | null>(() => state.value.room ? roomCanvas(state.value.room.w, state.value.room.h)
  : image.value ? imageCanvas(image.value.w, image.value.h) : null);
const rackById = computed(() => new Map(racks.value.map((r) => [r.id, r])));
const ordered = computed(() => [...racks.value].sort((a, b) => cmpNatural(a.name, b.name)));
const sizeOf = (r: Rack, c: Canvas) => (c.real ? footprint(r) : legacySize(r, c));
const sized = computed(() => ordered.value.map((r) => ({ key: `r:${r.id}`, id: r.id, ...(canvas.value ? sizeOf(r, canvas.value) : footprint(r)) })));
const placedIds = computed(() => new Set(state.value.items.filter((i) => i.kind === "rack").map((i) => i.id)));
const unplaced = computed(() => ordered.value.filter((r) => !placedIds.value.has(r.id)));
const suggested = computed(() => suggestRoom(ordered.value.map((r) => ({ key: r.id, ...footprint(r) }))));
const rowsText = (r: Rack) => rackRowsText(r.u_height, r.kind, t);

let ticket = 0;
async function load() {
  const my = ++ticket, id = props.locationId;
  loading.value = true;
  editing.value = false; selected.value = []; picked.value = null; query.value = "";
  try {
    const [list, layout] = await Promise.all([listRacksByLocation(id), getFloorLayout(id)]);
    const img = layout.has_floor_plan ? await fetchImage(id) : null;
    if (my !== ticket) { if (img) URL.revokeObjectURL(img.url); return; }
    setImage(img);
    racks.value = list; revision.value = layout.revision;
    state.value = build(layout, list);
    void loadStats(my);
  } catch (e) {
    if (my === ticket) msg.error(apiErrMsg(e));
  } finally { if (my === ticket) loading.value = false; }
}
async function loadStats(my: number) {
  try {
    const s = await getFloorStats(props.locationId);
    if (my !== ticket) return;
    stats.value = new Map(s.racks.map((r) => [r.id, r])); alertsVisible.value = s.alerts_visible;
  } catch { /* 沒有狀態資料時平面圖照樣能看，只是沒有使用率 */ }
}
async function fetchImage(id: string) {
  try {
    const { blob, url } = await getFloorplanImage(id);
    const el = new Image(); el.src = url;
    await el.decode();
    return { blob, url, w: el.naturalWidth, h: el.naturalHeight };
  } catch { return null; }
}
function setImage(v: typeof image.value) { if (image.value) URL.revokeObjectURL(image.value.url); image.value = v; }

function build(layout: FloorLayout, list: Rack[]): State {
  const at = list.filter((r) => r.pos_x != null && r.pos_y != null);
  let room = layout.room ? { w: layout.room.width_mm, h: layout.room.depth_mm } : null;
  assumed.value = false;
  if (!room && !image.value && (at.length || layout.objects.length)) {
    const s = suggestRoom(list.map((r) => ({ key: r.id, ...footprint(r) })));
    room = { w: s.w, h: s.h }; assumed.value = true;
  }
  const c = room ? roomCanvas(room.w, room.h) : image.value ? imageCanvas(image.value.w, image.value.h) : null;
  const items: FloorItem[] = c ? [
    ...layout.objects.map((o): FloorItem => ({ key: `o:${o.id}`, kind: "object", id: o.id, type: o.type, label: o.label, flip: !!o.flip, rot: o.rot,
                                               x: o.x * c.w, y: o.y * c.h, w: o.w * c.w, h: o.h * c.h })),
    ...at.map((r): FloorItem => ({ key: `r:${r.id}`, kind: "rack", id: r.id, x: Number(r.pos_x) * c.w, y: Number(r.pos_y) * c.h, rot: r.pos_rot ?? 0, ...sizeOf(r, c) })),
  ] : [];
  return { room, items, opacity: layout.plan_opacity ?? 100 };
}
watch(() => props.locationId, () => { void load(); });
onMounted(() => { void load(); });
onBeforeUnmount(() => { ticket++; setImage(null); });

// ── 顏色與圖例 ──
const KEY = "jt.floorColorBy";
const colorBy = ref<ColorBy>("none");
try { const v = localStorage.getItem(KEY); if (isColorBy(v)) colorBy.value = v; } catch { /* 瀏覽器不給存 */ }
watch(colorBy, (v) => { try { localStorage.setItem(KEY, v); } catch { /* 同上 */ } });
const colorOptions = computed(() => COLOR_BY.map((v) => ({ value: v, label: t(`floorplan.color_${v}`) })));
const theme = computed(() => floorTheme(ui.effectiveTheme === "dark"));
const colored = computed(() => colorize(colorBy.value, racks.value, stats.value, theme.value));
function legendText(l: LegendItem): string {
  if (l.key === "unknown") return t(`floorplan.unknown_${colorBy.value}`);
  if (l.range) return colorBy.value === "power" ? wattRange(...l.range) : `${l.range[0]}–${l.range[1]}%`;
  return colorBy.value === "kind" ? t(`floorplan.kind_${l.key}`) : t(`floorplan.health_${l.key}`);
}
const legendOf = (items: LegendItem[]) => items.filter((l) => !(l.key === "warn" && !alertsVisible.value)).map((l) => ({ key: l.key, color: l.color, label: legendText(l) }));
const legend = computed(() => legendOf(colored.value.legend));
const objectNames = computed(() => Object.fromEntries(OBJECT_TYPES.map((k) => [k, t(`floorplan.obj_${k}`)])));

const scene = computed(() => new Map(racks.value.map((r): [string, SceneRack] => {
  const s = stats.value.get(r.id);
  let text = s ? `${s.used}/${s.rows}` : rowsText(r);
  if (s && (colorBy.value === "usage" || colorBy.value === "kind")) text = usagePercent(s);
  else if (s && colorBy.value === "power") text = noPower(s) ? "?" : watts(s.known_total_w);
  else if (s && colorBy.value === "health") text = s.offline ? t("floorplan.offline_n", { n: s.offline }) : s.alerts ? t("floorplan.alerts_n", { n: s.alerts }) : t("floorplan.devices_n", { n: s.devices });
  return [r.id, { name: r.name, pct: s ? usagePct(s) : null, text, badge: editing.value ? 0 : s?.problem_devices ?? 0, badgeBad: !!s?.offline }];
})));

// ── 搜尋：機櫃名稱在這裡比對，裝置名稱問後端 ──
const query = ref("");
const deviceHits = ref(new Map<string, string[]>());
const searching = ref(false);
let timer: ReturnType<typeof setTimeout> | undefined, asked = 0;
watch(query, (q) => {
  clearTimeout(timer); const my = ++asked; deviceHits.value = new Map(); searching.value = false;
  const s = q.trim();
  if (!s) return;
  searching.value = true;
  timer = setTimeout(async () => {
    try {
      const r = await getLocationDevices(props.locationId, { q: s, page_size: 200 });
      if (my !== asked) return;
      const m = new Map<string, string[]>();
      for (const d of r.items) if (d.rack_id) m.set(d.rack_id, [...(m.get(d.rack_id) ?? []), d.name]);
      deviceHits.value = m;
    } catch { /* 查不到裝置時至少機櫃名稱找得到 */ } finally { if (my === asked) searching.value = false; }
  }, 300);
});
onBeforeUnmount(() => clearTimeout(timer));
const hits = computed(() => {
  const q = query.value.trim().toLowerCase();
  if (!q) return null;
  return racks.value.filter((r) => r.name.toLowerCase().includes(q) || deviceHits.value.has(r.id));
});
const lit = computed(() => (hits.value ? new Set(hits.value.map((r) => `r:${r.id}`)) : null));
const hitText = computed(() => {
  if (!hits.value || searching.value) return "";
  const off = hits.value.filter((r) => !placedIds.value.has(r.id)).length;
  return !hits.value.length ? t("floorplan.found_none") : t("floorplan.found_n", { n: hits.value.length }) + (off ? t("floorplan.found_unplaced", { n: off }) : "");
});
function gotoHit() {
  const first = state.value.items.find((i) => lit.value?.has(i.key));
  if (first) { plan.value?.focusOn(aabb(first)); pick(first.key); }
}

// ── 檢視：滑過與點選 ──
const picked = ref<string | null>(null);
const pickedRack = computed(() => rackById.value.get(picked.value ?? "") ?? null);
function pick(key: string | null) {
  const i = key ? state.value.items.find((x) => x.key === key && x.kind === "rack") : null;
  tip.value = null;
  picked.value = i?.id ?? null;
  if (!i) return;
  emit("select", i.id);
  if (!props.compact) void nextTick(() => plan.value?.reveal(aabb(i), window.innerWidth > 768 ? 300 : 0));
}
const tip = ref<{ id: string; x: number; y: number } | null>(null);
function hover(key: string | null, x: number, y: number) {
  const id = key?.startsWith("r:") ? key.slice(2) : null;
  tip.value = id ? { id, x: Math.min(x + 14, window.innerWidth - 285), y: Math.min(y + 14, window.innerHeight - 200) } : null;
}
const tipRack = computed(() => rackById.value.get(tip.value?.id ?? "") ?? null);
const tipStat = computed(() => stats.value.get(tip.value?.id ?? "") ?? null);
/** 寬 × 深；沒登錄的用常見大小畫，前面寫「約」 */
function planSize(r: Rack): string { const f = footprint(r), s = `${f.w} × ${f.h} mm`; return r.width_mm && r.depth_mm ? s : t("floorplan.about", { text: s }); }
/** 高：U 機櫃是 U 位的總高，層架是落地到頂板，辦公桌是桌面 */
const tallText = (r: Rack): string => `${rackTallMm(r)} mm`;
function subtitle(r: Rack): string {
  return [...new Set([t(`floorplan.kind_${r.kind || "rack"}`), rowsText(r)])].join(t("floorplan.dot"));
}

// ── 編輯：復原、選取、套用 ──
const selected = ref<string[]>([]);
const chosen = computed(() => state.value.items.filter((i) => selected.value.includes(i.key)));
const marquee = ref(false), snap = ref(true);
let history = new FloorHistory<State>(state.value);
const undoable = ref(false), redoable = ref(false);
const overlaps = computed(() => (editing.value ? overlapping(state.value.items) : new Set<string>()));
const rackOverlaps = computed(() => overlaps.value.size);
function syncHistory() { undoable.value = history.canUndo; redoable.value = history.canRedo; }
function commit() { history.push(state.value); syncHistory(); }
function setItems(items: FloorItem[]) { state.value = { ...state.value, items }; }
/** 改選到的東西；一次動作記一步 */
function change(fn: (list: FloorItem[]) => FloorItem[], record = true) {
  if (!chosen.value.length) return;
  const out = new Map(fn(chosen.value).map((i) => [i.key, i]));
  setItems(state.value.items.map((i) => out.get(i.key) ?? i));
  if (record) commit();
}
function restore(s: State | null) {
  if (!s) return;
  state.value = s; syncHistory();
  const keys = new Set(s.items.map((i) => i.key));
  selected.value = selected.value.filter((k) => keys.has(k));
}
const undo = () => restore(history.undo());
const redo = () => restore(history.redo());

function startEdit() {
  query.value = ""; picked.value = null; tip.value = null; selected.value = [];
  saved.value = JSON.stringify(state.value);
  history = new FloorHistory(state.value); syncHistory();
  editing.value = true;
}
function removeSelected() {
  const gone = new Set(selected.value);
  setItems(state.value.items.filter((i) => !gone.has(i.key)));
  selected.value = []; commit();
}
const align = (m: AlignMode) => change((l) => alignItems(l, m));
const patch = (p: Partial<FloorItem>, record: boolean) => change((l) => l.map((i) => ({ ...i, ...p })), record);

const nudging = ref(false);
let nudgeTimer: ReturnType<typeof setTimeout> | undefined;
function nudge(dx: number, dy: number) {
  if (!canvas.value || !chosen.value.length) return;
  const d = clampDelta(boundsOf(chosen.value), dx, dy, canvas.value);
  change((l) => l.map((i) => ({ ...i, x: i.x + d.dx, y: i.y + d.dy })));
  nudging.value = true; clearTimeout(nudgeTimer); nudgeTimer = setTimeout(() => { nudging.value = false; }, 1600);
}
onBeforeUnmount(() => clearTimeout(nudgeTimer));
function onKey(ev: KeyboardEvent) {
  const el = ev.target as HTMLElement;
  if (el.closest("input, textarea, [contenteditable], .n-base-selection")) return;
  if (!editing.value) { if (ev.key === "Escape") picked.value = null; return; }
  const mod = ev.ctrlKey || ev.metaKey, k = ev.key.toLowerCase();
  const step = (ev.shiftKey ? 100 : 10) * (canvas.value?.real ? 1 : 0.1);
  const act: (() => void) | undefined = mod
    ? { z: ev.shiftKey ? redo : undo, y: redo, a: () => { selected.value = state.value.items.map((i) => i.key); }, d: duplicate }[k]
    : { arrowleft: () => nudge(-step, 0), arrowright: () => nudge(step, 0), arrowup: () => nudge(0, -step), arrowdown: () => nudge(0, step),
        r: () => change((l) => rotateItems(l, ev.shiftKey ? 270 : 90)), delete: removeSelected, backspace: removeSelected,
        escape: () => { selected.value = []; } }[k];
  if (!act) return;
  ev.preventDefault(); act();
}

// ── 放機櫃、加物件、自動排列 ──
function place(id: string, at?: { x: number; y: number }) {
  const r = rackById.value.get(id), c = canvas.value;
  if (!r || !c) return;
  const size = sizeOf(r, c);
  let i: FloorItem = { key: `r:${id}`, kind: "rack", id, rot: 0, ...size, ...(at ?? findFree(size, state.value.items, c)) };
  if (at) {
    const b = aabb(i), others = state.value.items.filter((x) => !isFlat(x)).map(aabb);
    const s = snap.value ? snapMove(b, others, { tol: 9 / (plan.value?.view.k ?? 1), canvas: c, grid: c.real ? TILE : undefined }) : { dx: 0, dy: 0 };
    const hw = size.w / 2, hh = size.h / 2;
    i = { ...i, x: Math.min(c.w - hw, Math.max(hw, i.x + s.dx)), y: Math.min(c.h - hh, Math.max(hh, i.y + s.dy)) };
  }
  setItems([...state.value.items, i]); selected.value = [i.key]; commit();
  void nextTick(() => plan.value?.reveal(aabb(i)));
}
const ghost = ref<{ name: string; x: number; y: number; w: number; h: number } | null>(null);
function trayDrag(id: string, x: number, y: number, done: boolean) {
  const r = rackById.value.get(id), c = canvas.value, k = plan.value?.view.k ?? 0;
  if (!r || !c || !plan.value) return;
  if (!done) { const s = sizeOf(r, c); ghost.value = { name: r.name, x, y, w: s.w * k, h: s.h * k }; return; }
  ghost.value = null;
  if (plan.value.contains(x, y)) place(id, plan.value.toWorld(x, y) ?? undefined);
}
const objectCount = computed(() => state.value.items.filter((i) => i.kind === "object").length);
const objectOptions = computed(() => OBJECT_TYPES.map((k) => ({ key: k, label: t(`floorplan.obj_${k}`), icon: renderIcon(FLOOR_OBJECT_ICONS[k], 16) })));
function addObject(type: FloorObjectType) {
  const c = canvas.value;
  if (!c || objectCount.value >= MAX_OBJECTS) { msg.warning(t("floorplan.too_many", { n: MAX_OBJECTS })); return; }
  const u = unitOf(c), size = { w: Math.min(OBJECT_SIZES[type].w * u, c.w), h: Math.min(OBJECT_SIZES[type].h * u, c.h) };
  const id = newId(new Set(state.value.items.map((i) => i.id)));
  // 門放在上面的牆、文字與走道放中間，其他找空位
  const at = type === "door" ? { x: c.w / 2, y: size.h / 2 } : ["text", "cold_aisle", "hot_aisle"].includes(type) ? { x: c.w / 2, y: c.h / 2 } : findFree(size, state.value.items, c);
  const i: FloorItem = { key: `o:${id}`, kind: "object", id, type, label: null, rot: 0, ...size, ...at };
  setItems([...state.value.items, i]); selected.value = [i.key]; commit();
  void nextTick(() => plan.value?.reveal(aabb(i)));
}
function duplicate() {
  const src = chosen.value.filter((i) => i.kind === "object"), c = canvas.value;
  if (!src.length || !c || objectCount.value + src.length > MAX_OBJECTS) return;
  const used = new Set(state.value.items.map((i) => i.id)), off = 300 * unitOf(c);
  const d = clampDelta(boundsOf(src), off, off, c);
  const list = src.map((i) => { const id = newId(used); return { ...i, id, key: `o:${id}`, x: i.x + d.dx, y: i.y + d.dy }; });
  setItems([...state.value.items, ...list]); selected.value = list.map((i) => i.key); commit();
}
const showArrange = ref(false), showRoom = ref(false);
function applyArrange(v: { items: FloorItem[]; canvas: Canvas }) {
  state.value = { ...state.value, room: v.canvas.real ? { w: v.canvas.w, h: v.canvas.h } : null, items: v.items };
  selected.value = []; commit();
  void nextTick(() => plan.value?.fit());
}

// ── 房間尺寸與底圖 ──
/** 換了房間大小或底圖：沒有底圖時東西留在原地；有底圖或第一次設定尺寸，照比例跟著底圖走 */
function reframe(from: Canvas | null, room: State["room"], opacity = state.value.opacity) {
  const to = room ? roomCanvas(room.w, room.h) : image.value ? imageCanvas(image.value.w, image.value.h) : null;
  let items = state.value.items;
  if (from && to) {
    const same = from.real === to.real && from.w === to.w && from.h === to.h;
    items = (same ? items : convertCanvas(items, from, to, !from.real || !to.real || image.value || assumed.value ? "scale" : "absolute"))
      .map((i) => { const r = i.kind === "rack" && !same ? rackById.value.get(i.id) : null; return r ? { ...i, ...sizeOf(r, to) } : i; });
  } else if (!to) items = [];
  state.value = { room, items, opacity };
}
function applyRoom(v: { room: State["room"]; opacity: number }) {
  const first = !canvas.value;
  if (first) { state.value = { room: null, items: [], opacity: 100 }; startEdit(); }
  else if (!editing.value) startEdit();
  reframe(canvas.value, v.room, v.opacity);
  assumed.value = false;
  commit();
  void nextTick(() => plan.value?.fit());
}
/** 底圖換了或移除了：這是馬上生效的，不能復原，復原記錄從這裡重新開始；還沒存的調整都留著 */
function rebase(wasDirty: boolean, from: Canvas | null, room: State["room"]) {
  reframe(from, room);
  if (!wasDirty) saved.value = JSON.stringify(state.value);
  history = new FloorHistory(state.value); syncHistory();
  void nextTick(() => plan.value?.fit());
}
function conflict(detail: string) {
  // 別人剛存過：不蓋掉，讓使用者重新載入（自己這次的調整會放棄）
  dialog.warning({
    title: t("floorplan.conflict_title"), content: detail, positiveText: t("floorplan.reload"), negativeText: t("common.cancel"),
    onPositiveClick: () => { void load(); },
  });
}
/** 動底圖之前先確認沒有別人改過，否則之後存檔會把別人的配置蓋掉 */
async function unchanged(): Promise<boolean> {
  if ((await getFloorLayout(props.locationId)).revision === revision.value) return true;
  conflict(t("floorplan.conflict_body")); return false;
}
async function onFile(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0];
  if (!f) return;
  uploading.value = true;
  try {
    // 換底圖（原本就有圖、也擺了機櫃）：保留或清除位置要使用者明確選
    const choice = image.value && placedIds.value.size ? await replacer.ask() : "keep";
    if (choice === null || !(await unchanged())) return;
    if (!editing.value) startEdit();
    const from = canvas.value, was = dirty.value;
    await uploadFloorplan(props.locationId, f);
    revision.value = (await getFloorLayout(props.locationId)).revision;
    setImage(await fetchImage(props.locationId));
    const keepRoom = assumed.value ? null : state.value.room;
    assumed.value = false;
    rebase(was, from, keepRoom);
    if (choice === "clear") { setItems(state.value.items.filter((i) => i.kind !== "rack")); selected.value = []; commit(); }
    msg.success(t("floorplan.image_saved"));
  } catch (err) { msg.error(apiErrMsg(err)); }
  finally { uploading.value = false; if (fileInput.value) fileInput.value.value = ""; }
}
async function removePlan() {
  uploading.value = true;
  try {
    if (!(await unchanged())) return;
    const from = canvas.value, was = dirty.value;
    await deleteFloorplan(props.locationId);
    revision.value = (await getFloorLayout(props.locationId)).revision;
    setImage(null);
    if (!state.value.room && !state.value.items.length) { showRoom.value = false; await load(); return; }
    const room = state.value.room ?? { w: suggested.value.w, h: suggested.value.h };
    if (!state.value.room) assumed.value = true;
    rebase(was, from, room);
  } catch (e) { msg.error(apiErrMsg(e)); }
  finally { uploading.value = false; }
}

async function save() {
  const c = canvas.value;
  if (!c || saving.value) return;
  saving.value = true;
  // positions 是完整的擺放狀態：沒列到的機櫃後端會清空座標（＝移除擺放）
  const positions = state.value.items.filter((i) => i.kind === "rack").map((i) => {
    const r = rackById.value.get(i.id)!, f = fractionOf(i, c);
    // 舊的方塊大小（pos_w / pos_h）：有房間尺寸時用不到，原樣留著；沒有尺寸時只有真的拉過才改
    const was = legacySize(r, c), touched = !c.real && Math.abs(was.w - i.w) > 0.01;
    return { id: i.id, pos_x: f.x, pos_y: f.y, pos_rot: i.rot, pos_w: touched ? Math.min(1, f.w) : r.pos_w ?? null, pos_h: touched ? Math.min(1, f.h) : r.pos_h ?? null };
  });
  const objects = state.value.items.filter((i) => i.kind === "object").map((i) => ({ id: i.id, type: i.type!, rot: i.rot, label: i.label?.trim() || null, flip: !!i.flip, ...fractionOf(i, c) }));
  const room = state.value.room ? { width_mm: state.value.room.w, depth_mm: state.value.room.h } : null;
  try {
    await saveFloorLayout(props.locationId, { positions, objects, room, plan_opacity: image.value ? state.value.opacity : null, revision: revision.value });
    msg.success(t("floorplan.saved"));
    await load();
  } catch (e: any) {
    if (e?.response?.data?.detail_code === "floorplan_conflict") conflict(e.response.data.detail);
    else msg.error(apiErrMsg(e));
  } finally { saving.value = false; }
}

// ── 匯出 ──
const exportOptions = computed(() => [
  { key: "png", label: t("floorplan.export_png"), icon: renderIcon(FloorImageIcon, 16) },
  { key: "svg", label: t("floorplan.export_svg"), icon: renderIcon(ExportIcon, 16) },
  { key: "print", label: t("floorplan.print"), icon: renderIcon(PrintIcon, 16) },
]);
function doExport(kind: "png" | "svg" | "print") {
  void runExport(async () => {
    const c = canvas.value;
    if (!c) return;
    try {
      const T = floorTheme(false), col = colorize(colorBy.value, racks.value, stats.value, T);
      const data = image.value ? await new Promise<string>((ok, bad) => {
        const r = new FileReader(); r.onload = () => ok(String(r.result)); r.onerror = () => bad(r.error); r.readAsDataURL(image.value!.blob);
      }) : null;
      const size = c.real ? `${metres(c.w)} × ${metres(c.h)} m` : "";
      await exportFloor(kind, {
        title: props.title || t("racks.floor_plan"), canvas: c, items: state.value.items, racks: scene.value, theme: T, fill: col.fill, objectNames: objectNames.value,
        subtitle: [size, t("floorplan.racks_n", { n: placedIds.value.size }), new Date().toLocaleDateString(ui.locale)].filter(Boolean).join(t("floorplan.dot")),
        legend: legendOf(col.legend), legendTitle: `${t(`floorplan.color_${colorBy.value}`)}${t("floorplan.colon")}`, image: data, opacity: state.value.opacity,
      });
    } catch (e) { msg.error(`${t("floorplan.export_failed")}${(e as Error)?.message ? ` (${(e as Error).message})` : ""}`); }
  });
}

// 還有沒存的調整：離開頁面先問（換頁、關分頁都算）
function beforeUnload(ev: BeforeUnloadEvent) {
  if (dirty.value) { ev.preventDefault(); ev.returnValue = ""; }
}
window.addEventListener("beforeunload", beforeUnload);
onBeforeUnmount(() => window.removeEventListener("beforeunload", beforeUnload));
onBeforeRouteLeave(() => {
  if (!dirty.value) return true;
  return new Promise<boolean>((resolve) => {
    dialog.warning({
      title: t("floorplan.unsaved_title"), content: t("floorplan.unsaved_body"), positiveText: t("floorplan.leave"), negativeText: t("floorplan.stay"),
      onPositiveClick: () => resolve(true), onNegativeClick: () => resolve(false), onClose: () => resolve(false), onMaskClick: () => resolve(false),
    });
  });
});

const barTitle = computed(() => {
  const c = chosen.value;
  if (c.length !== 1) return t("floorplan.selected_n", { n: c.length });
  if (c[0].kind === "object") return t(`floorplan.obj_${c[0].type}`);
  const r = rackById.value.get(c[0].id);
  return r ? (canvas.value?.real ? r.name + t("floorplan.paren", { text: `${c[0].w} × ${c[0].h} mm` }) : r.name) : "";
});
const empty = computed(() => !loading.value && !canvas.value);
const selectedKeys = computed(() => (editing.value ? selected.value : picked.value ? [`r:${picked.value}`] : []));
</script>

<template>
  <div class="floorplan-wrap" :class="{ compact }" @keydown="onKey">
    <input v-if="canEdit" ref="fileInput" type="file" accept="image/png,image/jpeg,image/gif,image/webp" style="display: none" @change="onFile" />

    <!-- 標題由外面的卡片標題列負責（跟其他卡片同一個樣式）；這裡只放工具按鈕 -->
    <div v-if="canvas && !editing" class="tools">
      <n-input v-model:value="query" size="small" clearable class="search" :placeholder="t('floorplan.search')" :loading="searching" data-testid="fp-search" @keydown.enter="gotoHit">
        <template #prefix><n-icon><SearchIcon /></n-icon></template>
      </n-input>
      <label class="by"><span>{{ t("floorplan.color_by") }}</span><n-select v-model:value="colorBy" size="small" :options="colorOptions" :consistent-menu-width="false" data-testid="fp-color-by" /></label>
      <span v-if="hitText" class="hint" data-testid="fp-hits">{{ hitText }}</span>
      <span class="grow" />
      <template v-if="!compact">
        <n-dropdown trigger="click" :options="exportOptions" :disabled="exporting" @select="doExport">
          <n-button size="small" :loading="exporting" :disabled="exporting" data-testid="fp-export"><template #icon><n-icon><ExportIcon /></n-icon></template>{{ t("common.export") }}</n-button>
        </n-dropdown>
        <n-button v-if="canEdit" size="small" type="primary" data-testid="fp-edit" @click="startEdit"><template #icon><n-icon><EditIcon /></n-icon></template>{{ t("racks.fp_edit") }}</n-button>
      </template>
    </div>

    <template v-if="editing">
      <div class="tools">
        <n-dropdown trigger="click" :options="objectOptions" @select="addObject">
          <n-button size="small" data-testid="fp-add-object"><template #icon><n-icon><PlusIcon /></n-icon></template>{{ t("floorplan.add_object") }}</n-button>
        </n-dropdown>
        <n-button size="small" :disabled="!racks.length" data-testid="fp-arrange" @click="showArrange = true"><template #icon><n-icon><AutoArrangeIcon /></n-icon></template>{{ t("floorplan.arrange") }}</n-button>
        <n-button size="small" data-testid="fp-room" @click="showRoom = true"><template #icon><n-icon><RoomSizeIcon /></n-icon></template>{{ t("floorplan.room_title") }}</n-button>
        <span class="sep" />
        <n-button size="small" quaternary :disabled="!undoable" :title="`${t('floorplan.undo')}${t('floorplan.paren', { text: 'Ctrl+Z' })}`" :aria-label="t('floorplan.undo')" data-testid="fp-undo" @click="undo"><template #icon><n-icon><UndoIcon /></n-icon></template></n-button>
        <n-button size="small" quaternary :disabled="!redoable" :title="`${t('floorplan.redo')}${t('floorplan.paren', { text: 'Ctrl+Shift+Z' })}`" :aria-label="t('floorplan.redo')" data-testid="fp-redo" @click="redo"><template #icon><n-icon><RedoIcon /></n-icon></template></n-button>
        <n-button size="small" :type="marquee ? 'primary' : 'default'" :quaternary="!marquee" :ghost="marquee" :title="t('floorplan.marquee_hint')" :aria-pressed="marquee" data-testid="fp-marquee" @click="marquee = !marquee"><template #icon><n-icon><MarqueeIcon /></n-icon></template>{{ t("floorplan.marquee") }}</n-button>
        <n-button size="small" :type="snap ? 'primary' : 'default'" :quaternary="!snap" :ghost="snap" :title="t('floorplan.snap_hint')" :aria-pressed="snap" @click="snap = !snap"><template #icon><n-icon><SnapIcon /></n-icon></template>{{ t("floorplan.snap") }}</n-button>
        <span class="grow" />
        <n-button size="small" :disabled="saving" data-testid="fp-cancel" @click="load"><template #icon><n-icon><CancelIcon /></n-icon></template>{{ t("common.cancel") }}</n-button>
        <n-button size="small" type="primary" :disabled="!dirty || saving" :loading="saving" data-testid="fp-save" @click="save"><template #icon><n-icon><SaveIcon /></n-icon></template>{{ t("common.save") }}</n-button>
      </div>
      <FloorSelectionBar :items="chosen" :real="!!canvas?.real" :title="barTitle" @rotate="change((l) => rotateItems(l, 90))" @align="align" @distribute="(a) => change((l) => distribute(l, a))"
                         @line-up="change(lineUp)" @remove="removeSelected" @duplicate="duplicate" @patch="patch" @commit="commit" />
    </template>

    <n-spin :show="loading">
      <!-- 還沒有任何配置 -->
      <div v-if="empty" class="empty" data-testid="fp-empty">
        <n-icon :size="34" class="empty-icon"><RacksIcon /></n-icon>
        <div class="empty-title">{{ t("floorplan.empty_title") }}</div>
        <div class="hint">{{ canEdit ? t("floorplan.empty_body") : t("floorplan.empty_view") }}</div>
        <div v-if="canEdit" class="empty-act">
          <n-button type="primary" data-testid="fp-start" @click="showRoom = true"><template #icon><n-icon><RoomSizeIcon /></n-icon></template>{{ t("floorplan.start") }}</n-button>
          <n-button :loading="uploading" :disabled="uploading" @click="fileInput?.click()"><template #icon><n-icon><UploadIcon /></n-icon></template>{{ t("racks.fp_upload") }}</n-button>
        </div>
      </div>
      <div v-else-if="!canvas" style="height: 220px" />

      <div v-else class="stage">
        <div class="view" :style="{ aspectRatio: `${canvas.w} / ${canvas.h}` }">
          <FloorCanvas ref="plan" :canvas="canvas" :items="state.items" :racks="scene" :theme="theme" :fill="editing ? new Map() : colored.fill" :object-names="objectNames"
                       :image="image?.url" :opacity="state.opacity" :lit="lit" :editing="editing" :marquee="marquee" :snap="snap" :selected="selectedKeys" :overlaps="overlaps"
                       :gaps="nudging" :label="t('racks.floor_plan')" @update:selected="selected = $event" @update="setItems" @commit="commit" @pick="pick" @hover="hover" />
          <div class="zoom">
            <n-button size="tiny" :title="t('floorplan.zoom_out')" :aria-label="t('floorplan.zoom_out')" @click="plan?.zoomBy(1 / 1.3)"><template #icon><n-icon><ZoomOutIcon /></n-icon></template></n-button>
            <span class="pct">{{ plan?.percent ?? 100 }}%</span>
            <n-button size="tiny" :title="t('floorplan.zoom_in')" :aria-label="t('floorplan.zoom_in')" @click="plan?.zoomBy(1.3)"><template #icon><n-icon><ZoomInIcon /></n-icon></template></n-button>
            <n-button size="tiny" data-testid="fp-fit" @click="plan?.fit()"><template #icon><n-icon><FitIcon /></n-icon></template>{{ t("racks.fp_reset_view") }}</n-button>
          </div>
          <div v-if="pickedRack && !editing && !compact" class="side">
            <FloorRackPanel :name="pickedRack.name" :subtitle="subtitle(pickedRack)" :size="planSize(pickedRack)" :tall="tallText(pickedRack)" :stat="stats.get(pickedRack.id) ?? null" :alerts-visible="alertsVisible"
                            :matches="deviceHits.get(pickedRack.id) ?? []" @open="emit('open', pickedRack.id)" @close="picked = null"
                            @device="(id) => router.push({ name: 'device-detail', params: { id } })" />
          </div>
        </div>
        <FloorTray v-if="editing" :racks="unplaced.map((r) => ({ id: r.id, name: r.name, text: rowsText(r) }))" :total="racks.length"
                   @place="place" @arrange="showArrange = true" @drag="trayDrag" @drag-cancel="ghost = null" />
      </div>
    </n-spin>

    <!-- 圖例 -->
    <div v-if="canvas" class="legend" data-testid="fp-legend">
      <template v-if="editing">
        <span v-if="rackOverlaps" class="bad" data-testid="fp-overlap-note">{{ t("floorplan.overlap_n", { n: rackOverlaps }) }}</span>
        <span v-if="!canvas.real">{{ t("floorplan.no_size_hint") }}</span>
        <KeyHint v-else :text="t('floorplan.keys_hint')" />
      </template>
      <template v-else>
        <span v-for="l in legend" :key="l.key" class="lg"><i :style="{ background: l.color, borderColor: theme.border }" />{{ l.label }}</span>
        <span class="lg"><svg width="16" height="16" viewBox="0 0 16 16"><rect x="2" y="1" width="12" height="13" rx="1" :fill="theme.body" :stroke="theme.border" /><rect x="2" y="12" width="12" height="3" :fill="theme.door" /></svg>{{ t("floorplan.legend_front") }}</span>
        <span v-if="colorBy !== 'usage'" class="lg"><i class="barmark" :style="{ background: theme.bar }" />{{ t("floorplan.legend_bar") }}</span>
        <span class="lg"><i class="dot">2</i>{{ alertsVisible ? t("floorplan.legend_badge") : t("floorplan.legend_badge_offline") }}</span>
        <span v-if="unplaced.length" class="lg">{{ t("floorplan.unplaced_note", { n: unplaced.length }) }}</span>
      </template>
    </div>

    <!-- 滑過去的重點 -->
    <div v-if="tip && tipRack" class="tip" :style="{ left: `${tip.x}px`, top: `${tip.y}px` }" data-testid="fp-tip">
      <b>{{ tipRack.name }}</b>
      <span>{{ t("floorplan.size_wd") }}<em>{{ planSize(tipRack) }}</em></span>
      <span>{{ t("floorplan.size_h") }}<em>{{ tallText(tipRack) }}</em></span>
      <template v-if="tipStat">
        <span>{{ tipStat.unit === "u" ? t("floorplan.usage_u") : t("floorplan.usage_level") }}<em>{{ usageText(tipStat) }}{{ t("floorplan.paren", { text: usagePercent(tipStat) }) }}</em></span>
        <span>{{ t("floorplan.devices") }}<em>{{ tipStat.devices }}</em></span>
        <span>{{ t("rack_power.known_total") }}<em>{{ noPower(tipStat) ? t("floorplan.not_filled") : watts(tipStat.known_total_w) }}</em></span>
        <span>{{ t("floorplan.offline") }}<em>{{ tipStat.offline }}</em></span>
      </template>
      <span v-for="d in (deviceHits.get(tipRack.id) ?? []).slice(0, 3)" :key="d" class="hit">{{ d }}</span>
    </div>
    <div v-if="ghost" class="ghost" :style="{ left: `${ghost.x - ghost.w / 2}px`, top: `${ghost.y - ghost.h / 2}px`, width: `${ghost.w}px`, height: `${ghost.h}px` }"><span>{{ ghost.name }}</span></div>

    <FloorRoomModal v-if="canEdit" v-model:show="showRoom" :room="state.room" :suggested="suggested" :image="image" :opacity="state.opacity" :first="!canvas" :busy="uploading"
                    @apply="applyRoom" @upload="fileInput?.click()" @remove="removePlan" />
    <FloorArrangeModal v-if="editing && canvas" v-model:show="showArrange" :canvas="canvas" :items="state.items" :racks="sized" :scene="scene" :theme="theme" :object-names="objectNames"
                       :fixed="!!image" @apply="applyArrange" />
  </div>
</template>

<style scoped>
.tools { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 10px; }
.grow { flex: 1; }
.sep { width: 1px; height: 20px; background: rgba(127, 127, 127, 0.3); }
.search { width: 230px; }
.by { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.by > span { white-space: nowrap; opacity: 0.75; }
.by .n-select { width: 150px; }
.hint { font-size: 12.5px; opacity: 0.72; }
.stage { display: flex; gap: 10px; align-items: stretch; position: relative; }
/* 高度照房間的比例，不留一大片空白；太長或太扁都收在看得清楚的範圍 */
.view { position: relative; flex: 1; min-width: 0; min-height: 340px; max-height: max(360px, min(100vh - 390px, 760px)); }
.compact .view { min-height: 240px; max-height: 420px; }
.stage > .tray { max-height: max(360px, min(100vh - 390px, 760px)); }
.zoom {
  position: absolute; left: 50%; bottom: 10px; transform: translateX(-50%); display: flex; align-items: center; gap: 4px; padding: 4px 6px; border-radius: 9px;
  background: rgba(255, 255, 255, 0.92); border: 1px solid rgba(127, 127, 127, 0.25); box-shadow: 0 2px 8px rgba(15, 23, 42, 0.12);
}
html[data-theme="dark"] .zoom { background: rgba(15, 24, 37, 0.92); box-shadow: 0 2px 8px rgba(0, 0, 0, 0.4); }
.pct { min-width: 42px; text-align: center; font-size: 12px; font-variant-numeric: tabular-nums; }
.side {
  position: absolute; top: 10px; right: 10px; width: 272px; max-height: calc(100% - 20px); overflow: auto; border-radius: 10px;
  background: #fff; border: 1px solid #e2e6ee; box-shadow: 0 6px 24px rgba(15, 23, 42, 0.16);
}
html[data-theme="dark"] .side { background: #0f1825; border-color: rgba(120, 180, 255, 0.2); box-shadow: 0 6px 24px rgba(0, 0, 0, 0.5); }
.legend { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 16px; margin-top: 10px; font-size: 12.5px; line-height: 1.6; }
.legend > span { opacity: 0.85; }
.lg { display: inline-flex; align-items: center; gap: 6px; }
.lg i { display: inline-block; width: 14px; height: 14px; border-radius: 3px; border: 1px solid transparent; }
.lg i.barmark { height: 5px; width: 18px; border: 0; }
.lg i.dot { width: 15px; height: 15px; border-radius: 50%; border: 0; background: #dc3c3d; color: #fff; font: 700 10px/15px system-ui; text-align: center; }
.legend .bad { color: #c62f30; font-weight: 600; opacity: 1; }
html[data-theme="dark"] .legend .bad { color: #ff8f90; }
.empty { display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 40px 16px; text-align: center; border: 1px dashed rgba(127, 127, 127, 0.4); border-radius: 10px; }
.empty-icon { opacity: 0.45; }
.empty-title { font-size: 15px; font-weight: 600; }
.empty .hint { max-width: 460px; line-height: 1.7; }
.empty-act { display: flex; flex-wrap: wrap; justify-content: center; gap: 10px; margin-top: 8px; }
.tip {
  position: fixed; z-index: 3000; pointer-events: none; display: grid; gap: 3px; min-width: 190px; max-width: 270px; padding: 8px 11px; border-radius: 8px; font-size: 12.5px;
  background: #fff; color: #0f172a; border: 1px solid #e2e6ee; box-shadow: 0 6px 20px rgba(15, 23, 42, 0.18);
}
html[data-theme="dark"] .tip { background: #1a2638; color: #e8f0fb; border-color: rgba(120, 180, 255, 0.22); }
.tip b { font-size: 13.5px; }
.tip span { display: flex; justify-content: space-between; gap: 14px; }
.tip em { font-style: normal; font-weight: 600; }
.tip .hit { color: #18a058; }
.ghost {
  position: fixed; z-index: 3000; pointer-events: none; display: flex; align-items: center; justify-content: center; border-radius: 3px; overflow: hidden;
  background: rgba(24, 160, 88, 0.22); border: 1.5px solid #18a058; font-size: 11px; font-weight: 600;
}
@media (max-width: 768px) {
  .search, .by { width: 100%; }
  .by .n-select { flex: 1; }
  .grow, .sep { display: none; }
  .stage { flex-direction: column; }
  .view { width: 100%; flex: none; min-height: 270px; max-height: 60vh; }
  .stage > .tray { max-height: none; }
  /* 窄畫面：摘要放在圖的下面，不蓋住圖 */
  .side { position: static; width: auto; max-height: none; margin-top: 10px; box-shadow: none; }
  .view:has(.side) { aspect-ratio: auto !important; max-height: none; min-height: 0; }
  .view:has(.side) :deep(.plan) { height: 280px; }
  .view:has(.side) .zoom { bottom: auto; top: 238px; }
}
</style>
