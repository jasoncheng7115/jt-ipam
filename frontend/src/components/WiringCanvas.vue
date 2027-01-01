<script setup lang="ts">
/**
 * 接線圖的畫面，座標是 mm。只負責畫與回報滑鼠動作，資料由外面給。
 *
 * 兩張 SVG 疊在一起，各是一個圖層：下面是機櫃與設備圖（WiringPlates，幾千筆路徑），上面是線、名稱與孔。滑過一條線、
 * 拖線、捲動時只動上面那張；縮放時先把畫好的圖放大縮小，停下來才照新的大小重畫。匯出時再合成一張（snapshot）。
 *
 * - 點孔：發出 hole；按住一個孔拖到另一個孔也算（先發起點、放開時發終點）
 * - 按住線頭（孔裡的，或畫在設備邊緣的）拖到別的孔：plug（開始）、hole（放在哪一孔）、unplug（放開）
 * - 點設備：發出 device；空白處按住拖動、或按住空白鍵在任何地方拖動：移動畫面
 * - 點線：發出 cable；按住線拖：drag（一路發座標），放開時 drop
 */
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useThemeVars } from "naive-ui";
import WiringHoles from "@/components/WiringHoles.vue";
import WiringLooseEnd from "@/components/WiringLooseEnd.vue";
import WiringPlates from "@/components/WiringPlates.vue";
import WiringTip from "@/components/WiringTip.vue";
import { useZoomCentre } from "@/composables/useZoomCentre";
import type { Drawn, Pt } from "@/wiring/route";
import { namesOf, type Hole, type StagePanel } from "@/wiring/stage";

export interface CanvasWire { drawn: Drawn; color: string; /** 電力線：畫粗一點 */ power?: boolean; planned: boolean; auto: boolean; tag: string | null; tip: string; /** 兩端的孔：確定、推定、看不出是哪一孔（畫在設備邊緣） */ ends: ("ok" | "guess" | "edge")[] }
const props = defineProps<{
  panels: StagePanel[]; w: number; h: number; /** 名稱與標籤的字級 */ text: number; zoom: number; wires: CanvasWire[];
  /** 亮著的線（選到的那一整條路徑）；空的＝全部照常 */
  lit: Set<string>; hot: string | null;
  /** 點了哪一台設備：框起來，不是它的線變淡（`lit` 是它的線，一條都沒有就全部變淡） */ focus: string | null;
  /** 起點選好（或正在改接）之後，這個孔能不能接 */ fits: (h: Hole) => boolean;
  /** 起點：下一個點的孔會跟它接起來 */
  from: Hole | null; /** 起點往後會一起接的孔、已經有線的孔 */ busy: Map<string, "connected" | "planned">;
  /** 正在幫某個埠指定孔 */ placing: boolean; canEdit: boolean;
  /** 正在改接的線：另一端在哪裡（沒有畫在這張圖上就是原本的孔） */ moving: { id: string; at: Pt } | null;
  /** 正在找孔的埠在哪一台：那一台還空著的插槽可以直接選卡 */ seek: string | null;
  links: { id: string; a: Pt; b: Pt }[]; finish: Record<string, { kind?: string | null; finish?: string | null }>;
  tips: (h: Hole) => string[];
}>();
const emit = defineEmits<{ (e: "hole", h: Hole): void; (e: "cable", id: string | null): void; (e: "hover", id: string | null): void; /** 點了設備（不是孔也不是線） */ (e: "device", id: string): void; (e: "drag", id: string, at: Pt, first: boolean): void; (e: "drop", id: string): void; (e: "plug", id: string | null, h: Hole | null, end: number): void; (e: "unplug"): void; /** 按了機殼上的主機板背板：選一塊，或修改 */ (e: "board", device: string, bay: string): void }>();
const { t } = useI18n(), theme = useThemeVars();
const svg = ref<SVGSVGElement | null>(null), wrap = ref<HTMLElement | null>(null), pointer = shallowRef<Pt | null>(null);
const plates = ref<InstanceType<typeof WiringPlates> | null>(null), tip = ref<InstanceType<typeof WiringTip> | null>(null), veil = ref<HTMLElement | null>(null);
/** 匯出用：兩張合成一張 */
function snapshot(): SVGSVGElement | null {
  const under = plates.value?.svg, over = svg.value;
  if (!under || !over) return null;
  const one = under.cloneNode(true) as SVGSVGElement;
  one.append(...Array.from(over.cloneNode(true).childNodes));
  return one;
}
defineExpose({ svg, wrap, snapshot });

