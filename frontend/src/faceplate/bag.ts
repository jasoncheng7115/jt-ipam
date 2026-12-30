/**
 * 零食包的外形，以及把使用者上傳的圖「印」到包裝上。
 *
 * 一般的照片或圖稿是平的，直接貼上去像一張紙。這裡用一份高度場（鼓起、皺摺、封口的壓紋）同時決定亮暗與圖案往哪邊扯，
 * 看起來才像印在鋁箔袋上。已經去背的圖（四角透明）本身就是一包，照原樣用。
 */
export type BagKind = "snack" | "snack-flat";
export const isBag = (shape?: string | null): shape is BagKind => shape === "snack" || shape === "snack-flat";
export const BAG_SIZE: Record<BagKind, [number, number]> = { snack: [150, 205], "snack-flat": [190, 43] };
/** 封口多高（mm）；平放那一款是中間那條封口離上緣多遠 */
export const SEAL = 15, seam = (h: number) => h * 0.56;

/** 封口：外側一排小鋸齒，`out` 是鋸齒朝上（-1）或朝下（1） */
export const crimp = (x: number, y: number, w: number, h: number, out: 1 | -1) => {
  const n = Math.max(6, Math.round(w / 5)), t = w / n, top = out < 0 ? y : y + h, base = top + (out < 0 ? h : -h);
  return `M${x} ${base}V${top - out * 2.4}${Array.from({ length: n }, () => `l${t / 2} ${out * 2.4}l${t / 2} ${-out * 2.4}`).join("")}V${base}z`;
};
/** 袋身與封口的輪廓 */
export function bagPaths(kind: BagKind, w: number, h: number, rear = false): { body: string; seals: string } {
  if (kind === "snack") return { body: `M6 ${SEAL}Q1 ${h * 0.3} 2 ${h * 0.5}T6 ${h - SEAL}H${w - 6}Q${w - 1} ${h * 0.7} ${w - 2} ${h * 0.5}T${w - 6} ${SEAL}z`,
    seals: crimp(5, 1, w - 10, SEAL, -1) + crimp(5, h - SEAL - 1, w - 10, SEAL, 1) };
  const m = seam(h);
  return { body: `M3 ${m}Q${w * 0.1} 3 ${w * 0.34} 2H${w * 0.66}Q${w * 0.9} 3 ${w - 3} ${m}Q${w * 0.92} ${h - 1} ${w * 0.74} ${h - 1}H${w * 0.26}Q${w * 0.08} ${h - 1} 3 ${m}z`,
    seals: crimp(2, m - 4, w - 4, 8, rear ? -1 : 1) };
}

/** 一條皺摺：從 (x, y) 往 (dx, dy) 收掉，寬 s、深 d（單位都是 mm） */
type Fold = [x: number, y: number, dx: number, dy: number, s: number, d: number];
const STAND: Fold[] = [
  [24, 15, 5, 34, 2.6, 1.5], [41, 15, 3, 52, 3.4, 1.7], [60, 15, -5, 30, 2.4, 1.3], [83, 15, 4, 44, 3, 1.5], [104, 15, -7, 36, 2.6, 1.5], [127, 15, -9, 50, 3.4, 1.7],
  [21, 190, 7, -46, 3.2, 1.7], [45, 190, 2, -30, 2.4, 1.3], [66, 190, 6, -42, 3, 1.5], [92, 190, -3, -33, 2.6, 1.4], [113, 190, -6, -52, 3.4, 1.7], [131, 190, -5, -30, 2.4, 1.3],
  [4, 62, 26, 12, 3.2, 1.5], [5, 138, 24, -11, 3, 1.4], [146, 78, -27, 9, 3.2, 1.5], [145, 150, -23, -13, 3, 1.4], [52, 88, 34, 20, 5, 0.9], [98, 128, -36, 16, 5, 0.9],
];
const FLAT: Fold[] = [[27, 22, -7, -13, 2, 1.2], [48, 22, -5, -16, 2.4, 1.4], [68, 22, -3, -14, 2, 1.2], [90, 22, 2, -17, 2.6, 1.4], [112, 22, 3, -15, 2.2, 1.3], [132, 22, 5, -16, 2.4, 1.4], [153, 22, 7, -13, 2, 1.2], [170, 22, 7, -9, 1.8, 1],
  [38, 26, -4, 13, 2, 1.2], [62, 26, -2, 14, 2.2, 1.3], [88, 26, 1, 14, 2.2, 1.3], [118, 26, 3, 14, 2.2, 1.3], [146, 26, 5, 12, 2, 1.2]];
