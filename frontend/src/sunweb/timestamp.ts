/**
 * 影像時間戳的還原（規格 2.1）：線上是無號 32 位元的微秒，約 71.6 分鐘繞回一次，用差值累加成連續時間。
 * 差超過 10 秒當成不連續（例如主機重新開始計時）：只往前加一個畫格，並讓呼叫端重設延遲基準。
 */
const WRAP = 2 ** 32;
const HALF = 2 ** 31;
const MAX_STEP_US = 10_000_000;

export interface UnwrappedTime {
  /** 連續時間（微秒），第一個畫格是 0 */
  us: number;
  discontinuity: boolean;
}

export class TimestampUnwrapper {
  private last: number | null = null;
  private us = 0;

  /** frameUs：一個畫格的間隔（微秒），不連續時用 */
  push(raw: number, frameUs: number): UnwrappedTime {
    if (this.last === null) {
      this.last = raw;
      return { us: this.us, discontinuity: false };
    }
    let d = (((raw - this.last) % WRAP) + WRAP) % WRAP;
    if (d > HALF) d -= WRAP;
    this.last = raw;
    const discontinuity = Math.abs(d) > MAX_STEP_US;
    // 保持整數：解碼器會去掉小數，帶著小數就再也對不回送進去的那一張
    this.us += discontinuity ? Math.round(frameUs) : d;
    return { us: this.us, discontinuity };
  }
}
