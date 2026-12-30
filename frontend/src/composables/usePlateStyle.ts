/** 設備圖的畫法：擬真、單色線稿、不顯示。機櫃圖與型號頁共用，記在瀏覽器。 */
import { computed, reactive, ref } from "vue";
import { getRackNameAlign, type RackNameAlign } from "@/api/basic";

export type PlateChoice = "real" | "line" | "off";
const KEY = "jt.plateStyle", NAMES_KEY = "jt.rackNames", BEZEL_KEY = "jt.rackBezels", GROUPS_KEY = "jt.rackGroups", ALIGN_KEY = "jt.rackNameAlign";
/** 機櫃圖上，名稱標籤要不要蓋在設備圖上 */
const showNames = ref(true);
/** 名稱標籤靠左、置中、靠右：這個瀏覽器選過就照選的，沒選過照系統設定 */
const siteAlign = ref<RackNameAlign>("left"), ownAlign = ref<RackNameAlign | null>(null);
const nameAlign = computed<RackNameAlign>(() => ownAlign.value ?? siteAlign.value);
/** 機櫃右邊的群組括線與標籤要不要畫；匯出的圖跟著畫面 */
const showGroups = ref(true);
/** 機櫃圖上，有裝前蓋板的設備要不要蓋上；`peeked` 是單獨切換過的幾台（與整體相反），整體一切換就清掉 */
const showBezels = ref(true);
const peeked = reactive(new Set<string>());
const style = ref<PlateChoice>("real");
try {
  showNames.value = localStorage.getItem(NAMES_KEY) !== "0";
  showGroups.value = localStorage.getItem(GROUPS_KEY) !== "0";
  const a = localStorage.getItem(ALIGN_KEY);
  if (a === "left" || a === "center" || a === "right") ownAlign.value = a;
  showBezels.value = localStorage.getItem(BEZEL_KEY) !== "0";
  const v = localStorage.getItem(KEY);
  if (v === "real" || v === "line" || v === "off") style.value = v;
  else if (localStorage.getItem("jt.rackPhotos") === "0") style.value = "off";      // 沿用舊的「隱藏照片」
} catch { /* 隱私模式讀不到就用預設 */ }

/** 一排機櫃每一座都會要：同時的只問一次，剛問過的也不再問 */
let asked: Promise<void> | null = null;
function readSiteAlign(): Promise<void> {
  asked ??= getRackNameAlign().then((v) => { siteAlign.value = v; }).finally(() => { setTimeout(() => { asked = null; }, 5000); });
  return asked;
}

export function usePlateStyle() {
  function setPlateStyle(v: PlateChoice) {
    style.value = v;
    try { localStorage.setItem(KEY, v); } catch { /* 忽略 */ }
  }
  function setShowNames(v: boolean) {
    showNames.value = v;
    try { localStorage.setItem(NAMES_KEY, v ? "1" : "0"); } catch { /* 忽略 */ }
  }
  function setNameAlign(v: RackNameAlign) {
    ownAlign.value = v;
    try { localStorage.setItem(ALIGN_KEY, v); } catch { /* 忽略 */ }
  }
  const loadNameAlign = readSiteAlign;
  function setShowGroups(v: boolean) {
    showGroups.value = v;
    try { localStorage.setItem(GROUPS_KEY, v ? "1" : "0"); } catch { /* 忽略 */ }
  }
  function setShowBezels(v: boolean) {
    showBezels.value = v;
    peeked.clear();
    try { localStorage.setItem(BEZEL_KEY, v ? "1" : "0"); } catch { /* 忽略 */ }
  }
  /** 這一台現在要不要蓋上（前提是它有裝蓋板） */
  const bezelShown = (id: string) => showBezels.value !== peeked.has(id);
  function toggleBezel(id: string) { if (!peeked.delete(id)) peeked.add(id); }
  return { showBezels, setShowBezels, bezelShown, toggleBezel, plateStyle: style, setPlateStyle, showNames, setShowNames, showGroups, setShowGroups, nameAlign, setNameAlign, loadNameAlign };
}
