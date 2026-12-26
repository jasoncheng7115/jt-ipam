/** 設備圖的畫法：擬真、單色線稿、不顯示。機櫃圖與型號頁共用，記在瀏覽器。 */
import { ref } from "vue";

export type PlateChoice = "real" | "line" | "off";
const KEY = "jt.plateStyle", NAMES_KEY = "jt.rackNames";
/** 機櫃圖上，名稱標籤要不要蓋在設備圖上 */
const showNames = ref(true);
const style = ref<PlateChoice>("real");
try {
  showNames.value = localStorage.getItem(NAMES_KEY) !== "0";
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
  return { plateStyle: style, setPlateStyle, showNames, setShowNames };
}
