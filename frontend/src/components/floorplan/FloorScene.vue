<script setup lang="ts">
/**
 * 平面圖的內容（一個 <g>）：地板與 60 公分格線、牆、底圖、房間物件、俯視的機櫃。
 *
 * 只負責畫：不收滑鼠、不讀 i18n 與 store，文字由外面傳進來；顏色全部寫在屬性上。畫面、自動排列的預覽與匯出 SVG
 * 用的是同一個元件，匯出的圖才會跟畫面一樣。
 */
import { computed } from "vue";
import { aabb, isFlat, TILE, type Canvas, type FloorItem } from "@/utils/floorplan";
import { inkOn, type FloorTheme } from "@/utils/floorStyle";

export interface SceneRack { name: string; pct: number | null; text: string; badge: number; badgeBad: boolean }

const props = defineProps<{
  canvas: Canvas; items: FloorItem[]; racks: Map<string, SceneRack>; theme: FloorTheme;
  /** 一單位畫成幾 px：字級與線寬靠它維持固定的螢幕大小 */ k: number;
  fill: Map<string, string>; objectNames: Record<string, string>;
  image?: string | null; opacity?: number;
  /** 亮起來的（搜尋符合的）；null＝沒有在找 */ lit?: Set<string> | null;
}>();

const FONT = "-apple-system, BlinkMacSystemFont, 'PingFang TC', 'Microsoft JhengHei', 'Noto Sans TC', 'Helvetica Neue', Arial, sans-serif";
const T = computed(() => props.theme);
const px = (n: number) => n / props.k;

const lines = computed(() => {
  if (!props.canvas.real || TILE * props.k < 7) return "";
  let d = "";
  for (let x = TILE; x < props.canvas.w - 1; x += TILE) d += `M${x} 0V${props.canvas.h}`;
  for (let y = TILE; y < props.canvas.h - 1; y += TILE) d += `M0 ${y}H${props.canvas.w}`;
  return d;
});
const WALL = 120;

const isLit = (i: FloorItem) => !props.lit || props.lit.has(i.key);
const flats = computed(() => props.items.filter((i) => i.kind === "object" && (i.type === "cold_aisle" || i.type === "hot_aisle")));
const solids = computed(() => props.items.filter((i) => i.kind === "object" && !isFlat(i)));
const doors = computed(() => props.items.filter((i) => i.type === "door"));
const texts = computed(() => props.items.filter((i) => i.type === "text"));
const rackItems = computed(() => props.items.filter((i) => i.kind === "rack"));

/** 估字寬（em）：中日文一個字算 1，大寫 0.7，其他 0.57 */
function em(s: string): number {
  let n = 0;
  for (const ch of s) n += ch.charCodeAt(0) > 0x2e7f ? 1 : ch >= "A" && ch <= "Z" ? 0.7 : 0.57;
  return n;
}
function cut(s: string, max: number): string {
  if (em(s) <= max) return s;
  let out = "";
  for (const ch of s) { if (em(`${out}${ch}…`) > max) break; out += ch; }
  return out ? `${out}…` : "";
}

/** 每台機櫃正著看可以寫字的範圍（扣掉門那一條），單位 px */
function room(i: FloorItem) {
  const door = i.h * 0.1, ortho = i.rot % 90 === 0;
  const a = (i.rot * Math.PI) / 180;
  const b = aabb({ ...i, h: i.h - door });
  const w = ortho ? b.r - b.l : Math.min(i.w, i.h) * 0.92, h = ortho ? b.b - b.t : Math.min(i.w, i.h) * 0.92;
  // 門在正面那一側，字往背面挪半個門的厚度才會在機身中央
  return { x: i.x + Math.sin(a) * (door / 2), y: i.y - Math.cos(a) * (door / 2), w: w * props.k, h: h * props.k };
}
/** 全部機櫃用同一個字級（放不下的名稱截斷），大小不一會很亂 */
const nameSize = computed(() => {
  const fit = rackItems.value.map((i) => { const r = room(i); return Math.min((r.w * 0.9) / Math.max(2, em(props.racks.get(i.id)?.name ?? "")), r.h * 0.26); });
  return Math.min(20, Math.max(9, Math.min(...(fit.length ? fit : [12]))));
});

