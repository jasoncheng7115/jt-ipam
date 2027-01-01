<script setup lang="ts">
/**
 * 平面圖的檢視窗：縮放（滾輪、兩指、按鈕）、平移、點選、拖拉、框選、拉大小、尺標與對齊線。
 *
 * 內容由 FloorScene 畫；這裡只管「看哪裡」與「滑鼠或手指在做什麼」。東西的位置由外面保管：
 * 拖拉中一路送 update（只是預覽），放開才送 commit（記進復原）。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import FloorScene, { type SceneRack } from "@/components/floorplan/FloorScene.vue";
import {
  aabb, boundsOf, clampDelta, dockDoor, fitView, gapsAround, isFlat, itemsIn, resizeItem, rulerStep, snapMove, TILE, zoomAt,
  type Canvas, type FloorItem, type Guide, type Rect, type View,
} from "@/utils/floorplan";
import type { FloorTheme } from "@/utils/floorStyle";

const props = defineProps<{
  canvas: Canvas; items: FloorItem[]; racks: Map<string, SceneRack>; theme: FloorTheme; fill: Map<string, string>;
  objectNames: Record<string, string>; image?: string | null; opacity?: number; lit?: Set<string> | null;
  editing: boolean; /** 拖空白是框選（否則是平移） */ marquee: boolean; snap: boolean;
  selected: string[]; overlaps: Set<string>; /** 顯示選取範圍四周的距離（微調時） */ gaps: boolean;
  label: string;
}>();
const emit = defineEmits<{
  (e: "update:selected", v: string[]): void;
  (e: "update", items: FloorItem[]): void;
  (e: "commit"): void;
  (e: "pick", key: string | null): void;
  (e: "hover", key: string | null, x: number, y: number): void;
}>();

const box = ref<HTMLDivElement | null>(null);
const vw = ref(0), vh = ref(0);
const view = ref<View>({ k: 0.1, tx: 0, ty: 0 });
const fitK = ref(0.1);
/** 使用者自己縮放或平移過就不再自動調整 */
let touched = false;
const rulers = computed(() => props.canvas.real && vw.value > 420);
const RX = 30, RY = 20;

function fit() {
  if (!vw.value || !vh.value) return;
  const ox = rulers.value ? RX : 0, oy = rulers.value ? RY : 0;
  const v = fitView(props.canvas, vw.value - ox, vh.value - oy, props.canvas.real ? 18 : 6);
  view.value = { k: v.k, tx: v.tx + ox, ty: v.ty + oy };
  fitK.value = v.k; touched = false;
}
const limits = () => ({ min: fitK.value * 0.4, max: Math.max(fitK.value * 12, props.canvas.real ? 0.6 : 6) });
function zoomBy(f: number, x = vw.value / 2, y = vh.value / 2) {
  const { min, max } = limits();
  view.value = zoomAt(view.value, x, y, f, min, max); touched = true;
}
const percent = computed(() => Math.round((view.value.k / fitK.value) * 100));
function toWorld(cx: number, cy: number): { x: number; y: number } | null {
  const r = box.value?.getBoundingClientRect();
  if (!r) return null;
  return { x: (cx - r.left - view.value.tx) / view.value.k, y: (cy - r.top - view.value.ty) / view.value.k };
}
function contains(cx: number, cy: number): boolean {
  const r = box.value?.getBoundingClientRect();
  return !!r && cx >= r.left && cx <= r.right && cy >= r.top && cy <= r.bottom;
}
/** 把這個範圍移進看得到的地方（右邊可能被摘要蓋住 insetRight px；頂端 insetTop px） */
function reveal(r: Rect, insetRight = 0, insetTop = 0) {
  const { k, tx, ty } = view.value, m = 24;
  const l = r.l * k + tx, rr = r.r * k + tx, t = r.t * k + ty, b = r.b * k + ty;
  let dx = 0, dy = 0;
  if (rr > vw.value - insetRight - m) dx = vw.value - insetRight - m - rr;
  if (l + dx < m) dx = m - l;
  if (b > vh.value - m) dy = vh.value - m - b;
  if (t + dy < m + insetTop) dy = m + insetTop - t;
  if (dx || dy) { view.value = { k, tx: tx + dx, ty: ty + dy }; touched = true; }
}
function focusOn(r: Rect) {
  const v = fitView({ w: r.r - r.l, h: r.b - r.t, real: true }, vw.value, vh.value, Math.min(vw.value, vh.value) * 0.25);
  const { min, max } = limits(), k = Math.min(Math.max(v.k, min), Math.min(max, fitK.value * 2.5));
  view.value = { k, tx: vw.value / 2 - ((r.l + r.r) / 2) * k, ty: vh.value / 2 - ((r.t + r.b) / 2) * k }; touched = true;
}
defineExpose({ fit, zoomBy, percent, toWorld, contains, reveal, focusOn, view });