/** 正在縮放時圖還是 `sized` 那個大小，用 transform 放大縮小（不必重畫）；停 160 毫秒才真的照新的大小畫 */
const sized = ref(props.zoom);
let settle = 0;
watch(() => props.zoom, () => { clearTimeout(settle); settle = window.setTimeout(() => { sized.value = props.zoom; }, 160); });
watch([() => props.w, () => props.h], () => { clearTimeout(settle); sized.value = props.zoom; });
onBeforeUnmount(() => clearTimeout(settle));

useZoomCentre(wrap, computed(() => props.zoom), ".wc-size");

/** 蓋在圖上的一片透明：移動畫面時滑鼠只碰得到它，底下幾千個元素不必一直比對，也不用每個都改游標 */
function cover(mode: "" | "grab" | "grabbing") {
  const v = veil.value, r = wrap.value?.getBoundingClientRect();
  if (!v || !r) return;
  v.style.display = mode ? "block" : "none"; v.style.cursor = mode;
  v.style.left = `${r.left}px`; v.style.top = `${r.top}px`; v.style.width = `${r.width}px`; v.style.height = `${r.height}px`;
}

const at = (e: PointerEvent): Pt => { const m = svg.value!.getScreenCTM()!; return { x: (e.clientX - m.e) / m.a, y: (e.clientY - m.f) / m.d }; };
let down: { hole?: Hole; cable?: string; /** 按在線頭上：拖動就是改接 */ plug?: { hole: Hole | null; id: string | null; end: number }; /** 按在空白處：拖動就是移動畫面 */ pan?: { left: number; top: number; /** 按著空白鍵：只移動畫面 */ space?: boolean }; /** 按在哪一台設備上 */ device?: string; x: number; y: number; moved: boolean } | null = null;
const far = (e: PointerEvent) => !!down && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5;

