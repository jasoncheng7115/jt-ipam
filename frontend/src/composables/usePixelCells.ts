import { onBeforeUnmount, onMounted, ref, watch, type Ref } from "vue";
import { pixelCells, pixelTotal, type PixelCell } from "@/utils/pixelCells";

/**
 * 量容器寬度與裝置像素比（瀏覽器縮放會改變它），算出對齊實體像素的格子位置（見 utils/pixelCells）。
 * 量不到（還沒掛上、隱藏中）時 cells 是空陣列，元件照舊用 flex 等分當退路。
 */
export function usePixelCells(el: Ref<HTMLElement | null>, count: Ref<number>, gapCss: number) {
  const cells = ref<PixelCell[]>([]);
  /** 實體像素的總寬與像素比（SVG 的 viewBox 與 CSS 寬度用） */
  const devWidth = ref(0);
  const dpr = ref(1);
  let ro: ResizeObserver | null = null;
  let mq: MediaQueryList | null = null;

  function measure() {
    const node = el.value;
    if (!node) { cells.value = []; return; }
    const w = node.getBoundingClientRect().width;
    dpr.value = window.devicePixelRatio || 1;
    devWidth.value = pixelTotal(w, dpr.value);
    cells.value = pixelCells(w, dpr.value, count.value, gapCss);
  }
  // 縮放改變 devicePixelRatio：寬度不一定變（ResizeObserver 不會觸發），要另外聽解析度變化
  function watchDpr() {
    mq?.removeEventListener("change", onDpr);
    mq = window.matchMedia?.(`(resolution: ${window.devicePixelRatio || 1}dppx)`) ?? null;
    mq?.addEventListener("change", onDpr);
  }
  function onDpr() { measure(); watchDpr(); }

  onMounted(() => {
    measure();
    if (typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(() => measure());
      if (el.value) ro.observe(el.value);
    }
    watchDpr();
    window.addEventListener("resize", measure);
  });
  watch(el, (node, old) => {
    if (old) ro?.unobserve(old);
    if (node) ro?.observe(node);
    measure();
  });
  watch(count, measure);
  onBeforeUnmount(() => {
    ro?.disconnect();
    mq?.removeEventListener("change", onDpr);
    window.removeEventListener("resize", measure);
  });
  return { cells, devWidth, dpr, measure };
}