const clamp = (v: number, lo: number, hi: number) => (v < lo ? lo : v > hi ? hi : v);

export interface Pixels { data: Uint8ClampedArray; width: number; height: number }
export interface PrintArea { top: number; bottom: number; left: (y: number) => number; right: (y: number) => number }
/**
 * 上傳的圖裡要印的那一塊。商品照多半是一包放在白底（或灰底、黑底）上，照整張圖印會露出外圍的底色：
 * 從四邊往內找跟角落同色、連在一起的部分當背景，剩下的逐列找左右邊，鼓出去的側邊才不會帶到底色。
 * 滿版的圖、有色的底、底色上只有小圖案的（那是圖稿的一部分）都照整張圖。
 */
export function printArea({ data, width: w, height: h }: Pixels): PrintArea {
  const whole: PrintArea = { top: 0, bottom: h, left: () => 0, right: () => w };
  const px = (i: number) => { const t = data[i * 4 + 3] / 255; return [0, 1, 2].map((c) => data[i * 4 + c] * t + 255 * (1 - t)); };
  const corners = [0, w - 1, (h - 1) * w, h * w - 1].map(px), bg = [0, 1, 2].map((c) => corners.map((q) => q[c]).sort((a, b) => a - b)[1]);
  const far = (q: number[], tol: number) => q.some((v, c) => Math.abs(v - bg[c]) > tol);
  if (Math.max(...bg) - Math.min(...bg) > 18 || corners.filter((q) => far(q, 24)).length > 1) return whole;
  const out = new Uint8Array(w * h), todo: number[] = [], visit = (i: number) => { if (!out[i] && !far(px(i), 30)) { out[i] = 1; todo.push(i); } };
  for (let x = 0; x < w; x++) { visit(x); visit((h - 1) * w + x); }
  for (let y = 0; y < h; y++) { visit(y * w); visit(y * w + w - 1); }
  while (todo.length) { const i = todo.pop()!, x = i % w; if (x) visit(i - 1); if (x < w - 1) visit(i + 1); if (i >= w) visit(i - w); if (i < (h - 1) * w) visit(i + w); }
  const L = new Float32Array(h), R = new Float32Array(h), run = Math.max(3, Math.round(w / 80));     // 連續這麼寬才算數，雜點與細線不算
  for (let y = 0; y < h; y++) {
    for (let x = 0, n = 0; x < w; x++) { n = out[y * w + x] ? 0 : n + 1; if (n === run) { L[y] = x - run + 1; break; } }
    for (let x = w - 1, n = 0; x >= 0; x--) { n = out[y * w + x] ? 0 : n + 1; if (n === run) { R[y] = x + run; break; } }
  }
  const widest = Math.max(...R.map((r, y) => r - L[y])), full = (y: number) => R[y] - L[y] > widest * 0.7;
  let top = 0, bottom = h;
  while (top < bottom && !full(top)) top++;
  while (bottom > top && !full(bottom - 1)) bottom--;
  let area = 0, lo = w, hi = 0;
  for (let y = top; y < bottom; y++) { lo = Math.min(lo, L[y]); hi = Math.max(hi, R[y]); for (let x = L[y]; x < R[y]; x++) area += out[y * w + x] ? 0 : 1; }
  const box = (hi - lo) * (bottom - top);
  if (box < w * h * 0.15 || area < box * 0.85) return whole;                                       // 不是一整塊的東西：不猜
  const cut = Math.max(1, Math.round((hi - lo) * 0.012)), reach = Math.round(h * 0.02);               // 往內收一點，去掉照片邊緣的柔邊
  top += cut; bottom -= cut;
  /** 先取附近最靠內的那一點，再上下平均，圖案的邊才不會一列一列抖動 */
  const edge = (e: Float32Array, pick: (...v: number[]) => number, d: number) => {
    const near = (a: Float32Array, y: number) => a.subarray(Math.max(top, y - reach), Math.min(bottom, y + reach + 1));
    const tight = Float32Array.from(e, (v, y) => (y < top || y >= bottom ? v : pick(...near(e, y)))), even = tight.map((v, y) => { const q = near(tight, y); return y < top || y >= bottom ? v : q.reduce((a, b) => a + b, 0) / q.length + d; });
    return (y: number) => { const c = clamp(y, top, bottom - 1), k = Math.floor(c), n = Math.min(bottom - 1, k + 1); return even[k] + (even[n] - even[k]) * (c - k); };
  };
  return { top, bottom, left: edge(L, Math.max, cut), right: edge(R, Math.min, -cut) };
}
/**
 * 把圖壓到袋子上。`art` 是上傳的圖（任何尺寸），`mask` 是袋子的輪廓（alpha），輸出跟 `mask` 一樣大。
 * 不碰 DOM，單元測試可以直接呼叫。
 */