let ro: ResizeObserver | undefined;
onMounted(() => {
  ro = new ResizeObserver(() => {
    const el = box.value;
    if (!el || !el.clientWidth) return;               // 頁籤切走時寬度是 0：不要拿它來算
    const w = el.clientWidth, h = el.clientHeight;
    if (w === vw.value && h === vh.value) return;
    const k = view.value.k / fitK.value, had = touched && vw.value > 0;
    const c = had ? { x: (vw.value / 2 - view.value.tx) / view.value.k, y: (vh.value / 2 - view.value.ty) / view.value.k } : null;
    vw.value = w; vh.value = h; fit();
    if (c) { const nk = fitK.value * k; view.value = { k: nk, tx: w / 2 - c.x * nk, ty: h / 2 - c.y * nk }; touched = true; }
  });
  if (box.value) ro.observe(box.value);
});
onBeforeUnmount(() => { ro?.disconnect(); });
watch(() => [props.canvas.w, props.canvas.h, props.canvas.real], () => fit());

function onWheel(ev: WheelEvent) {
  ev.preventDefault();
  const r = box.value!.getBoundingClientRect();
  const unit = ev.deltaMode === 1 ? 16 : ev.deltaMode === 2 ? 200 : 1;
  // 觸控板兩指開合會帶 ctrlKey，數值小很多
  zoomBy(Math.exp(-Math.max(-120, Math.min(120, ev.deltaY * unit)) * (ev.ctrlKey ? 0.01 : 0.0022)), ev.clientX - r.left, ev.clientY - r.top);
}

// ── 滑鼠與手指 ──
type Mode = "idle" | "press" | "pan" | "move" | "marquee" | "resize" | "pinch";
const mode = ref<Mode>("idle");
const pointers = new Map<number, { x: number; y: number }>();
let start = { x: 0, y: 0, key: null as string | null, shift: false, view: view.value, items: [] as FloorItem[], hx: 0, hy: 0 };
let pinch = { d: 1, x: 0, y: 0 };
const band = ref<Rect | null>(null);
/** 用滑鼠或手指點進來的不畫鍵盤焦點框 */
const byPointer = ref(false);
const guides = ref<Guide[]>([]);