const infoOf = (i: FloorItem): SceneRack => props.racks.get(i.id) ?? { name: i.id, pct: null, text: "", badge: 0, badgeBad: false };
const upright = (i: FloorItem) => { const r = room(i); return r.w >= 22 && r.h >= 12; };
const textFits = (i: FloorItem) => { const r = room(i), fs = nameSize.value, s = infoOf(i).text; return !!s && r.h >= fs * 2.6 + 14 && em(s) * fs * 0.76 <= r.w * 0.96; };
/** 同一張圖用同一種寫法：大多數機櫃放得下才寫第二行，不然有的有、有的沒有很亂 */
const mostUpright = computed(() => rackItems.value.filter(upright).length > rackItems.value.length * 0.6);
const secondLine = computed(() => rackItems.value.filter((i) => upright(i) && textFits(i)).length > rackItems.value.length * 0.6);
const drawn = computed(() => rackItems.value.map((i) => {
  const info = infoOf(i);
  const r = room(i), fs = nameSize.value, fill = props.fill.get(i.id) ?? T.value.body;
  const plain = !props.fill.has(i.id), ink = plain ? T.value.text : inkOn(fill);
  // 縮得很小（手機）時名稱轉直的寫，至少認得出是哪一台
  const canTurn = r.w >= 9 && r.h >= em(info.name) * 7.5 + 2;
  const showName = upright(i) && (mostUpright.value || !canTurn);
  const turn = !showName && canTurn;
  const showBar = info.pct != null && showName && r.h >= fs * 1.3 + 10;
  const showText = showBar && secondLine.value && textFits(i);
  const barH = Math.max(3, fs * 0.32);
  const total = fs + (showBar ? barH + fs * 0.55 : 0) + (showText ? fs * 1.15 : 0);
  let y = -total / 2 + fs * 0.82;
  const nameY = showBar ? y : fs * 0.34;
  y += fs * 0.55;
  const barY = y; y += barH + fs * 1.0;
  const b = aabb(i), br = Math.min(9, Math.max(6, Math.min(b.r - b.l, b.b - b.t) * props.k * 0.16));
  return {
    i, info, fill, ink, fs, r, turn, turnSize: Math.min(9, r.w * 0.8, (r.h - 2) / Math.max(1, em(info.name))), showName, showBar, showText, barH, nameY, barY, textY: y,
    name: cut(info.name, (r.w * 0.94) / fs), barW: Math.max(16, r.w * 0.74),
    track: plain ? T.value.track : ink === "#ffffff" ? "rgba(255,255,255,0.32)" : "rgba(15,23,42,0.18)",
    bar: plain ? (info.pct! >= 90 ? T.value.barHot : T.value.bar) : ink,
    badge: turn ? { x: b.r - px(1), y: b.t - px(br * 0.6), r: br } : { x: b.r - px(br * 0.35), y: b.t + px(br * 0.35), r: br },
  };
}));

function objectLabel(i: FloorItem): string {
  const l = i.label?.trim();
  if (l) return l;
  return i.type === "door" || i.type === "wall" || i.type === "column" ? "" : props.objectNames[i.type ?? ""] ?? "";
}
const isIcon = (i: FloorItem) => i.type === "cooling" || i.type === "panel" || i.type === "ups";
/** 物件的字：正著看的寬放不下就轉直的（走道常常是直的一條） */
function labelBox(i: FloorItem, size = 11.5) {
  const b = aabb(i), w = (b.r - b.l) * props.k, h = (b.b - b.t) * props.k;
  const s = objectLabel(i), turn = w < em(s) * size * 1.1 && h > w;
  const long = turn ? h : w, short = turn ? w : h;
  if (!s || short < size * 1.05 || long < 20) return null;
  const fits = em(s) * size <= long * 0.98;
  // 有圖示的物件：字放不下就只畫圖示，不寫半個字
  if (!fits && isIcon(i)) return null;
  return { text: fits ? s : cut(s, long / size - 0.2), turn, size };
}
</script>