export function pressPrint(art: Pixels, mask: Pixels, kind: BagKind): Uint8ClampedArray {
  const { width: W, height: H } = mask, [w, h] = BAG_SIZE[kind], k = W / w, out = new Uint8ClampedArray(W * H * 4), z = new Float32Array(W * H);
  const flat = kind === "snack-flat", m = seam(h), left = new Float32Array(H).fill(-1), right = new Float32Array(H);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (mask.data[(y * W + x) * 4 + 3] > 127) { if (left[y] < 0) left[y] = x; right[y] = x; }
  const near = Math.round(3 * k), part = (y: number) => (flat ? 0 : y / k < SEAL ? 0 : y / k > h - SEAL ? 2 : 1), L = left.slice(), R = right.slice();
  for (let y = 0; y < H; y++) {                                                                  // 邊緣逐列取整會變成一條一條的橫紋：上下幾列平均
    if (L[y] < 0) continue;
    let a = 0, b = 0, n = 0;
    for (let j = Math.max(0, y - near); j <= Math.min(H - 1, y + near); j++) if (L[j] >= 0 && part(j) === part(y)) { a += L[j]; b += R[j]; n++; }
    left[y] = a / n; right[y] = b / n;
  }
  for (let y = 0; y < H; y++) {
    if (left[y] < 0) continue;
    const my = y / k, span = Math.max(1, right[y] - left[y]);
    for (let x = L[y]; x <= R[y]; x++) {
      const u = clamp(2 * ((x - left[y]) / span) - 1, -1, 1), across = Math.sqrt(Math.max(0, 1 - u ** 4));
      if (flat) {
        const t = my < m ? my / m : (h - my) / (h - m);
        z[y * W + x] = Math.abs(my - m) < 4 ? 7 + 0.35 * Math.sin(my * 3.4) : 7 + 9 * Math.sqrt(clamp(t * (2 - t) * 0.9, 0, 1)) * across - (my < m ? 0 : 1);
      } else {
        const seal = my < SEAL || my > h - SEAL, t = clamp((my - SEAL) / (h - 2 * SEAL), 0, 1);
        z[y * W + x] = seal ? 0.4 * Math.sin((my < SEAL ? my : h - my) * 1.8) : 17 * across * Math.sin(Math.PI * t) ** 0.45;
      }
    }
  }
  for (const [fx, fy, dx, dy, s, d] of flat ? FLAT : STAND) {                                    // 只算皺摺附近那一塊
    const len = Math.hypot(dx, dy), nx = dx / len, ny = dy / len, r = s * 3;
    for (let y = Math.max(0, Math.floor((Math.min(fy, fy + dy) - r) * k)); y < Math.min(H, (Math.max(fy, fy + dy) + r) * k); y++)
      for (let x = Math.max(0, Math.floor((Math.min(fx, fx + dx) - r) * k)); x < Math.min(W, (Math.max(fx, fx + dx) + r) * k); x++) {
        const px = x / k - fx, py = y / k - fy, along = (px * nx + py * ny) / len;
        if (along < 0 || along > 1) continue;
        const off = (px * ny - py * nx) / s;
        z[y * W + x] -= d * Math.exp(-off * off) * (1 - along) * Math.min(1, along * 8);
      }
  }
  const aw = art.width, ah = art.height, area = printArea(art), tall = area.bottom - area.top, mid = (area.top + area.bottom) / 2, wide = area.right(mid) - area.left(mid);
  const want = w / (flat ? h * 2.2 : h), have = wide / tall, same = Math.abs(have / want - 1) < 0.3;
  const cw = same || have < want ? 1 : (tall * want) / wide, ch = same || have > want ? tall : wide / want, oy = area.top + (tall - ch) / 2;   // 比例差不多就撐滿，差很多才裁
  for (let y = 0; y < H; y++) {
    if (left[y] < 0) continue;
    const span = Math.max(1, right[y] - left[y]), my = y / k;
    for (let x = L[y]; x <= R[y]; x++) {
      const i = y * W + x, a = mask.data[i * 4 + 3];
      if (!a) continue;
      const at = (xx: number, yy: number) => (mask.data[(yy * W + xx) * 4 + 3] > 127 ? z[yy * W + xx] : z[i]);
      const gx = (at(Math.min(W - 1, x + 1), y) - at(Math.max(0, x - 1), y)) * k * 0.5, gy = (at(x, Math.min(H - 1, y + 1)) - at(x, Math.max(0, y - 1))) * k * 0.5;
      const u = clamp((x - left[y]) / span, 0, 1), v = flat ? (my < m ? 0.45 + 0.55 * (my / m) : 1 - 0.5 * ((my - m) / (h - m))) : my / h - 0.018 * Math.sin((2 * Math.PI * my) / h);
      const sy = clamp(oy + (v + clamp(gy, -2, 2) * 0.01) * ch, area.top, area.bottom - 1), l = area.left(sy), r = area.right(sy);
      const sx = clamp(l + (0.5 + (u + clamp(gx, -2, 2) * 0.013 - 0.5) * cw) * (r - l), l, r - 1);
      const x0 = Math.floor(sx), y0 = Math.floor(sy), x1 = Math.min(aw - 1, x0 + 1), y1 = Math.min(ah - 1, y0 + 1), fx = sx - x0, fy = sy - y0;
      const n = 1 / Math.sqrt(gx * gx + gy * gy + 1), lit = (gx * 0.42 + gy * 0.5 + 0.76) * n, shine = Math.max(0, (gx * 0.3 + gy * 0.36 + 0.885) * n) ** 26, shade = 0.42 + 0.72 * clamp(lit, 0, 1);
      for (let c = 0; c < 3; c++) {
        const p = (xx: number, yy: number) => { const j = (yy * aw + xx) * 4, t = art.data[j + 3] / 255; return art.data[j + c] * t + 255 * (1 - t); };       // 半透明的地方墊白
        const col = (p(x0, y0) * (1 - fx) + p(x1, y0) * fx) * (1 - fy) + (p(x0, y1) * (1 - fx) + p(x1, y1) * fx) * fy;
        out[i * 4 + c] = col * shade + 92 * shine;
      }
      out[i * 4 + 3] = a;
    }
  }
  return out;
}
/** 四角都透明：本來就是去背的一包 */
export function isCutout({ data, width, height }: Pixels): boolean {
  return [0, width - 1, (height - 1) * width, height * width - 1].every((i) => data[i * 4 + 3] < 24);
}

