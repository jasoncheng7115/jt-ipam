/** 設備圖的畫法：擬真、單色線稿、不顯示。機櫃圖與型號頁共用，記在瀏覽器。 */
import { reactive, ref } from "vue";

export type PlateChoice = "real" | "line" | "off";
const KEY = "jt.plateStyle", NAMES_KEY = "jt.rackNames", BEZEL_KEY = "jt.rackBezels";
/** 機櫃圖上，名稱標籤要不要蓋在設備圖上 */
const showNames = ref(true);
/** 機櫃圖上，有裝前蓋板的設備要不要蓋上；`peeked` 是單獨切換過的幾台（與整體相反），整體一切換就清掉 */
const showBezels = ref(true);
const peeked = reactive(new Set<string>());
const style = ref<PlateChoice>("real");
try {
  showNames.value = localStorage.getItem(NAMES_KEY) !== "0";
  showBezels.value = localStorage.getItem(BEZEL_KEY) !== "0";
  const v = localStorage.getItem(KEY);
  if (v === "real" || v === "line" || v === "off") style.value = v;
  else if (localStorage.getItem("jt.rackPhotos") === "0") style.value = "off";      // 沿用舊的「隱藏照片」
} catch { /* 隱私模式讀不到就用預設 */ }

export function usePlateStyle() {
  function setPlateStyle(v: PlateChoice) {
    style.value = v;
    try { localStorage.setItem(KEY, v); } catch { /* 忽略 */ }
  }
  function setShowNames(v: boolean) {
    showNames.value = v;
    try { localStorage.setItem(NAMES_KEY, v ? "1" : "0"); } catch { /* 忽略 */ }
  }
  function setShowBezels(v: boolean) {
    showBezels.value = v;
    peeked.clear();
    try { localStorage.setItem(BEZEL_KEY, v ? "1" : "0"); } catch { /* 忽略 */ }
  }
  /** 這一台現在要不要蓋上（前提是它有裝蓋板） */
  const bezelShown = (id: string) => showBezels.value !== peeked.has(id);
  function toggleBezel(id: string) { if (!peeked.delete(id)) peeked.add(id); }
  return { showBezels, setShowBezels, bezelShown, toggleBezel, plateStyle: style, setPlateStyle, showNames, setShowNames };
}
