import { ref } from "vue";

/** 全畫面的「匯出中」遮罩（ExportMask.vue）：有任何一個匯出在做就是 true */
export const exportMask = ref(false);
let working = 0;
/** 遮罩至少出現這麼久：很快就做完的匯出，閃一下反而看不懂發生什麼事 */
const MASK_MS = 350;
function maskOn(): () => void {
  const since = Date.now();
  working++; exportMask.value = true;
  return () => { setTimeout(() => { if (--working === 0) exportMask.value = false; }, Math.max(0, since + MASK_MS - Date.now())); };
}

/**
 * 匯出按鈕的「處理中」狀態（使用者 2026-10-08：選了檔案格式、正在處理時按鈕要反灰並轉圈）。
 *
 * docx／xlsx 這類在瀏覽器裡產生的檔案是同步運算：直接做的話，按鈕的轉圈還沒畫出來就已經卡住主執行緒，
 * 使用者看到的是畫面凍住。所以先讓出一個畫面再開始做。處理中再選一次會被忽略，不會重複產檔。
 * 用法：按鈕 `:loading="exporting" :disabled="exporting"`、下拉選單 `:disabled="exporting"`，
 * 選取時呼叫 `run(() => 實際匯出(key))`。
 */
export function useExportBusy() {
  const exporting = ref(false);
  async function run(fn: () => unknown): Promise<void> {
    if (exporting.value) return;
    exporting.value = true;
    const done = maskOn();
    try {
      await nextPaint();
      await fn();
    } finally {
      exporting.value = false;
      done();
    }
  }
  return { exporting, run };
}

/** 等瀏覽器把目前的狀態畫出來（下一個畫面之後） */
export function nextPaint(): Promise<void> {
  return new Promise((resolve) => {
    const raf = typeof requestAnimationFrame === "function"
      ? requestAnimationFrame
      : (cb: () => void) => setTimeout(cb, 16);
    raf(() => setTimeout(resolve, 0));
  });
}