function keyAt(ev: Event): string | null {
  return (ev.target as Element | null)?.closest?.("[data-key]")?.getAttribute("data-key") ?? null;
}
function onDown(ev: PointerEvent) {
  if (ev.pointerType === "mouse" && ev.button > 1) return;
  byPointer.value = true;
  box.value?.focus({ preventScroll: true });
  pointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
  try { box.value?.setPointerCapture(ev.pointerId); } catch { /* 合成事件沒有真的指標 */ }
  if (pointers.size === 2) {
    // 第二指放下：剛才那一指的拖拉不算，改成縮放
    if (mode.value === "move" || mode.value === "resize") emit("update", start.items);
    band.value = null; guides.value = [];
    const [a, b] = [...pointers.values()];
    pinch = { d: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    mode.value = "pinch"; return;
  }
  if (pointers.size > 2) return;
  const h = (ev.target as Element | null)?.closest?.("[data-handle]")?.getAttribute("data-handle")?.split(",").map(Number);
  start = { x: ev.clientX, y: ev.clientY, key: h ? props.selected[0] : keyAt(ev), shift: ev.shiftKey, view: { ...view.value },
            items: props.items, hx: h?.[0] ?? 0, hy: h?.[1] ?? 0 };
  mode.value = h ? "resize" : "press";
}
function onMove(ev: PointerEvent) {
  const p = pointers.get(ev.pointerId);
  if (!p) {
    if (ev.pointerType === "mouse" && !props.editing) emit("hover", keyAt(ev), ev.clientX, ev.clientY);
    return;
  }
  p.x = ev.clientX; p.y = ev.clientY;
  if (mode.value === "pinch") {
    const [a, b] = [...pointers.values()], r = box.value!.getBoundingClientRect();
    const d = Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)), x = (a.x + b.x) / 2, y = (a.y + b.y) / 2;
    zoomBy(d / pinch.d, x - r.left, y - r.top);
    view.value = { ...view.value, tx: view.value.tx + x - pinch.x, ty: view.value.ty + y - pinch.y };
    pinch = { d, x, y }; return;
  }
  const dx = ev.clientX - start.x, dy = ev.clientY - start.y;
  if (mode.value === "press") {
    if (Math.hypot(dx, dy) < 4) return;
    emit("hover", null, 0, 0);
    if (props.editing && start.key && !start.shift) {
      if (!props.selected.includes(start.key)) { emit("update:selected", [start.key]); moving = [start.key]; } else moving = props.selected;
      mode.value = "move";
    } else mode.value = props.editing && (props.marquee || start.shift) ? "marquee" : "pan";
  }
  const k = view.value.k;
  if (mode.value === "pan") { view.value = { ...start.view, tx: start.view.tx + dx, ty: start.view.ty + dy }; touched = true; }
  else if (mode.value === "marquee") {
    const a = toWorld(start.x, start.y)!, b = toWorld(ev.clientX, ev.clientY)!;
    band.value = { l: Math.min(a.x, b.x), t: Math.min(a.y, b.y), r: Math.max(a.x, b.x), b: Math.max(a.y, b.y) };
  } else if (mode.value === "move") drag(dx / k, dy / k, ev.altKey);
  else if (mode.value === "resize") {
    emit("update", start.items.map((i) => {
      if (i.key !== start.key) return i;
      const n = resizeItem(i, start.hx, start.hy, dx / k, dy / k, props.canvas.real ? 100 : 8, i.kind === "rack" ? i.h / i.w : undefined);
      return props.snap && props.canvas.real ? resizeItem(i, start.hx, start.hy, ...roundTo(i, n)) : n;
    }));
  }
}
/** 拉大小時寬深取到 5 公分的整數 */
function roundTo(i: FloorItem, n: FloorItem): [number, number, number] {
  const a = (i.rot * Math.PI) / 180, r = (v: number) => Math.max(100, Math.round(v / 50) * 50);
  const lw = start.hx * (r(n.w) - i.w), lh = start.hy * (r(n.h) - i.h);
  return [lw * Math.cos(a) - lh * Math.sin(a), lw * Math.sin(a) + lh * Math.cos(a), 100];
}
let moving: string[] = [];
function drag(dx: number, dy: number, free: boolean) {
  const mine = start.items.filter((i) => moving.includes(i.key)), rest = start.items.filter((i) => !moving.includes(i.key));
  const from = boundsOf(mine);
  let d = clampDelta(from, dx, dy, props.canvas);
  guides.value = [];
  if (props.snap && !free) {
    const at = { l: from.l + d.dx, t: from.t + d.dy, r: from.r + d.dx, b: from.b + d.dy };
    // 貼著同類對齊就好：機櫃對機櫃與實體物件；通道與文字不當成對齊對象
    const s = snapMove(at, rest.filter((i) => !isFlat(i)).map(aabb), { tol: 7 / view.value.k, canvas: props.canvas, grid: props.canvas.real ? TILE : undefined });
    d = clampDelta(from, d.dx + s.dx, d.dy + s.dy, props.canvas);
    guides.value = s.guides;
  }
  const only = mine.length === 1 && mine[0].type === "door" && !free;
  emit("update", start.items.map((i) => {
    if (!moving.includes(i.key)) return i;
    const n = { ...i, x: i.x + d.dx, y: i.y + d.dy };
    return only ? dockDoor(n, props.canvas, props.snap ? Infinity : 14 / view.value.k) : n;       // 門一定在牆上；按住 Alt 才可以放在中間（隔間的門）
  }));
}
function onUp(ev: PointerEvent) {
  if (!pointers.delete(ev.pointerId)) return;
  const m = mode.value;
  if (m === "pinch") { mode.value = pointers.size ? "pinch" : "idle"; if (pointers.size === 1) { mode.value = "idle"; pointers.clear(); } return; }
  mode.value = "idle"; guides.value = [];
  if (ev.type === "pointercancel") { if (m === "move" || m === "resize") emit("update", start.items); band.value = null; return; }
  if (m === "press") {
    if (props.editing) {
      if (!start.key) { if (!start.shift) emit("update:selected", []); }
      else if (start.shift) emit("update:selected", props.selected.includes(start.key) ? props.selected.filter((x) => x !== start.key) : [...props.selected, start.key]);
      else emit("update:selected", [start.key]);
    } else emit("pick", start.key);
  } else if (m === "marquee" && band.value) {
    const hit = itemsIn(props.items, band.value).map((i) => i.key);
    emit("update:selected", start.shift ? [...new Set([...props.selected, ...hit])] : hit);
  } else if (m === "move" || m === "resize") emit("commit");
  band.value = null;
}