function onHole(e: PointerEvent, h: Hole) {
  if (e.button) return;
  e.stopPropagation();
  (e.target as Element).releasePointerCapture?.(e.pointerId);                // 觸控會自動抓住起點，放開它才收得到終點的事件
  if (props.canEdit && !props.from && !props.placing && props.busy.has(h.id)) { down = { plug: { hole: h, id: null, end: 0 }, x: e.clientX, y: e.clientY, moved: false }; return; }
  down = { hole: h, x: e.clientX, y: e.clientY, moved: false };
  emit("hole", h);
}
function upHole(h: Hole) {
  if (down?.plug) { if (down.moved && down.plug.hole?.id !== h.id) emit("hole", h); return; }
  if (down?.hole && down.moved && down.hole.id !== h.id && props.from?.id === down.hole.id) emit("hole", h);
}
function onCable(e: PointerEvent, id: string) {
  if (e.button || props.from || props.placing) return;
  e.stopPropagation();
  const d = props.wires.find((w) => w.drawn.id === id)?.drawn, p = at(e), end = d ? [d.pts[0], ...(d.tag ? [] : [d.pts[d.pts.length - 1]])].findIndex((q) => Math.hypot(q.x - p.x, q.y - p.y) < 8) : -1;
  if (props.canEdit && end >= 0) { down = { plug: { hole: null, id, end }, cable: id, x: e.clientX, y: e.clientY, moved: false }; return; }
  down = { cable: id, x: e.clientX, y: e.clientY, moved: false };
  if (props.canEdit) svg.value?.setPointerCapture(e.pointerId);
}
/** 看不出是哪個孔的線頭：整個圓點都抓得到，不會被旁邊的線擋住 */
const grips = computed(() => (props.canEdit ? props.wires.flatMap((w) => w.ends.flatMap((k, i) => { const p = i ? w.drawn.pts[w.drawn.pts.length - 1] : w.drawn.pts[0]; return k === "edge" && !(i && w.drawn.tag) ? [{ id: w.drawn.id, end: i, x: p.x, y: p.y, tip: w.tip }] : []; })) : []));
function onGrip(e: PointerEvent, g: { id: string; end: number }) {
  if (e.button || props.from || props.placing || props.moving) return;
  e.stopPropagation();
  (e.target as Element).releasePointerCapture?.(e.pointerId);
  down = { plug: { hole: null, id: g.id, end: g.end }, cable: g.id, x: e.clientX, y: e.clientY, moved: false };
}
/** 開口與插槽：平常編輯時都能按；正在找孔時只留那一台還空著的，線頭放上去也算 */
const picking = computed(() => props.placing || !!props.moving);
const openings = computed(() => (!props.canEdit || props.from ? [] : props.panels.flatMap((p) => p.boxes.flatMap((b) => (picking.value && b.id !== props.seek ? [] : [
  ...(b.board && !(picking.value && !b.board.empty) ? [{ ...b.board, id: `${p.face}${b.id}${b.board.key}`, device: b.id, slot: false }] : []),
  ...(b.slots ?? []).filter((s) => !picking.value || (s.empty && !s.drive)).map((s) => ({ ...s, id: `${p.face}${b.id}${s.key}`, device: b.id, slot: true }))])))));
