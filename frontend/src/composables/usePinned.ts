/**
 * 通用「釘選常用項目」composable — 跟著帳號存（後端 user_preferences.pinned，
 * 結構為 {namespace: [id,...]}），換瀏覽器 / 裝置都保留。
 * 用於機房 / 地點 / 機櫃等的「釘選常用」，把釘選的排到清單最前面。
 * （子網路另有 usePinnedSubnets，存 prefs.pinned_subnet_ids。）
 *
 * 為相容舊版 localStorage，首次載入若後端沒有但本機有，會自動搬上去一次。
 */
import { ref } from "vue";
import { getPreferences, updatePreferences } from "@/api/preferences";

const cache: Record<string, ReturnType<typeof make>> = {};

// 全 namespace 共用一份後端 pinned map 快取，避免互相覆蓋
const allPinned = ref<Record<string, string[]>>({});
/** 伺服器確定收下的樣子：沒存成的那一個照它放回去 */
let saved: Record<string, string[]> = {};
/** 從舊版本機資料搬來、還沒存進帳號的：沒存成時要放回這一份，不是空的 */
let migrating: Record<string, string[]> = {};
const copy = (m: Record<string, string[]>) => Object.fromEntries(Object.entries(m).map(([k, v]) => [k, [...v]]));
let loaded = false;
let loadingPromise: Promise<void> | null = null;
/** 換帳號時加一：上一個帳號還在路上的回應不要收 */
let account = 0;

/** 讀失敗就維持「沒讀過」，下一次再讀：拿空的當成現況寫回去，會把帳號原本釘選的全部清掉。 */
async function ensureLoaded(): Promise<boolean> {
  if (loaded) return true;
  loadingPromise ??= (async () => {
    const mine = account;
    try {
      const p = await getPreferences();
      if (mine !== account) return;
      allPinned.value = { ...(p.pinned ?? {}) }; saved = copy(allPinned.value);
      loaded = true;
      for (const c of Object.values(cache)) c.hydrate();
    } catch { /* 未登入或失敗 */ } finally { if (mine === account) loadingPromise = null; }
  })();
  await loadingPromise;
  return loaded;
}

/** 登出或換帳號：上一個帳號的釘選不能留給下一個人看，也不能寫進他的偏好 */
export function resetPinned(): void {
  account++;
  loaded = false; loadingPromise = null; allPinned.value = {}; saved = {}; migrating = {}; dirty = false;
  for (const c of Object.values(cache)) c.ids.value = [];
}

// 寫回要排隊、而且一律送最新狀態：以前每次異動各送一個 PUT，同時在路上時舊的那個晚到就把新的蓋掉
// （儀表板機櫃卡片存檔會連續改兩個 namespace，設定時有時無）。送出途中又有異動 → 送完再補送一次最新的。
let inflight: Promise<void> | null = null;
let dirty = false;

function persistAll(): Promise<void> {
  dirty = true;
  if (inflight) return inflight;
  inflight = (async () => {
    let failed: unknown = null;
    while (dirty) {
      dirty = false; failed = null;
      const sent = copy(allPinned.value), mine = account;
      try { await updatePreferences({ pinned: sent }); if (mine === account) saved = sent; } catch (e) { failed = e ?? new Error("not saved"); }
    }
    // 沒存成要讓呼叫端知道（設定視窗不能照樣關掉）；畫面上的狀態留著，下一次寫回會一起帶上
    if (failed) throw failed;
  })().finally(() => { inflight = null; });
  return inflight;
}

function make(namespace: string) {
  const ids = ref<string[]>([]);
  const lsKey = `jtipam.pinned.${namespace}`;

  function hydrate(): void {
    let arr = allPinned.value[namespace];
    // 舊版 localStorage 遷移：後端沒這個 namespace 但本機有 → 搬上去一次
    if (!arr) {
      try {
        const legacy = JSON.parse(localStorage.getItem(lsKey) || "[]");
        if (Array.isArray(legacy) && legacy.length) {
          arr = legacy.map(String);
          allPinned.value[namespace] = arr; migrating[namespace] = [...arr];
          // 真的存到帳號了才刪掉本機這一份
          persistAll().then(() => localStorage.removeItem(lsKey)).catch(() => { /* 下次載入再搬 */ });
        }
      } catch { /* ignore */ }
    }
    ids.value = arr ? [...arr] : [];
  }
  if (loaded) hydrate();

  function isPinned(id: string): boolean { return ids.value.includes(id); }
  /** 回 false＝沒有存成，畫面也回到原來的樣子（再按一次就是再試一次） */
  async function toggle(id: string): Promise<boolean> {
    if (!loaded && !(await ensureLoaded())) return false;
    const i = ids.value.indexOf(id);
    if (i >= 0) ids.value.splice(i, 1);
    else ids.value.push(id);
    allPinned.value[namespace] = [...ids.value];
    return persistAll().then(() => true, () => {
      // 走到這裡時已經沒有在送的了：整份（含順序，第一個常用機房是預設開的那一間）回到伺服器收下的樣子
      const was = saved[namespace] ?? migrating[namespace] ?? [];
      ids.value = [...was]; allPinned.value[namespace] = [...was];
      return was.includes(id) === i < 0;      // 這一個有存到，沒存到的是後面那一個
    });
  }
  /** 整個換掉（儀表板機櫃卡片的設定：挑了哪幾個就是哪幾個）。
   *  回傳寫回後端的 Promise：要等存好才重新載入的畫面（儀表板 IP 使用率）可以 await。 */
  async function setAll(next: string[]): Promise<void> {
    if (!loaded && !(await ensureLoaded())) throw new Error("preferences are not available");
    ids.value = [...new Set(next.map(String))];
    allPinned.value[namespace] = [...ids.value];
    return persistAll();
  }
  /** 把釘選的排到最前面（穩定排序，其餘維持原順序） */
  function sortPinnedFirst<T extends { id: string }>(rows: T[]): T[] {
    return [...rows].sort((a, b) => Number(isPinned(b.id)) - Number(isPinned(a.id)));
  }
  /** 已經知道帳號現在釘選了什麼才回 true；要拿現況當草稿來編輯的畫面先等它 */
  return { ids, isPinned, toggle, setAll, sortPinnedFirst, hydrate, whenReady: ensureLoaded };
}

export function usePinned(namespace: string) {
  const c = (cache[namespace] ??= make(namespace));
  if (!loaded) void ensureLoaded();
  return c;
}