const SCALE = { snack: 3, "snack-flat": 4 };
/** 瀏覽器端：上傳的圖 → 印好的那一包（PNG）。去背的圖、或畫不出來時回 null（照原圖顯示） */
export async function printOnBag(photo: Blob, kind: BagKind, rear = false): Promise<Blob | null> {
  try {
    const img = await createImageBitmap(photo);
    const [w, h] = BAG_SIZE[kind], k = SCALE[kind], canvas = (cw: number, ch: number) => { const c = document.createElement("canvas"); c.width = cw; c.height = ch; return c; };
    const down = Math.min(1, 1000 / Math.max(img.width, img.height)), src = canvas(Math.max(1, Math.round(img.width * down)), Math.max(1, Math.round(img.height * down))), a = src.getContext("2d");
    const bag = canvas(w * k, h * k), b = bag.getContext("2d");
    if (!a || !b) return null;
    a.drawImage(img, 0, 0, src.width, src.height);
    const art = a.getImageData(0, 0, src.width, src.height);
    if (isCutout(art)) return null;
    const { body, seals } = bagPaths(kind, w, h, rear);
    b.scale(k, k); b.fill(new Path2D(body)); b.fill(new Path2D(seals));
    const mask = b.getImageData(0, 0, bag.width, bag.height);
    b.putImageData(new ImageData(pressPrint(art, mask, kind), bag.width, bag.height), 0, 0);
    b.strokeStyle = "rgba(0,0,0,.35)"; b.lineWidth = 0.6; b.lineJoin = "round"; b.stroke(new Path2D(seals)); b.stroke(new Path2D(body));
    return await new Promise((ok) => bag.toBlob(ok, "image/png"));
  } catch { return null; }
}