function onOpening(o: { device: string; key: string }) { if (down?.plug && down.moved) emit("board", o.device, o.key); }
/** 拖線拖到邊緣：圖跟著捲，畫面外的孔也接得到 */
let edge: { x: number; y: number } | null = null, timer = 0, last: PointerEvent | null = null;
function roll() {
  if (!edge || !down?.moved || !wrap.value) { timer = 0; return; }
  wrap.value.scrollLeft += edge.x; wrap.value.scrollTop += edge.y;
  if (last && (props.from || props.moving)) pointer.value = at(last);
  timer = requestAnimationFrame(roll);
}
function nearEdge(e: PointerEvent) {
  const r = wrap.value?.getBoundingClientRect(), push = (v: number, a: number, b: number) => (v < a + 36 ? Math.max(-14, (v - a - 36) / 3) : v > b - 36 ? Math.min(14, (v - b + 36) / 3) : 0);
  last = e;
  // 已經指到孔了就不捲，不然孔會從滑鼠下面跑掉、線接到別的孔；緊貼著邊緣時照樣捲
  const tight = r && Math.min(e.clientX - r.left, r.right - e.clientX, e.clientY - r.top, r.bottom - e.clientY) < 8, at = (e.target as Element | null)?.closest?.("[data-hole],[data-board],[data-slot]");
  edge = r && (tight || !at) && down?.moved && (down.plug || down.hole) ? { x: push(e.clientX, r.left, r.right), y: push(e.clientY, r.top, r.bottom) } : null;
  if (edge && !edge.x && !edge.y) edge = null;
  if (edge && !timer) timer = requestAnimationFrame(roll);
}
onBeforeUnmount(() => cancelAnimationFrame(timer));
function onMove(e: PointerEvent) {
  if (down && e.pointerType === "mouse" && !e.buttons) { down = null; edge = null; cover(""); }      // 放開的那一下沒收到（放開時畫面剛好重排）：拖曳到此為止
  if (props.from || props.moving || down?.plug) pointer.value = at(e);
  if (!down) return;
  if (!down.moved && !far(e)) return;
  const first = !down.moved;
  down.moved = true;
  if (!down.pan) nearEdge(e);
  if (down.pan && wrap.value) { wrap.value.scrollLeft = down.pan.left - (e.clientX - down.x); wrap.value.scrollTop = down.pan.top - (e.clientY - down.y); }
  if (down.plug) { if (first) { tip.value?.hide(); emit("plug", down.plug.id, down.plug.hole, down.plug.end); } return; }
  if (down.cable && props.canEdit) { tip.value?.hide(); emit("drag", down.cable, at(e), first); }
}
function onUp() {
  if (down?.plug && down.moved) emit("unplug");
  else if (down?.plug?.hole) emit("hole", down.plug.hole);
  else if (down?.cable) { if (down.moved && props.canEdit) emit("drop", down.cable); else emit("cable", down.cable); }
  else if (down?.pan && !down.pan.space && !down.moved) { if (down.device) emit("device", down.device); else emit("cable", null); }
  down = null; edge = null; cover(space.value ? "grab" : "");
}
/** 空白處：點一下取消選取；按住拖動移動畫面（觸控本來就能用手指捲） */
function onBack(e: PointerEvent) {
  if (e.button || (e.target as Element).closest("[data-hole],[data-cable]")) return;
  const device = (e.target as Element).closest<HTMLElement>("[data-device]")?.dataset.device;
  if (e.pointerType === "touch" || !wrap.value) { if (device) emit("device", device); else emit("cable", null); return; }
  grab(e, device);
}
function grab(e: PointerEvent, device?: string, by = false) {
  const el = wrap.value!;
  (document.activeElement as HTMLElement | null)?.blur?.();
  down = { pan: { left: el.scrollLeft, top: el.scrollTop, space: by }, device, x: e.clientX, y: e.clientY, moved: false };
  cover("grabbing"); veil.value?.setPointerCapture(e.pointerId); e.preventDefault();
}
/** 滑鼠在圖上時按住空白鍵（或用滑鼠中鍵）：不管底下是孔、線還是設備，拖曳都是移動畫面 */
const space = ref(false), over = ref(false);
const typing = (t: EventTarget | null) => t instanceof HTMLElement && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
function onSpace(e: KeyboardEvent) {
  if (e.code !== "Space") return;
  if (e.type === "keyup") { if (space.value) { e.preventDefault(); letGo(); } return; }
  if (!over.value || typing(e.target)) return;
  e.preventDefault(); if (space.value) return;
  space.value = true; if (!down?.pan) cover("grab"); tip.value?.hide();
}
const letGo = () => { space.value = false; if (!down?.pan) cover(""); };
let held = false;                                                            // 這一下是移動畫面：放開時的點擊不算
function onGrab(e: PointerEvent) { held = (space.value && !e.button || e.button === 1) && !!wrap.value; if (held) { e.stopPropagation(); grab(e, undefined, true); } }
function onVeil(e: PointerEvent) { onGrab(e); held = false; }            // 點擊事件落在這片透明上，不會傳到圖
function onClick(e: MouseEvent) { if (held) { e.stopPropagation(); held = false; } }
onMounted(() => { window.addEventListener("keydown", onSpace); window.addEventListener("keyup", onSpace); window.addEventListener("blur", letGo); });
onBeforeUnmount(() => { window.removeEventListener("keydown", onSpace); window.removeEventListener("keyup", onSpace); window.removeEventListener("blur", letGo); });
function show(e: PointerEvent, lines: string[]) { if (!down?.moved && !space.value) tip.value?.show(e.clientX, e.clientY, lines); }

const order = computed(() => { const lit = props.lit, hot = props.hot; return lit.size || hot ? [...props.wires].sort((a, b) => +(lit.has(a.drawn.id) || a.drawn.id === hot) - +(lit.has(b.drawn.id) || b.drawn.id === hot)) : props.wires; });
const dim = (id: string) => props.moving?.id === id || (props.lit.size > 0 || !!props.focus) && !props.lit.has(id) && id !== props.hot;
/** 線頭朝哪裡：最後那段的方向（上下左右）；線頭前面一小截的轉彎不算 */
function facing(pts: Pt[], end: number) {
  const way = end ? [...pts].reverse() : pts, a = way[0], b = way.find((p) => Math.hypot(p.x - a.x, p.y - a.y) > 14) ?? way[way.length - 1], dx = a.x - b.x, dy = a.y - b.y;
  return Math.abs(dx) >= Math.abs(dy) ? (dx < 0 ? 180 : 0) : dy < 0 ? 270 : 90;
}
const strong = (id: string) => props.lit.has(id) && !props.focus || id === props.hot;
</script>

