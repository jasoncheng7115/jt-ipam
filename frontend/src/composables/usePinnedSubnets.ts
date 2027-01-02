/**
 * Dashboard / SubnetDetail 用的「釘選子網路」狀態共享。
 *
 * 後端存在 user_preferences.pinned_subnet_ids (JSONB list)。
 * 此 composable 全域共享一份 ref，避免每處各自打 API。
 */
import { ref } from "vue";
import { getPreferences, updatePreferences } from "@/api/preferences";

const pinned = ref<string[]>([]);
const loaded = ref(false);
const loading = ref(false);

let pending: Promise<void> | null = null, account = 0;

/** 正在讀就等同一個：還沒讀完就當成空的去釘選，會把原本的清單蓋掉 */
function ensureLoaded(): Promise<void> {
  if (loaded.value) return Promise.resolve();
  return (pending ??= (async () => {
    const mine = account;
    loading.value = true;
    try {
      const p = await getPreferences();
      if (mine !== account) return;
      pinned.value = (p.pinned_subnet_ids ?? []).map(String);
      loaded.value = true;
    } finally {
      if (mine === account) { loading.value = false; pending = null; }
    }
  })());
}

/** 一次只改一筆、從當下的清單算起：同時按兩個星號時，晚送的那一筆不可以用還沒包含前一筆的清單蓋回去 */
let queue: Promise<unknown> = Promise.resolve();
function change(next: (now: string[]) => string[]): Promise<void> {
  const mine = account;
  const job = queue.then(async () => {
    if (mine !== account) return;
    await ensureLoaded();
    // 整份清單一起存：先拿伺服器現在的，別的分頁剛釘的才不會被蓋掉
    const now = ((await getPreferences()).pinned_subnet_ids ?? []).map(String);
    if (mine !== account) return;
    const want = next(now);
    if (want === now) { pinned.value = now; return; }
    const p = await updatePreferences({ pinned_subnet_ids: want });
    if (mine === account) pinned.value = (p.pinned_subnet_ids ?? []).map(String);
  });
  queue = job.catch(() => { /* 這一筆的錯誤由呼叫端處理，不擋後面的 */ });
  return job;
}
const pin = async (id: string) => {
  const mine = account;
  await change((now) => (now.includes(id) ? now : [...now, id]));
  if (mine === account && !pinned.value.includes(id)) throw new Error("the server did not keep this pin");      // 封存的、或已經到上限
};
const unpin = (id: string) => change((now) => (now.includes(id) ? now.filter((x) => x !== id) : now));
/** 照按的時候畫面上看到的做：別的分頁已經釘了同一個時，這裡按「釘選」不會變成取消 */
const toggle = (id: string) => (isPinned(id) ? unpin(id) : pin(id));

function isPinned(subnetId: string): boolean {
  return pinned.value.includes(subnetId);
}

/** 登出或換帳號時清掉 */
export function resetPinnedSubnets(): void { account++; pinned.value = []; loaded.value = loading.value = false; pending = null; }

export function usePinnedSubnets() {
  return { pinned, loaded, loading, ensureLoaded, pin, unpin, toggle, isPinned };
}
