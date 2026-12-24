/**
 * 非預期斷線後的自動重連（規格 6.3）：1、2、4、8 秒，共 4 次。這裡只放規則，計時與連線在 player.ts。
 *
 * 次數不是一連上就歸零：連上又馬上斷的情況（例如主機的編碼器一啟動就出錯）會變成無限重連。
 * 串流穩定 10 秒之後再斷，才當成新的一次。
 */
import { isRetryable } from "./errors";

export const RETRY_DELAYS_MS: readonly number[] = [1000, 2000, 4000, 8000];
const STABLE_MS = 10_000;

export interface RetryPlan { attempt: number; delayMs: number }

export class ReconnectPolicy {
  private attempt = 0;
  private ticketRetried = false;
  private liveSince: number | null = null;
  readonly total = RETRY_DELAYS_MS.length;

  /** 第一張畫面出來了 */
  live(now: number): void { this.liveSince = now; }

  /** 這次結束要不要重連；null 表示不要（代碼不可重試，或次數用完） */
  next(code: string, now = 0): RetryPlan | null {
    if (this.liveSince !== null && now - this.liveSince >= STABLE_MS) this.reset();
    this.liveSince = null;
    if (!isRetryable(code)) return null;
    if (code === "sun_ticket_invalid") {
      if (this.ticketRetried) return null;
      this.ticketRetried = true;
    }
    if (this.attempt >= this.total) return null;
    const delayMs = RETRY_DELAYS_MS[this.attempt];
    this.attempt++;
    return { attempt: this.attempt, delayMs };
  }

  /** 使用者自己按重新連線、或改設定重連：從頭算 */
  reset(): void {
    this.attempt = 0;
    this.ticketRetried = false;
    this.liveSince = null;
  }
}