// ── 疊在上面的東西（螢幕座標）──
const X = (v: number) => v * view.value.k + view.value.tx;
const Y = (v: number) => v * view.value.k + view.value.ty;
const chosen = computed(() => props.items.filter((i) => props.selected.includes(i.key)));
const outline = (i: FloorItem, grow: number) => ({ transform: `translate(${X(i.x)} ${Y(i.y)}) rotate(${i.rot})`,
  x: (-i.w * view.value.k) / 2 - grow, y: (-i.h * view.value.k) / 2 - grow, width: i.w * view.value.k + grow * 2, height: i.h * view.value.k + grow * 2 });
const group = computed(() => (chosen.value.length > 1 ? boundsOf(chosen.value) : null));
/** 可以拉大小：房間物件；還沒設定房間尺寸時機櫃也可以（那時候沒有真實大小） */
const resizable = computed(() => {
  const i = chosen.value.length === 1 && props.editing ? chosen.value[0] : null;
  return i && (i.kind === "object" || !props.canvas.real) ? i : null;
});
const handles = computed(() => {
  const i = resizable.value;
  if (!i) return [];
  const c = (i.rot * Math.PI) / 180, w = (i.w * view.value.k) / 2 + 3, h = (i.h * view.value.k) / 2 + 3;
  const all = i.kind === "rack" ? [[1, 1], [-1, -1], [1, -1], [-1, 1]]
    : i.type === "door" ? [[-1, 0], [1, 0]]
    : [[-1, -1], [0, -1], [1, -1], [1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0]].filter(([a, b]) => (a && b) || (a ? h > 14 : w > 14));
  return all.map(([a, b]) => ({ a, b, x: X(i.x) + a * w * Math.cos(c) - b * h * Math.sin(c), y: Y(i.y) + a * w * Math.sin(c) + b * h * Math.cos(c) }));
});
const gapLines = computed(() => {
  if (!props.canvas.real || !chosen.value.length || !(props.gaps || mode.value === "move")) return [];
  const rest = props.items.filter((i) => !props.selected.includes(i.key) && !isFlat(i)).map(aabb);
  return gapsAround(boundsOf(chosen.value), rest, props.canvas)
    .map((g) => ({ ...g, text: `${Math.round(g.dist / 10)} cm`, px: Math.hypot(X(g.x2) - X(g.x1), Y(g.y2) - Y(g.y1)) }))
    .filter((g) => g.px > 6);
});
const ticks = computed(() => {
  if (!rulers.value) return { x: [], y: [] };
  const step = rulerStep(view.value.k);
  const list = (size: number, pos: (v: number) => number, max: number, from: number) => {
    const out: { p: number; s: string }[] = [];
    for (let v = 0; v <= size + 1; v += step) { const p = pos(v); if (p >= from && p <= max) out.push({ p, s: String(Math.round(v / 100) / 10) }); }
    return out;
  };
  return { x: list(props.canvas.w, X, vw.value - 4, RX), y: list(props.canvas.h, Y, vh.value - 4, RY) };
});
const cursor = computed(() => (mode.value === "pan" || mode.value === "move" ? "grabbing" : props.editing && props.marquee ? "crosshair" : "grab"));
</script>