<template>
  <div ref="wrap" class="wc-wrap" @pointerenter="over = true" @pointerleave="over = false">
    <div class="wc-size" :style="{ width: `${w * zoom}px`, height: `${h * zoom}px` }">
    <div class="wc" :class="{ 'wc--pick': from || placing || moving, 'wc--edit': canEdit, 'wc--space': space }" :style="{ width: `${w * sized}px`, height: `${h * sized}px`, transform: zoom === sized ? undefined : `scale(${zoom / sized})` }" data-testid="wiring-canvas"
         @pointerdown.capture="onGrab" @click.capture="onClick" @pointermove="onMove" @pointerup="onUp" @pointercancel="onUp" @pointerdown="onBack" @pointerleave="tip?.hide()">
    <wiring-plates ref="plates" :panels="panels" :w="w" :h="h" :text="text" :finish="finish" />
    <svg ref="svg" class="wc-over" :viewBox="`0 0 ${w} ${h}`" xmlns="http://www.w3.org/2000/svg" font-family="system-ui, sans-serif"><g style="pointer-events: visiblePainted">
      <template v-if="focus"><template v-for="p in panels" :key="`f-${p.rack}-${p.face}`"><rect v-for="b in p.boxes.filter((q) => q.id === focus)" :key="b.id" :x="b.x - 2" :y="b.y - 2" :width="b.w + 4" :height="b.h + 4" rx="3" fill="none" stroke="#2080f0" stroke-width="3.4" pointer-events="none" data-tool data-testid="wiring-focus" /></template></template>

      <!-- 主機板背板：編輯時按一下選主機板或修改（畫在線與孔的下面，不擋它們） -->
      <g v-for="o in openings" :key="o.id" class="wc-board" :data-board="o.slot ? undefined : o.device" :data-slot="o.slot ? `${o.device}|${o.key}` : undefined" data-tool @pointerdown.stop @pointerup="onOpening(o)" @click="emit('board', o.device, o.key)">
        <rect :x="o.x - o.w / 2" :y="o.y - o.h / 2" :width="o.w" :height="o.h" rx="2" :class="{ empty: o.empty && (!o.slot || picking), slot: o.slot }"><title>{{ t(o.slot ? (o.empty ? "wiring.slot_choose" : "wiring.slot_change") : o.empty ? "cards.board_choose" : "cards.board_edit") }}</title></rect>
        <text v-if="o.empty && !o.slot" :x="o.x" :y="o.y" :font-size="Math.min(15, o.h * 0.4, o.w / 8)" text-anchor="middle" dominant-baseline="central">+ {{ t("cards.board_choose") }}</text>
        <text v-else-if="picking && o.slot" :x="o.x" :y="o.y" :font-size="Math.min(14, o.h * 0.8, o.w * 0.8)" text-anchor="middle" dominant-baseline="central">+</text>
      </g>

      <!-- 孔：先畫可以點的底，線畫在上面；線不擋孔的點擊（孔再疊一層透明的在最上面） -->
      <g v-for="x in order" :key="x.drawn.id" :data-cable="x.drawn.id" :data-lit="strong(x.drawn.id) || undefined" :opacity="dim(x.drawn.id) ? 0.13 : 1" class="wc-cable"
         @pointerenter="(e) => { emit('hover', x.drawn.id); show(e, x.tip.split('\n')); }" @pointerleave="emit('hover', null); tip?.hide()" @pointerdown="(e) => onCable(e, x.drawn.id)">
        <path :d="x.drawn.d" fill="none" stroke="transparent" stroke-width="11" />
        <path :d="x.drawn.d" fill="none" stroke="#ffffff" :stroke-width="strong(x.drawn.id) ? 8 : x.power ? 5.8 : 4.6" stroke-linecap="round" stroke-linejoin="round" opacity="0.75" />
        <path :d="x.drawn.d" fill="none" :stroke="x.color" :stroke-width="strong(x.drawn.id) ? 5 : x.power ? 4 : 2.8" stroke-linecap="round" stroke-linejoin="round" :stroke-dasharray="x.planned ? '9 6' : undefined" />
        <!-- 自動推斷出來的線：線上有一串白點 -->
        <path v-if="x.auto" :d="x.drawn.d" fill="none" stroke="#ffffff" stroke-width="1.9" stroke-linecap="round" stroke-dasharray="0.1 9" data-auto />
        <template v-for="(q, i) in [x.drawn.pts[0], ...(x.drawn.tag ? [] : [x.drawn.pts[x.drawn.pts.length - 1]])]" :key="i">
          <g v-if="x.ends[i] === 'guess'" data-end="guess"><circle :cx="q.x" :cy="q.y" r="5.6" fill="#f0a020" stroke="#fff" stroke-width="1.2" /><text :x="q.x" :y="q.y" font-size="9" font-weight="700" fill="#fff" text-anchor="middle" dominant-baseline="central">?</text></g>
          <wiring-loose-end v-else-if="x.ends[i] === 'edge'" data-end="edge" :x="q.x" :y="q.y" :color="x.color" :turn="facing(x.drawn.pts, i)" />
          <circle v-else :cx="q.x" :cy="q.y" r="3.6" :fill="x.color" stroke="#fff" stroke-width="1.2" />
        </template>
      </g>
      <!-- 文字放在線的上面、底色蓋住後面的線：線再多也讀得到名稱 -->
      <g fill="currentColor" class="wc-halo" :stroke-width="text * 0.45">
        <template v-for="p in panels" :key="`n-${p.rack}-${p.face}`"><text v-for="n in namesOf(p.boxes, text * 1.25)" :key="n.y" :x="p.x - 8" :y="n.y" :font-size="text" text-anchor="end" dominant-baseline="central">{{ n.text }}<title>{{ n.full }}</title></text></template>
        <template v-for="x in order" :key="`t-${x.drawn.id}`"><text v-if="x.drawn.tag" :x="x.drawn.tag.x + 5" :y="x.drawn.tag.y" :font-size="text * 0.95" :fill-opacity="dim(x.drawn.id) ? 0.25 : 1" pointer-events="none" dominant-baseline="central" :data-tag="x.drawn.id">{{ x.tag }}</text></template>
      </g>
      <line v-for="l in links" :key="l.id" :x1="l.a.x" :y1="l.a.y" :x2="l.b.x" :y2="l.b.y" stroke="#e8730c" stroke-width="2.4" stroke-dasharray="3 5" stroke-linecap="round" />

      <wiring-holes :panels="panels" :from="from?.id ?? null" :busy="busy" :fits="fits" @down="onHole" @up="upHole" @enter="(e, q) => show(e, tips(q))" @leave="tip?.hide()" />
      <circle v-for="g in grips" :key="`${g.id}${g.end}`" :cx="g.x" :cy="g.y" r="8" fill="transparent" class="wc-grip" :data-grip="g.id" data-tool @pointerdown="(e) => onGrip(e, g)" @pointerenter="(e) => { emit('hover', g.id); show(e, [...g.tip.split('\n'), t('wiring.pin_hint')]); }" @pointerleave="emit('hover', null); tip?.hide()" />
      <path v-if="moving && pointer" :d="`M${moving.at.x} ${moving.at.y}L${pointer.x} ${pointer.y}`" stroke="#e8730c" stroke-width="3.4" stroke-dasharray="7 5" fill="none" pointer-events="none" data-testid="wiring-moving" />
      <path v-if="from && pointer" :d="`M${from.x} ${from.y}L${pointer.x} ${pointer.y}`" stroke="#18a058" stroke-width="3" stroke-dasharray="7 5" fill="none" pointer-events="none" />
    </g></svg>
    </div></div>
    <div ref="veil" class="wc-veil" data-testid="wiring-veil" @pointerdown="onVeil" @pointermove="onMove" @pointerup="onUp" @pointercancel="onUp" />
    <wiring-tip ref="tip" />
  </div>
