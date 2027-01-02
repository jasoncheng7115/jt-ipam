<script setup lang="ts">
/** 編輯主機板的背板：拖拉零件換位置、加零件、刪零件；網路孔、光纖孔、序列埠另外可以改名稱與速率。 */
import { computed, ref, shallowRef, toRaw, watch } from "vue";
import { useI18n } from "vue-i18n";
import { NButton, NIcon, NInput, NSelect, NTag } from "naive-ui";
import BoardPicture from "@/components/BoardPicture.vue";
import { BOARD_MEDIA, BOARD_SIZE, freeSpot, isBoardSocket, keepIn, nextPortName, overlapping, snapPart, type BoardKind, type BoardPart, type Guide } from "@/faceplate/board";
import { BOARD_VIEW } from "@/faceplate/draw";
import { DeleteIcon, PlusIcon, UndoIcon } from "@/icons";

const props = defineProps<{ parts: BoardPart[]; disabled?: boolean }>();
const emit = defineEmits<{ (e: "update:parts", v: BoardPart[]): void }>();
const { t } = useI18n();
const { w: VW, h: VH, x: PX, y: PY } = BOARD_VIEW, MAX_PARTS = 60;
/** 規格名稱不翻譯；其他的照介面語言 */
const NAMES: Partial<Record<BoardKind, string>> = { rj: "RJ45", sfp: "SFP", qsfp: "QSFP", com: "COM (DE-9)", rjc: "COM (RJ45)", ps2: "PS/2", usb: "USB x 1", usb2: "USB x 2", usbc: "USB-C", hdmi: "HDMI", dp: "DP", vga: "VGA", dvi: "DVI", wifi: "Wi-Fi", mdp: "Mini DP", esata: "eSATA", lpt: "LPT", spdif: "S/PDIF", dc: "DC", fw: "FireWire", coax: "S/PDIF (RCA)" };
const nameOf = (k: BoardKind) => NAMES[k] ?? t(`cards.board_part_${k}`);
const kinds = Object.keys(BOARD_SIZE) as BoardKind[];

const picked = ref<number | null>(null), svg = ref<SVGSVGElement | null>(null);
const current = computed(() => (picked.value === null ? null : props.parts[picked.value] ?? null));
/** 復原：每一次動作之前的樣子。外面換了一塊板（不是這裡改的）就重新開始 */
const past = shallowRef<BoardPart[][]>([]);
let mine: BoardPart[] | null = null;
watch(() => props.parts, (v) => { if (toRaw(v) !== mine) { past.value = []; picked.value = null; } });
function send(v: BoardPart[]) { mine = v; emit("update:parts", v); }
function keep() { past.value = [...past.value.slice(-49), props.parts]; }
function undo() { const had = past.value[past.value.length - 1]; if (!had) return; past.value = past.value.slice(0, -1); picked.value = null; send(had); }
const patch = (i: number, v: Partial<BoardPart>) => send(props.parts.map((p, n) => (n === i ? { ...p, ...v } : p)));

function add(k: BoardKind) {
  keep();
  const p: BoardPart = { k, ...freeSpot(k, props.parts), ...(isBoardSocket(k) ? { n: nextPortName(k, props.parts), m: BOARD_MEDIA[k]![0][0] } : {}) };
  send([...props.parts, p]);
  picked.value = props.parts.length;
}
/** 打字算一次動作：開始打的時候才記下之前的樣子 */
let typing = false;
function startTyping() { typing = false; }
function rename(v: string) { if (picked.value === null) return; if (!typing) { keep(); typing = true; } patch(picked.value, { n: v }); }
function drop(i: number) { keep(); picked.value = null; send(props.parts.filter((_p, n) => n !== i)); }

/** 拖拉：畫面座標換成 mm */
let drag: { i: number; dx: number; dy: number; moved: boolean } | null = null;
const guides = shallowRef<Guide[]>([]);
function where(e: PointerEvent) { const r = svg.value!.getBoundingClientRect(); return { x: ((e.clientX - r.left) / r.width) * VW - PX, y: ((e.clientY - r.top) / r.height) * VH - PY }; }
function down(e: PointerEvent, i: number) {
  if (props.disabled || e.button) return;
  const at = where(e), p = props.parts[i];
  picked.value = i; drag = { i, dx: at.x - p.x, dy: at.y - p.y, moved: false };
  (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
}
function move(e: PointerEvent) {
  if (!drag) return;
  // 靠近別的零件就對齊；按住 Alt 不對齊。畫面上大約 8 px 以內算靠近，小畫面換算回 mm 才拉得準
  const at = where(e), p = props.parts[drag.i], me = drag.i, x = at.x - drag.dx, y = at.y - drag.dy;
  if (!drag.moved && Math.hypot(x - p.x, y - p.y) * (svg.value!.getBoundingClientRect().width / VW) < 3) return;      // 只是點一下，手抖不算拖
  const near = Math.min(3, Math.max(1.2, (8 / svg.value!.getBoundingClientRect().width) * VW)), snap = e.altKey ? null : snapPart(p.k, x, y, props.parts.filter((_q, n) => n !== me), near), to = snap ? { x: snap.x, y: snap.y } : keepIn(p.k, x, y);
  guides.value = snap?.guides ?? [];
  if (to.x === p.x && to.y === p.y) return;
  if (!drag.moved) { keep(); drag.moved = true; }
  patch(drag.i, to);
}
function up() { drag = null; guides.value = []; }
function key(e: KeyboardEvent, i: number) {
  if (props.disabled) return;
  const step = e.shiftKey ? 5 : 0.5, by = ({ ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] } as Record<string, [number, number]>)[e.key];
  if (by) { e.preventDefault(); keep(); patch(i, keepIn(props.parts[i].k, props.parts[i].x + by[0], props.parts[i].y + by[1])); }
  else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); drop(i); }
}
const clash = computed(() => overlapping(props.parts));
const repeated = computed(() => { const seen = props.parts.flatMap((p) => (isBoardSocket(p.k) ? [(p.n ?? "").trim().toLowerCase()] : [])); return new Set(seen.filter((n, i) => seen.indexOf(n) !== i)); });
const badName = computed(() => !!current.value && isBoardSocket(current.value.k) && (!current.value.n?.trim() || repeated.value.has(current.value.n.trim().toLowerCase())));
const media = computed(() => (current.value ? BOARD_MEDIA[current.value.k] ?? [] : []).map(([value, label]) => ({ value, label })));
const tag = (p: BoardPart) => { const [w, h] = BOARD_SIZE[p.k], n = p.n ?? "", size = Math.min(4.2, (w + 4) / Math.max(1, n.length * 0.58)); return { x: PX + p.x + w / 2, y: PY + p.y + h / 2, size, text: n }; };
</script>