<template>
  <g :font-family="FONT">
    <!-- 地板與牆：有房間尺寸才畫；只有底圖時底圖就是全部 -->
    <template v-if="canvas.real">
      <rect :x="-WALL / 2" :y="-WALL / 2" :width="canvas.w + WALL" :height="canvas.h + WALL" :fill="T.floor" :stroke="T.wall" :stroke-width="WALL" stroke-linejoin="miter" />
    </template>
    <rect v-else x="0" y="0" :width="canvas.w" :height="canvas.h" :fill="T.floor" />
    <image v-if="image" :href="image" x="0" y="0" :width="canvas.w" :height="canvas.h" preserveAspectRatio="none" :opacity="(opacity ?? 100) / 100" data-floor-image />
    <path v-if="lines" :d="lines" :stroke="image ? '#64748b' : T.tile" :stroke-width="px(1)" fill="none" :opacity="image ? 0.22 : 1" data-floor-grid />

    <!-- 冷熱通道：最底層 -->
    <g v-for="i in flats" :key="i.key" :data-key="i.key" :opacity="lit ? 0.35 : 1">
      <g :transform="`translate(${i.x} ${i.y}) rotate(${i.rot})`">
        <rect :x="-i.w / 2" :y="-i.h / 2" :width="i.w" :height="i.h" :fill="T.object[i.type!].fill" />
        <path :d="`M${-i.w / 2} ${-i.h / 2}H${i.w / 2}M${-i.w / 2} ${i.h / 2}H${i.w / 2}`" :stroke="T.object[i.type!].stroke" :stroke-width="px(1)"
              :stroke-dasharray="`${px(6)} ${px(5)}`" opacity="0.55" fill="none" />
      </g>
      <text v-if="labelBox(i)" :transform="`translate(${i.x} ${i.y}) rotate(${labelBox(i)!.turn ? -90 : 0})`" text-anchor="middle" :dy="px(4)"
            :font-size="px(labelBox(i)!.size)" :fill="T.object[i.type!].stroke" font-weight="600" :letter-spacing="px(1)">{{ labelBox(i)!.text }}</text>
    </g>

    <!-- 牆、柱子、冷氣、配電盤、不斷電系統 -->
    <g v-for="i in solids" :key="i.key" :data-key="i.key" :opacity="lit ? 0.35 : 1">
      <g :transform="`translate(${i.x} ${i.y}) rotate(${i.rot})`">
        <rect :x="-i.w / 2" :y="-i.h / 2" :width="i.w" :height="i.h" :rx="i.type === 'wall' || i.type === 'column' ? 0 : Math.min(i.w, i.h) * 0.06"
              :fill="T.object[i.type!].fill" :stroke="T.object[i.type!].stroke" :stroke-width="px(1.2)" />
        <path v-if="i.type === 'column'" :d="`M${-i.w / 2} ${-i.h / 2}L${i.w / 2} ${i.h / 2}M${i.w / 2} ${-i.h / 2}L${-i.w / 2} ${i.h / 2}`"
              :stroke="T.object.column.stroke" :stroke-width="px(1)" opacity="0.6" />
      </g>
      <!-- 圖示正著畫：轉了方向也看得懂 -->
      <g v-if="isIcon(i)"
         :transform="`translate(${i.x} ${i.y - (labelBox(i) && Math.min(i.w, i.h) * k > 39 ? px(8) : 0)}) scale(${Math.min(px(26), Math.min(i.w, i.h) * 0.72) / 24})`"
         :stroke="T.object[i.type!].stroke" stroke-width="1.7" fill="none" stroke-linecap="round" stroke-linejoin="round"
         :opacity="labelBox(i) && Math.min(i.w, i.h) * k <= 39 ? 0 : 1">
        <path v-if="i.type === 'cooling'" d="M0-10V10M-8.7-5L8.7 5M8.7-5L-8.7 5M-3-9L0-6.5L3-9M-3 9L0 6.5L3 9M-9.3-1.9L-5.6-3.2L-6.3-7.1M9.3 1.9L5.6 3.2L6.3 7.1M9.3-1.9L5.6-3.2L6.3-7.1M-9.3 1.9L-5.6 3.2L-6.3 7.1" />
        <path v-else-if="i.type === 'panel'" d="M2-10L-6 2H-0.5L-2 10L6-2H0.5Z" />
        <path v-else d="M-10-6H7V6H-10ZM7-2.5H10V2.5H7M-4 0H1M-1.5-2.5V2.5" />
      </g>
      <text v-if="labelBox(i)" :transform="`translate(${i.x} ${i.y}) rotate(${labelBox(i)!.turn ? -90 : 0})`" text-anchor="middle"
            :dy="px(isIcon(i) && Math.min(i.w, i.h) * k > 39 ? 18 : 4)"
            :font-size="px(labelBox(i)!.size)" :fill="T.dark ? T.text : T.object[i.type!].stroke" font-weight="600">{{ labelBox(i)!.text }}</text>
    </g>

    <!-- 門：一扇開向房間的門扇加四分之一圓；靠牆時把牆開一個口 -->
    <g v-for="i in doors" :key="i.key" :data-key="i.key" :opacity="lit ? 0.35 : 1">
      <g :transform="`translate(${i.x} ${i.y}) rotate(${i.rot})`">
        <rect v-if="canvas.real" :x="-i.w / 2" :y="-i.h / 2 - WALL" :width="i.w" :height="WALL + i.h" :fill="T.floor" />
        <path :d="`M${-i.w / 2} ${-i.h / 2 - (canvas.real ? WALL : 0)}V${i.h / 2}M${i.w / 2} ${-i.h / 2 - (canvas.real ? WALL : 0)}V${i.h / 2}`"
              :stroke="T.object.door.stroke" :stroke-width="px(1.6)" fill="none" />
        <g :transform="i.flip ? 'scale(-1 1)' : undefined" :data-swing="i.flip ? 'right' : 'left'">
        <path :d="`M${-i.w / 2} ${i.h / 2}V${i.h / 2 + i.w}A${i.w} ${i.w} 0 0 0 ${i.w / 2} ${i.h / 2}Z`" :fill="T.object.door.stroke" fill-opacity="0.07" stroke="none" />
        <path :d="`M${-i.w / 2} ${i.h / 2 + i.w}A${i.w} ${i.w} 0 0 0 ${i.w / 2} ${i.h / 2}`" :stroke="T.object.door.stroke" :stroke-width="px(1)" :stroke-dasharray="`${px(4)} ${px(3)}`" fill="none" />
        <path :d="`M${-i.w / 2} ${i.h / 2}V${i.h / 2 + i.w}`" :stroke="T.object.door.stroke" :stroke-width="px(2.4)" stroke-linecap="round" fill="none" />
        </g>
      </g>
      <text v-if="i.label && i.w * k > 24" :x="i.x + (i.rot === 90 ? -i.w * 0.55 : i.rot === 270 ? i.w * 0.55 : 0)" :y="i.y + (i.rot === 180 ? -i.w * 0.5 : i.rot === 0 ? i.w * 0.5 : 0)"
            text-anchor="middle" :dy="px(4)" :font-size="px(11)" :fill="T.object.door.stroke">{{ cut(i.label, (i.w * k * 1.6) / 11) }}</text>
    </g>

    <!-- 機櫃 -->
    <g v-for="d in drawn" :key="d.i.key" :data-key="d.i.key" :data-rack="d.info.name" :opacity="isLit(d.i) ? 1 : 0.2">
      <g :transform="`translate(${d.i.x} ${d.i.y}) rotate(${d.i.rot})`">
        <rect :x="-d.i.w / 2" :y="-d.i.h / 2" :width="d.i.w" :height="d.i.h" :rx="d.i.w * 0.035" :fill="d.fill" :stroke="lit && isLit(d.i) ? T.select : T.border" :stroke-width="px(lit && isLit(d.i) ? 2.4 : 1.2)" />
        <!-- 背面：對開的門縫 -->
        <path :d="`M${-d.i.w / 2} ${-d.i.h / 2 + d.i.h * 0.035}H${d.i.w / 2}M0 ${-d.i.h / 2}V${-d.i.h / 2 + d.i.h * 0.035}`" :stroke="T.border" :stroke-width="px(0.8)" opacity="0.8" fill="none" />
        <!-- 正面：深色的網孔門與把手 -->
        <rect :x="-d.i.w / 2" :y="d.i.h / 2 - d.i.h * 0.075" :width="d.i.w" :height="d.i.h * 0.075" :rx="d.i.w * 0.03" :fill="T.door" data-front />
        <path v-if="d.i.w * k > 26" :d="`M${-d.i.w * 0.42} ${d.i.h / 2 - d.i.h * 0.0375}H${d.i.w * 0.3}`" :stroke="T.doorMesh" :stroke-width="d.i.h * 0.028"
              :stroke-dasharray="`${d.i.w * 0.02} ${d.i.w * 0.022}`" fill="none" />
        <rect v-if="d.i.w * k > 26" :x="d.i.w * 0.36" :y="d.i.h / 2 - d.i.h * 0.056" :width="d.i.w * 0.06" :height="d.i.h * 0.036" :rx="d.i.w * 0.01" :fill="T.floor" />
      </g>
      <g :transform="`translate(${d.r.x} ${d.r.y}) scale(${1 / k})`">
        <text v-if="d.showName" text-anchor="middle" :y="d.nameY" :font-size="d.fs" font-weight="650" :fill="d.ink">{{ d.name }}</text>
        <text v-else-if="d.turn" transform="rotate(-90)" text-anchor="middle" :y="d.turnSize * 0.36" :font-size="d.turnSize" font-weight="650" :fill="d.ink">{{ d.info.name }}</text>
        <template v-if="d.showBar">
          <rect :x="-d.barW / 2" :y="d.barY" :width="d.barW" :height="d.barH" :rx="d.barH / 2" :fill="d.track" data-usage-track />
          <rect v-if="d.info.pct! > 0" :x="-d.barW / 2" :y="d.barY" :width="Math.max(d.barH, (d.barW * d.info.pct!) / 100)" :height="d.barH" :rx="d.barH / 2" :fill="d.bar" data-usage />
        </template>
        <text v-if="d.showText" text-anchor="middle" :y="d.textY" :font-size="d.fs * 0.76" :fill="d.ink" opacity="0.78">{{ d.info.text }}</text>
      </g>
      <g v-if="d.info.badge && d.i.w * k > 14" :transform="`translate(${d.badge.x} ${d.badge.y}) scale(${1 / k})`" data-badge>
        <circle :r="d.badge.r" :fill="d.info.badgeBad ? '#dc3c3d' : '#b45309'" :stroke="T.floor" stroke-width="1.5" />
        <text text-anchor="middle" :y="d.badge.r * 0.38" :font-size="d.badge.r * (d.info.badge > 9 ? 1.05 : 1.25)" font-weight="700" fill="#ffffff">{{ d.info.badge > 99 ? "99+" : d.info.badge }}</text>
      </g>
    </g>

    <text v-for="i in texts" :key="i.key" :data-key="i.key" :transform="`translate(${i.x} ${i.y}) rotate(${i.rot})`" text-anchor="middle" :dy="i.h * 0.32"
          :font-size="i.h * 0.9" :fill="T.object.text.stroke" font-weight="600" :opacity="lit ? 0.35 : 1">{{ i.label || objectNames.text }}</text>
  </g>
</template>