/** 這張圖主要是紅色還是黃色（橘色算黃）；綠色、其他顏色或沒什麼顏色的回 null。只看袋子中間那一塊，照片的背景不算 */
export function alarmColour({ data, width, height }: Pixels): "red" | "yellow" | null {
  const n = { red: 0, yellow: 0, other: 0 }, step = Math.max(1, Math.floor(Math.min(width, height) / 120));
  let seen = 0;
  for (let y = Math.floor(height * 0.15); y < height * 0.85; y += step) for (let x = Math.floor(width * 0.15); x < width * 0.85; x += step) {
    const i = (y * width + x) * 4, [r, g, b] = [data[i], data[i + 1], data[i + 2]], hi = Math.max(r, g, b), c = hi - Math.min(r, g, b);
    if (data[i + 3] < 128) continue;
    seen++;
    if (hi < 60 || c / hi < 0.35) continue;                                 // 黑、白、灰
    const hue = ((hi === r ? ((g - b) / c + 6) % 6 : hi === g ? (b - r) / c + 2 : (r - g) / c + 4) * 60);
    n[hue < 18 || hue >= 338 ? "red" : hue < 68 ? "yellow" : "other"]++;
  }
  const top = n.red >= n.yellow ? "red" : "yellow";
  return seen && n[top] > seen * 0.25 && n[top] > n.other ? top : null;
}
export async function alarmColourOf(photo: Blob): Promise<"red" | "yellow" | null> {
  try {
    const img = await createImageBitmap(photo);
    const c = document.createElement("canvas"), k = Math.min(1, 240 / Math.max(img.width, img.height)), g = c.getContext("2d", { willReadFrequently: true });
    c.width = Math.max(1, Math.round(img.width * k)); c.height = Math.max(1, Math.round(img.height * k));
    if (!g) return null;
    g.drawImage(img, 0, 0, c.width, c.height);
    return alarmColour(g.getImageData(0, 0, c.width, c.height));
  } catch { return null; }
}