</template>

<style scoped>
.wc-wrap { overflow: auto; max-width: 100%; scrollbar-width: auto; scrollbar-color: auto; }
/* 捲軸一直看得到：macOS 平常把捲軸藏起來，看不出右邊還有東西。全站的 scrollbar-color 會讓下面這幾條失效，所以上面先還原 */
.wc-wrap::-webkit-scrollbar { width: 11px; height: 11px; }
.wc-wrap::-webkit-scrollbar-thumb { border: 2px solid transparent; border-radius: 6px; background: rgba(127, 127, 127, 0.55) content-box; }
.wc-wrap::-webkit-scrollbar-thumb:hover { background-color: rgba(127, 127, 127, 0.8); }
.wc-wrap::-webkit-scrollbar-track { background: rgba(127, 127, 127, 0.1); }
.wc-wrap::-webkit-scrollbar-corner { background: transparent; }
.wc-size { overflow: hidden; }
.wc-veil { display: none; position: fixed; z-index: 5; }
.wc { position: relative; transform-origin: 0 0; touch-action: pan-x pan-y; user-select: none; -webkit-user-select: none; }
/* 各自一個圖層：上面的線與孔變了，下面的設備圖不用重畫 */
.wc-plates, .wc-over { display: block; position: absolute; inset: 0; width: 100%; height: 100%; will-change: transform; }
.wc-over { pointer-events: none; }
.wc-cable { cursor: pointer; }
.wc-halo { stroke: v-bind("theme.cardColor"); stroke-linejoin: round; paint-order: stroke; }
.wc-board { cursor: pointer; }
.wc-board rect { fill: transparent; }
.wc-board rect.empty { fill: rgba(24, 160, 88, 0.22); stroke: #18a058; stroke-width: 1.4; stroke-dasharray: 5 4; }
.wc-board:hover rect { stroke: #18a058; stroke-width: 1.8; }
.wc-board text { fill: #fff; font-weight: 600; pointer-events: none; }
.wc-grip { cursor: grab; }
.wc-grip:hover { stroke: #e8730c; stroke-width: 1.6; }
.wc--pick .wc-grip { pointer-events: none; }
.wc :deep(.wc-hole) { stroke-width: 1.4; }
.wc--edit :deep(.wc-hole), .wc :deep(.wc-hole--busy) { cursor: pointer; }
.wc--edit:not(.wc--pick) :deep(.wc-hole--busy) { cursor: grab; }
.wc--edit :deep(.wc-hole:not(.wc-hole--busy):hover) { stroke: #18a058; fill: rgba(24, 160, 88, 0.28); }
.wc :deep(.wc-hole--busy:hover) { stroke: #2080f0; fill: rgba(32, 128, 240, 0.25); }
.wc :deep(.wc-hole--from) { stroke: #18a058; stroke-width: 2.4; fill: rgba(24, 160, 88, 0.45); }
.wc--pick { cursor: crosshair; }
.wc :deep([data-device]) { cursor: pointer; }
.wc--pick :deep([data-device]) { cursor: inherit; }
.wc--pick :deep(.wc-hole--no) { pointer-events: none; }
.wc--pick :deep(.wc-hole:not(.wc-hole--busy):not(.wc-hole--no)) { stroke: rgba(24, 160, 88, 0.75); }
.wc--pick .wc-cable { pointer-events: none; }
</style>