<template>
  <div ref="box" class="plan" :class="{ editing, quiet: byPointer }" :style="{ cursor, background: theme.outside }" tabindex="0" role="application" :aria-label="label"
       @wheel="onWheel" @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp" @pointercancel="onUp"
       @blur="byPointer = false" @pointerleave="emit('hover', null, 0, 0)" @contextmenu.prevent>
    <svg v-if="vw" :width="vw" :height="vh" xmlns="http://www.w3.org/2000/svg">
      <g :transform="`translate(${view.tx} ${view.ty}) scale(${view.k})`">
        <FloorScene :canvas="canvas" :items="items" :racks="racks" :theme="theme" :k="view.k" :fill="fill" :object-names="objectNames"
                    :image="image" :opacity="opacity" :lit="lit" />
      </g>

      <!-- 重疊 -->
      <template v-if="editing">
        <rect v-for="i in items.filter((x) => overlaps.has(x.key))" :key="`ov-${i.key}`" v-bind="outline(i, 1)" fill="rgba(220,60,61,0.16)" :stroke="theme.bad"
              stroke-width="1.5" stroke-dasharray="4 3" pointer-events="none" data-overlap />
      </template>
      <!-- 選取 -->
      <rect v-for="i in chosen" :key="`sel-${i.key}`" v-bind="outline(i, 1.5)" rx="2.5" fill="none" :stroke="theme.select" stroke-width="2" pointer-events="none" data-selected />
      <rect v-if="group" :x="X(group.l) - 8" :y="Y(group.t) - 8" :width="(group.r - group.l) * view.k + 16" :height="(group.b - group.t) * view.k + 16"
            fill="none" :stroke="theme.select" stroke-width="1" stroke-dasharray="5 4" opacity="0.7" pointer-events="none" />
      <!-- 對齊線與距離 -->
      <g pointer-events="none">
        <template v-for="(g, n) in guides" :key="`g${n}`">
          <line v-if="g.axis === 'x'" :x1="X(g.at)" :x2="X(g.at)" :y1="Y(g.from) - 12" :y2="Y(g.to) + 12" :stroke="theme.guide" stroke-width="1" data-guide />
          <line v-else :y1="Y(g.at)" :y2="Y(g.at)" :x1="X(g.from) - 12" :x2="X(g.to) + 12" :stroke="theme.guide" stroke-width="1" data-guide />
        </template>
        <g v-for="g in gapLines" :key="g.side">
          <line :x1="X(g.x1)" :y1="Y(g.y1)" :x2="X(g.x2)" :y2="Y(g.y2)" :stroke="theme.guide" stroke-width="1" stroke-dasharray="3 3" />
          <g v-if="g.px > 24" :transform="`translate(${(X(g.x1) + X(g.x2)) / 2} ${(Y(g.y1) + Y(g.y2)) / 2})`">
            <rect :x="-g.text.length * 3.3 - 5" y="-9" :width="g.text.length * 6.6 + 10" height="18" rx="4" :fill="theme.guide" />
            <text text-anchor="middle" y="4" font-size="11" font-weight="600" :fill="theme.dark ? '#0f172a' : '#ffffff'" data-gap>{{ g.text }}</text>
          </g>
        </g>
      </g>
      <g v-for="p in handles" :key="`${p.a},${p.b}`" :data-handle="`${p.a},${p.b}`" style="cursor: move">
        <circle :cx="p.x" :cy="p.y" r="13" fill="transparent" />
        <rect :x="p.x - 4.5" :y="p.y - 4.5" width="9" height="9" rx="2" :fill="theme.floor" :stroke="theme.select" stroke-width="1.8" />
      </g>
      <rect v-if="band" :x="X(band.l)" :y="Y(band.t)" :width="(band.r - band.l) * view.k" :height="(band.b - band.t) * view.k"
            :fill="theme.select" fill-opacity="0.12" :stroke="theme.select" stroke-width="1" pointer-events="none" data-band />

      <!-- 尺標（公尺） -->
      <g v-if="rulers" pointer-events="none" font-size="10" :fill="theme.muted" data-rulers>
        <rect x="0" y="0" :width="vw" :height="RY" :fill="theme.outside" /><rect x="0" y="0" :width="RX" :height="vh" :fill="theme.outside" />
        <path :d="`M${RX} ${RY}H${vw}M${RX} ${RY}V${vh}`" :stroke="theme.tileMajor" fill="none" />
        <g v-for="m in ticks.x" :key="`x${m.s}`"><line :x1="m.p" :x2="m.p" :y1="RY - 5" :y2="RY" :stroke="theme.muted" /><text :x="m.p" y="11" text-anchor="middle">{{ m.s }}</text></g>
        <g v-for="m in ticks.y" :key="`y${m.s}`"><line :y1="m.p" :y2="m.p" :x1="RX - 5" :x2="RX" :stroke="theme.muted" /><text :x="RX - 8" :y="m.p + 3.5" text-anchor="end">{{ m.s }}</text></g>
        <rect x="0" y="0" :width="RX" :height="RY" :fill="theme.outside" /><text x="15" y="12" text-anchor="middle" font-weight="600">m</text>
      </g>
    </svg>
    <slot />
  </div>
</template>

<style scoped>
.plan {
  position: relative; width: 100%; height: 100%; overflow: hidden;
  border: 1px solid rgba(127, 127, 127, 0.25); border-radius: 10px;
  touch-action: none; user-select: none; -webkit-user-select: none; outline: none;
}
.plan:not(.quiet):focus-visible { box-shadow: 0 0 0 2px rgba(24, 160, 88, 0.45); }
.plan > svg { display: block; }
</style>
