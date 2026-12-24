/**
 * 播放期間不讓螢幕自動關閉（規格 6.2）：只用手把時，作業系統不知道使用者還在。
 * 分頁切到背景時瀏覽器會自己收回，回到前景再要一次。不支援或被拒絕就算了，不影響播放。
 */
export class WakeLock {
  private wanted = false;
  private busy = false;
  private lock: WakeLockSentinel | null = null;

  constructor() { document.addEventListener("visibilitychange", this.sync); }

  set(on: boolean): void {
    this.wanted = on;
    void this.sync();
  }

  dispose(): void {
    this.set(false);
    document.removeEventListener("visibilitychange", this.sync);
  }

  private readonly sync = async (): Promise<void> => {
    if (!this.wanted) {
      const l = this.lock;
      this.lock = null;
      await l?.release().catch(() => { /* 已經放掉了 */ });
      return;
    }
    if (this.busy || document.hidden || (this.lock && !this.lock.released)) return;
    this.busy = true;
    try {
      this.lock = await navigator.wakeLock?.request("screen") ?? null;
    } catch { /* 省電模式等會拒絕 */ }
    this.busy = false;
    // 等待的時候已經不需要了
    if (!this.wanted) void this.sync();
  };
}