<template>
  <div class="be" data-testid="board-editor">
    <div class="be-pic">
      <BoardPicture :panel="parts" />
      <svg ref="svg" class="be-top" :viewBox="`0 0 ${VW} ${VH}`" @click.self="picked = null">
        <template v-for="(p, i) in parts" :key="i">
          <text v-if="isBoardSocket(p.k)" :x="tag(p).x" :y="tag(p).y" :font-size="tag(p).size" class="be-name">{{ tag(p).text }}</text>
          <rect :x="PX + p.x - 0.4" :y="PY + p.y - 0.4" :width="BOARD_SIZE[p.k][0] + 0.8" :height="BOARD_SIZE[p.k][1] + 0.8" rx="0.8" :tabindex="disabled ? -1 : 0" role="button" :aria-label="p.n || nameOf(p.k)"
                class="be-part" :class="{ on: picked === i, clash: clash.has(i) }" :data-testid="`board-part-${i}`" @pointerdown="down($event, i)" @pointermove="move" @pointerup="up" @pointercancel="up" @focus="picked = i" @keydown="key($event, i)">
            <title>{{ p.n || nameOf(p.k) }}</title>
          </rect>
        </template>
        <line v-for="(g, i) in guides" :key="`g${i}`" :x1="PX + g.x1" :x2="PX + g.x2" :y1="PY + g.y1" :y2="PY + g.y2" class="be-guide" data-testid="board-guide" />
      </svg>
    </div>
    <div class="be-bar">
      <template v-if="current">
        <n-tag size="small" :bordered="false">{{ nameOf(current.k) }}</n-tag>
        <template v-if="isBoardSocket(current.k)">
          <n-input size="small" :value="current.n" :maxlength="64" :status="badName ? 'error' : undefined" :disabled="disabled" :placeholder="t('cards.board_port_name')" class="be-in" data-testid="board-port-name" @focus="startTyping" @update:value="rename" />
          <n-select v-if="media.length > 1" size="small" :value="current.m" :options="media" :disabled="disabled" class="be-speed" data-testid="board-port-speed" @update:value="(v: string) => { keep(); patch(picked!, { m: v }); }" />
        </template>
        <n-button size="small" type="error" ghost :disabled="disabled" data-testid="board-part-delete" @click="drop(picked!)"><template #icon><n-icon><DeleteIcon /></n-icon></template>{{ t("common.delete") }}</n-button>
      </template>
      <span v-else class="be-dim">{{ t("cards.board_edit_hint") }}</span>
      <n-button size="small" class="be-undo" :disabled="disabled || !past.length" data-testid="board-undo" @click="undo"><template #icon><n-icon><UndoIcon /></n-icon></template>{{ t("cards.board_undo") }}</n-button>
    </div>
    <div v-if="clash.size" class="be-warn">{{ t("cards.board_overlap") }}</div>
    <div class="be-add">
      <span class="be-dim">{{ t("cards.board_add") }}</span>
      <div class="be-kinds">
        <n-button v-for="k in kinds" :key="k" size="tiny" :disabled="disabled || parts.length >= MAX_PARTS" :data-testid="`board-add-${k}`" @click="add(k)"><template #icon><n-icon><PlusIcon /></n-icon></template>{{ nameOf(k) }}</n-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.be { display: grid; gap: 10px; min-width: 0; }
.be-pic { position: relative; overflow: hidden; border-radius: 6px; }
.be-top { position: absolute; inset: 0; width: 100%; height: 100%; touch-action: none; user-select: none; }
.be-name { fill: #fff; stroke: rgba(0, 0, 0, .75); stroke-width: 0.9; paint-order: stroke; font-weight: 600; font-family: sans-serif; text-anchor: middle; dominant-baseline: central; pointer-events: none; }
.be-guide { stroke: #ff2d8a; stroke-width: 0.5; pointer-events: none; }
.be-part { fill: transparent; cursor: grab; outline: none; }
.be-part:hover { stroke: #2080f0; stroke-width: 0.5; }
.be-part.clash { stroke: #d9822b; stroke-width: 0.7; }
.be-part.on { stroke: #2080f0; stroke-width: 0.9; }
.be-part.on:active { cursor: grabbing; }
.be-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; min-height: 28px; }
.be-in { flex: 0 1 170px; }
.be-speed { width: 92px; }
.be-undo { margin-left: auto; }
.be-dim { font-size: 12px; opacity: .65; }
.be-warn { font-size: 12px; color: #c77414; }
/* 名稱自成一欄：按鈕折到第二行也跟第一行對齊 */
.be-add { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 6px 10px; }
.be-add > .be-dim { line-height: 22px; }
.be-kinds { display: flex; flex-wrap: wrap; gap: 6px; }
</style>
